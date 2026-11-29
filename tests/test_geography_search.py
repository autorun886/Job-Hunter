import copy
import tempfile
import unittest
from unittest.mock import MagicMock,patch

from src.catalog import DEFAULTS,SOURCES
from src.domain import city_matches
from src.storage import Store
from src.tasks import Tasks


class GeographySearchTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.store=Store(self.directory.name);self.tasks=Tasks(self.store)
        self.filters={**copy.deepcopy(DEFAULTS),'companies':['苹果'],'sources':['apple'],'query':'Python','auto_refresh':False}
        self.source=next(s for s in SOURCES if s['id']=='apple')
        self.tasks.searches.retrieval.record(self.source,[],False,total=1001)

    def tearDown(self):self.tasks.stop.set();self.directory.cleanup()

    def test_province_expands_cities_without_requiring_province_text(self):
        for text in ['深圳','广州市天河区','东莞','China, Shenzhen','Guangdong, China']:
            self.assertTrue(city_matches(text,'广东省'),text)
        self.assertFalse(city_matches('杭州','广东省'))
        self.assertTrue(city_matches('Suzhou, China','江苏省'))
        self.assertTrue(city_matches('南宁','广西壮族自治区'))
        self.assertTrue(city_matches('杭州','广东省、浙江省'))
        self.assertFalse(city_matches('海南藏族自治州','海南省'))
        self.assertTrue(city_matches('海南藏族自治州','青海省'))
        self.assertTrue(city_matches('Beijing, China','Beijing'))

    def test_query_cache_preserves_multiple_terms_and_zero_results(self):
        for term in ['Python','Java']:
            self.tasks.searches.record(self.source,{**self.filters,'collection_keywords':[term]},'success')
        with patch.object(self.tasks,'submit') as submit:
            self.assertEqual(self.tasks.searches.submit(self.filters)['cached'],['apple'])
            self.assertEqual(self.tasks.searches.submit({**self.filters,'query':'Java'})['cached'],['apple'])
            submit.assert_not_called()

    def test_source_cooldown_and_error_backoff_cover_different_queries(self):
        self.store.set_source('apple','idle','')
        with patch.object(self.tasks,'submit') as submit:
            result=self.tasks.searches.submit(self.filters)
            self.assertGreaterEqual(result['cooldown'][0]['retry_after_seconds'],119);submit.assert_not_called()
        self.store.set_source('apple','error','网络异常')
        self.assertGreaterEqual(self.tasks.searches.submit({**self.filters,'query':'Other'})['cooldown'][0]['retry_after_seconds'],299)

    def test_small_unverified_keyword_sites_use_bounded_inventory_probe(self):
        with patch.object(self.tasks,'submit') as submit:
            result=self.tasks.searches.submit({**self.filters,'companies':['DeepSeek','月之暗面'],'sources':['deepseek','moonshot']})
            self.assertEqual(result['strategies'],{'deepseek':'probe','moonshot':'probe'})
            self.assertEqual(submit.call_count,2)
            self.assertEqual(submit.call_args.kwargs['config']['collection_keywords'],[])
            self.assertTrue(submit.call_args.kwargs['config']['_inventory_search'])

    def test_same_inflight_search_is_reused_and_settings_are_unchanged(self):
        before=self.store.settings()
        scope=self.tasks.scope(self.source,['苹果'],['逆向'])
        self.tasks.active['apple']={'scope':scope,'run_id':7}
        result=self.tasks.searches.submit({**self.filters,'query':'逆向岗'})
        self.assertEqual(result['keyword'],'逆向');self.assertEqual(result['reused'][0]['task_id'],7)
        self.assertEqual(self.store.settings(),before)
        self.tasks.active.clear()

    def test_native_collection_budget_caps_job_ingestion(self):
        import threading
        done=threading.Event()
        def collector(page,source,companies,enabled,**kwargs):
            rows=[{'external_id':str(i),'title':'Python工程师','company':'苹果','url':f'https://example.test/{i}','location':'上海'} for i in range(40)]
            kwargs['on_batch'](rows,'listing')
            raise AssertionError('原生搜索到达预算后不得继续翻页')
        fake_browser=MagicMock()
        with patch('src.tasks.browser_launch',return_value=fake_browser),patch('src.tasks.collect',side_effect=collector):
            result=self.tasks.searches.submit(self.filters)
            run=result['queued'][0]['task_id']
            # Joining the actual task thread through its persisted terminal state.
            import time
            deadline=time.monotonic()+8
            while time.monotonic()<deadline:
                with self.tasks.lock:active=bool(self.tasks.active)
                if not active:break
                done.wait(.02)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone()[0],20)
            self.assertEqual(db.execute('SELECT status FROM runs WHERE id=?',(run,)).fetchone()[0],'success')
        self.assertEqual(self.tasks.searches.submit(self.filters)['cached'],['apple'])


if __name__=='__main__':unittest.main()
