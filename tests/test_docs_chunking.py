"""Run every Python example in docs/chunking.md and docs/ocr.md, so they cannot drift from the code.

Blocks preceded by an HTML comment starting with "<!-- skip" are not run (they
need a downloaded tokenizer or model). Blocks of a page run in order, in one namespace.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parent.parent / "docs"
FENCE = "`" * 3
BLOCK = re.compile(r"(<!-- skip[^>]*-->\s*)?" + FENCE + r"python\n(.*?)" + FENCE, re.DOTALL)


@pytest.mark.parametrize(("page", "at_least"), [("chunking.md", 5), ("ocr.md", 1)])
def test_examples_run(page: str, at_least: int) -> None:
    doc = DOCS / page
    if not doc.is_file():  # installed-wheel test runs check out tests and docs
        pytest.skip("docs/ not available")
    blocks = [m.group(2) for m in BLOCK.finditer(doc.read_text(encoding="utf-8")) if not m.group(1)]
    assert len(blocks) >= at_least
    import dhad

    namespace: dict[str, object] = {"dhad": dhad}
    for block in blocks:
        exec(compile(block, str(doc), "exec"), namespace)  # noqa: S102  (our own docs)
