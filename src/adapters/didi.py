"""DiDi's public recruitment list includes duties and qualifications."""
import html
import re
from datetime import datetime, timezone

from .base import AuthRequired, CollectionStopped, RateLimited

ROOT='https://talent.didiglobal.com'


def text(value):
    return html.unescape(re.sub(r'<[^>]+>','\n',str(value or ''))).strip()


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    if resume and resume.get('listing_complete'):
        return list(resume.get('jobs',[]))
    jobs=[];seen=set()
    for number in range(1,11):
        if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
        response=page.request.get(ROOT+'/recruit-portal-service/api/job/front/list',params={'page':number,'size':20},timeout=30000)
        if response.status==429:raise RateLimited('滴滴来源返回 HTTP 429，已停止本轮访问')
        if response.status in (401,403):raise AuthRequired('滴滴来源要求认证或验证，请核对原站')
        if not response.ok:raise RuntimeError(f'滴滴公开职位接口返回 HTTP {response.status}')
        try:payload=response.json()
        except Exception:raise RuntimeError('滴滴职位响应格式已变化，保留历史数据') from None
        data=payload.get('data')
        if payload.get('meta',{}).get('code')!=0 or not isinstance(data,dict) or not isinstance(data.get('items'),list) or type(data.get('total')) is not int:
            raise RuntimeError('滴滴未返回有效职位列表，保留历史数据')
        batch=[]
        for row in data['items']:
            identity=str(row.get('jdId') or '')
            if not identity or identity in seen or not row.get('jobName'):continue
            seen.add(identity)
            duty,qualification=text(row.get('jobDuty')),text(row.get('jobQualification'))
            full=bool(duty and qualification)
            job={'external_id':identity,'company':'滴滴','title':row['jobName'],'location':row.get('workArea') or '',
                 'department':row.get('deptName') or '', 'url':ROOT+'/social/p/'+identity,
                 'description':'岗位职责\n'+duty+'\n\n任职要求\n'+qualification,'description_kind':'full' if full else 'listing'}
            if full:job['detail_fetched_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
            jobs.append(job);batch.append(job)
        if on_batch:on_batch(batch,'listing')
        if progress:progress(f'滴滴第 {number} 页，已读取 {len(jobs)} 条；原站共 {data["total"]} 条，最多10页',len(jobs))
        if not data['items'] or number*20>=data['total']:break
    if on_batch:on_batch(jobs,'listing_complete')
    return jobs
