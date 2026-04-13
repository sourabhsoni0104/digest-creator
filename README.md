# HN Thread Intelligence Tool

A command-line tool that fetches live Hacker News discussions on any topic, structures the comment data, and generates a high-signal digest using the Groq LLM API.

## Quick Start

```bash
cd hn_tool
pip install requests beautifulsoup4 groq python-dotenv
echo "GROQ_API_KEY=your_key_here" > .env
python main.py "SQLite in production"
```

You can get a free Groq API key at [console.groq.com](https://console.groq.com/).

## Project Structure

```
hn_tool/
  main.py        ← Entry point (CLI arg or interactive prompt)
  fetcher.py     ← Stage 1: data acquisition + audit
  chunker.py     ← Stage 2: chunking + filtering
  digest.py      ← Stage 3: chunk selection + Groq digest
  .env           ← GROQ_API_KEY (user-created, gitignored)
  .gitignore
  README.md
```

---

## Write-Up

### Stage 1: Data Audit

For the demo query "SQLite in production", the tool pulled 7 stories from the Algolia HN Search API and then recursively fetched every comment tree using the Firebase HN API. This yielded 443 total comments across all 7 threads. The largest thread ("SQLite in Production: Lessons from Running a Store on a Single File") contributed 134 comments, while the smallest ("Backup Strategies for SQLite in Production") had only 4. The average comment depth across the dataset was 1.49, which tells us the discussion was fairly top-heavy — most comments are direct replies to the story or first-level replies, with relatively few deeply nested sub-threads.

Out of the 443 comments, 26 were flagged as unusable during the audit: 6 were marked `dead` by HN moderators (typically spam or flagged content), 10 were `deleted` by their authors, and 10 had empty `text` fields (which usually means the comment was deleted but the record remains). That puts usable data quality at 94.1%, which is solid — the vast majority of the raw data carries real signal. These unusable items are still kept in the raw data at this stage so that the chunker in Stage 2 can make its own independent filtering decisions rather than losing data prematurely.

The two-API approach (Algolia for search, Firebase for tree traversal) was a deliberate choice. Algolia gives fast relevance-ranked results but doesn't include the `kids` array needed for recursion. Firebase has the full item structure but no search capability. Using both lets us discover the best threads quickly and then walk their comment trees completely. Comments are fetched with a thread pool of 10 concurrent workers using BFS to keep throughput high without hammering the API.

### Stage 2: Chunking Strategy

The chunking strategy is a 1:1 mapping — each comment becomes exactly one chunk, no splitting or merging. This keeps provenance simple: every chunk traces back to one specific comment by one specific author. Each chunk preserves the following context fields:

- **`depth`** (integer): 0 for top-level comments, 1 for replies, 2 for reply-to-replies, etc. This is computed during fetching and lets the LLM understand where a comment sits in the conversation hierarchy.
- **`parent_text`** (string, max 120 chars): A short excerpt of the parent comment's text. This gives the LLM enough conversational context to interpret replies ("I disagree because...") without needing to serialize the entire tree structure. 120 characters was chosen as a balance between context and token cost.
- **`score`** (integer): The community upvote count, used later in Stage 3 to rank chunks by signal quality.
- **`timestamp`** (ISO 8601): Preserved so the LLM could theoretically distinguish older consensus from newer takes, and for traceability.
- **`author`**, **`story_id`**, **`story_title`**: Metadata for attribution and grouping.

HTML is stripped using BeautifulSoup and whitespace is normalized. Then four filters are applied in sequence: deleted → dead → empty text → minimum 20 words. Of the 443 comments, 141 were discarded: 10 deleted, 6 dead, 0 empty (already caught by the deleted filter above), and 125 that were under 20 words. That last filter is the most aggressive — it removes "+1" comments, bare links, and one-word reactions that would dilute the digest. The trade-off is that occasionally a genuinely insightful short comment gets dropped, but in practice the 302 surviving chunks are noticeably more substantive.

The decision to store `parent_text` as a truncated excerpt rather than a full parent reference is a deliberate trade-off: it duplicates a small amount of data but avoids the complexity and token cost of encoding tree relationships for the LLM. For the digest use case, knowing "this comment was replying to someone who said X" is enough — the model doesn't need the full ancestry chain.

### Stage 3: Digest Generation

The top 60 chunks are selected by sorting on score (descending) then depth (ascending), so high-signal, top-level comments surface first. These are formatted into a numbered list with author, score, depth, and full text, then sent to the Groq API (llama-3.3-70b-versatile) in a single call. The system prompt instructs the model to produce exactly 5 sections — Main Arguments, Pros & Cons, Alternatives, Dissenting Opinions, and Recurring Warnings — and explicitly forbids hallucination and vague language like "opinions are mixed." Every point must be grounded in the actual comment data and cite specific authors.

One known limitation is that HN's Firebase API returns `score: null` for most comments (scores are only reliably exposed for stories), so the ranking ends up being driven mostly by depth. A future improvement could use comment length or reply count as a proxy for quality. The 2000-token cap on the response also means that for very active threads, the digest compresses a lot of nuance — but for a quick decision-making tool, that compression is the point.
