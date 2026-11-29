"""Bounded, read-only adapter probes with persistent results, separate from collections."""
import queue
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .adapters import AuthRequired, RateLimited, CollectionStopped, browser_launch, browser_context_options, collect
from .catalog import SOURCES
from .storage import now


class ProbeComplete(BaseException):
    """Unwind collectors even if their detail fallback catches Exception."""
    def __init__(self,rows):self.rows=rows


class ContractChanged(ValueError):pass


def validate_sample(rows):
    sample=rows[:3]
    for row in sample:
        if not isinstance(row,dict) or any(not isinstance(row.get(key),str) or not row[key].strip() for key in ['external_id','title','company','url']):
            raise ContractChanged('职位编号、标题、公司或链接缺失，可能是适配器结构已变化')
        if urlsplit(row['url']).scheme not in {'https','http'} or not urlsplit(row['url']).hostname:
            raise ContractChanged('职位详情链接格式异常')
    return sample


def failure(exc):
    message=str(exc).splitlines()[0][:240] if str(exc) else type(exc).__name__
    if isinstance(exc,AuthRequired):return 'login_required','AUTH_REQUIRED',message
    if isinstance(exc,RateLimited):return 'rate_limited','RATE_LIMITED',message
    if isinstance(exc,ContractChanged):return 'changed','CONTRACT_CHANGED',message
    if isinstance(exc,(KeyError,TypeError,AttributeError)) or any(word in message for word in ['HTTP 404','HTTP 410']):return 'changed','CONTRACT_CHANGED',message
    if 'Locator' in message and 'Timeout' in type(exc).__name__:return 'changed','SELECTOR_NOT_FOUND','页面已加载，但未找到预期的职位元素'
    if 'NETWORK_ACCESS_DENIED' in message:return 'network_error','NETWORK_ACCESS_DENIED','当前运行环境拒绝外网访问'
    if any(word in message for word in ['字段','结构','标识','未识别','编号','未提供中国区','未返回有效','未返回 JSON']):
        return 'changed','CONTRACT_CHANGED',message
    if 'Timeout' in type(exc).__name__ or any(word in message.lower() for word in ['timeout','timed out','net::','ssl','网络','http 5','connection']):
        return 'network_error','NETWORK_ERROR',message
    if isinstance(exc,CollectionStopped):return 'interrupted','CHECK_INTERRUPTED','检查已中止'
    return 'error','CHECK_FAILED',message


