"""Versioned public interface; HTTP clients do not depend on UI state mutations."""
import copy
import json
import re

from .catalog import COMPANIES, DEFAULTS, GROUPS, REVERSE_RULES, SOURCES
from .tasks import TaskConflict
from .discovery import source_readiness, explain_search
from .runtime_info import process_runtime
from .matching import CATEGORIES, classify_reverse
from .search_config import SEARCH_FIELDS, portable_filters
from .storage import now
from .requirements import enrich
from .recommendations import Recommendations
from .public_sector import PublicSector, SOURCES as PUBLIC_SOURCES


class APIError(Exception):
    def __init__(self, status, code, message, details=None):
        super().__init__(message)
        self.status, self.code, self.details = status, code, details


def integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise APIError(400, 'INVALID_ARGUMENT', f'{name} 应为 {minimum} 至 {maximum} 的整数')
    return value


class ExternalAPI:
    def __init__(self, store, tasks, searches, validate):
        self.store, self.tasks, self.searches, self.validate = store, tasks, searches, validate
        self.runtime=process_runtime()
        self.recommendations=Recommendations(store)
        if not hasattr(store,'public_sector'):store.public_sector=PublicSector(store.directory,tasks.browser_slots)
        self.public_sector=store.public_sector

    def filters(self, body, collection=False):
        body=dict(body)
        if 'plan_id' in body and not collection:
            identity=integer(body.pop('plan_id'),'plan_id',1,10_000_000)
            plan=self.store.plan(identity)
            if not plan:
                raise APIError(404,'PLAN_NOT_FOUND','搜索方案不存在')
            stored=dict(plan['filters'])
            if 'rules' in body:
                stored.pop('preset',None);stored.pop('match_categories',None)
            if 'preset' in body:
                stored.pop('rules',None)
            body={**stored,**body}
        allowed = {'companies','sources','collection_keywords'} if collection else SEARCH_FIELDS|{'limit','offset','include_rejected','include_description'}
        unknown = set(body) - allowed
        if unknown:
            raise APIError(400, 'UNKNOWN_FIELDS', '存在未知参数', {'fields': sorted(unknown)})
        settings = self.store.settings()
        base = {**DEFAULTS, 'companies': settings['companies'], 'sources': settings['sources'], 'auto_refresh': False}
        if 'preset' in body:
            if body['preset'] != 'reverse':
                raise APIError(400, 'INVALID_PRESET', '可用方案：reverse')
            if 'rules' in body:
                raise APIError(400, 'INVALID_ARGUMENT', 'preset 与 rules 请择一使用')
            base['rules'] = copy.deepcopy(REVERSE_RULES)
        if 'rules' in body:
            if not isinstance(body['rules'], list):
                raise APIError(400, 'INVALID_ARGUMENT', 'rules 应为数组')
            for rule in body['rules']:
                if not isinstance(rule, dict) or set(rule)-{'field','kind','pattern','ignore_case','multiline'}:
                    raise APIError(400, 'INVALID_ARGUMENT', '规则包含未知字段或格式无效')
                if any(key in rule and type(rule[key]) is not bool for key in ['ignore_case','multiline']):
                    raise APIError(400, 'INVALID_ARGUMENT', '规则选项应为布尔值')
        values={k:v for k,v in body.items() if k in DEFAULTS or k == 'favorite'}
        company_aliases={'bytedance':'字节跳动','深度求索':'DeepSeek','moonshot ai':'月之暗面','moonshot':'月之暗面','zhipu ai':'智谱AI'}
        company_aliases.update({c.casefold():c for c in COMPANIES})
        source_aliases={name.casefold():s['id'] for s in SOURCES for name in [s['id'],s['name'],s['name'].replace(' ','')]}
        source_aliases['字节官网']='bytedance'
        for field,aliases in [('companies',company_aliases),('sources',source_aliases)]:
            if isinstance(values.get(field),list):
                values[field]=[aliases.get(v.strip().casefold(),v.strip()) if isinstance(v,str) else v for v in values[field]]
        base.update(values)
        if 'favorite' in base and type(base['favorite']) is not bool:
            raise APIError(400, 'INVALID_ARGUMENT', 'favorite 应为布尔值')
        return self.validate(base)

    def get(self, path):
        if path=='/api/v1/public-sector':return self.public_sector.state(),200
        match=re.fullmatch(r'/api/v1/public-sector/records/([a-f0-9]{24})',path)
        if match:
            row=next((r for r in self.public_sector.records() if r['id']==match[1]),None)
            if not row:raise APIError(404,'NOT_FOUND','公告或岗位不存在')
            return {'record':row},200
        if path=='/api/v1/search-plans':
            return {'plans':self.store.plans()},200
        if path=='/api/v1/subscriptions':
            return {'subscriptions':self.store.subscriptions()},200
        if path=='/api/v1/notifications':
            return {'notifications':self.store.notifications()},200
        if path=='/api/v1/collections':
            with self.store.connect() as db:
                rows=[dict(r) for r in db.execute('SELECT id,source,started,ended,status,message,count,error_code FROM runs ORDER BY id DESC LIMIT 50')]
            return {'tasks':[{**r,'task_id':r['id'],'terminal':r['ended'] is not None} for r in rows]},200
        if path == '/api/v1/runtime':
            return {'runtime':self.runtime},200
        if path == '/api/v1/health':
            return {'status': 'ok', 'api_version': '1'}, 200
        if path == '/api/v1/openapi.json':
            return openapi(), 200
        if path == '/api/v1/catalog':
            return {'groups': [{'name': name, 'companies': names.split('|')} for name,names in GROUPS], 'company_count': len(COMPANIES), 'presets': {'reverse': REVERSE_RULES}}, 200
        if path == '/api/v1/sources':
            return {'sources': source_readiness(self.store,self.tasks)}, 200
        match = re.fullmatch(r'/api/v1/collections/(\d+)', path)
        if match:
            with self.store.connect() as db:
                row = db.execute('SELECT * FROM runs WHERE id=?', (int(match[1]),)).fetchone()
            if not row:
                raise APIError(404, 'TASK_NOT_FOUND', '采集任务不存在')
            result = dict(row)
            result['request'] = json.loads(result['request'])
            result['task_id'] = result.pop('id')
            result['terminal'] = result['ended'] is not None
            return {'task': result}, 200
        match = re.fullmatch(r'/api/v1/jobs/([a-f0-9]{24})(/similar)?', path)
        if match:
            with self.store.connect() as db:
                row = db.execute('SELECT * FROM jobs WHERE id=?', (match[1],)).fetchone()
            if not row:
                raise APIError(404, 'JOB_NOT_FOUND', '职位不存在')
            if match[2]:
                return {'jobs':self.recommendations.for_job(match[1]),'basis':'本机已保存职位的标题与描述关键词重合，标题权重更高'},200
            return {'job': enrich(dict(row))}, 200
        raise APIError(404, 'NOT_FOUND', '接口路径不存在')

    def post(self, path, body):
        if path=='/api/v1/public-sector/search':return self.public_sector.search(body),200
        if path=='/api/v1/public-sector/settings':return {'settings':self.public_sector.save_settings(body)},200
        if path=='/api/v1/public-sector/collections':
            if set(body)-{'sources'}:raise ValueError('公告采集参数无效')
            return self.public_sector.submit(body.get('sources',self.public_sector.settings()['sources'])),202
        match=re.fullmatch(r'/api/v1/public-sector/records/([a-f0-9]{24})/state',path)
        if match:return self.public_sector.update_record(match[1],body),200
        if path=='/api/v1/search-plans':
            if set(body)-{'name','filters'}:
                raise APIError(400,'UNKNOWN_FIELDS','方案参数无效')
            filters=self.filters(body.get('filters',{}))
            plan=self.store.save_plan(body.get('name',''),portable_filters(filters))
            return {'plan':plan},201
        match=re.fullmatch(r'/api/v1/search-plans/(\d+)/(update|delete)',path)
        if match:
            identity,action=int(match[1]),match[2]
            previous=self.store.plan(identity)
            if not previous:
                raise APIError(404,'PLAN_NOT_FOUND','搜索方案不存在')
            if action=='delete':
                with self.store.connect() as db:
                    # Linked subscriptions retain their last filter snapshot.
                    db.execute('UPDATE subscriptions SET filters=?,plan_id=NULL WHERE plan_id=?',(json.dumps(previous['filters']),identity))
                    db.execute('DELETE FROM search_plans WHERE id=?',(identity,))
                return {'deleted':True},200
            filters=self.filters(body.get('filters',previous['filters']))
            plan=self.store.save_plan(body.get('name',previous['name']),portable_filters(filters),identity)
            return {'plan':plan},200
        if path=='/api/v1/subscriptions':
            identity=body.get('plan_id')
            if identity is not None:
                integer(identity,'plan_id',1,10_000_000)
                plan=self.store.plan(identity)
                if not plan:
                    raise APIError(404,'PLAN_NOT_FOUND','搜索方案不存在')
                filters=self.filters(plan['filters'])
            else:
                filters=self.filters(body.get('filters',{}))
            name=str(body.get('name','')).strip()
            if not name or len(name)>80 or not filters['companies'] or not filters['sources']:
                raise APIError(400,'INVALID_ARGUMENT','请填写订阅名称并选择公司、来源')
            with self.store.connect() as db:
                sub_id=db.execute('INSERT INTO subscriptions(name,filters,created,plan_id) VALUES (?,?,?,?)',(name,json.dumps(portable_filters(filters)),now(),identity)).lastrowid
            return {'subscription':{'id':sub_id,'name':name,'plan_id':identity}},201
        match=re.fullmatch(r'/api/v1/subscriptions/(\d+)/delete',path)
        if match:
            with self.store.connect() as db:
                db.execute('DELETE FROM notifications WHERE subscription=?',(int(match[1]),))
                db.execute('DELETE FROM subscriptions WHERE id=?',(int(match[1]),))
            return {'deleted':True},200
        if path=='/api/v1/notifications/read':
            with self.store.connect() as db:
                ids=body.get('ids')
                if ids is None:
                    db.execute('UPDATE notifications SET seen=1')
                else:
                    if not isinstance(ids,list) or len(ids)>100 or any(type(i) is not int for i in ids):
                        raise APIError(400,'INVALID_ARGUMENT','ids 应为最多100项的整数数组')
                    db.executemany('UPDATE notifications SET seen=1 WHERE id=?',[(i,) for i in ids])
            return {'updated':True},200
        match=re.fullmatch(r'/api/v1/jobs/([a-f0-9]{24})/state',path)
        if match:
            try:
                job=self.store.job_state(match[1],body)
            except KeyError:
                raise APIError(404,'JOB_NOT_FOUND','职位不存在') from None
            return {'job':job},200
        match=re.fullmatch(r'/api/v1/collections/(\d+)/(cancel|resume)',path)
        if match:
            identity,action=int(match[1]),match[2]
            if action=='cancel':
                try:
                    return self.tasks.cancel(identity),202
                except ValueError:
                    raise APIError(404,'TASK_NOT_FOUND','任务不存在') from None
            with self.store.connect() as db:
                row=db.execute('SELECT * FROM runs WHERE id=?',(identity,)).fetchone()
            if not row:
                raise APIError(404,'TASK_NOT_FOUND','任务不存在')
            if row['status'] not in {'stopped','interrupted','error'}:
                raise APIError(409,'TASK_NOT_RESUMABLE','仅支持续跑已中断、取消或失败的任务')
            request=json.loads(row['request'])
            if request.get('login'):
                raise APIError(409,'LOGIN_REQUIRED','登录任务请重新发起登录')
            config=self.validate(request)
            try:
                task=self.tasks.submit(row['source'],config=config,resume_from=identity)
            except TaskConflict as exc:
                raise APIError(409,'SOURCE_BUSY',str(exc),{'task_id':exc.run_id}) from None
            return {'tasks':[task],'resume_from':identity},202
        if path == '/api/v1/search/plan':
            filters=self.filters(body)
            observations=source_readiness(self.store,self.tasks)
            selected=[s for s in observations if s['id'] in filters['sources'] and (not s['companies'] or set(s['companies']) & set(filters['companies']))]
            ready=[s['id'] for s in selected if s['readiness']=='ready']
            keywords=filters['collection_keywords'] or ([filters['effective_query']] if filters['effective_query'] else ['逆向','二进制','客户端安全'] if filters.get('preset')=='reverse' else [])
            coverage=self.store.coverage(filters)
            diagnostic=explain_search({'jobs':[]},coverage,observations)
            return {'sources':selected,'collection_request':{'companies':filters['companies'],'sources':ready,'collection_keywords':keywords},'search_request':{k:v for k,v in body.items() if k not in {'companies','sources'}}|{'companies':filters['companies'],'sources':filters['sources']},'warnings':diagnostic['warnings'],'next_actions':diagnostic['next_actions'],'coverage':coverage,'can_collect':bool(ready and filters['companies'])},200
        if path == '/api/v1/search':
            filters = self.filters(body)
            limit = integer(body.get('limit', 50), 'limit', 1, 200)
            offset = integer(body.get('offset', 0), 'offset', 0, 10_000_000)
            for field in ['include_rejected','include_description']:
                if field in body and type(body[field]) is not bool:
                    raise APIError(400, 'INVALID_ARGUMENT', f'{field} 应为布尔值')
            result = self.searches.search(filters)
            def compact(job):
                item = dict(job)
                item['has_description'] = bool(item.get('description'))
                if not body.get('include_description', False):
                    item.pop('description', None)
                return item
            jobs = result['jobs']
            category_counts=result['category_counts']
            response = {'jobs': [compact(j) for j in jobs[offset:offset+limit]], 'total': len(jobs), 'candidate_count': result['total'], 'rejected_count': len(result['rejected']), 'revision': result['revision'], 'cache_hit': result['cache_hit'], 'page': {'offset': offset, 'limit': limit, 'has_more': offset+limit < len(jobs)}, 'coverage': self.store.coverage(filters), 'applied_filters': {k:filters[k] for k in ['companies','sources','query','city','rules','mode']}}
            response.update({k:result[k] for k in ['category_counts','rule_match_count','category_excluded_count','query_hint']})
            response['applied_filters']=portable_filters(filters)
            response.update(explain_search({**result,'jobs':jobs},response['coverage'],source_readiness(self.store,self.tasks)))
            if response['search_status']=='no_data' and response['data_status']=='not_collected':
                terms=[filters['query']] if filters['query'] else ['逆向','二进制','客户端安全'] if body.get('preset')=='reverse' else []
                response['next_actions'].append({'type':'collect','method':'POST','path':'/api/v1/collections','body':{'companies':filters['companies'],'sources':[s['id'] for s in response['coverage']['sources'] if s['adapter_ready']],'collection_keywords':terms},'requires_user':False})
            if body.get('include_rejected'):
                response['rejected'] = [compact(j) for j in result['rejected'][offset:offset+limit]]
                response['rejected_page'] = {'offset':offset,'limit':limit,'has_more':offset+limit<len(result['rejected'])}
            return response, 200
        if path == '/api/v1/collections':
            filters = self.filters(body, collection=True)
            if not filters['companies'] or not filters['sources']:
                raise APIError(400, 'EMPTY_SCOPE', '请至少选择一家公司和一个来源')
            selected = [s for s in SOURCES if s['id'] in filters['sources'] and (not s['companies'] or set(s['companies']) & set(filters['companies']))]
            unavailable = [s['id'] for s in selected if not s['adapter']]
            if unavailable:
                raise APIError(422, 'SOURCE_NOT_IMPLEMENTED', '部分来源尚未接入', {'sources': unavailable})
            if not selected:
                raise APIError(422, 'NO_COMPATIBLE_SOURCE', '所选来源未覆盖这些公司')
            # Batch validation precedes submission. Busy sources are reported individually;
            # callers can poll accepted tasks without unknowingly resubmitting them.
            accepted, busy = [], []
            for source in selected:
                try:
                    task = self.tasks.submit(source['id'], config=filters)
                    if task:
                        accepted.append(task)
                except TaskConflict as exc:
                    busy.append({'source': source['id'], 'task_id': exc.run_id, 'code': 'SOURCE_BUSY'})
            if not accepted:
                raise APIError(409, 'SOURCE_BUSY', '所选来源正在执行其他任务', {'busy':busy})
            return {'tasks': accepted, 'busy': busy, 'poll_after_seconds': 2}, 202
        match = re.fullmatch(r'/api/v1/sources/([a-z0-9_-]+)/login(?:/(complete))?', path)
        if match:
            source_id, complete = match.groups()
            source = next((s for s in SOURCES if s['id']==source_id), None)
            if not source:
                raise APIError(404, 'SOURCE_NOT_FOUND', '来源不存在')
            if not source['login'] or not source['adapter']:
                raise APIError(422, 'LOGIN_NOT_SUPPORTED', '该来源无需登录或尚未接入')
            if body:
                raise APIError(400, 'UNKNOWN_FIELDS', '此操作请求体应为 {}')
            if complete:
                self.tasks.confirm(source_id)
                return {'status': 'verifying', 'source': source_id}, 202
            try:
                task = self.tasks.submit(source_id, login=True)
            except TaskConflict as exc:
                raise APIError(409, 'SOURCE_BUSY', str(exc), {'task_id':exc.run_id}) from None
            return {**task, 'action_required': 'owner_login_in_browser'}, 202
        raise APIError(404, 'NOT_FOUND', '接口路径不存在')


