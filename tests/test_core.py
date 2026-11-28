import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from src.catalog import DEFAULTS
from src.rules import evaluate
from src.server import make_handler, validate_filters
from src.sessions import SessionStore
from src.storage import Store
from src.tasks import Tasks


def posting(**changes):
    return {"external_id": "one", "company": "DeepSeek", "title": "Python 大模型工程师", "description": "Python\n模型训练，正式岗位", "location": "杭州", "url": "https://example.test/job/one", **changes}


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = Store(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_source_identity_update_and_favorite_survive(self):
        added = self.store.ingest("deepseek", [posting()])
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET favorite=1 WHERE id=?", (added[0],))
        self.assertEqual(self.store.ingest("deepseek", [posting(title="更新标题")]), [])
        self.store.ingest("boss", [posting()])
        filters = {**DEFAULTS, "sources": ["deepseek", "boss"]}
        rows = self.store.jobs(filters)
        self.assertEqual(len(rows), 2)
        original = next(r for r in rows if r["source"] == "deepseek")
        self.assertEqual(original["title"], "更新标题")
        self.assertEqual(original["favorite"], 1)
        self.assertEqual(self.store.jobs({**filters, "companies": []}), [])
        self.assertEqual(self.store.jobs({**filters, "sources": []}), [])

    def test_include_any_exclusion_and_evidence(self):
        jobs = [posting(), posting(external_id="two", title="实习 Python 工程师")]
        rules = [
            {"field": "title", "kind": "include", "pattern": "python", "ignore_case": True},
            {"field": "title", "kind": "include", "pattern": "Rust"},
            {"field": "title", "kind": "exclude", "pattern": "实习"},
        ]
        output = evaluate(jobs, rules, "any")
        self.assertEqual(len(output["jobs"]), 1)
        self.assertIn("Python", output["jobs"][0]["evidence"][0]["snippet"])
        self.assertEqual(len(evaluate(jobs, rules, "all")["jobs"]), 0)

    def test_invalid_regex_and_catastrophic_backtracking(self):
        with self.assertRaisesRegex(ValueError, "语法"):
            evaluate([], [{"field": "title", "kind": "include", "pattern": "["}])
        with self.assertRaisesRegex(ValueError, "超过3秒"):
            evaluate([posting(title="a" * 10000 + "!")], [{"field": "title", "kind": "include", "pattern": "(a+)+$"}])

    def test_subscription_notifies_only_new_matching_jobs_once(self):
        filters = {**DEFAULTS, "rules": [{"field": "title", "kind": "include", "pattern": "Python"}]}
        with self.store.connect() as db:
            db.execute("INSERT INTO subscriptions(name,filters,created) VALUES (?,?,?)", ("fixture", json.dumps(filters), "2026-01-01"))
        added = self.store.ingest("deepseek", [posting(), posting(external_id="two", title="产品经理")])
        self.store.notify(added, evaluate)
        self.store.notify(added, evaluate)
        self.assertEqual(len(self.store.notifications()), 1)

    def test_validation(self):
        for invalid in [{"companies": ["不存在"]}, {"sources": "boss"}, {"interval_minutes": 0}, {"rules": [{"field": "no", "kind": "include", "pattern": "x"}]}]:
            with self.assertRaises(ValueError):
                validate_filters({**DEFAULTS, **invalid})

    def test_failed_task_keeps_observed_progress(self):
        run=self.store.begin_run('bytedance')
        self.store.set_source('bytedance','running','采集中')
        self.store.progress_run(run,'bytedance','已读取6页，正在补充详情',54)
        self.store.finish_run(run,'error','详情处理异常',error_code='COLLECTION_FAILED')
        with self.store.connect() as db:
            row=db.execute('SELECT * FROM runs WHERE id=?',(run,)).fetchone()
            self.assertEqual(row['count'],54)
            self.assertIsNotNone(row['ended'])
        self.store.progress_run(run,'bytedance','延迟进度事件',1)
        with self.store.connect() as db:
            row=db.execute('SELECT * FROM runs WHERE id=?',(run,)).fetchone()
            self.assertEqual(row['count'],54)
            self.assertEqual(row['message'],'详情处理异常')

    def test_tasks_respect_scope_and_pause_authentication(self):
        tasks = Tasks(self.store)
        source = {"id": "deepseek", "companies": ["DeepSeek"]}
        self.assertTrue(tasks.enabled(source))
        self.store.save_settings({**DEFAULTS, "companies": []})
        self.assertFalse(tasks.enabled(source))
        self.assertFalse(tasks.queue("deepseek"))
        self.store.save_settings({**DEFAULTS, "sources": ["boss"]})
        self.store.set_source("boss", "needs_login", "重新认证")
        self.assertEqual(tasks.refresh(), [])
        with self.assertRaisesRegex(ValueError, "待接入"):
            tasks.queue("liepin")
        with tasks.lock:
            tasks.active["boss"] = {"finish": threading.Event(), "cancel": threading.Event()}
        self.assertFalse(tasks.queue("boss", login=True))
        tasks.disconnect("boss")
        self.assertTrue(tasks.active["boss"]["cancel"].is_set())

    @unittest.skipUnless(os.name == "nt", "Windows DPAPI")
    def test_session_encrypted_and_disconnect_deletes(self):
        sessions = SessionStore(Path(self.directory.name) / "sessions")
        state = {"cookies": [{"name": "token", "value": "fixture-secret"}], "origins": []}
        sessions.save("boss", state)
        self.assertNotIn(b"fixture-secret", sessions.path("boss").read_bytes())
        self.assertEqual(sessions.load("boss"), state)
        Tasks(self.store).disconnect("boss")
        self.assertFalse(sessions.path("boss").exists())

    def test_http_guard_settings_search_and_export(self):
        tasks = Tasks(self.store)
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.store, tasks, "fixture-token", 0))
        port = server.server_address[1]
        server.RequestHandlerClass = make_handler(self.store, tasks, "fixture-token", port)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"
        def request(path, body=None, token="fixture-token"):
            data = None if body is None else json.dumps(body).encode()
            req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json", "X-Job-Hunter-Token": token})
            with urllib.request.urlopen(req) as response:
                return json.load(response)
        try:
            self.assertEqual(request("/api/health")["status"], "ok")
            with self.assertRaises(urllib.error.HTTPError) as error:
                request("/api/settings", DEFAULTS, token="wrong")
            self.assertEqual(error.exception.code, 403)
            config = {**DEFAULTS, "auto_refresh": False}
            request("/api/settings", config)
            self.store.ingest("deepseek", [posting()])
            hits = request("/api/search", config)["jobs"]
            self.assertEqual(len(hits), 1)
            self.assertTrue(request("/api/search", config)["cache_hit"])
            with urllib.request.urlopen(base + '/app.js') as response:
                etag = response.headers['ETag']
            with self.assertRaises(urllib.error.HTTPError) as not_modified:
                urllib.request.urlopen(urllib.request.Request(base + '/app.js', headers={'If-None-Match': etag}))
            self.assertEqual(not_modified.exception.code, 304)
            with urllib.request.urlopen(urllib.request.Request(base + '/api/state', headers={'Accept-Encoding':'gzip'})) as response:
                import gzip
                self.assertEqual(response.headers['Content-Encoding'], 'gzip')
                self.assertIn('token', json.loads(gzip.decompress(response.read())))
                state_etag = response.headers['ETag']
            with self.assertRaises(urllib.error.HTTPError) as unchanged_state:
                urllib.request.urlopen(urllib.request.Request(base + '/api/state', headers={'If-None-Match': state_etag}))
            self.assertEqual(unchanged_state.exception.code, 304)
            request("/api/favorite", {"id": hits[0]["id"], "favorite": True})
            self.assertFalse(request("/api/search", config)["cache_hit"])
            self.assertEqual(len(request("/api/search", {**config, "favorite": True})["jobs"]), 1)
            self.assertEqual(request("/api/matching/jobs", config)["schema_version"], 1)
            with self.assertRaises(urllib.error.HTTPError):
                request("/api/settings", {**config, "rules": [{"field": "title", "kind": "include", "pattern": "["}]})
            self.assertEqual(request("/api/state")["settings"]["rules"], [])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
