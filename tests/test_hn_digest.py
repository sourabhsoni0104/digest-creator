import json

import pytest

from hn_digest import cli, digest, fetch
from hn_digest.comments import clean_html, collect, select
from hn_digest.render import FORMATS

LONG = "word " * 30


def node(id, text=LONG, author="ann", children=()):
    return {"id": id, "text": text, "author": author, "children": list(children), "created_at_i": 1}


STORY = {"id": 1, "title": "SQLite <3", "points": 100, "num_comments": 5, "url": "", "created_at": 1}


def sample():
    tree = {"children": [
        node(10, "<p>Backups are <i>hard</i> &amp; slow</p>" + LONG, "bob", [node(11, author="cat"), node(12, "short")]),
        node(13, None, None, [node(14, author="dan")]),
    ]}
    return collect([STORY], {1: tree})


def test_clean_html_separates_paragraphs_and_decodes_entities():
    assert clean_html("a<p>b &#x27;c&#x27; <a href='x'>d</a>") == "a b 'c' d"
    assert clean_html(None) == ""


def test_collect_counts_and_keeps_replies_under_deleted_comments():
    found, stats = sample()
    assert stats == {"total": 5, "removed": 1, "short": 1, "kept": 3}
    by_id = {c.id: c for c in found}
    assert by_id[10].replies == 2
    assert by_id[11].parent_text.startswith("Backups are hard & slow")
    assert by_id[14].depth == 1 and by_id[14].parent_text == ""


def test_very_deep_threads_do_not_overflow():
    tree = node(5000)
    for i in range(3000):
        tree = node(i + 10, children=[tree])
    assert collect([STORY], {1: {"children": [tree]}})[1]["total"] == 3001


def test_select_ranks_discussion_shares_between_stories_and_caps_authors():
    big = {"children": [node(100 + i, author=f"a{i}", children=[node(200 + i, "x")]) for i in range(20)]}
    small = {"children": [node(300 + i, author="same") for i in range(9)]}
    found, _ = collect([STORY, {**STORY, "id": 2}], {1: big, 2: small})
    chosen = select(found, 400)
    assert {c.story_id for c in chosen} == {1, 2}
    everything = select(found, 100_000)
    assert sum(c.author == "same" for c in everything) == 3
    assert sum(digest.format_comment(0, c).count("") // 4 for c in chosen) <= 420


def raw(**sections):
    return {"summary": "Fine.", **{k: [] for k in digest.SECTIONS}, **sections}


def test_verify_drops_invented_sources():
    found, _ = sample()
    result, dropped = digest.verify(raw(
        cons=[{"point": "Hard backups", "sources": [1, 99, 1]}, {"point": "Made up", "sources": [0, 42]}]), found)
    assert dropped == 1
    assert [[c.id for c in p["sources"]] for p in result["sections"]["cons"]] == [[10]]


@pytest.mark.parametrize("fmt", FORMATS)
def test_every_format_links_or_names_the_source(fmt):
    found, _ = sample()
    result, _ = digest.verify(raw(cons=[{"point": "Uses <script>", "sources": [1]}]), found)
    out = FORMATS[fmt]("a <b> topic", result, [STORY])
    assert "bob" in out
    if fmt == "html":
        assert "<script>" not in out and "item?id=10" in out
    if fmt == "json":
        assert json.loads(out)["sections"]["cons"][0]["sources"][0]["id"] == 10


class Reply:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self.body, self.headers, self.ok, self.text = status, body, headers or {}, status < 400, "err"

    def json(self):
        return self.body

    def raise_for_status(self):
        pass


def test_model_call_waits_out_a_rate_limit(monkeypatch):
    replies = [Reply(429, headers={"retry-after": "0"}),
               Reply(body={"choices": [{"message": {"content": json.dumps(raw())}}]})]
    monkeypatch.setattr(digest.requests, "post", lambda *a, **k: replies.pop(0))
    assert digest.ask_model([], "m", "k")["summary"] == "Fine."


def test_cut_off_answer_is_a_readable_error(monkeypatch):
    monkeypatch.setattr(digest.requests, "post", lambda *a, **k: Reply(body={"choices": [{"message": {"content": '{"summ'}}]}))
    with pytest.raises(digest.DigestError, match="cut off"):
        digest.ask_model([], "m", "k")


def test_client_caches_and_retries(monkeypatch, tmp_path):
    calls = []
    replies = [Reply(503), Reply(body={"ok": 1})]
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    monkeypatch.setattr(fetch.requests, "get", lambda *a, **k: calls.append(1) or replies.pop(0))
    client = fetch.Client(cache_dir=tmp_path)
    assert client.get("x") == client.get("x") == {"ok": 1}
    assert len(calls) == 2


def test_cli_writes_format_from_extension(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "search_stories", lambda *a, **k: [STORY])
    monkeypatch.setattr(cli, "fetch_threads", lambda *a, **k: {1: {"children": [node(10, author="bob")]}})
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(digest, "ask_model", lambda *a, **k: raw(pros=[{"point": "Simple", "sources": [1]}]))
    out = tmp_path / "d.md"
    assert cli.main(["sqlite", "-o", str(out)]) == 0
    assert "[bob](https://news.ycombinator.com/item?id=10)" in out.read_text()


def test_missing_key_is_a_clean_error(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(cli, "search_stories", lambda *a, **k: [STORY])
    monkeypatch.setattr(cli, "fetch_threads", lambda *a, **k: {1: {"children": [node(10)]}})
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert cli.main(["sqlite"]) == 1
    assert "GROQ_API_KEY is not set" in capsys.readouterr().err
