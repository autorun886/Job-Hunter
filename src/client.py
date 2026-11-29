"""Standalone external API client. No access to the product's job database."""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


class JobHunterError(Exception):
    def __init__(self, status, payload):
        self.status, self.payload = status, payload
        error = payload.get('error', {})
        super().__init__(f"{error.get('code', 'HTTP_ERROR')}: {error.get('message', status)}")


class JobHunterClient:
    def __init__(self, token, base_url='http://127.0.0.1:8765', timeout=15):
        self.token, self.base_url, self.timeout = token, base_url.rstrip('/'), timeout

    def request(self, path, body=None):
        request = urllib.request.Request(self.base_url+'/api/v1'+path, data=None if body is None else json.dumps(body).encode('utf-8'), headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            raise JobHunterError(exc.code, json.load(exc)) from None

    def search(self, **filters):
        return self.request('/search', filters)

    def search_online(self, **filters):
        return self.request('/search/refresh', filters)

    def plan(self, **filters):
        return self.request('/search/plan', filters)

    def collect(self, **scope):
        return self.request('/collections', scope)

    def source_health(self, source=None):
        return self.request('/sources/'+source+'/health' if source else '/sources/health')

    def check_sources(self, sources):
        return self.request('/sources/health', {'sources':sources})

    def task(self, task_id):
        return self.request(f'/collections/{int(task_id)}')['task']

    def cancel(self, task_id):
        return self.request(f'/collections/{int(task_id)}/cancel', {})

    def resume(self, task_id):
        return self.request(f'/collections/{int(task_id)}/resume', {})

    def save_plan(self, name, **filters):
        return self.request('/search-plans', {'name':name, 'filters':filters})

    def job_state(self, job_id, **changes):
        return self.request(f'/jobs/{job_id}/state', changes)

    def wait(self, task_id, timeout=30):
        deadline = time.monotonic()+timeout
        while True:
            task = self.task(task_id)
            if task['terminal']:
                return task
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                return task
            time.sleep(min(2, remaining))


def main():
    parser = argparse.ArgumentParser(description='调用 Job Hunter 产品API搜索职位')
    parser.add_argument('command', choices=['search','sources','catalog','plan','task','search-plans','collections'])
    parser.add_argument('task_id', nargs='?', type=int)
    parser.add_argument('--url', default='http://127.0.0.1:8765')
    parser.add_argument('--data', type=Path, default=Path(__file__).resolve().parents[1]/'data', help='仅用于读取本机加密API凭证，不读取职位数据库')
    parser.add_argument('--query')
    parser.add_argument('--plan-id', type=int)
    parser.add_argument('--city')
    parser.add_argument('--recruitment-type',choices=['social','campus','intern','unspecified'])
    parser.add_argument('--recruitment-season',choices=['autumn','spring','unspecified'])
    parser.add_argument('--education', choices=['any','associate_or_below','bachelor','master','doctor','unspecified'])
    parser.add_argument('--experience', choices=['any','entry','junior','mid','senior','expert','unspecified'])
    parser.add_argument('--include-unspecified', action='store_true', default=None)
    parser.add_argument('--source-mode', choices=['manual','auto'])
    parser.add_argument('--only-new', action='store_true', default=None)
    parser.add_argument('--include-ignored', action='store_true', default=None)
    parser.add_argument('--workflow-status', choices=['new','researching','applied','interviewing','closed'])
    parser.add_argument('--query-mode', choices=['smart','literal'])
    parser.add_argument('--sort', choices=['relevance','recent','company'])
    parser.add_argument('--since')
    task_action=parser.add_mutually_exclusive_group()
    task_action.add_argument('--cancel', action='store_true')
    task_action.add_argument('--resume', action='store_true')
    parser.add_argument('--preset', choices=['reverse'])
    parser.add_argument('--companies', nargs='+')
    parser.add_argument('--sources', nargs='+')
    parser.add_argument('--collect', action='store_true')
    parser.add_argument('--retry-failed', action='store_true', help='显式重试此前失败的来源')
    parser.add_argument('--keywords', nargs='+')
    parser.add_argument('--wait', type=float, default=30)
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--include-rejected', action='store_true')
    parser.add_argument('--match-categories',nargs='+',choices=['direct_title','technical_description','bonus_skill','related_security','contextual_mention'])
    parser.add_argument('--output', type=Path, help='将响应保存为JSON文件')
    args = parser.parse_args()
    token = os.environ.get('JOB_HUNTER_API_TOKEN')
    if not token:
        from .credentials import get_api_token
        token = get_api_token(args.data)
    client = JobHunterClient(token, args.url)
    filters = {k:v for k,v in {'companies':args.companies,'sources':args.sources,'query':args.query,'preset':args.preset,'limit':args.limit,'offset':args.offset,'include_rejected':args.include_rejected}.items() if v is not None}
    if args.match_categories is not None:
        filters['match_categories']=args.match_categories
    for key in ('plan_id','city','recruitment_type','recruitment_season','education','experience','include_unspecified','source_mode','only_new','workflow_status','query_mode','sort','since'):
        if getattr(args,key) is not None:
            filters[key]=getattr(args,key)
    if args.include_ignored:
        filters['exclude_ignored']=False
    if args.command == 'task':
        if args.task_id is None:
            parser.error('task 命令需要任务ID')
        if args.cancel:
            result=client.cancel(args.task_id)
        elif args.resume:
            result=client.resume(args.task_id)
        else:
            result={'task':client.wait(args.task_id,timeout=max(0,args.wait))}
    elif args.command == 'plan':
        result=client.plan(**filters)
    elif args.command != 'search':
        result = client.request('/'+args.command)
    else:
        tasks,skipped,busy = [],[],[]
        if args.collect:
            plan=client.plan(**filters)
            scope=plan['collection_request']
            if args.retry_failed:
                scope['sources'] += [s['id'] for s in plan['sources'] if s['readiness'] in {'network_blocked','error'}]
            skipped=[{'source':s['id'],'readiness':s['readiness'],'task_id':s.get('last_task_id')} for s in plan['sources'] if s['id'] not in scope['sources']]
            if args.keywords:
                scope['collection_keywords']=args.keywords
            if scope['sources']:
                try:
                    submission=client.collect(**scope)
                    busy=submission.get('busy',[])
                    deadline = time.monotonic()+max(0,args.wait)
                    tasks = [client.wait(t['task_id'], timeout=max(0,deadline-time.monotonic())) for t in submission['tasks']]
                except JobHunterError as exc:
                    if exc.status!=409:
                        raise
                    busy=exc.payload['error'].get('details',{}).get('busy',[])
        result = {**client.search(**filters), 'collection_tasks': tasks, 'collection_skipped':skipped,'collection_busy':busy}
    text = json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(text,encoding='utf-8')
        summary={'output':str(args.output),**{k:result[k] for k in ['total','search_status','data_status','can_collect'] if k in result},'warnings':[w['code'] for w in result.get('warnings',[])]}
        if 'sources' in result:
            summary['sources']=[{'source':s['id'],'readiness':s['readiness']} for s in result['sources']]
        if 'collection_tasks' in result:
            summary['skipped']=result.get('collection_skipped',[])
            summary['tasks']=[{'task_id':t['task_id'],'status':t['status'],'error_code':t.get('error_code')} for t in result['collection_tasks']]
        if 'task' in result:
            summary['task']={k:result['task'][k] for k in ['task_id','status','terminal','error_code']}
        print(json.dumps(summary,ensure_ascii=True))
    else:
        print(text)
    task_results=result.get('collection_tasks',[])+([result['task']] if 'task' in result else [])
    if any(t['terminal'] and t['status']!='success' for t in task_results) or result.get('data_status')=='unavailable':
        return 2
    if any(not t['terminal'] for t in task_results) or result.get('collection_busy') or any(s['readiness'] in {'running','waiting_login'} for s in result.get('collection_skipped',[])):
        return 4
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except JobHunterError as exc:
        print(json.dumps(exc.payload,ensure_ascii=True))
        sys.exit(2)
    except (urllib.error.URLError, FileNotFoundError, ValueError, RuntimeError) as exc:
        print(json.dumps({'error':{'code':'CLIENT_ERROR','message':str(exc)}},ensure_ascii=True))
        sys.exit(3)
