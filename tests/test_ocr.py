"""OCR: image headers, model handling, the OCR page pipeline, load(ocr=...)."""

from __future__ import annotations

import hashlib
import io
import logging
import os
import socket
import struct
import sys
import warnings
from pathlib import Path
from typing import Any

import pytest

import dhad
from dhad.errors import MissingExtraError, ProviderError
from dhad.io.pipeline import ocr_failed, ocr_page
from dhad.ocr import OcrImage, OcrResult
from dhad.ocr import models as ocr_models
from dhad.ocr.images import image_size
from dhad.types import Page
from order_fixtures import to_visual_text
from pdf_fixtures import make_pdf

DATA = Path(__file__).resolve().parent / "data" / "ocr"
FIXTURE = DATA / "arabic-lines.jpg"
TRUTH = (DATA / "arabic-lines.txt").read_text(encoding="utf-8").strip()


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("dhad tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def quiet_load(path: Path, **kwargs: Any) -> dhad.Document:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return dhad.load(path, **kwargs)


class FakeOcr:
    """Records what it was given; returns fixed text."""

    name = "fake"

    def __init__(self, text: str = "نص من التعرف الضوئي على الحروف.", fail: bool = False) -> None:
        self.text, self.fail = text, fail
        self.images: list[OcrImage] = []

    def recognize(self, image: OcrImage) -> OcrResult:
        self.images.append(image)
        if self.fail:
            raise RuntimeError("engine exploded")
        return OcrResult(text=self.text, confidence=91.0)


# ------------------------------------------------------------ image headers
def test_size_of_the_jpeg_fixture() -> None:
    assert image_size(FIXTURE) == (1205, 452)


def _png(width: int, height: int) -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n"
        + b"\x00\x00\x00\x0dIHDR"
        + struct.pack(">II", width, height)
        + bytes(5)
    )


def _tiff(order: str, width: int, height: int) -> bytes:
    magic = b"II*\x00" if order == "<" else b"MM\x00*"
    entries = [(256, 4, 1, width), (257, 3, 1, height)]
    ifd = struct.pack(order + "H", len(entries))
    for tag, kind, count, value in entries:
        packed = (
            struct.pack(order + "I", value) if kind == 4 else struct.pack(order + "HH", value, 0)
        )
        ifd += struct.pack(order + "HHI", tag, kind, count) + packed
    return magic + struct.pack(order + "I", 8) + ifd


@pytest.mark.parametrize(
    ("data", "size"),
    [
        (_png(640, 480), (640, 480)),
        (b"GIF89a" + struct.pack("<HH", 32, 16) + bytes(4), None),  # GIF: never measured
        (b"BM" + bytes(16) + struct.pack("<ii", 100, -50) + bytes(4), (100, 50)),
        (_tiff("<", 1000, 800), (1000, 800)),
        (_tiff(">", 1000, 800), (1000, 800)),
        (
            b"RIFF"
            + bytes(4)
            + b"WEBPVP8X"
            + bytes(8)
            + (99).to_bytes(3, "little")
            + (49).to_bytes(3, "little"),
            (100, 50),
        ),
        (b"not an image at all", None),
        (_png(640, 480)[:20], None),
        (b"\xff\xd8\xff\xe0\x00\x01", None),
    ],
)
def test_image_headers(tmp_path: Path, data: bytes, size: tuple[int, int] | None) -> None:
    f = tmp_path / "x.img"
    f.write_bytes(data)
    assert image_size(f) == size


# ------------------------------------------------------------ models
class FakeResponse(io.BytesIO):
    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def _pin(monkeypatch: pytest.MonkeyPatch, payload: bytes, *, sha: str | None = None) -> None:
    model = ocr_models.PinnedModel(
        url="https://example.invalid/ara.traineddata",
        sha256=sha or hashlib.sha256(payload).hexdigest(),
        size=len(payload),
    )
    monkeypatch.setitem(ocr_models.PINNED, "ara", model)


def test_missing_model_is_not_downloaded_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DHAD_CACHE_DIR", str(tmp_path))
    with pytest.raises(ProviderError, match="allow_download=True"):
        ocr_models.tessdata_for(("ara",), None, allow_download=False)


