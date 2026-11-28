import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .catalog import DEFAULTS, SOURCES
from .domain import BUSINESS_UNITS, city_matches, company_matches, company_memberships
from .requirements import enrich, matches as matches_requirements


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "jobs.sqlite3"
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS jobs (
                  id TEXT PRIMARY KEY, source TEXT NOT NULL, external_id TEXT NOT NULL,
                  company TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                  department TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
                  salary TEXT NOT NULL DEFAULT '', experience TEXT NOT NULL DEFAULT '',
                  education TEXT NOT NULL DEFAULT '', url TEXT NOT NULL,
                  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, status TEXT NOT NULL DEFAULT '在招',
                  favorite INTEGER NOT NULL DEFAULT 0, UNIQUE(source, external_id));
                CREATE INDEX IF NOT EXISTS jobs_scope ON jobs(source, company);
                CREATE TABLE IF NOT EXISTS revisions (id INTEGER PRIMARY KEY, value INTEGER NOT NULL);
                INSERT OR IGNORE INTO revisions VALUES (1,0);
                CREATE TRIGGER IF NOT EXISTS jobs_insert_revision AFTER INSERT ON jobs BEGIN UPDATE revisions SET value=value+1 WHERE id=1; END;
                CREATE TRIGGER IF NOT EXISTS jobs_update_revision AFTER UPDATE ON jobs BEGIN UPDATE revisions SET value=value+1 WHERE id=1; END;
                CREATE TRIGGER IF NOT EXISTS jobs_delete_revision AFTER DELETE ON jobs BEGIN UPDATE revisions SET value=value+1 WHERE id=1; END;
                CREATE TABLE IF NOT EXISTS sources (
                  id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'idle',
                  message TEXT NOT NULL DEFAULT '', last_success TEXT, last_attempt TEXT);
                CREATE TABLE IF NOT EXISTS runs (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, started TEXT, ended TEXT,
                  status TEXT, message TEXT, count INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS subscriptions (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, filters TEXT NOT NULL, created TEXT);
                CREATE TABLE IF NOT EXISTS notifications (
                  id INTEGER PRIMARY KEY AUTOINCREMENT, subscription INTEGER, job TEXT,
                  created TEXT, seen INTEGER DEFAULT 0, UNIQUE(subscription,job));
                CREATE TABLE IF NOT EXISTS search_plans (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,filters TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS collection_checkpoints (
                  run INTEGER PRIMARY KEY,source TEXT NOT NULL,payload TEXT NOT NULL,updated TEXT NOT NULL);
            """)
            job_columns={r['name'] for r in db.execute('PRAGMA table_info(jobs)')}
            for name,definition in {'ignored':'INTEGER NOT NULL DEFAULT 0','workflow_status':"TEXT NOT NULL DEFAULT 'new'",'note':"TEXT NOT NULL DEFAULT ''",'seen_at':'TEXT','listing_description':"TEXT NOT NULL DEFAULT ''",'description_kind':"TEXT NOT NULL DEFAULT 'legacy'",'detail_fetched_at':'TEXT', 'recruitment_type':"TEXT NOT NULL DEFAULT ''",'recruitment_season':"TEXT NOT NULL DEFAULT ''",'recruitment_label':"TEXT NOT NULL DEFAULT ''"}.items():
                if name not in job_columns:
                    db.execute(f'ALTER TABLE jobs ADD COLUMN {name} {definition}')
            if 'plan_id' not in {r['name'] for r in db.execute('PRAGMA table_info(subscriptions)')}:
                db.execute('ALTER TABLE subscriptions ADD COLUMN plan_id INTEGER')
            if 'scope_key' not in {r['name'] for r in db.execute('PRAGMA table_info(sources)')}:
                db.execute("ALTER TABLE sources ADD COLUMN scope_key TEXT NOT NULL DEFAULT ''")
            columns = {r['name'] for r in db.execute('PRAGMA table_info(runs)')}
            if 'error_code' not in columns:
                db.execute("ALTER TABLE runs ADD COLUMN error_code TEXT")
            if 'request' not in columns:
                db.execute("ALTER TABLE runs ADD COLUMN request TEXT NOT NULL DEFAULT '{}'")
            db.execute("INSERT OR IGNORE INTO settings VALUES (1,?)", (json.dumps(DEFAULTS),))
            db.executemany("INSERT OR IGNORE INTO sources(id) VALUES (?)", [(s["id"],) for s in SOURCES])
            # Reading, notes and favorites do not change keyword recommendations.
            db.executescript('''
                INSERT OR IGNORE INTO revisions VALUES (2,0);
                CREATE TRIGGER IF NOT EXISTS similar_insert_revision AFTER INSERT ON jobs BEGIN UPDATE revisions SET value=value+1 WHERE id=2; END;
                CREATE TRIGGER IF NOT EXISTS similar_delete_revision AFTER DELETE ON jobs BEGIN UPDATE revisions SET value=value+1 WHERE id=2; END;
                CREATE TRIGGER IF NOT EXISTS similar_update_revision AFTER UPDATE OF title,description,company,source,location,salary,education,experience,url,ignored ON jobs BEGIN UPDATE revisions SET value=value+1 WHERE id=2; END;
            ''')
            db.execute("UPDATE sources SET status='idle', message='上次任务已中断，可重新刷新' WHERE status IN ('running','waiting_login')")
            db.execute("UPDATE runs SET status='interrupted', ended=? WHERE ended IS NULL", (now(),))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def settings(self):
        with self.connect() as db:
            return {**DEFAULTS, **json.loads(db.execute("SELECT value FROM settings WHERE id=1").fetchone()[0])}

    def recommendation_revision(self):
        with self.connect() as db:
            return db.execute('SELECT value FROM revisions WHERE id=2').fetchone()[0]

    def job_revision(self):
        with self.connect() as db:
            return db.execute("SELECT value FROM revisions WHERE id=1").fetchone()[0]

    def save_settings(self, value):
        with self.connect() as db:
            db.execute("UPDATE settings SET value=? WHERE id=1", (json.dumps(value),))

    def sources(self):
        with self.connect() as db:
            return {r["id"]: dict(r) for r in db.execute("SELECT * FROM sources")}

    def set_source(self, source, status, message, success=False, scope=None):
        with self.connect() as db:
            db.execute("UPDATE sources SET status=?,message=?,last_attempt=? WHERE id=?", (status, message[:500], now(), source))
            if success:
                db.execute("UPDATE sources SET last_success=? WHERE id=?", (now(), source))
                if scope is not None:
                    db.execute("UPDATE sources SET scope_key=? WHERE id=?", (scope, source))

    def begin_run(self, source, request=None):
        with self.connect() as db:
            return db.execute("INSERT INTO runs(source,started,status,request) VALUES (?,?,'running',?)", (source, now(), json.dumps(request or {}))).lastrowid

    def finish_run(self, run, status, message, count=None, error_code=None):
        with self.connect() as db:
            db.execute("UPDATE runs SET ended=?,status=?,message=?,count=COALESCE(?,count),error_code=? WHERE id=?", (now(), status, message[:500], count, error_code, run))

    def progress_run(self, run, source, message, count=0):
        with self.connect() as db:
            cursor=db.execute('UPDATE runs SET message=?,count=? WHERE id=? AND ended IS NULL',(message[:500],count,run))
            if cursor.rowcount:
                db.execute("UPDATE sources SET message=? WHERE id=? AND status='running'",(message[:500],source))

    def ingest(self, source, jobs):
        stamp, added = now(), []
        with self.connect() as db:
            for job in jobs:
                identity = hashlib.sha256(f'{source}:{job["external_id"]}'.encode()).hexdigest()[:24]
                existed = db.execute("SELECT 1 FROM jobs WHERE id=?", (identity,)).fetchone()
                fields = ["external_id", "company", "title", "description", "department", "location", "salary", "experience", "education", "url"]
                values = [str(job.get(f, "")) for f in fields]
                kind=job.get('description_kind','listing')
                detail_at=job.get('detail_fetched_at') or (stamp if kind=='full' else None)
                listing=job.get('listing_description',job.get('description','') if kind!='full' else '')
                db.execute("""INSERT INTO jobs(id,source,external_id,company,title,description,department,location,salary,experience,education,url,first_seen,last_seen,description_kind,detail_fetched_at,listing_description,recruitment_type,recruitment_season,recruitment_label)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source,external_id) DO UPDATE SET
                company=excluded.company,title=excluded.title,
                description=CASE WHEN excluded.description_kind='full' THEN excluded.description WHEN jobs.description_kind IN ('full','legacy') AND jobs.description<>'' THEN jobs.description ELSE excluded.description END,
                description_kind=CASE WHEN excluded.description_kind='full' THEN 'full' WHEN jobs.description_kind IN ('full','legacy') AND jobs.description<>'' THEN jobs.description_kind ELSE excluded.description_kind END,
                detail_fetched_at=COALESCE(excluded.detail_fetched_at,jobs.detail_fetched_at),
                listing_description=CASE WHEN excluded.listing_description<>'' THEN excluded.listing_description ELSE jobs.listing_description END,
                department=excluded.department,
                location=excluded.location,salary=excluded.salary,experience=excluded.experience,education=excluded.education,
                recruitment_type=CASE WHEN excluded.recruitment_type<>'' THEN excluded.recruitment_type ELSE jobs.recruitment_type END,
                recruitment_season=CASE WHEN excluded.recruitment_season<>'' THEN excluded.recruitment_season ELSE jobs.recruitment_season END,
                recruitment_label=CASE WHEN excluded.recruitment_label<>'' THEN excluded.recruitment_label ELSE jobs.recruitment_label END,
                url=excluded.url,last_seen=excluded.last_seen,status='在招'""", [identity, source, *values, stamp, stamp,kind,detail_at,listing,job.get('recruitment_type',''),job.get('recruitment_season',''),job.get('recruitment_label','')])
                if not existed:
                    added.append(identity)
        return added

    def jobs(self, filters):
        companies, sources = filters.get("companies", []), filters.get("sources", [])
        if not companies or not sources:
            return []
        clauses, values = [], []
        indexed=set(companies)
        indexed.update(BUSINESS_UNITS[n][0] for n in companies if n in BUSINESS_UNITS)
        indexed.update(unit for unit,(parent,_) in BUSINESS_UNITS.items() if parent in companies)
        for field, selected in [("company", sorted(indexed)), ("source", sources)]:
            clauses.append(f"{field} IN ({','.join('?' for _ in selected)})")
            values.extend(selected)
        if filters.get("favorite"):
            clauses.append("favorite=1")
        if filters.get('exclude_ignored',True):
            clauses.append('ignored=0')
        if filters.get('only_new'):
            clauses.append('seen_at IS NULL')
        if filters.get('workflow_status'):
            clauses.append('workflow_status=?');values.append(filters['workflow_status'])
        with self.connect() as db:
            rows = [dict(r) for r in db.execute(f"SELECT * FROM jobs WHERE {' AND '.join(clauses)} ORDER BY first_seen DESC, title", values)]
        query, city = filters.get('effective_query',filters.get("query", "")).casefold(), filters.get("city", "")
        since=filters.get('since','')
        result=[]
        for row in rows:
            row=enrich(row)
            if not matches_requirements(row,filters):continue
            if not company_matches(row,companies) or not city_matches(row['location'],city):
                continue
            if since and datetime.fromisoformat(row['first_seen']) < datetime.fromisoformat(since.replace('Z','+00:00')):
                continue
            if query and query not in ' '.join(str(row[k]) for k in ['title','description','company','department']).casefold():
                continue
            row['company_memberships']=sorted(company_memberships(row))
            age=(datetime.now(timezone.utc)-datetime.fromisoformat(row['last_seen'])).total_seconds()
            row['observation_state']='stale' if age>7*86400 else 'recently_observed'
            result.append(row)
        return result

    def subscriptions(self):
        with self.connect() as db:
            rows=[dict(r) for r in db.execute("SELECT id,name,created,plan_id,filters FROM subscriptions ORDER BY id DESC")]
        for row in rows:
            plan=self.plan(row['plan_id']) if row['plan_id'] else None
            row['filters']=plan['filters'] if plan else json.loads(row['filters'])
        return rows

    def coverage(self, filters):
        companies, sources = filters['companies'], filters['sources']
        counts = {}
        scoped=self.jobs({**filters,'query':'','effective_query':'','city':'','education':'','experience':'','recruitment_type':'','recruitment_season':'','favorite':False,'only_new':False,'since':'','workflow_status':'','exclude_ignored':False})
        for row in scoped:
            entry=counts.setdefault(row['source'],{'count':0,'missing':0})
            entry['count']+=1;entry['missing']+=int(not row['description'])
        states = self.sources()
        selected = [s for s in SOURCES if s['id'] in sources and (not s['companies'] or set(s['companies']) & set(companies))]
        supported = {c for c in companies if any(s['adapter'] and (not s['companies'] or c in s['companies']) for s in selected)}
        return {'scope_count': sum(r['count'] for r in counts.values()), 'missing_description': sum(r['missing'] for r in counts.values()),'incomplete_details':sum(r['description_kind']!='full' for r in scoped),'stale_count':sum(r['observation_state']=='stale' for r in scoped),'coverage_limit':'仅代表已观察到的页面，尚未核实下架', 'uncovered_companies': [c for c in companies if c not in supported], 'sources': [{**states[s['id']], 'name': s['name'], 'adapter_ready': bool(s['adapter']), 'scope_count': counts.get(s['id'], {}).get('count', 0)} for s in selected]}

    def notify(self, added, matcher):
        if not added:
            return
        with self.connect() as db:
            subscriptions = list(db.execute("SELECT * FROM subscriptions"))
        from .cache import SearchCache
        from .rules import evaluate
        from .search_config import normalize_filters
        searches=SearchCache(self,evaluate)
        for sub in subscriptions:
            stored=self.plan(sub['plan_id']) if sub['plan_id'] else None
            filters=normalize_filters(stored['filters'] if stored else json.loads(sub['filters']))
            try:
                hits=[j for j in searches.search(filters)['jobs'] if j['id'] in added and j['first_seen']>=sub['created']]
            except ValueError:
                continue
            with self.connect() as db:
                db.executemany("INSERT OR IGNORE INTO notifications(subscription,job,created) VALUES (?,?,?)", [(sub["id"], j["id"], now()) for j in hits])

    def job_state(self, identity, changes):
        allowed={'favorite','ignored','workflow_status','note','seen'}
        if not changes or set(changes)-allowed:
            raise ValueError('职位状态字段无效')
        for field in ['favorite','ignored','seen']:
            if field in changes and type(changes[field]) is not bool:
                raise ValueError(f'{field} 应为布尔值')
        if 'workflow_status' in changes and changes['workflow_status'] not in {'new','researching','applied','interviewing','closed'}:
            raise ValueError('职位处理状态无效')
        if 'note' in changes and (not isinstance(changes['note'],str) or len(changes['note'])>5000):
            raise ValueError('备注最多5000字符')
        values={k:int(v) if k in {'favorite','ignored'} else v for k,v in changes.items() if k!='seen'}
        if 'seen' in changes:
            values['seen_at']=now() if changes['seen'] else None
        with self.connect() as db:
            cursor=db.execute('UPDATE jobs SET '+','.join(f'{k}=?' for k in values)+' WHERE id=?',[*values.values(),identity])
            if not cursor.rowcount:
                raise KeyError('职位不存在')
            return dict(db.execute('SELECT * FROM jobs WHERE id=?',(identity,)).fetchone())

    def plans(self):
        with self.connect() as db:
            rows=[dict(r) for r in db.execute('SELECT * FROM search_plans ORDER BY updated DESC,id DESC')]
        for row in rows:
            row['filters']=json.loads(row['filters'])
        return rows

    def plan(self, identity):
        with self.connect() as db:
            row=db.execute('SELECT * FROM search_plans WHERE id=?',(identity,)).fetchone()
        if not row:
            return None
        row=dict(row);row['filters']=json.loads(row['filters']);return row

    def save_plan(self,name,filters,identity=None):
        name=str(name).strip()
        if not name or len(name)>80:
            raise ValueError('方案名称应为1至80字符')
        stamp=now()
        with self.connect() as db:
            if identity is None:
                identity=db.execute('INSERT INTO search_plans(name,filters,created,updated) VALUES (?,?,?,?)',(name,json.dumps(filters),stamp,stamp)).lastrowid
            elif not db.execute('UPDATE search_plans SET name=?,filters=?,updated=? WHERE id=?',(name,json.dumps(filters),stamp,identity)).rowcount:
                raise KeyError('方案不存在')
        return self.plan(identity)

    def checkpoint(self,run):
        with self.connect() as db:
            row=db.execute('SELECT payload FROM collection_checkpoints WHERE run=?',(run,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_checkpoint(self,run,source,value):
        with self.connect() as db:
            db.execute('INSERT INTO collection_checkpoints VALUES (?,?,?,?) ON CONFLICT(run) DO UPDATE SET payload=excluded.payload,updated=excluded.updated',(run,source,json.dumps(value),now()))

    def jobs_by_ids(self,identities):
        rows=[]
        with self.connect() as db:
            for start in range(0,len(identities),400):
                batch=identities[start:start+400]
                rows.extend(dict(r) for r in db.execute(f"SELECT * FROM jobs WHERE id IN ({','.join('?' for _ in batch)})",batch))
        return rows

    def notifications(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT n.*, j.title,j.company,s.name FROM notifications n
              JOIN jobs j ON j.id=n.job JOIN subscriptions s ON s.id=n.subscription ORDER BY n.id DESC LIMIT 100""")]
