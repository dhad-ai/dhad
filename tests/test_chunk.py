"""dhad.chunk(): boundaries, budgets, pages, headings, overlap."""

from __future__ import annotations

from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

import dhad
from dhad.types import Document, Page

SENTENCES = [
    "ذهب الطالب إلى المكتبة صباحا.",
    "هل قرأت الكتاب الجديد؟",
    "قال المعلم: الدرس طويل، لكنه مفيد؛ فاستمعوا جيدا.",
    "زار الوفد 3 مدن في 2025.",
    "الرابط https://example.com/a.b?x=1,2 مفيد.",
]


class Words:
    """Counts whitespace-separated words: easy to reason about in tests."""

    name = "words"

    def count(self, text: str) -> int:
        return len(text.split())


def chunk_texts(text: str, **kwargs: object) -> list[str]:
    return [c.text for c in dhad.chunk(text, **kwargs)]  # type: ignore[arg-type]


# ------------------------------------------------------------ basics
def test_tokenizer_is_required() -> None:
    with pytest.raises(TypeError):
        dhad.chunk("نص")  # type: ignore[call-arg]


def test_short_text_is_one_chunk() -> None:
    (c,) = dhad.chunk("  ذهب الطالب إلى المكتبة.  ", tokenizer="chars")
    assert c.text == "ذهب الطالب إلى المكتبة."
    assert (c.index, c.tokenizer, c.pages, c.source, c.heading) == (0, "chars", (), "", None)
    assert c.token_count == len(c.text)


def test_empty_text_has_no_chunks() -> None:
    assert dhad.chunk(" \n\n ", tokenizer="chars") == []


@pytest.mark.parametrize(("max_tokens", "overlap"), [(0, 0), (10, -1), (10, 10), (10, 11)])
def test_bad_budgets_are_rejected(max_tokens: int, overlap: int) -> None:
    with pytest.raises(ValueError):
        dhad.chunk("نص", tokenizer="chars", max_tokens=max_tokens, overlap=overlap)


def test_token_count_is_the_tokenizers_count_of_the_chunk() -> None:
    text = " ".join(SENTENCES * 4)
    for c in dhad.chunk(text, tokenizer=Words(), max_tokens=12):
        assert c.token_count == Words().count(c.text)
        assert c.tokenizer == "words"


# ------------------------------------------------------------ boundaries
def test_paragraphs_are_preferred() -> None:
    first, second = "أ " * 40, "ب " * 40
    text = first.strip() + "\n\n" + second.strip()
    assert chunk_texts(text, tokenizer=Words(), max_tokens=60) == [first.strip(), second.strip()]


def test_sentences_before_clauses() -> None:
    text = " ".join(SENTENCES[:2] * 3)
    for t in chunk_texts(text, tokenizer=Words(), max_tokens=10):
        assert t.endswith((".", "؟"))


def test_arabic_semicolon_and_comma_are_used_when_a_sentence_is_too_long() -> None:
    sentence = "قال المعلم كلاما كثيرا جدا، ثم شرح الدرس شرحا وافيا؛ ثم انصرف الطلاب جميعا."
    texts = chunk_texts(sentence, tokenizer=Words(), max_tokens=6)
    assert texts[0].endswith("،")
    assert texts[1].endswith("؛")


def test_latin_comma_inside_numbers_is_not_a_boundary() -> None:
    text = "المبلغ 1,000,000 ريال " + "كلمة " * 20
    assert all(
        "1,000,000" in t or "1," not in t
        for t in chunk_texts(text, tokenizer=Words(), max_tokens=5)
    )


def test_a_word_longer_than_the_budget_is_kept_whole() -> None:
    url = "https://example.com/" + "a" * 300
    chunks = dhad.chunk("انظر " + url + " الآن", tokenizer="chars", max_tokens=50)
    assert [c.text for c in chunks] == ["انظر", url, "الآن"]
    assert chunks[1].token_count == len(url)


# ------------------------------------------------------------ headings
def test_markdown_headings_start_chunks() -> None:
    text = "# المقدمة\nنص أول.\n\n## الفصل الأول\nنص ثان.\nنص ثالث."
    chunks = dhad.chunk(text, tokenizer=Words(), max_tokens=100)
    assert [c.heading for c in chunks] == ["المقدمة", "الفصل الأول"]
    assert chunks[1].text.startswith("## الفصل الأول")


def test_heading_applies_to_later_chunks_of_its_section() -> None:
    text = "# القسم\n" + " ".join(SENTENCES * 3)
    chunks = dhad.chunk(text, tokenizer=Words(), max_tokens=15)
    assert len(chunks) > 2
    assert {c.heading for c in chunks} == {"القسم"}


# ------------------------------------------------------------ documents
def page(number: int, text: str, verdict: str = "ok") -> Page:
    return Page(number=number, text=text, verdict=verdict, issues=(), source="text-layer")  # type: ignore[arg-type]


def test_documents_keep_page_numbers_and_source() -> None:
    doc = Document(
        pages=(
            page(1, "صفحة أولى قصيرة."),
            page(2, "صفحة ثانية قصيرة."),
            page(3, "x" * 5, "needs_ocr"),
        ),
        source="report.pdf",
        language="ar",
    )
    (c,) = dhad.chunk(doc, tokenizer="chars", max_tokens=1000)
    assert c.pages == (1, 2)
    assert c.source == "report.pdf"
    assert c.text == "صفحة أولى قصيرة.\n\nصفحة ثانية قصيرة."


