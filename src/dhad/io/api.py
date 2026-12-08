"""dhad.load(): PDF, plain text and Markdown in, logical-order pages with verdicts out."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dhad.errors import InputError, ProfileError, ResourceLimitError, UnsupportedFormatError
from dhad.io.geometry import Glyph
from dhad.io.limits import DEFAULT_LIMITS, Limits
from dhad.io.pipeline import RawPage, build_pages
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
    isolate: bool = True,
) -> Document:
    """Load a PDF, text or Markdown file into pages of logical-order text.

    Each page gets a verdict: ``"ok"``, ``"repaired"`` (dhad fixed the order of
    the text layer), ``"needs_ocr"``, ``"mixed"`` or ``"empty"``, and a list of
    issues saying why. Images get ``"needs_ocr"`` (OCR is not built in yet).
    The text is not normalized: apply ``dhad.normalize`` with the profile you
    need.

    Args:
        path: the file. Only the file name is kept in ``Document.source``.
        language: only ``"ar"`` for now.
        limits: file size, page count and per-page time limits
            (default: 100 MiB, 2000 pages, 30 s per page).
        password: for encrypted PDFs.
        repair_order: detect and repair reversed text layers (default True).
        isolate: read PDF pages in a separate process, so the per-page time
            limit can be enforced (default True). With False, pages are read in
            this process and the time limit is not enforced.

    Raises:
        InputError: the file cannot be read (missing, corrupt, wrong password,
            not UTF-8 text).
        UnsupportedFormatError: the file type is not supported.
        ResourceLimitError: the file is larger, or has more pages, than allowed.
        MissingExtraError: a PDF was given but ``dhad[pdf]`` is not installed.
    """
    if language not in LANGUAGES:
        raise ProfileError(f"unsupported language {language!r}; supported: ar")
    limits = limits or DEFAULT_LIMITS
    file = Path(path)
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
        raw_pages = _read_pdf(file, password, limits, isolate)
    elif suffix in TEXT_SUFFIXES:
        raw_pages = _read_text(file)
    elif suffix in IMAGE_SUFFIXES:
        return _image_document(file, language)
    else:
        raise UnsupportedFormatError(
            f"{file.name}: unsupported file type {suffix or '(none)'}; "
            "dhad reads .pdf, .txt and .md files"
        )
    pages = build_pages(raw_pages, repair_order=repair_order)
    return Document(tuple(pages), file.name, language)


def _read_text(file: Path) -> list[RawPage]:
    try:
        text = file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError(f"{file.name} is not valid UTF-8 text: {exc.reason}") from exc
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return [
        RawPage(number=n, stored_text=chunk.strip("\n"))
        for n, chunk in enumerate(text.split("\f"), start=1)
    ]


def _raw_from(number: int, data: dict[str, Any]) -> RawPage:
    if data.get("timed_out"):
        return RawPage(number=number, stored_text="", timed_out=True)
    if "error" in data:
        return RawPage(number=number, stored_text="", error=str(data["error"]))
    return RawPage(
        number=number,
        stored_text=data["stored_text"],
        glyphs=tuple(Glyph(*g) for g in data["glyphs"]),
        spaces=tuple(data["spaces"]),
        image_count=int(data["image_count"]),
        map_errors=int(data["map_errors"]),
    )


def _read_pdf(file: Path, password: str | None, limits: Limits, isolate: bool) -> list[RawPage]:
    if isolate:
        from dhad.io.pdf import _pdfium
        from dhad.io.worker import PageReader

        _pdfium()  # raise MissingExtraError here, not in the worker
        reader = PageReader(str(file), password)
        try:
            _check_pages(file, reader.page_count, limits)
            return [
                _raw_from(i + 1, reader.read(i, limits.page_timeout_s))
                for i in range(reader.page_count)
            ]
        finally:
            reader.close()
    from dhad.io.pdf import open_pdf, read_page

    doc = open_pdf(str(file), password)
    try:
        _check_pages(file, len(doc), limits)
        return [_raw_from(i + 1, read_page(doc, i)) for i in range(len(doc))]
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
        "ocr.not_available",
        "this is an image; it needs OCR, which dhad does not provide yet",
        "warning",
    )
    return Document((Page(1, "", "needs_ocr", (issue,), "none"),), file.name, language)
