#!/usr/bin/env python3
"""Build the seeded demo graph (memory.rl) from seed.cypher.

Usage: python scripts/seed.py [--force]
Same as `recall seed`, for judges who would rather read a script
than trust a CLI flag. Run from the repo root.
"""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from recall_graph import store  # noqa: E402


def main() -> int:
    force = "--force" in sys.argv
    path = store.default_store_path()
    if os.path.exists(path) and not force:
        print("store %s already exists. Use --force to rebuild it." % path)
        return 1
    if os.path.exists(path):
        os.remove(path)
    with store.open_store(path) as db:
        count = store.seed_from_file(db, str(ROOT / "seed.cypher"))
    print("seeded %s (%d statements)" % (path, count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
