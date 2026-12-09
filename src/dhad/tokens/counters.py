"""Token counters: what ``chunk()`` and ``tokens.report()`` measure text with.

A counter is any object with a ``name`` and a ``count(text) -> int`` method
(:class:`TokenCounter`). ``counter()`` turns what the user passes into one:

* ``"chars"``: code points; always available, no extra needed;
* a tiktoken encoding name (``"o200k_base"``, ``"cl100k_base"``, ...), or
  ``"tiktoken:<name>"``;
* ``"hf:<model id>"`` or ``"hf:<model id>@<revision>"``: the model's
  ``tokenizer.json`` from the Hugging Face Hub;
* a path to a ``tokenizer.json`` file;
* a ``tiktoken.Encoding`` or ``tokenizers.Tokenizer`` object;
* any object that already is a ``TokenCounter``.

Offline by default (ADR-0027): named tokenizers are read from the local cache
only. With ``allow_download=True`` they may be downloaded, and every download is
logged as a warning on the ``dhad`` logger.
"""

from __future__ import annotations

import logging
import os
import threading
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from dhad.errors import FallbackTokenizerWarning, MissingExtraError, TokenizerError

__all__ = ["TokenCounter", "counter"]

log = logging.getLogger("dhad")
_TIKTOKEN_LOCK = threading.Lock()


@runtime_checkable
class TokenCounter(Protocol):
    """Counts tokens in text. ``name`` is recorded in chunks, reports and manifests."""

    @property
    def name(self) -> str: ...

    def count(self, text: str) -> int: ...


@dataclass(frozen=True, slots=True)
class CharCounter:
    """Counts code points. A rough stand-in for tokens; never downloads anything."""

    name: str = "chars"

    def count(self, text: str) -> int:
        return len(text)


@dataclass(frozen=True, slots=True)
class _TiktokenCounter:
    name: str
    encoding: Any

    def count(self, text: str) -> int:
        # encode_ordinary: text that looks like a special token is counted as text.
        return len(self.encoding.encode_ordinary(text))


@dataclass(frozen=True, slots=True)
class _HuggingFaceCounter:
    name: str
    tokenizer: Any

    def count(self, text: str) -> int:
        return len(self.tokenizer.encode(text, add_special_tokens=False).ids)


def _for_counting(tok: Any) -> Any:
    """``tok`` without truncation or padding, which would change counts.

    A copy is made if needed, so the caller's tokenizer is left as it was.
    """
    if getattr(tok, "truncation", None) is None and getattr(tok, "padding", None) is None:
        return tok
    copy = type(tok).from_str(tok.to_str())
    copy.no_truncation()
    copy.no_padding()
    return copy


def _missing(library: str) -> MissingExtraError:
    return MissingExtraError(
        f'{library} is needed for this tokenizer: pip install "dhad[tokens]" '
        '(or use tokenizer="chars")'
    )


class _DownloadRefusedError(Exception):
    pass


def _tiktoken(name: str, allow_download: bool) -> TokenCounter:
    try:
        import tiktoken
        import tiktoken.load
    except ImportError as exc:
        raise _missing("tiktoken") from exc
    if name not in tiktoken.list_encoding_names():
        raise TokenizerError(
            f"unknown tokenizer {name!r}; use 'chars', a tiktoken encoding "
            f"({', '.join(sorted(tiktoken.list_encoding_names()))}), 'hf:<model id>', "
            "a tokenizer.json path or a TokenCounter"
        )
    # tiktoken downloads an encoding file only when it is not in its cache, through
    # tiktoken.load.read_file (read in 0.14.0). Replace that function while loading.
    # The replacement acts only in this thread and only on URLs: another thread
    # loading tiktoken at the same moment, or a plugin's local file, is unaffected.
    original = tiktoken.load.read_file
    owner = threading.get_ident()

    def guarded(blobpath: str) -> bytes:
        if threading.get_ident() == owner and "://" in blobpath:
            if not allow_download:
                raise _DownloadRefusedError(blobpath)
            log.warning("downloading tokenizer file %s (allow_download=True)", blobpath)
        data: bytes = original(blobpath)
        return data

    with _TIKTOKEN_LOCK:
        tiktoken.load.read_file = guarded
        try:
            encoding = tiktoken.get_encoding(name)
        except _DownloadRefusedError:
            raise TokenizerError(
                f"the tokenizer {name!r} is not in the local cache; pass allow_download=True "
                "to download it (or set TIKTOKEN_CACHE_DIR to a folder that has it)"
            ) from None
        except Exception as exc:
            raise TokenizerError(f"could not load the tokenizer {name!r}: {exc}") from exc
        finally:
            tiktoken.load.read_file = original
    return _TiktokenCounter(name, encoding)


