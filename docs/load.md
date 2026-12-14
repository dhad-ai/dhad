# Loading documents

```python
import dhad

doc = dhad.load("report.pdf")           # PDF needs: pip install "dhad[pdf]"
doc.text                                 # pages with usable text, in logical order
for page in doc.pages:
    print(page.number, page.verdict, page.source, [i.code for i in page.issues])

clean = dhad.normalize(doc.text, "search")  # load() does not normalize
```

`dhad.load` reads PDF, plain text (`.txt`, `.text`) and Markdown (`.md`,
`.markdown`) files. Text files are split into pages at form feeds (`\f`).
Images (PNG, JPEG, TIFF, BMP, WebP; GIF is accepted but never OCR'd) get the verdict `needs_ocr` unless you
pass an OCR provider: `dhad.load(path, ocr=dhad.ocr.tesseract())` recognizes
image files and the PDF pages that need OCR (see [ocr.md](ocr.md)).
`doc.text` joins the pages whose verdict is not `needs_ocr` (their text is
empty or unusable); read `doc.pages` to see which pages were left out.

## Verdicts

| Verdict | Meaning |
|---|---|
| `ok` | The page has a usable text layer, already in logical order. |
| `repaired` | The page has a usable text layer that dhad changed: put back in logical order (`order.repaired`), rebuilt from glyph positions (`order.rebuilt_from_positions`, experimental) or with lost word spaces restored (`text.spaces_inserted`). A page is only called repaired if its text actually changed. |
| `needs_ocr` | No usable text: no text layer on a page with images, a page that is mostly image, too many characters the extractor could not map, at least half of the lines garbled, or a page that could not be read (too slow, too many characters, the reader failed, or skipped because a document limit was reached). |
| `mixed` | Some lines are garbled and some are fine (fewer than half garbled). The text is returned; the garbled lines need OCR. |
| `empty` | No text and no images. |

Every decision is explained in `page.issues`: each `Issue` has a stable `code`,
a message, a severity and a `detail` with the measured values and the
thresholds they were compared with.

### Issue codes

| Code | Severity | Meaning |
|---|---|---|
| `order.repaired` | info | The text layer was reversed and was put back in logical order. |
| `order.lines_kept` | warning | Some lines could not be repaired with certainty and were kept as extracted. |
| `order.bidi_controls` | warning | The page looks reversed but contains explicit bidi embedding or isolate characters (U+202A–U+202E, U+2066–U+2069), which `fix_order` does not support; the page was kept as extracted. Remove them with `dhad.normalize(text, "quran-safe")`, then call `dhad.fix_order`. |
| `order.rebuilt_from_positions` | warning | Lines were rebuilt from glyph positions (experimental). |
| `order.uncertain` | warning | The order could not be determined; the text was kept as extracted. |
| `text.spaces_inserted` | info | Lost word spaces were restored from glyph positions. |
| `text.garbled_lines` | warning | Some lines are unreadable (replacement, unmapped or mis-decoded characters). |
| `text.unicode_map_errors` | warning | The extractor could not map many glyphs to characters. |
| `page.no_text_layer` | warning | The page has images but no text layer: it needs OCR. |
| `page.mostly_image` | warning | The page is mostly image with very little text. |
| `page.image` | info | The file is an image. |
| `page.too_large` | error | The page has more characters than `max_chars_per_page` and was not read. |
| `page.timeout` | error | Reading the page took longer than `page_timeout_s`. |
| `page.skipped` | error | The page was not read because a document limit was reached. |
| `page.error` | error | The reader failed on this page. |
| `ocr.applied` | info | The text was recognized with the OCR provider named in the message. |
| `ocr.low_confidence` | warning | The OCR engine was unsure of this page. |
| `ocr.suspect_numbers` | warning | The OCR text has dates that cannot exist (such as month 77 or year 6771): digits were probably misread, so check every number on the page. The text is not changed ([ocr.md](ocr.md#numbers-and-dates)). |
| `ocr.no_text` | warning | OCR found no text. |
| `ocr.not_available` | warning | An image file was loaded without `ocr=`. |
| `ocr.failed` | error | The OCR provider failed on this page. |
| `ocr.timeout` | error | Rendering or recognizing the page took longer than the limit. |
| `ocr.too_large` | error | The page or image is too large to render for OCR. |
| `ocr.unsupported_image` | error | The image format or header could not be read. |
| `ocr.skipped` | error | OCR stopped earlier in the document (a limit was reached or the provider is unavailable). |

### Thresholds

Defined in `dhad/io/verdict.py`. They are starting points, to be calibrated on
real documents in the benchmark.

| Rule | Threshold |
|---|---|
| A line is garbled if this share of its characters is U+FFFD, U+0000, private-use or a control character | 20% |
| ... or if it has no Arabic letters, but re-decoding it as Windows-1256 turns this share of its letters into Arabic (lines of at least 5 letters; Arabic decoded with the wrong code page, such as `ÇáÚÑÈíÉ`; French or German text is not affected) | 60% |
| The page needs OCR if this share of its lines is garbled (otherwise, with any garbled line, it is mixed) | 50% |
| A page with images and fewer non-space characters than this is mostly image | 20 |
| The page needs OCR if the extractor flagged this share of characters as badly mapped | 5% |

## How the order of a PDF page is decided

PDF producers store Arabic in different ways. What dhad saw on public PDFs from
five producers (December 2026):

* Word, Illustrator and web pages printed to PDF reached it in **logical order**.
* macOS (Quartz) output had the **letters reversed inside words**, with the word
  order kept.
* Chrome output was **jumbled**: neither logical nor a clean reversal.

So for each page dhad:

1. takes the text layer as extracted (pypdfium2);
2. runs `diagnose_order` on it, and if the page alone has too little evidence,
   on the whole document;
3. keeps it if it is logical (restoring lost word spaces, see below), unless
   it is damaged word by word (next section), or repairs it with `fix_order`
   if it is reversed
   with enough confidence (lines that cannot be repaired with certainty are kept
   as extracted, issue `order.lines_kept`);
4. only if neither is confident, rebuilds the lines from the positions of the
   glyphs on the page (issue `order.rebuilt_from_positions`, a warning). This
   step is **experimental**.

Rebuilding from positions groups glyphs into lines by baseline, puts them in
display order, chooses word boundaries from the gaps between glyphs, then
converts each line to logical order. Word boundaries:

* **Page-wide step (first choice).** Gaps are measured in each line's median
  glyph advance. If the page's gaps, widest first, fall by a clear step (the
  next gap at least 1.3 times narrower) within 25% of the page's count of space
  characters, every gap at or above the step is a word boundary. Chrome and
  LibreOffice put some spaces on the wrong line or leave them out, so the count
  per line is often wrong while the count for the page is close.
* **Per line (fallback).** Without such a step, each line takes its largest
  gaps, as many as there are space characters inside it, fewer where the gaps
  drop sharply in width.
* **Inside numbers.** A gap inside a number such as `4.2.2` or `1446/01/05` is a
  boundary only where the digits' boxes are as far apart as words, as in
  `100 200`.

Two things in the PDF text layer are put right before this:

* **Repeated cluster text.** A producer can draw one cluster with several
  glyphs and give its text once, in an ActualText span (seen in LibreOffice and
  Chrome output with Noto Naskh Arabic: damma, dots and body of «تُ»). With
  LibreOffice's PDFs, pdfium repeats that text for some of the span's glyphs
  (`تُتُطبق`). Where a later glyph of a span gives exactly the text its first
  glyph gave, it is left out, in the text layer too, with the line break or
  space pdfium put before it. Text inside form XObjects is left as pdfium gives
  it.
* **Cluster boxes and marks.** The characters of a span of one cluster get the
  box of the whole cluster, not of its dots alone. A mark that is not drawn over
  the letter before it in the text layer goes to the letter it is drawn over
  (`ينشُر` → `يُنشر` in Chrome output). Two brackets of the same direction around
one stretch (`)PORTAL)`, seen in Chrome output) are made a pair. On real pages the result is readable but **not exact**: word
spacing can be wrong (a space too many or too few), and brackets, diacritics
and dates can be misplaced. Treat such pages with care; the warning issue
marks them. Multi-column and rotated pages are not supported by this step:
their lines get mixed up.

### Text layers damaged word by word

Some text layers are in logical order overall but damaged word by word (seen
in PDFs from Word and other producers): some words are stored with their
letters reversed (`ةنيعلا` for `العينة`), brackets as their mirrored glyphs
(`)المصدر(`), marks detached from their letters (`ُم ّ فصلة`), and lam-alef
inside a word alef-first (`خالل` for `خلال`). dhad counts the first three in
the text layer (reversed-looking words, words that start with a closing or end
with an opening bracket, words that start with a mark; a word counts once). If
there are at least 3, and at least 0.5% of the page's Arabic words (a long clean
page has a few false alarms: `مثلا` looks reversed), it rebuilds the page from
glyph positions and uses the rebuilt text when:

* it has the same Arabic letters (within 2%) and about as many words (within
  10%): nothing was lost, joined or doubled;
* it has less than half as many damaged words. A rebuilt line with a Latin word
  next to a number has more than one reading; the text layer's own line is used
  when it has the same characters, and otherwise the line counts as damaged.

Pages set in columns keep their text layer, because rebuilding would join or
interleave the columns: most long lines have a gutter wider than 3 glyphs, or
an x-range that wide is empty on the whole page with text on both sides. The
issue `order.rebuilt_from_positions` gives both counts (`layer_defects`,
`rebuilt_defects`). `repair_order=False` turns this off with the rest of the
order repair.

### Lost word spaces

Some producers (seen in Word output) leave out the space character between
some words, so the text layer has words glued together. For pages whose text
layer is in logical order, dhad puts a space back where the gap between the
ink of two neighbouring characters is wider than a word gap (issue
`text.spaces_inserted`, with the number inserted and the threshold used). Turn
it off with `dhad.load(path, restore_spaces=False)`; it is independent of
`repair_order`. See DECISIONS.md, ADR-0026, and try it on your own files with
`python scripts/space_report.py FILE.pdf`, which prints a sample to check.

* The threshold is learned per page, from the gaps at the spaces the page does
  have: 90% of the 10th percentile, at least 0.12 of the font size.
* **Pages where gaps are not a reliable signal are left alone:** fewer than 8
  real spaces, a learned threshold above 0.35 of the font size (in many fonts
  the gap after letters such as ا or د inside a word is as wide as a word gap),
  or more new spaces than the page already has. On the PDFs dhad was tried on,
  only the Word output had spaces added; the others were left unchanged.
* A space is only inserted before a letter, and after a letter or punctuation,
  with an Arabic letter on at least one side (after punctuation only before an
  Arabic letter, so URLs, e-mail addresses and numbers like `1.5` are not
  split). Digits and Latin text are never split.
* Vowel marks count as part of their letter's box.
* After letters that do not join to the next one (such as ا د ر و), the gap
  inside a word is naturally wider, so 1.3 times the threshold is needed.
* If the result would differ from the text layer in anything but spaces, it
  is not used.

This is a heuristic. On the Word document it was developed on, the spaces it
added were almost always right, but many glued words remained, where the
producer left almost no gap. Check the issue on pages where exact spacing
matters.

## Limits and isolation

```python
dhad.load(path, limits=dhad.Limits(max_file_bytes=200 * 2**20, max_pages=5000, page_timeout_s=60))
```

| Limit | Default | When exceeded |
|---|---|---|
| `max_file_bytes` | 100 MiB | `ResourceLimitError` before the file is opened |
| `max_pages` | 2000 | `ResourceLimitError` after the PDF is opened (or the text file split at form feeds), before any page is read |
| `max_chars_per_page` | 100,000 | the page is skipped: verdict `needs_ocr`, issue `page.too_large` (error) |
| `page_timeout_s` | 30 s | the page is skipped: verdict `needs_ocr`, issue `page.timeout` (error); reading continues with a fresh worker |
| `max_consecutive_timeouts` | 3 | after this many timeouts in a row, the remaining pages are skipped (issue `page.skipped`) |
| `max_ocr_pixels` | 50,000,000 | a page is rendered for OCR at a lower resolution; an image file declaring more is not read (issue `ocr.too_large`) |
| `max_total_s` | 600 s | PDFs and OCR: the remaining pages are skipped (issue `page.skipped`); the time is shared by reading the text layers and, for pages that need it, the glyph positions. With `isolate=True`, opening the file, each page's time limit and each worker restart are cut to the time left, so the overrun is a few seconds; with `isolate=False` a slow page can overrun it |

By default (`isolate=True`) PDF pages are read in a separate Python process
(this interpreter, started with `-c` code that removes the working directory
from the import path first, so files there are never imported). A page that
takes too long is abandoned and a fresh process reads the next one; a crash of
the reader is reported as `page.error`, not as a timeout. No
`if __name__ == "__main__"` guard is needed. With `isolate=False` pages are read
in your process (faster for many small files), the page time limit is not
enforced (`max_total_s` is still checked between pages), and a crash of the PDF library would affect your program.

Text files are read in your process; `max_file_bytes`, `max_pages` and
`max_chars_per_page` apply to them. Limit values must be positive, finite
numbers.

dhad makes no network calls while loading and does not run scripts embedded in
documents. Parsing itself is done by PDFium (through pypdfium2); isolation
limits the damage of a slow or crashing page, but it is not a security sandbox:
the reader process has the same permissions as your program.

## What `load` does not do

* **No OCR unless you ask for it.** Pages that need it are marked `needs_ocr`;
  pass `ocr=` to recognize them (see [ocr.md](ocr.md)).
* **No normalization.** Apply `dhad.normalize(text, profile)`; all profiles but
  `quran-safe` also restore lam-alef ligatures that Word and macOS store
  alef-first (`fix_lam_alef_order`).
* **No layout analysis.** Multi-column pages, tables, headers and footers are
  read line by line as the extractor returns them.
* **Words glued together** are only separated on pages in logical order, by
  a heuristic (see "Lost word spaces"); on rebuilt or repaired pages they are
  not.
* Pages rebuilt from glyph positions (macOS and Chrome output, and text
  layers damaged word by word) are **experimental** and not exact: marks can
  land on the wrong letter, a word space can be lost or added (headings in
  another type size and pages without a clear step between word gaps and
  gaps inside words in particular), and lists of numbers or table rows can be
  spaced wrongly.
* Lam-meem ligatures stored meem-first by Word are not repaired (see
  DECISIONS.md, ADR-0024).
