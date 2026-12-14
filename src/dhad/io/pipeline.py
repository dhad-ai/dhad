"""From what an extractor returned for each page (RawPage) to Pages with verdicts.

Pure functions apart from the optional ``glyph_source`` callback, so every
decision can be tested exactly.

Order strategy (docs/load.md, ADR-0025): for every page

1. take the text layer as extracted;
2. ``diagnose_order`` it (page first; if the page has too little evidence, the
   whole document);
3. keep it if logical (restoring spaces the text layer lost, ADR-0026), or
   ``fix_order`` it if reversed;
4. only if neither is confident, rebuild the lines from the positions of the
   glyphs (experimental).
"""

from __future__ import annotations

import unicodedata
import warnings
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from dhad.errors import OrderRepairError, OrderRepairWarning
from dhad.io.dates import find_dates, is_plausible_date
from dhad.io.geometry import Glyph, has_columns, rebuild_lines, rebuild_lines_detail
from dhad.io.verdict import judge
from dhad.order.api import DEFAULT_MIN_CONFIDENCE, fix_order
from dhad.order.detect import OrderDiagnosis, diagnose, is_arabic_letter, letter_vote
from dhad.types import Issue, Page, PageSource, Verdict

__all__ = ["GlyphSource", "RawPage", "build_pages", "ocr_failed", "ocr_page"]

_REPAIRABLE = ("reversed_line", "reversed_words", "reversed_letters")
# Issues that mean dhad changed the text layer: the verdict becomes "repaired".
_CHANGED = frozenset({"order.repaired", "order.rebuilt_from_positions", "text.spaces_inserted"})

#: Fetches glyph positions for a page number: ``(glyphs, space baselines)`` or None.
GlyphSource = Callable[[int], tuple[tuple[Glyph, ...], tuple[tuple[float, float], ...]] | None]


@dataclass(frozen=True, slots=True, kw_only=True)
class RawPage:
    """What the extractor returned for one page."""

    number: int
    stored_text: str  # the text layer as extracted, lines separated by "\n"
    spaced_text: str = ""  # the same with missing word spaces restored ("" = none)
    inserted_spaces: int = 0
    space_threshold: float = 0.0
    glyphs: tuple[Glyph, ...] = ()  # positions, if already known
    spaces: tuple[tuple[float, float], ...] = ()  # (x, baseline) of each space
    image_count: int = 0
    map_errors: int = 0
    too_large: int = 0  # number of characters, if the page was too large to read
    timed_out: bool = False
    error: str = ""
    skipped: str = ""  # why the page was not read (a document limit was reached)

    @property
    def failed(self) -> bool:
        return bool(self.timed_out or self.error or self.too_large or self.skipped)


def _confident(d: OrderDiagnosis) -> bool:
    return d.confidence >= DEFAULT_MIN_CONFIDENCE and d.kind != "unknown"


