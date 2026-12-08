"""Every example shown in docs/normalization.md, so the docs cannot drift from the code."""

from __future__ import annotations

from typing import Any

import pytest

import dhad

EXAMPLES: list[tuple[str, str, dict[str, Any], str]] = [
    ("ﺍﻟﻌﺮﺑﻴﺔ", "display", {}, "العربية"),
    ("م\u064fح\u064eم\u064e\u0651د", "search", {}, "محمد"),
    ("مــحمد", "embedding", {}, "محمد"),
    ("ه\u0670ذا", "search", {}, "هذا"),
    ("١٤٤٦", "search", {}, "1446"),
    ("ع\u064eل\u0650م ع\u0650ل\u0652م ع\u064eل\u064eم", "search", {}, "علم علم علم"),
    ("أمل آمل", "search", {}, "امل امل"),
    (
        "مدرسة مصطفى على",
        "search",
        {"enable": ["teh_marbuta_to_heh", "alef_maqsura_to_yeh"]},
        "مدرسه مصطفي علي",
    ),
    ("می\u200cخواهم", "search", {}, "می\u200cخواهم"),
    ("﷼ ﷺ", "search", {}, "﷼ ﷺ"),
]


@pytest.mark.parametrize(("text", "profile", "kwargs", "expected"), EXAMPLES)
def test_documented_example(text: str, profile: str, kwargs: dict[str, Any], expected: str) -> None:
    assert dhad.normalize(text, profile, **kwargs) == expected


def test_documented_explain_example() -> None:
    report = dhad.explain("مـد", "embedding")
    assert [(c.step, c.changed) for c in report] == [
        ("map_presentation_forms", False),
        ("fix_lam_alef_order", False),
        ("strip_tatweel", True),
        ("strip_bidi_controls", False),
    ]


def test_documented_toggles_and_listings() -> None:
    text = "م\u064fح\u064eم\u0651\u064eد"  # muhammad with harakat
    assert dhad.normalize(text, "search", disable=["strip_harakat"]) == text
    assert set(dhad.profiles()) == {"display", "embedding", "search", "quran-safe"}
    assert {st.name for st in dhad.steps()} >= set(dhad.profiles()["search"])


def test_documented_stray_and_ligature_behaviour() -> None:
    lrm = "\u200e"
    assert dhad.normalize("a" + lrm + lrm + "b", "display") == "a" + lrm + "b"  # LRM LRM -> LRM
    assert dhad.normalize("ﻻ", "display") == "لا"  # lam-alef -> lam, alef
    assert dhad.normalize("ﷰ", "search") == "ﷰ"  # Quranic stop sign kept
