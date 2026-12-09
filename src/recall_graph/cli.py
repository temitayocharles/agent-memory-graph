"""recall: the command line for the agent memory graph.

Every fact an agent learns goes into one Relate graph file, memory.rl.
Decisions keep their provenance: what they were based on, who decided
them, what they replaced. Recall is a graph traversal, not a text search.
"""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__, store

RELATE_SERVE = (
    "relate serve --database {db} --http 7474 --mcp 7475 --bolt 7687"
)


def _label(row) -> str:
    labels = row.get("labels") or []
    return labels[0] if labels else "Node"


def _line(row) -> str:
    return "%s %s: %s" % (_label(row), row["id"], row["text"])


def _store_path(args) -> str:
    return getattr(args, "store", None) or store.default_store_path()


def cmd_remember(args) -> int:
    path = _store_path(args)
    try:
        with store.open_store(path) as db:
            node = store.remember(
                db,
                label=args.type,
                text=args.text,
                by=args.by,
                relates_to=args.relates_to,
                relation=args.relation,
            )
    except ValueError as exc:
        print("recall: %s" % exc, file=sys.stderr)
        return 1
    print("recorded %s %s" % (node["label"], node["id"]))
    print("  %s" % node["text"])
    for rel, target in node["links"]:
        print("  - %s -> %s" % (rel, target))
    print("store: %s" % path)
    return 0


def cmd_why(args) -> int:
    path = _store_path(args)
    with store.open_store(path) as db:
        result = store.why_chain(db, args.ref)
    if not result["matches"]:
        print("no decision matches %r" % args.ref)
        return 1
    if len(result["matches"]) > 1:
        print("%r matches more than one decision:" % args.ref)
        for row in result["matches"]:
            print("  %s" % _line(row))
        print("say the id to pick one.")
        return 1
    d = result["decision"]
    print("Decision %s: %s" % (d["id"], d["text"]))
    print("  recorded %s" % (d.get("created_at") or "unknown date"))
    for row in result["decided_by"]:
        print("  decided by %s" % row["text"])
    if result["basis"]:
        print("  based on:")
        for row in result["basis"]:
            print("    - %s" % _line(row))
    if result["supersedes"]:
        print("  supersedes:")
        for row in result["supersedes"]:
            print("    - %s" % _line(row))
    if result["superseded_by"]:
        print("  superseded by (no longer current):")
        for row in result["superseded_by"]:
            print("    - %s" % _line(row))
    else:
        print("  still current: yes")
    if result["blocks"]:
        print("  blocks:")
        for row in result["blocks"]:
            print("    - %s" % _line(row))
    if result["depended_on_by"]:
        print("  depended on by:")
        for row in result["depended_on_by"]:
            print("    - %s" % _line(row))
    return 0


def cmd_search(args) -> int:
    path = _store_path(args)
    with store.open_store(path) as db:
        results = store.search(db, args.text)
    if not results:
        print("nothing matches %r" % args.text)
        return 1
    print("%d match(es) for %r:" % (len(results), args.text))
    for hit in results:
        print("  %s" % _line(hit["node"]))
        if hit["neighbours"]:
            print("    connected to:")
            for row in hit["neighbours"]:
                print("      - %s -> %s" % (row["rel"], _line(row)))
    return 0


def cmd_stats(args) -> int:
    path = _store_path(args)
    with store.open_store(path) as db:
        data = store.stats(db)
    print("store: %s" % path)
    print("nodes: %d" % data["nodes"])
    for label, count in data["by_label"]:
        print("  %s: %d" % (label, count))
    print("relationships: %d" % data["relationships"])
    for rel, count in data["by_relation"]:
        print("  %s: %d" % (rel, count))
    return 0


def cmd_serve(args) -> int:
    path = _store_path(args)
    print(RELATE_SERVE.format(db=path))
    print("Run that from this folder. It serves this graph over MCP on "
          "port 7475, HTTP on 7474 and Bolt on 7687. Stop it with Ctrl-C.")
    return 0


def cmd_seed(args) -> int:
    path = _store_path(args)
    here = os.path.dirname(os.path.abspath(__file__))
    cypher = os.path.join(here, "..", "..", "seed.cypher")
    cypher = os.path.normpath(cypher)
    if os.path.exists(path) and not args.force:
        print("store %s already exists. Use --force to rebuild it." % path)
        return 1
    if os.path.exists(path) and args.force:
        os.remove(path)
    with store.open_store(path) as db:
        count = store.seed_from_file(db, cypher)
    print("seeded %s from %s (%d statements)" % (path, cypher, count))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parent = argparse.ArgumentParser(add_help=False)
    parent.add_argument(
        "--store", default=argparse.SUPPRESS,
        help="graph file to use (default: memory.rl, or $RECALL_STORE)",
    )
    parser = argparse.ArgumentParser(
        prog="recall",
        description="Agent memory graph, backed by Relate.",
    )
    parser.add_argument("--version", action="version",
                        version="recall-graph %s" % __version__)
    parser.add_argument(
        "--store", default=argparse.SUPPRESS,
        help="graph file to use (default: memory.rl, or $RECALL_STORE)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("remember", parents=[parent],
                       help="record one node in the graph")
    p.add_argument("--type", required=True, choices=store.NODE_TYPES)
    p.add_argument("--text", required=True, help="the fact or decision")
    p.add_argument("--by", default=None, help="who recorded it")
    p.add_argument("--relates-to", default=None,
                   help="id or text of an existing node to link to")
    p.add_argument("--relation", default=None, choices=store.RELATIONS,
                   help="how the new node relates to --relates-to")
    p.set_defaults(func=cmd_remember)

    p = sub.add_parser("why", parents=[parent],
                       help="trace a decision and its provenance chain")
    p.add_argument("ref", help="decision id or words from its text")
    p.set_defaults(func=cmd_why)

    p = sub.add_parser("search", parents=[parent],
                       help="text search with one-hop graph neighbours")
    p.add_argument("text", help="words to look for")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("stats", parents=[parent],
                       help="node and relationship counts")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("serve", parents=[parent],
                       help="show the relate serve command for this graph")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("seed", parents=[parent],
                       help="build the demo graph from seed.cypher")
    p.add_argument("--force", action="store_true",
                   help="rebuild even if the store already exists")
    p.set_defaults(func=cmd_seed)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
