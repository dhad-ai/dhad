"""OCR with a vision model served by Ollama on the user's machine: ``dhad.ocr.nuqta()``.

dhad sends each page image to an Ollama server (by default on this machine,
http://127.0.0.1:11434) and adds no Python dependency: the request uses the
standard library. The model is Nuqta-Arabic-OCR (Apache-2.0), which read
Arabic-Indic digits far better than Tesseract on dhad's measurement pages
(DECISIONS.md, ADR-0031). The user installs Ollama and pulls the model; dhad
never downloads it.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import logging
import struct
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass
from pathlib import Path

from dhad.errors import ProviderError
from dhad.ocr.base import OcrImage, OcrResult

__all__ = ["NUQTA_MODELS", "OllamaOcr", "nuqta"]

log = logging.getLogger("dhad")

#: Nuqta-Arabic-OCR GGUF builds on Hugging Face, as Ollama names them.
NUQTA_MODELS = {
    "0.8b": "hf.co/SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF:Q4_K_M",
    "4b": "hf.co/SalahALHaismawi/Nuqta-Arabic-OCR-4B-GGUF:Q4_K_M",
}
#: The prompt from the Nuqta README.
NUQTA_PROMPT = (
    "Transcribe the Arabic text in this image exactly as written. "
    "Include only the diacritics (tashkeel) that are visible in the image."
)
DEFAULT_URL = "http://127.0.0.1:11434"


def png_gray(pixels: bytes, width: int, height: int, bytes_per_line: int) -> bytes:
    """Encode 8-bit grayscale rows as a PNG (row padding dropped)."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = b"".join(
        b"\x00" + pixels[y * bytes_per_line : y * bytes_per_line + width] for y in range(height)
    )
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)  # 8-bit grayscale
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows, 6))
        + chunk(b"IEND", b"")
    )


def _is_local(url: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@dataclass(frozen=True, slots=True, kw_only=True)
class OllamaOcr:
    """A vision model behind an Ollama server. Create it with :func:`nuqta`."""

    model: str
    url: str = DEFAULT_URL
    prompt: str = NUQTA_PROMPT
    dpi: int = 150
    timeout_s: float = 600.0

    @property
    def name(self) -> str:
        return "ollama:" + self.model

    def recognize(self, image: OcrImage) -> OcrResult:
        if image.path is not None:
            data = Path(image.path).read_bytes()
        elif image.pixels is not None:
            data = png_gray(image.pixels, image.width, image.height, image.bytes_per_line)
        else:
            raise ValueError("OcrImage has neither path nor pixels")
        body = {
            "model": self.model,
            "prompt": self.prompt,
            "images": [base64.b64encode(data).decode("ascii")],
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_ctx": 8192},
        }
        request = urllib.request.Request(  # noqa: S310  (scheme checked in nuqta())
            self.url.rstrip("/") + "/api/generate",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:  # noqa: S310
                reply = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            hint = f" (run: ollama pull {self.model})" if exc.code == 404 else ""
            raise ProviderError(f"Ollama answered {exc.code}: {detail}{hint}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError(
                f"could not reach Ollama at {self.url}: {exc}. Is it running (ollama serve)?"
            ) from exc
        text = reply.get("response") if isinstance(reply, dict) else None
        if not isinstance(text, str):
            raise ProviderError("Ollama's reply has no text")
        return OcrResult(text=text.strip(), confidence=None)


def nuqta(
    size: str = "0.8b",
    *,
    url: str = DEFAULT_URL,
    dpi: int = 150,
    timeout_s: float = 600.0,
) -> OllamaOcr:
    """Nuqta-Arabic-OCR through Ollama; pass it as ``dhad.load(path, ocr=dhad.ocr.nuqta())``.

    Needs Ollama running and the model pulled once::

        ollama pull hf.co/SalahALHaismawi/Nuqta-Arabic-OCR-0.8B-GGUF:Q4_K_M

    ``size`` is "0.8b" (about 560 MB, runs on a CPU) or "4b" (more accurate,
    about 2.9 GB). PDF pages are rendered at ``dpi`` (150 by default: an A4
    page is then about the 2.4 megapixels the model was trained on). Each
    page waits at most ``timeout_s`` for the server. Page images are sent to
    ``url``; a warning is logged if that is not this machine.
    """
    if size not in NUQTA_MODELS:
        raise ValueError(f"size must be one of {sorted(NUQTA_MODELS)}, not {size!r}")
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError(f"url must start with http:// or https://, not {url!r}")
    if not timeout_s > 0:
        raise ValueError(f"timeout_s must be positive, not {timeout_s!r}")
    provider = OllamaOcr(model=NUQTA_MODELS[size], url=url, dpi=dpi, timeout_s=timeout_s)
    if _is_local(url):
        log.info("OCR pages will be sent to Ollama on this machine (%s)", url)
    else:
        log.warning("OCR pages will be sent to %s, which is not this machine", url)
    return provider
