from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from . import comments as c
from .digest import DEFAULT_MODEL, DigestError, build_messages, generate
from .fetch import Client, FetchError, fetch_threads, search_stories
from .render import FORMATS

SUFFIXES = {".md": "md", ".html": "html", ".json": "json", ".txt": "text"}


def log(message: str) -> None:
    print(message, file=sys.stderr)


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hn-digest", description="Turn Hacker News discussions into a cited digest.")
    p.add_argument("query", nargs="*", help="topic to look up; asked for if left out")
    p.add_argument("-n", "--stories", type=positive, default=7, help="number of threads to read (default: 7)")
    p.add_argument("-d", "--days", type=positive, help="only stories from the last N days")
    p.add_argument("-f", "--format", choices=FORMATS, help="output format (default: from --output, else text)")
    p.add_argument("-o", "--output", type=Path, help="write to a file, e.g. digest.md or digest.html")
    p.add_argument("--budget", type=positive, default=4500,
                   help="approximate tokens of comments to send (default: 4500, sized for Groq's free tier)")
    p.add_argument("--model", help=f"Groq model (default: $GROQ_MODEL or {DEFAULT_MODEL})")
    p.add_argument("--dry-run", action="store_true", help="print the prompt instead of calling the model; needs no key")
    p.add_argument("--no-cache", action="store_true", help="ignore the one-hour cache of Hacker News responses")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    load_dotenv(find_dotenv(usecwd=True))
    query = " ".join(args.query).strip()
    if not query and sys.stdin.isatty():
        query = input("Topic: ").strip()
    if not query:
        log("Give a topic, for example: hn-digest SQLite in production")
        return 2
    client = Client(cache_dir=None) if args.no_cache else Client()
    try:
        stories = search_stories(client, query, args.stories, args.days)
        if not stories:
            log("No threads found. Try fewer words or a longer time range.")
            return 1
        threads = fetch_threads(client, stories)
        stories = [s for s in stories if s["id"] in threads]
        found, stats = c.collect(stories, threads)
        chosen = c.select(found, args.budget)
        log(f"{len(stories)} threads, {stats['total']} comments: {stats['removed']} deleted, "
            f"{stats['short']} too short, {len(chosen)} of {stats['kept']} sent.")
        if not chosen:
            log("No comments worth summarising.")
            return 1
        if args.dry_run:
            print(build_messages(query, chosen)[1]["content"])
            return 0
        digest, dropped = generate(query, chosen, args.model)
    except (FetchError, DigestError) as exc:
        log(f"Error: {exc}")
        return 1
    if dropped:
        log(f"Dropped {dropped} point(s) that cited no real comment.")
    fmt = args.format or (SUFFIXES.get(args.output.suffix.lower(), "text") if args.output else "text")
    result = FORMATS[fmt](query, digest, stories)
    if args.output:
        args.output.write_text(result, "utf-8")
        log(f"Wrote {args.output}")
    else:
        print(result, end="")
    return 0
