"""The examples and limitations stated in docs/order.md."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import dhad
import dhad.order.api
from order_fixtures import reverse_letters_text, reverse_words_text, to_visual_text

DOC = (Path(__file__).resolve().parent.parent / "docs" / "order.md").read_text(encoding="utf-8")
LOGICAL = "قرأ الطالب 3 كتب."
BREAKERS = {
    "reversed_line": to_visual_text,
    "reversed_words": reverse_words_text,
    "reversed_letters": reverse_letters_text,
}


def doc_example(kind: str) -> str:
    match = re.search(r"\| `" + kind + r"` \|.*\| `(.*)` \|", DOC)
    assert match, kind
    return match.group(1)


@pytest.mark.parametrize("kind", list(BREAKERS))
def test_documented_examples(kind: str) -> None:
    assert doc_example(kind) == BREAKERS[kind](LOGICAL)
    assert dhad.fix_order(doc_example(kind), kind=kind) == LOGICAL  # type: ignore[arg-type]


def test_documented_limitation_expanded_lam_alef() -> None:
    salam = "سلام"
    # Ligature kept as one presentation form: repaired correctly.
    visual_ligature = "ﻡﻼﺳ"
    repaired = dhad.fix_order(visual_ligature, kind="reversed_line")
    assert dhad.normalize(repaired, "display") == salam
    # Ligature already expanded to lam + alef by another tool: lam and alef come out swapped.
    visual_expanded = "ملاس"
    assert dhad.fix_order(visual_expanded, kind="reversed_line") == "سالم"


def test_documented_default_threshold() -> None:
    assert "confidence >= 0.8" in DOC
    assert dhad.order.api.DEFAULT_MIN_CONFIDENCE == 0.8
