"""Read-only boss-cli integration. Credentials stay in Job Hunter's DPAPI store.

Uses the pinned upstream Python client; never invokes greet/chat/application actions.
QR helpers are isolated here because upstream has no public callback-based QR interface.
"""
import asyncio
import base64
import json
import logging
from logging.handlers import RotatingFileHandler
import time
import threading
from contextlib import contextmanager
from urllib.parse import quote, urlsplit

from .adapters.base import AuthRequired, CollectionStopped, RateLimited
from .domain import BUSINESS_UNITS, COMPANY_ALIASES
from .catalog import SOURCES


def native_filters(filters):
    from boss_cli.constants import CITY_CODES, DEGREE_CODES, EXP_CODES, JOB_TYPE_CODES
    city=filters.get('city','').strip()
    if city.endswith('市'):city=city[:-1]
    result={'city':CITY_CODES.get(city,CITY_CODES['全国'])}
    if not filters.get('include_unspecified'):
        degree={'bachelor':'本科','master':'硕士','doctor':'博士'}.get(filters.get('education'))
        experience={'junior':'1-3年','mid':'3-5年','senior':'5-10年','expert':'10年以上'}.get(filters.get('experience'))
        if degree:result['degree']=DEGREE_CODES[degree]
        if experience:result['experience']=EXP_CODES[experience]
        if filters.get('recruitment_type')=='intern':result['job_type']=JOB_TYPE_CODES['实习']
    return result


def cookie_values(state):
    values=(state or {}).get('cookies',{})
    if isinstance(values,dict):return {k:v for k,v in values.items() if isinstance(k,str) and isinstance(v,str)}
    # Migrate an existing Playwright session without launching a browser.
    return {row['name']:row['value'] for row in values if isinstance(row,dict)
            and (str(row.get('domain','')).lstrip('.')=='zhipin.com' or str(row.get('domain','')).endswith('.zhipin.com'))
            and isinstance(row.get('name'),str) and isinstance(row.get('value'),str)} if isinstance(values,list) else {}


@contextmanager
def api_errors():
    from boss_cli.exceptions import BossApiError, SessionExpiredError, AuthRequiredError, RateLimitError
    import httpx
    try:yield
    except (SessionExpiredError,AuthRequiredError):
        raise AuthRequired('BOSS 登录态已失效，请重新扫码或导入 boss-cli 会话') from None
    except RateLimitError:
        raise RateLimited('BOSS 请求已限流，已停止本轮查询') from None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code==429:raise RateLimited('BOSS 返回 HTTP 429，已停止本轮查询') from None
        if exc.response.status_code in {401,403}:raise AuthRequired('BOSS 要求重新登录或人工验证') from None
        raise RuntimeError(f'BOSS 接口返回 HTTP {exc.response.status_code}') from None
    except BossApiError as exc:
        if exc.code in {1,3,4,5,7,35,37,121,122} or 'HTML' in str(exc):
            raise AuthRequired('BOSS 会话或环境验证未通过，请在正常浏览器登录后导入 boss-cli 会话') from None
        # Do not include upstream responses, cookies or security IDs in task errors.
        raise RuntimeError('BOSS 接口查询失败，请检查账号状态或稍后重试') from None
    except httpx.HTTPError:
        raise RuntimeError('BOSS 网络请求失败，请检查本机网络后重试') from None


