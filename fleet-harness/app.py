#!/usr/bin/env python3
"""Fleet harness proof spike: canonical memory + task lease service.
Stdlib only. SQLite locally, Postgres (Neon) when DATABASE_URL set + psycopg present.
REST + MCP (JSON-RPC over HTTP POST /mcp). Free-tier sized."""
import hashlib, hmac, json, os, re, secrets, sqlite3, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

SECRET_PATTERNS = [
    re.compile(r'sk-[A-Za-z0-9_\-]{16,}'),
    re.compile(r'AKIA[0-9A-Z]{16}'),
    re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}'),
    re.compile(r'(?i)(password|passwd|api[_-]?key|secret|token)\s*[:=]\s*\S+'),
    re.compile(r'(?i)Bearer\s+[A-Za-z0-9_\-\.]{16,}'),
    re.compile(r'postgres(?:ql)?://[^\s]+'),
]
def redact(text):
    if not isinstance(text, str): return text
    for p in SECRET_PATTERNS: text = p.sub('[REDACTED]', text)
    return text
def redact_obj(o):
    if isinstance(o, str): return redact(o)
    if isinstance(o, dict): return {k: redact_obj(v) for k, v in o.items()}
    if isinstance(o, list): return [redact_obj(v) for v in o]
    return o

SCHEMA_COMMON = [
"""CREATE TABLE IF NOT EXISTS agents(id TEXT PRIMARY KEY, name TEXT, token_hash TEXT, scopes TEXT, budget_tokens INTEGER DEFAULT 100000, created_at REAL)""",
"""CREATE TABLE IF NOT EXISTS memories(id {PK}, project TEXT, key TEXT, value TEXT, version INTEGER, superseded_by INTEGER, provenance TEXT, author TEXT, created_at REAL)""",
"""CREATE TABLE IF NOT EXISTS tasks(id {PK}, project TEXT, title TEXT, status TEXT DEFAULT 'open', owner TEXT, lease_expires REAL, fencing INTEGER DEFAULT 0, created_at REAL, updated_at REAL)""",
"""CREATE TABLE IF NOT EXISTS evidence(id {PK}, task_id INTEGER, kind TEXT, body TEXT, author TEXT, created_at REAL)""",
"""CREATE TABLE IF NOT EXISTS audit(id {PK}, actor TEXT, action TEXT, detail TEXT, created_at REAL)""",
"""CREATE TABLE IF NOT EXISTS usage(id {PK}, agent TEXT, tokens INTEGER, created_at REAL)""",
]

