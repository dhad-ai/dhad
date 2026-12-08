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


def test_runs_right_after_presentation_forms() -> None:
    order = [st.name for st in dhad.steps()]
    assert order.index("fix_lam_alef_order") == order.index("map_presentation_forms") + 1
