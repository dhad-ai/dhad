# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `fix_order_many(items)` and `diagnose_order_many(items)`: order repair for a
  document held as many items, with evidence pooled across them; items whose
  own text is logical are kept (docs/order.md).
- `load(ocr=...)`: an OCR'd page with dates that cannot exist (month 77, year
  6771: misread digits) gets the warning `ocr.suspect_numbers`; the text is not
  changed (docs/ocr.md, ADR-0036).

### Changed

- The `search` profile has a new step, `separators_to_ascii`: `٫` → `.`, `٬` → `,`,
  `٪` → `%`, so ASCII queries match Arabic numbers. Indexes built with the
  0.1.0a1 `search` profile should be rebuilt; a saved `Manifest` reports the
  difference (ADR-0034).
- `load()`: a PDF text layer in logical order but damaged word by word (words
  with reversed letters, mirrored brackets, detached marks) is rebuilt from
  glyph positions when that has less than half the damage; pages in columns
  keep their text layer (ADR-0033).

### Fixed

- `fix_order`: a known unit with a number on each side (`20 MB 12:30`) is now
  ambiguous; it was attached to the wrong number.
- `load()`, lines rebuilt from glyph positions: numbers separated by real spaces
  (`100 200`, `1, 2, 3`) keep their spaces; bracket pairs that Chrome maps
  inconsistently (`)PORTAL)`) are paired.
- `load()`: lines rebuilt from glyph positions no longer get word breaks inside
  numbers (`4.2.2`, dates) or inside words: spaces outside the line, and spaces
  around detached marks, no longer count as word breaks.
- `load()`, PDF: letters are no longer doubled where a producer wraps a cluster
  drawn with several glyphs in an ActualText span (LibreOffice: `تُتُطبق`); the
  span's text is taken once (ADR-0035).
- `load()`, lines rebuilt from glyph positions: a mark goes to the letter it is
  drawn over (`ينشُر` → `يُنشر`), and word breaks come from the page's gaps
  rather than from each line's count of spaces, which Chrome and LibreOffice
  get wrong (ADR-0035).

## [0.1.0a1] - 2026-12-10

Second alpha: loading files, order repair, OCR, token counting and chunking.
`normalize()` and `explain()` are stable; the rest of the API may still change.

### Added

- `dhad.ocr.nuqta()`: OCR with Nuqta-Arabic-OCR 4B (Apache-2.0; `"0.8b"` for speed)
  served by Ollama on your machine; on dhad's test pages it read Arabic-Indic
  digits far better than Tesseract, and it is much slower. A reply that loops on
  one phrase fails the page; if the server cannot be reached, OCR stops for the
  rest of the document (`ProviderUnavailableError`). No new dependency; dhad
  never downloads the model. Also `dhad.ocr.OllamaOcr` for other Ollama vision
  models. See `docs/ocr.md`.
- `bench/ocr/`: synthetic legal-style scans written for dhad and a script that
  measures OCR error rate and digit accuracy.
- OCR: `dhad.load(path, ocr=dhad.ocr.tesseract())` recognizes PDF pages without a
  usable text layer and image files, with Tesseract (new `dhad[ocr]` extra). The
  Arabic model is downloaded only with `allow_download=True` (pinned, SHA-256
  checked, logged). OCR'd pages have `source="ocr"` and issues `ocr.applied`,
  `ocr.low_confidence`, ...; any object with `name` and `recognize()` can be a
  provider. Image headers are checked against `Limits.max_ocr_pixels` before
  decoding. See `docs/ocr.md`.
- `dhad.chunk()`: split text or a loaded document into token-budgeted chunks at
  headings, paragraphs, sentences, then `؛`/`،` and spaces; never inside a word;
  chunks keep page numbers, source and heading. `Document.normalized()`. See
  `docs/chunking.md`.
- `dhad.tokens.counter()` and `dhad.tokens.report()`: count tokens with `"chars"`,
  tiktoken or Hugging Face tokenizers (new `dhad[tokens]` extra), offline unless
  `allow_download=True`; compare Arabic with an English baseline; cost only with
  a given price.
- `dhad.Manifest`: record the normalization steps, tokenizer and chunk budget of
  an index in JSON; `check()` flags queries normalized differently
  (`NormalizationMismatchWarning`); `normalize()` applies the index's settings.
- `dhad.load()`: PDF (with the new `dhad[pdf]` extra, pypdfium2), text and
  Markdown files to logical-order pages, each with a verdict (`ok`, `repaired`,
  `needs_ocr`, `mixed`, `empty`) and explained issues. Resource limits
  (`dhad.Limits`) and per-page timeouts in an isolated worker process. See
  `docs/load.md`.
- Word spaces lost from PDF text layers (seen in Word output) are restored
  from glyph positions on pages in logical order, with a per-page learned
  threshold (issue `text.spaces_inserted`, ADR-0026). Turn off with
  `load(restore_spaces=False)`.
- Pages whose text layer is jumbled are rebuilt from glyph positions
  (experimental, flagged with `order.rebuilt_from_positions`).
- `dhad.fix_order()` and `dhad.diagnose_order()`: detect and repair Arabic
  that other tools emitted in visual order, with reversed words or with
  reversed letters. Rule-based, explained in `OrderDiagnosis.reasons`, and
  never applied below `min_confidence` (default 0.8). Lines whose order is
  ambiguous are left unchanged and reported with `OrderRepairWarning`, unless
  `on_ambiguous="guess"`. See `docs/order.md`.
- `fix_lam_alef_order` normalization step (in `display`, `embedding`, `search`):
  restores lam-alef ligatures that PDF producers store alef-first, such as
  اإلصدار for الإصدار. It runs last in each profile, so `normalize` stays
  idempotent, and keeps the negation لا glued to a word (لاإله). Changes the
  output of those profiles: re-normalize indexes built with 0.0.1a1.
- Every error and warning class is importable from `dhad` (`dhad.InputError`,
  `dhad.ResourceLimitError`, `dhad.ProviderError`, ...).
- `dhad.load()` logs a warning naming how many pages need OCR and are left out
  of `doc.text`. Issue codes are listed in `docs/load.md`; a page whose text
  contains explicit bidi embeddings is kept as extracted with
  `order.bidi_controls` instead of failing the whole document.
- An implementation of the Unicode Bidirectional Algorithm for text without
  explicit formatting characters, checked against the official conformance
  tests.

## [0.0.1a1] - 2026-12-08

First alpha, to make dhad installable with working code. Only normalization is
included.

### Added

- `dhad.normalize(text, profile)` with four profiles: `display`, `embedding`,
  `search` and `quran-safe`. No default profile.
- Eleven named steps, each toggleable with `enable=` / `disable=`, run in one
  global order. Lossy steps are marked and documented.
- `dhad.explain()`: what each step changed, in linear time.
- `dhad.profiles()` and `dhad.steps()` to inspect profiles and steps.
- Presentation-form mapping from a table generated from the Unicode Character
  Database 18.0.0 (712 code points, 19 documented exceptions).
- Documentation: `docs/normalization.md`.

[Unreleased]: https://github.com/dhad-ai/dhad/compare/v0.1.0a1...HEAD
[0.1.0a1]: https://github.com/dhad-ai/dhad/compare/v0.0.1a1...v0.1.0a1
[0.0.1a1]: https://github.com/dhad-ai/dhad/releases/tag/v0.0.1a1
