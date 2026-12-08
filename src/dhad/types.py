"""Public data types for loaded documents (docs/DESIGN.md section 4).

All fields are keyword-only, so fields can be added in later versions without
breaking code that constructs these objects.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

__all__ = ["Document", "Issue", "Page", "PageSource", "Severity", "Verdict"]

Verdict = Literal["ok", "repaired", "needs_ocr", "mixed", "empty"]
Severity = Literal["info", "warning", "error"]
PageSource = Literal["text-layer", "rebuilt-from-positions", "plain", "none"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Issue:
    """Something dhad noticed or did on a page.

    ``code`` is stable and machine-readable (for example ``"text.garbled_lines"``);
    ``detail`` holds the measured values and the thresholds they were compared
    with, as ``(name, value)`` pairs (hashable); ``details`` gives them as a dict.
    """

    code: str
    message: str
    severity: Severity
    detail: tuple[tuple[str, str | int | float], ...] = ()

    @property
    def details(self) -> dict[str, str | int | float]:
        return dict(self.detail)


@dataclass(frozen=True, slots=True, kw_only=True)
class Page:
    """One page of a document, in logical reading order."""

    number: int  # 1-based
    text: str
    verdict: Verdict
    issues: tuple[Issue, ...]
    source: PageSource


@dataclass(frozen=True, slots=True, kw_only=True)
class Document:
    """A loaded document: its pages and where it came from (file name only)."""

    pages: tuple[Page, ...]
    source: str
    language: str

    @property
    def text(self) -> str:
        """The usable text: all pages except those that need OCR, separated by blank lines.

        Pages with the verdict ``"needs_ocr"`` are left out because their text, if
        any, is unreliable (garbled or mostly missing). ``"mixed"`` pages are
        included. Use ``pages`` to see every page.
        """
        return "\n\n".join(p.text for p in self.pages if p.text and p.verdict != "needs_ocr")
