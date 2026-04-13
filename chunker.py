
import re
from datetime import datetime, timezone
from bs4 import BeautifulSoup

def clean_html(raw_html: str | None) -> str:
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    text = soup.get_text(separator=" ")
    text = re.sub(r"\s+", " ", text).strip()
    return text
 
def _build_parent_map(comments: list[dict]) -> dict[int, dict]:

    return {c["id"]: c for c in comments if "id" in c}
 
def build_chunks(
    stories: list[dict],
    all_comments: dict[int, list[dict]],
) -> list[dict]:
    story_map = {s["id"]: s for s in stories}
    chunks: list[dict] = []
    stats = {"total": 0, "deleted": 0, "dead": 0, "empty": 0, "short": 0, "kept": 0}

    for story_id, comments in all_comments.items():
        parent_map = _build_parent_map(comments)
        story_title = story_map.get(story_id, {}).get("title", "Unknown")
        for comment in comments:
            stats["total"] += 1
            if comment.get("deleted"):
                stats["deleted"] += 1
                continue
            if comment.get("dead"):
                stats["dead"] += 1
                continue
            cleaned = clean_html(comment.get("text"))
            if not cleaned:
                stats["empty"] += 1
                continue
            word_count = len(cleaned.split())
            if word_count < 20:
                stats["short"] += 1
                continue
            parent_id = comment.get("parent")
            parent_text = ""
            if parent_id and parent_id in parent_map:
                parent_raw = parent_map[parent_id].get("text", "")
                parent_text = clean_html(parent_raw)[:120]
            ts = comment.get("time", 0)
            try:
                timestamp = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
            except (OSError, ValueError):
                timestamp = ""
            chunk = {
                "chunk_id": f"{story_id}_{comment['id']}",
                "story_id": story_id,
                "story_title": story_title,
                "text": cleaned,
                "author": comment.get("by", "[unknown]"),
                "score": comment.get("score", 0) or 0,
                "depth": comment.get("depth", 0),
                "parent_text": parent_text,
                "timestamp": timestamp,
            }
            chunks.append(chunk)
            stats["kept"] += 1
    return chunks
