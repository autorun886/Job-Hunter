"""Tencent's public recruitment endpoints, using the task browser context."""
from datetime import datetime, timezone
from urllib.parse import urlencode

from .base import AuthRequired, CollectionStopped, RateLimited

ROOT='https://careers.tencent.com'


def public_data(page,path,params):
    response=page.request.get(ROOT+'/tencentcareer/api/post/'+path,params=params,timeout=30000)
    if response.status==429:raise RateLimited('腾讯来源返回 HTTP 429，已停止本轮访问')
    if response.status in (401,403):raise AuthRequired('腾讯来源要求认证或验证，请核对原站后重试')
    if not response.ok:raise RuntimeError(f'腾讯公开职位接口返回 HTTP {response.status}')
    try:data=response.json()
    except Exception:raise RuntimeError('腾讯职位响应格式已变化，请核对原站') from None
    if data.get('Code')!=200 or not isinstance(data.get('Data'),dict):
        raise RuntimeError('腾讯未返回有效职位数据，保留历史记录')
    return data['Data']


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    resumed=bool(resume and resume.get('listing_complete'))
    jobs=list(resume.get('jobs',[])) if resumed else []
    seen={j['external_id'] for j in jobs}
    def enabled():
        if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
    def publish(rows,phase):
        if on_batch:on_batch(rows,phase)
    def report(message):
        if progress:progress(message,len(jobs))
    for keyword in ([] if resumed else keywords or ['']):
        for number in range(1,11):
            enabled()
            data=public_data(page,'Query',{'keyword':keyword,'pageIndex':number,'pageSize':20,'language':'zh-cn','area':'cn'})
            posts=data.get('Posts')
            if not isinstance(posts,list) or type(data.get('Count')) is not int:
                raise RuntimeError('腾讯列表字段已变化，保留已读取职位')
            batch=[]
            for post in posts:
                identity=str(post.get('PostId',''))
                if not identity or identity in seen or not post.get('RecruitPostName'):continue
                seen.add(identity)
                job={'external_id':identity,'company':'腾讯','title':post['RecruitPostName'],'location':post.get('LocationName',''),
                     'department':' / '.join(filter(None,[post.get('BGName'),post.get('ProductName'),post.get('CategoryName')])),
                     'experience':post.get('RequireWorkYearsName',''),'description':post.get('Responsibility',''),
                     'description_kind':'listing','url':ROOT+'/jobdesc.html?'+urlencode({'postId':identity})}
                jobs.append(job);batch.append(job)
            publish(batch,'listing');report(f'腾讯第 {number} 页，已读取 {len(jobs)} 条；原站匹配约 {data["Count"]} 条，最多10页')
            if number*20>=data['Count'] or not posts:break
    publish(jobs,'listing_complete')
    completed=set(resume.get('completed_details',[])) if resume else set()
    # The default list already contains responsibilities. Fetch full requirements
    # for explicit keyword collections, with the same 100-detail budget as ATS.
    for index,job in enumerate(jobs[:100] if keywords else []):
        enabled()
        cached=(detail_cache or {}).get(job['external_id'])
        if cached or job['external_id'] in completed:
            if cached:job.update({k:cached[k] for k in ['description','description_kind','detail_fetched_at']})
            publish([job],'detail');continue
        detail=public_data(page,'ByPostId',{'postId':job['external_id'],'language':'zh-cn'})
        if str(detail.get('PostId',''))!=job['external_id']:
            raise RuntimeError('腾讯详情职位标识不一致，已保留列表')
        description='岗位职责\n'+str(detail.get('Responsibility',''))+'\n\n任职要求\n'+str(detail.get('Requirement',''))
        job.update(description=description[:30000],description_kind='full',detail_fetched_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        publish([job],'detail');report(f'已处理腾讯详情 {index+1}/{min(len(jobs),100)}')
    return jobs