def openapi():
    from .recruitment import TYPES, SEASONS
    rule = {'type':'object','required':['field','kind','pattern'],'additionalProperties':False,'properties':{'field':{'type':'string','enum':['all','title','description','company','department','location']},'kind':{'type':'string','enum':['include','exclude']},'pattern':{'type':'string','minLength':1,'maxLength':500},'ignore_case':{'type':'boolean','default':True},'multiline':{'type':'boolean','default':False}}}
    scope = {'companies':{'type':'array','items':{'type':'string','description':'目录中的公司名称或常用别名，如 ByteDance、Tencent、Moonshot'}},'sources':{'type':'array','items':{'type':'string','description':'来源ID或名称；有效ID：'+ '、'.join(s['id'] for s in SOURCES)}}}
    search = {**scope,'query':{'type':'string','maxLength':500},'city':{'type':'string','maxLength':500},'rules':{'type':'array','maxItems':20,'items':rule},'preset':{'type':'string','enum':['reverse']},'mode':{'type':'string','enum':['all','any']},'favorite':{'type':'boolean'},'limit':{'type':'integer','minimum':1,'maximum':200,'default':50},'offset':{'type':'integer','minimum':0,'maximum':10000000,'default':0},'include_rejected':{'type':'boolean','default':False},'include_description':{'type':'boolean','default':False}}
    search['match_categories']={'type':'array','items':{'type':'string','enum':list(CATEGORIES)},'description':'仅用于reverse方案；可排除仅加分或相关安全方向'}
    search.update({'recruitment_type':{'type':'string','enum':['',*TYPES]},'recruitment_season':{'type':'string','enum':['',*SEASONS]}})
    search.update({'education':{'type':'string','enum':['','any','associate_or_below','bachelor','master','doctor','unspecified']},'experience':{'type':'string','enum':['','any','entry','junior','mid','senior','expert','unspecified']},'include_unspecified':{'type':'boolean','default':False},'source_mode':{'type':'string','enum':['manual','auto'],'default':'manual'},'disabled_sources':{'type':'array','items':{'type':'string'}},'platform_sources':{'type':'array','items':{'type':'string'}}})
    search.update({'plan_id':{'type':'integer','minimum':1},'only_new':{'type':'boolean','default':False,'description':'仅返回尚未标为已读的职位'},'exclude_ignored':{'type':'boolean','default':True},'since':{'type':'string','description':'带时区的ISO首次发现时间下界'},'workflow_status':{'type':'string','enum':['','new','researching','applied','interviewing','closed']},'query_mode':{'type':'string','enum':['smart','literal'],'default':'smart'},'sort':{'type':'string','enum':['relevance','recent','company'],'default':'relevance'},'collection_keywords':{'type':'array','items':{'type':'string'},'maxItems':10}})
    job_properties = {k:{'type':'string'} for k in ['id','source','company','title','description','department','location','salary','experience','education','url','first_seen','last_seen','status']}
    job_properties['recruitment']={'type':'object','properties':{'type':{'type':'string','enum':list(TYPES)},'type_label':{'type':'string'},'type_origin':{'type':'string'},'season':{'type':'string','enum':list(SEASONS)},'season_label':{'type':'string'},'season_origin':{'type':'string'},'evidence':{'type':'string'}}}
    job_properties.update({'favorite':{'type':'integer','enum':[0,1]},'has_description':{'type':'boolean'},'evidence':{'type':'array','items':{'type':'object','properties':{'field':{'type':'string'},'kind':{'type':'string'},'pattern':{'type':'string'},'matched':{'type':'boolean'},'snippet':{'type':'string'}}}}})
    job_properties.update({'match_category':{'type':'string','enum':list(CATEGORIES)},'match_score':{'type':'integer'},'match_reason':{'type':'string'},'match_snippet':{'type':'string'}})
    task_properties = {'task_id':{'type':'integer'},'source':{'type':'string'},'status':{'type':'string','enum':['running','success','error','needs_login','stopped','interrupted']},'terminal':{'type':'boolean'},'started':{'type':'string'},'ended':{'type':['string','null']},'message':{'type':['string','null']},'count':{'type':'integer'},'error_code':{'type':['string','null']},'request':{'type':'object'}}
    schemas = {'Job':{'type':'object','properties':job_properties},'Task':{'type':'object','properties':task_properties},'SearchRequest':{'type':'object','additionalProperties':False,'properties':search}, 'CollectionRequest':{'type':'object','additionalProperties':False,'properties':{**scope,'collection_keywords':{'type':'array','maxItems':10,'items':{'type':'string','minLength':1,'maxLength':60}}}}, 'Error':{'type':'object','properties':{'error':{'type':'object','properties':{'code':{'type':'string'},'message':{'type':'string'},'details':{}}},'request_id':{'type':'string'}}}}
    schemas['SearchResponse']={'type':'object','required':['jobs','total','candidate_count','rejected_count','revision','page','coverage','search_status','data_status'],'properties':{'jobs':{'type':'array','items':{'$ref':'#/components/schemas/Job'}},'rejected':{'type':'array','items':{'$ref':'#/components/schemas/Job'}},'total':{'type':'integer'},'candidate_count':{'type':'integer'},'rejected_count':{'type':'integer'},'revision':{'type':'integer'},'cache_hit':{'type':'boolean'},'search_status':{'type':'string','enum':['matches','no_match','no_data']},'data_status':{'type':'string','enum':['available','partial','pending','unavailable','not_collected']},'warnings':{'type':'array','items':{'type':'object'}},'next_actions':{'type':'array','items':{'type':'object'}},'page':{'type':'object','properties':{'offset':{'type':'integer'},'limit':{'type':'integer'},'has_more':{'type':'boolean'}}},'coverage':{'type':'object'},'applied_filters':{'type':'object'},'request_id':{'type':'string'}}}
    schemas['CollectionResponse']={'type':'object','properties':{'tasks':{'type':'array','items':{'type':'object','properties':{'task_id':{'type':'integer'},'source':{'type':'string'},'reused':{'type':'boolean'}}}},'busy':{'type':'array','items':{'type':'object'}},'poll_after_seconds':{'type':'integer'},'request_id':{'type':'string'}}}
    schemas['PlanRequest']={'type':'object','additionalProperties':False,'properties':{'name':{'type':'string','minLength':1,'maxLength':80},'filters':{'$ref':'#/components/schemas/SearchRequest'}}}
    schemas['SubscriptionRequest']={'type':'object','additionalProperties':False,'required':['name'],'properties':{'name':{'type':'string','minLength':1,'maxLength':80},'plan_id':{'type':'integer','minimum':1},'filters':{'$ref':'#/components/schemas/SearchRequest'}}}
    schemas['JobStateRequest']={'type':'object','additionalProperties':False,'minProperties':1,'properties':{'favorite':{'type':'boolean'},'ignored':{'type':'boolean'},'seen':{'type':'boolean'},'workflow_status':{'type':'string','enum':['new','researching','applied','interviewing','closed']},'note':{'type':'string','maxLength':5000}}}
    schemas['NotificationReadRequest']={'type':'object','additionalProperties':False,'properties':{'ids':{'type':'array','maxItems':100,'items':{'type':'integer'}}}}
    job_properties.update({'ignored':{'type':'integer','enum':[0,1]},'workflow_status':{'type':'string'},'note':{'type':'string'},'seen_at':{'type':['string','null']},'description_kind':{'type':'string','enum':['listing','full','legacy']},'detail_fetched_at':{'type':['string','null']},'observation_state':{'type':'string','enum':['recently_observed','stale']},'company_memberships':{'type':'array','items':{'type':'string'}}})
    paths = {}
    schemas['PublicSearchRequest']={'type':'object','additionalProperties':False,'properties':{
        **{k:{'type':'string','maxLength':500} for k in ['query','city','education','regex','exclude_regex']},
        'sources':{'type':'array','items':{'type':'string','enum':[s['id'] for s in PUBLIC_SOURCES]}},
        'sector':{'type':'string','enum':['','state_owned','central','local','institution']},
        'recruitment_type':{'type':'string','enum':['','social','campus','intern','unspecified']},
        'status':{'type':'string','enum':['','open','closing','unknown','closed','upcoming']},
        'sort':{'type':'string','enum':['recent','deadline']},
        **{k:{'type':'boolean'} for k in ['include_notices','include_unspecified','favorite']},
        'limit':{'type':'integer','minimum':1,'maximum':200},'offset':{'type':'integer','minimum':0}}}
    schemas['PublicSourcesRequest']={'type':'object','additionalProperties':False,'properties':{'sources':schemas['PublicSearchRequest']['properties']['sources']}}
    schemas['PublicRecordStateRequest']={'type':'object','additionalProperties':False,'properties':{'favorite':{'type':'boolean'},'note':{'type':'string','maxLength':5000}}}
    operations = [('get','/health','健康状态',None,200),('get','/catalog','公司目录与筛选方案',None,200),('get','/sources','渠道与认证状态',None,200),('post','/search','搜索本地职位，不隐式采集','SearchRequest',200),('post','/collections','按请求范围异步采集，不修改网页设置','CollectionRequest',202),('get','/collections/{task_id}','查询持久化任务状态',None,200),('get','/jobs/{job_id}','读取完整职位',None,200),('post','/sources/{source_id}/login','账号持有人在浏览器中登录',None,202),('post','/sources/{source_id}/login/complete','提交登录完成核验',None,202)]
    operations.append(('post','/search/plan','检查来源可用性并生成采集请求，不启动任务','SearchRequest',200))
    operations.append(('get','/jobs/{job_id}/similar','推荐本机相似岗位，最多6个，返回shared_keywords说明共同关键词',None,200))
    operations.append(('get','/runtime','读取产品进程标识和限制信息，不发起外网请求',None,200))
    operations.extend([('get','/public-sector','独立公共部门来源、设置和最近任务',None,200),
                       ('post','/public-sector/search','搜索央国企岗位和事业单位公告，不混入企业职位','PublicSearchRequest',200),
                       ('post','/public-sector/settings','独立保存启用来源；取消来源将停止后续采集','PublicSourcesRequest',200),
                       ('post','/public-sector/collections','异步更新公共部门来源，逐批保存','PublicSourcesRequest',202),
                       ('get','/public-sector/records/{record_id}','读取公告正文、原站附件与时间证据',None,200),
                       ('post','/public-sector/records/{record_id}/state','保存独立关注与备注','PublicRecordStateRequest',200)])
    operations.extend([('get','/collections','最近50个任务',None,200),('post','/collections/{task_id}/cancel','请求取消，保留已采集数据和会话',None,202),('post','/collections/{task_id}/resume','从持久化断点续跑，详情跳过已完成项',None,202),('get','/search-plans','列出保存的搜索方案',None,200),('post','/search-plans','保存可重放的搜索方案','PlanRequest',201),('post','/search-plans/{plan_id}/update','更新搜索方案，关联订阅同步生效','PlanRequest',200),('post','/search-plans/{plan_id}/delete','删除方案，订阅保留最后条件快照',None,200),('post','/jobs/{job_id}/state','收藏、忽略、已读、投递状态和备注','JobStateRequest',200),('get','/subscriptions','列出订阅',None,200),('post','/subscriptions','订阅方案或筛选快照','SubscriptionRequest',201),('post','/subscriptions/{subscription_id}/delete','删除订阅',None,200),('get','/notifications','最近100条新职位提醒',None,200),('post','/notifications/read','标记提醒已读；省略ids表示全部','NotificationReadRequest',200)])
    for method,path,summary,schema,status in operations:
        operation={'summary':summary,'responses':{str(status):{'description':'成功','content':{'application/json':{'schema':{'type':'object'}}}},'400':{'$ref':'#/components/responses/Error'},'401':{'$ref':'#/components/responses/Error'},'404':{'$ref':'#/components/responses/Error'},'409':{'$ref':'#/components/responses/Error'},'422':{'$ref':'#/components/responses/Error'}}}
        response_schema = {'/search':{'$ref':'#/components/schemas/SearchResponse'},'/collections':{'$ref':'#/components/schemas/CollectionResponse'},'/collections/{task_id}':{'type':'object','properties':{'task':{'$ref':'#/components/schemas/Task'},'request_id':{'type':'string'}}},'/jobs/{job_id}':{'type':'object','properties':{'job':{'$ref':'#/components/schemas/Job'},'request_id':{'type':'string'}}}}.get(path)
        if response_schema:
            operation['responses'][str(status)]['content']['application/json']['schema']=response_schema
        if method=='get' and path=='/collections':
            operation['responses'][str(status)]['content']['application/json']['schema']={'type':'object','properties':{'tasks':{'type':'array','items':{'$ref':'#/components/schemas/Task'}},'request_id':{'type':'string'}}}
        if path=='/health':
            operation['security']=[]
        if '{' in path:
            name=path.split('{')[1].split('}')[0]
            operation['parameters']=[{'in':'path','name':name,'required':True,'schema':{'type':'integer' if name in {'task_id','plan_id','subscription_id'} else 'string'}}]
        if method=='post':
            operation['requestBody']={'required':True,'content':{'application/json':{'schema':{'$ref':f'#/components/schemas/{schema}'} if schema else {'type':'object','maxProperties':0}}}}
        paths.setdefault(path,{})[method]=operation
    return {'openapi':'3.1.0','info':{'title':'Job Hunter External API','version':'1.0.0','description':'本机程序与AI工具通过 Bearer Token 调用。搜索与异步采集分离，任务失败返回机器可读 error_code。'},'servers':[{'url':'/api/v1'}],'security':[{'BearerAuth':[]}],'paths':paths,'components':{'securitySchemes':{'BearerAuth':{'type':'http','scheme':'bearer'}},'schemas':schemas,'responses':{'Error':{'description':'机器可读错误','content':{'application/json':{'schema':{'$ref':'#/components/schemas/Error'}}}}}}}
