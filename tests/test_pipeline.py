"""Page pipeline: from what the extractor returned (RawPage) to a Page with a verdict.

These tests use synthetic RawPage values, so the expected text is known exactly.
"""

from __future__ import annotations

import warnings

import pytest

from dhad.io.geometry import Glyph, rebuild_lines
from dhad.io.pipeline import RawPage, build_pages
from dhad.order import bidi
from order_fixtures import logical_text, reverse_letters_text, to_visual_text
from test_order import HARD_PARAGRAPH

LOGICAL = HARD_PARAGRAPH.rstrip("\n")  # 10 lines, no Latin or numbers: no ambiguity
MOJIBAKE = "".join(map(chr, (0xC7, 0xE1, 0xDA, 0xD1, 0xC8, 0xED, 0xC9)))  # cp1256 read as cp1252


def page(text: str = "", **kwargs: object) -> RawPage:
    return RawPage(number=1, stored_text=text, **kwargs)  # type: ignore[arg-type]


def build(*pages: RawPage) -> list:  # type: ignore[type-arg]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return build_pages(list(pages), repair_order=True)


def issue_codes(p: object) -> set[str]:
    return {i.code for i in p.issues}  # type: ignore[attr-defined]


def test_logical_page_is_ok_and_unchanged() -> None:
    (p,) = build(page(LOGICAL))
    assert p.verdict == "ok"
    assert p.text == LOGICAL
    assert p.source == "text-layer"


def test_visual_page_is_repaired() -> None:
    (p,) = build(page(to_visual_text(LOGICAL)))
    assert p.verdict == "repaired"
    assert p.text == LOGICAL
    assert "order.repaired" in issue_codes(p)


def test_letters_reversed_page_is_repaired() -> None:
    text = logical_text(4)
    (p,) = build(page(reverse_letters_text(text)))
    assert p.verdict == "repaired"
    assert p.text == text


def test_empty_page() -> None:
    (p,) = build(page(""))
    assert p.verdict == "empty"
    assert p.source == "none"


def test_image_only_page_needs_ocr() -> None:
    (p,) = build(page("", image_count=1))
    assert p.verdict == "needs_ocr"
    assert "page.no_text_layer" in issue_codes(p)


def test_mostly_image_page_needs_ocr() -> None:
    (p,) = build(page("12", image_count=3))
    assert p.verdict == "needs_ocr"
    assert "page.mostly_image" in issue_codes(p)


def test_garbled_page_needs_ocr() -> None:
    (p,) = build(page("\n".join([MOJIBAKE + " " + MOJIBAKE] * 10)))
    assert p.verdict == "needs_ocr"
    assert "text.garbled_lines" in issue_codes(p)


def test_replacement_and_null_characters_are_garbled() -> None:
    bad = "�ا�ل\x00\x00 ��"
    (p,) = build(page("\n".join([bad] * 6)))
    assert p.verdict == "needs_ocr"


def test_some_garbled_lines_make_the_page_mixed() -> None:
    lines = LOGICAL.split("\n") + [MOJIBAKE * 3] * 3
    (p,) = build(page("\n".join(lines)))
    assert p.verdict == "mixed"
    detail = dict(next(i.detail for i in p.issues if i.code == "text.garbled_lines"))
    assert detail["garbled_lines"] == 3


def test_english_page_is_ok() -> None:
    (p,) = build(page("An English page about dhad, 2026.\nSecond line."))
    assert p.verdict == "ok"


def test_timed_out_page() -> None:
    (p,) = build(page("", timed_out=True))
    assert p.verdict == "needs_ocr"
    assert "page.timeout" in issue_codes(p)
    assert any(i.severity == "error" for i in p.issues)


def test_short_page_follows_the_document_kind() -> None:
    """A page with little evidence uses the order found for the whole document."""
    doc_pages = [page(to_visual_text(LOGICAL))]
    short_logical = "ذهب الطالب."
    doc_pages.append(RawPage(number=2, stored_text=to_visual_text(short_logical)))
    first, second = build(*doc_pages)
    assert first.text == LOGICAL
    assert second.text == short_logical


def test_repair_order_false_keeps_the_text_layer() -> None:
    visual = to_visual_text(LOGICAL)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        (p,) = build_pages([page(visual)], repair_order=False)
    assert p.text == visual


