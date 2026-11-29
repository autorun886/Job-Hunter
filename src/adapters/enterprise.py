"""Public list endpoints used by several independent recruitment websites."""
import html
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

from .base import AuthRequired, CollectionStopped, RateLimited, navigate


def plain(value):
    return html.unescape(re.sub(r'<[^>]+>','\n',str(value or ''))).strip()


def names(values):
    if not isinstance(values,list):values=[values]
    return ' / '.join(dict.fromkeys(plain(v.get('name') if isinstance(v,dict) else v) for v in values if v))


def browser_json(page,path,body):
    """Use the official page's normal browser transport and anonymous session."""
    result=page.evaluate('''async ({path,body})=>{
      const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const url=new URL(response.url);let data=null;
      try{data=await response.json()}catch{}
      return {status:response.status,url:url.hostname+url.pathname,data};
    }''',{'path':path,'body':body})
    if result['status']==429:raise RateLimited('来源返回 HTTP 429，已停止本轮访问')
    if result['status'] in (401,403) or 'verify.' in result['url'] or '/captcha' in result['url']:
        raise AuthRequired('来源要求人工验证，已暂停该来源')
    if result['status']!=200 or not isinstance(result['data'],dict):raise RuntimeError('浏览器未返回有效职位数据，保留已保存结果')
    return result['data']


def request_json(page,url,body=None,params=None,form=None,allow_list=False):
    try:
        if form is not None:response=page.request.post(url,form=form,timeout=30000)
        else:response=page.request.get(url,params=params,timeout=30000) if body is None else page.request.post(url,data=body,params=params,timeout=30000)
    except Exception as exc:
        if 'ERR_NETWORK_ACCESS_DENIED' in str(exc):raise RuntimeError('ERR_NETWORK_ACCESS_DENIED') from None
        raise RuntimeError('职位接口网络请求失败，请检查来源状态后重试') from None
    if response.status==429:raise RateLimited('来源返回 HTTP 429，已停止本轮访问')
    if response.status in (401,403):raise AuthRequired('来源要求认证或验证，请先核对原站')
    if not response.ok:raise RuntimeError(f'职位接口返回 HTTP {response.status}')
    try:data=response.json()
    except Exception:raise RuntimeError('职位接口未返回 JSON，保留已保存结果') from None
    if not isinstance(data,dict) and not (allow_list and isinstance(data,list)):raise RuntimeError('职位接口数据结构已变化')
    return data


