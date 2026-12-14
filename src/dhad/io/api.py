"""dhad.load(): PDF, plain text and Markdown in, logical-order pages with verdicts out."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from dhad.errors import (
    InputError,
    ProfileError,
    ProviderUnavailableError,
    ResourceLimitError,
    UnsupportedFormatError,
)
from dhad.io.geometry import Glyph
from dhad.io.limits import DEFAULT_LIMITS, Limits
from dhad.io.pipeline import GlyphSource, RawPage, build_pages, ocr_failed, ocr_page
from dhad.ocr.base import OcrImage, OcrProvider
from dhad.types import Document, Issue, Page

log = logging.getLogger("dhad")
# Issues meaning a page is an image: OCR would help (unlike too_large or timeout).
_SCANNED = frozenset({"page.no_text_layer", "page.mostly_image", "ocr.not_available"})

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
    ocr: OcrProvider | None = None,
) -> Document:
    """Load a PDF, text or Markdown file into pages of logical-order text.

    Each page gets a verdict: ``"ok"``, ``"repaired"`` (dhad changed the text
    layer: order repaired, lost word spaces restored, or lines rebuilt from glyph
    positions), ``"needs_ocr"``, ``"mixed"`` or ``"empty"``, and issues saying
    why. Without ``ocr``, pages with no usable text and image files get
    ``"needs_ocr"``. The text is not normalized: apply ``dhad.normalize`` with
    the profile you need.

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
        ocr: an OCR provider, e.g. ``dhad.ocr.tesseract()``. Only pages whose
            verdict is ``"needs_ocr"`` (and image files) are recognized; their
            ``source`` becomes ``"ocr"``. Default None: no OCR.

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
    if ocr is not None:
        if not isinstance(ocr, OcrProvider):
            raise TypeError("ocr must have a name and recognize(image), e.g. dhad.ocr.tesseract()")
        _dpi(ocr)  # check it before reading anything
    limits = limits or DEFAULT_LIMITS
    # os.path.isfile never raises (a too-long name is an OSError for Path on POSIX).
    if not os.path.isfile(path):  # noqa: PTH113  (see above)
        if isinstance(path, str) and ("\n" in path or len(path) > 4096):
            raise InputError(
                "load() reads a file, and this looks like text: pass the text directly to "
                "dhad.normalize(), dhad.fix_order() or dhad.chunk()"
            )
        raise InputError(f"no such file: {Path(path).name[:200]}")
    file = Path(path).resolve()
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
        pages = _load_pdf(file, password, limits, isolate, steps, ocr)
    elif suffix in TEXT_SUFFIXES:
        raws = _read_text(file)
        _check_pages(file, len(raws), limits)
        raws = [_cap(raw, limits.max_chars_per_page) for raw in raws]
        pages = build_pages(raws, repair_order=repair_order, plain=True)
    elif suffix in IMAGE_SUFFIXES:
        pages = [_image_page(file, limits, isolate, ocr, repair_order)]
    else:
        raise UnsupportedFormatError(
            f"{file.name}: unsupported file type {suffix or '(none)'}; "
            "dhad reads PDF, UTF-8 text (.txt, .md) and images (with ocr=)"
        )
    left_out = sum(p.verdict == "needs_ocr" for p in pages)
    if left_out:
        scanned = any(
            i.code in _SCANNED for p in pages if p.verdict == "needs_ocr" for i in p.issues
        )
        hint = (
            "; pass ocr=dhad.ocr.tesseract(allow_download=True) to recognize them"
            if ocr is None and scanned
            else ""
        )
        log.warning(
            "%s: %d of %d pages need OCR and are left out of doc.text (see doc.pages)%s",
            file.name,
            left_out,
            len(pages),
            hint,
        )
    return Document(pages=tuple(pages), source=file.name, language=language)


def _read_text(file: Path) -> list[RawPage]:
    try:
        text = file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError(
            f"{file.name} is not valid UTF-8 text: {exc.reason}. If it is Arabic saved as "
            "Windows-1256 (ANSI), convert it first, e.g. "
            "Path(out).write_text(Path(src).read_text(encoding='cp1256'), encoding='utf-8')"
        ) from exc
    chunks = text.replace("\r\n", "\n").replace("\r", "\n").split("\f")
    while len(chunks) > 1 and not chunks[-1].strip():
        chunks.pop()  # a trailing form feed does not start a page
    return [
        RawPage(number=n, stored_text=chunk.strip("\n")) for n, chunk in enumerate(chunks, start=1)
    ]


