"""OCR with a vision model served by Ollama on the user's machine: ``dhad.ocr.nuqta()``.

dhad sends each page image to an Ollama server (by default on this machine,
http://127.0.0.1:11434) and adds no Python dependency: the request uses the
standard library, never goes through a proxy, and is logged. The model is
Nuqta-Arabic-OCR (Apache-2.0), chosen for its reading of Arabic-Indic digits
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

from dhad.errors import ProviderError, ProviderUnavailableError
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
MAX_REPLY_BYTES = 16 * 1024 * 1024  # a page of text is far smaller; caps a misbehaving server
MAX_OUTPUT_TOKENS = 4096  # stops a model that repeats itself
LOOP_REPEATS = 8  # a phrase repeated this many times in a row is a model loop, not a page

# No proxy, ever: page images go to the given URL only (not to HTTP_PROXY or the
# system proxy, which urllib would use by default, even for 127.0.0.1).
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def png_gray(pixels: bytes, width: int, height: int, bytes_per_line: int) -> bytes:
    """Encode 8-bit grayscale rows as a PNG (row padding dropped)."""
    if width <= 0 or height <= 0 or bytes_per_line < width or len(pixels) < bytes_per_line * height:
        raise ValueError(f"pixels do not hold {width} x {height} with {bytes_per_line} bytes/row")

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


def looping(text: str, repeats: int = LOOP_REPEATS, longest: int = 8) -> bool:
    """True if a phrase of 1 to ``longest`` words, with a letter in it, repeats back to back.

    Vision models sometimes fall into a loop and write one invented phrase over
    and over instead of reading the page. Rule lines and digit runs (no letters)
    do not count.
    """
    words = text.split()
    for size in range(1, longest + 1):
        for start in range(len(words) - size * repeats + 1):
            phrase = words[start : start + size]
            if not any(ch.isalpha() for word in phrase for ch in word):
                continue
            if all(
                words[start + k * size : start + (k + 1) * size] == phrase for k in range(repeats)
            ):
                return True
    return False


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
    """A vision model behind an Ollama server; :func:`nuqta` makes one for Nuqta-Arabic-OCR.

    Every page sent is logged on the ``dhad`` logger: at DEBUG level when
    ``url`` is this machine, as a WARNING otherwise.
    """

    model: str
    url: str = DEFAULT_URL
    prompt: str = NUQTA_PROMPT
    dpi: int = 150
    timeout_s: float = 600.0

    def __post_init__(self) -> None:
        if urllib.parse.urlsplit(self.url).scheme not in ("http", "https"):
            raise ValueError(f"url must start with http:// or https://, not {self.url!r}")
        if not self.timeout_s > 0:
            raise ValueError(f"timeout_s must be positive, not {self.timeout_s!r}")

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
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": MAX_OUTPUT_TOKENS},
        }
        request = urllib.request.Request(  # noqa: S310  (scheme checked in __post_init__)
            self.url.rstrip("/") + "/api/generate",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if _is_local(self.url):
            log.debug("OCR: sending a page image (%d bytes) to Ollama at %s", len(data), self.url)
        else:
            log.warning("OCR: sending a page image to %s, which is not this machine", self.url)
        try:
            with _OPENER.open(request, timeout=self.timeout_s) as response:
                raw = response.read(MAX_REPLY_BYTES + 1)
        except urllib.error.HTTPError as exc:
            detail = exc.read(300).decode("utf-8", "replace")
            if exc.code == 404:  # model not pulled: every page would fail the same way
                raise ProviderUnavailableError(
                    f"Ollama has no model {self.model!r} (run: ollama pull {self.model}): {detail}"
                ) from exc
            raise ProviderError(f"Ollama answered {exc.code}: {detail}") from exc
        except (urllib.error.URLError, OSError) as exc:  # includes timeouts
            raise ProviderUnavailableError(
                f"could not reach Ollama at {self.url}: {exc}. Is it running (ollama serve)?"
            ) from exc
        if len(raw) > MAX_REPLY_BYTES:
            raise ProviderError(f"Ollama's reply is larger than {MAX_REPLY_BYTES} bytes")
        try:
            reply = json.loads(raw.decode("utf-8"))
        except ValueError as exc:
            raise ProviderError(f"Ollama's reply is not JSON: {raw[:100]!r}") from exc
        text = reply.get("response") if isinstance(reply, dict) else None
        if not isinstance(text, str):
            raise ProviderError("Ollama's reply has no text")
        if looping(text):
            raise ProviderError(
                f"the model repeated one phrase {LOOP_REPEATS}+ times instead of reading the page"
            )
        return OcrResult(text=text.strip(), confidence=None)


def nuqta(
    size: str = "4b",
    *,
    url: str = DEFAULT_URL,
    dpi: int = 150,
    timeout_s: float = 600.0,
) -> OllamaOcr:
    """Nuqta-Arabic-OCR through Ollama; pass it as ``dhad.load(path, ocr=dhad.ocr.nuqta())``.

    Needs Ollama running and the model pulled once::

        ollama pull hf.co/SalahALHaismawi/Nuqta-Arabic-OCR-4B-GGUF:Q4_K_M

    ``size`` is "4b" (default) or "0.8b": faster, but on real scans it sometimes
    invented text (ADR-0031). Dates come out in the order shown on the page.
    PDF pages are rendered at ``dpi`` (150: an A4 page is then about 2.2
    megapixels). One request may wait ``timeout_s``.
    If the server cannot be reached or lacks the model, OCR stops for the rest
    of the document (``ocr.skipped``).
    """
    if size not in NUQTA_MODELS:
        raise ValueError(f"size must be one of {sorted(NUQTA_MODELS)}, not {size!r}")
    return OllamaOcr(model=NUQTA_MODELS[size], url=url, dpi=dpi, timeout_s=timeout_s)
