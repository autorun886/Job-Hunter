"""miHoYo public ATS lists and bounded, resumable job detail enrichment."""
from .base import CollectionStopped
from .enterprise import request_json, normalize, plain

ROOT='https://ats.openout.mihoyo.com/ats-portal/v1/job/'


def payload(page,action,body):
    result=request_json(page,ROOT+action,body=body)
    if result.get('code')!=0 or result.get('success') is not True:
        raise RuntimeError('米哈游来源未返回有效职位数据')
    return result.get('data')


def parse(source,row):
    identity=row.get('id')
    locations=' / '.join(dict.fromkeys(plain(a.get('addressDetail')) for a in row.get('addressDetailList') or [] if isinstance(a,dict)))
    job=normalize(source,row,identity,row.get('title'),'https://jobs.mihoyo.com/#/position/'+str(identity),row.get('description') or row.get('jobSummary'),row.get('jobRequire'),locations,plain(row.get('competencyType')))
    job.update(recruitment_type='social',recruitment_label=plain(row.get('projectName') or '社会招聘'))
    return job


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    resumed=bool(resume and resume.get('listing_complete'))
    jobs=list(resume.get('jobs',[])) if resumed else [];seen={j['external_id'] for j in jobs}
    completed=set((resume or {}).get('completed_details',[]));detail_cache=detail_cache or {}
    def enabled():
        if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
    def publish(rows,phase):
        if on_batch:on_batch(rows,phase)
    for keyword in [] if resumed else keywords or ['']:
        for number in range(1,101 if source.get('_inventory_search') else 11):
            enabled();data=payload(page,'list',{'jobName':keyword,'pageNo':number,'pageSize':20,'channelDetailIds':[1],'hireType':0})
            if not isinstance(data,dict) or not isinstance(data.get('list'),list) or type(data.get('total')) is not int:
                raise RuntimeError('米哈游职位列表字段已变化')
            if source.get('_inventory_search'):
                from ..retrieval import SNAPSHOT_LIMIT, InventoryLimitReached
                if data['total']>SNAPSHOT_LIMIT:raise InventoryLimitReached(jobs,data['total'])
            batch=[]
            for row in data['list']:
                if not isinstance(row,dict):raise RuntimeError('米哈游职位条目字段已变化')
                job=parse(source,row)
                if not job['external_id'] or not job['title']:raise RuntimeError('米哈游职位标识或标题缺失')
                if job['external_id'] in seen:continue
                seen.add(job['external_id']);jobs.append(job);batch.append(job)
            publish(batch,'listing')
            if progress:progress(f'米哈游第 {number} 页，已读取 {len(jobs)} 条；每词最多10页',len(jobs))
            if not data['list'] or number*20>=data['total']:
                if source.get('_inventory_search') and len(seen)==data['total']:publish(jobs,'snapshot_complete')
                break

    if not resumed:publish(jobs,'listing_complete')
    # Keyword search is performed by the official API, including description hits.
    candidates=[job for job in jobs if job.get('description_kind')!='full'][:20] if source.get('_inventory_search') else jobs[:100] if keywords else jobs[:40]
    for index,job in enumerate(candidates):
        enabled();identity=job['external_id'];cached=detail_cache.get(identity)
        if cached:
            job.update({k:cached[k] for k in ['description','description_kind','detail_fetched_at']})
        elif identity not in completed:
            data=payload(page,'info',{'id':identity,'channelDetailIds':[1],'hireType':0})
            if not isinstance(data,dict) or str(data.get('id'))!=identity:raise RuntimeError('米哈游详情标识不一致，保留列表数据')
            job.update(parse(source,data))
        publish([job],'detail')
        if progress:progress(f'米哈游详情 {index+1}/{len(candidates)}；已保存 {len(jobs)} 条列表',len(jobs))
    return jobs
