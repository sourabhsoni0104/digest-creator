import sys
from fetcher import fetch_all
from chunker import build_chunks
from digest import generate_digest
 
 
def main() -> None:
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = input("Enter a Hacker News search query: ").strip()
 
    if not query:
        print("Error: empty query. Exiting.")
        sys.exit(1)
 
    stories, all_comments = fetch_all(query)
 
    chunks = build_chunks(stories, all_comments)
 
    if not chunks:
        print("No usable comments found. Try a different query.")
        sys.exit(0)
 
    generate_digest(chunks, query)
 
 
if __name__ == "__main__":
    main()