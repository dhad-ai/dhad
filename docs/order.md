# Order repair

Many tools that extract text from PDFs emit Arabic in **visual order**: the
order in which glyphs appear on the page from left to right, instead of the
logical order in which the text is read and typed. The result looks reversed:
`ةيبرعلا ةغللا` instead of `اللغة العربية`. dhad detects this and repairs it.

```python
import dhad

d = dhad.diagnose_order(text)   # never changes the text
d.kind         # "logical", "reversed_line", "reversed_words", "reversed_letters" or "unknown"
d.confidence   # 0..1
d.reasons      # every count that went into the decision

fixed = dhad.fix_order(text)                        # repairs only if confidence >= 0.8
fixed = dhad.fix_order(text, min_confidence=0.6)    # accept weaker evidence
fixed = dhad.fix_order(text, kind="reversed_line")  # skip detection: you know what happened
fixed = dhad.fix_order(text, on_ambiguous="guess")  # also repair ambiguous lines (may be wrong)
```

`fix_order` **never repairs on weak evidence**: below `min_confidence` it
returns the text unchanged. Each line is either repaired or left exactly as it
was; an `OrderRepairWarning` reports lines left unchanged because their order
is ambiguous or could not be verified. Lines without Arabic letters are never changed.

## Many items of one document

Pipelines often hold a document as many short items (paragraphs from Docling,
elements from Unstructured, LangChain documents). One item alone rarely has
enough evidence, so `fix_order` leaves it unchanged. Pool the items instead:

```python
d = dhad.diagnose_order_many(items)      # one reading for the whole document
fixed = dhad.fix_order_many(items)       # list[str], same length and order
```

The contract is the same as `fix_order`: each item is either repaired or
returned unchanged, items without Arabic letters are never changed, and an
`OrderRepairWarning` counts what was left unchanged. An item whose **own** text
leans to logical order (more words that look logical than reversed; for word
order, its sentence punctuation) is kept, even if the document is reversed: a
correct heading among reversed paragraphs stays correct. If such items are a
minority, they are also left out of the pooled reading (`reasons` says how
many), so they do not weaken it. Items with no evidence of their own follow
the document.

**The items must come from one document.** Pooling items from different
documents is wrong: one may be reversed and another not.

## The three kinds of reversal

| Kind | What the tool did | Example (logical: `قرأ الطالب 3 كتب.`) |
|---|---|---|
| `reversed_line` | Emitted the line in display order, as naive PDF extraction does. Numbers and Latin words keep their left-to-right order; brackets are mirrored. | `.بتك 3 بلاطلا أرق` |
| `reversed_words` | Reversed the order of the words, but kept each word's letters. | `كتب. 3 الطالب قرأ` |
| `reversed_letters` | Reversed the letters inside each word, but kept the word order. | `أرق بلاطلا 3 بتك.` |

## How detection works

Every signal is simple, counted and reported in `reasons`:

1. **Letter order inside words.** For each Arabic word: the article `ال` (with
   an optional `و ف ب ك`) starts words in logical text and appears as `لا` at
   the end in reversed text; `ة` and `ى` only end words; `إ` and `آ` only
   start them; presentation forms have a fixed position (an initial form cannot
   end a word).
2. **Punctuation attached to words.** In logical text a comma or full stop
   follows a word (`كلمة،`); in visual order it comes first (`،ةملك`).
3. **Sentence punctuation at line edges.** Logical lines end with it; in
   reversed lines it appears at the start.

Counts become a confidence with the lower bound of a Wilson score interval
(one-sided 95%): a unanimous signal needs about 11 votes to reach 0.8 and 25
to reach 0.9, so short texts are deliberately left alone. If the letter signal
is close to a tie (confidence below 0.5, for example text dense in words such
as `مثلا` and `قليلا` that end in `لا`), it is ignored and punctuation decides.

## How repair works

