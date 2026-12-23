# HN Digest

Give it a topic. It reads the Hacker News threads about it and writes a short digest in which every point links to the comment it came from.

```sh
hn-digest SQLite in production
hn-digest "zig vs rust" --days 365 -o digest.html
```

[Watch the original demo](https://drive.google.com/file/d/1Eh5-_HW0gQCWF0sj6s66Lr9HXiwG8yw1/view?usp=sharing) (first version)

## Install

Needs Python 3.10 or newer and a free [Groq API key](https://console.groq.com/keys).

```sh
git clone https://github.com/sourabhsoni0104/digest-creator && cd digest-creator
pip install -e .
cp .env.example .env    # then add your key
```

`python main.py "topic"` works too. To see what would be sent without a key, add `--dry-run`.

## Options

| Option | Meaning |
| --- | --- |
| `-n, --stories N` | Threads to read (default 7) |
| `-d, --days N` | Only stories from the last N days |
| `-o, --output FILE` | Write `.md`, `.html`, `.json` or `.txt` |
| `-f, --format` | Force a format, e.g. `-f json` to pipe into another tool |
| `--budget N` | Approximate tokens of comments to send (default 4500, sized for Groq's free tier) |
| `--model ID` | Any Groq model with strict structured outputs (default `openai/gpt-oss-120b`) |
| `--dry-run` | Print the prompt and stop |
| `--no-cache` | Skip the one-hour cache in `~/.cache/hn-digest` |

Progress goes to stderr, so stdout holds only the digest.

## How it works

1. **Fetch** (`fetch.py`). Algolia's HN API finds the stories and returns each whole thread in one request.
2. **Select** (`comments.py`). Deleted comments and those under 20 words are dropped. The rest are ranked by how much discussion they started, depth, length and story points. HN does not publish comment scores, so none are used. Threads take turns, with at most three comments per author, until the token budget is full.
3. **Digest** (`digest.py`). The model must answer in a fixed JSON schema and give comment numbers for every point.
4. **Check and render** (`digest.py`, `render.py`). Points whose sources do not exist are dropped, and the rest become links.

The check proves that a cited comment exists. It does not prove that the model read it correctly, so follow the link before relying on a point. A digest also covers only the comments that fit the budget, not the full threads.

## Tests

```sh
pip install -e '.[dev]' && pytest
```

They run offline. The [original write-up](docs/original-write-up.md) covers the first version's data audit and design choices.
