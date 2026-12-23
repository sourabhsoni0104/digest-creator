"""Stage 4: output formats."""
from __future__ import annotations

import json
from html import escape

from .digest import SECTIONS


def to_text(query: str, digest: dict, stories: list[dict]) -> str:
    lines = [f"HN DIGEST: {query}", "", digest["summary"]]
    for name, title in SECTIONS.items():
        if points := digest["sections"][name]:
            lines += ["", title.upper()]
            lines += [f"- {p['point']} ({', '.join(c.author for c in p['sources'])})" for p in points]
    lines += ["", "THREADS"] + [f"- {s['title']} ({s['num_comments']} comments) {_story_url(s)}" for s in stories]
    return "\n".join(lines) + "\n"


def to_markdown(query: str, digest: dict, stories: list[dict]) -> str:
    lines = [f"# {_md(query)}", "", _md(digest["summary"])]
    for name, title in SECTIONS.items():
        if points := digest["sections"][name]:
            lines += ["", f"## {title}", ""]
            lines += [f"- {_md(p['point'])} ({', '.join(f'[{_md(c.author)}]({c.url})' for c in p['sources'])})" for p in points]
    lines += ["", "## Threads", ""] + [f"- [{_md(s['title'])}]({_story_url(s)}), {s['num_comments']} comments" for s in stories]
    return "\n".join(lines) + "\n"


def to_html(query: str, digest: dict, stories: list[dict]) -> str:
    body = [f"<h1>{escape(query)}</h1><p>{escape(digest['summary'])}</p>"]
    for name, title in SECTIONS.items():
        if points := digest["sections"][name]:
            items = "".join(
                f"<li>{escape(p['point'])} <small>"
                + ", ".join(f'<a href="{c.url}" title="{escape(c.text[:280])}">{escape(c.author)}</a>' for c in p["sources"])
                + "</small></li>" for p in points)
            body.append(f"<h2>{title}</h2><ul>{items}</ul>")
    threads = "".join(f'<li><a href="{_story_url(s)}">{escape(s["title"])}</a> <small>{s["num_comments"]} comments</small></li>' for s in stories)
    body.append(f"<h2>Threads</h2><ul>{threads}</ul>")
    return f"""<!DOCTYPE html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(query)}: HN digest</title>
<style>:root{{color-scheme:light dark}}body{{font:17px/1.6 system-ui,sans-serif;max-width:42rem;margin:3rem auto;padding:0 1.2rem}}
h1{{line-height:1.2}}h2{{font-size:1.1rem;margin-top:2rem}}li{{margin:.5rem 0}}small{{opacity:.75}}</style>
{"".join(body)}
</html>
"""


def to_json(query: str, digest: dict, stories: list[dict]) -> str:
    def source(c):
        return {"id": c.id, "author": c.author, "url": c.url, "text": c.text}

    return json.dumps({
        "query": query,
        "summary": digest["summary"],
        "sections": {name: [{"point": p["point"], "sources": [source(c) for c in p["sources"]]} for p in points]
                     for name, points in digest["sections"].items()},
        "stories": stories,
    }, indent=2, ensure_ascii=False) + "\n"


FORMATS = {"text": to_text, "md": to_markdown, "html": to_html, "json": to_json}


def _md(text: str) -> str:
    for ch in "\\`*_[]<>":
        text = text.replace(ch, "\\" + ch)
    return text


def _story_url(story: dict) -> str:
    return f"https://news.ycombinator.com/item?id={story['id']}"
