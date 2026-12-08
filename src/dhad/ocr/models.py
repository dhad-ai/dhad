"""Tesseract language models: pinned files, a local cache, opt-in downloads.

dhad never downloads a model unless the caller passes ``allow_download=True``.
Downloads come from a pinned commit of github.com/tesseract-ocr/tessdata_best
(Apache-2.0), are checked against a pinned SHA-256 and size, logged as a
warning on the ``dhad`` logger, and written atomically to the cache folder:
``DHAD_CACHE_DIR`` if set, otherwise the platform's user cache folder.
"""

from __future__ import annotations

import hashlib
import http.client
import logging
import os
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from dhad.errors import ProviderError

__all__ = ["PINNED", "PinnedModel", "cache_dir", "tessdata_for"]

log = logging.getLogger("dhad")
_COMMIT = "9ddc24e750eec0994223a9edc3fcb434a2244f3b"


@dataclass(frozen=True, slots=True)
class PinnedModel:
    url: str
    sha256: str
    size: int


PINNED: dict[str, PinnedModel] = {
    "ara": PinnedModel(
        url=f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/{_COMMIT}/ara.traineddata",
        sha256="ab9d157d8e38ca00e7e39c7d5363a5239e053f5b0dbdb3167dde9d8124335896",
        size=12_603_724,
    ),
}


def cache_dir() -> Path:
    """Where dhad keeps downloaded models."""
    override = os.environ.get("DHAD_CACHE_DIR")
    if override:
        return Path(override)
    platform: str = sys.platform  # a plain str: every branch is reachable for type checkers
    if platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "dhad" / "Cache"
    if platform == "darwin":
        return Path.home() / "Library" / "Caches" / "dhad"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "dhad"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(language: str, model: PinnedModel, target: Path) -> None:
    log.warning(
        "downloading the Tesseract model %s from %s (allow_download=True)", language, model.url
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    # A unique file in the same folder: concurrent downloads cannot clobber each other,
    # and the final rename stays on one file system (atomic).
    handle, name = tempfile.mkstemp(prefix=target.name + ".", suffix=".partial", dir=target.parent)
    os.close(handle)
    partial = Path(name)
    digest = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(model.url, timeout=60) as response, partial.open("wb") as out:  # noqa: S310  (pinned https URL)
            while block := response.read(1 << 20):
                size += len(block)
                if size > model.size:
                    raise ProviderError(f"the {language} model is larger than expected; not used")
                digest.update(block)
                out.write(block)
        if size != model.size or digest.hexdigest() != model.sha256:
            raise ProviderError(
                f"the downloaded {language} model does not match its pinned SHA-256"
            )
        partial.replace(target)
    except (OSError, http.client.HTTPException) as exc:
        raise ProviderError(f"could not download the {language} model: {exc}") from exc
    finally:
        partial.unlink(missing_ok=True)


def tessdata_for(
    languages: tuple[str, ...], tessdata: str | os.PathLike[str] | None, allow_download: bool
) -> str:
    """A folder with ``<language>.traineddata`` for every language, as a string."""
    if tessdata is not None:
        folder = Path(tessdata)
        missing = [lang for lang in languages if not (folder / f"{lang}.traineddata").is_file()]
        if missing:
            raise ProviderError(
                f"{folder.name}: no {', '.join(m + '.traineddata' for m in missing)} in that folder"
            )
        return str(folder)
    folder = cache_dir() / "tessdata"
    for lang in languages:
        target = folder / f"{lang}.traineddata"
        model = PINNED.get(lang)
        if target.is_file() and (model is None or _sha256(target) == model.sha256):
            continue
        if model is None:
            raise ProviderError(
                f"dhad has no pinned model for {lang!r}; pass tessdata= a folder containing "
                f"{lang}.traineddata"
            )
        if not allow_download:
            state = "does not match its pinned SHA-256" if target.is_file() else "is not"
            raise ProviderError(
                f"the Tesseract model for {lang!r} {state} in the cache ({folder}); pass "
                "allow_download=True to download it (12.6 MB, SHA-256 checked), or tessdata= a "
                "folder that has it"
            )
        _download(lang, model, target)
    return str(folder)
