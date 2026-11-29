"""China-scoped official careers pages; geography comes from location fields."""
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlencode, urlsplit

from .base import AuthRequired, CollectionStopped, RateLimited, check_auth, navigate
from .enterprise import plain, request_json

from ..geography import CITY_NAMES


def china_location(value):
    return bool(re.search(r'(?<![A-Za-z])(?:China|CN|中国)(?![A-Za-z])', value, re.I))


def location_label(value):
    cities=[chinese for english,chinese in CITY_NAMES.items() if re.search(r'(?<![A-Za-z])'+re.escape(english)+r'(?![A-Za-z])',value,re.I)]
    return ' / '.join(dict.fromkeys([*cities,value]))


def load_lenovo(page,url,source):
    # These pages are server-rendered. External marketing scripts sometimes stall
    # DOMContentLoaded even after all job rows have arrived; parse the response DOM.
    response=page.request.get(url,timeout=30000)
    if response.status==429:raise RateLimited('联想来源返回 HTTP 429，已停止本轮访问')
    if response.status in (401,403):raise AuthRequired('联想来源要求人工验证')
    if not response.ok:raise RuntimeError(f'联想来源返回 HTTP {response.status}')
    if urlsplit(response.url).hostname!='jobs.lenovo.com' or '/careers/' not in urlsplit(response.url).path:
        raise RuntimeError('联想来源跳转到非职位页面')
    content=re.sub(r'<script\b[^>]*>.*?</script\s*>','',response.text(),flags=re.S|re.I)
    content=re.sub(r'<link\b[^>]*>|<img\b[^>]*>|<iframe\b[^>]*>.*?</iframe\s*>','',content,flags=re.S|re.I)
    page.set_content(content,wait_until='domcontentloaded',timeout=10000)
    check_auth(page,source)


def listing_rows(page, kind):
    if kind=='google':
        return page.locator('li:has(h3):has(a[href*="jobs/results/"])').evaluate_all('''els=>els.map(e=>({
          title:e.querySelector('h3')?.innerText||'',url:e.querySelector('a[href*="jobs/results/"]')?.href||'',
          location:[...e.querySelectorAll('.r0wTof')].map(n=>n.innerText.replace(/^;\\s*/, '')).filter(Boolean).filter((v,i,a)=>a.indexOf(v)===i).join(' / '),
          department:e.querySelector('.RP7SMd span')?.innerText||'',description:e.querySelector('.Xsxa1e')?.innerText||''
        }))''')
    return page.locator('article.article--result').evaluate_all('''els=>els.map(e=>({
      title:e.querySelector('h3 a')?.innerText.trim()||'',url:e.querySelector('h3 a')?.href||'',
      location:e.querySelector('.article__header__text__subtitle span')?.innerText.trim()||'',
      department:e.querySelector('.article__header__text>.paragraph')?.innerText.trim()||'',description:''
    }))''')


def make_job(source,row):
    match=re.search(r'/results/(\d+)-|/JobDetail/(?:[^/]+/)?(\d+)(?:[/?#]|$)',row['url'])
    if not match or not row['title']:raise RuntimeError('国际公司职位标识或标题缺失，保留已采集结果')
    return {'external_id':next(v for v in match.groups() if v),'company':source['company'],
            'title':row['title'],'url':row['url'].split('?',1)[0],
            'location':location_label(' / '.join(part for part in row['location'].split(' / ') if china_location(part))),'department':row['department'],
            'description':row['description'],'description_kind':'listing'}


