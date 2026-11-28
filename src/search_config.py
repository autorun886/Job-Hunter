"""One normalization interface for web, API, saved plans and subscriptions."""
import copy
import json
from datetime import datetime, timezone

from .cache import ResultCache
from .catalog import COMPANIES, DEFAULTS, REVERSE_RULES, SOURCES
from .domain import COMPANY_ALIASES, SOURCE_ALIASES, automatic_sources
from .requirements import EDUCATIONS, EXPERIENCES
from .recruitment import TYPES, SEASONS
from .matching import CATEGORIES
from .rules import evaluate

VALIDATION_CACHE=ResultCache(max_entries=128,max_bytes=256*1024,ttl=600)
WORKFLOW_STATUSES={'new','researching','applied','interviewing','closed'}
SEARCH_FIELDS={'companies','sources','query','city','rules','mode','favorite','preset','match_categories','exclude_ignored','only_new','since','workflow_status','query_mode','sort','collection_keywords'}
SEARCH_FIELDS.update({'source_mode','disabled_sources','platform_sources','education','experience','include_unspecified'})
SEARCH_FIELDS.update({'recruitment_type','recruitment_season'})


def normalize_filters(value):
    if not isinstance(value,dict):
        raise ValueError('筛选配置应为对象')
    result=copy.deepcopy(DEFAULTS)
    result.update({k:v for k,v in value.items() if k in DEFAULTS or k=='favorite'})
    for field,aliases,allowed in [('companies',COMPANY_ALIASES,COMPANIES),('sources',SOURCE_ALIASES,[s['id'] for s in SOURCES])]:
        names=result[field]
        if not isinstance(names,list) or any(not isinstance(n,str) for n in names):
            raise ValueError('公司或来源选择无效')
        names=[aliases.get(n.strip().casefold(),n.strip()) for n in names]
        if any(n not in allowed for n in names):
            raise ValueError('公司或来源选择无效')
        result[field]=list(dict.fromkeys(names))
    source_ids={s['id'] for s in SOURCES}
    for field in ['disabled_sources','platform_sources']:
        if not isinstance(result[field],list) or any(not isinstance(s,str) or s not in source_ids for s in result[field]):
            raise ValueError('网站选择无效')
        result[field]=list(dict.fromkeys(result[field]))
    if not isinstance(result['source_mode'],str) or result['source_mode'] not in {'manual','auto'}:raise ValueError('来源模式无效')
    if result['source_mode']=='auto':result['sources']=automatic_sources(result['companies'],result['disabled_sources'],result['platform_sources'])
    if any(not isinstance(result[k],str) for k in ['education','experience']) or result['education'] not in EDUCATIONS or result['experience'] not in EXPERIENCES:raise ValueError('学历或经验筛选无效')
    for field,allowed in [('recruitment_type',TYPES),('recruitment_season',SEASONS)]:
        if not isinstance(result[field],str) or (result[field] and result[field] not in allowed):raise ValueError('招聘类型或批次筛选无效')
    if type(result['source_ui_version']) is not int or result['source_ui_version'] not in {0,1}:raise ValueError('界面版本无效')
    for field in ['query','city']:
        if not isinstance(result[field],str) or len(result[field])>500:
            raise ValueError('关键词或城市过长')
        result[field]=result[field].strip()
    if type(result['interval_minutes']) is not int or not 5<=result['interval_minutes']<=10080:
        raise ValueError('更新周期应在5分钟至7天之间')
    for field in ['auto_refresh','favorite','exclude_ignored','only_new','include_unspecified']:
        if field in result and type(result[field]) is not bool:
            raise ValueError(f'{field} 应为布尔值')
    keywords=result['collection_keywords']
    if not isinstance(keywords,list) or len(keywords)>10 or any(not isinstance(k,str) or not k.strip() or len(k)>60 for k in keywords):
        raise ValueError('原站采集关键词最多10个，每个1至60字符')
    result['collection_keywords']=list(dict.fromkeys(k.strip() for k in keywords))
    if result['query_mode'] not in {'smart','literal'} or result['sort'] not in {'relevance','recent','company'}:
        raise ValueError('搜索模式或排序方式无效')
    if result['workflow_status'] and result['workflow_status'] not in WORKFLOW_STATUSES:
        raise ValueError('职位处理状态无效')
    if type(result['active_plan_id']) is not int or result['active_plan_id']<0:
        raise ValueError('方案标识无效')
    if not isinstance(result['since'],str):
        raise ValueError('since 应为带时区的ISO时间')
    if result['since']:
        try:
            parsed=datetime.fromisoformat(result['since'].replace('Z','+00:00'))
            if parsed.tzinfo is None:
                raise ValueError()
            result['since']=parsed.astimezone(timezone.utc).isoformat(timespec='seconds')
        except ValueError:
            raise ValueError('since 应为带时区的ISO时间') from None
    if result['preset'] not in {'','reverse'}:
        raise ValueError('可用方案：reverse')
    result['effective_query']=result['query']
    result['query_hint']=''
    if result['query_mode']=='smart' and result['query'] in {'逆向岗','逆向岗位','逆向工程师','逆向工程岗位'} and (result['preset']=='reverse' or not result['rules']):
        result['preset']='reverse'
        result['effective_query']=''
        result['query_hint']='已将职位意图解析为逆向搜索方案；使用 literal 模式可严格匹配原文'
    if result['preset']=='reverse':
        result['rules']=copy.deepcopy(REVERSE_RULES)
        result['mode']='all'
    categories=result['match_categories']
    if not isinstance(categories,list) or any(not isinstance(c,str) or c not in CATEGORIES for c in categories) or (categories and result['preset']!='reverse'):
        raise ValueError('匹配类别需与逆向方案配合使用')
    key=json.dumps([result['rules'],result['mode']],sort_keys=True)
    VALIDATION_CACHE.get(key,lambda:evaluate([],result['rules'],result['mode']))
    return result


def portable_filters(filters):
    """A replayable request, without expanded preset rules or transient UI controls."""
    result={k:copy.deepcopy(filters[k]) for k in SEARCH_FIELDS if k in filters}
    if result.get('preset'):
        result.pop('rules',None)
    else:
        result.pop('preset',None)
        result.pop('match_categories',None)
    return result