class DB:
    # Neon idle rule: lazy connect, close after 60s idle, no polling/watchdog
    # queries, health never touches DB. Neon then suspends at its own timeout,
    # preserving the 100 CU-hour/month free allowance.
    def __init__(self, url=None, path='fleet.db'):
        self.pg = bool(url); self.url = url; self.path = path
        self.lock = threading.Lock(); self.conn = None; self.last_use = 0
        self._schema_done = False
        if not self.pg: self._connect()
    def _connect(self):
        if self.conn is not None: return
        if self.pg:
            import psycopg
            self.conn = psycopg.connect(self.url, autocommit=True, connect_timeout=15)
            pk = 'SERIAL PRIMARY KEY'
        else:
            self.conn = sqlite3.connect(self.path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            pk = 'INTEGER PRIMARY KEY AUTOINCREMENT'
        if not self._schema_done:
            for stmt in SCHEMA_COMMON:
                cur = self.conn.cursor(); cur.execute(stmt.format(PK=pk))
            if not self.pg: self.conn.commit()
            self._schema_done = True
        self.last_use = time.time()
        if self.pg:
            t = threading.Timer(65, self._close_if_idle); t.daemon = True; t.start()
    def _close_if_idle(self):
        with self.lock:
            if self.conn is not None and time.time() - self.last_use >= 60:
                try: self.conn.close()
                except Exception: pass
                self.conn = None
            elif self.conn is not None:
                t = threading.Timer(65, self._close_if_idle); t.daemon = True; t.start()
    def _q(self, sql):
        return sql.replace('?', '%s') if self.pg else sql
    def execute(self, sql, args=()):
        with self.lock:
            self._connect(); self.last_use = time.time()
            cur = self.conn.cursor()
            cur.execute(self._q(sql), args)
            if not self.pg: self.conn.commit()
            return cur
    def one(self, sql, args=()):
        cur = self.execute(sql, args)
        row = cur.fetchone()
        if row is None: return None
        if self.pg:
            cols = [d.name for d in cur.description]
            return dict(zip(cols, row))
        return dict(row)
    def all(self, sql, args=()):
        cur = self.execute(sql, args)
        rows = cur.fetchall()
        if self.pg:
            cols = [d.name for d in cur.description]
            return [dict(zip(cols, r)) for r in rows]
        return [dict(r) for r in rows]
    def insert_id(self, sql, args=()):
        if self.pg:
            return self.one(sql + ' RETURNING id', args)['id']
        return self.execute(sql, args).lastrowid

class Fleet:
    def __init__(self, db):
        self.db = db
        admin = os.environ.get('FLEET_ADMIN_TOKEN')
        if admin:
            self.upsert_agent('admin', 'admin', admin, ['*'], 10**9)
    # --- agents/auth ---
    def upsert_agent(self, aid, name, token, scopes, budget=100000):
        h = hashlib.sha256(token.encode()).hexdigest()
        ex = self.db.one('SELECT id FROM agents WHERE id=?', (aid,))
        if ex:
            self.db.execute('UPDATE agents SET token_hash=?, scopes=?, budget_tokens=? WHERE id=?',
                            (h, json.dumps(scopes), budget, aid))
        else:
            self.db.execute('INSERT INTO agents(id,name,token_hash,scopes,budget_tokens,created_at) VALUES(?,?,?,?,?,?)',
                            (aid, name, h, json.dumps(scopes), budget, time.time()))
        return {'agent': aid, 'scopes': scopes}
    def auth(self, token):
        if not token: return None
        h = hashlib.sha256(token.encode()).hexdigest()
        a = self.db.one('SELECT * FROM agents WHERE token_hash=?', (h,))
        if a and hmac.compare_digest(a['token_hash'], h):
            a['scopes'] = json.loads(a['scopes'] or '[]')
            return a
        return None
    def require(self, agent, scope):
        if not agent: raise PermissionError('unauthorized')
        if '*' not in agent['scopes'] and scope not in agent['scopes']:
            raise PermissionError(f'scope denied: {scope}')
    def audit(self, actor, action, detail=''):
        self.db.execute('INSERT INTO audit(actor,action,detail,created_at) VALUES(?,?,?,?)',
                        (actor, action, redact(str(detail))[:500], time.time()))
    def check_budget(self, agent, add=0):
        used = self.db.one('SELECT COALESCE(SUM(tokens),0) AS t FROM usage WHERE agent=?', (agent['id'],))['t']
        if used + add > agent['budget_tokens']:
            raise PermissionError('budget hard stop')
        return {'used': int(used), 'budget': agent['budget_tokens']}
    # --- memory ---
    def memory_write(self, agent, project, key, value, provenance=''):
        self.require(agent, f'memory:write:{project}')
        value = redact(value)
        cur = self.db.one('SELECT * FROM memories WHERE project=? AND key=? AND superseded_by IS NULL ORDER BY version DESC', (project, key))
        version = (cur['version'] + 1) if cur else 1
        mid = self.db.insert_id('INSERT INTO memories(project,key,value,version,provenance,author,created_at) VALUES(?,?,?,?,?,?,?)',
                                (project, key, value, version, redact(provenance), agent['id'], time.time()))
        if cur:
            self.db.execute('UPDATE memories SET superseded_by=? WHERE id=?', (mid, cur['id']))
        self.audit(agent['id'], 'memory_write', f'{project}/{key} v{version}')
        return {'id': mid, 'version': version, 'supersedes': cur['id'] if cur else None}
    def memory_read(self, agent, project, key):
        self.require(agent, f'memory:read:{project}')
        row = self.db.one('SELECT * FROM memories WHERE project=? AND key=? AND superseded_by IS NULL ORDER BY version DESC', (project, key))
        return row or {'found': False}
    def memory_history(self, agent, project, key):
        self.require(agent, f'memory:read:{project}')
        return self.db.all('SELECT id,version,superseded_by,provenance,author,created_at FROM memories WHERE project=? AND key=? ORDER BY version', (project, key))
    # --- tasks ---
    def task_create(self, agent, project, title):
        self.require(agent, f'task:write:{project}')
        tid = self.db.insert_id('INSERT INTO tasks(project,title,created_at,updated_at) VALUES(?,?,?,?)',
                                (project, redact(title), time.time(), time.time()))
        self.audit(agent['id'], 'task_create', str(tid))
        return {'id': tid, 'status': 'open'}
    def task_claim(self, agent, task_id, lease_seconds=300):
        task = self.db.one('SELECT * FROM tasks WHERE id=?', (task_id,))
        if not task: raise KeyError('task not found')
        self.require(agent, f"task:claim:{task['project']}")
        self.check_budget(agent, 1)
        now = time.time()
        if task['owner'] == agent['id'] and task['lease_expires'] and task['lease_expires'] > now and task['status'] != 'done':
            return task  # idempotent re-claim, no fencing bump
        cur = self.db.execute(
            "UPDATE tasks SET owner=?, lease_expires=?, fencing=fencing+1, status='claimed', updated_at=? "
            "WHERE id=? AND status!='done' AND (owner IS NULL OR lease_expires<?)",
            (agent['id'], now + lease_seconds, now, task_id, now))
        if cur.rowcount == 0:
            raise PermissionError('already claimed / lease active')
        row = self.db.one('SELECT * FROM tasks WHERE id=?', (task_id,))
        self.audit(agent['id'], 'task_claim', f"{task_id} fencing={row['fencing']}")
        return row
    def task_heartbeat(self, agent, task_id, fencing, lease_seconds=300):
        now = time.time()
        cur = self.db.execute('UPDATE tasks SET lease_expires=?, updated_at=? WHERE id=? AND owner=? AND fencing=?',
                              (now + lease_seconds, now, task_id, agent['id'], fencing))
        if cur.rowcount == 0: raise PermissionError('stale fencing token / not owner')
        return {'id': task_id, 'lease_expires': now + lease_seconds, 'fencing': fencing}
    def task_complete(self, agent, task_id, fencing, evidence=''):
        cur = self.db.execute("UPDATE tasks SET status='done', updated_at=? WHERE id=? AND owner=? AND fencing=?",
                              (time.time(), task_id, agent['id'], fencing))
        if cur.rowcount == 0: raise PermissionError('stale fencing token / not owner')
        if evidence: self.evidence_add(agent, task_id, 'completion', evidence)
        self.audit(agent['id'], 'task_complete', str(task_id))
        return {'id': task_id, 'status': 'done'}
    def evidence_add(self, agent, task_id, kind, body):
        eid = self.db.insert_id('INSERT INTO evidence(task_id,kind,body,author,created_at) VALUES(?,?,?,?,?)',
                                (task_id, kind, redact(body), agent['id'], time.time()))
        return {'id': eid}
    def usage_record(self, agent, tokens):
        self.check_budget(agent, tokens)
        self.db.execute('INSERT INTO usage(agent,tokens,created_at) VALUES(?,?,?)', (agent['id'], tokens, time.time()))
        return self.check_budget(agent)
    def watchdog(self):
        """Requeue expired leases. Returns count."""
        now = time.time()
        cur = self.db.execute("UPDATE tasks SET owner=NULL, status='open', updated_at=? WHERE status='claimed' AND lease_expires<?", (now, now))
        return {'requeued': cur.rowcount}

TOOLS = [
    ('memory_write', 'Write/supersede shared memory', ['project', 'key', 'value']),
    ('memory_read', 'Read current shared memory', ['project', 'key']),
    ('memory_history', 'Memory version history', ['project', 'key']),
    ('task_create', 'Create task', ['project', 'title']),
    ('task_claim', 'Atomically claim task with lease', ['task_id']),
    ('task_heartbeat', 'Extend lease (fencing required)', ['task_id', 'fencing']),
    ('task_complete', 'Complete task with evidence', ['task_id', 'fencing']),
    ('evidence_add', 'Add checkpoint/evidence', ['task_id', 'kind', 'body']),
    ('usage_record', 'Record token usage, budget hard stop', ['tokens']),
]

def make_handler(fleet):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def send_json(self, code, obj):
            body = json.dumps(redact_obj(obj), default=str).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def agent(self):
            auth = self.headers.get('Authorization', '')
            return fleet.auth(auth[7:] if auth.startswith('Bearer ') else '')
        def do_GET(self):
            u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path == '/health':
                    return self.send_json(200, {'ok': True, 'service': 'fleet-harness', 'db': 'postgres' if fleet.db.pg else 'sqlite', 'cost': '$0 free-tier'})
                if u.path == '/memory':
                    return self.send_json(200, fleet.memory_read(self.agent(), q['project'], q['key']))
                if u.path == '/tasks':
                    a = self.agent(); fleet.require(a, f"task:read:{q['project']}")
                    return self.send_json(200, fleet.db.all('SELECT * FROM tasks WHERE project=? ORDER BY id', (q['project'],)))
                return self.send_json(404, {'error': 'not found'})
            except PermissionError as e: return self.send_json(403, {'error': str(e)})
            except Exception as e: return self.send_json(400, {'error': redact(str(e))})
        def do_POST(self):
            u = urlparse(self.path)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            except Exception:
                return self.send_json(400, {'error': 'bad json'})
            try:
                if u.path == '/mcp':
                    return self.mcp(body)
                a = self.agent()
                routes = {
                    '/memory': lambda: fleet.memory_write(a, body['project'], body['key'], body['value'], body.get('provenance', '')),
                    '/tasks': lambda: fleet.task_create(a, body['project'], body['title']),
                    '/tasks/claim': lambda: fleet.task_claim(a, body['task_id'], body.get('lease_seconds', 300)),
                    '/tasks/heartbeat': lambda: fleet.task_heartbeat(a, body['task_id'], body['fencing'], body.get('lease_seconds', 300)),
                    '/tasks/complete': lambda: fleet.task_complete(a, body['task_id'], body['fencing'], body.get('evidence', '')),
                    '/evidence': lambda: fleet.evidence_add(a, body['task_id'], body.get('kind', 'checkpoint'), body['body']),
                    '/usage': lambda: fleet.usage_record(a, int(body['tokens'])),
                    '/watchdog': lambda: fleet.watchdog(),
                    '/agents': lambda: (fleet.require(a, 'admin'),
                                        fleet.upsert_agent(body['id'], body.get('name', body['id']),
                                                           body.get('token') or secrets.token_urlsafe(24),
                                                           body['scopes'], body.get('budget_tokens', 100000)))[1],
                }
                if u.path in routes: return self.send_json(200, routes[u.path]())
                return self.send_json(404, {'error': 'not found'})
            except PermissionError as e: return self.send_json(403, {'error': str(e)})
            except KeyError as e: return self.send_json(404, {'error': str(e)})
            except Exception as e: return self.send_json(400, {'error': redact(str(e))})
        def mcp(self, body):
            method, mid, params = body.get('method'), body.get('id'), body.get('params') or {}
            def result(r): self.send_json(200, {'jsonrpc': '2.0', 'id': mid, 'result': r})
            if method == 'initialize':
                return result({'protocolVersion': '2025-03-26', 'capabilities': {'tools': {}},
                               'serverInfo': {'name': 'fleet-harness', 'version': '0.1.0'}})
            if method == 'tools/list':
                return result({'tools': [{'name': n, 'description': d,
                    'inputSchema': {'type': 'object', 'properties': {p: {'type': 'string'} for p in props}, 'required': props}}
                    for n, d, props in TOOLS]})
            if method == 'tools/call':
                a = self.agent(); name, args = params.get('name'), params.get('arguments') or {}
                fn = getattr(fleet, name, None)
                if not fn or name not in [t[0] for t in TOOLS]:
                    return self.send_json(200, {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': 'unknown tool'}})
                try:
                    out = fn(a, **{k: (int(v) if k in ('task_id', 'fencing', 'tokens') else v) for k, v in args.items()})
                    return result({'content': [{'type': 'text', 'text': json.dumps(redact_obj(out), default=str)}]})
                except Exception as e:
                    return result({'isError': True, 'content': [{'type': 'text', 'text': redact(str(e))}]})
            if method == 'ping': return result({})
            return self.send_json(200, {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'method not found'}})
    return H

def main():
    # Fleet-specific name only: never inherit another service's DATABASE_URL.
    db = DB(os.environ.get('FLEET_DATABASE_URL'), os.environ.get('FLEET_DB_PATH', 'fleet.db'))
    fleet = Fleet(db)
    port = int(os.environ.get('PORT', '8080'))
    print(f'fleet-harness listening :{port} db={"postgres" if db.pg else "sqlite"}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', port), make_handler(fleet)).serve_forever()

if __name__ == '__main__':
    main()