def test_download_is_verified_logged_and_cached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    payload = b"model bytes"
    _pin(monkeypatch, payload)
    monkeypatch.setenv("DHAD_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout: FakeResponse(payload))
    with caplog.at_level(logging.WARNING, logger="dhad"):
        folder = ocr_models.tessdata_for(("ara",), None, allow_download=True)
    assert (Path(folder) / "ara.traineddata").read_bytes() == payload
    assert any("downloading" in r.getMessage() for r in caplog.records)
    # cached now: no download needed, even without permission
    assert ocr_models.tessdata_for(("ara",), None, allow_download=False) == folder


@pytest.mark.parametrize("bad", ["hash", "size"])
def test_a_wrong_download_is_rejected_and_not_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: str
) -> None:
    payload = b"model bytes"
    if bad == "hash":
        _pin(monkeypatch, payload, sha="0" * 64)
        served = payload
    else:
        _pin(monkeypatch, payload)
        served = payload + b"and more"
    monkeypatch.setenv("DHAD_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout: FakeResponse(served))
    with pytest.raises(ProviderError):
        ocr_models.tessdata_for(("ara",), None, allow_download=True)
    assert not any((tmp_path / "tessdata").glob("*"))


def test_languages_without_a_pinned_model_need_a_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DHAD_CACHE_DIR", str(tmp_path))
    with pytest.raises(ProviderError, match="tessdata="):
        ocr_models.tessdata_for(("fas",), None, allow_download=True)


def test_a_given_folder_must_have_the_models(tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match=r"ara.traineddata"):
        ocr_models.tessdata_for(("ara",), tmp_path, allow_download=False)
    (tmp_path / "ara.traineddata").write_bytes(b"x")
    assert ocr_models.tessdata_for(("ara",), tmp_path, allow_download=False) == str(tmp_path)


def test_tesseract_needs_the_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "tesserocr", None)
    with pytest.raises(MissingExtraError, match=r"dhad\[ocr\]"):
        dhad.ocr.tesseract()


@pytest.mark.parametrize("kwargs", [{"languages": "ara"}, {"languages": []}, {"dpi": 1000}])
def test_tesseract_arguments_are_checked(kwargs: dict[str, Any]) -> None:
    pytest.importorskip("tesserocr")
    with pytest.raises(ValueError):
        dhad.ocr.tesseract(**kwargs)


# ------------------------------------------------------------ OCR pages
def needs_ocr_page() -> Page:
    issue = dhad.Issue(code="text.none", message="no text layer", severity="error")
    return Page(number=3, text="", verdict="needs_ocr", issues=(issue,), source="none")


def test_ocr_text_becomes_an_ocr_page() -> None:
    page = ocr_page(
        needs_ocr_page(), text="ذهب الطالب إلى المكتبة.", confidence=88.0, provider="fake", dpi=300
    )
    assert (page.verdict, page.source, page.number) == ("ok", "ocr", 3)
    codes = [i.code for i in page.issues]
    assert codes[:2] == ["text.none", "ocr.applied"]
    assert page.issues[1].details == {"provider": "fake", "confidence": 88.0, "dpi": 300}


def test_empty_ocr_text_still_needs_ocr() -> None:
    page = ocr_page(needs_ocr_page(), text=" \n", confidence=10.0, provider="fake", dpi=300)
    assert page.verdict == "needs_ocr"
    assert "ocr.no_text" in {i.code for i in page.issues}


def test_low_confidence_is_flagged() -> None:
    page = ocr_page(needs_ocr_page(), text="نص.", confidence=30.0, provider="fake", dpi=300)
    assert "ocr.low_confidence" in {i.code for i in page.issues}


def test_reversed_ocr_output_is_repaired() -> None:
    from test_order import HARD_PARAGRAPH

    logical = HARD_PARAGRAPH.rstrip("\n")
    page = ocr_page(
        needs_ocr_page(), text=to_visual_text(logical), confidence=90.0, provider="fake", dpi=300
    )
    assert page.text == logical
    assert "order.repaired" in {i.code for i in page.issues}


def test_failed_ocr_keeps_the_page_and_says_why() -> None:
    page = ocr_failed(needs_ocr_page(), "boom")
    assert page.verdict == "needs_ocr"
    assert page.issues[-1].code == "ocr.failed"


# ------------------------------------------------------------ load(ocr=...)
@pytest.mark.parametrize("isolate", [True, False])
def test_only_pages_that_need_ocr_are_recognized(tmp_path: Path, isolate: bool) -> None:
    pdf = make_pdf(tmp_path / "mixed.pdf", [["An English text page"], "image", "empty"])
    fake = FakeOcr()
    doc = quiet_load(pdf, ocr=fake, isolate=isolate)
    assert [p.source for p in doc.pages] == ["text-layer", "ocr", "none"]
    assert doc.pages[1].text == fake.text
    assert len(fake.images) == 1
    image = fake.images[0]
    assert image.pixels is not None and image.width > 0 and image.dpi == 300
    assert len(image.pixels) >= image.bytes_per_line * image.height


