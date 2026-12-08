"""Per-page verdict: ok, needs_ocr, mixed or empty (repaired is decided by the pipeline).

Every threshold is a named constant here, with its reason, and is echoed in
the ``detail`` of the issue it triggers. They are starting points, to be
calibrated on real documents in the benchmark (Phase 7).
"""

from __future__ import annotations

from dhad.types import Issue, Verdict

__all__ = ["judge", "line_is_garbled"]

# A line is garbled when this share of its non-space characters is unusable:
# U+FFFD (replacement), U+0000 (no mapping), private-use characters, C0 and C1
# control characters.
BAD_CHAR_SHARE = 0.2
# ... or when it is Arabic decoded with the wrong code page ("ÇáÚÑÈíÉ"): the line
# has no Arabic letters, but re-decoding it (cp1252 or Latin-1 -> cp1256) turns
# at least this share of its letters into Arabic. French or German text stays
# Latin under that re-decoding, so it is not flagged.
MOJIBAKE_ARABIC_SHARE = 0.6
# ... counted only on lines with at least this many letters: short all-caps
# accented words ("ÉTÉ") would otherwise look like Arabic in the wrong code page.
MOJIBAKE_MIN_LETTERS = 5
# Page needs OCR when at least this share of its non-empty lines is garbled;
# below it (but above zero) the page is mixed.
GARBLED_PAGE_SHARE = 0.5
# A page with images and fewer non-space characters than this is mostly image
# (a scan with a page number, for example). A slide with an image and a short
# title also falls under this rule.
MOSTLY_IMAGE_CHARS = 20
# Characters the extractor itself flagged as badly mapped, as a share of all.
MAP_ERROR_SHARE = 0.05


def _is_bad(ch: str) -> bool:
    cp = ord(ch)
    return (
        cp in (0xFFFD, 0)
        or 0xE000 <= cp <= 0xF8FF
        or cp >= 0xF0000
        or (cp < 0x20 and ch not in "\t\n\r\f")
        or 0x80 <= cp <= 0x9F
    )


def _is_arabic_letter(ch: str) -> bool:
    return ("ء" <= ch <= "ي") or ("ٱ" <= ch <= "ۓ")


def _is_mojibake(line: str) -> bool:
    if any(_is_arabic_letter(c) for c in line):
        return False
    if not any(0xC0 <= ord(c) <= 0xFF for c in line):
        return False
    for codec in ("cp1252", "latin-1"):
        try:
            decoded = line.encode(codec).decode("cp1256")
        except UnicodeError:
            continue
        letters = [c for c in decoded if c.isalpha()]
        if len(letters) < MOJIBAKE_MIN_LETTERS:
            continue
        if sum(map(_is_arabic_letter, letters)) / len(letters) >= MOJIBAKE_ARABIC_SHARE:
            return True
    return False


def line_is_garbled(line: str) -> bool:
    chars = [c for c in line if not c.isspace()]
    if not chars:
        return False
    if sum(_is_bad(c) for c in chars) / len(chars) >= BAD_CHAR_SHARE:
        return True
    return _is_mojibake(line)


def judge(text: str, image_count: int, map_errors: int) -> tuple[Verdict, list[Issue]]:
    """Verdict and issues for a page's text (already in logical order)."""
    chars = sum(1 for c in text if not c.isspace())
    if chars == 0:
        if image_count:
            return "needs_ocr", [
                Issue(
                    code="page.no_text_layer",
                    message="the page has images but no text layer; it needs OCR",
                    severity="warning",
                    detail=(("images", image_count),),
                )
            ]
        return "empty", []
    if image_count and chars < MOSTLY_IMAGE_CHARS:
        return "needs_ocr", [
            Issue(
                code="page.mostly_image",
                message="the page is mostly image with very little text; it probably needs OCR",
                severity="warning",
                detail=(
                    ("characters", chars),
                    ("threshold", MOSTLY_IMAGE_CHARS),
                    ("images", image_count),
                ),
            )
        ]
    if map_errors / chars >= MAP_ERROR_SHARE:
        return "needs_ocr", [
            Issue(
                code="text.unicode_map_errors",
                message="the extractor could not map many glyphs to characters",
                severity="warning",
                detail=(("share", round(map_errors / chars, 3)), ("threshold", MAP_ERROR_SHARE)),
            )
        ]
    lines = [line for line in text.split("\n") if line.strip()]
    garbled = sum(line_is_garbled(line) for line in lines)
    if not garbled:
        return "ok", []
    share = garbled / len(lines)
    verdict: Verdict = "needs_ocr" if share >= GARBLED_PAGE_SHARE else "mixed"
    return verdict, [
        Issue(
            code="text.garbled_lines",
            message="some lines are unreadable (replacement, unmapped or mis-decoded characters)",
            severity="warning",
            detail=(
                ("garbled_lines", garbled),
                ("lines", len(lines)),
                ("share", round(share, 3)),
                ("needs_ocr_at", GARBLED_PAGE_SHARE),
            ),
        )
    ]
