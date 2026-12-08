"""Run every Python example in docs/chunking.md, so the page cannot drift from the code.

Blocks preceded by an HTML comment starting with "<!-- skip" are not run (they
need a downloaded tokenizer). Blocks run in order, in one namespace.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

DOC = Path(__file__).resolve().parent.parent / "docs" / "chunking.md"
FENCE = "`" * 3
BLOCK = re.compile(r"(<!-- skip[^>]*-->\s*)?" + FENCE + r"python\n(.*?)" + FENCE, re.DOTALL)


def test_examples_run() -> None:
    if not DOC.is_file():  # installed-wheel test runs check out tests and docs
        pytest.skip("docs/ not available")
    blocks = [m.group(2) for m in BLOCK.finditer(DOC.read_text(encoding="utf-8")) if not m.group(1)]
    assert len(blocks) >= 5
    namespace: dict[str, object] = {}
    for block in blocks:
        exec(compile(block, str(DOC), "exec"), namespace)  # noqa: S102  (our own docs)
