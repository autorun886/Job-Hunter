"""An independent public-sector workspace: records, settings and collection runs."""
import hashlib
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .adapters.base import AuthRequired, CollectionStopped, RateLimited, browser_context_options, browser_launch, navigate
from .adapters.enterprise import plain
from .recruitment import classify
from .rules import evaluate

TZ=timezone(timedelta(hours=8))
SOURCES=[
    {'id':'guopin-public','name':'国资央企招聘平台','url':'https://cujiuye.iguopin.com/job','scope':'央国企及事业单位岗位','adapter':'guopin','budget':'最多 5 页，每页 20 条；仅保留原站明确标注国企、央企或事业单位的记录'},
    {'id':'mohrss-public','name':'中央和国家机关事业单位招聘','url':'https://search.mohrss.gov.cn/was5/web/search?channelid=202079&orderby=-docreltime','scope':'全国事业单位公告','adapter':'notice','budget':'最新 2 页，每页约 10 条；每轮最多补 10 篇正文'},
    {'id':'shanghai-public','name':'上海人社事业单位招聘公告','url':'https://rsj.sh.gov.cn/tzpgg_17408/index.html','scope':'上海事业单位公告','adapter':'notice','budget':'最新列表最多 20 篇；每轮最多补 15 篇正文'},
]
SECTORS={'state_owned':'国企（央地未细分）','central':'央企','local':'地方国企','institution':'事业单位'}


def stamp():return datetime.now(TZ).isoformat(timespec='seconds')


def local_time(value):
    if not value:return None
    try:
        result=datetime.fromisoformat(value)
        return result.replace(tzinfo=TZ) if result.tzinfo is None else result.astimezone(TZ)
    except (ValueError,TypeError):return None


def registration(row, now=None):
    now=now or datetime.now(TZ)
    end,start=local_time(row.get('deadline')),local_time(row.get('registration_start'))
    if row.get('kind')=='notice':return 'notice'
    if end and end<now:return 'closed'
    if start and start>now:return 'upcoming'
    if not end:return 'unknown'
    return 'closing' if end-now<=timedelta(days=7) else 'open'


def extract_deadline(text):
    """Only complete dates in a short registration/deadline clause; never exam dates."""
    dates=[];evidence=[]
    pattern=r'(20\d{2})[年./-](\d{1,2})[月./-](\d{1,2})日?'
    for clause in re.split(r'[。；;\n]',text):
        clause=clause.strip()
        if not clause or len(clause)>250:continue
        if not re.search(r'报名|申请|应聘材料|简历投递',clause):continue
        if not re.search(r'截止|截至|至|结束',clause):continue
        matches=list(re.finditer(pattern,clause))
        # A full end date must follow an explicit end marker.
        for match in matches:
            prefix=clause[:match.start()]
            if not re.search(r'(?:截止|截至|至|结束)[^\d]{0,12}$',prefix):continue
            try:end=datetime(*map(int,match.groups()),23,59,59,tzinfo=TZ)
            except ValueError:continue
            tail=clause[match.end():]
            clock=re.match(r'\s*(\d{1,2})[：:时](\d{1,2})',tail)
            if clock:
                try:end=end.replace(hour=int(clock[1]),minute=int(clock[2]),second=0)
                except ValueError:continue
            dates.append(end.isoformat());evidence.append(clause)
    if len(set(dates))==1:return dates[0],evidence[0]
    return '', '多组报名时间，请核对原公告' if dates else ''


def notice_kind(title):
    return 'notice' if re.search(r'公示|拟聘|成绩|面试|笔试|体检|取消|补充公告|更正|延期|延长',title) else 'announcement'