def collect(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    kind=source['adapter'];resumed=bool(resume and resume.get('listing_complete'))
    jobs=list(resume.get('jobs',[])) if resumed else [];seen={j['external_id'] for j in jobs}
    def enabled():
        if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
    def publish(rows,phase):
        if on_batch:on_batch(rows,phase)
    for keyword in [] if resumed else keywords or ['']:
        url=source['url'] if kind=='google' else 'https://jobs.lenovo.com/en_US/careers/SearchJobs/'+quote(('China '+keyword).strip(),safe='')
        visited=set()
        for number in range(1,11):
            enabled()
            if kind=='google':url=source['url'].split('?',1)[0]+'?'+urlencode({'location':'China','q':keyword,'page':number})
            if url in visited:break
            visited.add(url)
            if kind=='lenovo':load_lenovo(page,url,source)
            else:navigate(page,url,source)
            selector='li:has(h3):has(a[href*="jobs/results/"])' if kind=='google' else 'article.article--result'
            try:page.locator(selector).first.wait_for(timeout=12000)
            except Exception:
                check_auth(page,source)
                if re.search(r'0 jobs matched|0 jobs|No (?:jobs|results|positions)',page.locator('body').inner_text(),re.I):break
                raise RuntimeError('中国区职位列表未加载，请检查网络或原站结构') from None
            rows=listing_rows(page,kind);batch=[]
            for row in rows:
                if not china_location(row['location']):continue
                job=make_job(source,row)
                if job['external_id'] in seen:continue
                seen.add(job['external_id']);jobs.append(job);batch.append(job)
            publish(batch,'listing')
            if progress:progress(f'{source["company"]}中国区第 {number} 页，已读取 {len(jobs)} 条；每词最多10页',len(jobs))
            if kind=='google':
                total=re.search(r'([\d,]+) jobs matched',page.locator('body').inner_text())
                if not total:raise RuntimeError('谷歌职位总数字段已变化，已读取职位保留')
                if number*20>=int(total.group(1).replace(',','')):break
            else:
                next_link=page.locator('a.paginationNextLink').first
                if not next_link.count():break
                url=next_link.get_attribute('href')
                if urlsplit(url).hostname!='jobs.lenovo.com' or '/careers/SearchJobs/' not in urlsplit(url).path:
                    raise RuntimeError('联想分页地址与来源不一致')
    if not resumed:publish(jobs,'listing_complete')
    completed=set((resume or {}).get('completed_details',[]));detail_cache=detail_cache or {}
    for index,job in enumerate(jobs[:100] if keywords else jobs[:40]):
        enabled();cached=detail_cache.get(job['external_id'])
        if cached:job.update({key:cached[key] for key in ['description','description_kind','detail_fetched_at']})
        elif job['external_id'] not in completed:
            detail=page.context.new_page()
            try:
                if kind=='lenovo':load_lenovo(detail,job['url'],source)
                else:navigate(detail,job['url'],source,timeout=30000)
                if kind=='google':
                    detail.get_by_role('heading',name='Minimum qualifications:',exact=True).wait_for(timeout=10000)
                    sections=detail.locator('h3').evaluate_all('''els=>els.filter(e=>['Minimum qualifications:','About the job','Responsibilities'].includes(e.textContent.trim())).map(e=>e.parentElement.innerText)''')
                    text='\n\n'.join(dict.fromkeys(sections)) if len(sections)>=2 else ''
                else:
                    section=detail.locator('article').filter(has=detail.get_by_role('heading',name='Description and Requirements',exact=True)).first
                    text=section.locator('.article__content').inner_text(timeout=10000)
                if text:
                    job.update(description=text[:30000],description_kind='full',detail_fetched_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
            except (AuthRequired,RateLimited):raise
            except Exception:check_auth(detail,source)
            finally:detail.close()
        publish([job],'detail')
        if progress:progress(f'{source["company"]}中国区详情 {index+1}/{min(len(jobs),100 if keywords else 40)}',len(jobs))
    return jobs


def collect_workday(page,source,companies,check_enabled,keywords=(),progress=None,on_batch=None,resume=None,detail_cache=None):
    root=source['api_root'];jobs=list((resume or {}).get('jobs',[])) if (resume or {}).get('listing_complete') else []
    seen={j['external_id'] for j in jobs}
    def enabled():
        if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
    def publish(rows,phase):
        if on_batch:on_batch(rows,phase)
    # Resolve China's current facet identifier from the official response, rather than hard-code it.
    if not (resume or {}).get('listing_complete'):
        enabled();initial=request_json(page,root+'/jobs',body={'appliedFacets':{},'limit':20,'offset':0,'searchText':''})
        def country_facet(facets):
            for facet in facets:
                if facet.get('facetParameter'):
                    for value in facet.get('values',[]):
                        if value.get('descriptor')=='China':return {facet['facetParameter']:[value['id']]}
                nested=country_facet([v for v in facet.get('values',[]) if 'facetParameter' in v])
                if nested:return nested
        facets=country_facet(initial.get('facets',[]))
        if not facets:raise RuntimeError('来源未提供中国区筛选项，已停止采集')
        detail_reads=0
        for keyword in keywords or ['']:
            for number in range(1 if source.get('_native_search') else 10):
                enabled();data=request_json(page,root+'/jobs',body={'appliedFacets':facets,'limit':20,'offset':number*20,'searchText':keyword})
                if not isinstance(data.get('jobPostings'),list) or type(data.get('total')) is not int:raise RuntimeError('Workday 职位列表字段已变化')
                batch=[]
                for row in data['jobPostings']:
                    enabled();path=row.get('externalPath','')
                    if not path.startswith('/job/'):raise RuntimeError('Workday 职位路径已变化')
                    # Workday adds a posting revision suffix, e.g. _JR2027480-1.
                    identity=re.sub(r'-\d+$','',path.rsplit('_',1)[-1])
                    if identity in seen:continue
                    if source.get('_native_search') and china_location(row.get('locationsText','')):
                        job={'external_id':identity,'company':source['company'],'title':plain(row.get('title')),
                             'url':source['url'].split('?',1)[0]+path,'location':location_label(row['locationsText']),
                             'department':'','description':'','description_kind':'listing'}
                        if not job['title']:raise RuntimeError('Workday 职位标题缺失')
                        seen.add(identity);jobs.append(job);batch.append(job);publish([job],'listing');continue
                    if source.get('_native_search') and detail_reads>=3:continue
                    # Details supply all locations for cards labelled "Multiple Locations".
                    detail_reads+=1
                    info=request_json(page,root+path).get('jobPostingInfo',{})
                    if info.get('jobReqId')!=identity:raise RuntimeError('Workday 职位详情标识不一致')
                    primary=info.get('location','')
                    country=info.get('country') or (info.get('jobRequisitionLocation') or {}).get('country') or {}
                    primary_china=country.get('descriptor')=='China' or country.get('alpha2Code')=='CN'
                    locations=[primary] if china_location(primary) or (primary_china and primary and not re.fullmatch(r'\d+ Locations|Multiple Locations',primary,re.I)) else []
                    for value in info.get('additionalLocations') or []:
                        label=value.get('descriptor','') if isinstance(value,dict) else str(value)
                        if china_location(label):locations.append(label)
                    if not locations:continue
                    text=plain(info.get('jobDescription'))
                    job={'external_id':identity,'company':source['company'],'title':plain(info.get('title')),
                         'url':source['url'].split('?',1)[0]+path,'location':location_label(' / '.join(locations)),
                         'department':'','description':text[:30000],'description_kind':'full' if text else 'listing'}
                    if text:job['detail_fetched_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
                    seen.add(identity);jobs.append(job);batch.append(job);publish([job],'detail')
                publish(batch,'listing')
                if progress:progress(f'{source["company"]}中国区第 {number+1} 页，已读取 {len(jobs)} 条；每词最多200条',len(jobs))
                if not data['jobPostings'] or (number+1)*20>=data['total']:break
        publish(jobs,'listing_complete')
    return jobs
