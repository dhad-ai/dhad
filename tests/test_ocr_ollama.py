"""dhad.ocr.nuqta(): OCR through an Ollama server, tested against a fake local server."""

from __future__ import annotations

import base64
import json
import logging
import struct
import threading
import zlib
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

import dhad
import dhad.ocr
from dhad.errors import ProviderError
from dhad.ocr._ollama import NUQTA_MODELS, NUQTA_PROMPT, png_gray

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
    assert request["model"] == NUQTA_MODELS["0.8b"]
    assert request["prompt"] == NUQTA_PROMPT
    assert request["stream"] is False
    assert request["think"] is False
    assert request["options"]["temperature"] == 0
    assert read_png(base64.b64decode(request["images"][0]))[:2] == (3, 2)


def test_recognize_path_sends_file_bytes(ollama: FakeOllama) -> None:
    ocr = dhad.ocr.nuqta("4b", url=ollama.url + "/")
    ocr.recognize(dhad.ocr.OcrImage(path=str(FIXTURE), dpi=0))
    (request,) = ollama.requests
    assert request["path"] == "/api/generate"
    assert request["model"] == NUQTA_MODELS["4b"]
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
    with pytest.raises(ProviderError, match=r"ollama pull hf.co/SalahALHaismawi"):
        ocr.recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))


def test_reply_without_text_is_an_error(ollama: FakeOllama) -> None:
    ollama.reply = {"done": True}
    with pytest.raises(ProviderError, match="no text"):
        dhad.ocr.nuqta(url=ollama.url).recognize(dhad.ocr.OcrImage(path=str(FIXTURE)))


def test_server_not_running_fails_the_page_not_the_load() -> None:
    # A port nothing listens on: the page gets ocr.failed, load() still returns.
    probe = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = probe.server_address[1]
    probe.server_close()
    doc = dhad.load(FIXTURE, ocr=dhad.ocr.nuqta(url=f"http://127.0.0.1:{port}"))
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


def test_remote_url_logs_a_warning(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="dhad"):
        dhad.ocr.nuqta(url="http://127.0.0.1:11434")
        dhad.ocr.nuqta(url="http://gpu-box.example:11434")
    assert any(
        r.levelno == logging.INFO and "this machine" in r.getMessage() for r in caplog.records
    )
    assert any(
        r.levelno == logging.WARNING and "not this machine" in r.getMessage()
        for r in caplog.records
    )


def test_dpi_is_150_by_default() -> None:
    assert dhad.ocr.nuqta().dpi == 150
    assert dhad.ocr.nuqta().name == "ollama:" + NUQTA_MODELS["0.8b"]
