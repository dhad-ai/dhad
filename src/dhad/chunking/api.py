"""dhad.chunk(): split text into pieces that fit a token budget, at natural boundaries.

Boundaries, coarsest first (docs/chunking.md):

1. Markdown headings (``#`` to ``######``, at most 3 spaces of indent, outside
   fenced code blocks) always start a new section;
2. paragraphs (blank lines) and pages;
3. only for a piece over budget: sentence ends (``. ! ? ؟ ۔ …``), then
   semicolons (``؛ ;``), then commas (``، ,``), then spaces.

A delimiter is a boundary only when whitespace follows it, so numbers (``1,000``,
``3.5``), URLs and e-mail addresses are never split. Text is never cut inside a
word: a single word longer than the budget becomes a chunk of its own.
Nothing is normalized here.

Cost: chunks are grown with a galloping, then binary, search over whole units,
so the tokenizer is called a few times per chunk (about 2 log2 of the units in
it), not once per unit.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import pairwise
from typing import Any, Literal

from dhad.tokens.counters import TokenCounter, counter
from dhad.types import Chunk, Document

__all__ = ["chunk"]

# The closing "#"s and spaces are stripped in _heading(): a lazy group followed
# by [ \t#]* here would take quadratic time on a long line.
_HEADING = re.compile(r" {0,3}#{1,6}[ \t]+(\S.*)")
_FENCE = re.compile(r" {0,3}(```|~~~)")
_CLOSERS = "»\"')\\]”’"
_LEVELS = (
    # The lookbehind starts a match only at the beginning of a run of stops:
    # without it a long run with no space after it takes quadratic time.
    re.compile(rf"(?<![.!?؟۔…])[.!?؟۔…]+[{_CLOSERS}]*(?=\s)"),  # sentence ends
    re.compile(rf"[؛;][{_CLOSERS}]*(?=\s)"),  # Arabic and Latin semicolons
    re.compile(rf"[،,][{_CLOSERS}]*(?=\s)"),  # Arabic and Latin commas
)
_WORD = re.compile(r"\S+")
PAGE_SEPARATOR = "\n\n"


def _heading(line: str) -> str | None:
    """The title of an ATX heading line, without its closing sequence, or None."""
    m = _HEADING.fullmatch(line)
    if m is None:
        return None
    title: str = m.group(1)
    return title.rstrip(" \t#") or title[0]


@dataclass(frozen=True, slots=True)
class _Unit:
    segment: int  # which page (or the whole string)
    start: int
    end: int
    heading: str | None  # the title, if this unit is (part of) a heading line


def _trim(text: str, start: int, end: int) -> tuple[int, int] | None:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (start, end) if start < end else None


def _blocks(text: str) -> Iterator[tuple[int, int, str | None]]:
    """Headings and paragraphs of one segment: (start, end, heading title or None)."""
    para_start: int | None = None
    para_end = 0
    pos = 0
    in_fence = False

    def paragraph() -> Iterator[tuple[int, int, str | None]]:
        if para_start is not None and (span := _trim(text, para_start, para_end)):
            yield (*span, None)

    for line in text.splitlines(keepends=True):
        start, end = pos, pos + len(line)
        pos = end
        bare = line.rstrip("\r\n")
        if _FENCE.match(bare):
            in_fence = not in_fence
        heading = None if in_fence else _heading(bare)
        if not bare.strip() or heading:
            yield from paragraph()
            para_start = None
            if heading and (span := _trim(text, start, end)):
                yield (*span, heading)
            continue
        if para_start is None:
            para_start = start
        para_end = end
    yield from paragraph()


def _pieces(
    text: str, start: int, end: int, level: int, fits: Callable[[int, int], bool]
) -> Iterator[tuple[int, int]]:
    """Split [start, end) at the coarsest boundaries that make each piece fit."""
    if fits(start, end):
        yield start, end
        return
    if level == len(_LEVELS):
        for m in _WORD.finditer(text, start, end):  # a word over budget stays whole
            yield m.span()
        return
    cuts = [m.end() for m in _LEVELS[level].finditer(text, start, end)]
    bounds = [start, *cuts, end]
    parts = [s for a, b in pairwise(bounds) if (s := _trim(text, a, b))]
    if len(parts) <= 1:
        yield from _pieces(text, start, end, level + 1, fits)
        return
    for a, b in parts:
        yield from _pieces(text, a, b, level + 1, fits)


def _sections(units: list[_Unit]) -> Iterator[list[_Unit]]:
    """Runs of units that start at a heading (consecutive headings stay together)."""
    current: list[_Unit] = []
    for unit in units:
        if unit.heading is not None and any(u.heading is None for u in current):
            yield current
            current = []
        current.append(unit)
    if current:
        yield current


def _pack(
    units: list[_Unit], fits: Callable[[list[_Unit]], bool], tail: Callable[[list[_Unit]], int]
) -> Iterator[list[_Unit]]:
    """Group a section's units into chunks: each as large as fits, overlapping by ``tail``."""
    n = len(units)
    start, min_end = 0, 1
    while start < n:
        while start < min_end - 1 and not fits(units[start:min_end]):
            start += 1  # the overlap does not leave room for the next unit: shrink it
        end = min_end
        if fits(units[start:end]):
            bad = None
            step = 1
            while end < n:  # gallop
                probe = min(n, end + step)
                if not fits(units[start:probe]):
                    bad = probe
                    break
                end, step = probe, step * 2
            if bad is not None:  # binary search: units[start:end] fits, units[start:bad] does not
                while bad - end > 1:
                    mid = (end + bad) // 2
                    if fits(units[start:mid]):
                        end = mid
                    else:
                        bad = mid
        # else: one unit over budget (a single long word) is a chunk on its own
        group = units[start:end]
        yield group
        if end >= n:
            return
        start, min_end = end - tail(group), end + 1


