"""The pinned Unicode tables are consistent with the rule in ADR-0012."""

from __future__ import annotations

import unicodedata

from dhad._unicode import tables

POSITIONAL = {"<isolated>", "<initial>", "<medial>", "<final>"}


def in_blocks(cp: int) -> bool:
    return 0xFB50 <= cp <= 0xFDFF or 0xFE70 <= cp <= 0xFEFF


def test_header() -> None:
    assert tables.UCD_VERSION == "18.0.0"
    assert len(tables.UNICODEDATA_SHA256) == 64


def test_sizes() -> None:
    assert len(tables.PRESENTATION_FORMS) == 712
    assert len(tables.PRESENTATION_FORMS_UNMAPPED) == 19


def test_sources_are_in_blocks_and_targets_are_not() -> None:
    for cp, target in tables.PRESENTATION_FORMS.items():
        assert in_blocks(cp), hex(cp)
        assert 1 <= len(target) <= 4, hex(cp)
        assert " " not in target, hex(cp)
        assert not any(in_blocks(ord(t)) for t in target), hex(cp)


def test_mapped_and_unmapped_are_disjoint() -> None:
    assert not set(tables.PRESENTATION_FORMS) & set(tables.PRESENTATION_FORMS_UNMAPPED)


def test_known_exceptions_are_unmapped() -> None:
    for cp in (0xFDFA, 0xFDFB, 0xFDFC, 0xFE70, 0xFC5E, 0xFDF0, 0xFDF1):
        assert cp in tables.PRESENTATION_FORMS_UNMAPPED, hex(cp)
    for cp in (0xFEFF, 0xFD3E, 0xFD3F, 0xFDD0, 0xFDFD):  # no decomposition at all
        assert cp not in tables.PRESENTATION_FORMS
        assert cp not in tables.PRESENTATION_FORMS_UNMAPPED


def test_spot_values() -> None:
    assert tables.PRESENTATION_FORMS[0xFEF5] == "لآ"  # lam-alef with madda
    assert tables.PRESENTATION_FORMS[0xFEFB] == "لا"  # lam-alef isolated
    assert tables.PRESENTATION_FORMS[0xFE8D] == "ا"  # alef isolated
    assert tables.PRESENTATION_FORMS[0xFE71] == "ـ\u064b"  # tatweel with fathatan
    assert tables.PRESENTATION_FORMS[0xFDF2] == "الله"  # Allah ligature


def test_agrees_with_stdlib_where_stdlib_knows_the_character() -> None:
    """Cross-check against this Python's unicodedata (an older UCD on 3.10)."""
    checked = 0
    for cp, target in tables.PRESENTATION_FORMS.items():
        decomposition = unicodedata.decomposition(chr(cp)).split()
        if not decomposition:  # character newer than this Python's UCD
            continue
        assert decomposition[0] in POSITIONAL, hex(cp)
        assert "".join(chr(int(h, 16)) for h in decomposition[1:]) == target, hex(cp)
        checked += 1
    assert checked >= 600


def test_nothing_missing_compared_with_stdlib() -> None:
    """Reverse check: every character the rule selects in this Python's UCD is mapped."""
    for cp in [*range(0xFB50, 0xFE00), *range(0xFE70, 0xFF00)]:
        ch = chr(cp)
        decomposition = unicodedata.decomposition(ch).split()
        selected = (
            bool(decomposition)
            and decomposition[0] in POSITIONAL
            and "0020" not in decomposition
            and unicodedata.category(ch) == "Lo"
            and "STOP SIGN" not in unicodedata.name(ch, "")
        )
        assert selected == (cp in tables.PRESENTATION_FORMS), hex(cp)
