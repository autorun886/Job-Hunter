import json
import copy
import threading
import time
import re
import hashlib
from urllib.parse import urlsplit
from datetime import datetime, timezone

from .adapters import AuthRequired, CollectionStopped, RateLimited, browser_context_options, browser_launch, check_auth, collect, is_authenticated
from .catalog import SOURCES
from .sessions import SessionStore
from .storage import now
from .runtime_info import process_runtime
from .domain import source_company_scope


class TaskConflict(ValueError):
    def __init__(self, run_id):
        super().__init__('该来源正在执行不同范围的任务，请等待当前任务结束')
        self.run_id = run_id


class Tasks:
    def __init__(self, store):
        self.store = store
        self.sessions = SessionStore(store.directory / "sessions")
        self.active = {}
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.browser_slots = threading.BoundedSemaphore(2)
        from .source_health import SourceHealth
        self.health = SourceHealth(store,self)

    def enabled(self, source, settings=None):
        settings = self.store.settings() if settings is None else settings
        return source["id"] in settings["sources"] and bool(settings["companies"]) and bool(source_company_scope(source,settings['companies']))

    def scope(self, source, companies, keywords=None):
        selected = set(companies)
        if source['companies']:
            selected &= set(source['companies'])
        terms = self.store.settings().get('collection_keywords', []) if keywords is None else keywords
        return json.dumps({'companies': sorted(selected), 'keywords': sorted(terms) if source['id'] != 'deepseek' else []}, ensure_ascii=True)

    def queue(self, sid, login=False):
        try:
            submission = self.submit(sid, login=login)
            return bool(submission and not submission['reused'])
        except TaskConflict:
            return False

    def submit(self, sid, login=False, config=None, resume_from=None):
        source = next((s for s in SOURCES if s["id"] == sid), None)
        if not source:
            raise ValueError("未知来源")
        if not source["adapter"]:
            raise ValueError("该渠道已列入目录，采集适配器待接入")
        if login and not source["login"]:
            raise ValueError("该来源无需登录")
        workspace_managed = config is None
        effective = copy.deepcopy(self.store.settings() if config is None else config)
        if not login and not self.enabled(source, effective):
            return None
        scope = self.scope(source, effective['companies'], effective['collection_keywords'])
        with self.lock:
            if sid in self.active:
                existing = self.active[sid]
                if existing.get('scope', scope) != scope or existing.get('login', login) != login:
                    raise TaskConflict(existing.get('run_id'))
                return {'task_id': existing.get('run_id'), 'source': sid, 'reused': True}
            event = threading.Event()
            run = self.store.begin_run(sid, {**effective, 'login': login, 'workspace_managed': workspace_managed,'resume_from':resume_from})
            self.active[sid] = {"finish": event, "cancel": threading.Event(), 'run_id': run, 'scope': scope, 'login': login,'resume_from':resume_from,'disconnect':False}
        self.store.set_source(sid, "waiting_login" if login else "running", "正在打开登录浏览器" if login else "正在采集")
        threading.Thread(target=self.run, args=(source, login, run, effective, workspace_managed), daemon=True).start()
        return {'task_id': run, 'source': sid, 'reused': False}

    def confirm(self, sid):
        with self.lock:
            task = self.active.get(sid)
            if not task or self.store.sources()[sid]["status"] != "waiting_login":
                raise ValueError("当前没有等待完成的登录任务")
            task["finish"].set()

    def disconnect(self, sid):
        with self.lock:
            task = self.active.get(sid)
            if task:
                task['disconnect']=True
                task["cancel"].set()
            else:
                self.sessions.delete(sid)
                self.store.set_source(sid, "needs_login", "已删除本地会话")

    def cancel(self,identity):
        with self.lock:
            for task in self.active.values():
                if task.get('run_id')==identity:
                    task['cancel'].set()
                    return {'task_id':identity,'status':'cancellation_requested','terminal':False}
        with self.store.connect() as db:
            row=db.execute('SELECT ended,status FROM runs WHERE id=?',(identity,)).fetchone()
        if not row:
            raise ValueError('任务不存在')
        return {'task_id':identity,'status':row['status'],'terminal':row['ended'] is not None}

    def run(self, source, login, run=None, config=None, workspace_managed=True):
        sid = source["id"]
        run = self.store.begin_run(sid) if run is None else run
        config = self.store.settings() if config is None else config
        original_scope=self.scope(source,config['companies'],config['collection_keywords'])
        def enabled():
            if self.stop.is_set() or self.active[sid]['cancel'].is_set():
                return False
            current=self.store.settings() if workspace_managed else config
            return self.enabled(source,current) and self.scope(source,current['companies'],current['collection_keywords'])==original_scope
        previous=self.active[sid].get('resume_from')
        checkpoint=self.store.checkpoint(previous) if previous else None
        checkpoint=checkpoint or {'job_ids':[],'new_ids':[],'listing_complete':False,'completed_details':[]}
        pending_new=set(checkpoint.get('new_ids',[]))
        known_ids=set(checkpoint.get('job_ids',[]))
        completed=set(checkpoint.get('completed_details',[]))
        resume=None
        if previous:
            resume={**checkpoint,'jobs':self.store.jobs_by_ids(list(known_ids))}
        def publish(rows,phase):
            if not enabled():
                raise CollectionStopped('采集范围已变更或任务已取消；已读数据已保留')
            pending_new.update(self.store.ingest(sid,rows))
            known_ids.update(hashlib.sha256(f'{sid}:{j["external_id"]}'.encode()).hexdigest()[:24] for j in rows)
            if phase=='listing_complete':
                checkpoint['listing_complete']=True
            for row in rows:
                if row.get('description_kind')=='full':
                    completed.add(row['external_id'])
            checkpoint.update(job_ids=sorted(known_ids),new_ids=sorted(pending_new),completed_details=sorted(completed))
            self.store.save_checkpoint(run,sid,checkpoint)
        browser = None
        slot_acquired = False
        try:
            if not login and source['login'] and not self.sessions.path(sid).exists():
                raise AuthRequired('请先连接账号，再刷新该来源')
            while not self.browser_slots.acquire(timeout=.3):
                if self.stop.is_set() or self.active[sid]['cancel'].is_set():
                    raise CollectionStopped('等待浏览器期间任务已取消')
                self.store.progress_run(run,sid,'等待其他来源释放浏览器，已排队')
            slot_acquired = True
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = browser_launch(p, headless=not login)
                context = browser.new_context(**browser_context_options(self.sessions.load(sid)))
                page = context.new_page()
                if login:
                    page.goto(source["url"], wait_until="domcontentloaded", timeout=45000)
                    self.store.set_source(sid, "waiting_login", "请在打开的浏览器中登录，然后点击“完成登录”")
                    deadline = time.monotonic() + 600
                    while time.monotonic() < deadline:
                        if self.active[sid]["cancel"].is_set() or self.stop.is_set():
                            raise CollectionStopped("登录已取消")
                        if not browser.is_connected() or page.is_closed():
                            raise CollectionStopped("登录窗口已关闭，可重新连接")
                        page.wait_for_timeout(300)
                        if self.active[sid]["finish"].is_set():
                            if not is_authenticated(page, source):
                                self.active[sid]["finish"].clear()
                                self.store.set_source(sid, "waiting_login", "尚未检测到账号标识，请确认登录后再次点击完成")
                                continue
                            self.sessions.save(sid, context.storage_state(indexed_db=True))
                            self.store.set_source(sid, "idle", "会话已验证并加密保存")
                            self.store.finish_run(run, "success", "登录完成")
                            return
                    raise AuthRequired("登录等待已超时，请重新连接")
                if source["login"] and not self.sessions.path(sid).exists():
                    raise AuthRequired("请先连接账号，再刷新该来源")
                selected, keywords = config['companies'], config['collection_keywords']
                cached=self.store.jobs({**config,'query':'','effective_query':'','city':'','favorite':False,'exclude_ignored':False,'only_new':False,'since':'','workflow_status':''})
                detail_cache={j['external_id']:j for j in cached if j['source']==sid and j.get('description_kind')=='full' and j.get('detail_fetched_at') and (datetime.now(timezone.utc)-datetime.fromisoformat(j['detail_fetched_at'])).total_seconds()<config['interval_minutes']*60}
                jobs = collect(page, source, selected, enabled, keywords=keywords, progress=lambda message,count:self.store.progress_run(run,sid,message,count),on_batch=publish,resume=resume,detail_cache=detail_cache)
                if not enabled():
                    raise CollectionStopped("来源或公司已取消，任务停止")
                snapshots = self.store.directory / "snapshots" / sid
                snapshots.mkdir(parents=True, exist_ok=True)
                (snapshots / f'{run}.json').write_text(json.dumps({"collected_at": now(), "source": sid, "jobs": jobs}, ensure_ascii=False, indent=2), encoding="utf-8")
                if source["login"]:
                    check_auth(page, source)
                    self.sessions.save(sid, context.storage_state(indexed_db=True))
                publish(jobs,'complete')
                terms = '公开列表；关键词仅选择待补充详情' if source['adapter']=='moka' and keywords else '公开列表；关键词在本地筛选' if source['adapter']=='didi' and keywords else '、'.join(keywords) if keywords else '默认列表'
                full=sum(j.get('description_kind')=='full' for j in jobs)
                message = f"已更新 {len(jobs)} 条职位，新增 {len(pending_new)} 条，完整详情 {full} 条；范围：{terms}；列表已渐进保存，未做全量下架判断"
                self.store.set_source(sid, "idle", message, success=True, scope=self.scope(source, selected, keywords))
                self.store.finish_run(run, "success", message, len(jobs))
                browser.close()
        except AuthRequired as exc:
            self.store.set_source(sid, "needs_login", str(exc))
            self.store.finish_run(run, "needs_login", str(exc), error_code='AUTH_REQUIRED')
        except RateLimited as exc:
            self.store.set_source(sid, 'error', str(exc))
            self.store.finish_run(run, 'error', str(exc), error_code='RATE_LIMITED')
        except CollectionStopped as exc:
            self.store.set_source(sid, "idle", str(exc))
            self.store.finish_run(run, "stopped", str(exc), error_code='CANCELLED')
        except Exception as exc:
            if "ERR_NETWORK_ACCESS_DENIED" in str(exc):
                runtime=process_runtime()
                count=runtime.get('restricted_sid_count')
                detail=f"采集服务进程包含 {count} 个限制SID。" if count else ''
                message = f"浏览器的网络访问权限被拒绝。{detail}请检查 GET /api/v1/runtime，并从具有网络权限的正常终端重启服务后重试。"
                error_code = 'NETWORK_ACCESS_DENIED'
            elif isinstance(exc, RuntimeError):
                message = str(exc)
                error_code = 'COLLECTION_FAILED'
            else:
                detail=str(exc).splitlines()[0][:300]
                detail=re.sub(r'https?://[^\s]+',lambda m:urlsplit(m[0])._replace(query='',fragment='').geturl(),detail)
                message = f"{type(exc).__name__}：{detail}"
                error_code = 'COLLECTION_FAILED'
            self.store.set_source(sid, "error", message)
            self.store.finish_run(run, "error", message, error_code=error_code)
        finally:
            if slot_acquired:
                self.browser_slots.release()
            with self.lock:
                task = self.active.pop(sid, None)
                if task and task.get('disconnect'):
                    self.sessions.delete(sid)
                    self.store.set_source(sid, "needs_login", "已停止任务并删除本地会话")

    def refresh(self, stale_only=False):
        states = self.store.sources()
        settings = self.store.settings()
        queued = []
        for source in SOURCES:
            if not source["adapter"] or not self.enabled(source):
                continue
            state = states[source["id"]]
            if state["status"] in {"needs_login", "waiting_login", "running"}:
                continue
            last = state["last_attempt"] if state["status"] == "error" else state["last_success"]
            same_scope = state.get('scope_key') == self.scope(source, settings['companies'])
            if stale_only and last and (same_scope or state['status'] == 'error'):
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds()
                if age < settings["interval_minutes"] * 60:
                    continue
            if self.queue(source["id"]):
                queued.append(source["id"])
        return queued

    def schedule(self):
        def loop():
            while not self.stop.wait(30):
                if self.store.settings()["auto_refresh"]:
                    self.refresh(stale_only=True)
        threading.Thread(target=loop, daemon=True).start()