def guopin_record(raw):
    company=raw.get('company_info') or {}
    nature=company.get('nature_cn','')
    sector={'国企':'state_owned','国有企业':'state_owned','央企':'central','中央企业':'central','地方国企':'local','事业单位':'institution'}.get(nature)
    if not sector:return None
    identity=str(raw.get('job_id') or '')
    if not identity or not raw.get('job_name'):raise ValueError('国聘岗位缺少标识或标题')
    end=raw.get('end_time','') if local_time(raw.get('end_time')) else ''
    start=raw.get('start_time','') if local_time(raw.get('start_time')) else ''
    return {'external_id':identity,'title':raw['job_name'],'unit':raw.get('company_name') or company.get('name',''),
            'sector':sector,'sector_evidence':'原站单位性质：'+nature,'kind':'job',
            'url':'https://www.iguopin.com/job/detail?id='+identity,
            'description':plain(raw.get('contents','')),'detail_kind':'full' if raw.get('contents') else 'missing',
            'location':'、'.join(x.get('area_cn','') for x in raw.get('district_list',[])),
            'education':raw.get('education_cn',''),'experience':raw.get('experience_cn',''),
            'recruitment_label':raw.get('recruitment_type_cn') or raw.get('nature_cn',''),
            'registration_start':start,'deadline':end,
            'deadline_evidence':'原站报名起止时间字段' if end else '',
            'published_at':raw.get('refresh_time',''),'attachments':[]}


def collect_source(page,source,enabled,publish,report,cached):
    public={**source,'login':False}
    if source['adapter']=='guopin':
        with page.expect_response(lambda r:'/api/jobs/v1/list' in r.url,timeout=30000) as pending:
            navigate(page,source['url'],public)
        response=pending.value
        if response.status==429:raise RateLimited('原站限流，请稍后更新')
        if response.status in [401,403]:raise AuthRequired('原站要求认证，请前往原站核对')
        headers={k:v for k,v in response.request.headers.items() if k in {'subsite','device','version'}}
        payload=response.json()
        seen=set()
        for number in range(1,6):
            if not enabled():raise CollectionStopped('来源已暂停，已读取的记录保留')
            if number>1:
                result=page.evaluate('''async ({number,headers})=>{const r=await fetch('https://gp-api.iguopin.com/api/jobs/v1/list',{method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify({page:number,page_size:20})});return {status:r.status,data:await r.json()}}''',{'number':number,'headers':headers})
                if result['status']==429:raise RateLimited('原站限流，请稍后更新')
                if result['status'] in [401,403]:raise AuthRequired('原站要求重新认证，请前往原站核对')
                payload=result['data']
            data=payload.get('data',{})
            if payload.get('code')!=200 or not isinstance(data.get('list'),list):raise RuntimeError('未确认国聘职位响应结构')
            if data.get('page',number)!=number:raise RuntimeError('原站分页响应与请求不一致，保留已采集结果')
            batch=[]
            for raw in data['list']:
                row=guopin_record(raw)
                if row and row['external_id'] not in seen:seen.add(row['external_id']);batch.append(row)
            publish(batch);report(f'已读取第 {number} 页，保留 {len(seen)} 条明确单位性质的岗位')
            if not data['list'] or number*20>=int(data.get('total',0)):break
        return
    all_rows=[];seen=set()
    for number in range(1,3 if source['id']=='mohrss-public' else 2):
        if not enabled():raise CollectionStopped('来源已暂停，已读取的公告保留')
        url=source['url']+('&page='+str(number) if number>1 else '')
        navigate(page,url,public)
        selector='a[href*="/zyhgjjgsydwgkzp/"]' if source['id']=='mohrss-public' else 'a[href*="/tzpgg_17408/20"]'
        page.locator(selector).first.wait_for(timeout=20000)
        items=page.locator(selector).evaluate_all('''els=>els.map(e=>({title:e.innerText.trim(),url:e.href,text:e.parentElement.innerText.slice(0,800)}))''')
        rows=[]
        for item in items:
            if len(rows)>=20:break
            if not item['title'] or item['url'] in seen:continue
            seen.add(item['url'])
            dates=re.findall(r'20\d{2}-\d{2}-\d{2}',item['text'])
            row={'external_id':hashlib.sha256(item['url'].encode()).hexdigest(),'url':item['url'],'title':item['title'],
                 'unit':'','sector':'institution','sector_evidence':source['name']+'官方招聘栏目','kind':notice_kind(item['title']),
                 'location':'上海' if source['id']=='shanghai-public' else '', 'published_at':dates[-1] if dates else '',
                 'description':'','detail_kind':'missing','attachments':[],'education':'','experience':'',
                 'deadline':'','registration_start':'','deadline_evidence':'','recruitment_label':''}
            old=cached.get(row['external_id'])
            if old and old.get('detail_kind')=='full':
                row.update({k:old[k] for k in ['description','detail_kind','attachments','deadline','deadline_evidence','detail_fetched_at'] if k in old})
            rows.append(row)
        all_rows.extend(rows);publish(rows);report(f'已保存第 {number} 页公告，正文在后台补充')
    candidates=sorted(all_rows,key=lambda r:r['kind']=='notice')
    budget=10 if source['id']=='mohrss-public' else 15
    attempted=0
    for row in candidates:
        if not enabled():raise CollectionStopped('来源已暂停，已读取的公告保留')
        old=cached.get(row['external_id'],{})
        fetched=local_time(old.get('detail_fetched_at'))
        if fetched and datetime.now(TZ)-fetched<timedelta(hours=24):continue
        if attempted>=budget:break
        attempted+=1
        detail=page.context.new_page()
        try:
            navigate(detail,row['url'].replace('http:','https:'),public,timeout=20000)
            selector='.Article' if source['id']=='shanghai-public' else '.TRS_Editor, #zoom, .article-content'
            container=detail.locator(selector).first
            container.wait_for(timeout=6000)
            text=container.inner_text().strip()
            if len(text)<100:continue
            row.update(description=text[:60000],detail_kind='full',detail_fetched_at=stamp())
            row['deadline'],row['deadline_evidence']=extract_deadline(text)
            row['attachments']=container.locator('a[href]').evaluate_all('''els=>els.filter(e=>/\\.(xlsx?|docx?|pdf|zip)(\\?|$)/i.test(e.href)).map(e=>({name:e.innerText.trim()||'原站附件',url:e.href}))''')
            publish([row])
        except (AuthRequired,RateLimited):raise
        except Exception:pass  # A failed body never replaces a previously observed body.
        finally:detail.close()
        report(f'本轮已处理正文 {attempted}/{budget}；缓存不占用补充额度，未取得正文的公告明确标记')


