# Demo script: recall in 2 minutes

Record in a terminal, one window, large font. Seed the demo graph first
with `recall seed`, then start from the commands. Say the lines
as you type them. Total: 2 minutes.

## 0:00 - 0:15 The problem

Say: "AI agents forget. Every session starts cold, and the decisions an
agent made live in chat logs nobody can query. Recall stores what agents
learn as a graph, so you can ask why a decision was made and get the
whole chain back."

Type: `recall stats`

Show the counts: 21 nodes, 27 relationships, a week of fleet work.

## 0:15 - 0:50 Why, with provenance

Say: "Here is a decision from the week. Ask why, and the graph shows
what it was based on, who decided it, what it replaced, and what still
depends on it."

Type: `recall why d3`

Point at the lines as they appear: based on Fact f2, supersedes d4,
depended on by Task t1.

Say: "And a decision that got replaced says so, instead of looking
current forever."

Type: `recall why d4`

Point at: "superseded by (no longer current)".

## 0:50 - 1:20 Search that carries connections

Say: "Search is not loose text. Every match comes with its neighbours."

Type: `recall search rebase`

Point at one match and its connected lines: the fact, the person, the
task that depends on it, the decision it replaced.

## 1:20 - 1:45 Record something live

Say: "Recording is one command. The agent states the fact, who learned
it, and what it relates to."

Type:

```
recall remember --type Fact \
  --text 'The Studio image rebuild finished in 4 minutes' \
  --by archie --relates-to t2 --relation BASED_ON
```

Say: "That is node f6 now, linked to the task it is about."

## 1:45 - 2:00 Agents can query it too

Say: "The same graph is one command away from any coding agent."

Type: `recall serve`

Point at the command: MCP on 7475, HTTP on 7474, Bolt on 7687. Say:
"No keys, no server to install, the whole memory is one file." End.

## After recording

Restore the demo graph before submitting, so the recording matches the
repo state:

```
recall seed --force
```