def _hugging_face_file(path: Path, name: str) -> TokenCounter:
    try:
        from tokenizers import Tokenizer
    except ImportError as exc:
        raise _missing("tokenizers") from exc
    try:
        return _HuggingFaceCounter(name, _for_counting(Tokenizer.from_file(str(path))))
    except Exception as exc:
        raise TokenizerError(f"could not read the tokenizer file {path.name}: {exc}") from exc


def _hugging_face_hub(spec: str, allow_download: bool) -> TokenCounter:
    repo, _, revision = spec.partition("@")
    try:
        from huggingface_hub import hf_hub_download
        from huggingface_hub.errors import LocalEntryNotFoundError
    except ImportError as exc:
        raise _missing("huggingface-hub") from exc
    name = f"hf:{spec}"
    try:
        path = hf_hub_download(
            repo, "tokenizer.json", revision=revision or None, local_files_only=True
        )
    except LocalEntryNotFoundError:
        if not allow_download:
            raise TokenizerError(
                f"the tokenizer {name!r} is not in the local Hugging Face cache; pass "
                "allow_download=True to download it"
            ) from None
        log.warning("downloading tokenizer.json of %s from the Hugging Face Hub", spec)
        try:
            path = hf_hub_download(repo, "tokenizer.json", revision=revision or None)
        except Exception as exc:
            raise TokenizerError(f"could not download the tokenizer {name!r}: {exc}") from exc
    except Exception as exc:
        raise TokenizerError(f"could not load the tokenizer {name!r}: {exc}") from exc
    return _hugging_face_file(Path(str(path)), name)


def _wrap_object(obj: Any) -> TokenCounter | None:
    module = type(obj).__module__ or ""
    if module.startswith("tiktoken") and hasattr(obj, "encode_ordinary"):
        return _TiktokenCounter(str(obj.name), obj)
    if module.startswith("tokenizers") and hasattr(obj, "encode"):
        return _HuggingFaceCounter("huggingface-tokenizer", _for_counting(obj))
    if isinstance(obj, TokenCounter):
        return obj
    return None


def counter(
    tokenizer: str | os.PathLike[str] | TokenCounter | Any,
    *,
    allow_download: bool = False,
    fallback: Literal["chars"] | None = None,
) -> TokenCounter:
    """A :class:`TokenCounter` for what the user passed (see the module docstring).

    Args:
        tokenizer: a name, a path to a ``tokenizer.json``, or a tokenizer object.
        allow_download: let named tokenizers be downloaded if they are not cached
            (logged). Default False: dhad makes no network calls.
        fallback: ``"chars"`` to count characters, with a
            ``FallbackTokenizerWarning``, when the tokenizer's library is not
            installed. Default: raise ``MissingExtraError``.

    Raises:
        TokenizerError: unknown name, not cached (and downloads not allowed), or
            the tokenizer could not be loaded.
        MissingExtraError: the library is not installed (``dhad[tokens]``).
        TypeError: ``tokenizer`` is none of the accepted kinds.
    """
    try:
        return _counter(tokenizer, allow_download)
    except MissingExtraError as exc:
        if fallback != "chars":
            raise
        warnings.warn(f"{exc}; counting characters instead", FallbackTokenizerWarning, stacklevel=2)
        return CharCounter()


def _counter(tokenizer: Any, allow_download: bool) -> TokenCounter:
    if isinstance(tokenizer, (str, os.PathLike)):
        spec = os.fspath(tokenizer)
        if spec == "chars":
            return CharCounter()
        if spec.startswith("hf:"):
            return _hugging_face_hub(spec[3:], allow_download)
        if spec.endswith(".json"):
            path = Path(spec)
            if not path.is_file():
                raise TokenizerError(f"no such tokenizer file: {path.name}")
            return _hugging_face_file(path, f"hf-file:{path.name}")
        return _tiktoken(spec.removeprefix("tiktoken:"), allow_download)
    wrapped = _wrap_object(tokenizer)
    if wrapped is None:
        raise TypeError(
            "tokenizer must be a name, a tokenizer.json path, a tiktoken or Hugging Face "
            f"tokenizer, or an object with name and count(text); got {type(tokenizer).__name__}"
        )
    return wrapped
