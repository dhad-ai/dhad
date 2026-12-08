"""Per-page verdict: ok, needs_ocr, mixed or empty (repaired is decided by the pipeline).

Every threshold is a named constant here, with its reason, and is echoed in
the ``detail`` of the issue it triggers. They are starting points, to be
calibrated on real documents in the benchmark (Phase 7).
"""

from __future__ import annotations

from dhad.types import Issue, Verdict

__all__ = ["judge", "line_is_garbled"]

# A line is garbled when this share of its non-space characters is unusable:
# U+FFFD (replacement), U+0000 (no mapping), private-use characters, C0 controls.
BAD_CHAR_SHARE = 0.2
# ... or when this share of its letters are Latin-1 accented letters
# (U+00C0-00FF): Arabic text decoded with the wrong code page ("ÇáÚÑÈíÉ").
MOJIBAKE_SHARE = 0.3
# Page needs OCR when at least this share of its non-empty lines is garbled;
# below it (but above zero) the page is mixed.
GARBLED_PAGE_SHARE = 0.5
# A page with images and fewer non-space characters than this is mostly image
# (a scan with a page number, for example).
MOSTLY_IMAGE_CHARS = 20
# Characters the extractor itself flagged as badly mapped, as a share of all.
MAP_ERROR_SHARE = 0.05


def _is_bad(ch: str) -> bool:
    cp = ord(ch)
    return (
        cp == 0xFFFD
        or cp == 0
        or 0xE000 <= cp <= 0xF8FF
        or cp >= 0xF0000
        or (cp < 0x20 and ch not in "\t\n\r\f")
    )


def line_is_garbled(line: str) -> bool:
    chars = [c for c in line if not c.isspace()]
    if not chars:
        return False
    if sum(_is_bad(c) for c in chars) / len(chars) >= BAD_CHAR_SHARE:
        return True
    letters = [c for c in chars if c.isalpha()]
    if not letters:
        return False
    return sum(0xC0 <= ord(c) <= 0xFF for c in letters) / len(letters) >= MOJIBAKE_SHARE


def judge(text: str, image_count: int, map_errors: int) -> tuple[Verdict, list[Issue]]:
    """Verdict and issues for a page's text (already in logical order)."""
    chars = sum(1 for c in text if not c.isspace())
    if chars == 0:
        if image_count:
            return "needs_ocr", [
                Issue(
                    "page.no_text_layer",
                    "the page has images but no text layer; it needs OCR",
                    "warning",
                    (("images", image_count),),
                )
            ]
        return "empty", []
    if image_count and chars < MOSTLY_IMAGE_CHARS:
        return "needs_ocr", [
            Issue(
                "page.mostly_image",
                "the page is mostly image with very little text; it probably needs OCR",
                "warning",
                (("characters", chars), ("threshold", MOSTLY_IMAGE_CHARS), ("images", image_count)),
            )
        ]
    if map_errors / chars >= MAP_ERROR_SHARE:
        return "needs_ocr", [
            Issue(
                "text.unicode_map_errors",
                "the extractor could not map many glyphs to characters",
                "warning",
                (("share", round(map_errors / chars, 3)), ("threshold", MAP_ERROR_SHARE)),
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
            "text.garbled_lines",
            "some lines are unreadable (replacement, unmapped or mis-decoded characters)",
            "warning",
            (
                ("garbled_lines", garbled),
                ("lines", len(lines)),
                ("share", round(share, 3)),
                ("needs_ocr_at", GARBLED_PAGE_SHARE),
            ),
        )
    ]
