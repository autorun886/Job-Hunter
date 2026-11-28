"""Use the site's normal search and pagination, including its request signing."""
from urllib.parse import parse_qs, urlsplit

from ..domain import normalize_city
from .base import AuthRequired, CollectionStopped, RateLimited, check_auth, navigate
from .enterprise import normalize


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    if resume and resume.get('listing_complete'):return list(resume.get('jobs',[]))
    jobs=[];seen=set()
    def enabled():
        if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
    def matches(response,number,keyword=None):
        parsed=urlsplit(response.url);query=parse_qs(parsed.query)
        return (parsed.netloc=='zhaopin.kuaishou.cn' and parsed.path.endswith('/open/positions/simple')
                and query.get('pageNum')==[str(number)] and query.get('workLocationCode')==['domestic']
                and (keyword is None or query.get('name',[''])==[keyword]))
    def read(action,number,keyword=None):
        enabled()
        try:
            with page.expect_response(lambda r:matches(r,number,keyword),timeout=25000) as pending:action()
        except (AuthRequired,RateLimited,CollectionStopped):raise
        except Exception:
            check_auth(page,source)
            raise RuntimeError('快手页面尚未返回职位列表，已保留先前数据') from None
        response=pending.value
        if response.status==429:raise RateLimited('快手返回 HTTP 429，已停止本轮访问')
        if response.status in (401,403):raise AuthRequired('快手要求人工验证，请核对原站')
        if response.status!=200:raise RuntimeError(f'快手职位列表返回 HTTP {response.status}')
        try:payload=response.json()
        except Exception:raise RuntimeError('快手职位数据格式已变化') from None
        data=payload.get('result') or {}
        if payload.get('code')!=0 or not isinstance(data.get('list'),list) or type(data.get('total')) is not int or type(data.get('pageSize')) is not int or data['pageSize']<=0:
            raise RuntimeError('快手未返回有效职位列表')
        check_auth(page,source)
        return data
    initial=read(lambda:navigate(page,source['url'],source),1)
    for keyword in keywords or ['']:
        if keyword:
            def search():
                field=page.get_by_placeholder('搜索职位',exact=True)
                field.fill(keyword);field.press('Enter')
            data=read(search,1,keyword)
        else:data=initial
        for number in range(1,11):
            enabled();batch=[]
            for row in data['list']:
                identity=str(row.get('id') or '')
                if not identity or identity in seen or not row.get('name'):continue
                seen.add(identity)
                locations=row.get('workLocationsCode') or [row.get('workLocationCode') or '']
                job=normalize(source,row,identity,row['name'],'https://zhaopin.kuaishou.cn/recruit/e/#/official/social/job-info/'+identity,
                    row.get('description'),row.get('positionDemand'),' / '.join(normalize_city(v) for v in locations if isinstance(v,str)),row.get('departmentName') or '')
                jobs.append(job);batch.append(job)
            if on_batch:on_batch(batch,'listing')
            if progress:progress(f'快手页面第 {number} 页，已读取 {len(jobs)} 条；原站匹配 {data["total"]} 条，每词最多10页',len(jobs))
            if number==10 or number*data['pageSize']>=data['total']:break
            next_button=page.locator('.ant-pagination-next:not([aria-disabled="true"]):not(.ant-pagination-disabled)').first
            if not next_button.count():raise RuntimeError('快手分页控件已变化，已保留先前结果')
            data=read(lambda:next_button.click(timeout=10000),number+1,keyword)
    if on_batch:on_batch(jobs,'listing_complete')
    return jobs