def normalize(source,row,identity,title,url,duty,requirements,location='',department='',education='',experience=''):
    duty,requirements=plain(duty),plain(requirements)
    description='\n\n'.join(text for text in [('岗位职责\n'+duty) if duty else '',('任职要求\n'+requirements) if requirements else ''] if text)
    full=bool(duty and requirements)
    job={'external_id':str(identity or ''),'company':source['company'],'title':plain(title),'url':url,
         'description':description[:30000],'description_kind':'full' if full else 'listing',
         'location':location,'department':department,'education':education,'experience':experience}
    if full:job['detail_fetched_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
    return job


def fetch(page,source,number,keyword,state):
    kind=source['adapter'];root=source['url'].split('/',3)[:3];root='/'.join(root)
    if kind=='alibaba':
        portal=source['url'].split('/off-campus/')[0]
        if 'endpoint' not in state:
            # Obtain the site's own per-session CSRF URL without retaining or
            # logging its token. Each portal supplies its own anonymous session.
            with page.expect_request(lambda r:urlsplit(r.url).path.endswith('/position/search'),timeout=45000) as pending:
                navigate(page,source['url'],source)
            state['endpoint']=pending.value.url
            if urlsplit(state['endpoint']).netloc!=urlsplit(root).netloc:
                raise RuntimeError('职位接口与官方入口域名不一致，请核对来源配置')
            try:state['template']=json.loads(pending.value.post_data or '{}')
            except ValueError:raise RuntimeError('阿里页面搜索参数格式已变化') from None
        payload=request_json(page,state['endpoint'],body={**state['template'],'key':keyword,'pageIndex':number,'pageSize':20})
        if payload.get('success') is not True:raise RuntimeError('阿里来源未返回有效职位列表')
        data=payload.get('content') or {};rows=data.get('datas');total=data.get('totalCount')
        def parse(r):
            return normalize(source,r,r.get('id'),r.get('name'),portal+'/off-campus/position-detail?'+urlencode({'positionId':r.get('id')}),
                             r.get('description'),r.get('requirement'),names(r.get('workLocations') or []),names(r.get('department')),plain(r.get('degree')),plain(r.get('experience')))
    elif kind=='meituan':
        payload=request_json(page,root+'/api/official/job/getJobList',body={'page':{'pageNo':number,'pageSize':20},'jobShareType':'1','keywords':keyword,
            'cityList':[],'department':[],'jfJgList':[],'jobType':[{'code':'3','subCode':[]}],'typeCode':[],'specialCode':[]})
        if payload.get('status')!=1:raise RuntimeError('美团来源未返回有效职位列表')
        data=payload.get('data') or {};rows=data.get('list');total=(data.get('page') or {}).get('totalCount')
        def parse(r):
            return normalize(source,r,r.get('jobUnionId'),r.get('name'),root+'/web/position/detail?'+urlencode({'jobUnionId':r.get('jobUnionId'),'highlightType':'social'}),
                             r.get('jobDuty') or r.get('desc'),r.get('jobRequirement'),names(r.get('cityList')),names(r.get('department')),experience=names(r.get('workYear')))
    elif kind=='netease':
        payload=request_json(page,root+'/api/hr163/position/queryPage',body={'currentPage':number,'pageSize':20,**({'keyword':keyword} if keyword else {})})
        if payload.get('code')!=200:raise RuntimeError('网易来源未返回有效职位列表')
        data=payload.get('data') or {};rows=data.get('list');total=data.get('total')
        def parse(r):
            return normalize(source,r,r.get('id'),r.get('name'),root+'/job-detail.html?'+urlencode({'id':r.get('id'),'lang':'zh'}),
                             r.get('description'),r.get('requirement'),names(r.get('workPlaceNameList')),names([r.get('firstDepName'),r.get('productName')]),plain(r.get('reqEducationName')),plain(r.get('reqWorkYearsName')))
    elif kind=='ctrip':
        if not state.get('ready'):
            with page.expect_response(lambda r:'/api/hrrecruit/getJobAd' in r.url,timeout=45000):
                navigate(page,source['url'],source)
            state['ready']=True
        body={'condition':{'fromId':[],'keyword':keyword,'kind':['1'] if source['recruitment_category']==2 else [],'country':[],'city':[],'bucode':[],'jobFamilyCode':[],'jobFamilyGroupCode':[],'category':source['recruitment_category']},'pager':{'index':str(number),'size':'20'},'head':{'language':'zh_CN','version':'1'}}
        payload=browser_json(page,'/api/hrrecruit/getJobAd',body)
        if str(payload.get('retCode'))!='201':raise RuntimeError('携程来源未返回有效职位列表')
        data=payload.get('retValue') or {};rows=data.get('recruitJobAdList');total=data.get('total')
        def parse(r):
            description=plain(r.get('requirements'));heading=re.search(r'任职资格|任职要求|职位要求|我们期望你|你需要具备',description)
            duty,requirements=(description[:heading.start()],description[heading.end():]) if heading else ('',description)
            job=normalize(source,r,r.get('fromId'),r.get('jobTitle'),root+'/#/'+('campus' if source['recruitment_category']==2 else 'experienced')+'/job-detail/'+str(r.get('fromId')),r.get('duty') or duty,requirements,plain(r.get('cityName')),names([r.get('buName'),r.get('jobFamilyGroupName')]))
            job['recruitment_type']=source['recruitment_type']
            return job
    elif kind=='xiaomi':
        payload=request_json(page,root+'/website/api/agent/searchJobPage',params={'keyword':keyword,'cityZhNames':'','pageSize':20,'pageNum':number,'type':source['recruitment_code']})
        if payload.get('code')!=0:raise RuntimeError('小米来源未返回有效职位列表')
        data=payload.get('data') or {};rows=data.get('list');total=data.get('total')
        def parse(r):
            url=r.get('url') or ''
            if urlsplit(url).hostname not in {'xiaomi.jobs.f.mioffice.cn','hr.xiaomi.com'}:raise RuntimeError('小米职位链接域名已变化')
            job=normalize(source,r,r.get('jobPostId') or r.get('id'),r.get('title'),url,r.get('description'),r.get('requirement'),names(r.get('cityZhNames')),plain(r.get('levelOneDeptName')))
            job['recruitment_type']={1:'social',2:'campus',3:'intern'}.get(r.get('type'),'')
            return job
    elif kind=='xiaohongshu':
        body={'positionName':keyword,'pageNum':number,'pageSize':20,'recruitType':source['recruitment_type']}
        if source.get('job_projects'):body['jobProjects']=source['job_projects']
        payload=request_json(page,root+'/websiterecruit/position/pageQueryPosition',body=body)
        if payload.get('statusCode')!=200 or payload.get('success') is False:raise RuntimeError('小红书来源未返回有效职位列表')
        data=payload.get('data') or {};rows=data.get('list');total=data.get('total')
        def parse(r):
            identity=r.get('positionId');job=normalize(source,r,identity,r.get('positionName'),root+'/'+source['recruitment_type']+'/position/'+str(identity),r.get('duty'),r.get('qualification'),plain(r.get('workplace')),plain(r.get('jobType') or r.get('subDirectionName')))
            job.update(recruitment_type=source['recruitment_type'],recruitment_label=source.get('recruitment_label') or plain(r.get('jobProjectName')))
            return job
    elif kind=='jd':
        rows=request_json(page,root+'/web/job/job_list',form={'pageIndex':number,'pageSize':20,'workCityJson':'[]','jobTypeJson':'[]','depTypeJson':'[]','jobSearch':keyword},allow_list=True)
        total=None
        def parse(r):
            return normalize(source,r,r.get('requirementId'),r.get('positionNameOpen') or r.get('reqName') or r.get('positionName'),root+'/web/job-info-detail?'+urlencode({'requementId':r.get('requirementId')}),
                             r.get('workContent'),r.get('qualification'),plain(r.get('workCity')),names([r.get('reqDepartment'),r.get('positionDeptName')]))
    else:raise ValueError('未注册的企业招聘接口')
    if not isinstance(rows,list) or (total is None and kind!='jd') or (total is not None and (type(total) is not int or total<0)):raise RuntimeError('职位列表字段已变化，保留已读取结果')
    result=[parse(row) for row in rows if isinstance(row,dict)]
    result=[r for r in result if r['external_id'] and r['title']]
    if rows and not result:raise RuntimeError('职位标识或标题字段已变化')
    return result,total


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    if resume and resume.get('listing_complete'):return list(resume.get('jobs',[]))
    jobs=[];seen=set();state={}
    inventory_complete=False
    for keyword in keywords or ['']:
        for number in range(1,101 if source.get('_inventory_search') else 11):
            if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
            rows,total=fetch(page,source,number,keyword,state)
            if source.get('_inventory_search') and total is not None:
                from ..retrieval import SNAPSHOT_LIMIT, InventoryLimitReached
                if total>SNAPSHOT_LIMIT:raise InventoryLimitReached(jobs,total)
            batch=[]
            for job in rows:
                if job['external_id'] in seen:continue
                seen.add(job['external_id']);jobs.append(job);batch.append(job)
            if on_batch:on_batch(batch,'listing')
            if progress:progress(f'{source["name"]} 第 {number} 页，已读取 {len(jobs)} 条；'+(f'原站匹配 {total} 条，' if total is not None else '')+'每词最多10页',len(jobs))
            if not rows or (total is not None and number*20>=total) or (total is None and len(rows)<20):
                inventory_complete=total is not None and len(seen)==total
                break
    if on_batch:on_batch(jobs,'listing_complete')
    if source.get('_inventory_search') and inventory_complete and on_batch:on_batch(jobs,'snapshot_complete')
    return jobs
