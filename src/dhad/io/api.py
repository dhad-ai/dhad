"""dhad.load(): PDF, plain text and Markdown in, logical-order pages with verdicts out."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from dhad.errors import InputError, ProfileError, ResourceLimitError, UnsupportedFormatError
from dhad.io.geometry import Glyph
from dhad.io.limits import DEFAULT_LIMITS, Limits
from dhad.io.pipeline import GlyphSource, RawPage, build_pages
from dhad.types import Document, Issue, Page

__all__ = ["load"]

TEXT_SUFFIXES = frozenset({".txt", ".text", ".md", ".markdown"})
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".gif"})
LANGUAGES = frozenset({"ar"})


def load(
    path: str | os.PathLike[str],
    *,
    language: str = "ar",
    limits: Limits | None = None,
    password: str | None = None,
    repair_order: bool = True,
    restore_spaces: bool = True,
    isolate: bool = True,
) -> Document:
    """Load a PDF, text or Markdown file into pages of logical-order text.

    Each page gets a verdict: ``"ok"``, ``"repaired"`` (dhad changed the text
    layer: order repaired, lost word spaces restored, or lines rebuilt from glyph
    positions), ``"needs_ocr"``, ``"mixed"`` or ``"empty"``, and issues saying
    why. Images get ``"needs_ocr"`` (OCR is not built in yet). The text is not
    normalized: apply ``dhad.normalize`` with the profile you need.

    Args:
        path: the file. Only the file name is kept in ``Document.source``.
        language: only ``"ar"`` for now.
        limits: file size, page count, characters per page and time limits
            (``dhad.Limits``; defaults documented in docs/load.md).
        password: for encrypted PDFs.
        repair_order: detect and repair reversed text layers (default True).
        restore_spaces: restore word spaces missing from PDF text layers, on
            pages in logical order (default True; docs/load.md, ADR-0026).
        isolate: read PDF pages in a separate process, so the per-page time
            limit can be enforced (default True). With False, pages are read in
            this process and the time limit is not enforced.

    Raises:
        InputError: the file cannot be read (missing, corrupt, wrong password,
            not UTF-8 text).
        UnsupportedFormatError: the file type is not supported.
        ResourceLimitError: the file is larger, or has more pages, than allowed.
        MissingExtraError: a PDF was given but ``dhad[pdf]`` is not installed.
        ProfileError: unsupported language.
    """
    if language not in LANGUAGES:
        raise ProfileError(f"unsupported language {language!r}; supported: ar")
    limits = limits or DEFAULT_LIMITS
    file = Path(path).resolve()
    if not file.is_file():
        raise InputError(f"no such file: {file.name}")
    size = file.stat().st_size
    if size > limits.max_file_bytes:
        raise ResourceLimitError(
            f"{file.name} is {size} bytes; the limit is {limits.max_file_bytes} "
            "(pass limits=dhad.Limits(max_file_bytes=...) to raise it)"
        )
    suffix = file.suffix.lower()
    with file.open("rb") as handle:
        magic = handle.read(5)
    if suffix == ".pdf" or magic == b"%PDF-":
        steps = {"repair_order": repair_order, "restore_spaces": restore_spaces}
        pages = _load_pdf(file, password, limits, isolate, steps)
    elif suffix in TEXT_SUFFIXES:
        pages = build_pages(_read_text(file), repair_order=repair_order, plain=True)
    elif suffix in IMAGE_SUFFIXES:
        return _image_document(file, language)
    else:
        raise UnsupportedFormatError(
            f"{file.name}: unsupported file type {suffix or '(none)'}; "
            "dhad reads .pdf, .txt and .md files"
        )
    return Document(pages=tuple(pages), source=file.name, language=language)


def _read_text(file: Path) -> list[RawPage]:
    try:
        text = file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError(f"{file.name} is not valid UTF-8 text: {exc.reason}") from exc
    chunks = text.replace("\r\n", "\n").replace("\r", "\n").split("\f")
    while len(chunks) > 1 and not chunks[-1].strip():
        chunks.pop()  # a trailing form feed does not start a page
    return [
        RawPage(number=n, stored_text=chunk.strip("\n")) for n, chunk in enumerate(chunks, start=1)
    ]


def _raw_from(number: int, data: dict[str, Any]) -> RawPage:
    if data.get("timed_out"):
        return RawPage(number=number, stored_text="", timed_out=True)
    if "too_large" in data:
        return RawPage(number=number, stored_text="", too_large=int(data["too_large"]))
    if "error" in data:
        return RawPage(number=number, stored_text="", error=str(data["error"]))
    return RawPage(
        number=number,
        stored_text=data["stored_text"],
        spaced_text=data.get("spaced_text", ""),
        inserted_spaces=int(data.get("inserted_spaces", 0)),
        space_threshold=float(data.get("space_threshold", 0.0)),
        image_count=int(data["image_count"]),
        map_errors=int(data["map_errors"]),
    )


def _positions(data: dict[str, Any]) -> tuple[tuple[Glyph, ...], tuple[float, ...]] | None:
    if "glyphs" not in data:
        return None
    return tuple(Glyph(*g) for g in data["glyphs"]), tuple(data["spaces"])


#: Reads one page: ``(index, with glyphs, time limit in seconds)`` -> page data.
PageRead = Callable[[int, bool, float], dict[str, Any]]


def _read_all(page_count: int, read: PageRead, limits: Limits, deadline: float) -> list[RawPage]:
    """First pass: the text layer of every page, within the document's limits."""
    raw_pages: list[RawPage] = []
    consecutive = 0
    stop = ""  # why the remaining pages are skipped
    for i in range(page_count):
        remaining = deadline - time.monotonic()
        if not stop and remaining <= 0:
            stop = f"the document took longer than max_total_s ({limits.max_total_s:g} s)"
        if stop:
            raw_pages.append(RawPage(number=i + 1, stored_text="", skipped=stop))
            continue
        data = read(i, False, min(limits.page_timeout_s, remaining))
        consecutive = consecutive + 1 if data.get("timed_out") else 0
        if consecutive >= limits.max_consecutive_timeouts:
            stop = f"{consecutive} pages in a row took longer than the page time limit"
        if data.get("restart_failed"):
            stop = f"the page reader could not be restarted: {data['restart_failed']}"
        raw_pages.append(_raw_from(i + 1, data))
    return raw_pages


