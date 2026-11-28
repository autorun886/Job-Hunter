"""Reproducible synthetic benchmark; never touches personal data."""
import gzip
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.cache import SearchCache
from src.catalog import DEFAULTS
from src.rules import evaluate
from src.server import validate_filters
from src.storage import Store

with tempfile.TemporaryDirectory() as directory:
    store = Store(directory)
    store.ingest('deepseek', [dict(external_id=str(i),company='DeepSeek',title='Python engineer',description='training platform '*100,url='https://example.test/'+str(i)) for i in range(500)])
    filters = dict(DEFAULTS,auto_refresh=False,rules=[dict(field='title',kind='include',pattern='Python')])
    cache = SearchCache(store, evaluate)
    start = time.perf_counter()
    first = cache.search(validate_filters(filters))
    cold = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    for _ in range(20):
        warm = cache.search(validate_filters(filters))
    elapsed = (time.perf_counter() - start) * 1000 / 20
    payload = json.dumps(warm,ensure_ascii=False).encode()
    print(json.dumps(dict(jobs=500,cold_ms=round(cold,2),warm_average_ms=round(elapsed,2),warm_cache_hit=warm['cache_hit'],json_bytes=len(payload),gzip_bytes=len(gzip.compress(payload,compresslevel=4)))))
