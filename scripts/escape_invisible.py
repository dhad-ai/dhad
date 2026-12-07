"""Rewrite invisible characters in Python source as escapes.

Bidi controls, zero-width characters, combining marks and other invisible code
points in source code make it display differently from what runs ("Trojan
Source", CVE-2021-42574). This script replaces them with ``\\uXXXX`` escapes
inside string literals, and with the same text inside comments. Visible
characters (including Arabic letters) are left as they are.

Usage:
    python scripts/escape_invisible.py FILE.py [...]          # rewrite in place
    python scripts/escape_invisible.py --check FILE.py [...]  # exit 1 if any found
"""

from __future__ import annotations

import argparse
import io
import sys
import tokenize
import unicodedata
from pathlib import Path

# Categories that render as nothing on their own, or not at all.
INVISIBLE_CATEGORIES = frozenset({"Cc", "Cf", "Cn", "Co", "Cs", "Me", "Mn", "Zl", "Zp", "Zs"})
ALLOWED = frozenset("\n\r\t ")


def is_invisible(ch: str) -> bool:
    return ch not in ALLOWED and unicodedata.category(ch) in INVISIBLE_CATEGORIES


def escape(ch: str) -> str:
    cp = ord(ch)
    return f"\\u{cp:04x}" if cp <= 0xFFFF else f"\\U{cp:08x}"


def fix_token(tok: tokenize.TokenInfo) -> str:
    text = tok.string
    if not any(is_invisible(c) for c in text):
        return text
    if tok.type == tokenize.STRING:
        prefix = text[: len(text) - len(text.lstrip("rRbBuUfF"))]
        if "r" in prefix.lower():
            raise ValueError(f"line {tok.start[0]}: invisible character in a raw string")
    return "".join(escape(c) if is_invisible(c) else c for c in text)


def find_invisible(source: str) -> list[tuple[int, str]]:
    """(line number, character) of every invisible character anywhere in the text."""
    found: list[tuple[int, str]] = []
    for number, line in enumerate(source.split("\n"), start=1):
        found.extend((number, ch) for ch in line if is_invisible(ch))
    return found


def rewrite(source: str) -> str:
    # tokenize reads lines split on "\n" only (io.StringIO does not split on
    # U+001C-001E, U+0085 or U+2029, unlike str.splitlines), so offsets come
    # from the same split.
    lines = io.StringIO(source).readlines()
    line_starts = [0]
    for line in lines:
        line_starts.append(line_starts[-1] + len(line))
    edits = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type in (tokenize.STRING, tokenize.COMMENT):
            new = fix_token(tok)
            if new != tok.string:
                begin = line_starts[tok.start[0] - 1] + tok.start[1]
                finish = line_starts[tok.end[0] - 1] + tok.end[1]
                if source[begin:finish] != tok.string:  # offsets must match the token
                    raise RuntimeError(f"offset mismatch at line {tok.start[0]}")
                edits.append((begin, finish, new))
    for begin, finish, new in reversed(edits):
        source = source[:begin] + new + source[finish:]
    return source


def main() -> int:
    parser = argparse.ArgumentParser(description="Escape invisible characters in Python source.")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--check", action="store_true", help="report only; exit 1 if found")
    args = parser.parse_args()
    status = 0
    for path in args.files:
        source = path.read_text(encoding="utf-8")
        if args.check:
            # Scan the raw text, whatever the token type (f-strings, t-strings, code).
            found = find_invisible(source)
            if found:
                status = 1
                for line, ch in found:
                    print(f"{path}:{line}: invisible character {escape(ch)}", file=sys.stderr)
            continue
        fixed = rewrite(source)
        if fixed != source:
            path.write_text(fixed, encoding="utf-8", newline="")
            print(f"{path}: escaped")
        if find_invisible(fixed):
            status = 1
            print(
                f"{path}: invisible characters remain (not in a string or comment)", file=sys.stderr
            )
    return status


if __name__ == "__main__":
    raise SystemExit(main())
