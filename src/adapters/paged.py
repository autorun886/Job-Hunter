import hashlib
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from ..domain import BUSINESS_UNITS, COMPANY_ALIASES
from .base import AuthRequired, CollectionStopped, RateLimited, check_auth, navigate


def collect(page, source, companies, check_enabled, keywords=(), progress=None, on_batch=None, resume=None, detail_cache=None):
    """Returns observed postings only. Missing postings never imply closure."""
    sid = source["id"]
    is_feishu = source.get("adapter") in {"bytedance", "feishu"} or sid == "bytedance"
    official_company=source.get('company') or ('字节跳动' if sid=='bytedance' else None)
    if is_feishu and not official_company:
        raise ValueError('官网来源需配置准确的所属公司')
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
    indexed=list(dict.fromkeys(BUSINESS_UNITS[c][0] if c in BUSINESS_UNITS else c for c in companies))
    scopes = [] if resumed else [(None, k) for k in (keywords or [''])] if is_feishu else [(c, k) for c in indexed for k in (keywords or [''])]
    for company, keyword in scopes:
        if not check_enabled():
            raise CollectionStopped("来源已取消，任务停止")
        url = source['url'] + ('?' + urlencode({'keywords': keyword}) if keyword else '') if is_feishu else f'https://www.zhipin.com/web/geek/job?query={quote(" ".join(filter(None, [company, keyword])))}'
        if source['login']:
            page.wait_for_timeout(1000)
            if not check_enabled():
                raise CollectionStopped('采集已取消')
        navigate(page, url, source)
        report(f'正在等待职位列表，关键词：{keyword or "默认列表"}')
        selector = 'a[href*="/position/"][href*="/detail"]' if is_feishu else '.job-card-wrapper'
        try:
            page.locator(selector).first.wait_for(timeout=20000)
        except Exception:
            check_auth(page, source)
            raise RuntimeError("未识别到职位列表；可能页面结构变更或需要人工验证") from None
        check_auth(page, source)
        page_limit=100 if source.get('_inventory_search') else 10
        exhausted=False
        for page_number in range(page_limit):
            if not check_enabled():
                raise CollectionStopped("来源已取消，任务停止")
            if is_feishu:
                items = page.locator(selector).evaluate_all("els => els.map(a => ({url:a.href,title:a.querySelector('.positionItem-title-text,h2,h3,[class*=title]')?.innerText || a.innerText.split('\\n')[0],location:a.querySelector('.positionItem-subTitle > span')?.innerText || '',department:a.querySelector('[class*=infoText-category]')?.innerText || '',description:a.querySelector('.positionItem-jobDesc')?.innerText || '',recruitment_label:a.querySelector('.positionItem-subTitle')?.innerText || '',text:a.innerText}))")
            else:
                items = page.locator(selector).evaluate_all("els => els.map(a => ({url:a.querySelector('a[href*=job_detail]')?.href || '',title:a.querySelector('.job-name')?.innerText || '',company:a.querySelector('.company-name')?.innerText || '',location:a.querySelector('.job-area')?.innerText || '',salary:a.querySelector('.salary')?.innerText || '',text:a.innerText}))")
            new = 0
            batch=[]
            for item in items:
                if not item["url"] or not item["title"] or item["url"] in seen:
                    continue
                actual_company = official_company if is_feishu else COMPANY_ALIASES.get(item["company"].strip().casefold(),item['company'].strip())
                if sid == "boss" and actual_company.casefold() != company.casefold():
                    continue  # Never assign a keyword-search result to the requested company by assumption.
                seen.add(item["url"])
                new += 1
                job={"external_id": hashlib.sha256(item["url"].split("?")[0].encode()).hexdigest(), "company": actual_company, "title": item["title"], "description": item.get("description", ""),'description_kind':'listing', 'listing_description':item.get('description',''), "department": item.get("department", ""), "location": item.get("location", ""), "salary": item.get("salary", ""), "url": item["url"], "listing_text": item["text"], "recruitment_label": item.get("recruitment_label", "")}
                jobs.append(job);batch.append(job)
            publish(batch,'listing')
            report(f'已读取第 {page_number+1} 页，累计 {len(jobs)} 条，关键词：{keyword or "默认列表"}')
            next_button = page.locator('button[aria-label="Next Page"], .atsx-pagination-next:not([aria-disabled="true"]), .ats-pagination-next:not(.ats-pagination-disabled), .options-pages a.next').first
            if not next_button.count() or not next_button.is_visible() or not next_button.is_enabled():
                exhausted=True
                break
            if not new or page_number==page_limit-1:break
            previous = items[0]['url'] if items else ''
            report(f'正在翻至第 {page_number+2} 页')
            # Optional recruitment-assistant onboarding can cover the pagination.
            # Dismiss only its explicit "later" action; authentication stays manual.
            later = page.get_by_text('稍后再说', exact=True)
            if later.count() and later.first.is_visible():
                later.first.click(timeout=5000)
            try:
                if source['login']:
                    page.wait_for_timeout(1000)
                    if not check_enabled():
                        raise CollectionStopped('采集已取消')
                next_button.click(timeout=10000)
            except CollectionStopped:
                raise
            except Exception as exc:
                blockers=[line.strip() for line in str(exc).splitlines() if 'intercepts pointer events' in line]
                reason=' '.join(blockers[-2:])[:300] if blockers else str(exc).splitlines()[0]
                raise RuntimeError(f'翻页按钮点击失败：{reason}') from None
            try:
                page.wait_for_function("([selector, previous]) => { const el=document.querySelector(selector); const link=el?.matches('a')?el:el?.querySelector('a[href*=job_detail]'); return link?.href && link.href!==previous; }", arg=[selector, previous], timeout=15000)
            except Exception:
                check_auth(page, source)
                raise RuntimeError('翻页后列表尚未就绪，本轮未确认完整，请重试') from None
            check_auth(page, source)
    if not jobs:
        raise RuntimeError("本轮没有确认匹配的职位，保留历史记录；请检查公司名称与页面状态")
    publish(jobs,'listing_complete')
    if source.get('_inventory_search') and exhausted:publish(jobs,'snapshot_complete')
    if is_feishu and (keywords or source.get('_inventory_search')):
        candidates=[job for job in jobs if job.get('description_kind')!='full'][:20] if source.get('_inventory_search') else jobs[:100]
        for index,job in enumerate(candidates):
            if not check_enabled():
                raise CollectionStopped('来源或公司已取消，任务停止')
            cached=detail_cache.get(job['external_id'])
            if job['external_id'] in completed or cached:
                if cached:
                    job.update({k:cached[k] for k in ['description','description_kind','detail_fetched_at']})
                publish([job],'detail');report(f'已复用详情 {index+1}/{min(len(jobs),100)}');continue
            detail = page.context.new_page()
            try:
                navigate(detail, job['url'], source, timeout=30000)
                detail.locator('.jobDetail .block-content').first.wait_for(timeout=15000)
                job['description'] = '\n\n'.join(detail.locator('.jobDetail .block-title, .jobDetail .block-content').all_inner_texts())[:30000]
                job['description_kind']='full';job['detail_fetched_at']=datetime.now(timezone.utc).isoformat(timespec='seconds')
            except (AuthRequired, RateLimited):
                raise
            except Exception:
                check_auth(detail, source)
                # Keep the observed listing description; never substitute recommended jobs.
            finally:
                detail.close()
            if not check_enabled():
                raise CollectionStopped('采集已取消，已读取的列表与详情已保留')
            publish([job],'detail')
            report(f'已处理详情 {index+1}/{min(len(jobs),100)}，列表共 {len(jobs)} 条')
    return jobs
