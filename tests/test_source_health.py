import tempfile
import unittest
from unittest.mock import MagicMock, patch

from src.catalog import SOURCES
from src.source_health import ContractChanged, failure, validate_sample
from src.storage import Store
from src.tasks import Tasks
from src.adapters import AuthRequired, RateLimited


class SourceHealthTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.store=Store(self.directory.name);self.tasks=Tasks(self.store)
        self.health=self.tasks.health;self.source=next(s for s in SOURCES if s['id']=='apple')

    def tearDown(self):
        self.tasks.stop.set();self.directory.cleanup()

    def rows(self):return [{'external_id':'1','title':'工程师','company':'苹果','url':'https://jobs.apple.com/zh-cn/details/1','location':'上海'}]

    def probe(self,collector,previous=None):
        with patch('src.source_health.browser_launch'),patch('playwright.sync_api.sync_playwright'),patch('src.source_health.collect',side_effect=collector):
            return self.health.probe(self.source,previous or {})

    def test_probe_stops_after_first_batch_and_never_ingests(self):
        original=(self.store.job_revision(),self.store.settings(),self.store.sources())
        def collector(*args,**kwargs):
            kwargs['on_batch'](self.rows(),'listing')
            raise AssertionError('不得继续采集详情或下一页')
        self.assertEqual(self.probe(collector)[0],'healthy')
        self.assertEqual(original,(self.store.job_revision(),self.store.settings(),self.store.sources()))

    def test_empty_is_distinct_from_regression_and_missing_fields(self):
        self.assertEqual(self.probe(lambda *a,**k:[])[0],'empty')
        self.assertEqual(self.probe(lambda *a,**k:[],{'last_nonempty_size':3})[1],'EMPTY_REGRESSION')
        rows=self.rows();rows[0]['location']=''
        self.assertEqual(self.probe(lambda *a,**k:rows)[1],'FIELDS_INCOMPLETE')

    def test_contract_and_auth_failures_are_not_healthy(self):
        row=self.rows()[0];row['title']=''
        with self.assertRaises(ContractChanged):validate_sample([row])
        self.assertEqual(failure(ContractChanged('字段变化'))[0],'changed')
        self.assertEqual(failure(AuthRequired('人工验证'))[0],'login_required')
        self.assertEqual(failure(RateLimited('429'))[0],'rate_limited')
        self.assertEqual(failure(RuntimeError('HTTP 404'))[0],'changed')
        self.assertEqual(failure(RuntimeError('net::ERR_NETWORK_ACCESS_DENIED'))[1],'NETWORK_ACCESS_DENIED')
        self.assertEqual(failure(RuntimeError('职位接口网络请求失败'))[0],'network_error')

    def test_results_persist_are_bounded_and_remember_last_positive(self):
        with self.store.connect() as db:db.execute("INSERT INTO source_health(source,status) VALUES ('apple','unchecked')")
        self.health.record('apple','healthy','LIST_CONTRACT_OK','列表正常',3,12)
        for _ in range(12):self.health.record('apple','empty','VERIFIED_EMPTY','空列表',0,4)
        self.assertEqual(len(self.health.history('apple')),10)
        self.assertEqual(self.health.snapshot()['apple']['last_nonempty_size'],3)
        with self.store.connect() as db:db.execute("UPDATE source_health SET checked_at='2020-01-01T00:00:00+00:00' WHERE source='apple'")
        self.assertTrue(self.health.snapshot()['apple']['stale'])

    def test_unimplemented_and_missing_session_do_not_launch_browser(self):
        self.assertFalse(any(s['id'] in {'baidu','liepin'} or not s['adapter'] for s in SOURCES))
        for sid,expected in [('boss','login_required')]:
            source=next(s for s in SOURCES if s['id']==sid)
            with patch('src.source_health.browser_launch') as launch:
                self.assertEqual(self.health.probe(source,{})[0],expected);launch.assert_not_called()


if __name__=='__main__':unittest.main()
