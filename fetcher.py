import requests
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict
ALGOLIA_SEARCH_URL = "https://hn.algolia.com/api/v1/search"
FIREBASE_ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{}.json"
def search_stories(query: str, num_stories: int = 7) -> list[dict]:
    params = {
        "query": query,
        "tags": "story",
        "hitsPerPage": num_stories,
    }
    resp = requests.get(ALGOLIA_SEARCH_URL, params=params, timeout=15)
    resp.raise_for_status()
    hits = resp.json().get("hits", [])
    stories = []
    for h in hits:
        stories.append({
            "id": int(h["objectID"]),
            "title": h.get("title", ""),
            "url": h.get("url", ""),
            "author": h.get("author", ""),
            "points": h.get("points", 0),
            "num_comments": h.get("num_comments", 0),
            "created_at": h.get("created_at_i", 0),
        })
    return stories

def fetch_item(item_id: int) -> dict | None:
    try:
        resp = requests.get(FIREBASE_ITEM_URL.format(item_id), timeout=10)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None

def fetch_comment_tree(root_id: int, max_workers: int = 10) -> list[dict]:
    comments: list[dict] = []
   
    queue: list[tuple[int, int]] = []

  
    root = fetch_item(root_id)
    if root is None:
        return comments
    for kid_id in root.get("kids", []):
        queue.append((kid_id, 0))

    while queue:
      
        batch = queue[:]
        queue.clear()

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            future_map = {
                pool.submit(fetch_item, item_id): (item_id, depth)
                for item_id, depth in batch
            }
            for future in as_completed(future_map):
                item_id, depth = future_map[future]
                item = future.result()
                if item is None:
                    continue
                item["depth"] = depth
                comments.append(item)
                # Enqueue children
                for kid_id in item.get("kids", []):
                    queue.append((kid_id, depth + 1))

    return comments
def fetch_all(query: str) -> tuple[list[dict], dict[int, list[dict]]]:
    print(f"\nSearching Hacker News for: \"{query}\"")
    stories = search_stories(query)
    print(f"   Found {len(stories)} stories.\n")

    all_comments: dict[int, list[dict]] = {}
    for i, story in enumerate(stories, 1):
        print(f"   [{i}/{len(stories)}] Fetching comments for: {story['title'][:70]}")
        comments = fetch_comment_tree(story["id"])
        all_comments[story["id"]] = comments
    return stories, all_comments