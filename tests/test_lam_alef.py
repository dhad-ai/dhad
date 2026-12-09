"""fix_lam_alef_order: lam-alef ligatures that PDF producers store alef-first.

Rule approved by the maintainer (ADR-0024): an alef directly followed by another
alef form and then lam never occurs at the start of a correct Arabic word, so
"اإل" -> "الإ" there. Only at the start of a word (or after a one-letter
prefix), because text layers without spaces glue words together.
"""

from __future__ import annotations

import pytest

import dhad
from dhad.normalization import steps as s

A, A_HAMZA_ABOVE, A_HAMZA_BELOW, A_MADDA = "ا", "أ", "إ", "آ"
LAM = "ل"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        # al-isdar (the edition) stored as alef, hamza-below alef, lam
        ("اإلصدار", "الإصدار"),
        ("األول", "الأول"),  # al-awwal
        ("اآللات", "الآلات"),  # al-alat
        ("االجرائي", "الاجرائي"),  # plain alef
        ("واألوامر", "والأوامر"),  # wa- prefix
        ("باإلضافة", "بالإضافة"),  # bi- prefix
        ("x اإلصدار.", "x الإصدار."),
    ],
)
def test_fixes_alef_first_lam_alef_at_word_start(given: str, expected: str) -> None:
    assert s.fix_lam_alef_order(given) == expected


@pytest.mark.parametrize(
    "kept",
    [
        "ذهباإلى",  # "dhahaba ila" glued: mid-word, kept
        "إلى",  # ila: no alef before
        "الإصدار",  # already correct
        "الان",  # al-an
        "abc",
        # The negation "la" glued to a word that starts with alef + lam: a correct
        # word. li- + al- is written with one lam-lam and no alef (lil-isdar), so
        # "li" is not a prefix this rule may skip (review, 2026-12-10).
        "لاإله",  # la-ilaha, unspaced
        "لاإلى",  # la-ila
        "لاالتزام",  # la-iltizam
        "ولاإله",  # wa-la-ilaha
    ],
)
def test_leaves_everything_else(kept: str) -> None:
    assert s.fix_lam_alef_order(kept) == kept


def test_step_is_registered_but_not_in_quran_safe() -> None:
    profiles = dhad.profiles()
    for name in ("display", "embedding", "search"):
        assert "fix_lam_alef_order" in profiles[name]
    assert "fix_lam_alef_order" not in profiles["quran-safe"]
    info = {st.name: st for st in dhad.steps()}
    assert not info["fix_lam_alef_order"].lossy


def test_runs_after_every_step_that_deletes_or_unifies_letters() -> None:
    # A deleted tatweel, mark or bidi control, or a unified alef, can complete the
    # pattern; running the repair before them made normalize() non-idempotent.
    order = [st.name for st in dhad.steps()]
    for earlier in (
        "map_presentation_forms",
        "strip_tatweel",
        "strip_harakat",
        "strip_bidi_controls",
        "strip_stray_bidi_controls",
        "unify_alef",
    ):
        assert order.index(earlier) < order.index("fix_lam_alef_order")


@pytest.mark.parametrize("profile", ["display", "embedding", "search"])
@pytest.mark.parametrize(
    "text",
    [
        "اـأل",  # alef, tatweel, alef-hamza, lam
        "ا\u200eأل",  # alef, LRM, alef-hamza, lam
        "ا\u202b\u202cأل",  # alef, RLE, PDF, alef-hamza, lam
        "إأل",  # unify_alef makes alef, alef, lam
        "ا\u064eأل",  # alef, fatha, alef-hamza, lam
    ],
)
def test_found_by_review_is_idempotent(profile: str, text: str) -> None:
    once = dhad.normalize(text, profile)
    assert dhad.normalize(once, profile) == once
