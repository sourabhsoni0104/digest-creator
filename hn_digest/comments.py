"""Stage 2: flatten trees into clean comments, then choose which ones to send.

Hacker News does not publish comment scores, so ranking uses what is public: how
much discussion a comment started, how deep it sits, how long it is, and the
points on its story.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser

MIN_WORDS = 20
MAX_COMMENT_CHARS = 1200


class _Text(HTMLParser):
    BLOCKS = {"p", "pre", "br", "li"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCKS:
            self.parts.append(" ")

    def handle_data(self, data):
        self.parts.append(data)


def clean_html(raw: str | None) -> str:
    parser = _Text()
    parser.feed(raw or "")
    parser.close()
    return " ".join("".join(parser.parts).split())


@dataclass(frozen=True)
class Comment:
    id: int
    story_id: int
    story_title: str
    author: str
    text: str
    parent_text: str
    depth: int
    replies: int  # every descendant, not only direct replies
    story_points: int
    created_at: int

    @property
    def url(self) -> str:
        return f"https://news.ycombinator.com/item?id={self.id}"

    @property
    def rank(self) -> float:
        words = min(len(self.text.split()), 250)
        return (2.0 * math.log1p(self.replies) + math.log1p(words) / 2
                + math.log1p(self.story_points) / 4 - 0.4 * self.depth)


def _descendants(node: dict) -> int:
    count, stack = 0, list(node.get("children") or [])
    while stack:
        item = stack.pop()
        count += 1
        stack.extend(item.get("children") or [])
    return count


def collect(stories: list[dict], threads: dict[int, dict], min_words: int = MIN_WORDS):
    """Returns (comments, stats). Iterative, because threads can nest deeply."""
    stats: Counter = Counter(total=0, removed=0, short=0, kept=0)
    out: list[Comment] = []
    for story in stories:
        tree = threads.get(story["id"])
        if not tree:
            continue
        stack = [(child, 0, "") for child in reversed(tree.get("children") or [])]
        while stack:
            node, depth, parent_text = stack.pop()
            stats["total"] += 1
            text = clean_html(node.get("text"))
            stack.extend((c, depth + 1, text) for c in reversed(node.get("children") or []))
            if not text or not node.get("author"):
                stats["removed"] += 1
            elif len(text.split()) < min_words:
                stats["short"] += 1
            else:
                stats["kept"] += 1
                out.append(Comment(
                    id=node["id"], story_id=story["id"], story_title=story["title"],
                    author=node["author"], text=text, parent_text=parent_text, depth=depth,
                    replies=_descendants(node), story_points=story["points"],
                    created_at=node.get("created_at_i") or 0,
                ))
    return out, dict(stats)


def estimate_tokens(text: str) -> int:
    return len(text) // 4 + 1


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def select(comments: list[Comment], budget: int, per_author: int = 3) -> list[Comment]:
    """Best comments that fit the token budget, taking turns between stories so
    one huge thread cannot crowd out the rest."""
    queues: dict[int, list[Comment]] = {}
    for c in sorted(comments, key=lambda c: (-c.rank, c.id)):
        queues.setdefault(c.story_id, []).append(c)
    chosen: list[Comment] = []
    authors: Counter = Counter()
    used = 0
    while any(queues.values()):
        for queue in queues.values():
            while queue:
                c = queue.pop(0)
                if authors[c.author] >= per_author:
                    continue
                cost = estimate_tokens(format_comment(0, c))
                if used + cost > budget:
                    continue  # a shorter one may still fit
                chosen.append(c)
                authors[c.author] += 1
                used += cost
                break
    return chosen


def format_comment(number: int, c: Comment) -> str:
    context = f"\n(replying to: {shorten(c.parent_text, 160)})" if c.parent_text else ""
    return (f"[{number}] {c.author}, {c.replies} replies, on \"{c.story_title}\"{context}\n"
            f"{shorten(c.text, MAX_COMMENT_CHARS)}\n")
