"""Allow `python -m recall_graph` as well as the `recall` command."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