# ------------------------------------------------------------ rebuild from positions
def glyphs_for(
    lines: list[str], *, trailing_space: bool = False
) -> tuple[tuple[Glyph, ...], tuple[tuple[float, float], ...]]:
    """Lay out each line in display order, one glyph per character, like a renderer.

    Spaces are ``(x, baseline)``; ``trailing_space`` adds one past the line's end,
    as text layers that keep the space before a line break do.
    """
    glyphs: list[Glyph] = []
    spaces: list[tuple[float, float]] = []
    for number, line in enumerate(lines):
        baseline = 800.0 - 30.0 * number
        x = 50.0
        for ch in bidi.to_visual(line, "rtl"):
            width = 6.0
            if ch == " ":
                spaces.append((x, baseline))
                x += width
                continue
            glyphs.append(Glyph(ch, x, x + width, x + 0.5, x + width - 0.5, baseline, 12.0))
            x += width
        if trailing_space:
            spaces.append((20.0, baseline))  # left of the line: where an RTL line ends
    return tuple(glyphs), tuple(spaces)


def test_a_space_outside_the_line_adds_no_break() -> None:
    lines = ["ذهب الطالب إلى المدرسة.", "قرأ الكتاب كله."]
    assert rebuild_lines(*glyphs_for(lines, trailing_space=True)) == (lines, 0)


def test_numbers_and_dates_are_never_split() -> None:
    lines = ["في الأنشطة 4.4.2 و4.4.3 أدناه.", "صدر في 1446/01/05 رسميا."]
    glyphs, spaces = glyphs_for(lines)
    extra = tuple((50.0 + 6.0 * k, b) for (_, b) in spaces[:1] for k in (1, 2))  # 2 more, line 1
    rebuilt, _ = rebuild_lines(glyphs, spaces + extra)
    assert "4.4.2" in rebuilt[0] and "1446/01/05" in rebuilt[1]


def test_jumbled_text_layer_is_rebuilt_from_positions() -> None:
    lines = LOGICAL.split("\n")
    glyphs, spaces = glyphs_for(lines)
    jumbled = "\n".join(" ".join(reversed(line.split(" ")))[::2] for line in lines)
    (p,) = build(page(jumbled, glyphs=glyphs, spaces=spaces))
    assert p.source == "rebuilt-from-positions"
    assert p.text == LOGICAL
    assert "order.rebuilt_from_positions" in issue_codes(p)


@pytest.mark.parametrize("value", [0, -1])
def test_limits_must_be_positive(value: int) -> None:
    from dhad.io.limits import Limits

    with pytest.raises(ValueError, match="positive"):
        Limits(max_pages=value)


# ------------------------------------------------------------ restored word spaces (ADR-0026)
def glued(text: str) -> str:
    """The text with its first word space lost, as Word PDFs often store it."""
    return text.replace(" ", "", 1)


def test_restored_spaces_are_used_on_logical_pages() -> None:
    raw = page(glued(LOGICAL), spaced_text=LOGICAL, inserted_spaces=1, space_threshold=0.2)
    (p,) = build(raw)
    assert p.text == LOGICAL
    assert p.verdict == "repaired"
    (issue,) = [i for i in p.issues if i.code == "text.spaces_inserted"]
    assert issue.details == {"inserted": 1, "gap_threshold": 0.2}


def test_no_inserted_spaces_means_no_issue() -> None:
    (p,) = build(page(LOGICAL, spaced_text=LOGICAL, inserted_spaces=0))
    assert p.verdict == "ok"
    assert "text.spaces_inserted" not in issue_codes(p)


def test_restored_spaces_are_ignored_on_reversed_pages() -> None:
    visual = to_visual_text(LOGICAL)
    raw = page(visual, spaced_text=visual + " x", inserted_spaces=1)
    (p,) = build(raw)
    assert p.text == LOGICAL
    assert "text.spaces_inserted" not in issue_codes(p)


def test_restored_spaces_on_a_non_arabic_page() -> None:
    (p,) = build(page("Twowords", spaced_text="Two words", inserted_spaces=1))
    assert p.text == "Two words"
    assert p.verdict == "repaired"


def test_restoring_spaces_can_be_turned_off_on_its_own() -> None:
    raw = page(glued(LOGICAL), spaced_text=LOGICAL, inserted_spaces=1)
    (p,) = build_pages([raw], restore_spaces=False)
    assert p.text == glued(LOGICAL)
    assert p.verdict == "ok"


def test_spaces_are_restored_without_order_repair() -> None:
    raw = page(glued(LOGICAL), spaced_text=LOGICAL, inserted_spaces=1)
    (p,) = build_pages([raw], repair_order=False)
    assert p.text == LOGICAL


def test_without_order_repair_reversed_pages_are_kept_as_extracted() -> None:
    visual = to_visual_text(LOGICAL)
    (p,) = build_pages([page(visual)], repair_order=False)
    assert p.text == visual


def test_both_steps_off_keeps_the_text_layer() -> None:
    raw = page(glued(LOGICAL), spaced_text=LOGICAL, inserted_spaces=1)
    (p,) = build_pages([raw], repair_order=False, restore_spaces=False)
    assert p.text == glued(LOGICAL)


