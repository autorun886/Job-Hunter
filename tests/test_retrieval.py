import copy
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from src.catalog import DEFAULTS, SOURCES
from src.cache import SearchCache
from src.rules import evaluate
from src.storage import Store
from src.tasks import Tasks


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(self.temp.name)
        self.tasks = Tasks(self.store)
        self.policy = self.tasks.searches.retrieval
        self.source = next(s for s in SOURCES if s['id'] == 'moonshot')
        self.filters = {**copy.deepcopy(DEFAULTS), 'sources': ['moonshot'],
                        'companies': self.source['companies'], 'query': 'Python', 'auto_refresh': False}

    def tearDown(self):
        self.tasks.stop.set()
        self.temp.cleanup()

    def rows(self, count):
        return [{'external_id': str(i), 'title': 'Python', 'company': self.source['company'],
                 'url': f'https://example.test/{i}', 'description_kind': 'listing'} for i in range(count)]

    def run_collection(self, collector):
        with patch('src.tasks.browser_launch', return_value=MagicMock()), patch('src.tasks.collect', side_effect=collector):
            result = self.tasks.searches.submit(self.filters)
            self.assertEqual(len(result['queued']), 1)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                with self.tasks.lock:
                    active = bool(self.tasks.active)
                if not active:
                    return
                time.sleep(.01)
            self.fail('Collection did not terminate')

    def test_platforms_and_known_large_sources_always_dynamic(self):
        for sid in ['boss', 'bytedance', 'huawei', 'tencent']:
            source = next(s for s in SOURCES if s['id'] == sid)
            self.policy.record(source, self.rows(2), True)
            self.assertEqual(self.policy.mode(source), 'dynamic')

    def test_official_total_stops_large_probe_on_first_page(self):
        from src.adapters.enterprise import collect
        from src.retrieval import InventoryLimitReached
        with patch('src.adapters.enterprise.fetch', return_value=([], 1800)) as fetch:
            with self.assertRaises(InventoryLimitReached) as raised:
                collect(None, {'name': 'fixture', '_inventory_search': True}, [], lambda: True)
            self.assertEqual(raised.exception.total, 1800)
            self.assertEqual(fetch.call_count, 1)

    def test_inventory_pagination_continues_past_legacy_ten_page_budget(self):
        from src.adapters.enterprise import collect
        phases = []
        def fetch(page, source, number, keyword, state):
            rows = self.rows(220)[(number-1)*20:number*20]
            return rows, 220
        with patch('src.adapters.enterprise.fetch', side_effect=fetch) as request:
            rows = collect(None, {'name': 'fixture', '_inventory_search': True}, [], lambda: True,
                           on_batch=lambda rows, phase: phases.append(phase))
        self.assertEqual(len(rows), 220)
        self.assertEqual(request.call_count, 11)
        self.assertIn('snapshot_complete', phases)

    def test_mismatched_official_count_is_not_complete(self):
        from src.adapters.enterprise import collect
        phases = []
        with patch('src.adapters.enterprise.fetch', return_value=(self.rows(2), 3)):
            collect(None, {'name': 'fixture', '_inventory_search': True}, [], lambda: True,
                    on_batch=lambda rows, phase: phases.append(phase))
        self.assertNotIn('snapshot_complete', phases)

    def test_complete_inventory_is_keyword_free_and_reused_across_filters(self):
        def collect(page, source, companies, enabled, **options):
            self.assertEqual(options['keywords'], [])
            rows = self.rows(3)
            options['on_batch'](rows, 'listing')
            self.assertEqual(self.store.jobs(self.filters), [])  # staged until success
            options['on_batch'](rows, 'snapshot_complete')
            return rows
        self.run_collection(collect)
        self.assertEqual(self.policy.mode(self.source), 'snapshot')
        self.assertEqual(len(self.store.jobs(self.filters)), 3)
        with patch.object(self.tasks, 'submit') as submit:
            result = self.tasks.searches.submit({**self.filters, 'query': 'Java', 'city': '广东省', 'education': 'master'})
            self.assertEqual(result['cached'], ['moonshot'])
            submit.assert_not_called()

    def test_over_limit_and_page_budget_never_publish_snapshot(self):
        for count in [3, 1001]:
            with self.subTest(count=count):
                with self.store.connect() as db:
                    db.execute('DELETE FROM source_inventory')
                    db.execute("UPDATE sources SET last_attempt=NULL WHERE id='moonshot'")
                def collect(page, source, companies, enabled, **options):
                    rows = self.rows(count)
                    options['on_batch'](rows, 'listing')
                    options['on_batch'](rows, 'listing_complete')
                    return rows
                self.run_collection(collect)
                self.assertEqual(self.policy.mode(self.source), 'dynamic')
                self.assertIsNone(self.policy.state('moonshot')['snapshot_at'])
                self.assertEqual(self.store.jobs(self.filters), [])

    def test_failed_refresh_keeps_last_good_snapshot(self):
        rows = self.rows(2)
        self.store.ingest('moonshot', rows)
        self.policy.record(self.source, rows, True)
        before = self.policy.state('moonshot')
        def collect(page, source, companies, enabled, **options):
            options['on_batch'](self.rows(3), 'snapshot_complete')
            raise RuntimeError('interrupted details')
        with self.store.connect() as db:
            db.execute("UPDATE source_inventory SET snapshot_at='2000-01-01T00:00:00+00:00'")
        self.run_collection(collect)
        self.assertEqual(self.policy.state('moonshot')['job_ids'], before['job_ids'])
        self.assertEqual(len(self.store.jobs(self.filters)), 2)

    def test_snapshot_metadata_failure_rolls_back_job_updates(self):
        def collect(page, source, companies, enabled, **options):
            rows=self.rows(2)
            options['on_batch'](rows,'snapshot_complete')
            return rows
        with patch.object(self.policy,'record',side_effect=RuntimeError('disk fixture')):
            self.run_collection(collect)
        self.assertEqual(self.store.jobs(self.filters),[])
        self.assertIsNone(self.policy.state('moonshot'))

    def test_snapshot_membership_invalidates_cache_and_preserves_favorites(self):
        rows = self.rows(2)
        self.store.ingest('moonshot', rows)
        cache = SearchCache(self.store, evaluate)
        self.assertEqual(len(cache.search(self.filters)['jobs']), 2)
        self.policy.record(self.source, rows[:1], True)
        result = cache.search(self.filters)
        self.assertFalse(result['cache_hit'])
        self.assertEqual(len(result['jobs']), 1)
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET favorite=1 WHERE external_id='1'")
        self.assertEqual(len(self.store.jobs({**self.filters, 'favorite': True})), 1)
        self.policy.record(self.source, [], True)
        self.assertEqual(cache.search(self.filters)['jobs'], [])

    def test_revalidate_bypasses_freshness_but_respects_source_cooldown(self):
        self.policy.record(self.source, self.rows(1), True)
        with patch.object(self.tasks, 'submit', return_value={'source': 'moonshot', 'task_id': 9, 'reused': False}) as submit:
            self.assertEqual(self.tasks.searches.submit(self.filters)['cached'], ['moonshot'])
            self.assertEqual(len(self.tasks.searches.submit(self.filters, revalidate=True)['queued']), 1)
            self.store.set_source('moonshot', 'idle', '')
            self.assertEqual(len(self.tasks.searches.submit(self.filters, revalidate=True)['cooldown']), 1)
            self.assertEqual(submit.call_count, 1)


if __name__ == '__main__':
    unittest.main()