def test_each_chunk_lists_the_pages_it_spans() -> None:
    doc = Document(pages=(page(1, "أ " * 30), page(2, "ب " * 30)), source="d.pdf", language="ar")
    chunks = dhad.chunk(doc, tokenizer=Words(), max_tokens=40)
    assert [c.pages for c in chunks] == [(1,), (1, 2), (2,)] or [c.pages for c in chunks] == [
        (1,),
        (2,),
    ]
    assert all(c.pages for c in chunks)


def test_normalized_documents_keep_their_pages() -> None:
    doc = Document(
        pages=(page(1, "ك\u064eت\u064eب\u064e"), page(2, "ع\u0650ل\u0652م\u064c")),
        source="d.pdf",
        language="ar",
    )
    clean = doc.normalized("search")
    assert [p.text for p in clean.pages] == ["كتب", "علم"]
    assert [p.number for p in clean.pages] == [1, 2]
    assert clean.source == "d.pdf"


# ------------------------------------------------------------ overlap
def test_overlap_repeats_whole_sentences() -> None:
    text = " ".join(SENTENCES[:2] * 4)
    chunks = chunk_texts(text, tokenizer=Words(), max_tokens=15, overlap=5)
    for a, b in pairwise(chunks):
        last_sentence = a.split(". ")[-1].split("؟ ")[-1]
        assert b.startswith(last_sentence) or len(last_sentence.split()) > 5


def test_no_overlap_by_default() -> None:
    text = " ".join(SENTENCES * 4)
    words = [w for t in chunk_texts(text, tokenizer=Words(), max_tokens=12) for w in t.split()]
    assert words == text.split()


def test_no_overlap_across_a_heading() -> None:
    text = "# أ\n" + " ".join(SENTENCES[:2]) + "\n\n# ب\n" + SENTENCES[2]
    chunks = dhad.chunk(text, tokenizer=Words(), max_tokens=100, overlap=10)
    assert chunks[1].text.startswith("# ب")


# ------------------------------------------------------------ properties
WORDS = st.sampled_from(
    ["كتب", "الطالب", "مدرسة", "1,000", "3.5", "https://a.b/c?d=1", "؟", "،", "؛", ".", "word"]
)
SEPARATORS = st.sampled_from([" ", " ", " ", "\n", "\n\n", ". ", "؟ ", "، ", "؛ "])
TEXT = st.lists(st.tuples(WORDS, SEPARATORS), max_size=120).map(
    lambda parts: "".join(w + sep for w, sep in parts)
)


@given(text=TEXT, max_tokens=st.integers(1, 40))
def test_chunks_are_exact_slices_covering_every_word(text: str, max_tokens: int) -> None:
    chunks = dhad.chunk(text, tokenizer=Words(), max_tokens=max_tokens)
    assert all(c.text in text for c in chunks)
    assert [w for c in chunks for w in c.text.split()] == text.split()
    for c in chunks:
        assert c.token_count <= max_tokens or len(c.text.split()) == 1
    assert [c.index for c in chunks] == list(range(len(chunks)))


# Words made unique (a number appended), so a chunk's position in the text is unambiguous.
UNIQUE_TEXT = st.lists(st.tuples(WORDS, SEPARATORS), max_size=120).map(
    lambda parts: "".join(f"{w}{i}{sep}" for i, (w, sep) in enumerate(parts))
)


@given(text=UNIQUE_TEXT, max_tokens=st.integers(2, 40), data=st.data())
def test_overlap_never_loses_or_reorders_words(
    text: str, max_tokens: int, data: st.DataObject
) -> None:
    overlap = data.draw(st.integers(0, max_tokens - 1))
    chunks = dhad.chunk(text, tokenizer=Words(), max_tokens=max_tokens, overlap=overlap)
    assert all(c.text in text for c in chunks)
    words = text.split()
    position = 0
    for c in chunks:  # each chunk starts at or before where the last one ended, never skipping
        ws = c.text.split()
        start = words.index(ws[0])
        assert words[start : start + len(ws)] == ws
        assert start <= position  # no gap after the previous chunk
        position = max(position, start + len(ws))
    assert position == len(words)


@given(text=TEXT)
def test_chunking_is_deterministic(text: str) -> None:
    assert dhad.chunk(text, tokenizer="chars", max_tokens=30) == dhad.chunk(
        text, tokenizer="chars", max_tokens=30
    )


# ------------------------------------------------------------ linear-time patterns
_OLD_HEADING = r" {0,3}#{1,6}[ \t]+(\S.*?)[ \t#]*"
_OLD_STOPS = r"[.!?\u061f\u06d4\u2026]+[\u00bb\"')\]\u201d\u2019]*(?=\s)"
_PIECES = st.lists(
    st.sampled_from(["#", " ", "\t", "a", ".", "!", "\u061f", ")", "\u00bb", "\n", "x y"]),
    max_size=30,
).map("".join)


@given(_PIECES)
def test_heading_matches_the_previous_pattern(line: str) -> None:
    import re

    from dhad.chunking.api import _heading

    old = re.fullmatch(_OLD_HEADING, line)
    assert _heading(line) == (old.group(1) if old else None)


@given(_PIECES)
def test_sentence_stops_match_the_previous_pattern(text: str) -> None:
    import re

    from dhad.chunking.api import _LEVELS

    assert [m.end() for m in _LEVELS[0].finditer(text)] == [
        m.end() for m in re.finditer(_OLD_STOPS, text)
    ]


def test_long_runs_of_punctuation_are_fast() -> None:
    import time

    from dhad.chunking.api import _LEVELS, _heading

    n = 200_000
    t = time.perf_counter()
    list(_LEVELS[0].finditer("." * n + "x"))
    _heading("# a" + " " * n + "x")
    dhad.chunk("." * n + "x " + "\u061f" * n, max_tokens=50, tokenizer="chars")
    assert time.perf_counter() - t < 5.0