def _glyph_source(read: PageRead, limits: Limits, deadline: float) -> GlyphSource:
    """Glyph positions for the second pass, within what is left of the document's time."""

    def source(number: int) -> tuple[tuple[Glyph, ...], tuple[float, ...]] | None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None  # the page keeps its text layer (issue order.uncertain)
        return _positions(read(number - 1, True, min(limits.page_timeout_s, remaining)))

    return source


def _load_pdf(
    file: Path, password: str | None, limits: Limits, isolate: bool, steps: dict[str, bool]
) -> list[Page]:
    from dhad.io.pdf import _pdfium

    _pdfium()  # raise MissingExtraError here, not in the worker
    deadline = time.monotonic() + limits.max_total_s
    if isolate:
        from dhad.io.worker import PageReader

        open_timeout = min(max(60.0, limits.page_timeout_s), limits.max_total_s)
        reader = PageReader(str(file), password, open_timeout=open_timeout)
        try:
            _check_pages(file, reader.page_count, limits)

            def read(index: int, glyphs: bool, timeout: float) -> dict[str, Any]:
                return reader.read(
                    index,
                    timeout,
                    glyphs=glyphs,
                    max_chars=limits.max_chars_per_page,
                    restart_within=deadline - time.monotonic(),
                )

            raw_pages = _read_all(reader.page_count, read, limits, deadline)
            source = _glyph_source(read, limits, deadline)
            return build_pages(raw_pages, glyph_source=source, **steps)
        finally:
            reader.close()

    from dhad.io.pdf import open_pdf, read_page

    doc = open_pdf(str(file), password)
    try:
        _check_pages(file, len(doc), limits)

        def read_local(index: int, glyphs: bool, timeout: float) -> dict[str, Any]:
            del timeout  # cannot be enforced in this process (docs/load.md)
            try:
                return read_page(
                    doc, index, with_glyphs=glyphs, max_chars=limits.max_chars_per_page
                )
            except Exception as exc:  # a bad page must not lose the others
                return {"error": f"{type(exc).__name__}: {exc}"}

        raw_pages = _read_all(len(doc), read_local, limits, deadline)
        source = _glyph_source(read_local, limits, deadline)
        return build_pages(raw_pages, glyph_source=source, **steps)
    finally:
        doc.close()


def _check_pages(file: Path, count: int, limits: Limits) -> None:
    if count > limits.max_pages:
        raise ResourceLimitError(
            f"{file.name} has {count} pages; the limit is {limits.max_pages} "
            "(pass limits=dhad.Limits(max_pages=...) to raise it)"
        )


def _image_document(file: Path, language: str) -> Document:
    issue = Issue(
        code="ocr.not_available",
        message="this is an image; it needs OCR, which dhad does not provide yet",
        severity="warning",
    )
    page = Page(number=1, text="", verdict="needs_ocr", issues=(issue,), source="none")
    return Document(pages=(page,), source=file.name, language=language)
