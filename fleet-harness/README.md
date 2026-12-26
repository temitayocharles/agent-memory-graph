# Fleet harness — free-tier proof spike

Canonical shared-memory + task-lease layer for Muse, ChatGPT, Codex, Claude,
Hermes, Gemini and future agents. Free tier / sandbox only. Cost: $0.

## Architecture
- Centre: this service (REST + MCP JSON-RPC at `POST /mcp`), stdlib Python.
- DB: Neon free Postgres (`fleet-harness`, aws-us-east-1, 1GB, scale-to-zero).
  SQLite fallback for local tests only. Canonical DB never on external SSD bind mount.
- Host target: Northflank Celyven sandbox, second service slot (1/2 used by
  tayoca-office-ai, 0 addons, 0 jobs, us-central). Watchdog/dashboard in-process.
- Workers: Mac + 512GB external SSD (symlinked) for repos/worktrees/caches/
  transcripts/backups only.
- Auth: per-agent bearer token, SHA-256 hashed at rest, scopes like
  `memory:write:oddson`, `task:claim:sivanta`. Admin seeded from
  `FLEET_ADMIN_TOKEN` env at boot.
- Safety: secret-pattern redaction on every write/response, budget hard stop,
  atomic claim + lease + fencing token, memory supersession with provenance.

## Run locally
```
FLEET_ADMIN_TOKEN=... PORT=8080 python3 app.py          # sqlite
DATABASE_URL=... FLEET_ADMIN_TOKEN=... python3 app.py   # Neon Postgres (psycopg)
python3 tests/test_fleet.py                              # 6 proof tests
```

## Deploy (Northflank sandbox, $0)
1. Push this folder to a Git repo Northflank can build (Dockerfile included),
   or deploy image `python:3.12-slim` + app.py.
2. Create second service in project `celyven`, plan nf-compute-10 (sandbox),
   port 8080 public HTTP.
3. Secret group (browser/dashboard, values never in chat/Composio):
   `DATABASE_URL` (Neon fleet-harness), `FLEET_ADMIN_TOKEN` (new strong token).
4. Verify `GET /health` -> db=postgres; MCP tools/list; create agent tokens
   per fleet member with least scopes via `POST /agents` (admin only).

## Quota guard
- Neon free: 1GB/project, 100 CU-hours/mo, 5GB egress, 6h restore window.
  Heartbeats are DB writes only on claim/heartbeat calls; watchdog is in-process
  (no polling DB when idle beyond lease checks on demand). Memory values are
  distilled facts, transcripts stay on external SSD / object references.
- Northflank sandbox: 2 services / 2 jobs / 1 addon per team. This uses the
  last Celyven service slot; no addon (Neon instead). Stop before any plan change.
