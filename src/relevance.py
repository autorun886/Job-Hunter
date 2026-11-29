"""Keyword-first ordering. Regex evidence comes only from the bounded rule worker."""
import re
from datetime import datetime, timezone


def _time(value):
    try:
        date=datetime.fromisoformat(value.replace('Z','+00:00'))
        return (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).timestamp()
    except (ValueError,TypeError,AttributeError):return 0


def _query_tier(job,query):
    if not query:return 0,''
    title=str(job.get('title') or '').casefold().strip()
    if title==query:return 5,'标题与搜索词完全一致'
    if query in title:
        # Literal escaping keeps user regex out of the HTTP process. ASCII
        # boundaries distinguish Java from JavaScript without rejecting either.
        left=r'(?<![a-z0-9_])' if query[0].isascii() and (query[0].isalnum() or query[0]=='_') else ''
        right=r'(?![a-z0-9_])' if query[-1].isascii() and (query[-1].isalnum() or query[-1]=='_') else ''
        if re.search(left+re.escape(query)+right,title):return 4,'标题命中搜索词'
        return 3,'标题包含搜索词片段'
    if query in str(job.get('description') or '').casefold():return 2,'正文命中搜索词'
    if any(query in str(job.get(k) or '').casefold() for k in ['company','department']):return 1,'公司或部门命中搜索词'
    return 0,'未直接命中搜索词'


def rank_jobs(jobs,filters):
    query=str(filters.get('effective_query',filters.get('query','')) or '').casefold().strip()
    ranked=[]
    for job in jobs:
        title_hits=[h for h in job.get('keyword_matches',[]) if h['field']=='title']
        body_hits=[h for h in job.get('keyword_matches',[]) if h['field']=='description']
        title_terms={h['text'].casefold() for h in title_hits}
        terms={h['text'].casefold() for h in title_hits+body_hits}
        rule_tier=5 if any(h['exact'] for h in title_hits) else 4 if title_hits else 2 if body_hits else 0
        tier,reason=_query_tier(job,query)
        if not query:
            tier=rule_tier
            reason='标题命中包含条件' if title_hits else '正文命中包含条件' if body_hits else '未设置岗位关键词，按其他标准排序'
        direction=int(job.get('match_score',0)) if filters.get('preset')=='reverse' else 0
        full=int(job.get('description_kind')=='full')
        fresh=int(job.get('observation_state')=='recently_observed')
        keywords=list({term.casefold():term for term in ([query] if query and tier else [])+[h['text'] for h in title_hits+body_hits]}.values())[:8]
        relevance={'keyword_tier':tier,'reason':reason,'query':query,'matched_keywords':keywords,
                   'title_keyword_count':min(len(title_terms),8),'keyword_count':min(len(terms),8),
                   'direction_score':direction,'detail_complete':bool(full),'recently_observed':bool(fresh)}
        # Lexicographic priorities: secondary criteria can never compensate for
        # a weaker primary keyword match. Repetitions do not increase coverage.
        priority=(tier,rule_tier if query else 0,min(len(title_terms),8),min(len(terms),8),direction,full,fresh,_time(job.get('first_seen')))
        ranked.append((priority,{**job,'relevance':relevance}))
    ranked.sort(key=lambda item:(*[-v for v in item[0]],str(item[1].get('company','')),str(item[1].get('title','')),str(item[1].get('id',''))))
    return [job for _,job in ranked]
