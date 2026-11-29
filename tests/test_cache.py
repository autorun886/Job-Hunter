import concurrent.futures
import tempfile
import threading
import unittest
from unittest.mock import Mock

from src.cache import ResultCache, SearchCache
from src.catalog import DEFAULTS
from src.rules import evaluate
from src.storage import Store
from src.tasks import Tasks


class CacheTests(unittest.TestCase):
    def test_periodic_refresh_uses_query_without_default_scan(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            tasks = Tasks(store)
            from src.catalog import SOURCES
            boss = next(s for s in SOURCES if s['id'] == 'boss')
            store.save_settings({**DEFAULTS, 'sources': ['boss'], 'companies': ['DeepSeek']})
            store.set_source('boss', 'idle', 'fixture', success=True, scope=tasks.scope(boss, ['DeepSeek']))
            tasks.queue = Mock(return_value=True)
            tasks.searches.submit=Mock(return_value={'queued':[{'source':'boss'}]})
            self.assertEqual(tasks.refresh(stale_only=True), ['boss'])
            self.assertFalse(tasks.searches.submit.call_args.kwargs['revalidate'])
            store.save_settings({**DEFAULTS, 'sources': ['boss'], 'companies': ['DeepSeek', '腾讯'],'query':'Python'})
            self.assertEqual(tasks.refresh(stale_only=True), ['boss'])
            self.assertEqual(tasks.searches.submit.call_args.args[0]['query'],'Python')
            tasks.queue.assert_not_called()
            self.assertNotEqual(tasks.scope(boss,['DeepSeek']),tasks.scope(boss,['DeepSeek','腾讯']))

    def test_ttl_lru_and_byte_budget(self):
        clock = [0]
        cache = ResultCache(max_entries=2, max_bytes=30, ttl=5, clock=lambda: clock[0])
        compute = Mock(return_value='fixture')
        self.assertFalse(cache.get('a', compute)[1])
        self.assertTrue(cache.get('a', compute)[1])
        clock[0] = 6
        self.assertFalse(cache.get('a', compute)[1])
        cache.get('b', compute)
        cache.get('c', compute)
        self.assertFalse(cache.get('a', compute)[1])
        cache.get('large', lambda: 'x' * 100)
        self.assertNotIn('large', cache.entries)
        self.assertLessEqual(cache.bytes, 30)

    def test_concurrent_requests_compute_once_and_failures_retry(self):
        cache = ResultCache()
        entered, release = threading.Event(), threading.Event()
        def calculate():
            entered.set()
            self.assertTrue(release.wait(3))
            return {'result': 1}
        compute = Mock(side_effect=calculate)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(cache.get, 'same', compute) for _ in range(4)]
            self.assertTrue(entered.wait(3))
            release.set()
            self.assertTrue(all(f.result()[0] == {'result': 1} for f in futures))
        self.assertEqual(compute.call_count, 1)
        fail = Mock(side_effect=ValueError('fixture'))
        for _ in range(2):
            with self.assertRaises(ValueError):
                cache.get('failure', fail)
        self.assertEqual(fail.call_count, 2)

    def test_revision_invalidates_on_ingest_favorite_and_delete(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory)
            matcher = Mock(side_effect=evaluate)
            cache = SearchCache(store, matcher)
            filters = {**DEFAULTS, 'auto_refresh': False}
            self.assertFalse(cache.search(filters)['cache_hit'])
            self.assertTrue(cache.search(filters)['cache_hit'])
            self.assertTrue(cache.search({**filters, 'companies': list(reversed(filters['companies']))})['cache_hit'])
            store.ingest('deepseek', [{'external_id':'one','company':'DeepSeek','title':'Python','url':'https://example.test/1'}])
            found = cache.search(filters)
            self.assertFalse(found['cache_hit'])
            self.assertEqual(len(found['jobs']), 1)
            with store.connect() as db:
                db.execute('UPDATE jobs SET favorite=1')
            self.assertFalse(cache.search(filters)['cache_hit'])
            self.assertEqual(cache.search(filters)['jobs'][0]['favorite'], 1)
            with store.connect() as db:
                db.execute('DELETE FROM jobs')
            self.assertEqual(cache.search(filters)['jobs'], [])


if __name__ == '__main__':
    unittest.main()
