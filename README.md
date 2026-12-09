# recall: agent memory as a graph

AI agents forget. Every session starts cold, and the decisions an agent
made live in chat logs nobody can query. `recall` fixes that: agents
record what they learn as a graph, and answer "why was this decided?"
with the full provenance chain, not a guess from loose text.

## Who it is for

Anyone who runs more than one AI agent, or one agent for more than a day:
the coordinator that decides, the builder that implements, the reviewer
that checks. When a decision is questioned weeks later, the graph shows
what it was based on, who decided it, what it replaced, and what still
depends on it.

## Why a graph beats loose text

A text file keeps facts but loses how they connect. A graph keeps both:
a decision points at the facts it was based on, the person who decided
it, the decision it replaced, and the tasks it blocks. Recall is a
traversal of those edges, so the answer carries its evidence with it,
and a superseded decision says so instead of looking current forever.

## Setup

No keys, no server, no paid service. Everything runs locally.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

That installs the `recall` command and its only dependency, `relate-db`.
Then build the demo graph from `seed.cypher`:

```bash
recall seed
```

That creates `memory.rl`. To rebuild it after experimenting:

```bash
recall seed --force
```

## Commands

Record a node. The type is one of Decision, Fact, Person, Task, PR,
Service. `--by` records who learned it. `--relates-to` links it to an
existing node with a relationship.

```bash
recall remember --type Fact \
  --text 'The Studio image rebuild finished in 4 minutes' \
  --by archie --relates-to t2 --relation BASED_ON
```

```
recorded Fact f6
  The Studio image rebuild finished in 4 minutes
  - RECORDED_BY -> p-archie
  - BASED_ON -> t2
store: memory.rl
```

Trace a decision and its provenance chain, by id or by words from it.

```bash
recall why d3
```

```
Decision d3: Rebase PRs through the Forgejo API, never wait on the author
  recorded 2026-12-08
  decided by billy
  based on:
    - Fact f2: Rebase round trips through the author cost hours
  supersedes:
    - Decision d4: Wait for the PR author to rebase
  still current: yes
  depended on by:
    - Task t1: Rebase the OddsOn PR queue
```

A superseded decision says so, instead of looking current:

```bash
recall why d4
```

```
Decision d4: Wait for the PR author to rebase
  recorded 2026-12-02
  decided by billy
  superseded by (no longer current):
    - Decision d3: Rebase PRs through the Forgejo API, never wait on the author
```

Search text, and get each match with its one-hop neighbours, so results
carry their connections.

```bash
recall search rebase
```

```
4 match(es) for 'rebase':
  Decision d3: Rebase PRs through the Forgejo API, never wait on the author
    connected to:
      - BASED_ON -> Fact f2: Rebase round trips through the author cost hours
      - DECIDED_BY -> Person p-billy: billy
      - DEPENDS_ON -> Task t1: Rebase the OddsOn PR queue
      - SUPERSEDES -> Decision d4: Wait for the PR author to rebase
  Decision d4: Wait for the PR author to rebase
    connected to:
      - DECIDED_BY -> Person p-billy: billy
      - SUPERSEDES -> Decision d3: Rebase PRs through the Forgejo API, never wait on the author
  Fact f2: Rebase round trips through the author cost hours
    connected to:
      - BASED_ON -> Decision d1: Merge on independent PASS plus exact-head green CI
      - BASED_ON -> Decision d3: Rebase PRs through the Forgejo API, never wait on the author
      - RECORDED_BY -> Person p-billy: billy
  Task t1: Rebase the OddsOn PR queue
    connected to:
      - DEPENDS_ON -> Decision d3: Rebase PRs through the Forgejo API, never wait on the author
      - RECORDED_BY -> Person p-billy: billy
```

Counts:

```bash
recall stats
```

```
store: memory.rl
nodes: 21
  Decision: 5
  Fact: 5
  PR: 2
  Person: 3
  Service: 2
  Task: 4
relationships: 27
  BASED_ON: 5
  BLOCKS: 1
  DECIDED_BY: 5
  DEPENDS_ON: 2
  FIXES: 2
  RECORDED_BY: 11
  SUPERSEDES: 1
```

Expose the same graph to a coding agent over MCP:

```bash
recall serve
```

```
relate serve --database memory.rl --http 7474 --mcp 7475 --bolt 7687
Run that from this folder. It serves this graph over MCP on port 7475, HTTP on 7474 and Bolt on 7687. Stop it with Ctrl-C.
```

`recall serve` only prints the command. It does not start a server.

## The seed graph

`seed.cypher` is a realistic week of work by a three-agent fleet
(billy coordinates, codex builds, archie reviews): 5 decisions, 5 facts,
4 tasks, 2 PRs, 2 services. One decision superseded another (d3 replaced
d4), and one task is blocked by a decision (d5 blocks t2). `recall seed`
loads it into `memory.rl`; `python scripts/seed.py` does the same thing
as a plain script. After experimenting, `recall seed --force` restores it.

Use `--store` to point at a different file, before or after the command:
`recall --store demo.rl search rebase`. `RECALL_STORE` sets the default.

## How a judge runs it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .
recall seed
recall stats
recall why d3
recall search rebase
python tests/test_smoke.py
```

No account, no key, no network beyond the install. The smoke test uses a
throwaway store and proves remember, why, search and stats end to end.

## Relate capabilities used

- Embedded database: the whole memory is one `.rl` file, no server to run.
- Cypher: every read and write is a Cypher query, including the two-level
  `BASED_ON` chain walk in `why` and one-hop neighbour lookup in `search`.
- Single-file bundle: the whole memory is one `.rl` file, built by `recall seed`, and it opens anywhere.
- MCP via `relate serve`: the same graph becomes query tools for a coding
  agent, with no extra code.

## AI use disclosure

This project was built with AI coding assistance. The design, the seed
scenario, and the code were written with an AI assistant in the loop and
reviewed by the author before submission. No third-party code was copied.
The only third-party dependency is `relate-db`, the official Relate
Python package. No LLM or paid service is used at runtime.