def test_a_failing_provider_loses_only_its_page(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "two.pdf", ["image", ["Text page"]])
    doc = quiet_load(pdf, ocr=FakeOcr(fail=True))
    assert doc.pages[0].verdict == "needs_ocr"
    assert doc.pages[0].issues[-1].code == "ocr.failed"
    assert "engine exploded" in doc.pages[0].issues[-1].message
    assert doc.pages[1].verdict == "ok"


def test_image_files_are_passed_by_path(tmp_path: Path) -> None:
    fake = FakeOcr()
    (page,) = quiet_load(FIXTURE, ocr=fake).pages
    assert page.source == "ocr" and page.text == fake.text
    assert fake.images[0].path is not None and Path(fake.images[0].path).name == FIXTURE.name


def test_images_without_ocr_say_how_to_get_it() -> None:
    (page,) = quiet_load(FIXTURE).pages
    assert page.verdict == "needs_ocr"
    assert "dhad.ocr.tesseract" in page.issues[0].message


def test_an_image_declaring_too_many_pixels_is_not_read(tmp_path: Path) -> None:
    bomb = tmp_path / "bomb.png"
    bomb.write_bytes(_png(100_000, 100_000))
    fake = FakeOcr()
    (page,) = quiet_load(bomb, ocr=fake).pages
    assert page.issues[-1].code == "ocr.too_large"
    assert fake.images == []


def test_an_unreadable_image_header_is_not_read(tmp_path: Path) -> None:
    junk = tmp_path / "junk.png"
    junk.write_bytes(b"definitely not a png")
    fake = FakeOcr()
    (page,) = quiet_load(junk, ocr=fake).pages
    assert page.issues[-1].code == "ocr.unsupported_image"
    assert fake.images == []


def test_large_pages_are_rendered_at_a_lower_resolution(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "one.pdf", ["image"])
    fake = FakeOcr()
    quiet_load(pdf, ocr=fake, limits=dhad.Limits(max_ocr_pixels=1_000_000))
    image = fake.images[0]
    assert image.width * image.height <= 1_000_000
    assert 72 <= image.dpi < 300


# ------------------------------------------------------------ real Tesseract (if the model is here)
def _tessdata() -> str | None:
    folder = os.environ.get("DHAD_TESSDATA")
    if folder and (Path(folder) / "ara.traineddata").is_file():
        return folder
    cached = ocr_models.cache_dir() / "tessdata" / "ara.traineddata"
    return str(cached.parent) if cached.is_file() else None


def _cer(reference: str, hypothesis: str) -> float:
    a, b = " ".join(reference.split()), " ".join(hypothesis.split())
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1] / len(a)


def _jpeg_pdf(path: Path) -> Path:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument.new()
    page = doc.new_page(595, 842)
    image = pdfium.PdfImage.new(doc)
    image.load_jpeg(str(FIXTURE))
    width, height = 1205 * 72 / 300, 452 * 72 / 300
    image.set_matrix(pdfium.PdfMatrix().scale(width, height).translate(60, 842 - 60 - height))
    page.insert_obj(image)
    page.gen_content()
    doc.save(str(path))
    return path


@pytest.mark.skipif(
    _tessdata() is None and not os.environ.get("DHAD_REQUIRE_OCR"),
    reason="Arabic Tesseract model not available (set DHAD_TESSDATA)",
)
@pytest.mark.parametrize("kind", ["image", "pdf"])
def test_real_tesseract_reads_the_fixture(tmp_path: Path, kind: str) -> None:
    if os.environ.get("DHAD_REQUIRE_OCR"):
        import tesserocr  # noqa: F401  (must import: a failure fails the CI job, not skips it)
    else:
        pytest.importorskip("tesserocr")
    assert _tessdata() is not None, "DHAD_REQUIRE_OCR is set but the model is missing"
    ocr = dhad.ocr.tesseract(tessdata=_tessdata())
    source = FIXTURE if kind == "image" else _jpeg_pdf(tmp_path / "scan.pdf")
    (page,) = quiet_load(source, ocr=ocr).pages
    assert page.source == "ocr"
    assert _cer(TRUTH, page.text) < 0.1, page.text
    assert {i.code for i in page.issues} <= {"page.image", "page.no_text_layer", "ocr.applied"}


class FakeTessApi:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def SetImageFile(self, path: str) -> None:
        self.calls.append(("file", path))

    def SetImageBytes(self, *args: Any) -> None:
        self.calls.append(("bytes", args[1:]))

    def SetSourceResolution(self, dpi: int) -> None:
        self.calls.append(("dpi", dpi))

    def GetUTF8Text(self) -> str:
        return "نص\n"

    def MeanTextConf(self) -> int:
        return 77


