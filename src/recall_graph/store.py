"""Graph storage for recall, backed by Relate (embedded Cypher).

The whole memory is one graph. Nodes are the things an agent learns:
Decision, Fact, Person, Task, PR, Service. Edges say how they connect.
Recall is a MATCH, not a keyword hunt.
"""

from __future__ import annotations

import datetime
import os
import re
from contextlib import contextmanager

import relate

NODE_TYPES = ("Decision", "Fact", "Person", "Task", "PR", "Service")

RELATIONS = (
    "DECIDED_BY",
    "BASED_ON",
    "SUPERSEDES",
    "FIXES",
    "BLOCKS",
    "DEPENDS_ON",
    "RECORDED_BY",
)

PREFIX = {
    "Decision": "d",
    "Fact": "f",
    "Person": "p",
    "Task": "t",
    "PR": "pr",
    "Service": "s",
}


def default_store_path() -> str:
    return os.environ.get("RECALL_STORE", "memory.rl")


def slug(name: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", name.strip().lower())
    return text.strip("-") or "unknown"


def today() -> str:
    return datetime.date.today().isoformat()


@contextmanager
def open_store(path):
    """Open a Relate store, commit on exit, close it. Works for .rl files."""
    db = relate.connect(path)
    try:
        yield db
        db.commit()
    finally:
        db.close()


def _rows(db, query, params=None):
    return list(db.execute(query, params or {}))


def next_id(db, label: str) -> str:
    rows = _rows(db, "MATCH (n:%s) RETURN count(n) AS c" % label)
    count = rows[0]["c"] if rows else 0
    return "%s%d" % (PREFIX[label], count + 1)


def find_nodes(db, ref: str):
    """Find nodes by exact id first, then by case-insensitive text match."""
    rows = _rows(
        db,
        "MATCH (n {id: $ref}) RETURN n.id AS id, labels(n) AS labels, "
        "n.text AS text, n.created_at AS created_at",
        {"ref": ref},
    )
    if rows:
        return rows
    return _rows(
        db,
        "MATCH (n) WHERE toLower(n.text) CONTAINS toLower($ref) "
        "RETURN n.id AS id, labels(n) AS labels, n.text AS text, "
        "n.created_at AS created_at ORDER BY n.id",
        {"ref": ref},
    )


def get_person(db, name: str) -> dict:
    """Return the Person node for a name, creating it when it is new."""
    pid = "p-" + slug(name)
    rows = _rows(db, "MATCH (p:Person {id: $id}) RETURN p.id AS id", {"id": pid})
    if not rows:
        db.execute(
            "CREATE (:Person {id: $id, name: $name, text: $name, "
            "created_at: $created_at})",
            {"id": pid, "name": name, "created_at": today()},
        )
    return {"id": pid, "name": name}


def remember(db, label: str, text: str, by: str | None = None,
             relates_to: str | None = None, relation: str | None = None,
             created_at: str | None = None) -> dict:
    """Record one node, link it to its author and to one other node."""
    nid = next_id(db, label)
    db.execute(
        "CREATE (n:%s {id: $id, text: $text, created_at: $created_at})" % label,
        {"id": nid, "text": text, "created_at": created_at or today()},
    )
    links = []
    if by:
        person = get_person(db, by)
        rel = "DECIDED_BY" if label == "Decision" else "RECORDED_BY"
        db.execute(
            "MATCH (n {id: $nid}), (p:Person {id: $pid}) "
            "CREATE (n)-[:%s]->(p)" % rel,
            {"nid": nid, "pid": person["id"]},
        )
        links.append((rel, person["id"]))
    if relates_to:
        targets = find_nodes(db, relates_to)
        if not targets:
            raise ValueError("no node matches %r" % relates_to)
        if len(targets) > 1:
            raise ValueError(
                "%r matches more than one node: %s"
                % (relates_to, ", ".join(t["id"] for t in targets))
            )
        target = targets[0]
        rel = relation or "BASED_ON"
        db.execute(
            "MATCH (n {id: $nid}), (m {id: $mid}) CREATE (n)-[:%s]->(m)" % rel,
            {"nid": nid, "mid": target["id"]},
        )
        links.append((rel, target["id"]))
    return {"id": nid, "label": label, "text": text, "links": links}


def why_chain(db, ref: str) -> dict:
    """Trace one decision: basis, decider, what it replaced, what it blocks."""
    matches = [
        r for r in find_nodes(db, ref)
        if "Decision" in r["labels"]
    ]
    if not matches:
        return {"matches": [], "ref": ref}
    node = matches[0]
    nid = node["id"]

    def hop(rel, direction="out"):
        if direction == "out":
            q = ("MATCH (d {id: $id})-[r:%s]->(m) RETURN type(r) AS rel, "
                 "labels(m) AS labels, m.id AS id, m.text AS text ORDER BY m.id")
        else:
            q = ("MATCH (m)-[r:%s]->(d {id: $id}) RETURN type(r) AS rel, "
                 "labels(m) AS labels, m.id AS id, m.text AS text ORDER BY m.id")
        return _rows(db, q % rel, {"id": nid})

    # Walk BASED_ON two levels deep so the chain shows its full depth.
    basis = []
    seen = set()
    frontier = [nid]
    for _depth in range(2):
        nxt = []
        for cur in frontier:
            for row in _rows(
                db,
                "MATCH (d {id: $id})-[:BASED_ON]->(m) RETURN m.id AS id, "
                "labels(m) AS labels, m.text AS text ORDER BY m.id",
                {"id": cur},
            ):
                if row["id"] not in seen:
                    seen.add(row["id"])
                    basis.append(row)
                    nxt.append(row["id"])
        frontier = nxt

    return {
        "matches": [node] if len(matches) == 1 else matches,
        "decision": node,
        "decided_by": hop("DECIDED_BY"),
        "basis": basis,
        "supersedes": hop("SUPERSEDES"),
        "superseded_by": hop("SUPERSEDES", "in"),
        "blocks": hop("BLOCKS"),
        "depended_on_by": hop("DEPENDS_ON", "in"),
    }


def search(db, query: str):
    """Text matches plus their one-hop neighbours, so results carry context."""
    matches = _rows(
        db,
        "MATCH (n) WHERE toLower(n.text) CONTAINS toLower($q) "
        "RETURN n.id AS id, labels(n) AS labels, n.text AS text ORDER BY n.id",
        {"q": query},
    )
    out = []
    for m in matches:
        neighbours = _rows(
            db,
            "MATCH (n {id: $id})-[r]-(x) RETURN type(r) AS rel, "
            "labels(x) AS labels, x.id AS id, x.text AS text ORDER BY type(r), x.id",
            {"id": m["id"]},
        )
        out.append({"node": m, "neighbours": neighbours})
    return out


def stats(db) -> dict:
    nodes = _rows(
        db,
        "MATCH (n) RETURN labels(n) AS labels, count(n) AS c ORDER BY labels(n)",
    )
    rels = _rows(
        db,
        "MATCH ()-[r]->() RETURN type(r) AS rel, count(r) AS c ORDER BY type(r)",
    )
    total_nodes = sum(r["c"] for r in nodes)
    total_rels = sum(r["c"] for r in rels)
    return {
        "nodes": total_nodes,
        "by_label": [(r["labels"][0], r["c"]) for r in nodes],
        "relationships": total_rels,
        "by_relation": [(r["rel"], r["c"]) for r in rels],
    }


def seed_from_file(db, cypher_path: str) -> int:
    """Run every statement in a .cypher file. Returns the statement count."""
    text = open(cypher_path, encoding="utf-8").read()
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    statements = [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
    for stmt in statements:
        db.execute(stmt)
    return len(statements)
