"""Table-driven unit tests, one block per normalization step.

Strings are written with escapes where invisible characters are involved, so a
failing assertion is readable without rendering Arabic or bidi controls.
"""

from __future__ import annotations

import pytest

from dhad.normalization import steps as s

LRM, RLM, ALM = "\u200e", "\u200f", "\u061c"
LRE, RLE, PDF, LRO, RLO = "\u202a", "\u202b", "\u202c", "\u202d", "\u202e"
LRI, RLI, FSI, PDI = "\u2066", "\u2067", "\u2068", "\u2069"
ZWNJ, ZWJ = "\u200c", "\u200d"
ALL_BIDI = LRM + RLM + ALM + LRE + RLE + PDF + LRO + RLO + LRI + RLI + FSI + PDI


# ------------------------------------------------------------ map_presentation_forms
@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("", ""),
        ("hello 123", "hello 123"),
        ("ﺍﻟﻋﺮﺑﻲ", "العربي"),  # العربي
        ("ﻻ", "لا"),  # lam-alef ligature -> lam + alef (logical order)
        ("ﻷ", "لأ"),  # lam-alef with hamza above
        ("ﹱ", "ـ\u064b"),  # tatweel with fathatan
        ("ﷲ", "الله"),  # Allah ligature
        ("العربي", "العربي"),  # base
    ],
)
def test_map_presentation_forms(given: str, expected: str) -> None:
    assert s.map_presentation_forms(given) == expected


@pytest.mark.parametrize("kept", ["ﷺ", "ﷻ", "﷼", "ﹰ", "ﱞ", "\ufeff", "﴾"])
def test_map_presentation_forms_leaves_exceptions(kept: str) -> None:
    assert s.map_presentation_forms("x" + kept + "y") == "x" + kept + "y"


# ------------------------------------------------------------ strip_bidi_controls
def test_strip_bidi_controls_removes_all_twelve() -> None:
    assert s.strip_bidi_controls("a" + ALL_BIDI + "b") == "ab"


def test_strip_bidi_controls_keeps_zwj_zwnj_and_bom() -> None:
    text = "می" + ZWNJ + "خواهم " + "\U0001f469" + ZWJ + "\U0001f4bb\ufeff"
    assert s.strip_bidi_controls(text) == text


# ------------------------------------------------------------ strip_stray_bidi_controls
@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("plain", "plain"),
        ("a" + PDF + "b", "ab"),  # PDF with no initiator: ignored by UAX #9 (X7)
        ("a" + RLE + PDF + "b", "ab"),  # empty embedding
        ("a" + LRO + PDF + PDF + "b", "ab"),  # empty override + a now-unmatched PDF
        ("a" + RLE + LRE + PDF + PDF + "b", "ab"),  # nested empty embeddings
        ("a" + LRM + LRM + LRM + "b", "a" + LRM + "b"),  # run of the same mark
        ("a" + LRM + RLE + PDF + LRM + "b", "a" + LRM + "b"),  # removal exposes a run
        ("a" + RLM + "b" + RLM + "c", "a" + RLM + "b" + RLM + "c"),  # not adjacent: kept
        ("a" + LRM + RLM + "b", "a" + LRM + RLM + "b"),  # different marks: kept
        ("a" + RLE + "b" + PDF + "c", "a" + RLE + "b" + PDF + "c"),  # real embedding: kept
        ("a" + RLE + "b", "a" + RLE + "b"),  # unmatched initiator affects display: kept
        ("a" + PDI + "b", "a" + PDI + "b"),  # unmatched PDI acts as a neutral: kept
        ("a" + LRI + PDI + "b", "a" + LRI + PDI + "b"),  # empty isolate acts as a neutral: kept
        ("a" + RLI + PDF + "b" + PDI, "a" + RLI + "b" + PDI),  # PDF cannot close an isolate
        ("a" + RLE + RLI + PDF + PDI + PDF, "a" + RLE + RLI + PDI + PDF),  # PDF inside isolate
        # In plain text this PDF is unmatched (pairing resets per paragraph), but in
        # HTML/Markdown a newline is whitespace and the PDF closes the RLE: kept.
        ("a" + RLE + "\n" + PDF + "b", "a" + RLE + "\n" + PDF + "b"),
        ("a\n" + PDF + "b", "a\nb"),  # unmatched under both readings: removed
        ("a\u2029" + PDF + "b", "a\u2029b"),
        ("a" + RLI + "\n" + RLE + PDI + PDF, "a" + RLI + "\n" + RLE + PDI + PDF),
        ("a" + RLE * 130 + PDF * 130 + "b", "ab"),  # deep nesting past UAX #9's 125 limit
        ("a" + RLE * 130 + "x" + PDF * 130, "a" + RLE * 130 + "x" + PDF * 130),
        ("x" + ZWNJ + ZWNJ + "y", "x" + ZWNJ + ZWNJ + "y"),  # ZWNJ is not a bidi control
    ],
)
def test_strip_stray_bidi_controls(given: str, expected: str) -> None:
    assert s.strip_stray_bidi_controls(given) == expected


