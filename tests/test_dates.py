"""The date check on OCR pages (ocr.suspect_numbers): find dates, flag impossible ones."""

from __future__ import annotations

import pytest

import dhad
from dhad.io.dates import find_dates, is_plausible_date
from dhad.io.pipeline import RawPage, build_pages, ocr_page
from dhad.types import Page

RLM = "\u200f"
RLI, PDI = "\u2067", "\u2069"
ZWNJ = "\u200c"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("صدر في ٢٥/٨/١٤١٩هـ.", ["٢٥/٨/١٤١٩"]),
        ("بتاريخ 12/05/2024م", ["12/05/2024"]),
        ("وتاريخ ١٤٤٦/٠٣/١٢ هـ", ["١٤٤٦/٠٣/١٢"]),
        ("وتاريخ 6771/8/77 ١ه" + RLM, ["6771/8/77"]),  # Tesseract leaves a digit before the marker
        ("وتاريخ 5/9/16" + RLM + " ه", ["5/9/16"]),
        ("في ١/٢/١٤٤٥ه، ثم في ٣/٤/١٤٤٥ه.", ["١/٢/١٤٤٥", "٣/٤/١٤٤٥"]),
        ("وتاريخ 1/2/1445 5هـ", ["1/2/1445"]),  # the stray digit with no space
        ("وتاريخ 1/2/1445 " + RLI + "هـ" + PDI, ["1/2/1445"]),
        ("وتاريخ ۱/۲/۱۴۴۵ ه", ["۱/۲/۱۴۴۵"]),
        ("وتاريخ ٢٥/8/١٤١٩ هـ", ["٢٥/8/١٤١٩"]),
        ("في 1/2/1445م", ["1/2/1445"]),  # the marker at the end of the text
    ],
)
def test_dates_followed_by_a_calendar_marker_are_found(text: str, found: list[str]) -> None:
    assert find_dates(text) == found


@pytest.mark.parametrize(
    "text",
    [
        "القضية رقم ١٢/٧/٣٥٠ بتاريخ أمس",  # a reference number, not a date
        "انظر البند 4.2.2 من الدليل",
        "الهاتف 1-2-3",
        "رقم 12/7/350 مجلس الوزراء",  # a word starting with meem is not the marker
        "رقم 12/7/350 هذا",  # nor one starting with heh
        "رقم 12/7/350 مـجلس الوزراء",  # with a tatweel
        "رقم 12/7/350 هـذا",
        "رقم ١٢/٧/٣٥٠ م\u064eجلس",  # with a haraka
        "رقم ۱۲/۷/۳۵۰ میں",  # Urdu
        "۱۲/۷/۳۵۰ می" + ZWNJ + "شود",  # Persian
        "المساحة 1/2/350 م٢",  # square metres
        "وتاريخ 1/2/1445 ١٢ م",  # two stray digits
        "123456/1/1445هـ",  # not a date shape
        "1/1/1445/7هـ",
        "النسبة ١٢/٧",
    ],
)
def test_other_numbers_are_not_dates(text: str) -> None:
    assert find_dates(text) == []


@pytest.mark.parametrize(
    "date",
    [
        "٢٥/٨/١٤١٩",
        "١٤٤٦/٠٣/١٢",  # year first
        "12/31/2024",  # month first
        "30/2/1445",  # Hijri months have up to 30 days
        "31/12/1999",
        "5/9/16",  # two-digit year
        "٢٥/8/١٤١٩",  # digits of two scripts
        "۲۵/۸/۱۴۱۹",  # Extended Arabic-Indic digits
    ],
)
def test_possible_dates_are_plausible(date: str) -> None:
    assert is_plausible_date(date)


@pytest.mark.parametrize(
    "date",
    [
        "6771/8/77",  # misread year and day
        "417/48/71",
        "4/11/7",  # no year
        "31/2/1445",  # no Hijri month has 31 days
        "29/13/2024",
        "0/5/1445",
        "12/5/1299",  # before the Hijri range
        "12/5/1501",
        "12/5/2101",
        "001/1/1445",  # a day or month of more than two digits
        "0005/1/1445",
        "1/1/045",  # a three-digit year
    ],
)
def test_impossible_dates_are_not_plausible(date: str) -> None:
    assert not is_plausible_date(date)


def needs_ocr_page() -> Page:
    issue = dhad.Issue(code="page.no_text_layer", message="no text layer", severity="warning")
    return Page(number=2, text="", verdict="needs_ocr", issues=(issue,), source="none")


def test_ocr_page_with_impossible_dates_is_flagged_and_its_text_kept() -> None:
    text = (
        "صدر القرار وتاريخ 6771/8/77 هـ\n"
        "وبعد الاطلاع على النظام وتاريخ ٢٥/٨/١٤١٩هـ\n"
        "وتاريخ 4/11/7هـ"
    )
    page = ocr_page(needs_ocr_page(), text=text, confidence=90.0, provider="fake", dpi=300)
    assert page.text == text
    assert page.verdict == "ok"
    suspect = [i for i in page.issues if i.code == "ocr.suspect_numbers"]
    assert len(suspect) == 1
    assert suspect[0].severity == "warning"
    assert suspect[0].details == {
        "implausible_dates": 2,
        "dates": 3,
        "examples": "6771/8/77; 4/11/7",
    }


def test_examples_are_capped() -> None:
    text = "\n".join(f"وتاريخ 6771/8/{n} هـ" for n in range(40, 50))
    page = ocr_page(needs_ocr_page(), text=text, confidence=90.0, provider="fake", dpi=300)
    (suspect,) = [i for i in page.issues if i.code == "ocr.suspect_numbers"]
    assert suspect.details["implausible_dates"] == 10
    assert suspect.details["examples"] == "6771/8/40; 6771/8/41; 6771/8/42"


def test_ocr_page_with_plausible_dates_is_not_flagged() -> None:
    text = "صدر القرار وتاريخ ٢٥/٨/١٤١٩هـ ونشر في 12/05/2024م"
    page = ocr_page(needs_ocr_page(), text=text, confidence=90.0, provider="fake", dpi=300)
    assert "ocr.suspect_numbers" not in {i.code for i in page.issues}


def test_text_layer_pages_are_not_checked() -> None:
    # A text layer holds the characters the author typed: a date there is not misread.
    raw = RawPage(number=1, stored_text="صدر القرار وتاريخ 6771/8/77 هـ في المدينة المنورة")
    (page,) = build_pages([raw])
    assert "ocr.suspect_numbers" not in {i.code for i in page.issues}
