"""Local-only Job Hunter HTTP application. Start: python server.py"""
import argparse
import gzip
import hashlib
import json
import mimetypes
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .catalog import COMPANIES, DEFAULTS, GROUPS, SOURCES, REVERSE_RULES
from .rules import evaluate
from .storage import Store, now
from .tasks import Tasks
from .cache import ResultCache, SearchCache
from .api_v1 import APIError, ExternalAPI
from .credentials import get_api_token
from .search_config import normalize_filters as validate_filters, portable_filters
from .domain import automatic_sources

ROOT = Path(__file__).resolve().parents[1]

def make_handler(store, tasks, token, port, api_token=None):
    searches = SearchCache(store, evaluate)
    external = ExternalAPI(store, tasks, searches, validate_filters)
    external_token = api_token or token
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Do not log request bodies, cookies or regex contents.
            pass

        def send_json(self, payload, status=200, conditional=False):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            etag = 'W/"' + hashlib.sha256(data).hexdigest() + '"' if conditional else None
            if etag and self.headers.get('If-None-Match') == etag:
                self.send_response(304)
                self.send_header('ETag', etag)
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                return
            compressed = len(data) > 1024 and 'gzip' in self.headers.get('Accept-Encoding', '')
            if compressed:
                data = gzip.compress(data, compresslevel=4)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header('Vary', 'Accept-Encoding')
            if etag:
                self.send_header('ETag', etag)
            if compressed:
                self.send_header('Content-Encoding', 'gzip')
            self.send_header("X-Content-Type-Options", "nosniff")
            try:
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # A navigation may close an in-flight preview request.

        def allowed_host(self):
            return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

        def external_request(self, method, path):
            request_id = secrets.token_hex(8)
            try:
                public = method == 'GET' and path in {'/api/v1/health', '/api/v1/openapi.json'}
                scheme, _, credential = self.headers.get('Authorization', '').partition(' ')
                if not public and (scheme.lower() != 'bearer' or not secrets.compare_digest(credential, external_token)):
                    raise APIError(401, 'UNAUTHENTICATED', '请使用外部API的 Bearer Token')
                if not self.allowed_host():
                    raise APIError(403, 'INVALID_HOST', '请使用本机地址访问')
                origin = self.headers.get('Origin')
                if origin and origin not in {f'http://127.0.0.1:{port}', f'http://localhost:{port}'}:
                    raise APIError(403, 'INVALID_ORIGIN', '请求来源无效')
                if method == 'POST':
                    if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                        raise APIError(415, 'UNSUPPORTED_MEDIA_TYPE', 'Content-Type 应为 application/json')
                    try:
                        length = int(self.headers.get('Content-Length', '0'))
                    except ValueError:
                        raise APIError(400, 'INVALID_BODY', 'Content-Length 无效') from None
                    if not 0 < length <= 2_000_000:
                        raise APIError(413, 'INVALID_BODY_SIZE', '请求体应在1至2000000字节之间')
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise APIError(400, 'INVALID_BODY', '请求体应为JSON对象')
                    payload, status = external.post(path, body)
                else:
                    payload, status = external.get(path)
                if path != '/api/v1/openapi.json':
                    payload = {**payload, 'request_id':request_id}
                return self.send_json(payload, status)
            except APIError as exc:
                return self.send_json({'error':{'code':exc.code,'message':str(exc),'details':exc.details},'request_id':request_id}, exc.status)
            except (ValueError, TypeError, KeyError) as exc:
                return self.send_json({'error':{'code':'INVALID_ARGUMENT','message':str(exc)},'request_id':request_id}, 400)
            except Exception:
                return self.send_json({'error':{'code':'INTERNAL_ERROR','message':'操作失败，请检查本地程序运行状态'},'request_id':request_id}, 500)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path.startswith('/api/v1/'):
                return self.external_request('GET', path)
            if not self.allowed_host():
                return self.send_json({"error": "请使用本机地址访问"}, 403)
            path = urlsplit(self.path).path
            if path=='/api/locations':
                from .geography import LOCATION_GROUPS,PROVINCE_VALUES
                return self.send_json({'groups':LOCATION_GROUPS,'province_values':PROVINCE_VALUES},conditional=True)
            if path == "/api/state":
                states = store.sources()
                with store.connect() as db:
                    counts = {r["source"]: r["n"] for r in db.execute("SELECT source,count(*) n FROM jobs GROUP BY source")}
                    total = db.execute("SELECT count(*) FROM jobs").fetchone()[0]
                    runs = [dict(r) for r in db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 30")]
                    for run in runs:
                        run['request'] = json.loads(run.get('request') or '{}')
                health=tasks.health.snapshot()
                for source in SOURCES:
                    states[source['id']]['retrieval_mode']=tasks.searches.retrieval.mode(source)
                    states[source['id']]['inventory']=tasks.searches.retrieval.state(source['id'])
                states['boss']['login_detail']=tasks.boss.login_status()
                return self.send_json({"token": token, "company_sources": {c:automatic_sources([c]) for c in COMPANIES}, "reverse_rules": REVERSE_RULES, "revision": store.job_revision(), "groups": [{"name": name, "companies": names.split("|")} for name, names in GROUPS], "sources": [{**s, **states[s["id"]], "count": counts.get(s["id"], 0), "session_saved": tasks.sessions.path(s["id"]).exists(),"health":health[s["id"]]} for s in SOURCES], "settings": {**DEFAULTS, **store.settings()}, "total": total, "runs": runs,'plans':store.plans()}, conditional=True)
            if path.startswith('/api/sources/') or path=='/api/search-plans' or path.startswith('/api/jobs/') or path in {'/api/subscriptions','/api/notifications'}:
                try:
                    payload,status=external.get(path.replace('/api/','/api/v1/',1))
                    return self.send_json(payload,status)
                except APIError as exc:
                    return self.send_json({'error':str(exc)},exc.status)
            if path == "/api/health":
                return self.send_json({"status": "ok"})
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            static = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css", '/api-docs':'api-docs.html'}.get(path)
            if not static:
                return self.send_json({"error": "路径不存在"}, 404)
            data = (ROOT / "web" / static).read_bytes()
            etag = 'W/"' + hashlib.sha256(data).hexdigest() + '"'
            if self.headers.get('If-None-Match') == etag:
                self.send_response(304)
                self.send_header('ETag', etag)
                self.send_header('Cache-Control', 'public, no-cache')
                self.end_headers()
                return
            compressed = 'gzip' in self.headers.get('Accept-Encoding', '')
            if compressed:
                data = gzip.compress(data, compresslevel=4)
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(static)[0] + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header('ETag', etag)
            self.send_header('Vary', 'Accept-Encoding')
            if compressed:
                self.send_header('Content-Encoding', 'gzip')
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            path = urlsplit(self.path).path
            if path.startswith('/api/v1/'):
                return self.external_request('POST', path)
            if not self.allowed_host() or self.headers.get("X-Job-Hunter-Token") != token:
                return self.send_json({"error": "本机会话校验失败，请刷新页面"}, 403)
            origin = self.headers.get("Origin")
            if origin and origin not in {f"http://localhost:{port}", f"http://127.0.0.1:{port}"}:
                return self.send_json({"error": "请求来源无效"}, 403)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 2_000_000:
                    raise ValueError("请求体大小无效")
                value = json.loads(self.rfile.read(length))
                if not isinstance(value, dict):
                    raise ValueError("请求应为对象")
                path = urlsplit(self.path).path
                if path.startswith('/api/sources/') and path.endswith('/health'):
                    payload,status=external.post(path.replace('/api/','/api/v1/',1),value)
                    return self.send_json(payload,status)
                if path=='/api/sources/boss/login/import':
                    payload,status=external.post('/api/v1/sources/boss/login/import',value)
                    return self.send_json(payload,status)
                if path == "/api/settings":
                    settings = validate_filters(value)
                    store.save_settings(settings)
                    return self.send_json({"settings": settings})
                if path == "/api/search":
                    remote=value.pop('remote_search',False)
                    if type(remote) is not bool:raise ValueError('官网搜索开关应为布尔值')
                    filters = validate_filters(value)
                    result = searches.search(filters)
                    result['coverage'] = store.coverage(filters)
                    result['applied_filters']=portable_filters(filters)
                    result['native_search']=tasks.searches.submit(filters) if remote and not filters.get('favorite') else None
                    result['queued']=[item['source'] for item in result['native_search']['queued']] if result['native_search'] else []
                    return self.send_json(result)
                if path.startswith(('/api/search-plans','/api/jobs/','/api/collections/')):
                    payload,status=external.post(path.replace('/api/','/api/v1/',1),value)
                    return self.send_json(payload,status)
                if path == "/api/favorite":
                    if type(value.get("favorite")) is not bool:
                        raise ValueError("收藏状态无效")
                    with store.connect() as db:
                        cursor = db.execute("UPDATE jobs SET favorite=? WHERE id=?", (int(value["favorite"]), value.get("id")))
                        if not cursor.rowcount:
                            raise ValueError("职位不存在")
                    return self.send_json({"ok": True})
                if path == "/api/refresh":
                    sid = value.get("source")
                    settings=validate_filters(value.get('filters',store.settings()))
                    if sid:
                        if sid not in settings['sources']:raise ValueError('该网站未启用')
                        settings['sources']=[sid]
                    native=tasks.searches.submit(settings,revalidate=True)
                    return self.send_json({'queued':[item['source'] for item in native['queued']],'native_search':native})
                if path in {"/api/login", "/api/login/complete", "/api/disconnect"}:
                    sid = value.get("source")
                    if sid not in [s["id"] for s in SOURCES]:
                        raise ValueError("来源无效")
                    if path == "/api/login":
                        queued = tasks.queue(sid, login=True)
                        return self.send_json({"queued": queued})
                    if path == "/api/login/complete":
                        tasks.confirm(sid)
                    else:
                        tasks.disconnect(sid)
                    return self.send_json({"ok": True})
                if path.startswith(('/api/subscriptions','/api/notifications')):
                    return self.send_json({'error':{'code':'FEATURE_REMOVED','message':'订阅提醒已移除'}},410)
                if path == "/api/matching/jobs":
                    filters = validate_filters(value)
                    return self.send_json({"schema_version": 1, "jobs": searches.search(filters)["jobs"]})
                return self.send_json({"error": "路径不存在"}, 404)
            except APIError as exc:
                return self.send_json({'error':str(exc)},exc.status)
            except (ValueError, TypeError, KeyError) as exc:
                return self.send_json({"error": str(exc)}, 400)
            except Exception:
                return self.send_json({"error": "操作失败，请检查本地存储及运行环境"}, 500)
    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument('--print-api-token', action='store_true', help='显示供外部程序使用的API凭证后退出')
    parser.add_argument('--reset-api-token', action='store_true', help='备份旧凭证并生成当前Windows账户可用的新令牌')
    args = parser.parse_args()
    if args.print_api_token and args.reset_api_token:
        parser.error('--print-api-token 与 --reset-api-token 请择一使用')
    api_token = get_api_token(args.data, create=not args.print_api_token, reset=args.reset_api_token)
    if args.print_api_token:
        print(api_token)
        return
    store = Store(args.data)
    tasks = Tasks(store)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(store, tasks, secrets.token_urlsafe(32), args.port, api_token=api_token))
    tasks.schedule()
    print(f"Job Hunter: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        tasks.stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
