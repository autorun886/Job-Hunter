import json
import contextlib
import io
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from src.catalog import DEFAULTS
from src.client import JobHunterClient, JobHunterError
from src.client import main as client_main
from src.server import make_handler
from src.storage import Store
from src.tasks import Tasks


class ExternalAPITests(unittest.TestCase):
    def test_boss_login_contract_uses_qr_and_import_without_raw_cookies(self):
        with patch.object(self.tasks,'submit',return_value={'source':'boss','task_id':91,'reused':False}) as submit:
            result=self.client.request('/sources/boss/login',{})
            self.assertEqual(result['action_required'],'owner_scan_qr')
            self.assertEqual(result['status_path'],'/api/v1/sources/boss/login/status')
            self.client.request('/sources/boss/login/import',{})
            self.assertTrue(submit.call_args.kwargs['config']['_boss_import'])
        status=self.client.request('/sources/boss/login/status')
        self.assertFalse(status['active'])
        self.assertNotIn('cookies',status)
        with self.assertRaises(JobHunterError):
            self.client.request('/sources/boss/login/import',{'path':'C:/fixture.json'})

    def test_refresh_preserves_applied_filters_and_does_not_save_them(self):
        filters={'companies':['DeepSeek'],'sources':['deepseek'],'query':'Python','city':'广东省','education':'bachelor'}
        before=self.store.settings()
        empty={'queued':[],'reused':[],'cached':[],'cooldown':[],'skipped':[]}
        with patch.object(self.tasks.searches,'submit',return_value=empty) as submit:
            request=urllib.request.Request(self.base+'/api/refresh',data=json.dumps({'filters':filters}).encode(),headers={'X-Job-Hunter-Token':'ui-token','Content-Type':'application/json'})
            with urllib.request.urlopen(request) as response:self.assertEqual(response.status,200)
            applied=submit.call_args.args[0]
            for key,value in filters.items():self.assertEqual(applied[key],value)
            self.assertTrue(submit.call_args.kwargs['revalidate'])
            self.client.search_online(**filters,revalidate=True)
            self.assertTrue(submit.call_args.kwargs['revalidate'])
        self.assertEqual(self.store.settings(),before)

    def test_province_locations_and_explicit_online_search(self):
        self.store.ingest('deepseek',[{'external_id':str(i),'company':'DeepSeek','title':'Python工程师','location':city,'url':f'https://example.test/p/{i}'} for i,city in enumerate(['深圳','广州','苏州'])])
        filters={'companies':['DeepSeek'],'sources':['deepseek'],'city':'广东省','query':'Python'}
        self.assertEqual(self.client.search(**filters)['total'],2)
        before=self.store.settings()
        with patch.object(self.tasks.searches,'submit',return_value={'queued':[],'reused':[],'cached':[],'cooldown':[],'skipped':[{'source':'deepseek','reason':'NATIVE_SEARCH_UNVERIFIED'}]}) as submit:
            self.client.search(**filters);submit.assert_not_called()
            result=self.client.search_online(**filters)
            self.assertEqual(result['total'],2);self.assertIn('native_search',result)
            submit.assert_called_once()
        self.assertEqual(self.store.settings(),before)

    def test_source_health_is_async_cached_and_read_only(self):
        before=(self.store.job_revision(),self.store.settings(),self.store.sources())
        with patch.object(self.tasks.health,'probe',return_value=('healthy','LIST_CONTRACT_OK','列表结构正常',2)):
            self.assertEqual(self.client.request('/sources/apple/health')['health']['status'],'unchecked')
            result=self.client.request('/sources/apple/health',{})
            self.assertIn('apple',result['queued'])
            self.tasks.health.pending.join()
        health=self.client.request('/sources/apple/health')
        self.assertEqual(health['health']['status'],'healthy');self.assertEqual(len(health['history']),1)
        self.assertEqual(before,(self.store.job_revision(),self.store.settings(),self.store.sources()))
        with self.assertRaises(JobHunterError):self.client.request('/sources/health',{'sources':['missing']})

    def test_keyword_ranking_precedes_pagination_and_preserves_recent_sort(self):
        self.store.ingest('deepseek',[
            {'external_id':'rank-title','company':'DeepSeek','title':'Python工程师','description':'开发','url':'https://example.test/rank-title'},
            {'external_id':'rank-body','company':'DeepSeek','title':'新发布研发岗','description':'Python开发','url':'https://example.test/rank-body'},
        ])
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET first_seen='2020-01-01T00:00:00+00:00' WHERE external_id='rank-title'")
            db.execute("UPDATE jobs SET first_seen='2030-01-01T00:00:00+00:00' WHERE external_id='rank-body'")
        scope={'companies':['DeepSeek'],'sources':['deepseek'],'query':'Python','limit':1}
        first=self.client.search(**scope)
        self.assertEqual(first['jobs'][0]['external_id'],'rank-title')
        self.assertEqual(first['jobs'][0]['relevance']['keyword_tier'],4)
        second=self.client.search(**scope,offset=1)
        self.assertEqual(second['jobs'][0]['external_id'],'rank-body')
        self.assertTrue(second['cache_hit'])
        self.assertEqual(self.client.search(**scope,sort='recent')['jobs'][0]['external_id'],'rank-body')

    def test_recruitment_filters_plans_and_subscriptions(self):
        self.store.ingest('deepseek',[
            {'external_id':'campus','company':'DeepSeek','title':'算法工程师','recruitment_type':'campus','recruitment_label':'2027秋季校园招聘','url':'https://example.test/campus'},
            {'external_id':'intern','company':'DeepSeek','title':'日常算法实习生','recruitment_type':'intern','url':'https://example.test/intern'},
        ])
        filters={'companies':['DeepSeek'],'sources':['deepseek'],'recruitment_type':'campus','recruitment_season':'autumn'}
        rows=self.client.search(**filters)['jobs'];self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['recruitment']['season'],'autumn')
        self.assertEqual(len(self.client.search(**{**filters,'recruitment_type':'intern'})['jobs']),0)
        self.assertEqual(len(self.client.search(**{**filters,'recruitment_type':'intern','recruitment_season':''})['jobs']),1)
        plan=self.client.save_plan('2027秋招',**filters)['plan']
        self.assertEqual(len(self.client.search(plan_id=plan['id'])['jobs']),1)
        with self.assertRaises(JobHunterError) as removed:self.client.request('/subscriptions',{'name':'秋招更新','plan_id':plan['id']})
        self.assertEqual(removed.exception.status,410)

    def test_similar_jobs_endpoint_and_not_found(self):
        self.store.ingest('deepseek',[
            {'external_id':'one','company':'DeepSeek','title':'Python 大模型算法工程师','description':'Python 大模型训练与算法优化','url':'https://example.test/1'},
            {'external_id':'two','company':'DeepSeek','title':'Python 大模型研究员','description':'Python 算法 大模型 训练','url':'https://example.test/2'},
        ])
        job=self.client.search(companies=['DeepSeek'],sources=['deepseek'],query='工程师')['jobs'][0]
        response=self.client.request('/jobs/'+job['id']+'/similar')
        self.assertEqual(len(response['jobs']),1)
        self.assertIn('python',response['jobs'][0]['shared_keywords'])
        self.client.job_state(job['id'],seen=False)
        with self.assertRaises(JobHunterError) as error:
            self.client.request('/jobs/'+'0'*24+'/similar')
        self.assertEqual(error.exception.status,404)

    def test_requirements_shared_by_api_plans_and_subscriptions(self):
        self.store.ingest('deepseek',[
            {'external_id':'qualified','company':'DeepSeek','title':'工程师','location':'北京','education':'本科','experience':'3-5年','url':'https://example.test/a'},
            {'external_id':'unknown','company':'DeepSeek','title':'工程师','location':'北京','url':'https://example.test/b'},
        ])
        filters={'companies':['DeepSeek'],'source_mode':'auto','city':'北京','education':'bachelor','experience':'mid'}
        selected=self.client.search(**filters)
        self.assertEqual(len(selected['jobs']),1)
        self.assertEqual(selected['jobs'][0]['education_requirement']['key'],'bachelor')
        self.assertEqual(len(self.client.search(**{**filters,'education':'doctor'})['jobs']),0)
        self.assertEqual(len(self.client.search(**filters,include_unspecified=True)['jobs']),2)
        plan=self.client.save_plan('北京本科',**filters)['plan']
        self.assertEqual(plan['filters']['education'],'bachelor')
        self.assertEqual(len(self.client.search(**plan['filters'])['jobs']),1)
        with self.assertRaises(JobHunterError) as removed:self.client.request('/subscriptions',{'name':'本科提醒','plan_id':plan['id']})
        self.assertEqual(removed.exception.payload['error']['code'],'FEATURE_REMOVED')
        self.assertEqual(self.store.settings()['query'],'网页保留的搜索词')

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = Store(self.directory.name)
        self.store.save_settings({**DEFAULTS, 'auto_refresh':False, 'companies':['DeepSeek'], 'sources':['deepseek'], 'query':'网页保留的搜索词'})
        self.tasks = Tasks(self.store)
        self.server = ThreadingHTTPServer(('127.0.0.1',0), make_handler(self.store,self.tasks,'ui-token',0,api_token='external-test-token'))
        port = self.server.server_address[1]
        self.server.RequestHandlerClass = make_handler(self.store,self.tasks,'ui-token',port,api_token='external-test-token')
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{port}'
        self.client = JobHunterClient('external-test-token', self.base)

    def tearDown(self):
        self.tasks.stop.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()

    def test_authentication_and_public_contract(self):
        with urllib.request.urlopen(self.base+'/api/v1/health') as response:
            self.assertEqual(json.load(response)['api_version'],'1')
        with urllib.request.urlopen(self.base+'/api/v1/openapi.json') as response:
            document = json.load(response)
            self.assertIn('/collections/{task_id}', document['paths'])
            self.assertNotIn('/subscriptions',document['paths'])
            self.assertNotIn('/notifications',document['paths'])
        with self.assertRaises(JobHunterError) as removed:self.client.request('/notifications')
        self.assertEqual(removed.exception.status,410)
        with self.assertRaises(JobHunterError) as error:
            JobHunterClient('ui-token',self.base).search()
        self.assertEqual(error.exception.status,401)
        self.assertEqual(error.exception.payload['error']['code'],'UNAUTHENTICATED')
        self.assertIn('request_id',error.exception.payload)
        runtime=self.client.request('/runtime')['runtime']
        self.assertEqual(runtime['pid'],os.getpid())
        self.assertIn('restricted_sid_count',runtime)
        self.assertNotIn('token',runtime)

    def test_reverse_search_pagination_details_and_read_only_settings(self):
        rows = [
            {'external_id':'one','company':'字节跳动','title':'业务安全蓝军-逆向工程','description':'Android与iOS协议分析','url':'https://example.test/1'},
            {'external_id':'two','company':'字节跳动','title':'安全研发工程师','description':'熟悉Frida、IDA及二进制分析','url':'https://example.test/2'},
            {'external_id':'three','company':'字节跳动','title':'逆向物流运营经理','description':'退货履约与逆向流程','url':'https://example.test/3'},
        ]
        self.store.ingest('bytedance',rows)
        before = self.store.settings()
        scope = {'companies':['字节跳动'],'sources':['bytedance'],'preset':'reverse'}
        first = self.client.search(**scope,limit=1,include_rejected=True)
        self.assertEqual(first['total'],2)
        self.assertEqual(first['candidate_count'],3)
        self.assertEqual(first['rejected_count'],1)
        self.assertEqual(len(first['jobs']),1)
        self.assertTrue(first['page']['has_more'])
        self.assertNotIn('description',first['jobs'][0])
        second = self.client.search(**scope,limit=1,offset=1)
        self.assertNotEqual(first['jobs'][0]['id'],second['jobs'][0]['id'])
        self.assertTrue(second['cache_hit'])
        job = self.client.request('/jobs/'+first['jobs'][0]['id'])['job']
        self.assertTrue(job['description'])
        self.assertEqual(self.store.settings(),before)
        self.assertNotIn('token',first)

    def test_invalid_requests_have_stable_error_codes(self):
        for body,code,status in [({'limit':201},'INVALID_ARGUMENT',400),({'preset':'missing'},'INVALID_PRESET',400),({'typo':True},'UNKNOWN_FIELDS',400),({'preset':'reverse','rules':[]},'INVALID_ARGUMENT',400)]:
            with self.assertRaises(JobHunterError) as error:
                self.client.search(**body)
            self.assertEqual(error.exception.payload['error']['code'],code)
            self.assertEqual(error.exception.status,status)
        with self.assertRaises(JobHunterError) as error:
            self.client.collect(companies=['字节跳动'],sources=['liepin'])
        self.assertEqual(error.exception.payload['error']['code'],'SOURCE_NOT_IMPLEMENTED')

    def test_async_tasks_are_scoped_persistent_and_reused(self):
        entered,release = threading.Event(),threading.Event()
        observed=[]
        def worker(source,login,run,config,workspace_managed):
            observed.append((config,workspace_managed))
            entered.set()
            release.wait(3)
            self.store.finish_run(run,'success','fixture',count=0)
            with self.tasks.lock:
                self.tasks.active.pop(source['id'],None)
        before = self.store.settings()
        with patch.object(self.tasks,'run',side_effect=worker):
            scope={'companies':['字节跳动'],'sources':['bytedance'],'collection_keywords':['逆向']}
            submission=self.client.collect(**scope)
            self.assertTrue(entered.wait(2))
            task_id=submission['tasks'][0]['task_id']
            self.assertEqual(self.client.collect(**scope)['tasks'][0],{'task_id':task_id,'source':'bytedance','reused':True})
            with self.assertRaises(JobHunterError) as error:
                self.client.collect(**{**scope,'collection_keywords':['二进制']})
            self.assertEqual(error.exception.status,409)
            release.set()
            task=self.client.wait(task_id,timeout=3)
        self.assertTrue(task['terminal'])
        self.assertEqual(task['status'],'success')
        self.assertEqual(task['request']['collection_keywords'],['逆向'])
        self.assertEqual(observed[0][0]['companies'],['字节跳动'])
        self.assertFalse(observed[0][1])
        self.assertEqual(self.store.settings(),before)

    def test_network_failure_is_not_reported_as_no_jobs(self):
        with patch('src.tasks.browser_launch',side_effect=RuntimeError('net::ERR_NETWORK_ACCESS_DENIED')):
            task_id=self.client.collect(companies=['字节跳动'],sources=['bytedance'],collection_keywords=['逆向'])['tasks'][0]['task_id']
            task=self.client.wait(task_id,timeout=5)
        self.assertEqual(task['status'],'error')
        self.assertEqual(task['error_code'],'NETWORK_ACCESS_DENIED')
        self.assertTrue(task['terminal'])
        search=self.client.search(companies=['字节跳动'],sources=['bytedance'],preset='reverse')
        self.assertEqual(search['search_status'],'no_data')
        self.assertEqual(search['data_status'],'unavailable')
        self.assertIn('NETWORK_ACCESS_DENIED',[w['code'] for w in search['warnings']])

    def test_search_plan_reports_login_and_unimplemented_without_collecting(self):
        before=self.store.settings()
        result=self.client.request('/search/plan',{'companies':['ByteDance'],'sources':['字节跳动官网','BOSS直聘','猎聘'],'preset':'reverse'})
        states={s['id']:s['readiness'] for s in result['sources']}
        self.assertEqual(states['bytedance'],'ready')
        self.assertEqual(states['boss'],'login_required')
        self.assertEqual(states['liepin'],'not_implemented')
        self.assertEqual(result['collection_request']['sources'],['bytedance'])
        self.assertEqual(result['collection_request']['collection_keywords'],['逆向','二进制','客户端安全'])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM runs').fetchone()[0],0)
        self.assertEqual(self.store.settings(),before)

    def test_genuine_no_match_is_distinct_from_empty_database(self):
        self.store.ingest('bytedance',[{'external_id':'one','company':'字节跳动','title':'产品经理','url':'https://example.test/one'}])
        result=self.client.search(companies=['ByteDance'],sources=['字节跳动官网'],preset='reverse')
        self.assertEqual(result['search_status'],'no_match')
        self.assertEqual(result['candidate_count'],1)
        self.assertEqual(result['applied_filters']['companies'],['字节跳动'])
        self.assertEqual(result['data_status'],'partial')

    def test_reverse_match_strength_is_filterable(self):
        self.store.ingest('bytedance',[
            {'external_id':'direct','company':'字节跳动','title':'逆向工程师','description':'协议分析','url':'https://example.test/direct'},
            {'external_id':'bonus','company':'字节跳动','title':'数据分析师','description':'任职要求\n有风控经验。\n【加分项】\n有客户端逆向经验。','url':'https://example.test/bonus'},
        ])
        body={'companies':['字节跳动'],'sources':['bytedance'],'preset':'reverse'}
        result=self.client.search(**body)
        self.assertEqual(result['jobs'][0]['match_category'],'direct_title')
        self.assertEqual(result['category_counts']['bonus_skill'],1)
        narrowed=self.client.search(**body,match_categories=['direct_title','technical_description'])
        self.assertEqual(narrowed['total'],1)
        self.assertEqual(narrowed['category_excluded_count'],1)

    def test_cli_skips_blocked_sources_and_reports_failure(self):
        run=self.store.begin_run('bytedance')
        self.store.finish_run(run,'error','fixture network failure',error_code='NETWORK_ACCESS_DENIED')
        self.store.set_source('bytedance','error','fixture network failure')
        argv=['client.py','search','--url',self.base,'--preset','reverse','--companies','ByteDance','--sources','字节跳动官网','BOSS直聘','猎聘','--collect','--wait','0']
        stream=io.StringIO()
        with patch.dict(os.environ,{'JOB_HUNTER_API_TOKEN':'external-test-token'}), patch.object(sys,'argv',argv),contextlib.redirect_stdout(stream):
            code=client_main()
        result=json.loads(stream.getvalue())
        self.assertEqual(code,2)
        self.assertEqual(result['search_status'],'no_data')
        self.assertEqual(len(result['collection_skipped']),3)
        self.assertEqual(result['collection_tasks'],[])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM runs').fetchone()[0],1)


if __name__=='__main__':
    unittest.main()
