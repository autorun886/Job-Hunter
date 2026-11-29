"""Read Moka's public job cards and details through the rendered website."""
import re
from datetime import datetime, timezone

from .base import AuthRequired, CollectionStopped, RateLimited, check_auth, navigate

# Latest-job widgets can precede the list and stay unchanged across pages.
# Only the actual cards have the title element used by this adapter.
CARDS = 'a[href*="#/job/"]:has([class*="title-"])'
EXTRACT = '''els => els.map(a => ({url:a.href,
 title:a.querySelector('[class*="title-"]')?.innerText || '',
 metadata:a.querySelector('[class^="info-"]')?.innerText || '',
 description:a.querySelector('[class^="job-description-"]')?.innerText || ''}))'''


def collect(page, source, companies, check_enabled, keywords=(), progress=None, on_batch=None, resume=None, detail_cache=None):
    jobs=list(resume.get('jobs',[])) if resume and resume.get('listing_complete') else []
    seen={j['external_id'] for j in jobs}
    def publish(rows,phase):
        if on_batch:on_batch(rows,phase)
    def report(text):
        if progress:progress(text,len(jobs))
    def enabled():
        if not check_enabled():raise CollectionStopped('采集已取消；已读取职位保留')
    if not (resume and resume.get('listing_complete')):
        # Each portal has its own filters; search the observed public list locally.
        navigate(page,source['url'],source)
        try:
            page.wait_for_function('''() => [...document.querySelectorAll('a[href*="#/job/"]')].some(a=>a.querySelector('[class*="title-"]')?.innerText?.trim())''',timeout=20000)
        except Exception:
            check_auth(page,source)
            raise RuntimeError('未识别到 Moka 职位列表，保留历史数据') from None
        page_limit=100 if source.get('_inventory_search') else 10
        exhausted=False
        for number in range(page_limit):
            enabled();check_auth(page,source)
            rows=page.locator(CARDS).evaluate_all(EXTRACT)
            batch=[]
            for row in rows:
                identity=row['url'].split('#/job/')[-1].split('?')[0]
                if identity in seen or not row['title']:continue
                seen.add(identity)
                locations=list(dict.fromkeys(re.findall(r'北京(?:市)?|上海(?:市)?|深圳(?:市)?|杭州(?:市)?|广州(?:市)?|成都(?:市)?|武汉(?:市)?|南京(?:市)?|苏州(?:市)?|香港|新加坡|美国',row['metadata'])))
                job={'external_id':identity,'company':source['company'],'title':row['title'],'location':' '.join(locations),
                     'department':' '.join(dict.fromkeys(row['metadata'].split())), 'description':row['description'],
                     'description_kind':'listing','listing_description':row['description'],'url':row['url'],
                     'recruitment_label':row['metadata']}
                jobs.append(job);batch.append(job)
            publish(batch,'listing');report(f'已读取 Moka 第 {number+1} 页，共 {len(jobs)} 条；原站关键词范围：公开列表')
            next_button=page.locator('button[class*="Pagination-forward"]').first
            if not next_button.count() or not next_button.is_visible() or not next_button.is_enabled():
                exhausted=True
                break
            if not batch or number==page_limit-1:break
            previous=rows[0]['url'] if rows else ''
            enabled();next_button.click(timeout=10000)
            try:
                page.wait_for_function('''([selector,previous])=>{ const a=document.querySelector(selector); return a?.href && a.href!==previous && a.querySelector('[class*="title-"]')?.innerText?.trim(); }''',arg=[CARDS,previous],timeout=15000)
            except Exception:
                check_auth(page,source)
                raise RuntimeError('Moka 翻页尚未确认，已保留部分结果') from None
        publish(jobs,'listing_complete')
        if source.get('_inventory_search') and exhausted:publish(jobs,'snapshot_complete')
    # Moka's portals have different keyword controls: retain all observed rows so
    # unrelated collection keywords never silently narrow the local database.
    candidates=[j for j in jobs if j.get('description_kind')!='full'][:20] if source.get('_inventory_search') else [j for j in jobs if any(k.casefold() in (j['title']+' '+j['description']).casefold() for k in keywords)]
    completed=set(resume.get('completed_details',[])) if resume else set()
    for index,job in enumerate(candidates[:100]):
        enabled()
        cached=(detail_cache or {}).get(job['external_id'])
        if cached or job['external_id'] in completed:
            if cached:job.update({k:cached[k] for k in ['description','description_kind','detail_fetched_at']})
            publish([job],'detail');continue
        detail=page.context.new_page()
        try:
            navigate(detail,job['url'],source,timeout=30000)
            container=detail.locator('[class^="job-description-"]').first
            container.wait_for(timeout=15000)
            description=container.inner_text()[:30000]
            if description:
                job.update(description=description,description_kind='full',detail_fetched_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        except (AuthRequired,RateLimited):raise
        except Exception:check_auth(detail,source)
        finally:detail.close()
        publish([job],'detail');report(f'已处理 Moka 详情 {index+1}/{min(len(candidates),100)}，列表共 {len(jobs)} 条')
    return jobs
