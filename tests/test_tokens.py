"""Token counters: "chars", tiktoken and Hugging Face adapters, offline by default.

Every test runs offline: tokenizers are built in memory, and named tokenizers
are looked up in empty caches.
"""

from __future__ import annotations

import logging
import socket
import sys
from pathlib import Path
from typing import Any

import pytest

import dhad
from dhad.errors import MissingExtraError, TokenizerError
from dhad.tokens import TokenCounter, counter


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any attempt to open a connection fails the test loudly."""

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("dhad tried to open a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def tiny_tiktoken() -> Any:
    """A byte-level tiktoken encoding: one token per UTF-8 byte."""
    import tiktoken

    ranks = {bytes([i]): i for i in range(256)}
    return tiktoken.Encoding(
        name="tiny-bytes", pat_str=r"\S+|\s+", mergeable_ranks=ranks, special_tokens={}
    )


def tiny_hf(tmp_path: Path) -> Path:
    """A word-level Hugging Face tokenizer saved as tokenizer.json."""
    from tokenizers import Tokenizer, models, pre_tokenizers

    vocab = {"[UNK]": 0, "كتب": 1, "علم": 2}
    tok = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))  # noqa: S106  (not a password)
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    path = tmp_path / "tokenizer.json"
    tok.save(str(path))
    return path


# ------------------------------------------------------------ chars and protocol
def test_chars_counts_code_points() -> None:
    chars = counter("chars")
    assert chars.name == "chars"
    assert chars.count("كتب علم") == 7


def test_any_object_with_name_and_count_is_a_counter() -> None:
    class Words:
        name = "words"

        def count(self, text: str) -> int:
            return len(text.split())

    words = Words()
    assert isinstance(words, TokenCounter)
    assert counter(words) is words


def test_unknown_names_are_rejected() -> None:
    with pytest.raises(TokenizerError, match="unknown tokenizer"):
        counter("no-such-tokenizer")


def test_wrong_types_are_rejected() -> None:
    with pytest.raises(TypeError):
        counter(42)


# ------------------------------------------------------------ tiktoken
def test_tiktoken_encoding_objects_are_wrapped() -> None:
    wrapped = counter(tiny_tiktoken())
    assert wrapped.name == "tiny-bytes"
    assert wrapped.count("ab") == 2
    assert wrapped.count("كتب") == 6  # two UTF-8 bytes per Arabic letter
    assert wrapped.count("<|endoftext|>") > 1  # special-token text is ordinary text


def test_named_tiktoken_encoding_is_not_downloaded_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    with pytest.raises(TokenizerError, match="allow_download=True"):
        counter("o200k_base")


def test_downloads_are_logged_when_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import tiktoken.load

    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))

    def fake_read_file(blobpath: str) -> bytes:
        raise OSError("stopped by the test before any connection")

    monkeypatch.setattr(tiktoken.load, "read_file", fake_read_file)
    with caplog.at_level(logging.WARNING, logger="dhad"), pytest.raises(TokenizerError):
        counter("cl100k_base", allow_download=True)
    assert any("download" in r.getMessage() for r in caplog.records)


def test_the_download_guard_is_removed_afterwards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tiktoken.load

    original = tiktoken.load.read_file
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    with pytest.raises(TokenizerError):
        counter("o200k_base")
    assert tiktoken.load.read_file is original


# ------------------------------------------------------------ Hugging Face
def test_hugging_face_tokenizer_file(tmp_path: Path) -> None:
    wrapped = counter(tiny_hf(tmp_path))
    assert wrapped.count("كتب علم كتب") == 3
    assert wrapped.count("شيء") == 1  # unknown word: one [UNK] token


def test_hugging_face_tokenizer_objects_are_wrapped(tmp_path: Path) -> None:
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(tiny_hf(tmp_path)))
    assert counter(tok).count("كتب علم") == 2


def test_truncation_and_padding_do_not_change_counts(tmp_path: Path) -> None:
    # A tokenizer.json saved from a model often has truncation or padding on:
    # counting must see every token, and the user's object must be left alone.
    from tokenizers import Tokenizer

    path = tiny_hf(tmp_path)
    tok = Tokenizer.from_file(str(path))
    tok.enable_truncation(max_length=2)
    tok.enable_padding(length=8)
    tok.save(str(path))
    assert counter(tok).count("كتب علم كتب علم كتب") == 5
    assert counter(path).count("كتب علم كتب علم كتب") == 5
    assert tok.truncation is not None and tok.padding is not None


def test_hugging_face_model_is_not_downloaded_by_default() -> None:
    with pytest.raises(TokenizerError, match="allow_download=True"):
        counter("hf:dhad-ai/no-such-model-for-tests")


# ------------------------------------------------------------ missing extra
def test_missing_library_says_which_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "tiktoken", None)
    with pytest.raises(MissingExtraError, match=r"dhad\[tokens\]"):
        counter("o200k_base")


def test_fallback_to_chars_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "tiktoken", None)
    with pytest.warns(dhad.FallbackTokenizerWarning):
        fallback = counter("o200k_base", fallback="chars")
    assert fallback.name == "chars"


def test_the_guard_does_not_affect_other_threads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review finding: while dhad loads an encoding, another thread's tiktoken use is unaffected."""
    import threading

    import tiktoken.load

    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    seen: list[str] = []
    entered, release = threading.Event(), threading.Event()

    def slow_read(blobpath: str) -> bytes:  # stands in for the network
        seen.append(blobpath)
        return b"payload"

    monkeypatch.setattr(tiktoken.load, "read_file", slow_read)
    real_get = tiktoken.get_encoding

    def blocking_get(name: str) -> object:  # hold dhad inside the guarded section
        entered.set()
        release.wait(5)
        return real_get(name)

    monkeypatch.setattr(tiktoken, "get_encoding", blocking_get)
    errors: list[BaseException] = []
    worker = threading.Thread(target=lambda: _expect_refusal(errors))
    worker.start()
    assert entered.wait(5)
    assert tiktoken.load.read_file("https://example.invalid/other-thread") == b"payload"
    release.set()
    worker.join(5)
    assert seen == ["https://example.invalid/other-thread"]
    assert len(errors) == 1 and isinstance(errors[0], TokenizerError)


def _expect_refusal(errors: list[BaseException]) -> None:
    try:
        counter("o200k_base")
    except BaseException as exc:  # collected for the main thread
        errors.append(exc)
