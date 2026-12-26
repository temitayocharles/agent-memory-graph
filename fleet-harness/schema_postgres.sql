-- Fleet harness canonical schema (Neon free Postgres). app.py creates if absent.
CREATE TABLE IF NOT EXISTS agents(id TEXT PRIMARY KEY, name TEXT, token_hash TEXT, scopes TEXT, budget_tokens INTEGER DEFAULT 100000, created_at REAL);
CREATE TABLE IF NOT EXISTS memories(id SERIAL PRIMARY KEY, project TEXT, key TEXT, value TEXT, version INTEGER, superseded_by INTEGER, provenance TEXT, author TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS tasks(id SERIAL PRIMARY KEY, project TEXT, title TEXT, status TEXT DEFAULT 'open', owner TEXT, lease_expires REAL, fencing INTEGER DEFAULT 0, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS evidence(id SERIAL PRIMARY KEY, task_id INTEGER, kind TEXT, body TEXT, author TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS audit(id SERIAL PRIMARY KEY, actor TEXT, action TEXT, detail TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS usage(id SERIAL PRIMARY KEY, agent TEXT, tokens INTEGER, created_at REAL);
CREATE INDEX IF NOT EXISTS idx_memories_pk ON memories(project, key, superseded_by);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project, status);
