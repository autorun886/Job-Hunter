"""Apple's public server-rendered search state, scoped to China Mainland."""
import json
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlencode, urlsplit

from .base import AuthRequired, CollectionStopped, RateLimited
from .enterprise import plain
from .international import location_label


def hydration(content):
    match=re.search(r'window\.__staticRouterHydrationData\s*=\s*JSON\.parse\(("(?:\\.|[^"\\])*")\)',content)
    if not match:raise RuntimeError('苹果招聘页面数据结构已变化')
    # Decode JSON strings only; never execute the page's JavaScript.
    return json.loads(json.loads(match.group(1))).get('loaderData',{})


def fetch(page,url):
    response=page.request.get(url,timeout=30000)
    if response.status==429:raise RateLimited('苹果来源返回 HTTP 429，已暂停本轮采集')
    if response.status in (401,403):raise AuthRequired('苹果来源要求人工验证')
    if not response.ok:raise RuntimeError(f'苹果来源返回 HTTP {response.status}')
    if urlsplit(response.url).hostname!='jobs.apple.com':raise RuntimeError('苹果来源跳转到非招聘网站')
    return hydration(response.text())


def location(locations):
    return ' / '.join(dict.fromkeys(location_label(plain(row.get('name') or row.get('city') or '中国内地')) for row in locations if row.get('countryID')=='iso-country-CHN'))


def parse(source,row):
    identity=str(row.get('id') or '');position=str(row.get('positionId') or '')
    if not identity or not position or not row.get('postingTitle'):raise RuntimeError('苹果职位编号或标题缺失')
    return {'external_id':identity,'company':source['company'],'title':plain(row['postingTitle']),
            'url':'https://jobs.apple.com/zh-cn/details/'+quote(position,safe='')+'/'+quote(row.get('transformedPostingTitle') or '',safe=''),
            'location':location(row.get('locations') or []),'department':plain((row.get('team') or {}).get('teamName')),
            'description':plain(row.get('jobSummary'))[:30000],'description_kind':'listing'}


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    resumed=bool((resume or {}).get('listing_complete'));jobs=list((resume or {}).get('jobs',[])) if resumed else []
    seen={j['external_id'] for j in jobs}
    def enabled():
        if not check_enabled():raise CollectionStopped('苹果采集已取消；已读取职位保留')
    def publish(rows,phase):
        if on_batch:on_batch(rows,phase)
    for keyword in [] if resumed else keywords or ['']:
        for number in range(1,101 if source.get('_inventory_search') else 11):
            enabled();data=fetch(page,source['url'].split('?',1)[0]+'?'+urlencode({'location':'china-CHNC','search':keyword,'page':number})).get('search',{})
            if not isinstance(data.get('searchResults'),list) or type(data.get('totalRecords')) is not int:raise RuntimeError('苹果职位列表字段已变化')
            if source.get('_inventory_search'):
                from ..retrieval import SNAPSHOT_LIMIT, InventoryLimitReached
                if data['totalRecords']>SNAPSHOT_LIMIT:raise InventoryLimitReached(jobs,data['totalRecords'])
            batch=[]
            for row in data['searchResults']:
                job=parse(source,row)
                if not job['location'] or job['external_id'] in seen:continue
                seen.add(job['external_id']);jobs.append(job);batch.append(job)
            publish(batch,'listing')
            if progress:progress(f'苹果中国区第 {number} 页，已读取 {len(jobs)} 条；每词最多10页',len(jobs))
            if not data['searchResults'] or number*20>=data['totalRecords']:
                if source.get('_inventory_search'):
                    if len(seen)!=data['totalRecords']:raise RuntimeError('苹果列表数量与官网总数不一致，保留旧快照')
                    publish(jobs,'snapshot_complete')
                break
    if not resumed:publish(jobs,'listing_complete')
    completed=set((resume or {}).get('completed_details',[]));detail_cache=detail_cache or {}
    candidates=[job for job in jobs if job.get('description_kind')!='full'][:20] if source.get('_inventory_search') else jobs[:100] if keywords else jobs[:40]
    for index,job in enumerate(candidates):
        enabled();cached=detail_cache.get(job['external_id'])
        if cached:job.update({key:cached[key] for key in ['description','description_kind','detail_fetched_at']})
        elif job['external_id'] not in completed:
            try:
                info=fetch(page,job['url']).get('jobDetails',{}).get('jobsData',{})
                position=job['url'].split('/details/',1)[1].split('/',1)[0]
                if str(info.get('jobNumber'))!=position:raise RuntimeError('苹果职位详情编号不一致')
                parts=[plain(info.get(key)) for key in ['jobSummary','description','responsibilities','minimumQualifications','preferredQualifications','educationAndExperience']]
                if any(parts[1:]):job.update(description='\n\n'.join(v for v in parts if v)[:30000],description_kind='full',detail_fetched_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
            except (AuthRequired,RateLimited):raise
            except Exception as exc:
                if progress:progress(f'苹果部分详情暂未补齐，保留列表：{str(exc).splitlines()[0][:100]}',len(jobs))
        publish([job],'detail')
        if progress:progress(f'苹果中国区详情 {index+1}/{min(len(jobs),100 if keywords else 40)}；已读取 {len(jobs)} 条列表',len(jobs))
    return jobs
