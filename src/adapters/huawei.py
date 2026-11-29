"""Huawei's public careers API, using the official page's runtime configuration."""
from urllib.parse import urlencode

from .base import AuthRequired, CollectionStopped, RateLimited, navigate
from .enterprise import normalize, plain
from .international import china_location, location_label


def request(page,action,body):
    # All runtime header values stay inside the browser; none are logged or saved.
    result=page.evaluate('''async ({action,body})=>{
      const c=window.careerConfigData;
      if(!c?.appId||!c?.tenantId)throw new Error('招聘页面配置尚未加载');
      const root=new URL(c.apiHost);
      if(!root.hostname.endsWith('.huawei.com'))throw new Error('招聘接口域名异常');
      const response=await fetch(c.apiHost+'/recruitmentPosition/pub/'+action+'?X-HW-ID='+encodeURIComponent(c.appId),{
        method:'POST',credentials:'include',headers:{'Content-Type':'application/json','x-hw-id':c.appId,
        'x-jalor-tenantAlias':c.tenantId,'x-language':window.language||'zh_CN','x-Referer':c.referer,
        'x-alb-gray':c.albGray||'','x-csrf-token':c.jalorSecurityToken||''},body:JSON.stringify(body)});
      let data=null;try{data=await response.json()}catch{}
      return {status:response.status,data};
    }''',{'action':action,'body':body})
    if result['status']==429:raise RateLimited('华为来源返回 HTTP 429，已暂停采集')
    if result['status'] in (401,403):raise AuthRequired('华为来源要求认证或人工验证')
    data=result.get('data')
    if result['status']!=200 or not isinstance(data,dict) or data.get('status')!='SUCCESS':raise RuntimeError('华为接口未返回有效职位数据')
    return data.get('data')


def location(encoded,names):
    addresses=str(encoded or '').split(',');labels=str(names or '').split('/')
    return ' / '.join(dict.fromkeys(labels[index].strip() if len(addresses)==len(labels) and labels[index].strip() else location_label(address.replace('\\',' / ')) for index,address in enumerate(addresses) if china_location(address)))


def parse(source,row,intention=None):
    identity=row.get('advertisementId');title=plain(row.get('jobName'))
    if not identity or not title:raise RuntimeError('华为职位编号或标题缺失')
    duty,requirements=row.get('mainBusiness'),row.get('jobRequire')
    address,place=row.get('jobAddress'),row.get('workPlace')
    department=row.get('deptName') or row.get('firstDeptName')
    if intention:
        identity=f'{identity}:{intention["positionIntentionId"]}'
        title+=' · '+plain(intention.get('positionIntention'))
        duty,requirements=intention.get('jobResponsibilities'),intention.get('jobDemand')
        address,place=intention.get('jobPlace'),intention.get('jobPlaceName')
        department=intention.get('deptName') or department
    # A link to the official advertisement remains valid for every direction.
    url='https://career.huawei.com/cn/job-details?'+urlencode({'advertisementId':row['advertisementId']})
    job=normalize(source,row,identity,title,url,duty,requirements,location(address,place),plain(department),experience='')
    job.update(recruitment_type=source['recruitment_type'],recruitment_label=plain(row.get('scenarioName')))
    if '请您详见岗位意向' in job['description']:
        job['description_kind']='listing';job.pop('detail_fetched_at',None)
    return job


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    if (resume or {}).get('listing_complete'):return list(resume.get('jobs',[]))
    jobs=[];seen=set()
    def enabled():
        if not check_enabled():raise CollectionStopped('华为采集已取消；已读取职位保留')
    def publish(rows,phase):
        if on_batch:on_batch(rows,phase)
    enabled();navigate(page,source['url'],source)
    page.wait_for_function('window.careerConfigData?.appId && window.careerConfigData?.tenantId',timeout=15000)
    for keyword in keywords or ['']:
        for number in range(1,11):
            enabled();body={'curPage':number,'pageSize':20,'jobType':source['huawei_job_type'],'keyWord':keyword}
            if source.get('huawei_recruitment_type'):body['recruitmentType']=[source['huawei_recruitment_type']]
            data=request(page,'getJobPage',body)
            if not isinstance(data,dict) or not isinstance(data.get('result'),list) or type((data.get('pageVO') or {}).get('totalRows')) is not int:raise RuntimeError('华为职位列表字段已变化')
            for row in data['result']:
                enabled();base=parse(source,row)
                if not base['location'] or base['external_id'] in seen:continue
                variants=[]
                if source['huawei_job_type']=='CR' and base['description_kind']=='listing':
                    intentions=request(page,'getPositionIntentionList',{'jobId':row['jobId']})
                    if not isinstance(intentions,list):raise RuntimeError('华为岗位方向字段已变化')
                    variants=[parse(source,row,item) for item in intentions if item.get('positionIntentionId')]
                batch=[]
                for job in variants or [base]:
                    if not job['location'] or job['external_id'] in seen:continue
                    seen.add(job['external_id']);jobs.append(job);batch.append(job)
                seen.add(base['external_id']);publish(batch,'listing')
            if progress:progress(f'华为{source["recruitment_type"]}第 {number} 页，已读取 {len(jobs)} 条；每词最多200个岗位入口',len(jobs))
            if not data['result'] or number*20>=data['pageVO']['totalRows']:break
    publish(jobs,'listing_complete')
    return jobs
