"""Public data types for loaded documents (docs/DESIGN.md section 4).

All fields are keyword-only, so fields can be added in later versions without
breaking code that constructs these objects.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Literal

__all__ = ["Chunk", "Document", "Issue", "Page", "PageSource", "Severity", "Verdict"]

Verdict = Literal["ok", "repaired", "needs_ocr", "mixed", "empty"]
Severity = Literal["info", "warning", "error"]
PageSource = Literal["text-layer", "rebuilt-from-positions", "plain", "ocr", "none"]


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

    def normalized(
        self,
        profile: str,
        *,
        enable: Iterable[str] = (),
        disable: Iterable[str] = (),
    ) -> Document:
        """A copy with every page's text normalized; page numbers, verdicts and issues kept.

        Takes the same arguments as ``dhad.normalize`` (the language is the
        document's). Normalize before ``dhad.chunk`` to keep page numbers in chunks.
        """
        from dhad.normalization.api import normalize

        enable, disable = tuple(enable), tuple(disable)
        pages = tuple(
            replace(
                p,
                text=normalize(
                    p.text, profile, language=self.language, enable=enable, disable=disable
                ),
            )
            for p in self.pages
        )
        return replace(self, pages=pages)


@dataclass(frozen=True, slots=True, kw_only=True)
class Chunk:
    """A piece of text sized for an embedding model, with where it came from.

    ``text`` is an exact slice of the source text (pages joined by a blank line),
    never cut inside a word. ``token_count`` is ``tokenizer``'s count of ``text``;
    it exceeds the budget only when a single word does. ``pages`` lists every page
    the chunk spans (empty for plain strings); ``heading`` is the Markdown heading
    of the section the chunk starts in, if any.
    """

    text: str
    index: int
    token_count: int
    tokenizer: str
    pages: tuple[int, ...] = ()
    source: str = ""
    heading: str | None = None
