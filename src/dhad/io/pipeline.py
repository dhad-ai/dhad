"""From what an extractor returned for each page (RawPage) to Pages with verdicts.

Pure functions: no file access, so every decision can be tested exactly.

Order strategy (docs/load.md): PDF producers differ. Word, Illustrator and
browser output usually reach us in logical order; macOS Quartz output has
letters reversed inside words; Chrome output is jumbled. So for every page:

1. take the text layer as extracted;
2. ``diagnose_order`` it (page first; if the page has too little evidence, the
   whole document);
3. keep it if logical, ``fix_order`` it if reversed;
4. only if neither is confident and glyph positions are available, rebuild the
   lines from the positions of the glyphs.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field

from dhad.errors import OrderRepairWarning
from dhad.io.geometry import Glyph, rebuild_lines
from dhad.io.verdict import judge
from dhad.order.api import DEFAULT_MIN_CONFIDENCE, fix_order
from dhad.order.detect import OrderDiagnosis, diagnose, is_arabic_letter
from dhad.types import Issue, Page

__all__ = ["Glyph", "RawPage", "build_pages"]

_REPAIRABLE = ("reversed_line", "reversed_words", "reversed_letters")


@dataclass(frozen=True, slots=True)
class RawPage:
    """What the extractor returned for one page."""

    number: int
    stored_text: str  # the text layer as extracted, lines separated by "\n"
    glyphs: tuple[Glyph, ...] = ()  # positions, for rebuilding a jumbled text layer
    spaces: tuple[float, ...] = ()  # baselines of the space characters
    image_count: int = 0
    map_errors: int = 0  # characters the extractor flagged as badly mapped
    timed_out: bool = False
    error: str = ""
    issues: tuple[Issue, ...] = field(default=())


def _confident(d: OrderDiagnosis) -> bool:
    return d.confidence >= DEFAULT_MIN_CONFIDENCE and d.kind != "unknown"


def _repair(text: str, kind: str) -> tuple[str, int]:
    """Apply ``fix_order`` with a known kind; return the text and lines left unchanged."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", OrderRepairWarning)
        fixed = fix_order(text, kind=kind)  # type: ignore[arg-type]
    kept = sum(1 for w in caught if issubclass(w.category, OrderRepairWarning))
    return fixed, kept


def _order_page(raw: RawPage, doc: OrderDiagnosis | None) -> tuple[str, str, list[Issue]]:
    """Text in logical order, its source, and the issues about order."""
    text = raw.stored_text
    if not any(is_arabic_letter(c) for c in text):
        return text, "text-layer", []
    page_d = diagnose(text)
    chosen = page_d if _confident(page_d) else doc if doc and _confident(doc) else None
    if chosen is not None and chosen.kind == "logical":
        return text, "text-layer", []
    if chosen is not None and chosen.kind in _REPAIRABLE:
        fixed, kept = _repair(text, chosen.kind)
        issues = [
            Issue(
                "order.repaired",
                f"text layer was in {chosen.kind.replace('_', ' ')} order and was repaired",
                "info",
                (("kind", chosen.kind), ("confidence", chosen.confidence)),
            )
        ]
        if kept:
            issues.append(
                Issue(
                    "order.lines_kept",
                    "some lines could not be repaired with certainty and were kept as extracted",
                    "warning",
                )
            )
        return fixed, "text-layer", issues
    if raw.glyphs:
        lines, ambiguous = rebuild_lines(raw.glyphs, raw.spaces)
        issues = [
            Issue(
                "order.rebuilt_from_positions",
                "the text layer's order could not be trusted; lines were rebuilt from glyph "
                "positions (word spacing may differ from the original)",
                "warning",
                (("page_order_confidence", page_d.confidence), ("ambiguous_lines", ambiguous)),
            )
        ]
        return "\n".join(lines), "rebuilt-from-positions", issues
    issues = [
        Issue(
            "order.uncertain",
            "the order of the text layer could not be determined; it was kept as extracted",
            "warning",
            (("page_order_confidence", page_d.confidence),),
        )
    ]
    return text, "text-layer", issues


def build_pages(raw_pages: list[RawPage], *, repair_order: bool = True) -> list[Page]:
    """Turn extracted pages into Pages with logical-order text, verdicts and issues."""
    doc: OrderDiagnosis | None = None
    if repair_order:
        doc = diagnose("\n".join(p.stored_text for p in raw_pages if not p.timed_out))
    pages = []
    for raw in raw_pages:
        issues = list(raw.issues)
        if raw.timed_out or raw.error:
            issues.append(
                Issue(
                    "page.timeout" if raw.timed_out else "page.error",
                    "reading this page took too long; it was skipped"
                    if raw.timed_out
                    else f"this page could not be read: {raw.error}",
                    "error",
                )
            )
            pages.append(Page(raw.number, "", "needs_ocr", tuple(issues), "none"))
            continue
        if repair_order:
            text, source, order_issues = _order_page(raw, doc)
        else:
            text, source, order_issues = raw.stored_text, "text-layer", []
        issues.extend(order_issues)
        verdict, verdict_issues = judge(text, raw.image_count, raw.map_errors)
        issues.extend(verdict_issues)
        if verdict == "ok" and any(i.code.startswith("order.") for i in order_issues):
            verdict = "repaired"
        if verdict == "empty":
            source = "none"
        pages.append(Page(raw.number, text, verdict, tuple(issues), source))
    return pages
