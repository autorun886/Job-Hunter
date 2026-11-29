"""Cache official keyword queries and throttle source access across search terms."""
import copy
import json
import math
from datetime import datetime, timezone

from .catalog import SOURCES
from .domain import source_company_scope
from .source_capabilities import native_search_supported
from .storage import now
from .retrieval import RetrievalPolicy

MIN_INTERVAL=120
ERROR_BACKOFF=300
INTENTS={'逆向岗','逆向岗位','逆向工程师','逆向工程岗位'}


class NativeBatchComplete(BaseException):
    def __init__(self,rows):self.rows=rows


class NativeSearch:
    def __init__(self,store,tasks):
        self.store,self.tasks=store,tasks
        self.retrieval=RetrievalPolicy(store)
        with store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS source_search_cache (
                source TEXT NOT NULL,scope TEXT NOT NULL,status TEXT NOT NULL,last_attempt TEXT NOT NULL,last_success TEXT,
                PRIMARY KEY(source,scope))''')

    def scope(self,source,companies,keyword,filters=None):
        # Official sites already return the employer's jobs; business-unit filters stay local.
        employers=sorted(companies) if not source['companies'] else [source.get('company') or source['companies'][0]]
        scope={'companies':employers,'keyword':keyword.casefold()}
        if source['id']=='boss':
            from .boss import native_filters
            scope.update(transport='boss-cli-0.3.6',native=native_filters(filters or {}))
        return json.dumps(scope,sort_keys=True,ensure_ascii=True)

    def record(self,source,config,status):
        if not native_search_supported(source):return
        terms=config.get('collection_keywords',[])
        if not terms:return
        stamp=now()
        with self.store.connect() as db:
            for term in terms:
                scope=self.scope(source,config['companies'],term,config)
                success=stamp if status=='success' else None
                db.execute('''INSERT INTO source_search_cache(source,scope,status,last_attempt,last_success) VALUES (?,?,?,?,?)
                    ON CONFLICT(source,scope) DO UPDATE SET status=excluded.status,last_attempt=excluded.last_attempt,
                    last_success=COALESCE(excluded.last_success,source_search_cache.last_success)''',(source['id'],scope,status,stamp,success))
            db.execute('DELETE FROM source_search_cache WHERE source=? AND scope NOT IN (SELECT scope FROM source_search_cache WHERE source=? ORDER BY last_attempt DESC LIMIT 128)',(source['id'],source['id']))

    def submit(self,filters, revalidate=False):
        query=filters.get('query','').strip();keyword='逆向' if query in INTENTS else query
        result={'query':query,'keyword':keyword,'observation_limit':20,'queued':[],'reused':[],'cached':[],'cooldown':[],'skipped':[],'strategies':{}}
        selected=[s for s in SOURCES if s['id'] in filters['sources'] and source_company_scope(s,filters['companies'])]
        stamp=datetime.now(timezone.utc)
        def age(value):return (stamp-datetime.fromisoformat(value)).total_seconds() if value else float('inf')
        states=self.store.sources()
        for source in selected:
            sid=source['id']
            mode=self.retrieval.mode(source)
            result['strategies'][sid]=mode
            inventory=mode in {'probe','snapshot'}
            if not inventory and (not keyword or len(keyword)>60):
                result['skipped'].append({'source':sid,'reason':'EMPTY_QUERY' if not keyword else 'KEYWORD_TOO_LONG'});continue
            if not inventory and not native_search_supported(source):result['skipped'].append({'source':sid,'reason':'NATIVE_SEARCH_UNVERIFIED'});continue
            config=copy.deepcopy(filters)
            config['collection_keywords']=[] if inventory else [keyword]
            config['_native_search']=not inventory
            config['_inventory_search']=inventory
            if inventory:config['companies']=list(source['companies'])
            with self.tasks.lock:active=copy.copy(self.tasks.active.get(sid))
            if active:
                key='reused' if active.get('scope')==self.tasks.scope(source,config['companies'],config['collection_keywords'],config) else 'cooldown'
                result[key].append({'source':sid,'task_id':active['run_id'],'reason':'SOURCE_BUSY'});continue
            state=states[sid]
            if state['status'] in {'needs_login','waiting_login'} or (source['login'] and not self.tasks.sessions.path(sid).exists()):
                result['skipped'].append({'source':sid,'reason':'AUTH_REQUIRED'});continue
            scope=self.scope(source,filters['companies'],keyword,config)
            with self.store.connect() as db:row=db.execute('SELECT * FROM source_search_cache WHERE source=? AND scope=?',(sid,scope)).fetchone()
            ttl=filters.get('interval_minutes',360)*60
            if inventory:
                snapshot=self.retrieval.state(sid)
                if not revalidate and snapshot and snapshot['mode']=='snapshot' and age(snapshot['snapshot_at'])<ttl:
                    result['cached'].append(sid);continue
            same_scope=state.get('scope_key')==self.tasks.scope(source,filters['companies'],[keyword],config)
            if not inventory and not revalidate and ((row and row['status']=='success' and age(row['last_success'])<ttl) or (same_scope and age(state['last_success'])<ttl)):
                result['cached'].append(sid);continue
            remaining=max((ERROR_BACKOFF if state['status']=='error' else MIN_INTERVAL)-age(state['last_attempt']),ERROR_BACKOFF-age(row['last_attempt']) if row and row['status']!='success' else 0)
            if remaining>0:result['cooldown'].append({'source':sid,'retry_after_seconds':math.ceil(remaining),'reason':'SOURCE_COOLDOWN'});continue
            try:
                task=self.tasks.submit(sid,config=config)
                if task:result['reused' if task['reused'] else 'queued'].append(task)
            except ValueError as exc:
                result['cooldown'].append({'source':sid,'task_id':getattr(exc,'run_id',None),'reason':'SOURCE_BUSY'})
        return result
