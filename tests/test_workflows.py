import json
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch

from src.adapters import CollectionStopped, RateLimited
from src.catalog import DEFAULTS
from src.client import JobHunterClient
from src.rules import evaluate
from src.server import make_handler
from src.storage import Store
from src.tasks import Tasks


def job(identity='one',**changes):
    return {'external_id':identity,'company':'字节跳动','title':'逆向工程师','description':'职位要求\nAndroid协议分析，熟悉Frida。','description_kind':'full','location':'北京','url':f'https://example.test/{identity}',**changes}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.store=Store(self.directory.name)
        self.store.save_settings({**DEFAULTS,'auto_refresh':False,'companies':['字节跳动'],'sources':['bytedance']})
        self.tasks=Tasks(self.store)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(self.store,self.tasks,'ui',0,api_token='external'))
        port=self.server.server_address[1]
        self.server.RequestHandlerClass=make_handler(self.store,self.tasks,'ui',port,api_token='external')
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{port}'
        self.client=JobHunterClient('external',self.base)

    def tearDown(self):
        self.tasks.stop.set();self.server.shutdown();self.server.server_close();self.thread.join();self.directory.cleanup()

    def web_search(self,filters):
        request=urllib.request.Request(self.base+'/api/search',data=json.dumps({**DEFAULTS,'auto_refresh':False,**filters}).encode(),headers={'Content-Type':'application/json','X-Job-Hunter-Token':'ui'})
        with urllib.request.urlopen(request) as response:
            return json.load(response)

    def test_city_intent_and_business_unit_membership(self):
        self.store.ingest('bytedance',[job(title='逆向工程师 - Seed'),job('two',title='逆向工程师 - 通用安全')])
        scope={'companies':['字节跳动'],'sources':['bytedance'],'preset':'reverse'}
        a=self.client.search(**scope,city='北京');b=self.client.search(**scope,city='北京市')
        self.assertEqual([j['id'] for j in a['jobs']],[j['id'] for j in b['jobs']])
        intent=self.client.search(companies=['字节跳动'],sources=['bytedance'],query='逆向岗')
        self.assertEqual(intent['total'],2);self.assertTrue(intent['query_hint'])
        self.assertEqual(self.client.search(companies=['字节跳动'],sources=['bytedance'],query='逆向岗',query_mode='literal')['total'],0)
        seed=self.client.search(companies=['字节Seed'],sources=['bytedance'],preset='reverse')
        self.assertEqual(seed['total'],1)
        self.assertIn('字节Seed',seed['jobs'][0]['company_memberships'])

    def test_parent_company_includes_separate_portals_without_collecting_siblings(self):
        self.store.ingest('aliyun',[job(company='阿里云')])
        self.store.ingest('taotian',[job(company='淘天集团')])
        scope={'sources':['aliyun','taotian']}
        self.assertEqual(self.client.search(companies=['Alibaba'],**scope)['total'],2)
        self.assertEqual(self.client.search(companies=['Aliyun'],**scope)['total'],1)
        from src.catalog import SOURCES
        child={'companies':['阿里云'],'sources':['aliyun','taotian']}
        self.assertTrue(self.tasks.enabled(next(s for s in SOURCES if s['id']=='aliyun'),child))
        self.assertFalse(self.tasks.enabled(next(s for s in SOURCES if s['id']=='taotian'),child))

    def test_web_api_plan_and_subscription_share_categories(self):
        filters={'companies':['字节跳动'],'sources':['bytedance'],'city':'北京市','preset':'reverse','match_categories':['direct_title','technical_description']}
        plan=self.client.request('/search-plans',{'name':'北京逆向岗','filters':filters})['plan']
        sub=self.client.request('/subscriptions',{'name':'新机会','plan_id':plan['id']})['subscription']
        added=self.store.ingest('bytedance',[job(),job('bonus',title='数据分析师',description='职位要求\n风控数据分析。\n加分项\n客户端逆向。')])
        api=self.client.search(plan_id=plan['id'])
        web=self.web_search(filters)
        self.assertEqual([j['id'] for j in api['jobs']],[j['id'] for j in web['jobs']])
        self.assertEqual(api['total'],1)
        self.store.notify(added,evaluate)
        notifications=self.client.request('/notifications')['notifications']
        self.assertEqual(len(notifications),1)
        self.assertEqual(notifications[0]['subscription'],sub['id'])
        self.assertEqual(notifications[0]['job'],api['jobs'][0]['id'])
        self.client.request(f"/search-plans/{plan['id']}/update",{'filters':{**filters,'city':'上海'}})
        extra=self.store.ingest('bytedance',[job('later')]);self.store.notify(extra,evaluate)
        self.assertEqual(len(self.client.request('/notifications')['notifications']),1)

    def test_job_processing_and_full_description_survive_refresh(self):
        identity=self.store.ingest('bytedance',[job()])[0]
        scope={'companies':['字节跳动'],'sources':['bytedance']}
        self.assertEqual(self.client.search(**scope,only_new=True)['total'],1)
        self.client.request(f'/jobs/{identity}/state',{'seen':True,'workflow_status':'applied','note':'已自行投递','favorite':True})
        self.assertEqual(self.client.search(**scope,only_new=True)['total'],0)
        self.client.request(f'/jobs/{identity}/state',{'ignored':True})
        self.assertEqual(self.client.search(**scope)['total'],0)
        self.assertEqual(self.client.search(**scope,exclude_ignored=False)['total'],1)
        self.store.ingest('bytedance',[job(description='简短摘要',description_kind='listing')])
        stored=self.client.request('/jobs/'+identity)['job']
        self.assertIn('Frida',stored['description'])
        self.assertEqual(stored['listing_description'],'简短摘要')
        self.assertEqual(stored['workflow_status'],'applied');self.assertEqual(stored['note'],'已自行投递')
        self.assertTrue(stored['ignored']);self.assertTrue(stored['favorite'])

    def test_rate_limit_preserves_partial_results_and_reports_failure(self):
        def collector(page,source,companies,enabled,**options):
            options['on_batch']([job()],'listing')
            raise RateLimited('HTTP 429')
        with patch('src.tasks.collect',side_effect=collector),patch('src.tasks.browser_launch',return_value=MagicMock()):
            submission=self.client.collect(companies=['字节跳动'],sources=['bytedance'])
            task=self.client.wait(submission['tasks'][0]['task_id'],timeout=4)
        self.assertEqual(task['error_code'],'RATE_LIMITED')
        self.assertEqual(task['status'],'error')
        self.assertEqual(self.client.search(companies=['字节跳动'],sources=['bytedance'])['total'],1)

    def test_verified_empty_collection_retains_existing_jobs(self):
        self.store.ingest('bytedance',[job()])
        with patch('src.tasks.collect',return_value=[]),patch('src.tasks.browser_launch',return_value=MagicMock()):
            submission=self.client.collect(companies=['字节跳动'],sources=['bytedance'])
            task=self.client.wait(submission['tasks'][0]['task_id'],timeout=4)
        self.assertEqual(task['status'],'success')
        self.assertEqual(task['count'],0)
        self.assertEqual(self.client.search(companies=['字节跳动'],sources=['bytedance'])['total'],1)

    def test_public_challenge_is_reported_with_a_working_action(self):
        self.store.set_source('bytedance','needs_login','出现人工验证')
        plan=self.client.plan(companies=['字节跳动'],sources=['bytedance'])
        self.assertEqual(plan['sources'][0]['readiness'],'login_required')
        actions=[a for a in plan['next_actions'] if a['type']=='open_source']
        self.assertEqual(actions[0]['source'],'bytedance')

    def test_browser_queue_is_bounded_and_can_be_cancelled(self):
        entered=set();two_entered=threading.Event();release=threading.Event();lock=threading.Lock()
        def collector(page,source,companies,enabled,**options):
            with lock:
                entered.add(source['id'])
                if len(entered)==2:two_entered.set()
            release.wait(6)
            return [job(company=source.get('company') or source['companies'][0])]
        ids=['bytedance','deepseek','minimax']
        try:
            with patch('src.tasks.collect',side_effect=collector),patch('src.tasks.browser_launch',return_value=MagicMock()):
                submissions=self.client.collect(companies=['字节跳动','DeepSeek','MiniMax'],sources=ids)['tasks']
                self.assertTrue(two_entered.wait(5))
                waiting=next(t for t in submissions if t['source'] not in entered)
                self.client.cancel(waiting['task_id'])
                self.assertEqual(self.client.wait(waiting['task_id'],timeout=4)['status'],'stopped')
                self.assertEqual(len(entered),2)
                release.set()
                for task in submissions:
                    if task!=waiting:self.assertEqual(self.client.wait(task['task_id'],timeout=4)['status'],'success')
        finally:release.set()

    def test_streaming_cancel_and_resume_preserve_session_and_checkpoint(self):
        entered=threading.Event()
        first=job();second=job('two')
        calls=[]
        def collector(page,source,companies,enabled,**options):
            calls.append(options.get('resume'))
            publish=options['on_batch']
            if not options.get('resume'):
                publish([{**first,'description':'','description_kind':'listing'},{**second,'description':'','description_kind':'listing'}],'listing_complete')
                publish([first],'detail');entered.set()
                while enabled():
                    time.sleep(.01)
                raise CollectionStopped('测试取消')
            self.assertTrue(options['resume']['listing_complete'])
            self.assertIn('one',options['resume']['completed_details'])
            publish([second],'detail')
            return [first,second]
        self.tasks.sessions.save('bytedance',{'cookies':[],'origins':[]})
        browser=MagicMock()
        with patch('src.tasks.collect',side_effect=collector),patch('src.tasks.browser_launch',return_value=browser):
            submission=self.client.collect(companies=['字节跳动'],sources=['bytedance'],collection_keywords=['逆向'])
            identity=submission['tasks'][0]['task_id']
            self.assertTrue(entered.wait(4))
            self.assertFalse(self.client.task(identity)['terminal'])
            self.assertEqual(self.client.search(companies=['字节跳动'],sources=['bytedance'])['total'],2)
            self.client.request(f'/collections/{identity}/cancel',{})
            self.assertEqual(self.client.wait(identity,timeout=4)['status'],'stopped')
            for _ in range(100):
                if not self.tasks.active:break
                time.sleep(.01)
            self.assertTrue(self.tasks.sessions.path('bytedance').exists())
            resumed=self.client.request(f'/collections/{identity}/resume',{})['tasks'][0]['task_id']
            self.assertEqual(self.client.wait(resumed,timeout=4)['status'],'success')
            self.assertEqual(len(calls),2)
            self.assertEqual(self.client.search(companies=['字节跳动'],sources=['bytedance'])['total'],2)


if __name__=='__main__':
    unittest.main()
