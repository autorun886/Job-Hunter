from datetime import datetime, timezone
from .base import AuthRequired, CollectionStopped, RateLimited, check_auth, navigate


def collect(page, source, companies, check_enabled, keywords=(), progress=None, on_batch=None, resume=None, detail_cache=None):
    """Returns observed postings only. Missing postings never imply closure."""
    sid = source["id"]
    resumed=bool(resume and resume.get('listing_complete'))
    jobs=list(resume.get('jobs',[])) if resumed else []
    seen={j['url'] for j in jobs}
    completed=set(resume.get('completed_details',[])) if resume else set()
    detail_cache=detail_cache or {}
    def publish(rows,phase):
        if on_batch:
            on_batch(rows,phase)
    def report(message):
        if progress:
            progress(message,len(jobs))
    items=[]
    if not resumed:
        navigate(page, source['url'], source)
        try:
            page.locator('a[href*="#/job/"]').first.wait_for(timeout=20000)
        except Exception:
            check_auth(page, source)
            raise
        items = page.locator('a[href*="#/job/"]').evaluate_all("els => els.map(a => ({url:a.href,title:a.querySelector('h2')?.innerText || '',text:a.innerText}))")
    for item in items:
        if not item["title"]:
            continue
        metadata = item["text"].replace(item["title"], "", 1).strip()
        department = metadata
        for city in ["北京市", "杭州市", "乌兰察布市"]:
            department = department.replace(city, "")
        jobs.append({"external_id": item["url"].split("#/job/")[-1], "company": "DeepSeek", "title": item["title"], "description": "",'description_kind':'listing', "department": department.strip(), "location": " ".join(c for c in ["北京市", "杭州市", "乌兰察布市"] if c in metadata), "url": item["url"]})
    publish(jobs,'listing_complete')
    if source.get('_inventory_search'):
        # A visible pagination control means this DOM list is not a full inventory.
        if not page.locator('button[aria-label="Next Page"], [class*="pagination"], [class*="Pagination"]').count():
            publish(jobs,'snapshot_complete')
    # Follow each observed link to make description regex useful, without submitting applications.
    report(f'已读取 {len(jobs)} 条列表，正在补充详情')
    candidates=[job for job in jobs if job.get('description_kind')!='full'][:20] if source.get('_inventory_search') else jobs
    for index,job in enumerate(candidates):
        if not check_enabled():
            raise CollectionStopped("来源或公司已取消，任务停止")
        cached=detail_cache.get(job['external_id'])
        if job['external_id'] in completed or cached:
            if cached:
                job.update({k:cached[k] for k in ['description','description_kind','detail_fetched_at']})
            publish([job],'detail');report(f'已复用详情 {index+1}/{len(jobs)}');continue
        detail = page.context.new_page()
        try:
            navigate(detail, job['url'], source, timeout=30000)
            detail.get_by_text("职位描述", exact=False).first.wait_for(timeout=10000)
            text = detail.locator("body").inner_text()
            start = text.find("职位描述")
            job["description"] = text[start:].split("\n职位信息", 1)[0][:30000] if start >= 0 else ""
            if job['description']:
                job['description_kind']='full';job['detail_fetched_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
        except (AuthRequired, RateLimited):
            raise
        except Exception:
            check_auth(detail, source)
            pass  # Listing remains useful; missing description is visible in the UI.
        finally:
            detail.close()
        if not check_enabled():
            raise CollectionStopped('采集已取消，已读取的列表与详情已保留')
        publish([job],'detail')
        report(f'已处理详情 {index+1}/{len(jobs)}')
    return jobs

