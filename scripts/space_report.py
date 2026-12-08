"""Report how many word spaces dhad restores in a PDF, and show a sample to check by hand.

The figures in DECISIONS.md, ADR-0026, come from this script, run on a document
in corpus/private/ (not committed). Run it on your own PDFs to see what the
step does before relying on it. Prints to stdout; nothing is written to disk.

Usage:
    python scripts/space_report.py FILE.pdf [--pages 4-20] [--sample 25] [--seed 7]
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date
from pathlib import Path

import dhad
from dhad.io.pdf import open_pdf, read_page


def changed_tokens(stored: str, spaced: str) -> list[tuple[str, str]]:
    """Pairs (token of the text layer, the same token with restored spaces)."""
    old, new = stored.split(), spaced.split()
    pairs: list[tuple[str, str]] = []
    j = k = 0
    while j < len(old) and k < len(new):
        if old[j] == new[k]:
            j += 1
            k += 1
            continue
        parts = [new[k]]
        k += 1
        while "".join(parts) != old[j] and k < len(new):
            parts.append(new[k])
            k += 1
        pairs.append((old[j], " ".join(parts)))
        j += 1
    return pairs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", default="", help="1-based range, e.g. 4-20 (default: all)")
    parser.add_argument("--sample", type=int, default=25)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    doc = open_pdf(str(args.pdf), None)
    first, last = 1, len(doc)
    if args.pages:
        a, _, b = args.pages.partition("-")
        first, last = int(a), int(b or a)
    pairs: list[tuple[int, str, str]] = []
    inserted = 0
    thresholds: list[float] = []
    left_alone = 0  # pages with no reliable threshold
    for number in range(first, last + 1):
        data = read_page(doc, number - 1)
        if "too_large" in data:
            continue
        inserted += data["inserted_spaces"]
        if data["space_threshold"]:
            thresholds.append(data["space_threshold"])
        else:
            left_alone += 1
        pairs += [
            (number, a, b) for a, b in changed_tokens(data["stored_text"], data["spaced_text"])
        ]
    doc.close()

    print(f"dhad {dhad.__version__}, {date.today().isoformat()}, pages {first}-{last}")
    print(f"spaces inserted: {inserted}; tokens split: {len(pairs)}")
    print(f"pages left alone (no reliable gap threshold): {left_alone}")
    if thresholds:
        print(f"learned thresholds (font sizes): {min(thresholds):.3f} to {max(thresholds):.3f}")
    rng = random.Random(args.seed)  # noqa: S311  (a reproducible sample, not security)
    sample = rng.sample(pairs, min(args.sample, len(pairs)))
    print(f"random sample of {len(sample)} (seed {args.seed}): page, text layer -> restored")
    for number, a, b in sample:
        print(f"{number}\t{a}\t->\t{b}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
