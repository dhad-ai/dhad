"""dhad.load(): files in, pages with verdicts out; limits; isolation."""

from __future__ import annotations

import sys
import warnings
from pathlib import Path

import pytest

import dhad
from dhad.errors import InputError, ResourceLimitError, UnsupportedFormatError
from dhad.io.worker import PageReader
from order_fixtures import to_visual_text
from pdf_fixtures import make_pdf
from test_order import HARD_PARAGRAPH

LOGICAL = HARD_PARAGRAPH.rstrip("\n")


def quiet_load(path: Path, **kwargs: object) -> dhad.Document:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return dhad.load(path, **kwargs)  # type: ignore[arg-type]


# ------------------------------------------------------------ text files
def test_text_file_pages_split_on_form_feed(tmp_path: Path) -> None:
    f = tmp_path / "doc.txt"
    f.write_text(LOGICAL + "\n\f\nAn English page.\n", encoding="utf-8")
    doc = quiet_load(f)
    assert [p.number for p in doc.pages] == [1, 2]
    assert doc.pages[0].text == LOGICAL
    assert doc.pages[0].verdict == "ok"
    assert doc.pages[1].text == "An English page."
    assert doc.source == "doc.txt"


def test_reversed_text_file_is_repaired(tmp_path: Path) -> None:
    f = tmp_path / "visual.md"
    f.write_text(to_visual_text(LOGICAL), encoding="utf-8")
    (page,) = quiet_load(f).pages
    assert page.verdict == "repaired"
    assert page.text == LOGICAL


def test_bom_and_crlf(tmp_path: Path) -> None:
    f = tmp_path / "bom.txt"
    f.write_bytes(("\ufeff" + LOGICAL.replace("\n", "\r\n")).encode("utf-8"))
    assert quiet_load(f).pages[0].text == LOGICAL


def test_non_utf8_text_is_an_input_error(tmp_path: Path) -> None:
    f = tmp_path / "cp1256.txt"
    f.write_bytes("مرحبا".encode("cp1256"))
    with pytest.raises(InputError, match="not valid UTF-8"):
        dhad.load(f)


def test_document_text_joins_pages(tmp_path: Path) -> None:
    f = tmp_path / "two.txt"
    f.write_text("a\fb", encoding="utf-8")
    assert quiet_load(f).text == "a\n\nb"


# ------------------------------------------------------------ errors and limits
def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="no such file"):
        dhad.load(tmp_path / "nope.pdf")


def test_unsupported_type(tmp_path: Path) -> None:
    f = tmp_path / "data.xlsx"
    f.write_bytes(b"PK")
    with pytest.raises(UnsupportedFormatError):
        dhad.load(f)


def test_unsupported_language(tmp_path: Path) -> None:
    f = tmp_path / "a.txt"
    f.write_text("x", encoding="utf-8")
    with pytest.raises(dhad.ProfileError, match="unsupported language"):
        dhad.load(f, language="fa")


def test_file_size_limit(tmp_path: Path) -> None:
    f = tmp_path / "big.txt"
    f.write_text("x" * 2000, encoding="utf-8")
    with pytest.raises(ResourceLimitError, match="limit is 1000"):
        dhad.load(f, limits=dhad.Limits(max_file_bytes=1000))


def test_image_needs_ocr(tmp_path: Path) -> None:
    f = tmp_path / "scan.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n")
    (page,) = dhad.load(f).pages
    assert page.verdict == "needs_ocr"
    assert page.issues[0].code == "ocr.not_available"


# ------------------------------------------------------------ PDFs
@pytest.mark.parametrize("isolate", [True, False])
def test_pdf_page_verdicts(tmp_path: Path, isolate: bool) -> None:
    pdf = make_pdf(tmp_path / "pages.pdf", ["empty", "image"])
    doc = quiet_load(pdf, isolate=isolate)
    assert [p.verdict for p in doc.pages] == ["empty", "needs_ocr"]
    assert doc.pages[1].issues[0].code == "page.no_text_layer"


@pytest.mark.parametrize("isolate", [True, False])
def test_pdf_with_text_layer(tmp_path: Path, isolate: bool) -> None:
    pdf = make_pdf(tmp_path / "text.pdf", [["An English line", "Second line"]])
    (page,) = quiet_load(pdf, isolate=isolate).pages
    assert page.verdict == "ok"
    assert "English" in page.text


def test_pdf_page_limit(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "three.pdf", ["empty", "empty", "empty"])
    with pytest.raises(ResourceLimitError, match="3 pages"):
        dhad.load(pdf, limits=dhad.Limits(max_pages=2))


def test_not_a_pdf(tmp_path: Path) -> None:
    f = tmp_path / "fake.pdf"
    f.write_bytes(b"not a pdf at all")
    with pytest.raises(InputError, match="could not open PDF"):
        dhad.load(f)


def test_wrong_extension_but_pdf_magic(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "doc.pdf", ["empty"])
    renamed = pdf.with_suffix(".bin")
    pdf.rename(renamed)
    assert quiet_load(renamed).pages[0].verdict == "empty"


# A worker that answers the "open" request, then sleeps on every page request.
SLOW_WORKER = "\n".join(
    [
        "import json, sys, time",
        "for line in sys.stdin:",
        "    m = json.loads(line)",
        "    if 'path' in m:",
        "        print(json.dumps({'pages': 2}), flush=True)",
        "    else:",
        "        time.sleep(30)",
    ]
)


def test_page_timeout_restarts_the_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(PageReader, "command", (sys.executable, "-c", SLOW_WORKER))
    reader = PageReader(str(tmp_path / "unused.pdf"), None)
    try:
        assert reader.read(0, timeout=0.5) == {"timed_out": True}
        assert reader.page_count == 2  # a fresh worker answered the open request again
    finally:
        reader.close()


def test_timed_out_page_in_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf = make_pdf(tmp_path / "two.pdf", ["empty", "empty"])
    monkeypatch.setattr(PageReader, "command", (sys.executable, "-c", SLOW_WORKER))
    doc = quiet_load(pdf, limits=dhad.Limits(page_timeout_s=0.5))
    assert [p.verdict for p in doc.pages] == ["needs_ocr", "needs_ocr"]
    assert all(p.issues[0].code == "page.timeout" for p in doc.pages)
