import tempfile
import unittest
from src.cache import SearchCache
from src.catalog import DEFAULTS
from src.relevance import rank_jobs
from src.rules import evaluate
from src.search_config import normalize_filters
from src.storage import Store


def job(identity,title,description='',**fields):
    return {'id':identity,'title':title,'description':description,'company':'DeepSeek','description_kind':'listing',
            'first_seen':'2020-01-01T00:00:00+00:00','observation_state':'stale',**fields}


class RelevanceTests(unittest.TestCase):
    def test_query_precedes_direction_completeness_and_recency(self):
        jobs=[job('body','逆向专家','Python开发',match_score=100,description_kind='full',first_seen='2030-01-01T00:00:00+00:00'),
              job('title','Python安全工程师',match_score=20),job('exact','Python',match_score=10)]
        result=rank_jobs(jobs,{'query':'Python','preset':'reverse'})
        self.assertEqual([j['id'] for j in result],['exact','title','body'])
        self.assertEqual(result[1]['relevance']['reason'],'标题命中搜索词')
        self.assertNotIn('relevance',jobs[0])

    def test_ascii_keywords_distinguish_java_from_javascript(self):
        rows=rank_jobs([job('fragment','JavaScript开发'),job('word','Java开发')],{'query':'Java'})
        self.assertEqual([r['id'] for r in rows],['word','fragment'])
        self.assertEqual(rank_jobs([job('cpp','C++开发')],{'query':'C++'})[0]['relevance']['keyword_tier'],4)

    def test_rule_terms_are_bounded_deduplicated_and_exclusions_do_not_score(self):
        rows=[job('body','软件岗','Python Frida IDA'),job('spam','Python工程师','Python '*100),job('coverage','Python Frida工程师','')]
        rules=[{'field':'all','kind':'include','pattern':'Python|Frida|IDA'},
               {'field':'description','kind':'exclude','pattern':'物流'}]
        result=rank_jobs(evaluate(rows,rules)['jobs'],{})
        self.assertEqual([r['id'] for r in result],['coverage','spam','body'])
        self.assertEqual(result[1]['relevance']['keyword_count'],1)
        rows=evaluate([job('zero','软件岗')],[{'field':'all','kind':'include','pattern':'(?=软)'}])['jobs']
        self.assertEqual(rows[0]['keyword_matches'],[])

    def test_field_scopes_and_secondary_ties(self):
        rows=evaluate([job('one','Python工程师','Python')],[{'field':'description','kind':'include','pattern':'Python'}])['jobs']
        ranked=rank_jobs(rows,{})
        self.assertEqual(ranked[0]['relevance']['keyword_tier'],2)
        rows=[job('new','Python岗',first_seen='2030-01-01T00:00:00+00:00'),job('full','Python岗',description_kind='full')]
        self.assertEqual(rank_jobs(rows,{'query':'Python'})[0]['id'],'full')
        self.assertEqual(rank_jobs(list(reversed(rows)),{'query':'Python'})[0]['id'],'full')

    def test_search_cache_sorts_before_paging_without_changing_other_sorts(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Store(directory)
            store.ingest('deepseek',[{'external_id':i,'company':'DeepSeek','title':title,'description':description,'url':'https://example.test/'+i}
                                    for i,title,description in [('old','Python','开发'),('new','最新岗位','Python开发')]])
            with store.connect() as db:
                db.execute("UPDATE jobs SET first_seen='2020-01-01T00:00:00+00:00' WHERE external_id='old'")
                db.execute("UPDATE jobs SET first_seen='2030-01-01T00:00:00+00:00' WHERE external_id='new'")
            cache=SearchCache(store,evaluate)
            filters=normalize_filters({**DEFAULTS,'sources':['deepseek'],'companies':['DeepSeek'],'query':'Python'})
            result=cache.search(filters)
            self.assertEqual([j['external_id'] for j in result['jobs']],['old','new'])
            self.assertTrue(cache.search(filters)['cache_hit'])
            self.assertEqual(cache.search({**filters,'sort':'recent'})['jobs'][0]['external_id'],'new')

    def test_smart_reverse_intent_uses_actual_rule_keywords(self):
        filters=normalize_filters({**DEFAULTS,'query':'逆向岗'})
        rows=evaluate([job('body','安全岗','Frida逆向'),job('title','逆向工程师','')],filters['rules'])['jobs']
        self.assertEqual(rank_jobs(rows,filters)[0]['id'],'title')