def _repair(text: str, kind: str) -> tuple[str, int]:
    """Apply ``fix_order`` with a known kind; return the text and lines left unchanged."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", OrderRepairWarning)
        fixed = fix_order(text, kind=kind)  # type: ignore[arg-type]
    kept = sum(1 for w in caught if issubclass(w.category, OrderRepairWarning))
    return fixed, kept


def _bidi_controls_issue(d: OrderDiagnosis) -> Issue:
    return Issue(
        code="order.bidi_controls",
        message=f"text looks like {d.kind.replace('_', ' ')} order but contains explicit bidi "
        "embedding or isolate characters, so it was kept as extracted; remove them "
        "(dhad.normalize(text, 'quran-safe')) and call dhad.fix_order",
        severity="warning",
        detail=(("kind", d.kind), ("confidence", d.confidence)),
    )


def _spaces_issue(raw: RawPage) -> Issue:
    return Issue(
        code="text.spaces_inserted",
        message="word spaces missing from the text layer were restored from glyph positions",
        severity="info",
        detail=(("inserted", raw.inserted_spaces), ("gap_threshold", raw.space_threshold)),
    )


# A text layer in logical order overall can still be damaged word by word (seen in
# Word and other producers' PDFs): some words stored with their letters reversed,
# brackets stored as their mirrored glyphs, marks detached from their letters.
# Such a page is rebuilt from glyph positions (ADR-0033) when:
# - the layer has at least MIN_LAYER_DEFECTS damaged words and MIN_DEFECT_SHARE of
#   its Arabic words (a long clean page has a few false alarms: مثلا looks reversed);
# - the page is not set in columns;
# - the rebuilt text has the same Arabic letters (within LETTER_TOLERANCE) and about
#   the same number of words (WORD_TOLERANCE): nothing lost, joined or duplicated;
# - the rebuilt text has less than half the damaged words, counting each ambiguous
#   rebuilt line (a Latin word next to a number) that the layer cannot settle.
MIN_LAYER_DEFECTS = 3
MIN_DEFECT_SHARE = 0.005
LETTER_TOLERANCE = 0.02
WORD_TOLERANCE = 0.1
_OPENERS, _CLOSERS = "([{", ")]}"


def layer_defects(text: str) -> int:
    """Damaged-looking Arabic words in a text layer; 0 for clean logical text.

    A word counts once if its letter order looks reversed, it starts with a
    closing bracket or ends with an opening one (mirrored: ``)المصدر(``), or it
    starts with a combining mark (a mark needs a letter before it).
    """
    return sum(_damaged(word) for word in text.split())


def _damaged(word: str) -> bool:
    letters = [i for i, c in enumerate(word) if is_arabic_letter(c)]
    if not letters:
        return False
    return (
        letter_vote(word) < 0
        or (word[0] in _CLOSERS and letters[0] == 1)
        or (word[-1] in _OPENERS and letters[-1] == len(word) - 2)
        or unicodedata.category(word[0]) == "Mn"
    )


def _arabic_words(text: str) -> int:
    return sum(any(is_arabic_letter(c) for c in word) for word in text.split())


def _same_content(layer: str, rebuilt: str) -> bool:
    """Same Arabic letters and about as many words: the rebuild lost nothing."""
    a = Counter(c for c in layer if is_arabic_letter(c))
    b = Counter(c for c in rebuilt if is_arabic_letter(c))
    total = max(sum(a.values()), 1)
    if sum(((a - b) + (b - a)).values()) > LETTER_TOLERANCE * total:
        return False
    words_a, words_b = len(layer.split()), len(rebuilt.split())
    return abs(words_a - words_b) <= WORD_TOLERANCE * max(words_a, 1)


def _positions(
    raw: RawPage, glyph_source: GlyphSource | None
) -> tuple[tuple[Glyph, ...], tuple[tuple[float, float], ...]] | None:
    positions = (raw.glyphs, raw.spaces) if raw.glyphs else None
    if positions is None and glyph_source is not None:
        positions = glyph_source(raw.number)
    return positions if positions and positions[0] else None


def _rebuilt_if_better(
    raw: RawPage, text: str, glyph_source: GlyphSource | None
) -> tuple[str, PageSource, list[Issue]] | None:
    before = layer_defects(text)
    if before < max(MIN_LAYER_DEFECTS, MIN_DEFECT_SHARE * _arabic_words(text)):
        return None
    positions = _positions(raw, glyph_source)
    if positions is None or has_columns(positions[0]):
        return None
    lines, ambiguous = rebuild_lines_detail(*positions)
    # An ambiguous rebuilt line got a guessed reading. If the layer has a line with
    # the same characters, it is the producer's own (logical) reading: use it.
    layer_lines = {_key(line): line for line in text.splitlines()}
    unsettled = 0
    for number in ambiguous:
        match = layer_lines.get(_key(lines[number]))
        if match is None:
            unsettled += 1
        else:
            lines[number] = match
    rebuilt = "\n".join(lines)
    if not _same_content(text, rebuilt):
        return None
    after = layer_defects(rebuilt) + unsettled
    if after * 2 >= before:
        return None
    issue = Issue(
        code="order.rebuilt_from_positions",
        message=f"the text layer had {before} damaged words (reversed letters, mirrored "
        f"brackets, detached marks); lines were rebuilt from glyph positions, which had {after}",
        severity="warning",
        detail=(
            ("layer_defects", before),
            ("rebuilt_defects", after),
            ("ambiguous_lines", len(ambiguous)),
        ),
    )
    return rebuilt, "rebuilt-from-positions", [issue]


def _key(line: str) -> str:
    return "".join(sorted(line.replace(" ", "")))


def _order_page(
    raw: RawPage,
    doc: OrderDiagnosis | None,
    glyph_source: GlyphSource | None,
    *,
    repair_order: bool,
    restore_spaces: bool,
) -> tuple[str, PageSource, list[Issue]]:
    """Text in logical order, its source, and the issues about how it was obtained."""
    text = raw.stored_text
    has_spaces = restore_spaces and bool(raw.inserted_spaces and raw.spaced_text)
    if not any(is_arabic_letter(c) for c in text):
        if has_spaces:
            return raw.spaced_text, "text-layer", [_spaces_issue(raw)]
        return text, "text-layer", []
    page_d = diagnose(text)
    chosen = page_d if _confident(page_d) else doc if doc and _confident(doc) else None
    if chosen is not None and chosen.kind == "logical" and repair_order:
        better = _rebuilt_if_better(raw, text, glyph_source)
        if better is not None:
            return better
    if chosen is not None and chosen.kind == "logical":
        if has_spaces:
            return raw.spaced_text, "text-layer", [_spaces_issue(raw)]
        return text, "text-layer", []
    if not repair_order:
        return text, "text-layer", []
    if chosen is not None and chosen.kind in _REPAIRABLE:
        try:
            fixed, kept = _repair(text, chosen.kind)
        except OrderRepairError:
            # Explicit bidi embeddings/isolates: outside the UAX #9 subset dhad
            # implements. Keep the page as extracted rather than abort load().
            return text, "text-layer", [_bidi_controls_issue(chosen)]
        issues = []
        if fixed != text:
            issues.append(
                Issue(
                    code="order.repaired",
                    message=f"text layer was in {chosen.kind.replace('_', ' ')} order and was "
                    "repaired",
                    severity="info",
                    detail=(("kind", chosen.kind), ("confidence", chosen.confidence)),
                )
            )
        if kept:
            issues.append(
                Issue(
                    code="order.lines_kept",
                    message="some lines could not be repaired with certainty and were kept as "
                    "extracted",
                    severity="warning",
                )
            )
        return fixed, "text-layer", issues
    positions = _positions(raw, glyph_source)
    if positions is not None:
        lines, ambiguous = rebuild_lines(*positions)
        issues = [
            Issue(
                code="order.rebuilt_from_positions",
                message="the text layer's order could not be trusted; lines were rebuilt from "
                "glyph positions (experimental: word spacing, brackets, marks and dates may be "
                "wrong)",
                severity="warning",
                detail=(
                    ("page_order_confidence", page_d.confidence),
                    ("ambiguous_lines", ambiguous),
                ),
            )
        ]
        return "\n".join(lines), "rebuilt-from-positions", issues
    issues = [
        Issue(
            code="order.uncertain",
            message="the order of the text layer could not be determined; it was kept as extracted",
            severity="warning",
            detail=(("page_order_confidence", page_d.confidence),),
        )
    ]
    return text, "text-layer", issues


def _failed_page(raw: RawPage) -> Page:
    if raw.too_large:
        issue = Issue(
            code="page.too_large",
            message="the page has more characters than the limit and was not read",
            severity="error",
            detail=(("characters", raw.too_large),),
        )
    elif raw.skipped:
        issue = Issue(
            code="page.skipped",
            message=f"this page was not read: {raw.skipped}",
            severity="error",
        )
    elif raw.timed_out:
        issue = Issue(
            code="page.timeout",
            message="reading this page took too long; it was skipped",
            severity="error",
        )
    else:
        issue = Issue(
            code="page.error", message=f"this page could not be read: {raw.error}", severity="error"
        )
    return Page(number=raw.number, text="", verdict="needs_ocr", issues=(issue,), source="none")


def build_pages(
    raw_pages: list[RawPage],
    *,
    repair_order: bool = True,
    restore_spaces: bool = True,
    glyph_source: GlyphSource | None = None,
    plain: bool = False,
) -> list[Page]:
    """Turn extracted pages into Pages with logical-order text, verdicts and issues.

    ``repair_order`` and ``restore_spaces`` toggle the two steps independently;
    spaces are only restored on pages whose text layer is in logical order.
    ``glyph_source`` is called only for pages whose order cannot be decided from
    the text layer. ``plain`` marks text files (source ``"plain"``).
    """
    readable = [p for p in raw_pages if not p.failed]
    doc: OrderDiagnosis | None = None
    if repair_order or restore_spaces:
        doc = diagnose("\n".join(p.stored_text for p in readable))
    pages = []
    for raw in raw_pages:
        if raw.failed:
            pages.append(_failed_page(raw))
            continue
        source: PageSource
        if repair_order or restore_spaces:
            text, source, issues = _order_page(
                raw, doc, glyph_source, repair_order=repair_order, restore_spaces=restore_spaces
            )
        else:
            text, source, issues = raw.stored_text, "text-layer", []
        if plain:
            source = "plain"
            # Text files are almost always saved in logical order: act on a
            # confident reversal, but a short file is not worth a warning.
            issues = [i for i in issues if i.code != "order.uncertain"]
        verdict: Verdict
        verdict, verdict_issues = judge(text, raw.image_count, raw.map_errors)
        issues.extend(verdict_issues)
        if verdict == "ok" and any(i.code in _CHANGED for i in issues):
            verdict = "repaired"
        if verdict == "empty":
            source = "none"
        pages.append(
            Page(number=raw.number, text=text, verdict=verdict, issues=tuple(issues), source=source)
        )
    return pages


#: Below this mean confidence (0-100) an OCR'd page gets the warning ocr.low_confidence.
#: A starting point chosen from a handful of pages (DECISIONS.md, ADR-0030).
OCR_LOW_CONFIDENCE = 80.0


def ocr_page(
    page: Page,
    *,
    text: str,
    confidence: float | None,
    provider: str,
    dpi: int | None,
    repair_order: bool = True,
) -> Page:
    """``page`` (which needed OCR) with OCR text, checked like a text layer.

    The order of the OCR text is diagnosed and repaired only if it is confidently
    reversed (some engines emit visual order); the verdict comes from the same
    rules as a text layer. The issues that made the
    page need OCR are kept, followed by ``ocr.applied``, ``ocr.low_confidence``
    if the engine was unsure, and ``ocr.suspect_numbers`` if the text has dates
    that cannot exist (the text is not changed).
    """
    detail: list[tuple[str, str | int | float]] = [("provider", provider)]
    if confidence is not None:
        detail.append(("confidence", round(confidence, 1)))
    if dpi:
        detail.append(("dpi", dpi))
    issues = list(page.issues)
    applied = Issue(
        code="ocr.applied",
        message=f"the page had no usable text layer; its text was recognized with {provider}",
        severity="info",
        detail=tuple(detail),
    )
    if not text.strip():
        issues += [
            applied,
            Issue(code="ocr.no_text", message="OCR found no text", severity="warning"),
        ]
        return Page(
            number=page.number, text="", verdict="needs_ocr", issues=tuple(issues), source="ocr"
        )
    raw = RawPage(number=page.number, stored_text=text)
    order_issues: list[Issue] = []
    if repair_order:
        text, _, order_issues = _order_page(
            raw, None, None, repair_order=True, restore_spaces=False
        )
        # OCR engines emit logical order: act only on a confident reversal, and do not
        # warn when a short page gives too little evidence either way.
        order_issues = [i for i in order_issues if i.code != "order.uncertain"]
    verdict, verdict_issues = judge(text, 0, 0)
    issues += [applied, *order_issues, *verdict_issues]
    if confidence is not None and confidence < OCR_LOW_CONFIDENCE:
        issues.append(
            Issue(
                code="ocr.low_confidence",
                message="the OCR engine was unsure of this page; check its text",
                severity="warning",
                detail=(("confidence", round(confidence, 1)), ("threshold", OCR_LOW_CONFIDENCE)),
            )
        )
    suspect = _suspect_numbers(text)
    if suspect is not None:
        issues.append(suspect)
    return Page(number=page.number, text=text, verdict=verdict, issues=tuple(issues), source="ocr")


#: At most this many impossible dates are quoted in ocr.suspect_numbers.
SUSPECT_EXAMPLES = 3


def _suspect_numbers(text: str) -> Issue | None:
    """``ocr.suspect_numbers`` if OCR text has dates that cannot exist (dhad/io/dates.py)."""
    found = find_dates(text)
    bad = [d for d in found if not is_plausible_date(d)]
    if not bad:
        return None
    return Issue(
        code="ocr.suspect_numbers",
        message=f"dates on this page that cannot exist: {len(bad)} of {len(found)} (such as "
        f"{bad[0]}); the OCR engine probably misread digits, so check every number on this page",
        severity="warning",
        detail=(
            ("implausible_dates", len(bad)),
            ("dates", len(found)),
            ("examples", "; ".join(bad[:SUSPECT_EXAMPLES])),
        ),
    )


def ocr_failed(page: Page, reason: str, *, code: str = "ocr.failed") -> Page:
    """``page`` unchanged (still needs OCR), with an issue saying why OCR did not happen."""
    issue = Issue(code=code, message=f"OCR was not applied: {reason}", severity="error")
    return Page(
        number=page.number,
        text=page.text,
        verdict=page.verdict,
        issues=(*page.issues, issue),
        source=page.source,
    )
