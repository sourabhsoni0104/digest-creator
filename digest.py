import os
from groq import Groq
from dotenv import load_dotenv
MODEL = "llama-3.3-70b-versatile"
MAX_CHUNKS = 60
MAX_TOKENS = 2000
SYSTEM_PROMPT = """\
You are a senior technical analyst. You will be given a set of real Hacker News \
comments about a specific technology topic. Each comment includes the author, \
community score, thread depth, and the full text.

Your job is to synthesize these comments into a developer-oriented digest with \
exactly these 5 sections:

1. **Main Arguments & Key Takeaways**
2. **Pros & Cons**
3. **Commonly Mentioned Alternative Tools or Approaches**
4. **Notable Dissenting Opinions or Minority Views**
5. **Recurring Concerns or Warnings**

Rules:
- Ground every single point in the actual comment data provided. Cite authors \
when a specific person makes a notable claim.
- Do NOT hallucinate, speculate, or add your own opinions.
- Be specific and concrete. A developer should be able to make a real decision \
based on your digest.
- Avoid vague summaries like "opinions are mixed" or "there are many views". \
Instead, state what those opinions actually are.
- If a section has no relevant data, write "No significant data in this sample."
- Do NOT use any markdown formatting. No **, no ##, no #, no bold, no headers. \
Use plain text only. Use numbered lists (1. 2. 3.) and dashes (-) for bullet \
points. Write section titles in plain uppercase text like "MAIN ARGUMENTS & KEY TAKEAWAYS".
- Do NOT use em dashes. Use regular dashes (-) or commas instead.
"""
def select_chunks(chunks: list[dict], top_n: int = MAX_CHUNKS) -> list[dict]:
    ranked = sorted(chunks, key=lambda c: (-c["score"], c["depth"]))
    return ranked[:top_n]


def format_chunks_for_prompt(chunks: list[dict], query: str) -> str:
    lines = [f'Topic: "{query}"\n']
    for i, c in enumerate(chunks, 1):
        lines.append(
            f"[{i}] Author: {c['author']} | Score: {c['score']} | "
            f"Depth: {c['depth']} | Story: {c['story_title']}\n"
            f"{c['text']}\n"
        )
    return "\n".join(lines)
def generate_digest(chunks: list[dict], query: str) -> str:
    load_dotenv()
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise EnvironmentError(
            "GROQ_API_KEY not found. Create a .env file with:\n"
            "  GROQ_API_KEY=your_key_here"
        )
    selected = select_chunks(chunks)
    user_prompt = format_chunks_for_prompt(selected, query)
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=MAX_TOKENS,
    )
    digest = _strip_formatting(response.choices[0].message.content)
    _print_digest(digest, query)
    return digest
def _strip_formatting(text: str) -> str:
    import re
    text = text.replace("**", "")
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = text.replace("—", "-")
    text = text.replace("–", "-")
    return text
def _print_digest(digest: str, query: str) -> None:
    print(f"\nHN DIGEST: \"{query}\"\n")
    print(digest)