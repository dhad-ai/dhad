"""Every Issue code dhad can emit is listed in docs/load.md (users filter on them)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import dhad

ROOT = Path(__file__).resolve().parent.parent
_CODE = re.compile(r'code(?:: str)?\s*=\s*"([a-z_]+\.[a-z_]+)"')


def emitted_codes() -> set[str]:
    codes: set[str] = set()
    # The installed package, so this also works where src/ is absent (install tests).
    for path in Path(dhad.__file__).parent.rglob("*.py"):
        codes |= set(_CODE.findall(path.read_text(encoding="utf-8")))
    return codes


def test_codes_are_found() -> None:
    assert {"order.repaired", "ocr.failed", "page.timeout"} <= emitted_codes()


def test_every_code_is_documented() -> None:
    doc = ROOT / "docs" / "load.md"
    if not doc.exists():
        pytest.skip("docs/ not shipped in this distribution")
    documented = set(re.findall(r"^\| `([a-z_]+\.[a-z_]+)` \|", doc.read_text("utf-8"), re.M))
    assert emitted_codes() - documented == set()
