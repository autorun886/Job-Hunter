"""Bounded process-local cache with per-key request coalescing."""
import json
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future
from .matching import CATEGORIES, classify_reverse


class ResultCache:
    def __init__(self, max_entries=32, max_bytes=32 * 1024 * 1024, ttl=300, clock=time.monotonic):
        self.max_entries, self.max_bytes, self.ttl = max_entries, max_bytes, ttl
        self.clock = clock
        self.entries, self.pending = OrderedDict(), {}
        self.bytes = 0
        self.lock = threading.Lock()

    def get(self, key, compute):
        with self.lock:
            entry = self.entries.pop(key, None)
            if entry:
                expires, value, size = entry
                if expires > self.clock():
                    self.entries[key] = entry
                    return value, True
                self.bytes -= size
            future = self.pending.get(key)
            owner = future is None
            if owner:
                future = self.pending[key] = Future()
        if not owner:
            return future.result(), True
        try:
            value = compute()
            size = len(json.dumps(value, ensure_ascii=False).encode())
            with self.lock:
                if size <= self.max_bytes:
                    while self.entries and (len(self.entries) >= self.max_entries or self.bytes + size > self.max_bytes):
                        _, (_, _, removed) = self.entries.popitem(last=False)
                        self.bytes -= removed
                    self.entries[key] = (self.clock() + self.ttl, value, size)
                    self.bytes += size
            future.set_result(value)
            return value, False
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                self.pending.pop(key, None)


class SearchCache:
    def __init__(self, store, matcher):
        self.store, self.matcher = store, matcher
        self.cache = ResultCache()

    def search(self, filters):
        revision = self.store.job_revision()
        keys=['companies','sources','query','effective_query','city','education','experience','include_unspecified','recruitment_type','recruitment_season','rules','mode','favorite','preset','match_categories','exclude_ignored','only_new','since','workflow_status','sort']
        scope = {key: filters.get(key, False if key == 'favorite' else '') for key in keys}
        for key in ['companies', 'sources']:
            scope[key] = sorted(scope[key])
        key = (revision, json.dumps(scope, sort_keys=True))
        def compute():
            result=self.matcher(self.store.jobs(filters),filters['rules'],filters['mode'])
            accepted=result['jobs']
            counts={}
            if filters.get('preset')=='reverse':
                accepted=[classify_reverse(j) for j in accepted]
                counts={c:sum(j['match_category']==c for j in accepted) for c in CATEGORIES}
            selected=filters.get('match_categories',[])
            excluded=[j for j in accepted if selected and j.get('match_category') not in selected]
            jobs=[j for j in accepted if not selected or j.get('match_category') in selected]
            sort=filters.get('sort','relevance')
            if sort=='company':
                jobs.sort(key=lambda j:(j['company'],j['title']))
            elif sort=='recent':
                jobs.sort(key=lambda j:(j['first_seen'],j['title']),reverse=True)
            elif filters.get('preset')=='reverse':
                jobs.sort(key=lambda j:-j['match_score'])
            return {**result,'jobs':jobs,'category_counts':counts,'rule_match_count':len(accepted),'category_excluded_count':len(excluded),'category_excluded':excluded,'query_hint':filters.get('query_hint','')}
        value, hit = self.cache.get(key, compute)
        return {**value, 'revision': revision, 'cache_hit': hit}
