"""dhad.ocr.nuqta(): OCR through an Ollama server, tested against a fake local server."""

from __future__ import annotations

import base64
import json
import logging
import struct
import threading
import warnings
import zlib
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

import dhad
import dhad.ocr
from dhad.errors import ProviderError, ProviderUnavailableError
from dhad.ocr._ollama import NUQTA_MODELS, NUQTA_PROMPT, png_gray
from pdf_fixtures import make_pdf

FIXTURE = Path(__file__).parent / "data" / "ocr" / "arabic-lines.jpg"
ARABIC = "قرار رقم (٤٧)"  # qrar rqm (47) in Arabic-Indic digits


class FakeOllama:
    """Records requests; answers with ``reply`` and HTTP ``status``."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.status = 200
        self.reply: Any = {"response": "  " + ARABIC + "\n"}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers["Content-Length"])
                fake.requests.append({"path": self.path, **json.loads(self.rfile.read(length))})
                body = json.dumps(fake.reply).encode("utf-8")
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def ollama() -> Iterator[FakeOllama]:
    fake = FakeOllama()
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


def read_png(data: bytes) -> tuple[int, int, bytes]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, size = 8, b"", (0, 0)
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind, chunk = data[pos + 4 : pos + 8], data[pos + 8 : pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length : pos + 12 + length])
        assert crc == zlib.crc32(kind + chunk)
        if kind == b"IHDR":
            size = struct.unpack(">II", chunk[:8])
            assert chunk[8:10] == b"\x08\x00"  # 8-bit grayscale
        elif kind == b"IDAT":
            idat += chunk
        pos += 12 + length
    return size[0], size[1], zlib.decompress(idat)


def test_png_gray_drops_row_padding() -> None:
    pixels = bytes([1, 2, 3, 99, 4, 5, 6, 99])  # 3 x 2, one padding byte per row
    width, height, raw = read_png(png_gray(pixels, 3, 2, 4))
    assert (width, height) == (3, 2)
    assert raw == bytes([0, 1, 2, 3, 0, 4, 5, 6])  # filter byte 0, then the row


def test_recognize_pixels_sends_png_and_returns_text(ollama: FakeOllama) -> None:
    ocr = dhad.ocr.nuqta(url=ollama.url)
    image = dhad.ocr.OcrImage(pixels=bytes(range(6)), width=3, height=2, bytes_per_line=3, dpi=150)
    result = ocr.recognize(image)
    assert result.text == ARABIC  # surrounding whitespace removed
    assert result.confidence is None
    (request,) = ollama.requests
    assert request["path"] == "/api/generate"
    assert request["model"] == NUQTA_MODELS["4b"]
    assert request["prompt"] == NUQTA_PROMPT
    assert request["stream"] is False
    assert request["think"] is False
    assert request["options"]["temperature"] == 0
    assert read_png(base64.b64decode(request["images"][0]))[:2] == (3, 2)


def test_recognize_path_sends_file_bytes(ollama: FakeOllama) -> None:
    ocr = dhad.ocr.nuqta("0.8b", url=ollama.url + "/")
    ocr.recognize(dhad.ocr.OcrImage(path=str(FIXTURE), dpi=0))
    (request,) = ollama.requests
    assert request["path"] == "/api/generate"
    assert request["model"] == NUQTA_MODELS["0.8b"]
    assert base64.b64decode(request["images"][0]) == FIXTURE.read_bytes()


def test_load_image_file_with_nuqta(ollama: FakeOllama) -> None:
    doc = dhad.load(FIXTURE, ocr=dhad.ocr.nuqta(url=ollama.url))
    (page,) = doc.pages
    assert page.source == "ocr"
    assert page.text == ARABIC
    assert any(i.code == "ocr.applied" for i in page.issues)
    assert not any(i.code == "ocr.low_confidence" for i in page.issues)  # no confidence: no claim


def test_missing_model_names_the_pull_command(ollama: FakeOllama) -> None:
    ollama.status, ollama.reply = 404, {"error": "model not found"}
    ocr = dhad.ocr.nuqta(url=ollama.url)
    with pytest.raises(ProviderUnavailableError, match=r"ollama pull hf.co/SalahALHaismawi"):
        ocr.recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))


def test_reply_without_text_is_an_error(ollama: FakeOllama) -> None:
    ollama.reply = {"done": True}
    with pytest.raises(ProviderError, match="no text"):
        dhad.ocr.nuqta(url=ollama.url).recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))


def free_port() -> int:
    """A port nothing listens on."""
    probe = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = int(probe.server_address[1])
    probe.server_close()
    return port


def quiet_load(path: Path, **kwargs: Any) -> dhad.Document:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return dhad.load(path, **kwargs)


def test_server_not_running_fails_the_page_not_the_load() -> None:
    # The page gets ocr.failed, load() still returns.
    doc = dhad.load(FIXTURE, ocr=dhad.ocr.nuqta(url=f"http://127.0.0.1:{free_port()}"))
    (page,) = doc.pages
    assert page.verdict == "needs_ocr"
    failed = [i for i in page.issues if i.code == "ocr.failed"]
    assert failed
    assert "could not reach Ollama" in failed[0].message


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"size": "7b"}, "size must be one of"),
        ({"url": "file:///etc/passwd"}, "url must start with http"),
        ({"timeout_s": 0}, "timeout_s must be positive"),
    ],
)
def test_bad_arguments(kwargs: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        dhad.ocr.nuqta(**kwargs)
    if "size" not in kwargs:  # OllamaOcr checks the same, also when built directly
        with pytest.raises(ValueError, match=match):
            dhad.ocr.OllamaOcr(model="m", **kwargs)


def test_local_request_is_logged_at_debug(
    ollama: FakeOllama, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="dhad"):
        dhad.ocr.nuqta(url=ollama.url).recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))
    (record,) = [r for r in caplog.records if "Ollama at" in r.getMessage()]
    assert record.levelno == logging.DEBUG


def test_remote_request_logs_a_warning_when_sent(caplog: pytest.LogCaptureFixture) -> None:
    ocr = dhad.ocr.OllamaOcr(model="m", url="http://192.0.2.1:9", timeout_s=0.2)  # TEST-NET
    with caplog.at_level(logging.INFO, logger="dhad"):
        assert not caplog.records  # building it sends nothing, logs nothing
        with pytest.raises(ProviderUnavailableError):
            ocr.recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))
    assert any(
        r.levelno == logging.WARNING and "not this machine" in r.getMessage()
        for r in caplog.records
    )


def test_proxy_settings_are_ignored(ollama: FakeOllama, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
        monkeypatch.setenv(name, "http://192.0.2.1:9")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    result = dhad.ocr.nuqta(url=ollama.url, timeout_s=5).recognize(
        dhad.ocr.OcrImage(path=str(FIXTURE))
    )
    assert result.text == ARABIC
    assert len(ollama.requests) == 1


def test_scanned_pdf_pages_are_sent_as_png(ollama: FakeOllama, tmp_path: Path) -> None:
    pytest.importorskip("pypdfium2")
    pdf = make_pdf(tmp_path / "scan.pdf", ["image", ["A text page"]])
    doc = quiet_load(pdf, ocr=dhad.ocr.nuqta(url=ollama.url))
    assert doc.pages[0].source == "ocr"
    assert doc.pages[0].text == ARABIC
    assert doc.pages[1].source != "ocr"  # a page with a text layer is not sent
    (request,) = ollama.requests
    width, height, raw = read_png(base64.b64decode(request["images"][0]))
    assert width > 100 and height > 100
    assert len(raw) == height * (width + 1)  # every row complete, padding dropped
    assert raw[:: width + 1] == bytes(height)  # filter byte 0 on every row


def test_server_down_stops_ocr_for_the_rest_of_the_document(tmp_path: Path) -> None:
    pytest.importorskip("pypdfium2")
    pdf = make_pdf(tmp_path / "scan.pdf", ["image", "image", "image"])
    doc = quiet_load(pdf, ocr=dhad.ocr.nuqta(url=f"http://127.0.0.1:{free_port()}"))
    codes = [[i.code for i in p.issues if i.code.startswith("ocr.")] for p in doc.pages]
    assert codes == [["ocr.failed"], ["ocr.skipped"], ["ocr.skipped"]]
    assert all(p.verdict == "needs_ocr" for p in doc.pages)


def test_server_error_fails_that_page_only(ollama: FakeOllama) -> None:
    ollama.status, ollama.reply = 500, {"error": "boom"}
    with pytest.raises(ProviderError, match="500") as info:
        dhad.ocr.nuqta(url=ollama.url).recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))
    assert not isinstance(info.value, ProviderUnavailableError)


def test_png_gray_rejects_short_pixels() -> None:
    with pytest.raises(ValueError, match="do not hold"):
        png_gray(bytes(5), 3, 2, 3)


def test_dpi_is_150_by_default() -> None:
    assert dhad.ocr.nuqta().dpi == 150
    assert dhad.ocr.nuqta().name == "ollama:" + NUQTA_MODELS["4b"]


def test_a_looping_reply_fails_the_page(ollama: FakeOllama) -> None:
    # A real 0.8B reply on a scanned page: one invented name pair, over and over.
    loop = " ".join(["\u0623\u0628\u0648 \u0627\u0644\u062d\u0633\u064a\u0646\u064a"] * 12)
    ollama.reply = {"response": "\u0628\u0633\u0645 \u0627\u0644\u0644\u0647 " + loop}
    with pytest.raises(ProviderError, match="repeated"):
        dhad.ocr.nuqta(url=ollama.url).recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))


@pytest.mark.parametrize(
    "text",
    [
        "\u0627\u0644\u0645\u0627\u062f\u0629 \u0627\u0644\u0623\u0648\u0644\u0649 "
        * 3,  # a few repeats are normal
        "- - - - - - - - - - - - - - - -",  # a rule line: no letters
        "\u0661 \u0662 \u0663 \u0664 \u0665 \u0666 \u0667 \u0668 \u0669",
    ],
)
def test_normal_replies_are_kept(ollama: FakeOllama, text: str) -> None:
    ollama.reply = {"response": text}
    result = dhad.ocr.nuqta(url=ollama.url).recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))
    assert result.text == text.strip()
