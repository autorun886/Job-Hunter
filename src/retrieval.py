"""Persistent retrieval policy, independent of the current user's search terms.

Only adapters emitting snapshot_complete can publish a complete inventory.
Unknown inventories are probed with a bounded, keyword-free listing request.
"""
import json
from .storage import now

SNAPSHOT_LIMIT = 1000
DETAIL_CACHE_TTL = 30 * 24 * 60 * 60
PROBE_ADAPTERS = {'moka', 'feishu', 'deepseek', 'apple', 'alibaba', 'meituan',
                  'netease', 'jd', 'ctrip', 'xiaomi', 'xiaohongshu', 'mihoyo'}
LARGE_SOURCES = {'bytedance', 'tencent', 'alibaba', 'meituan', 'netease',
                 'kuaishou', 'jd', 'didi', 'ctrip', 'xiaomi', 'xiaohongshu',
                 'huawei', 'huawei-campus', 'huawei-intern', 'lenovo', 'nvidia'}


class InventoryLimitReached(BaseException):
    """A bounded probe stopped; this is never evidence of a complete inventory."""
    def __init__(self, rows, total=None):
        super().__init__('Inventory probe exceeded its budget')
        self.rows = rows
        self.total = total


class RetrievalPolicy:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS source_inventory (
                source TEXT PRIMARY KEY, mode TEXT NOT NULL, observed_count INTEGER NOT NULL,
                checked_at TEXT NOT NULL, snapshot_at TEXT, job_ids TEXT NOT NULL DEFAULT '[]',
                full_details INTEGER NOT NULL DEFAULT 0)''')

    def state(self, sid):
        with self.store.connect() as db:
            row = db.execute('SELECT * FROM source_inventory WHERE source=?', (sid,)).fetchone()
        return dict(row) if row else None

    def mode(self, source):
        if source.get('login') or not source.get('companies') or source['id'] in LARGE_SOURCES:
            return 'dynamic'
        state = self.state(source['id'])
        if state:
            return state['mode']
        return 'probe' if source.get('adapter') in PROBE_ADAPTERS else 'dynamic'

    def record(self, source, rows, complete, total=None, db=None):
        """Keep the last good snapshot when a new inventory is truncated."""
        ids = sorted({row['external_id'] for row in rows})
        full = sum(row.get('description_kind') == 'full' for row in rows)
        count = total if total is not None else len(ids)
        mode = 'snapshot' if complete and count <= SNAPSHOT_LIMIT else 'dynamic'
        stamp = now()
        from contextlib import nullcontext
        with self.store.connect() if db is None else nullcontext(db) as connection:
            connection.execute('''INSERT INTO source_inventory
                (source,mode,observed_count,checked_at,snapshot_at,job_ids,full_details)
                VALUES (?,?,?,?,?,?,?) ON CONFLICT(source) DO UPDATE SET
                mode=excluded.mode,observed_count=excluded.observed_count,checked_at=excluded.checked_at,
                snapshot_at=COALESCE(excluded.snapshot_at,source_inventory.snapshot_at),
                job_ids=CASE WHEN excluded.snapshot_at IS NOT NULL THEN excluded.job_ids ELSE source_inventory.job_ids END,
                full_details=CASE WHEN excluded.snapshot_at IS NOT NULL THEN excluded.full_details ELSE source_inventory.full_details END''',
                (source['id'], mode, count, stamp, stamp if mode == 'snapshot' else None,
                 json.dumps(ids), full))
            connection.execute('UPDATE revisions SET value=value+1 WHERE id=1')