def test_a_page_whose_repair_changes_nothing_is_not_repaired(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reviewer finding: "repaired" must mean the text changed."""
    import dhad.io.pipeline

    monkeypatch.setattr(dhad.io.pipeline, "_repair", lambda text, kind: (text, 2))
    visual = to_visual_text(LOGICAL)
    (p,) = build(page(visual))
    assert p.text == visual
    assert p.verdict == "ok"
    assert "order.repaired" not in issue_codes(p)
    assert "order.lines_kept" in issue_codes(p)


def test_explicit_bidi_controls_do_not_abort_the_document() -> None:
    # One line with an explicit embedding (U+202B) cannot be repaired by the
    # UAX #9 subset dhad implements; the page must still come back, unchanged.
    visual = to_visual_text(LOGICAL).split("\n")
    visual[0] = "\u202b" + visual[0] + "\u202c"
    text = "\n".join(visual)
    (p,) = build(page(text))
    assert p.text == text
    assert "order.bidi_controls" in issue_codes(p)
    assert p.verdict != "repaired"


# ------------------------------------------------------------ text layer vs. positions (ADR-0033)
BRACKETED = [
    "قرر المجلس (في جلسته الأولى) اعتماد الخطة.",
    "وتشمل الخطة (المرحلة الثانية) تدريب الموظفين.",
    "ويتولى الفريق (بإشراف الإدارة) متابعة التنفيذ.",
    "وترفع التقارير (كل ثلاثة أشهر) إلى المجلس.",
]


def mirrored(line: str) -> str:
    """Brackets stored as their mirrored glyphs, as some PDF producers do."""
    return line.translate(str.maketrans("()", ")("))


def some_words_reversed(line: str) -> str:
    """Every third word's letters reversed, as in Word PDFs with mixed runs."""
    words = line.split(" ")
    return " ".join(w[::-1] if i % 3 == 1 else w for i, w in enumerate(words))


def test_layer_with_reversed_words_is_rebuilt_from_positions() -> None:
    lines = LOGICAL.split("\n")
    glyphs, spaces = glyphs_for(lines)
    layer = "\n".join(some_words_reversed(line) for line in lines)
    (p,) = build(page(layer, glyphs=glyphs, spaces=spaces))
    assert p.text == LOGICAL
    assert p.source == "rebuilt-from-positions"


def test_layer_with_mirrored_brackets_is_rebuilt_from_positions() -> None:
    glyphs, spaces = glyphs_for(BRACKETED)
    layer = "\n".join(mirrored(line) for line in BRACKETED)
    (p,) = build(page(layer, glyphs=glyphs, spaces=spaces))
    assert p.text == "\n".join(BRACKETED)


def test_clean_layer_does_not_fetch_positions() -> None:
    calls: list[int] = []

    def source(number: int) -> None:
        calls.append(number)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        (p,) = build_pages([page("\n".join(BRACKETED))], glyph_source=source)
    assert p.text == "\n".join(BRACKETED) and p.source == "text-layer"
    assert calls == []


def test_two_columns_keep_the_text_layer() -> None:
    left, _ = glyphs_for(BRACKETED)
    right, _ = glyphs_for(BRACKETED)
    shifted = tuple(Glyph(g.text, g.left + 400, g.right + 400, g.ink_left + 400,
                          g.ink_right + 400, g.baseline, g.size) for g in right)  # fmt: skip
    layer = "\n".join(mirrored(line) for line in BRACKETED * 2)
    (p,) = build(page(layer, glyphs=left + shifted, spaces=()))
    assert p.text == layer
    assert p.source == "text-layer"


def test_repair_order_false_never_rebuilds() -> None:
    glyphs, spaces = glyphs_for(BRACKETED)
    layer = "\n".join(mirrored(line) for line in BRACKETED)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        (p,) = build_pages([page(layer, glyphs=glyphs, spaces=spaces)], repair_order=False)
    assert p.text == layer


def test_more_spaces_than_word_gaps_do_not_split_words() -> None:
    from dhad.io.geometry import _word_gaps

    widest = [(3.1, 0), (2.9, 1), (2.5, 2), (2.2, 3), (0.9, 4), (0.6, 5)]  # 6 spaces, 4 gaps
    assert [k for _, k in _word_gaps(widest)] == [0, 1, 2, 3]
    tab = [(20.0, 0), (3.0, 1), (2.9, 2), (2.8, 3)]  # one very wide gap hides nothing
    assert _word_gaps(tab) == tab


def test_a_mark_on_a_digit_does_not_split_the_number() -> None:
    from dhad.io.geometry import _in_number

    digits = [Glyph(t, 0, 1, 0, 1, 0, 1) for t in ("2", ".", "5\u0650")]
    assert _in_number(digits, 0) and _in_number(digits, 1)


# ------------------------------------------------------------ fresh review of ADR-0033
@pytest.mark.parametrize(
    "line",
    ["القيم 100 200 300 في الجدول.", "الأرقام 1, 2, 3 في القائمة.", "الفترة 5 - 6 من الشهر."],
)
def test_spaced_numbers_keep_their_spaces(line: str) -> None:
    assert rebuild_lines(*glyphs_for([line]))[0] == [line]


def test_rebuild_keeps_the_layer_line_where_the_rebuilt_one_is_ambiguous() -> None:
    lines = [*BRACKETED, "يدعم الإصدار 3 Python بالكامل."]
    glyphs, spaces = glyphs_for(lines)
    layer = "\n".join([*(mirrored(line) for line in BRACKETED), lines[-1]])
    (p,) = build(page(layer, glyphs=glyphs, spaces=spaces))
    assert p.text == "\n".join(lines)


def test_two_columns_on_offset_baselines_keep_the_text_layer() -> None:
    left, _ = glyphs_for(BRACKETED * 3)
    right, _ = glyphs_for(BRACKETED * 3)
    shifted = tuple(Glyph(g.text, g.left + 400, g.right + 400, g.ink_left + 400,
                          g.ink_right + 400, g.baseline - 15, g.size) for g in right)  # fmt: skip
    layer = "\n".join(mirrored(line) for line in BRACKETED * 6)
    (p,) = build(page(layer, glyphs=left + shifted, spaces=()))
    assert p.source == "text-layer"


def test_a_rebuild_that_loses_words_is_not_chosen() -> None:
    glyphs, spaces = glyphs_for(BRACKETED[:2])  # half the page's glyphs are missing
    layer = "\n".join(mirrored(line) for line in BRACKETED)
    (p,) = build(page(layer, glyphs=glyphs, spaces=spaces))
    assert p.text == layer


def test_layer_defects_counts() -> None:
    from dhad.io.pipeline import layer_defects

    assert layer_defects("\n".join(BRACKETED)) == 0
    assert layer_defects("1) الفقرة (أ) الثانية") == 0  # list markers are not mirrored brackets
    assert layer_defects(")المصدر(") == 1  # one damaged word counts once
    assert layer_defects("\u064fمات") == 1  # a word that starts with a mark
    assert layer_defects("ةنيعلا") == 1  # letters reversed


def test_a_long_clean_page_with_a_few_false_alarms_is_not_rebuilt() -> None:
    calls: list[int] = []

    def source(number: int) -> None:
        calls.append(number)

    clean = "\n".join(BRACKETED * 40) + "\nمثلا قليلا أولا"  # 3 words that look reversed
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        build_pages([page(clean)], glyph_source=source)
    assert calls == []


def test_only_spaces_around_a_lone_mark_are_ignored() -> None:
    from dhad.io.pdf import lone_mark

    def at(text: str):  # type: ignore[no-untyped-def]
        return lambda j: text[j] if 0 <= j < len(text) else ""

    spaced = "تعلي \u064f مات"  # a damma alone between spaces
    assert lone_mark(at(spaced), 5) and not lone_mark(at(spaced), 3)
    word_start = "كلمة \u064fمات"  # mark then letter
    assert not lone_mark(at(word_start), 5)


def test_chrome_pdf_fixture_is_rebuilt_without_losing_or_doubling_letters() -> None:
    import re
    from collections import Counter
    from pathlib import Path

    import dhad

    folder = Path(__file__).parent / "data" / "review"
    truth = (folder / "regulation_16.txt").read_text(encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        (p,) = dhad.load(folder / "regulation_16.chrome.pdf").pages
    assert p.source == "rebuilt-from-positions"
    assert Counter(re.sub(r"\s", "", p.text)) == Counter(re.sub(r"\s", "", truth))
    words = Counter(truth.split())
    kept = sum(min(n, Counter(p.text.split())[w]) for w, n in words.items())
    assert kept >= 0.6 * sum(words.values())  # regression floor; word spacing is item 2b


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("ربط الأنظمة )PORTAL) مباشرة.", "ربط الأنظمة (PORTAL) مباشرة."),
        ("ربط الأنظمة (PORTAL( مباشرة.", "ربط الأنظمة (PORTAL) مباشرة."),
        ("1) الأول 2) الثاني", "1) الأول 2) الثاني"),  # list markers stay
        ("قال (نعم) ثم مضى", "قال (نعم) ثم مضى"),
    ],
)
def test_unbalanced_brackets_in_rebuilt_lines_are_paired(given: str, expected: str) -> None:
    from dhad.io.geometry import pair_brackets

    assert pair_brackets(given) == expected