class SourceHealth:
    def __init__(self,store,tasks):
        self.store,self.tasks=store,tasks
        self.pending=queue.Queue();self.lock=threading.Lock();self.active=set();self.started=False
        with store.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS source_health (
                source TEXT PRIMARY KEY,status TEXT NOT NULL,code TEXT NOT NULL DEFAULT '',message TEXT NOT NULL DEFAULT '',
                checked_at TEXT,duration_ms INTEGER,sample_size INTEGER NOT NULL DEFAULT 0,last_nonempty_at TEXT,
                last_nonempty_size INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS source_health_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,source TEXT NOT NULL,status TEXT NOT NULL,code TEXT NOT NULL,
                message TEXT NOT NULL,checked_at TEXT NOT NULL,duration_ms INTEGER NOT NULL,sample_size INTEGER NOT NULL);''')
            db.execute("UPDATE source_health SET status='interrupted',code='CHECK_INTERRUPTED',message='上次检查已中断，可重新检查' WHERE status IN ('queued','checking')")

    def snapshot(self):
        with self.store.connect() as db:rows={r['source']:dict(r) for r in db.execute('SELECT * FROM source_health')}
        result={}
        for source in SOURCES:
            row=rows.get(source['id'],{'source':source['id'],'status':'unchecked','code':'','message':'尚未检查','checked_at':None,'sample_size':0})
            row['stale']=bool(row.get('checked_at') and (datetime.now(timezone.utc)-datetime.fromisoformat(row['checked_at'])).total_seconds()>86400)
            row['probe_scope']='adapter_first_batch'
            result[source['id']]=row
        return result

    def history(self,sid):
        with self.store.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM source_health_runs WHERE source=? ORDER BY id DESC LIMIT 10',(sid,))]

    def submit(self,sids):
        catalog={s['id']:s for s in SOURCES}
        if not isinstance(sids,list) or not sids or len(sids)>len(SOURCES) or any(not isinstance(sid,str) or sid not in catalog for sid in sids):raise ValueError('请选择有效的招聘来源')
        queued,reused,busy=[],[],[]
        with self.lock:
            for sid in dict.fromkeys(sids):
                if sid in self.active:reused.append(sid);continue
                with self.tasks.lock:collecting=sid in self.tasks.active
                if collecting:busy.append(sid);continue
                self.active.add(sid)
                with self.store.connect() as db:
                    db.execute("INSERT INTO source_health(source,status,message) VALUES (?,'queued','等待检查') ON CONFLICT(source) DO UPDATE SET status='queued',code='',message='等待检查'",(sid,))
                self.pending.put(catalog[sid]);queued.append(sid)
            if queued and not self.started:
                self.started=True;threading.Thread(target=self._loop,daemon=True).start()
        return {'queued':queued,'reused':reused,'busy':busy,'poll_after_seconds':2}

    def _loop(self):
        while not self.tasks.stop.is_set():
            try:source=self.pending.get(timeout=1)
            except queue.Empty:continue
            sid=source['id'];started=time.monotonic()
            previous=self.snapshot()[sid]
            try:
                with self.store.connect() as db:db.execute("UPDATE source_health SET status='checking',message='正在验证适配器' WHERE source=?",(sid,))
                status,code,message,size=self.probe(source,previous)
            except Exception as exc:
                status,code,message=failure(exc);size=0
            finally:
                # Result writes never touch jobs, source collection state, or settings.
                try:self.record(sid,status,code,message,size,int((time.monotonic()-started)*1000))
                finally:
                    with self.lock:self.active.discard(sid)
                    self.pending.task_done()

    def record(self,sid,status,code,message,size,duration):
        stamp=now()
        with self.store.connect() as db:
            db.execute('UPDATE source_health SET status=?,code=?,message=?,checked_at=?,duration_ms=?,sample_size=? WHERE source=?',(status,code,message,stamp,duration,size,sid))
            if size:db.execute('UPDATE source_health SET last_nonempty_at=?,last_nonempty_size=? WHERE source=?',(stamp,size,sid))
            db.execute('INSERT INTO source_health_runs(source,status,code,message,checked_at,duration_ms,sample_size) VALUES (?,?,?,?,?,?,?)',(sid,status,code,message,stamp,duration,size))
            db.execute('DELETE FROM source_health_runs WHERE source=? AND id NOT IN (SELECT id FROM source_health_runs WHERE source=? ORDER BY id DESC LIMIT 10)',(sid,sid))

    def probe(self,source,previous):
        if not source['adapter']:return 'unsupported','SOURCE_NOT_IMPLEMENTED','适配器尚未接入',0
        if source['login'] and not self.tasks.sessions.path(source['id']).exists():return 'login_required','AUTH_REQUIRED','请先连接账号，再检查职位结构',0
        companies=source['companies'] or self.store.settings()['companies'][:1]
        if not companies:return 'skipped','COMPANY_REQUIRED','请先选择一家意向公司以检查招聘平台',0
        deadline=time.monotonic()+90
        def enabled():
            if self.tasks.stop.is_set() or time.monotonic()>deadline:raise CollectionStopped('健康检查超时或程序退出')
            return True
        def sample(rows,phase):
            enabled()
            if rows:raise ProbeComplete(validate_sample(rows))
        acquired=False
        try:
            while not self.tasks.browser_slots.acquire(timeout=1):enabled()
            acquired=True
            if source['id']=='boss':
                config={**self.store.settings(),'companies':companies,'query':'招聘','collection_keywords':['招聘'],'city':'','education':'','experience':'','recruitment_type':''}
                rows=self.tasks.boss.collect(config,enabled,probe=True)
                if not rows:return 'empty','EMPTY_RESULT','boss-cli 搜索接口正常返回，当前公司未匹配职位',0
                rows=validate_sample(rows)
                return 'healthy','LIST_CONTRACT_OK','已验证 boss-cli 搜索接口及职位字段，未读取全量列表',len(rows)
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser=browser_launch(p,True)
                try:
                    context=browser.new_context(**browser_context_options(self.tasks.sessions.load(source['id'])))
                    page=context.new_page()
                    try:
                        rows=collect(page,source,companies,enabled,keywords=[],on_batch=sample)
                        rows=validate_sample(rows) if rows else []
                    except ProbeComplete as done:rows=done.rows
                    if not rows:
                        if previous.get('last_nonempty_size'):return 'degraded','EMPTY_REGRESSION','接口正常返回空列表，但此前存在职位；建议核对原站是否改版或下架',0
                        return 'empty','EMPTY_RESULT','适配器完成但未返回职位，可能当前无岗位；建议核对原站，详情结构未验证',0
                    if not any(row.get('location') for row in rows):return 'degraded','FIELDS_INCOMPLETE','已识别职位，但样本均缺少地点，请核对页面字段',len(rows)
                    return 'healthy','LIST_CONTRACT_OK','已验证职位列表及关键字段；未覆盖全量分页和详情结构',len(rows)
                finally:browser.close()
        finally:
            if acquired:self.tasks.browser_slots.release()