def test_tesseract_provider_passes_files_and_pixels(monkeypatch: pytest.MonkeyPatch) -> None:
    import threading

    from dhad.ocr import _tesseract as tess

    api = FakeTessApi()
    monkeypatch.setitem(tess._APIS, ("folder", "ara"), (api, threading.Lock()))
    provider = tess.TesseractOcr(languages=("ara",), tessdata="folder")
    assert provider.name == "tesseract:ara"
    assert provider.recognize(OcrImage(path="page.png", dpi=0)) == OcrResult(
        text="نص", confidence=77.0
    )
    assert api.calls == [("file", "page.png")]  # dpi 0: the file's own resolution
    api.calls.clear()
    provider.recognize(OcrImage(pixels=b"\xff" * 12, width=3, height=4, dpi=150))
    assert api.calls == [("bytes", (3, 4, 1, 3)), ("dpi", 150)]
    with pytest.raises(ProviderError):
        provider.recognize(OcrImage())
    assert tess.TesseractOcr.from_spec(provider.to_spec()) == provider


# ------------------------------------------------------------ review regressions
def _lying_gif(screen: int, frame: int) -> bytes:
    """A GIF whose header says screen x screen but whose one frame is frame x frame."""
    header = b"GIF89a" + struct.pack("<HHBBB", screen, screen, 0, 0, 0)
    descriptor = b"," + struct.pack("<HHHHB", 0, 0, frame, frame, 0)
    return header + descriptor + bytes([2, 2, 0x4C, 0x01, 0]) + b";"


def test_a_gif_is_never_sent_to_ocr(tmp_path: Path) -> None:
    """Review blocker: a GIF's header does not bound its frames' size."""
    gif = tmp_path / "small.gif"
    gif.write_bytes(_lying_gif(10, 30_000))
    fake = FakeOcr()
    (page,) = quiet_load(gif, ocr=fake).pages
    assert page.issues[-1].code == "ocr.unsupported_image"
    assert fake.images == []


def test_animated_webp_is_not_measured(tmp_path: Path) -> None:
    animated = b"RIFF" + bytes(4) + b"WEBPVP8X" + bytes(4) + bytes([0x02]) + bytes(3) + bytes(6)
    f = tmp_path / "a.webp"
    f.write_bytes(animated)
    assert image_size(f) is None


def test_ocr_stops_after_consecutive_timeouts() -> None:
    from dhad.io.api import _apply_ocr

    pages = [needs_ocr_page() for _ in range(5)]
    calls: list[int] = []

    def render(index: int, spec: object, timeout: float) -> dict[str, Any]:
        calls.append(index)
        return {"timed_out": True}

    limits = dhad.Limits(max_consecutive_timeouts=2)
    out = _apply_ocr(pages, render, FakeOcr(), limits, deadline=float("inf"), repair_order=True)
    assert len(calls) == 2
    assert [p.issues[-1].code for p in out] == ["ocr.timeout"] * 2 + ["ocr.skipped"] * 3


def test_ocr_stops_when_the_worker_cannot_restart() -> None:
    from dhad.io.api import _apply_ocr

    def render(index: int, spec: object, timeout: float) -> dict[str, Any]:
        return {"error": "worker failed: crashed", "restart_failed": "no python"}

    out = _apply_ocr(
        [needs_ocr_page(), needs_ocr_page()], render, FakeOcr(), dhad.Limits(), float("inf"), True
    )
    assert [p.issues[-1].code for p in out] == ["ocr.failed", "ocr.skipped"]


@pytest.mark.parametrize("dpi", [0, -5, 10_000, "300"])
def test_a_provider_dpi_is_checked_before_loading(dpi: object) -> None:
    fake = FakeOcr()
    fake.dpi = dpi  # type: ignore[attr-defined]
    with pytest.raises(ValueError, match="dpi"):
        dhad.load(FIXTURE, ocr=fake)


def test_ocr_must_be_a_provider() -> None:
    with pytest.raises(TypeError, match="recognize"):
        dhad.load(FIXTURE, ocr="tesseract")  # type: ignore[arg-type]


def test_ocr_output_with_bidi_isolates_is_kept() -> None:
    from test_order import HARD_PARAGRAPH

    visual = to_visual_text(HARD_PARAGRAPH.rstrip("\n")).split("\n")
    visual[0] = "\u2067" + visual[0] + "\u2069"
    text = "\n".join(visual)
    page = ocr_page(needs_ocr_page(), text=text, confidence=90.0, provider="fake", dpi=300)
    assert page.text == text
    assert "order.bidi_controls" in {i.code for i in page.issues}