def chunk(
    source: str | Document,
    *,
    tokenizer: str | os.PathLike[str] | TokenCounter | Any,
    max_tokens: int = 512,
    overlap: int = 0,
    allow_download: bool = False,
    fallback: Literal["chars"] | None = None,
) -> list[Chunk]:
    """Split text, or a loaded Document, into chunks of at most ``max_tokens`` tokens.

    Args:
        source: a string, or a ``Document`` from ``dhad.load`` (pages that need OCR
            are left out; normalize first with ``Document.normalized`` if needed).
        tokenizer: required (no default): ``"chars"``, a tiktoken encoding name, a
            ``"hf:<model id>"``, a ``tokenizer.json`` path, a tokenizer object, or
            any object with ``name`` and ``count(text)``. See ``dhad.tokens.counter``.
        max_tokens: the budget per chunk.
        overlap: at most this many tokens of whole sentences (or smaller units)
            from the end of a chunk are repeated at the start of the next one,
            within a section. Must be less than ``max_tokens``.
        allow_download: let a named tokenizer be downloaded if not cached (logged).
        fallback: ``"chars"`` to count characters if the tokenizer's library is
            missing (with a warning).

    Raises:
        ValueError: ``max_tokens`` < 1, or ``overlap`` not in ``[0, max_tokens)``.
        TokenizerError, MissingExtraError: see ``dhad.tokens.counter``.
    """
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
        raise ValueError("max_tokens must be a positive integer")
    if isinstance(overlap, bool) or not isinstance(overlap, int) or not 0 <= overlap < max_tokens:
        raise ValueError("overlap must be an integer from 0 to max_tokens - 1")
    if isinstance(source, Document):
        segments = [
            (p.number, p.text) for p in source.pages if p.text.strip() and p.verdict != "needs_ocr"
        ]
        name = source.source
    elif isinstance(source, str):
        segments, name = [(0, source)], ""
    else:
        raise TypeError(f"source must be str or Document, not {type(source).__name__}")
    count = counter(tokenizer, allow_download=allow_download, fallback=fallback)
    texts = [t for _, t in segments]

    def compose(units: list[_Unit]) -> str:
        runs: list[str] = []
        first = units[0]
        for prev, unit in pairwise(units):
            if unit.segment != prev.segment:
                runs.append(texts[prev.segment][first.start : prev.end])
                first = unit
        last = units[-1]
        runs.append(texts[last.segment][first.start : last.end])
        return PAGE_SEPARATOR.join(runs)

    def fits(units: list[_Unit]) -> bool:
        return count.count(compose(units)) <= max_tokens

    def tail(group: list[_Unit]) -> int:
        """How many units at the end of ``group`` to repeat: at most ``overlap`` tokens."""
        k = 0
        while overlap and k < len(group) - 1:  # never the whole group: always move on
            unit = group[-1 - k]
            if unit.heading is not None or count.count(compose(group[-1 - k :])) > overlap:
                break
            k += 1
        return k

    units: list[_Unit] = []
    for i, text in enumerate(texts):

        def piece_fits(a: int, b: int, text: str = text) -> bool:
            return count.count(text[a:b]) <= max_tokens

        for start, end, title in _blocks(text):
            units.extend(_Unit(i, a, b, title) for a, b in _pieces(text, start, end, 0, piece_fits))

    groups = [group for section in _sections(units) for group in _pack(section, fits, tail)]
    pages = [page for page, _ in segments]
    section_of: dict[int, str | None] = {}  # id(unit) -> title of the last heading so far
    last_title: str | None = None
    for unit in units:
        last_title = unit.heading if unit.heading is not None else last_title
        section_of[id(unit)] = last_title
    result = []
    for index, group in enumerate(groups):
        text = compose(group)
        # The heading of the chunk's first body unit: with "# A / ## B / text", B.
        body = next((u for u in group if u.heading is None), None)
        result.append(
            Chunk(
                text=text,
                index=index,
                token_count=count.count(text),
                tokenizer=count.name,
                pages=tuple(sorted({pages[u.segment] for u in group}))
                if isinstance(source, Document)
                else (),
                source=name,
                heading=section_of[id(body or group[-1])],
            )
        )
    return result
