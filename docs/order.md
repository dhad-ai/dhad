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
```

`fix_order` **never repairs on weak evidence**: below `min_confidence` it
returns the text unchanged. Lines without Arabic letters are never changed.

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
  until the result renders back to exactly the input line. The implementation
  is checked against all 91,605 cases of the official Unicode conformance file
  (BidiCharacterTest.txt, Unicode 18.0) that contain no explicit embedding
  characters.
* `reversed_words`: the order of space-separated words is reversed; Latin
  words and numbers next to each other stay together in their own order.
* `reversed_letters`: the letters and marks of each Arabic word are reversed.

## Measured on generated text

Produced by `python scripts/order_calibration.py` (dhad 0.0.1a1 plus the
unreleased order module, Python 3.12.10, 2026-12-08): 400 generated texts per
case, 16 lines each, built by `tests/order_fixtures.py` from vocabulary written
for dhad.

| Case | Kind detected correctly | Repaired exactly | Left unchanged | Wrong output |
|---|---|---|---|---|
| logical (unchanged) | 400 | 400 | 0 | 0 |
| visual order (reversed_line) | 400 | 400 | 0 | 0 |
| word order reversed (reversed_words) | 400 | 387 | 13 | 0 |
| letters reversed (reversed_letters) | 400 | 400 | 0 | 0 |

These are **generated** texts, not real documents. Results on real PDFs will
be measured in the benchmark (Phase 7), against ground truth verified by the
maintainer.

## Limitations

* **Number followed by a Latin word.** `3.5 RAG` and `RAG 3.5` look identical
  in visual order, so the original cannot be recovered. dhad chooses the more
  common reading, Latin then number (`ISO 27001`, `Python 3.12`).
* **Lam-alef ligatures already expanded by another tool.** If the extractor
  kept the ligature `ﻼ` as one character, repair is correct. If it already
  replaced it with the two letters lam and alef (in logical order inside
  otherwise visual text), the repaired word has them swapped (`سالم` instead
  of `سلام`). Run `fix_order` on raw extractor output, before any other
  normalization.
* **Left-to-right paragraphs.** Each line is treated as a right-to-left
  paragraph. An English paragraph that quotes a few Arabic words is not
  handled correctly.
* **Explicit bidi controls** (U+202A–202E, U+2066–2069) are not supported by
  the `reversed_line` repair, which raises `OrderRepairError`; remove them
  first, for example with `dhad.normalize(text, "quran-safe")`.
* **`reversed_letters` assumes punctuation stayed in place.** A tool that
  reversed whole tokens, punctuation included, looks like visual order.
* **`reversed_words` needs sentence punctuation**, because word order is
  judged from where it sits. Text without it is left alone unless you pass
  `kind="reversed_words"`.
* Diacritics drawn as separate glyphs can come out of a PDF in an order that
  no string-based repair can fix; rebuilding lines from glyph positions is
  planned for `dhad.load()` (Phase 3).
