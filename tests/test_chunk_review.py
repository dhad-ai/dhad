"""Regression tests for the Phase 4 review of dhad.chunk()."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

import dhad
from dhad.types import Document, Page


class Words:
    name = "words"

    def count(self, text: str) -> int:
        return len(text.split())


class CountingWords(Words):
    """Words, recording how much text the tokenizer was asked to count."""

    def __init__(self) -> None:
        self.calls = 0
        self.characters = 0

    def count(self, text: str) -> int:
        self.calls += 1
        self.characters += len(text)
        return super().count(text)


def test_a_long_heading_respects_the_budget() -> None:
    text = "# " + "عنوان طويل " * 10 + "\nنص."
    chunks = dhad.chunk(text, tokenizer="chars", max_tokens=20)
    assert all(c.token_count <= 20 or len(c.text.split()) == 1 for c in chunks)
    assert chunks[0].heading is not None and chunks[0].heading.startswith("عنوان")


def test_hash_lines_in_code_fences_are_not_headings() -> None:
    text = "# الأصل\nنص.\n\n```\n# comment\nx = 1\n```\nبعد."
    chunks = dhad.chunk(text, tokenizer="chars", max_tokens=1000)
    assert [c.heading for c in chunks] == ["الأصل"]


def test_indented_hash_lines_are_not_headings() -> None:
    chunks = dhad.chunk("نص.\n\n    # code\nبعد.", tokenizer="chars", max_tokens=1000)
    assert [c.heading for c in chunks] == [None]


def test_the_nearest_heading_names_the_chunk() -> None:
    (c,) = dhad.chunk("# الباب\n## الفصل\nنص.", tokenizer="chars", max_tokens=1000)
    assert c.heading == "الفصل"


def test_tokenizer_work_stays_proportional_to_the_input() -> None:
    """Reviewer finding: re-counting every candidate sent ~1,300 x the input through count()."""
    text = " ".join(["كلمة"] * 20_000)  # no punctuation: the worst case
    words = CountingWords()
    chunks = dhad.chunk(text, tokenizer=words, max_tokens=512)
    assert sum(c.token_count for c in chunks) == 20_000
    assert words.characters < 60 * len(text)
    assert words.calls < 20_000 * 2


# ------------------------------------------------------------ properties with headings and pages
WORDS = st.sampled_from(["كتب", "الطالب", "1,000", "3.5", "https://a.b/c", "؟", "word"])
KINDS = st.sampled_from(
    ["space", "space", "line", "paragraph", "sentence", "question", "comma", "h1", "h2"]
)
PARTS = st.lists(st.tuples(WORDS, KINDS), max_size=80)


def render(parts: list[tuple[str, str]], prefix: str) -> str:
    """Text whose every word, heading titles included, is unique (prefix + index)."""
    nl = chr(10)
    out = []
    for i, (word, kind) in enumerate(parts):
        tag = f"{prefix}{i}"
        sep = {
            "space": " ",
            "line": nl,
            "paragraph": nl * 2,
            "sentence": ". ",
            "question": "؟ ",
            "comma": "، ",
            "h1": f"{nl}# عنوان{tag}{nl}",
            "h2": f"{nl}## فرع{tag}{nl}",
        }[kind]
        out.append(f"{word}{tag}{sep}")
    return "".join(out)


@given(
    pages=st.lists(PARTS, min_size=1, max_size=4),
    max_tokens=st.integers(2, 30),
    data=st.data(),
)
def test_documents_with_headings_and_overlap(
    pages: list[list[tuple[str, str]]], max_tokens: int, data: st.DataObject
) -> None:
    overlap = data.draw(st.integers(0, max_tokens - 1))
    texts = [render(parts, f"p{n}w") for n, parts in enumerate(pages)]
    doc = Document(
        pages=tuple(
            Page(number=n, text=t, verdict="ok", issues=(), source="text-layer")
            for n, t in enumerate(texts, start=1)
        ),
        source="d.pdf",
        language="ar",
    )
    chunks = dhad.chunk(doc, tokenizer=Words(), max_tokens=max_tokens, overlap=overlap)
    words = [w for t in texts for w in t.split()]
    position = 0
    for c in chunks:
        assert c.token_count <= max_tokens or len(c.text.split()) == 1
        ws = c.text.split()
        start = next(i for i in range(len(words)) if words[i : i + len(ws)] == ws)
        assert start <= position  # nothing skipped, nothing reordered
        position = max(position, start + len(ws))
        assert c.pages and all(1 <= p <= len(texts) for p in c.pages)
    assert position == len(words)