* `reversed_line`: dhad runs its own implementation of the Unicode
  Bidirectional Algorithm (UAX #9) backwards, one line at a time, treating
  each line as a right-to-left paragraph. Because the algorithm is not always
  invertible, two candidate repairs are built and combined stretch by stretch
  until the result renders back to exactly the input line; lines with more
  than one possible reading are left unchanged (see Limitations). The implementation
  is checked against all 91,605 cases of the official Unicode conformance file
  (BidiCharacterTest.txt, Unicode 18.0) that contain no explicit embedding
  characters.
* `reversed_words`: the order of space-separated words is reversed; Latin
  words and numbers next to each other stay together in their own order.
* `reversed_letters`: the letters and marks of each Arabic word are reversed.

## Measured on generated text

Produced by `python scripts/order_calibration.py` (dhad 0.0.1a1 plus the
unreleased order module, Python 3.12.10, 2026-12-08), 400 generated texts per
case. `tests/order_fixtures.py` builds them from vocabulary written for dhad.
The **clean** generator mixes Arabic with Latin words and numbers but never puts
a number directly before a Latin word; the **hard** generator also inserts
bracketed Latin, currency, signs, ranges, units, e-mail addresses, URLs and
Arabic-Indic digits anywhere.

Whole texts, with the default settings:

| Case | Kind detected correctly | Fully repaired | Partly repaired (ambiguous lines kept) | Left unchanged | Texts with a wrong line |
|---|---|---|---|---|---|
| logical, 16 lines (must stay unchanged) | 400 | 400 | 0 | 0 | 0 |
| visual order, 16 lines | 400 | 21 | 379 | 0 | 0 |
| word order reversed, 16 lines | 400 | 170 | 0 | 230 | 0 |
| word order reversed, 30 lines | 400 | 399 | 0 | 1 | 0 |
| letters reversed, 16 lines | 400 | 400 | 0 | 0 | 0 |

"Partly repaired" means every line is either repaired or, if it is ambiguous,
left as it was. Word order needs more text: with 16 lines most texts are left
unchanged; with 30 lines almost all are repaired.

Visual-order lines, repaired one by one:

| Generator | Lines | Repaired correctly | Left unchanged: ambiguous | Left unchanged: unverified | Wrong | `guess` right on ambiguous lines |
|---|---|---|---|---|---|---|
| clean | 6400 | 5399 | 1001 | 0 | 0 | 1001 of 1001 |
| hard | 6400 | 3801 | 2599 | 0 | 0 | 1892 of 2599 |



These are **generated** texts, not real documents. Results on real PDFs will be
measured in the benchmark (Phase 7), against ground truth verified by the
maintainer.

## Limitations

* **A Latin word or a number next to another one** (`AI 2026`, `3.5 RAG`,
  `(RAG) PDF`, `OCR +966`) can come from more than one logical order: they all
  look the same in visual order. By default such a line is **left unchanged**
  and an `OrderRepairWarning` reports how many lines were kept. Known units
  are the exception: `20 MB`, `5 kg`, `3 GHz` are read number first, unless
  the unit has a number on each side (`20 MB 12:30`), which is ambiguous. With
  `fix_order(text, on_ambiguous="guess")` the "Latin, then number" reading is
  used instead; in the measurements above it was right on every ambiguous line
  of the clean set and on 1,892 of 2,599 of the hard set.
* **Lines that cannot be verified** (the repair does not render back to the
  input) are left unchanged and counted in the same warning.
* **Lam-alef ligatures already expanded by another tool.** If the extractor
  kept the ligature `ﻼ` as one character, repair is correct. If it already
  replaced it with the two letters lam and alef (in logical order inside
  otherwise visual text), the repaired word has them swapped (`سالم` instead
  of `سلام`). Run `fix_order` on raw extractor output, before any other
  normalization.
* **Lines without Arabic letters are never changed**, even a visual-order line
  holding only Arabic-Indic digits such as `٤-٣`.
* **Left-to-right paragraphs.** Each line is treated as a right-to-left
  paragraph. An English paragraph that quotes a few Arabic words is not
  handled correctly.
* **Explicit bidi controls** (U+202A–202E, U+2066–2069) are not supported by
  the `reversed_line` repair, which raises `OrderRepairError`; remove them
  first, for example with `dhad.normalize(text, "quran-safe")`.
* **`reversed_letters` assumes punctuation stayed in place.** A tool that
  reversed whole tokens, punctuation included, looks like visual order.
* **`reversed_words` needs sentence punctuation and about 30 lines**, because
  word order is judged from where full stops and question marks sit at line
  starts and ends. Colons do not count (labels and Q&A such as `س: ...` start
  lines with them). Shorter text is left alone unless you pass
  `kind="reversed_words"`.
* **Very long lines.** The search for a verified repair is capped at 64 trial
  renderings per line; a long line that needs more is left unchanged.
* Diacritics drawn as separate glyphs can come out of a PDF in an order that
  no string-based repair can fix; `dhad.load()` can rebuild such lines from
  glyph positions (experimental, see [load.md](load.md)).
