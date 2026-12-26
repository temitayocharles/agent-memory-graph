# Agent adapters — fleet harness MCP

Endpoint (current fallback https://p01--fleet-harness--mq29rgkfn26r.code.run/mcp until DNS verified): `POST https://fleet.tayoca.com/mcp`, header `Authorization: Bearer <agent-token>`.
Tools: memory_write, memory_read, memory_history, task_create, task_claim,
task_heartbeat, task_complete, evidence_add, usage_record.
Rule for every agent: read memory before task, claim before work, heartbeat
while working, evidence + memory write at completion. Silence = lease expiry =
requeue. No status without evidence.

## Codex (CLI/app/threads)
MCP client config (`~/.codex/config.toml`):
```toml
[mcp_servers.fleet]
url = "https://fleet.tayoca.com/mcp"
bearer_token_env_var = "FLEET_TOKEN_CODEX"
```
Container risks (verified earlier): nested bubblewrap/seccomp can fail in
Docker; private CODEX_HOME per worker, never shared auth.json; wrapper process
owns heartbeat (hooks fail open / race, SessionEnd 1-3s). `codex exec --json`
headless worker + wrapper claim/heartbeat/complete.

## Claude Code / Agent SDK
```bash
claude mcp add --transport http fleet https://fleet.tayoca.com/mcp \
  --header "Authorization: Bearer $FLEET_TOKEN_CLAUDE"
```
Headless `claude -p` with --max-turns/--max-budget-usd; hooks for audit.

## Hermes
MCP client (stdio/HTTP/OAuth) + Kanban claim/heartbeat maps to task_claim/
task_heartbeat; pin version/digest (rapid churn); fleet scopes enforced
server-side, not by Hermes shared key.

## Muse (main/side chats)
Custom connector to fleet MCP; orchestrator/supervisor role. No documented
headless worker API; unattended write approval unproven — proof test required
before relying on Muse claim/heartbeat.

## ChatGPT
Custom remote MCP plugin/tunnel; participant/reviewer. Write confirmation by
default, 120s tunnel deadline, no guaranteed heartbeat.

## Gemini / Google Workspace
Gemini CLI: MCP client + hooks + headless JSON; licensing/auth route must be
confirmed (Antigravity transition). Gemini app Tasks: digest/trigger only, no
API/MCP/heartbeat. Workspace hosted MCP (Gmail/Drive/Docs/Calendar/Tasks) is
tool/data plane, read-only first, never canonical memory/queue.
