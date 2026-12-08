"""dhad.tokens.report(): how many tokens a text costs with each tokenizer.

Arabic usually takes more tokens than English for the same content, and the gap
differs a lot between tokenizers. The report gives tokens per word and per
character for each tokenizer and, when an English text with the same content is
given as ``baseline``, the ratio between the two. Cost appears only when the
caller passes a price: dhad never hardcodes prices.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from dhad.tokens.counters import TokenCounter, counter

__all__ = ["TokenReport", "TokenStats", "report", "sample"]

# A parallel sample written for dhad (not taken from any corpus): the same
# paragraph in Arabic and English, about an ordinary subject, without numbers.
SAMPLE_AR = (
    "زرت المكتبة العامة يوم السبت لأبحث عن كتب في تاريخ العلوم. "
    "ساعدني أمين المكتبة في العثور على ثلاثة كتب مفيدة، وأخبرني أن المكتبة تفتح "
    "أبوابها حتى التاسعة مساء. جلست قرب النافذة وقرأت فصلا كاملا عن علماء الفلك، "
    "ثم دونت بعض الملاحظات في دفتري. قبل أن أغادر، استعرت كتابين وسجلت اسمي في "
    "نادي القراءة الشهري."
)
SAMPLE_EN = (
    "I visited the public library on Saturday to look for books on the history of "
    "science. The librarian helped me find three useful books and told me that the "
    "library stays open until nine in the evening. I sat by the window and read a "
    "whole chapter about astronomers, then wrote some notes in my notebook. Before "
    "leaving, I borrowed two books and signed up for the monthly reading club."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenStats:
    """One tokenizer's counts for the text (and the baseline, if given)."""

    tokenizer: str
    tokens: int
    words: int  # whitespace-separated
    characters: int  # code points, spaces included
    tokens_per_word: float
    tokens_per_character: float
    baseline_tokens: int | None = None
    ratio_to_baseline: float | None = None  # tokens / baseline_tokens
    cost: float | None = None  # tokens x price per million / 1,000,000


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenReport:
    """The result of ``dhad.tokens.report``: one ``TokenStats`` per tokenizer."""

    stats: tuple[TokenStats, ...]

    def table(self) -> str:
        """The report as a Markdown table."""
        with_baseline = any(s.baseline_tokens is not None for s in self.stats)
        with_cost = any(s.cost is not None for s in self.stats)
        head = ["tokenizer", "tokens", "tokens/word", "tokens/char"]
        head += ["baseline tokens", "ratio"] if with_baseline else []
        head += ["cost"] if with_cost else []
        rows = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for s in self.stats:
            cells = [s.tokenizer, str(s.tokens), f"{s.tokens_per_word:.2f}"]
            cells.append(f"{s.tokens_per_character:.3f}")
            if with_baseline:
                cells.append("" if s.baseline_tokens is None else str(s.baseline_tokens))
                cells.append("" if s.ratio_to_baseline is None else f"{s.ratio_to_baseline:.2f}")
            if with_cost:
                cells.append("" if s.cost is None else f"{s.cost:.6f}")
            rows.append("| " + " | ".join(cells) + " |")
        return "\n".join(rows)


def sample() -> tuple[str, str]:
    """A short paragraph in Arabic and the same paragraph in English, written for dhad.

    Useful to compare tokenizers on Arabic when you have no parallel text of your
    own: ``report(ar, tokenizers=[...], baseline=en)``.
    """
    return SAMPLE_AR, SAMPLE_EN


def _price(price: float | Mapping[str, float] | None, *names: str) -> float | None:
    if price is None:
        return None
    if isinstance(price, Mapping):
        return next((price[n] for n in names if n in price), None)
    return float(price)


def report(
    text: str,
    *,
    tokenizers: Sequence[str | os.PathLike[str] | TokenCounter | Any],
    baseline: str | None = None,
    price_per_million: float | Mapping[str, float] | None = None,
    allow_download: bool = False,
) -> TokenReport:
    """Count ``text`` with each tokenizer; compare with ``baseline`` if given.

    Args:
        text: the text to measure (normalize it first if you index normalized text).
        tokenizers: one or more tokenizers, as accepted by ``dhad.tokens.counter``.
        baseline: the same content in another language (usually English); the
            report then gives ``baseline_tokens`` and ``ratio_to_baseline``.
        price_per_million: a price per million tokens, for all tokenizers or as
            ``{tokenizer: price}`` (keyed by the name as passed or as reported,
            e.g. ``"tiktoken:o200k_base"`` or ``"o200k_base"``); adds ``cost``.
            Never assumed.
        allow_download: let named tokenizers be downloaded if not cached (logged).

    Raises:
        ValueError: no tokenizers given.
        TokenizerError, MissingExtraError: see ``dhad.tokens.counter``.
    """
    if not isinstance(text, str):
        raise TypeError(f"text must be str, not {type(text).__name__}")
    if isinstance(tokenizers, (str, os.PathLike)) or not tokenizers:
        raise ValueError("tokenizers must be a non-empty list, e.g. ['chars', 'o200k_base']")
    words, characters = len(text.split()), len(text)
    stats = []
    for spec in tokenizers:
        c = counter(spec, allow_download=allow_download)
        tokens = c.count(text)
        base = c.count(baseline) if baseline is not None else None
        price = _price(
            price_per_million,
            c.name,
            *([os.fspath(spec)] if isinstance(spec, (str, os.PathLike)) else []),
        )
        stats.append(
            TokenStats(
                tokenizer=c.name,
                tokens=tokens,
                words=words,
                characters=characters,
                tokens_per_word=tokens / words if words else 0.0,
                tokens_per_character=tokens / characters if characters else 0.0,
                baseline_tokens=base,
                ratio_to_baseline=tokens / base if base else None,
                cost=tokens * price / 1_000_000 if price is not None else None,
            )
        )
    return TokenReport(stats=tuple(stats))
