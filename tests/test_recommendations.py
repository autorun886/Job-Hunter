import tempfile
import unittest

from src.recommendations import Recommendations, tokens
from src.storage import Store


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.store=Store(self.directory.name)
        self.store.ingest('deepseek',[
            {'external_id':'a','company':'DeepSeek','title':'Android 逆向安全工程师','description':'任职要求：本科，熟悉 Android Frida IDA 二进制分析与漏洞研究','url':'https://example.test/a'},
            {'external_id':'b','company':'DeepSeek','title':'Android 安全研究员','description':'任职要求：本科，使用 Frida IDA 进行逆向、漏洞研究','url':'https://example.test/b'},
            {'external_id':'c','company':'DeepSeek','title':'财务审计主管','description':'负责财务审计、预算与会计工作，有团队协作能力','url':'https://example.test/c'},
            {'external_id':'d','company':'DeepSeek','title':'Android 安全研究员','description':'Frida IDA 逆向 漏洞研究','url':'https://example.test/d'},
        ])
        self.recommendations=Recommendations(self.store)
        with self.store.connect() as db:
            self.ids={row['external_id']:row['id'] for row in db.execute('SELECT id,external_id FROM jobs')}

    def tearDown(self):
        self.directory.cleanup()

    def test_relevance_explanation_deduplication_and_read_only(self):
        jobs=self.recommendations.for_job(self.ids['a'])
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0]['title'],'Android 安全研究员')
        self.assertIn('frida',jobs[0]['shared_keywords'])
        self.assertNotIn('description',jobs[0])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM jobs WHERE seen_at IS NOT NULL').fetchone()[0],0)

    def test_cache_invalidates_when_jobs_ignored_or_added(self):
        self.assertTrue(self.recommendations.for_job(self.ids['a']))
        revision=self.store.recommendation_revision()
        self.store.job_state(self.ids['a'],{'seen':True,'favorite':True,'note':'保留备注'})
        self.assertEqual(self.store.recommendation_revision(),revision)
        for key in ['b','d']:
            self.store.job_state(self.ids[key],{'ignored':True})
        self.assertEqual(self.recommendations.for_job(self.ids['a']),[])
        self.store.ingest('deepseek',[{'external_id':'e','company':'DeepSeek','title':'Android 漏洞研究','description':'Frida IDA 逆向 安全','url':'https://example.test/e'}])
        self.assertEqual(self.recommendations.for_job(self.ids['a'])[0]['title'],'Android 漏洞研究')

    def test_technical_aliases_and_sparse_jobs(self):
        self.assertIn('cpp',tokens('C++ Golang 安卓 K8s'))
        self.assertIn('android',tokens('C++ Golang 安卓 K8s'))
        self.assertEqual(self.recommendations.for_job(self.ids['c']),[])

    def test_duplicate_descriptions_and_generic_recruiting_language(self):
        description='Android Frida IDA 二进制逆向安全分析与漏洞研究。'*8
        self.store.ingest('deepseek',[
            {'external_id':'e','company':'DeepSeek','title':'Android 逆向专家甲','description':description,'url':'https://example.test/e'},
            {'external_id':'f','company':'DeepSeek','title':'Android 逆向专家乙','description':description,'url':'https://example.test/f'},
        ])
        jobs=self.recommendations.for_job(self.ids['a'])
        self.assertEqual(sum(j['title'].startswith('Android 逆向专家') for j in jobs),1)
        self.assertFalse(tokens('excellent communication skills and strong interpersonal ability'))