def _cap(raw: RawPage, max_chars: int) -> RawPage:
    if len(raw.stored_text) <= max_chars:
        return raw
    return RawPage(number=raw.number, stored_text="", too_large=len(raw.stored_text))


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


def _positions(
    data: dict[str, Any],
) -> tuple[tuple[Glyph, ...], tuple[tuple[float, float], ...]] | None:
    if "glyphs" not in data:
        return None
    return tuple(Glyph(*g) for g in data["glyphs"]), tuple((x, y) for x, y in data["spaces"])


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

    def source(number: int) -> tuple[tuple[Glyph, ...], tuple[tuple[float, float], ...]] | None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None  # the page keeps its text layer (issue order.uncertain)
        return _positions(read(number - 1, True, min(limits.page_timeout_s, remaining)))

    return source


def _load_pdf(
    file: Path,
    password: str | None,
    limits: Limits,
    isolate: bool,
    steps: dict[str, bool],
    ocr: OcrProvider | None,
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
            pages = build_pages(raw_pages, glyph_source=source, **steps)
            if ocr is None:
                return pages

            def render(index: int, spec: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
                return reader.ocr(
                    index,
                    timeout,
                    spec=spec,
                    dpi=_dpi(ocr),
                    max_pixels=limits.max_ocr_pixels,
                    restart_within=deadline - time.monotonic(),
                )

            return _apply_ocr(pages, render, ocr, limits, deadline, steps["repair_order"])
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
        pages = build_pages(raw_pages, glyph_source=source, **steps)
        if ocr is None:
            return pages

        def render_local(index: int, spec: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
            del spec, timeout  # in this process the provider is called directly
            from dhad.io.pdf import render_page

            try:
                return render_page(doc, index, dpi=_dpi(ocr), max_pixels=limits.max_ocr_pixels)
            except Exception as exc:  # a bad page must not lose the others
                return {"error": f"{type(exc).__name__}: {exc}"}

        return _apply_ocr(
            pages, render_local, ocr, limits, deadline, steps["repair_order"], in_process=True
        )
    finally:
        doc.close()


def _check_pages(file: Path, count: int, limits: Limits) -> None:
    if count > limits.max_pages:
        raise ResourceLimitError(
            f"{file.name} has {count} pages; the limit is {limits.max_pages} "
            "(pass limits=dhad.Limits(max_pages=...) to raise it)"
        )


# Pages whose reading failed are not sent to OCR: a hostile page should not get a second try.
_UNREADABLE = frozenset({"page.timeout", "page.too_large", "page.skipped", "page.error"})

#: Renders (and, for the built-in provider, recognizes) one page:
#: ``(index, provider spec or None, time limit)`` -> worker-style reply.
PageRender = Callable[[int, "dict[str, Any] | None", float], dict[str, Any]]


def _dpi(ocr: OcrProvider) -> int:
    dpi = getattr(ocr, "dpi", 300)
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 600:
        raise ValueError(f"the OCR provider's dpi must be an integer from 72 to 600, not {dpi!r}")
    return dpi


def _spec(ocr: OcrProvider) -> dict[str, Any] | None:
    from dhad.ocr._tesseract import TesseractOcr

    return ocr.to_spec() if isinstance(ocr, TesseractOcr) else None


def _apply_ocr(
    pages: list[Page],
    render: PageRender,
    ocr: OcrProvider,
    limits: Limits,
    deadline: float,
    repair_order: bool,
    *,
    in_process: bool = False,
) -> list[Page]:
    """OCR the pages that need it (verdict needs_ocr, not failed), within the limits.

    Stops like the first reading pass: when the document's time is used up, after
    ``max_consecutive_timeouts`` OCR timeouts in a row, if the worker cannot be
    restarted, or if the provider raises ProviderUnavailableError; the remaining
    pages get ``ocr.skipped``.
    """
    spec = None if in_process else _spec(ocr)
    out = []
    consecutive = 0
    stop = ""
    for page in pages:
        if page.verdict != "needs_ocr" or any(i.code in _UNREADABLE for i in page.issues):
            out.append(page)
            continue
        remaining = deadline - time.monotonic()
        if not stop and remaining <= 0:
            stop = f"the document took longer than max_total_s ({limits.max_total_s:g} s)"
        if stop:
            out.append(ocr_failed(page, stop, code="ocr.skipped"))
            continue
        data = render(page.number - 1, spec, min(limits.page_timeout_s, remaining))
        consecutive = consecutive + 1 if data.get("timed_out") else 0
        if consecutive >= limits.max_consecutive_timeouts:
            stop = f"OCR of {consecutive} pages in a row took longer than the page time limit"
        if data.get("restart_failed"):
            stop = f"the page reader could not be restarted: {data['restart_failed']}"
        try:
            out.append(_ocr_reply(page, data, ocr, repair_order))
        except ProviderUnavailableError as exc:  # e.g. the server is down: same for every page
            out.append(ocr_failed(page, str(exc)))
            stop = f"the OCR provider is unavailable: {exc}"
    return out


def _ocr_reply(page: Page, data: dict[str, Any], ocr: OcrProvider, repair_order: bool) -> Page:
    if data.get("timed_out"):
        return ocr_failed(page, "it took longer than page_timeout_s", code="ocr.timeout")
    if "too_large" in data:
        return ocr_failed(page, "the page is too large to render for OCR", code="ocr.too_large")
    if "error" in data:
        return ocr_failed(page, str(data["error"]))
    if "ocr_text" in data:  # recognized in the worker
        text, confidence = str(data["ocr_text"]), data.get("ocr_confidence")
    else:
        import base64

        pixels = data["pixels"] if "pixels" in data else base64.b64decode(data["pixels_b64"])
        image = OcrImage(
            pixels=pixels,
            width=int(data["width"]),
            height=int(data["height"]),
            bytes_per_line=int(data["bytes_per_line"]),
            dpi=int(data["dpi"]),
        )
        try:
            result = ocr.recognize(image)
        except ProviderUnavailableError:
            raise  # _apply_ocr stops OCR for the rest of the document
        except Exception as exc:  # the provider's failure must not lose the other pages
            return ocr_failed(page, f"{type(exc).__name__}: {exc}")
        text, confidence = result.text, result.confidence
    return ocr_page(
        page,
        text=text,
        confidence=None if confidence is None else float(confidence),
        provider=ocr.name,
        dpi=int(data["dpi"]),
        repair_order=repair_order,
    )


def _image_page(
    file: Path, limits: Limits, isolate: bool, ocr: OcrProvider | None, repair_order: bool
) -> Page:
    if ocr is None:
        issue = Issue(
            code="ocr.not_available",
            message="this is an image; pass ocr=dhad.ocr.tesseract() to recognize its text",
            severity="warning",
        )
        return Page(number=1, text="", verdict="needs_ocr", issues=(issue,), source="none")
    page = Page(
        number=1,
        text="",
        verdict="needs_ocr",
        issues=(Issue(code="page.image", message="the file is an image", severity="info"),),
        source="none",
    )
    from dhad.ocr.images import image_size

    size = image_size(file)
    if size is None:
        return ocr_failed(
            page, "the image format or header could not be read", code="ocr.unsupported_image"
        )
    pixels = size[0] * size[1]
    if pixels > limits.max_ocr_pixels:
        return ocr_failed(
            page,
            f"the image declares {pixels} pixels; the limit is {limits.max_ocr_pixels}",
            code="ocr.too_large",
        )
    spec = _spec(ocr)
    if isolate and spec is not None:
        from dhad.io.worker import PageReader

        open_timeout = min(max(60.0, limits.page_timeout_s), limits.max_total_s)
        reader = PageReader(str(file), None, open_timeout=open_timeout, image=True)
        try:
            data = reader.ocr(
                0, limits.page_timeout_s, spec=spec, dpi=0, max_pixels=limits.max_ocr_pixels
            )
        finally:
            reader.close()
        return _ocr_reply(
            page, {**data, "dpi": 0} if "ocr_text" in data else data, ocr, repair_order
        )
    try:
        result = ocr.recognize(OcrImage(path=str(file), dpi=0))
    except Exception as exc:  # report, do not raise: like a page that failed
        return ocr_failed(page, f"{type(exc).__name__}: {exc}")
    return ocr_page(
        page, text=result.text, confidence=result.confidence, provider=ocr.name, dpi=None,
        repair_order=repair_order,
    )  # fmt: skip
