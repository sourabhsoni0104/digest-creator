"""Stage 1: find stories and download their comment trees.

Both calls go to the Algolia HN API. Its item endpoint returns a whole thread in
one response, so a 500-comment story costs one request.
"""
from __future__ import annotations

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

API = "https://hn.algolia.com/api/v1"
CACHE_DIR = Path.home() / ".cache" / "hn-digest"


class FetchError(RuntimeError):
    pass


class Client:
    def __init__(self, cache_dir: Path | None = CACHE_DIR, ttl: int = 3600, retries: int = 3):
        self.cache_dir, self.ttl, self.retries = cache_dir, ttl, retries

    def get(self, path: str, params: dict | None = None):
        cached = None
        if self.cache_dir:
            key = hashlib.sha256(json.dumps([path, params], sort_keys=True).encode()).hexdigest()[:24]
            cached = self.cache_dir / f"{key}.json"
            if cached.exists() and time.time() - cached.stat().st_mtime < self.ttl:
                try:
                    return json.loads(cached.read_text("utf-8"))
                except ValueError:
                    pass  # a half-written file; fetch it again
        data = self._download(path, params)
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(data), "utf-8")
        return data

    def _download(self, path: str, params: dict | None):
        error: Exception | None = None
        for attempt in range(self.retries):
            if attempt:
                time.sleep(2 ** (attempt - 1))
            try:
                response = requests.get(f"{API}/{path}", params=params, timeout=20)
                if response.status_code == 429 or response.status_code >= 500:
                    error = FetchError(f"HTTP {response.status_code}")
                    continue
                response.raise_for_status()
                return response.json()
            except (requests.ConnectionError, requests.Timeout) as exc:
                error = exc
            except requests.RequestException as exc:
                raise FetchError(f"Hacker News API request failed: {exc}") from exc
        raise FetchError(f"Hacker News API is not responding: {error}")


def search_stories(client: Client, query: str, limit: int = 7, days: int | None = None,
                   min_comments: int = 5) -> list[dict]:
    filters = [f"num_comments>={min_comments}"]
    if days:
        # Rounded to the hour so repeated runs can hit the cache.
        since = int(time.time() // 3600 * 3600) - days * 86400
        filters.append(f"created_at_i>{since}")
    hits = client.get("search", {
        "query": query, "tags": "story", "hitsPerPage": limit, "numericFilters": ",".join(filters),
    }).get("hits", [])
    return [{
        "id": int(h["objectID"]),
        "title": h.get("title") or "Untitled",
        "url": h.get("url") or "",
        "points": h.get("points") or 0,
        "num_comments": h.get("num_comments") or 0,
        "created_at": h.get("created_at_i") or 0,
    } for h in hits]


def fetch_threads(client: Client, stories: list[dict], workers: int = 4) -> dict[int, dict]:
    """Returns {story_id: tree}. A thread that fails is left out, not fatal."""
    def one(story: dict):
        try:
            return story["id"], client.get(f"items/{story['id']}")
        except FetchError:
            return story["id"], None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return {sid: tree for sid, tree in pool.map(one, stories) if tree}
