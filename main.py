"""Kept so `python main.py "topic"` still works. Same as `python -m hn_digest`."""
from hn_digest.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