# ------------------------------------------------------------ strip_tatweel
@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("مــحمد", "محمد"),  # مــحمد
        ("ـ", ""),
        ("no tatweel", "no tatweel"),
    ],
)
def test_strip_tatweel(given: str, expected: str) -> None:
    assert s.strip_tatweel(given) == expected


# ------------------------------------------------------------ strip_harakat
def test_strip_harakat_removes_the_eight_harakat_and_superscript_alef() -> None:
    marks = "".join(chr(c) for c in range(0x064B, 0x0653)) + "\u0670"
    assert s.strip_harakat("ب" + marks + "ت") == "بت"


def test_strip_harakat_examples() -> None:
    assert s.strip_harakat("م\u064fح\u064eم\u0651\u064eد") == (
        "محمد"  # muhammad with damma, fatha, shadda, fatha -> without
    )
    assert s.strip_harakat("ه\u0670ذا") == "هذا"  # ه\u0670ذا -> هذا


@pytest.mark.parametrize(
    "kept",
    ["\u0653", "\u0654", "\u0655", "\u0656", "\u065f", "\u06d6", "\u06e1", "\u06ed"],
)
def test_strip_harakat_keeps_hamza_madda_and_quranic_marks(kept: str) -> None:
    assert s.strip_harakat("ا" + kept) == "ا" + kept


# ------------------------------------------------------------ unify_alef
@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("أحمد", "احمد"),  # أحمد
        ("إسلام", "اسلام"),  # إسلام
        ("آخر", "اخر"),  # آخر
        ("ٱلله", "الله"),  # ٱلله
        ("ا\u0654حمد", "احمد"),  # decomposed أ
        ("ا\u0655", "ا"),  # decomposed إ
        ("ا\u0653", "ا"),  # decomposed آ
        ("ا\u0654\u0654", "ا"),  # repeated marks
        ("ؤئ", "ؤئ"),  # ؤ ئ are not alef: untouched
        ("ا\u064e\u0654", "ا\u064e"),  # NFD order: harakah first
        ("أ\u064e\u0654", "ا\u064e"),
        ("ا\u0654\u064e\u0654", "ا\u064e"),
        ("ا\u064e", "ا\u064e"),  # harakat alone: untouched
        ("أإآ", "ااا"),
    ],
)
def test_unify_alef(given: str, expected: str) -> None:
    assert s.unify_alef(given) == expected


# ------------------------------------------------------------ opt-in lossy letter steps
def test_teh_marbuta_to_heh() -> None:
    assert s.teh_marbuta_to_heh("مدرسة") == "مدرسه"


def test_alef_maqsura_to_yeh() -> None:
    assert s.alef_maqsura_to_yeh("مصطفى") == "مصطفي"


# ------------------------------------------------------------ digits_to_ascii
@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("١٤٤٦/٠٥/١٢", "1446/05/12"),
        ("۱۲۳", "123"),  # Persian/Urdu digits
        ("٣٫٥", "3٫5"),  # Arabic decimal separator is left alone
        ("123", "123"),
    ],
)
def test_digits_to_ascii(given: str, expected: str) -> None:
    assert s.digits_to_ascii(given) == expected


# ------------------------------------------------------------ separators_to_ascii
@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("٣٫٥", "٣.٥"),  # decimal separator; digits are another step
        ("٢٬٠٠٠", "٢,٠٠٠"),  # thousands separator
        ("٪١٥", "%١٥"),  # percent sign
        ("15.5% 2,000", "15.5% 2,000"),
        ("، ؛ ؟", "، ؛ ؟"),  # Arabic comma, semicolon, ? untouched
    ],
)
def test_separators_to_ascii(given: str, expected: str) -> None:
    assert s.separators_to_ascii(given) == expected


def test_search_profile_matches_ascii_queries() -> None:
    import dhad

    text = "٪١٥٫٥ و ٢٬٠٠٠"
    assert dhad.normalize(text, "search") == "%15.5 و 2,000"
    assert dhad.normalize(text, "display") == text  # only the search profile
