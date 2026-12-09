"""dhad.load(): files in, pages with verdicts out; limits; isolation."""

from __future__ import annotations

import sys
import time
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


@pytest.mark.parametrize("text", ["مرحبا بكم", "السعر 100 ريال", "Hello مرحبا world 2024"])
def test_short_text_file_has_no_order_warning(tmp_path: Path, text: str) -> None:
    f = tmp_path / "short.txt"
    f.write_text(text, encoding="utf-8")
    (page,) = quiet_load(f).pages
    assert page.text == text
    assert page.issues == ()


def test_text_file_page_limit(tmp_path: Path) -> None:
    f = tmp_path / "many.txt"
    f.write_text("a\fb\fc", encoding="utf-8")
    with pytest.raises(ResourceLimitError, match="3 pages; the limit is 2"):
        dhad.load(f, limits=dhad.Limits(max_pages=2))


def test_text_file_chars_per_page_limit(tmp_path: Path) -> None:
    f = tmp_path / "long.txt"
    f.write_text("short\f" + "x" * 50, encoding="utf-8")
    doc = quiet_load(f, limits=dhad.Limits(max_chars_per_page=20))
    assert doc.pages[0].text == "short"
    assert doc.pages[1].verdict == "needs_ocr"
    assert doc.pages[1].text == ""
    assert doc.pages[1].issues[0].code == "page.too_large"


def test_non_utf8_error_says_how_to_convert(tmp_path: Path) -> None:
    f = tmp_path / "cp1256.txt"
    f.write_bytes("مرحبا".encode("cp1256"))
    with pytest.raises(InputError, match="Windows-1256"):
        dhad.load(f)


def test_unsupported_type_lists_images(tmp_path: Path) -> None:
    f = tmp_path / "data.xlsx"
    f.write_bytes(b"PK")
    with pytest.raises(UnsupportedFormatError, match="images"):
        dhad.load(f)


@pytest.mark.parametrize(
    "kwargs",
    [{"max_total_s": float("nan")}, {"page_timeout_s": float("inf")}, {"max_pages": True}],
)
def test_limits_reject_nan_inf_and_bool(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="limits"):
        dhad.Limits(**kwargs)  # type: ignore[arg-type]


def test_pages_left_out_of_text_are_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    f = tmp_path / "scan.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n")
    with caplog.at_level("WARNING", logger="dhad"):
        dhad.load(f)
    (record,) = caplog.records
    assert "1 of 1 pages" in record.getMessage()
    assert "ocr=" in record.getMessage()


