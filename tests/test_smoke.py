"""Smoke test for recall: remember, why, search, stats end to end.

Run it with plain Python, no pytest needed:
    python tests/test_smoke.py

It uses a throwaway store in a temp folder and deletes it afterwards.
The functions are also pytest-compatible.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def run(store, *args, expect=0):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    cmd = [PYTHON, "-m", "recall_graph", "--store", str(store), *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=ROOT)
    assert proc.returncode == expect, (
        "command %s exited %d, expected %d\nstdout: %s\nstderr: %s"
        % (cmd, proc.returncode, expect, proc.stdout, proc.stderr)
    )
    return proc.stdout


def test_remember_why_search_stats():
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp) / "smoke.rl"
        out = run(store, "remember", "--type", "Fact",
                  "--text", "Green CI caught a bad merge once",
                  "--by", "codex")
        assert "recorded Fact f1" in out, out
        out = run(store, "remember", "--type", "Decision",
                  "--text", "Ship only on green CI",
                  "--by", "billy", "--relates-to", "f1",
                  "--relation", "BASED_ON")
        assert "recorded Decision d1" in out, out
        assert "BASED_ON -> f1" in out, out
        out = run(store, "remember", "--type", "Decision",
                  "--text", "Ship on green CI and a review",
                  "--by", "billy", "--relates-to", "d1",
                  "--relation", "SUPERSEDES")
        assert "recorded Decision d2" in out, out
        out = run(store, "why", "d1")
        assert "Decision d1: Ship only on green CI" in out, out
        assert "decided by billy" in out, out
        assert "Green CI caught a bad merge once" in out, out
        assert "superseded by" in out, out
        assert "Decision d2" in out, out
        out = run(store, "search", "green CI")
        assert "Decision d1" in out, out
        assert "connected to:" in out, out
        out = run(store, "stats")
        assert "nodes: 5" in out, out  # 2 decisions, 1 fact, 2 people
        assert "relationships: 5" in out, out
        out = run(store, "why", "nothing-here", expect=1)
        assert "no decision matches" in out, out
        out = run(store, "search", "nothing-here", expect=1)
        assert "nothing matches" in out, out


def test_seed_builds_demo_graph():
    with tempfile.TemporaryDirectory() as tmp:
        store = Path(tmp) / "seeded.rl"
        out = run(store, "seed")
        assert "seeded" in out, out
        out = run(store, "stats")
        assert "nodes: 21" in out, out
        assert "Decision: 5" in out, out
        out = run(store, "why", "d3")
        assert "Rebase PRs through the Forgejo API" in out, out
        assert "supersedes:" in out, out
        assert "Decision d4" in out, out
        out = run(store, "why", "d5")
        assert "blocks:" in out, out
        assert "Task t2" in out, out


if __name__ == "__main__":
    test_remember_why_search_stats()
    print("remember/why/search/stats: ok")
    test_seed_builds_demo_graph()
    print("seed: ok")
    print("smoke test passed")
