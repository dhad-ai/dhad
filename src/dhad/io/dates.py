"""Find dates in OCR text and tell the possible ones from the impossible ones.

Tesseract misreads many Arabic-Indic digits (docs/ocr.md), and nothing in the
text shows it, except where the misread digits form a date that cannot exist
(month 77, year 6771). dhad reports such pages (issue ``ocr.suspect_numbers``)
and changes nothing: the right digits cannot be known from the text.

A date here is three groups of digits separated by "/" and followed by a
calendar marker (هـ, ه or م, as a word of its own). Without the marker, numbers
such as case or reference numbers (١٢/٧/٣٥٠) have the same shape. Rules and
limits: docs/ocr.md.
"""

from __future__ import annotations

import re
import unicodedata

__all__ = ["GREGORIAN_YEARS", "HIJRI_YEARS", "find_dates", "is_plausible_date"]

#: Four-digit years accepted as Hijri (days up to 30) or Gregorian (up to 31).
HIJRI_YEARS = (1300, 1500)
GREGORIAN_YEARS = (1900, 2100)

# ASCII, Arabic-Indic and Extended Arabic-Indic digits.
_D = "0-9\\u0660-\\u0669\\u06f0-\\u06f9"
# What continues a word after the marker: letters and digits of any script (\w),
# the tatweel, Arabic marks, ZWNJ and ZWJ. A marker must be a word of its own:
# م in مجلس, مـجلس, م\u064eجلس, میں or م٢ is not one (هـ is heh + tatweel, matched first).
_WORD_GOES_ON = "\\w\\u0640\\u064b-\\u065f\\u0670\\u06d6-\\u06ed\\u200c\\u200d"
# Spaces, and the bidi marks and controls OCR engines put around numbers.
_GAP = "[\\s\\u200e\\u200f\\u061c\\u202a-\\u202e\\u2066-\\u2069]*"
_DATE = re.compile(
    f"(?<![{_D}/])([{_D}]{{1,4}})/([{_D}]{{1,2}})/([{_D}]{{1,4}})(?![{_D}/])"
    # Tesseract often leaves one stray digit between the date and the marker.
    f"(?={_GAP}(?:[{_D}]{_GAP})?(?:\\u0647\\u0640|\\u0647|\\u0645)(?![{_WORD_GOES_ON}]))"
)


def find_dates(text: str) -> list[str]:
    """The dates in ``text`` (as written), in order."""
    return [m.group(0) for m in _DATE.finditer(text)]


def _value(group: str) -> int:
    return int("".join(str(unicodedata.digit(c)) for c in group))


def is_plausible_date(date: str) -> bool:
    """Whether day/month/year (in either order, day and month either way) can be a date.

    The year comes first or last, with four digits in ``HIJRI_YEARS`` or
    ``GREGORIAN_YEARS``, or with two digits; day and month have one or two
    digits; the month is 1-12; the day is 1-30 in a Hijri year, else 1-31.
    """
    first, middle, last = date.split("/")
    for year, rest in ((last, (first, middle)), (first, (last, middle))):
        if any(len(part) > 2 for part in rest):
            continue
        hijri = len(year) == 4 and HIJRI_YEARS[0] <= _value(year) <= HIJRI_YEARS[1]
        gregorian = len(year) == 4 and GREGORIAN_YEARS[0] <= _value(year) <= GREGORIAN_YEARS[1]
        if not (hijri or gregorian or len(year) == 2):
            continue
        for day, month in (rest, rest[::-1]):
            if 1 <= _value(month) <= 12 and 1 <= _value(day) <= (30 if hijri else 31):
                return True
    return False