def test_nothing_is_logged_when_every_page_is_used(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    f = tmp_path / "a.txt"
    f.write_text(LOGICAL, encoding="utf-8")
    with caplog.at_level("DEBUG", logger="dhad"):
        quiet_load(f)
    assert caplog.records == []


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
    with pytest.raises(InputError, match="could not open PDF") as caught:
        dhad.load(f)
    assert str(caught.value).count("could not open PDF") == 1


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
        assert reader.read(0, 0.5, glyphs=False, max_chars=10) == {"timed_out": True}
        assert reader.page_count == 2  # a fresh worker answered the open request again
    finally:
        reader.close()


def test_timed_out_page_in_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf = make_pdf(tmp_path / "two.pdf", ["empty", "empty"])
    monkeypatch.setattr(PageReader, "command", (sys.executable, "-c", SLOW_WORKER))
    doc = quiet_load(pdf, limits=dhad.Limits(page_timeout_s=0.5))
    assert [p.verdict for p in doc.pages] == ["needs_ocr", "needs_ocr"]
    assert all(p.issues[0].code == "page.timeout" for p in doc.pages)


# ------------------------------------------------------------ worker robustness (review)
def fake_worker(body: list[str]) -> tuple[str, ...]:
    """A fake worker: answers the open request with 3 pages, then runs ``body`` per page."""
    lines = [
        "import json, sys, time",
        "for line in sys.stdin:",
        "    m = json.loads(line)",
        "    if 'path' in m:",
        "        print(json.dumps({'pages': 3}), flush=True)",
        "        continue",
        *("    " + b for b in body),
    ]
    return (sys.executable, "-c", "\n".join(lines))


GOOD_PAGE = (
    "print(json.dumps({'stored_text': 'ok', 'image_count': 0, 'map_errors': 0}), flush=True)"
)


def test_only_the_slow_page_is_lost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    worker = fake_worker(["if m['page'] == 0:", "    time.sleep(30)", GOOD_PAGE])
    monkeypatch.setattr(PageReader, "command", worker)
    reader = PageReader(str(tmp_path / "x.pdf"), None)
    try:
        assert reader.read(0, 0.5, glyphs=False, max_chars=10) == {"timed_out": True}
        assert reader.read(1, 30, glyphs=False, max_chars=10)["stored_text"] == "ok"
    finally:
        reader.close()


def test_a_crash_is_not_a_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(PageReader, "command", fake_worker(["sys.exit(3)"]))
    reader = PageReader(str(tmp_path / "x.pdf"), None)
    try:
        result = reader.read(0, 30, glyphs=False, max_chars=10)
        assert "timed_out" not in result
        assert "worker failed" in result["error"]
    finally:
        reader.close()


def test_garbage_output_is_an_input_error_and_no_process_leaks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    noisy = (sys.executable, "-c", "print('not json', flush=True)\nimport time\ntime.sleep(30)")
    monkeypatch.setattr(PageReader, "command", noisy)
    with pytest.raises(InputError, match="unreadable reply"):
        PageReader(str(tmp_path / "x.pdf"), None)


def test_consecutive_timeouts_skip_the_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf = make_pdf(tmp_path / "three.pdf", ["empty", "empty", "empty"])
    monkeypatch.setattr(PageReader, "command", fake_worker(["time.sleep(30)"]))
    limits = dhad.Limits(page_timeout_s=0.3, max_consecutive_timeouts=1)
    doc = quiet_load(pdf, limits=limits)
    assert [p.issues[0].code for p in doc.pages] == ["page.timeout", "page.skipped", "page.skipped"]
    assert "in a row" in doc.pages[1].issues[0].message


def test_document_time_limit_covers_slow_pages_that_alternate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reviewer finding: slow and fast pages in turn never hit the consecutive limit."""
    pdf = make_pdf(tmp_path / "three.pdf", ["empty"] * 3)  # the fake worker says 3
    worker = fake_worker(["if m['page'] % 2 == 0:", "    time.sleep(30)", GOOD_PAGE])
    monkeypatch.setattr(PageReader, "command", worker)
    limits = dhad.Limits(page_timeout_s=20, max_consecutive_timeouts=10, max_total_s=1.0)
    started = time.monotonic()
    doc = quiet_load(pdf, limits=limits)
    assert time.monotonic() - started < 10  # not 2 x 20 s, nor a 20 s worker restart
    codes = [p.issues[0].code if p.issues else "" for p in doc.pages]
    assert codes[0] == "page.timeout"
    assert codes[1:] == ["page.skipped"] * 2
    assert "max_total_s" in doc.pages[1].issues[0].message


def test_failed_restart_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf = make_pdf(tmp_path / "two.pdf", ["empty", "empty"])
    starts = tmp_path / "starts"
    once = (
        sys.executable,
        "-c",
        "import json, sys, time, pathlib\n"
        f"f = pathlib.Path({str(starts)!r})\n"
        "n = len(f.read_text()) if f.exists() else 0\n"
        "f.write_text('x' * (n + 1))\n"
        "if n: sys.exit(1)\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if 'path' in m:\n"
        "        print(json.dumps({'pages': 2}), flush=True)\n"
        "    else:\n"
        "        sys.exit(3)\n",
    )
    monkeypatch.setattr(PageReader, "command", once)
    doc = quiet_load(pdf)
    assert [p.issues[0].code for p in doc.pages] == ["page.error", "page.skipped"]
    assert "could not be restarted" in doc.pages[1].issues[0].message


def test_stray_output_in_the_worker_does_not_break_the_protocol(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reviewer finding: the real worker main() must keep library output off its replies."""
    pdf = make_pdf(tmp_path / "one.pdf", ["empty"])
    noisy_main = (
        "import os, dhad.io.pdf as p\n"
        "real = p.read_page\n"
        "def read_page(*a, **k):\n"
        "    print('noise from python')\n"
        "    os.write(1, b'noise from C\\n')\n"
        "    return real(*a, **k)\n"
        "p.read_page = read_page\n"
        "from dhad.io.worker import main\n"
        "raise SystemExit(main())\n"
    )
    monkeypatch.setattr(PageReader, "command", (sys.executable, "-c", noisy_main))
    (page,) = quiet_load(pdf).pages
    assert page.verdict == "empty"


def test_in_process_errors_lose_only_their_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import dhad.io.pdf

    pdf = make_pdf(tmp_path / "two.pdf", ["empty", "empty"])
    real = dhad.io.pdf.read_page

    def failing(doc: object, index: int, **kwargs: object) -> dict[str, object]:
        if index == 0:
            raise RuntimeError("boom")
        return real(doc, index, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(dhad.io.pdf, "read_page", failing)
    doc = quiet_load(pdf, isolate=False)
    assert doc.pages[0].issues[0].code == "page.error"
    assert "boom" in doc.pages[0].issues[0].message
    assert doc.pages[1].verdict == "empty"


def test_working_directory_code_is_never_imported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reviewer finding: with ``-m``, a json.py in the working directory ran in the worker."""
    pdf = make_pdf(tmp_path / "doc.pdf", ["empty"])
    trap = tmp_path / "cwd"
    trap.mkdir()
    marker = tmp_path / "hijacked"
    (trap / "json.py").write_text(
        f"open({str(marker)!r}, 'w').close()\nraise ImportError('trap')\n", encoding="utf-8"
    )
    monkeypatch.chdir(trap)
    assert quiet_load(pdf).pages[0].verdict == "empty"
    assert not marker.exists()


def test_too_many_characters(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "text.pdf", [["An English line", "Second line"]])
    (page,) = quiet_load(pdf, limits=dhad.Limits(max_chars_per_page=5)).pages
    assert page.verdict == "needs_ocr"
    assert page.issues[0].code == "page.too_large"


# ------------------------------------------------------------ text-file details (review)
def test_text_files_have_plain_source_and_no_trailing_page(tmp_path: Path) -> None:
    f = tmp_path / "doc.txt"
    f.write_text("one\fTwo\f", encoding="utf-8")
    doc = quiet_load(f)
    assert len(doc.pages) == 2
    assert {p.source for p in doc.pages} == {"plain"}


def test_logical_one_word_text_file_is_ok(tmp_path: Path) -> None:
    f = tmp_path / "word.txt"
    f.write_text("كلمة", encoding="utf-8")
    (page,) = quiet_load(f).pages
    assert page.verdict == "ok"
    assert page.text == "كلمة"


@pytest.mark.parametrize(
    "line", ["Über Öl und Größe.", "À été créé, ça a été dû.", "Ñandú y güiro.", "ÉTÉ", "ÓÐÍN"]
)
def test_accented_latin_text_is_not_garbled(tmp_path: Path, line: str) -> None:
    f = tmp_path / "latin.txt"
    f.write_text("\n".join([line] * 3), encoding="utf-8")
    assert quiet_load(f).pages[0].verdict == "ok"


def test_document_text_leaves_out_pages_that_need_ocr(tmp_path: Path) -> None:
    mojibake = "".join(map(chr, (0xC7, 0xE1, 0xDA, 0xD1, 0xC8, 0xED, 0xC9)))
    f = tmp_path / "two.txt"
    f.write_text("good page\f" + "\n".join([mojibake] * 3), encoding="utf-8")
    doc = quiet_load(f)
    assert doc.pages[1].verdict == "needs_ocr"
    assert doc.text == "good page"


def test_no_restart_when_no_time_is_left(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    starts = tmp_path / "starts"
    counting = fake_worker(["time.sleep(30)"])
    code = f"open({str(starts)!r}, 'a').write('x')" + chr(10) + counting[2]
    monkeypatch.setattr(PageReader, "command", (sys.executable, "-c", code))
    reader = PageReader(str(tmp_path / "x.pdf"), None)
    try:
        result = reader.read(0, 0.3, glyphs=False, max_chars=10, restart_within=0)
        assert result == {"timed_out": True}
        assert starts.read_text(encoding="utf-8") == "x"  # started once, not restarted
    finally:
        reader.close()


def test_text_passed_instead_of_a_path_gets_a_hint() -> None:
    with pytest.raises(InputError, match="normalize") as info:
        dhad.load("line one\nline two " + "x" * 5000)
    assert len(str(info.value)) < 400


def test_no_ocr_hint_for_a_text_page_that_is_too_large(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    f = tmp_path / "long.txt"
    f.write_text("short\f" + "x" * 50, encoding="utf-8")
    with caplog.at_level("WARNING", logger="dhad"):
        dhad.load(f, limits=dhad.Limits(max_chars_per_page=20))
    (record,) = caplog.records
    assert "1 of 2 pages" in record.getMessage()
    assert "ocr=" not in record.getMessage()
