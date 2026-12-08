"""dhad's UAX #9 implementation against the official Unicode conformance tests.

Data: tests/data/BidiCharacterTest-implicit-18.0.0.txt.gz, every line of
BidiCharacterTest.txt (UCD 18.0.0) without explicit embedding, override or
isolate characters. By default one line in STEP is checked so the suite stays
fast; set DHAD_BIDI_FULL=1 to check all of them.

Line format: code points; paragraph direction (0 LTR, 1 RTL, 2 auto); resolved
paragraph level; resolved levels ("x" for characters removed by rule X9);
visual order of the remaining character indices.
"""

from __future__ import annotations

import gzip
import os
from pathlib import Path

import pytest

from dhad.order import bidi

DATA = Path(__file__).parent / "data" / "BidiCharacterTest-implicit-18.0.0.txt.gz"
STEP = 1 if os.environ.get("DHAD_BIDI_FULL") else 7
DIRECTIONS: dict[str, bidi.Direction] = {"0": "ltr", "1": "rtl", "2": "auto"}


def cases() -> list[tuple[int, str]]:
    lines = gzip.decompress(DATA.read_bytes()).decode("utf-8").splitlines()
    body = [line for line in lines if line and not line.startswith("#")]
    return [(number, line) for number, line in enumerate(body) if number % STEP == 0]


def test_subset_has_expected_size() -> None:
    lines = gzip.decompress(DATA.read_bytes()).decode("utf-8").splitlines()
    assert sum(1 for line in lines if line and not line.startswith("#")) == 91605


def conformance_failures() -> list[int]:
    failures = []
    for number, line in cases():
        fields = line.split(";")
        text = "".join(chr(int(h, 16)) for h in fields[0].split())
        result = bidi.resolve(text, DIRECTIONS[fields[1]])
        levels = ["x" if lv is None else str(lv) for lv in result.levels]
        order = [str(i) for i in result.visual_order()]
        expected = (int(fields[2]), fields[3].split(), fields[4].split())
        if (result.paragraph_level, levels, order) != expected:
            failures.append(number)
    return failures


def test_conformance() -> None:
    failures = conformance_failures()
    assert not failures, f"{len(failures)} of {len(cases())} failed, first lines: {failures[:10]}"


@pytest.mark.parametrize(
    ("target", "mutant"),
    [
        ("_bracket_pairs", lambda *args: []),  # rule N0 switched off
        ("_strong", lambda cls: {"L": "L", "R": "R"}.get(cls)),  # EN/AN no longer count as R
    ],
)
def test_conformance_test_detects_broken_rules(
    monkeypatch: pytest.MonkeyPatch, target: str, mutant: object
) -> None:
    """The conformance test is not vacuous: breaking a rule makes it fail."""
    monkeypatch.setattr(bidi, target, mutant)
    assert conformance_failures()


@pytest.mark.parametrize(
    ("logical", "visual"),
    [
        ("abc", "abc"),
        ("ابج", "جبا"),  # Arabic letters reversed
        ("اب 123 ج", "ج 123 با"),  # number keeps LTR order
        ("ا (ب) ج", "ج (ب) ا"),  # brackets mirrored
        ("ا 1446/05/12", "1446/05/12 ا"),  # date stays one LTR run
        ("ا ABC DEF ب", "ب ABC DEF ا"),  # Latin phrase kept together
    ],
)
def test_to_visual_examples(logical: str, visual: str) -> None:
    assert bidi.to_visual(logical, "rtl") == visual