class BossIntegration:
    def __init__(self,store,tasks):
        self.store,self.tasks=store,tasks
        self._debug_lock=threading.Lock()

    def debug(self,event,**fields):
        """Only call with explicit metadata, never raw responses or exception text."""
        with self._debug_lock:
            directory=self.store.directory/'logs'
            directory.mkdir(parents=True,exist_ok=True)
            handler=RotatingFileHandler(directory/'boss-login-debug.log',maxBytes=2_000_000,backupCount=2,encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
            try:
                handler.handle(logging.LogRecord('boss-login',logging.INFO,'',0,json.dumps({'event':event,**fields},ensure_ascii=False),(),None))
            finally:handler.close()

    @staticmethod
    def debug_url(url):
        parts=urlsplit(str(url))
        # Query and fragment contain QR IDs and security tokens.
        return parts.scheme+'://'+parts.netloc+parts.path

    async def debug_response(self,response):
        code=None
        if 'json' in response.headers.get('content-type',''):
            await response.aread()
            try:
                payload=response.json()
                candidate=payload.get('code') if isinstance(payload,dict) else None
                if isinstance(candidate,(int,bool)):code=candidate
            except ValueError:pass
        self.debug('http_response',url=self.debug_url(response.url),status=response.status_code,
                   api_code=code,cookie_names=sorted(response.cookies.keys()))

    @contextmanager
    def client(self,state=None):
        from boss_cli.auth import Credential
        from boss_cli.client import BossClient
        values=cookie_values(state if state is not None else self.tasks.sessions.load('boss'))
        if not values:raise AuthRequired('请先扫码登录 BOSS 或导入 boss-cli 登录态')
        with api_errors(),BossClient(Credential(values),timeout=20,request_delay=1.5,max_retries=1) as client:
            yield client

    def save(self,credential):
        self.tasks.sessions.save('boss',{'transport':'boss-cli','cookies':dict(credential.cookies)})

    def verify(self,credential):
        self.debug('verify_start',cookie_names=sorted(credential.cookies))
        with self.client({'cookies':credential.cookies}) as client:
            try:data=client.search_jobs('招聘',city='100010000',page_size=1)
            except Exception as exc:
                self.debug('verify_failed',error_type=type(exc).__name__,api_code=getattr(exc,'code',None))
                raise
            if not isinstance(data,dict) or not isinstance(data.get('jobList'),list):
                raise RuntimeError('BOSS 搜索接口字段已变化，登录态尚未确认')
            self.debug('verify_success',sample_count=len(data['jobList']))

    def login_status(self):
        with self.tasks.lock:
            task=self.tasks.active.get('boss',{})
            return {'active':bool(task.get('login')),'phase':task.get('login_phase',''),
                    'qr_image':task.get('qr_image','') if not task.get('cancel',self.tasks.stop).is_set() else ''}

    def login(self,enabled,import_existing=False):
        self.debug('login_start',mode='import' if import_existing else 'qr')
        try:
            self._login(enabled,import_existing)
        except Exception as exc:
            self.debug('login_failed',error_type=type(exc).__name__,api_code=getattr(exc,'code',None))
            raise
        else:self.debug('login_saved')

    def _login(self,enabled,import_existing=False):
        from boss_cli.auth import Credential, CREDENTIAL_FILE
        if not enabled():raise CollectionStopped('BOSS 登录已取消')
        if import_existing:
            if not CREDENTIAL_FILE.exists():raise AuthRequired('尚无 boss-cli 会话，请先运行 boss login 并完成登录')
            if CREDENTIAL_FILE.stat().st_size>1_000_000:raise ValueError('boss-cli 会话文件大小异常')
            try:data=json.loads(CREDENTIAL_FILE.read_text(encoding='utf-8'))
            except (ValueError,OSError):raise AuthRequired('boss-cli 会话文件读取失败，请重新执行 boss login') from None
            if not isinstance(data,dict) or not isinstance(data.get('cookies'),dict):raise AuthRequired('boss-cli 会话格式无效')
            credential=Credential(cookie_values(data))
        else:
            with api_errors():credential=asyncio.run(self.qr_login(enabled))
        if not enabled():raise CollectionStopped('BOSS 登录已取消')
        with self.tasks.lock:
            if 'boss' in self.tasks.active:self.tasks.active['boss'].update(login_phase='verifying',qr_image='')
        self.verify(credential)
        if not enabled():raise CollectionStopped('BOSS 登录已取消')
        self.save(credential)

    async def qr_login(self,enabled):
        import httpx
        from boss_cli.auth import _get_qr_session, _wait_for_scan, _wait_for_confirm
        from boss_cli.constants import BASE_URL, HEADERS, QR_CODE_URL
        if not enabled():raise CollectionStopped('BOSS 登录已取消')
        async with httpx.AsyncClient(base_url=BASE_URL,headers=HEADERS,follow_redirects=True,timeout=20,
                                     event_hooks={'response':[self.debug_response]}) as client:
            session=await _get_qr_session(client)
            self.debug('qr_session_ready')
            if not enabled():raise CollectionStopped('BOSS 登录已取消')
            image=await client.get(QR_CODE_URL,params={'content':session['qrId']})
            image.raise_for_status()
            mime='image/png' if image.content.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg' if image.content.startswith(b'\xff\xd8\xff') else None
            if len(image.content)>1_000_000 or not mime:
                raise RuntimeError('BOSS 未返回有效二维码图片，请稍后重试')
            with self.tasks.lock:
                self.tasks.active['boss'].update(qr_image=f'data:{mime};base64,'+base64.b64encode(image.content).decode(),login_phase='scan')
            self.store.set_source('boss','waiting_login','请使用 BOSS直聘 APP 扫码，并在手机上确认；完成后自动验证搜索')
            self.debug('qr_ready',image_type=mime)
            deadline=time.monotonic()+240
            for helper,phase in [(_wait_for_scan,'confirm'),(_wait_for_confirm,'verifying')]:
                while time.monotonic()<deadline:
                    if not enabled():raise CollectionStopped('BOSS 登录已取消')
                    if await helper(client,session['qrId']):break
                    await asyncio.sleep(1)
                else:raise AuthRequired('BOSS 二维码已过期，请重新发起扫码登录')
                with self.tasks.lock:self.tasks.active['boss']['login_phase']=phase
                self.debug('qr_phase',phase=phase,cookie_names=sorted(client.cookies.keys()))
            if not enabled():raise CollectionStopped('BOSS 登录已取消')
            return await self.dispatch_login(client,session['qrId'],enabled)

    async def dispatch_login(self,client,qr_id,enabled):
        from boss_cli.auth import _dispatch_login, Credential
        self.debug('dispatch_start')
        try:
            credential=await _dispatch_login(client,qr_id)
        except RuntimeError as exc:
            # Upstream leaves the confirmed cookies in the HTTP jar before raising.
            if '__zp_stoken__' not in str(exc):raise
            self.debug('dispatch_missing_stoken')
            credential=Credential({c.name:c.value for c in client.cookies.jar
                                   if c.domain.lstrip('.')=='zhipin.com' or c.domain.endswith('.zhipin.com')})
        self.debug('dispatch_cookies',cookie_names=sorted(credential.cookies),missing=credential.missing_required_cookies)
        if not enabled():raise CollectionStopped('BOSS 登录已取消')
        if not credential.cookies.get('__zp_stoken__'):
            credential=await self.complete_web_session(credential,enabled)
        return credential

    async def complete_web_session(self,credential,enabled):
        from playwright.async_api import async_playwright, TimeoutError as BrowserTimeout
        from boss_cli.auth import Credential
        from boss_cli.constants import HEADERS
        from .adapters.base import browser_context_options
        if not enabled():raise CollectionStopped('BOSS 登录已取消')
        if not any(credential.cookies.get(k) for k in ('wt2','zp_at')):
            raise AuthRequired('扫码未取得账号会话，请重新扫码')
        with self.tasks.lock:
            self.tasks.active['boss'].update(login_phase='hydrating',qr_image='')
        self.store.set_source('boss','waiting_login','手机已确认，正在补全网页会话，请稍候')
        acquired=False
        self.debug('hydrate_start',cookie_names=sorted(credential.cookies))
        try:
            while not self.tasks.browser_slots.acquire(blocking=False):
                if not enabled():raise CollectionStopped('BOSS 登录已取消')
                await asyncio.sleep(.2)
            acquired=True
            async with async_playwright() as p:
                browser=None
                for options in ({'channel':'msedge'},{'channel':'chrome'},{}):
                    try:
                        browser=await p.chromium.launch(headless=True,**options)
                        self.debug('browser_started',channel=options.get('channel','chromium'))
                        break
                    except Exception as exc:
                        self.debug('browser_launch_failed',channel=options.get('channel','chromium'),error_type=type(exc).__name__)
                        continue
                if browser is None:raise AuthRequired('网页会话补全需要浏览器，请安装 Chromium 或导入 boss-cli 登录态')
                try:
                    options=browser_context_options()
                    options['user_agent']=HEADERS.get('User-Agent',HEADERS.get('user-agent','Mozilla/5.0'))
                    context=await browser.new_context(**options)
                    await context.add_cookies([{'name':k,'value':v,'domain':'.zhipin.com','path':'/','secure':True}
                                              for k,v in credential.cookies.items()])
                    page=await context.new_page()
                    page.on('framenavigated',lambda frame:self.debug('browser_navigation',url=self.debug_url(frame.url)) if frame==page.main_frame else None)
                    page.on('pageerror',lambda error:self.debug('browser_script_error',error_type=type(error).__name__))
                    page.on('requestfailed',lambda request:self.debug('browser_request_failed',url=self.debug_url(request.url)))
                    try:
                        response=await page.goto('https://www.zhipin.com/web/geek/jobs',wait_until='domcontentloaded',timeout=20000)
                        self.debug('browser_loaded',status=response.status if response else None,url=self.debug_url(page.url))
                    except BrowserTimeout:self.debug('browser_navigation_timeout',url=self.debug_url(page.url))
                    deadline=time.monotonic()+25
                    previous=None
                    while time.monotonic()<deadline:
                        if not enabled():raise CollectionStopped('BOSS 登录已取消')
                        values={c['name']:c['value'] for c in await context.cookies('https://www.zhipin.com/')}
                        names=sorted(values)
                        if names!=previous:
                            self.debug('browser_cookies',cookie_names=names)
                            previous=names
                        if values.get('__zp_stoken__'):return Credential(values)
                        await asyncio.sleep(.5)
                    self.debug('hydrate_timeout',url=self.debug_url(page.url))
                finally:
                    await browser.close()
                    self.debug('browser_closed')
        finally:
            if acquired:self.tasks.browser_slots.release()
        raise AuthRequired('手机确认成功，但网页会话未补全。请在浏览器登录 BOSS 后运行 boss login，再导入登录态')

    def collect(self,config,enabled,on_batch=None,probe=False):
        terms=config.get('collection_keywords') or ([config['query']] if config.get('query') else [])
        if not terms and not probe:raise ValueError('BOSS 动态查询需要搜索关键词')
        companies=list(dict.fromkeys(BUSINESS_UNITS.get(c,(c,''))[0] for c in config['companies']))
        rows=[];seen=set();requests=0
        params=native_filters(config)
        # At most four company/keyword queries, one page each; shared source cooldown applies.
        with self.client() as client:
            for company in companies:
                for keyword in terms or ['招聘']:
                    if not enabled():raise CollectionStopped('BOSS 查询已取消')
                    data=client.search_jobs(' '.join([company,keyword]),page=1,page_size=20,**params)
                    requests+=1
                    if not isinstance(data,dict) or not isinstance(data.get('jobList'),list):raise RuntimeError('BOSS 职位列表字段已变化')
                    batch=[]
                    for raw in data['jobList']:
                        if len(rows)>=20:break
                        if not isinstance(raw,dict):raise RuntimeError('BOSS 职位条目字段已变化')
                        identity=str(raw.get('encryptJobId') or '')
                        actual=str(raw.get('brandName') or '').strip()
                        actual=COMPANY_ALIASES.get(actual.casefold(),actual)
                        if not identity or not raw.get('jobName') or not actual:raise RuntimeError('BOSS 职位编号、标题或公司缺失')
                        # A keyword result is not proof of employment by the requested company.
                        if actual!=company or identity in seen:continue
                        seen.add(identity)
                        skills=raw.get('skills') or [];benefits=raw.get('welfareList') or []
                        job={'external_id':identity,'company':actual,'title':str(raw['jobName']),
                             'url':'https://www.zhipin.com/job_detail/'+quote(identity,safe='')+'.html',
                             'location':' '.join(str(raw.get(k) or '') for k in ['cityName','areaDistrict','businessDistrict']).strip(),
                             'salary':str(raw.get('salaryDesc') or ''),'education':str(raw.get('jobDegree') or ''),
                             'experience':str(raw.get('jobExperience') or ''),'description':' '.join(str(v) for v in [*skills,*benefits]),
                             'description_kind':'listing'}
                        batch.append(job);rows.append(job)
                    if not probe:self.save(client.credential)
                    if on_batch:on_batch(batch,'listing')
                    if not enabled():raise CollectionStopped('BOSS 查询已取消')
                    if probe or len(rows)>=20 or requests>=4:
                        return rows[:20]
        return rows[:20]

    def run(self,login,run,config,enabled,publish):
        if login:
            self.login(enabled,config.get('_boss_import',False))
            message='BOSS 搜索验证通过，boss-cli 会话已加密保存'
            self.store.set_source('boss','idle',message)
            self.store.finish_run(run,'success',message)
            return
        from .source_search import NativeBatchComplete
        try:rows=self.collect(config,enabled,publish)
        except NativeBatchComplete as done:rows=done.rows
        if not enabled():raise CollectionStopped('BOSS 查询已取消')
        publish(rows,'complete')
        message=f'boss-cli 已读取 {len(rows)} 条公司匹配职位；官网原生检索后本地精筛，不代表全量结果'
        source=next(s for s in SOURCES if s['id']=='boss')
        self.store.set_source('boss','idle',message,success=True,scope=self.tasks.scope(source,config['companies'],config['collection_keywords'],config))
        self.store.finish_run(run,'success',message,len(rows))
