"""Generated logical-order Arabic text and the three broken forms dhad repairs.

All vocabulary here was written for this project (common words, no copied
text). The generators build logical lines; ``to_visual`` (UAX #9) turns them
into visual order like a naive PDF extractor; the other two helpers imitate
tools that reverse only words or only letters.
"""

from __future__ import annotations

import random

from dhad.order import bidi

# Common words, written for dhad's tests. A mix of words with the article,
# teh marbuta and alef maqsura (strong signals) and plain words (no signal).
ARTICLE_WORDS = [
    "الكتاب",
    "المدرسة",
    "الطالب",
    "المعلم",
    "البيت",
    "الجامعة",
    "الحكومة",
    "الوزارة",
    "الشركة",
    "السوق",
    "العمل",
    "الطريق",
    "المدينة",
    "الرياض",
    "العربية",
    "اللغة",
    "البحث",
    "النظام",
    "القانون",
    "التقرير",
    "الموظف",
    "المشروع",
    "البيانات",
    "الذكاء",
    "الاصطناعي",
    "الصفحة",
    "الملف",
    "الوثيقة",
    "الجدول",
    "النتائج",
]
TAA_WORDS = [
    "مدرسة",
    "جامعة",
    "شركة",
    "وثيقة",
    "صفحة",
    "دراسة",
    "سنة",
    "مرحلة",
    "خطة",
    "لغة",
    "مستشفى",
    "مبنى",
    "معنى",
]
PLAIN_WORDS = [
    "كتب",
    "ذهب",
    "قرأ",
    "عمل",
    "في",
    "من",
    "على",
    "إلى",
    "عن",
    "مع",
    "هذا",
    "هذه",
    "كان",
    "يكون",
    "بعد",
    "قبل",
    "حتى",
    "كل",
]
LATIN = ["AI", "RAG", "PDF", "Python", "API", "JSON", "OCR", "Unicode"]
NUMBERS = ("2026", "1446/05/12", "25%", "3.5", "100", "+966 50 123 4567", "12:30")
END_PUNCT = (".", "؟", ".", ":")


def logical_line(rng: random.Random, words: int = 10) -> str:
    tokens: list[str] = []
    for _ in range(words):
        roll = rng.random()
        if roll < 0.35:
            token = rng.choice(ARTICLE_WORDS)
        elif roll < 0.55:
            token = rng.choice(TAA_WORDS)
        elif roll < 0.85:
            token = rng.choice(PLAIN_WORDS)
        elif roll < 0.92:
            token = rng.choice(LATIN)
        else:
            token = rng.choice(NUMBERS)
        tokens.append(token)
    # A number directly followed by a Latin word ("3.5 RAG") has the same visual
    # order as "RAG 3.5", so it cannot be recovered from visual text (documented
    # in docs/order.md and tests/test_order.py). Separate such pairs with a word.
    k = 0
    while k < len(tokens) - 1:
        if tokens[k] in NUMBERS and tokens[k + 1] in LATIN:
            tokens.insert(k + 1, rng.choice(PLAIN_WORDS))
        k += 1
    if rng.random() < 0.3:  # a comma after an Arabic word
        k = rng.randrange(len(tokens) - 1)
        if any("\u0600" <= c <= "ۿ" for c in tokens[k]):
            tokens[k] += "،"
    if rng.random() < 0.2:  # an Arabic word in brackets
        k = rng.randrange(len(tokens))
        if all("\u0600" <= c <= "ۿ" for c in tokens[k]):
            tokens[k] = f"({tokens[k]})"
    line = " ".join(tokens)
    if any("\u0600" <= c <= "ۿ" for c in tokens[-1]):
        line += rng.choice(END_PUNCT)
    return line


def logical_text(seed: int, lines: int = 16) -> str:
    rng = random.Random(seed)
    return "\n".join(logical_line(rng, rng.randint(6, 14)) for _ in range(lines))


def to_visual_text(text: str) -> str:
    """What a naive PDF extractor emits: each line in display order (RTL paragraph)."""
    return "\n".join(bidi.to_visual(line, "rtl") for line in text.split("\n"))


def _is_arabic(ch: str) -> bool:
    return "\u0600" <= ch <= "ۿ" and ch not in "،؛؟"


def reverse_letters_text(text: str) -> str:
    """A tool that reverses the letters of each Arabic word but keeps word order."""
    out, run = [], []
    for ch in text + "\0":
        if _is_arabic(ch):
            run.append(ch)
            continue
        out.append("".join(reversed(run)))
        run = []
        out.append(ch)
    return "".join(out)[:-1]


def reverse_words_text(text: str) -> str:
    """A tool that reverses the order of words but keeps each word's letters.

    Consecutive non-Arabic tokens (Latin words, numbers) stay together in their
    own order, as they are displayed left to right.
    """
    out_lines = []
    for line in text.split("\n"):
        groups: list[list[str]] = []
        for token in line.split(" "):
            arabic = any(_is_arabic(c) for c in token)
            if not arabic and groups and not any(_is_arabic(c) for c in " ".join(groups[-1])):
                groups[-1].append(token)
            else:
                groups.append([token])
        out_lines.append(" ".join(" ".join(g) for g in reversed(groups)))
    return "\n".join(out_lines)


# Harder tokens: brackets around Latin, currency, signs, ranges, units, e-mail,
# URL, Arabic-Indic digits. A number directly followed by a Latin word that is
# not a known unit is still separated (that case is ambiguous; see docs/order.md).
HARD_TOKENS = (
    "(AI)",
    "(RAG)",
    "$100",
    "-5",
    "10-20",
    "20 MB",
    "5 kg",
    "3 GHz",
    "info@example.com",
    "https://example.com/a?b=1",
    "١٢٣",
    "٣٫٥",
    "١٠٪",
)


def hard_logical_text(seed: int, lines: int = 16) -> str:
    """Like logical_text, with one or two hard tokens inserted in most lines."""
    rng = random.Random(seed)
    out = []
    for _ in range(lines):
        words = logical_line(rng, rng.randint(6, 14)).split(" ")
        for _ in range(rng.randint(0, 2)):
            k = rng.randrange(1, len(words))
            words.insert(k, rng.choice(HARD_TOKENS))
        out.append(" ".join(words))
    return "\n".join(out)