class PublicSector:
    def __init__(self,directory,slots=None):
        self.path=Path(directory)/'public-sector.sqlite3'
        self.lock=threading.Lock();self.active={};self.slots=slots or threading.BoundedSemaphore(2)
        with self.connect() as db:
            db.executescript('''PRAGMA journal_mode=WAL;
              CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,source TEXT NOT NULL,external_id TEXT NOT NULL,data TEXT NOT NULL,first_seen TEXT NOT NULL,last_seen TEXT NOT NULL,favorite INTEGER NOT NULL DEFAULT 0,note TEXT NOT NULL DEFAULT '');
              CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY,value TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY,source TEXT NOT NULL,status TEXT NOT NULL,started TEXT NOT NULL,ended TEXT,count INTEGER NOT NULL DEFAULT 0,message TEXT NOT NULL DEFAULT '');''')
            db.execute("UPDATE runs SET status='interrupted',ended=?,message='程序重启，可重新更新；已保存记录保留' WHERE ended IS NULL",(stamp(),))

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10);db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()

    def settings(self):
        with self.connect() as db:row=db.execute('SELECT value FROM settings WHERE id=1').fetchone()
        return json.loads(row[0]) if row else {'sources':[s['id'] for s in SOURCES]}

    def save_settings(self,body):
        if set(body)!={'sources'}:raise ValueError('请提交独立的公告来源选择')
        self.validate_sources(body['sources'])
        with self.connect() as db:db.execute('INSERT OR REPLACE INTO settings VALUES(1,?)',(json.dumps(body),))
        return body

    def validate_sources(self,ids):
        if not isinstance(ids,list) or any(not isinstance(s,str) or s not in {x['id'] for x in SOURCES} for s in ids):raise ValueError('公告来源选择无效')

    def ingest(self,sid,rows):
        self.validate_sources([sid])
        with self.connect() as db:
            for raw in rows:
                identity=hashlib.sha256((sid+':'+raw['external_id']).encode()).hexdigest()[:24]
                old=db.execute('SELECT data FROM records WHERE id=?',(identity,)).fetchone()
                row=dict(raw)
                if old:
                    previous=json.loads(old[0])
                    if row.get('detail_kind')!='full' and previous.get('detail_kind')=='full':
                        row.update({k:previous[k] for k in ['description','detail_kind','attachments','deadline','deadline_evidence','detail_fetched_at'] if k in previous})
                row.update(id=identity,source=sid)
                db.execute('''INSERT INTO records(id,source,external_id,data,first_seen,last_seen) VALUES(?,?,?,?,?,?)
                  ON CONFLICT(id) DO UPDATE SET data=excluded.data,last_seen=excluded.last_seen''',
                  (identity,sid,row['external_id'],json.dumps(row,ensure_ascii=False),stamp(),stamp()))

    def records(self):
        with self.connect() as db:rows=db.execute('SELECT * FROM records').fetchall()
        return [{**json.loads(r['data']),'favorite':bool(r['favorite']),'note':r['note'],'first_seen':r['first_seen'],'last_seen':r['last_seen']} for r in rows]

    def state(self):
        with self.connect() as db:
            runs=[dict(r) for r in db.execute('SELECT * FROM runs ORDER BY id DESC LIMIT 30')]
            counts={r['source']:r['n'] for r in db.execute('SELECT source,count(*) n FROM records GROUP BY source')}
        return {'sources':[{**s,'count':counts.get(s['id'],0),'last_run':next((r for r in runs if r['source']==s['id']),None)} for s in SOURCES],
                'settings':self.settings(),'runs':runs,'sectors':SECTORS,'total':sum(counts.values())}

    def search(self,body):
        allowed={'sources','query','sector','city','education','recruitment_type','include_unspecified','status','include_notices','favorite','regex','exclude_regex','limit','offset','sort'}
        if set(body)-allowed:raise ValueError('存在未知公告筛选参数')
        sources=body.get('sources',self.settings()['sources']);self.validate_sources(sources)
        for key in ['query','sector','city','education','recruitment_type','status','regex','exclude_regex','sort']:
            if not isinstance(body.get(key,''),str) or len(body.get(key,''))>500:raise ValueError('筛选文字最长500字符')
        for key in ['include_notices','favorite','include_unspecified']:
            if key in body and type(body[key]) is not bool:raise ValueError('筛选开关应为布尔值')
        if body.get('sector','') not in {'',*SECTORS}:raise ValueError('单位性质无效')
        if body.get('recruitment_type','') not in {'','social','campus','intern','unspecified'}:raise ValueError('招聘对象无效')
        if body.get('status','') not in {'','open','closing','unknown','closed','upcoming'}:raise ValueError('报名状态无效')
        if body.get('sort','recent') not in {'recent','deadline'}:raise ValueError('排序无效')
        limit,offset=body.get('limit',50),body.get('offset',0)
        if type(limit) is not int or not 1<=limit<=200 or type(offset) is not int or offset<0:raise ValueError('分页范围无效')
        rows=[]
        for row in self.records():
            if row['source'] not in sources:continue
            if row['kind']=='notice' and not body.get('include_notices'):continue
            if body.get('sector') and row['sector']!=body['sector']:continue
            if body.get('favorite') and not row['favorite']:continue
            if body.get('city') and body['city'].casefold() not in row.get('location','').casefold():continue
            degree=row.get('education','')
            if body.get('education') and body['education'] not in degree and not (not degree and body.get('include_unspecified',True)):continue
            row['registration_status']=registration(row)
            if body.get('status')=='open' and row['registration_status'] not in {'open','closing'}:continue
            if body.get('status') not in {'','open',None} and body['status']!=row['registration_status']:continue
            row['recruitment']=classify(row)
            if body.get('recruitment_type') and row['recruitment']['type']!=body['recruitment_type']:continue
            text='\n'.join(str(row.get(k,'')) for k in ['title','unit','description','location'])
            if body.get('query') and body['query'].casefold() not in text.casefold():continue
            rows.append({**row,'company':row.get('unit','')})
        rules=[{'field':'all','kind':kind,'pattern':body[key],'ignore_case':True} for key,kind in [('regex','include'),('exclude_regex','exclude')] if body.get(key)]
        rows=evaluate(rows,rules)['jobs'] if rules else rows
        rows.sort(key=lambda r:(r.get('published_at',''),r['first_seen']),reverse=True)
        if body.get('sort')=='deadline':rows.sort(key=lambda r:local_time(r.get('deadline')) or datetime.max.replace(tzinfo=TZ))
        return {'records':rows[offset:offset+limit],'total':len(rows),'has_more':offset+limit<len(rows),
                'coverage':{'saved':len(rows),'full':sum(r.get('detail_kind')=='full' for r in rows),'deadline_known':sum(bool(r.get('deadline')) for r in rows)},'sources':sources}

    def update_record(self,identity,body):
        if not body or set(body)-{'favorite','note'}:raise ValueError('记录参数无效')
        if 'favorite' in body and type(body['favorite']) is not bool:raise ValueError('收藏状态无效')
        if 'note' in body and (not isinstance(body['note'],str) or len(body['note'])>5000):raise ValueError('备注最长5000字符')
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM records WHERE id=?',(identity,)).fetchone():raise ValueError('公告不存在')
            for key,value in body.items():db.execute(f'UPDATE records SET {key}=? WHERE id=?',(value,identity))
        return {'saved':True}

    def submit(self,ids):
        self.validate_sources(ids)
        if not ids:raise ValueError('请至少选择一个来源')
        selected=self.settings()['sources']
        if any(sid not in selected for sid in ids):raise ValueError('请先启用需要更新的公告来源')
        submissions=[]
        with self.lock:
            for sid in dict.fromkeys(ids):
                if sid in self.active:submissions.append({'source':sid,'task_id':self.active[sid],'reused':True});continue
                with self.connect() as db:
                    cursor=db.execute("INSERT INTO runs(source,status,started,message) VALUES(?,'running',?,'已排队，等待浏览器')",(sid,stamp()));identity=cursor.lastrowid
                self.active[sid]=identity;submissions.append({'source':sid,'task_id':identity,'reused':False})
                threading.Thread(target=self._run,args=(sid,identity),daemon=True).start()
        return {'tasks':submissions}

    def _run(self,sid,identity):
        observed=set();source=next(s for s in SOURCES if s['id']==sid)
        def enabled():return sid in self.settings()['sources']
        def report(message):
            with self.connect() as db:db.execute('UPDATE runs SET message=?,count=? WHERE id=?',(message,len(observed),identity))
        def publish(rows):
            if not enabled():raise CollectionStopped('来源已暂停')
            self.ingest(sid,rows);observed.update(r['external_id'] for r in rows)
        status='success';message='本轮已完成；结果受列表预算限制，未据此判断历史记录下架'
        try:
            from playwright.sync_api import sync_playwright
            with self.slots:
                if not enabled():raise CollectionStopped('来源已暂停')
                cached={r['external_id']:r for r in self.records() if r['source']==sid}
                with sync_playwright() as p:
                    browser=browser_launch(p,True)
                    try:
                        context=browser.new_context(**browser_context_options());page=context.new_page()
                        collect_source(page,source,enabled,publish,report,cached)
                    finally:browser.close()
        except CollectionStopped as exc:status='cancelled';message=str(exc)
        except AuthRequired as exc:status='needs_login';message=str(exc)
        except RateLimited as exc:status='rate_limited';message=str(exc)
        except Exception as exc:status='error';message=str(exc).splitlines()[0][:300]
        finally:
            with self.connect() as db:db.execute('UPDATE runs SET status=?,ended=?,message=?,count=? WHERE id=?',(status,stamp(),message,len(observed),identity))
            with self.lock:self.active.pop(sid,None)
