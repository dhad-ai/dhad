"""Metrics shared by dhad's benchmarks. Pure Python, no dependencies.

* ``cer`` / ``wer``: edit distance between output and ground truth, divided by
  the length of the ground truth (characters / words). Runs of whitespace,
  including line breaks, count as one space; nothing else is normalized.
* ``number_recall``: how many of the ground truth's numbers (dates, amounts,
  article numbers, codes) appear intact in the output, as a multiset. Digits
  are compared in ASCII form, so a changed digit form is caught by ``cer``,
  not here; a reordered date (1446/01/04 for 1446/04/01) is not found.
* ``BM25`` and ``recall_at_k``: keyword retrieval, for measuring whether the
  right passage is found for a question.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence

__all__ = ["BM25", "cer", "distance", "number_recall", "numbers", "recall_at_k", "squash", "wer"]

_SPACE = re.compile(r"\s+")
_DIGIT = "0-9\\u0660-\\u0669\\u06f0-\\u06f9"  # ASCII, Arabic-Indic, Persian
_NUMBER = re.compile(f"[{_DIGIT}]+(?:[/:.\\-\\u066b][{_DIGIT}]+)*")  # U+066B decimal sep.
_TO_ASCII = {0x0660 + d: str(d) for d in range(10)} | {0x06F0 + d: str(d) for d in range(10)}
_TO_ASCII[0x066B] = "."
_WORD = re.compile(r"\w+")


def squash(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


def distance(a: Sequence[object], b: Sequence[object]) -> int:
    """Levenshtein distance (insert, delete, substitute; cost 1 each)."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def cer(expected: str, got: str) -> float:
    want, have = squash(expected), squash(got)
    return distance(have, want) / len(want) if want else float(bool(have))


def wer(expected: str, got: str) -> float:
    want, have = expected.split(), got.split()
    return distance(have, want) / len(want) if want else float(bool(have))


def numbers(text: str) -> list[str]:
    return [m.group().translate(_TO_ASCII) for m in _NUMBER.finditer(text)]


def number_recall(expected: str, got: str) -> tuple[int, int]:
    """(numbers of ``expected`` found intact in ``got``, numbers in ``expected``)."""
    pool = Counter(numbers(got))
    want = numbers(expected)
    found = 0
    for number in want:
        if pool[number]:
            pool[number] -= 1
            found += 1
    return found, len(want)


def tokens(text: str) -> list[str]:
    return _WORD.findall(text)


class BM25:
    """Okapi BM25 over passages already normalized by the caller (k1=1.5, b=0.75)."""

    def __init__(self, passages: Sequence[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(p)) for p in passages]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lengths) / len(self.docs) if self.docs else 0.0
        df: Counter[str] = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def top(self, query: str, k: int) -> list[int]:
        """Indexes of the k best passages with a positive score, best first."""
        terms = [t for t in tokens(query) if t in self.idf]
        scores: list[tuple[float, int]] = []
        for i, (doc, length) in enumerate(zip(self.docs, self.lengths, strict=True)):
            s = 0.0
            for t in terms:
                f = doc.get(t, 0)
                if f:
                    norm = self.k1 * (1 - self.b + self.b * length / (self.avg or 1))
                    s += self.idf[t] * f * (self.k1 + 1) / (f + norm)
            if s > 0:
                scores.append((-s, i))
        return [i for _, i in sorted(scores)[:k]]


def recall_at_k(ranked: Sequence[Sequence[int]], gold: Sequence[set[int]], k: int) -> float:
    """Share of questions with at least one gold passage in the top k."""
    if len(ranked) != len(gold):
        raise ValueError("ranked and gold must have the same length")
    if not gold:
        return 0.0
    return sum(bool(set(r[:k]) & g) for r, g in zip(ranked, gold, strict=True)) / len(gold)
