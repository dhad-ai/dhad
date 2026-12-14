# Progress

Checklist for v0.1.0. `[x]` done, `[ ]` open. See DECISIONS.md for the why.

## Phase 0: Foundations

- [x] Name availability checked (PyPI, npm, GitHub); option 1 chosen (ADR-0001)
- [x] uv installed (0.13.13); dev tools approved as a batch (ADR-0005)
- [x] Scaffold: pyproject (hatchling, src/ layout, py.typed), errors.py, smoke tests
- [x] Quality config: ruff (incl. PLW1514 preview, bandit), mypy --strict, pytest, coverage
- [x] CI: lint+types+actionlint; test matrix 3 OS × py3.10–3.13; build; install wheel+sdist; runtime license check
- [x] pre-commit config; .gitattributes (LF, binaries); .gitignore (corpus/private/)
- [x] LICENSE (Apache-2.0), NOTICE, DECISIONS.md, IDEAS.md, docs/THIRD_PARTY.md, corpus/MANIFEST.yaml, CONTRIBUTING.md (minimal)
- [x] docs/DESIGN.md drafted
- [x] Fresh-reviewer subagent review; 10 should-fix + 6 nits addressed (ADR-0007 revision, ADR-0009, ADR-0010, DESIGN Q7–Q9)
- [ ] Maintainer review of docs/DESIGN.md (open questions Q1–Q6)
- [x] Repo public at github.com/dhad-ai/dhad; first CI run green: 28/28 jobs (run 47833903603, 2026-12-07)

## Phase 1: normalize

- [x] Plan (files: `_unicode/tables.py` + generator, `normalization/{steps,profiles,api}.py`; tests first)
- [x] Maintainer answers: Q1 search lossy on, Q7 no default profile, Q9 display strips stray controls only (ADR-0011)
- [x] Unicode tables generated from UCD 18.0.0 and pinned (712 mapped, 19 deliberate exceptions; ADR-0012, ADR-0016)
- [x] 9 steps + profile registry with one global order; enable/disable per call
- [x] explain() with per-step edits
- [x] Property tests: idempotency (profiles, single steps, random step sets), quran-safe, ZWNJ/ZWJ, explain chain
- [x] docs/normalization.md; every example is a test (tests/test_docs_examples.py)
- [x] Guard against invisible characters in source (ADR-0015)
- [x] Second fresh review: 9 findings fixed (ADR-0016); explain() linear (20k chars: 59 s -> 0.014 s)
- [x] Maintainer decision: search strips Uthmani recitation + pause marks (ADR-0017)
- [x] Public API frozen with maintainer sign-off (2026-12-07): normalize, explain, profiles, steps, StepChange, Change, StepInfo, ProfileError
- [x] KSGAAL set as primary reference for Arabic correctness (ADR-0018)
- [x] Verify docs' linguistic statements against KSGAAL standards / Riyadh Dictionary (sections 1 and 'دعم اللغة العربية في التطبيقات الحاسوبية' reviewed: no conflict, docs/STANDARDS_ALIGNMENT.md; corpus-building and specialized-dictionary sections reviewed too; remaining two sections out of scope, closed)
- [ ] Maintainer verifies the docs' Arabic examples by eye (docs/normalization.md)
- [x] Prepare 0.0.1a1 alpha: README (alpha, quickstart checked by test), CHANGELOG, release workflow (TestPyPI -> smoke test -> approved PyPI), RELEASING.md
- [x] Maintainer: PyPI + TestPyPI accounts, pending publishers, GitHub environments
- [x] 0.0.1a1 published 2026-12-08: TestPyPI -> smoke test on 3 OS -> PyPI (approved by maintainer); verified with a clean install from PyPI; GitHub pre-release created

## Phase 2: order repair

- [x] Plan: own UAX #9 (conformance-tested), rule-based detection, three repairs
- [x] Bidi tables generated from UCD 18.0.0 (class ranges, brackets, mirroring); byte-reproducible
- [x] `dhad.order.bidi`: 91,605/91,605 conformance cases pass (implicit subset); mutation-checked
- [x] `diagnose_order` / `fix_order` with confidence, reasons, `kind=` override
- [x] Round-trip property tests for all three kinds; contract: correct repair or unchanged on weak evidence
- [x] Calibration script + docs/order.md with measured numbers and limitations
- [x] Fresh review: 3 blockers + 4 should-fix + nits fixed (ADR-0021); 0 wrong lines on 12,800 generated visual lines
- [x] Maintainer approved the public API (fix_order with on_ambiguous, diagnose_order, OrderDiagnosis, OrderRepairWarning), 2026-12-08
- [ ] Maintainer: review docs/order.md examples by eye
- [x] Related-work research (docs/RELATED_WORK.md); pypdfium2 approved for Phase 3 (ADR-0022); qalam approved as benchmark baseline (ADR-0023)

## Phase 3: load and per-page verdict

- [x] pypdfium2 added as the optional `pdf` extra (ADR-0022)
- [x] Probe (Chrome-printed Arabic PDF, Noto Naskh Arabic OFL): pdfium's stored character order is jumbled even for a correct PDF, so rebuilding lines from glyph positions is required
- [x] Prototype: lines grouped by baseline gaps (Naskh raises glyphs within a line), clusters for marks and ligature parts, visual -> logical with the Phase 2 repair; 1 of 3 probe lines exact, 2 with word-spacing errors
- [ ] Word segmentation: Chrome's space characters are unreliable in count and position; needs a robust method and PDFs from several producers
- [x] Real public PDFs in corpus/private (git-ignored, never committed), chosen with the maintainer: Ministry of Justice (Word 2016, InDesign CS5.5 and 2022, iLovePDF web print), HRSD guide (macOS Quartz), AI ethics principles (Illustrator)
- [x] Finding: Word, Illustrator and web-print PDFs store correct logical order (diagnose_order: logical, 0.96-0.98); position-based rebuild made them worse. macOS Quartz stores letters reversed inside words with word order kept (diagnosed reversed_letters, but only 0.41: Quartz also reverses punctuation and numbers inside tokens). Chrome stores a jumbled order.
- [x] Strategy (replaces geometry-first): stored text -> diagnose_order -> keep if logical, fix_order if reversed with confidence, rebuild from glyph positions only when the stored order is jumbled
- [x] `fix_lam_alef_order` step, approved by the maintainer (ADR-0024); 152 repairs on 20 pages of a Word PDF
- [x] Word PDFs: missing word spaces restored from glyph gaps, with a per-page learned threshold; pages where gaps are unreliable are left alone (ADR-0026, `scripts/space_report.py`: 416 spaces on pages 4-20 of the Word PDF, 0 on the five other documents). Toggle: `load(restore_spaces=False)`
- [ ] Word PDFs: lam-meem ligature stored meem-first (not fixable by rule); glued words the gaps cannot show (recall is partial)
- [ ] Quartz: punctuation and numbers reversed inside tokens (reversed_letters repair and confidence). Postponed by the maintainer; position rebuild is labelled experimental and will be reported separately in the benchmark
- [x] load(), Limits, worker-process timeout, verdicts, pipeline tests on synthetic pages, integration tests, docs/load.md (ADR-0025)
- [x] Fresh review: 3 blockers (working-directory code ran in the worker; unbounded memory per page; pages called repaired without change) and should-fixes fixed, with tests that fail without the fixes
- [x] Second review of the fixes: marks moved the gap in space restoration; no separate toggle; total time not bounded (now `max_total_s`, `page.skipped`); license exception keyed on the reviewed version; all fixed
- [x] Maintainer sign-off (2026-12-08): pypdfium2's bundled licenses on musllinux (libgcc/libstdc++ under the GCC Runtime Library Exception) and FreeType (FTL); rebuild from glyph positions reported as a separate "experimental" row in the benchmark (ADR-0028)

## Phase 4: chunk and tokens

- [x] Maintainer decisions: `tokens` extra with tiktoken and Hugging Face tokenizers (ADR-0027); Q8: tokenizer required, offline unless `allow_download=True`
- [x] Plan (tests first, all offline with tiny in-memory tokenizers)
- [x] `dhad.tokens.counter()`: "chars", tiktoken, Hugging Face (hub id, tokenizer.json, objects), any TokenCounter; offline guard (tiktoken read_file replaced in the loading thread, URLs only; HF local_files_only first); downloads logged; `fallback="chars"`
- [x] `dhad.chunk()`: headings (Markdown, outside code fences), paragraphs, pages, then sentences / ؛ / ، / spaces; never inside a word; page spans; whole-unit overlap within a section; galloping + binary search (tokenizer work about 19x the input on the worst case, was about 1,300x)
- [x] `Document.normalized()`, `Chunk`
- [x] `dhad.tokens.report()` with an Arabic-English sample written for dhad; cost only with a given price
- [x] `dhad.Manifest`: resolved steps, tokenizer, budget; JSON save/load (strict); `check()` (steps, language, tokenizer; version as info), `normalize()`
- [x] docs/chunking.md (every example runs in tests); README, CHANGELOG, STANDARDS_ALIGNMENT, DESIGN Q8
- [x] End-to-end check with real tokenizers (opt-in download into a scratch cache, not in CI): o200k_base, cl100k_base, bert-base-multilingual-cased
- [x] Fresh review: 6 should-fix (heading over budget, quadratic counting, loose tiktoken license exception, empty-steps manifest, global tiktoken patch, fake headings in code) and nits, all fixed with tests
- [x] Maintainer (2026-12-08): Arabic of the parallel sample approved; Phase 4 API approved (ADR-0028)

## Phase 5: OCR provider

- [x] Measured Tesseract, RapidOCR, MinerU and QARI-OCR on Arabic pages (informal); maintainer chose Tesseract via tesserocr for `dhad[ocr]`, model by opt-in download (ADR-0029); MinerU as an optional adapter; LightRAG for Phase 6
- [x] Plan (written before code; OCR only for pages that need it; worker isolation; pixel limits)
- [x] `dhad/ocr/`: `OcrProvider` protocol, `OcrImage`, `OcrResult`; `dhad.ocr.tesseract()` with pinned `ara.traineddata` (SHA-256), cache folder, opt-in logged download; image header reader (PNG, JPEG, GIF, BMP, TIFF, WebP) for pixel limits
- [x] `load(path, ocr=...)`: PDF pages with verdict needs_ocr and image files; built-in provider runs in the worker; custom providers get rendered pixels; same verdict rules; `source="ocr"`; issues `ocr.applied`, `ocr.low_confidence` (below 80), `ocr.no_text`, `ocr.failed`, `ocr.timeout`, `ocr.too_large`, `ocr.unsupported_image`, `ocr.skipped`; `Limits.max_ocr_pixels` (ADR-0030)
- [x] Tests: fake provider for every path; real Tesseract on a committed image of dhad's own text (image file and PDF), run in a new CI job that downloads the pinned model and fails if it is missing
- [x] Real scans from corpus/private (4 public documents): body text mostly readable, stamps add noise, digits and dates often misread (shown to the maintainer, not committed)
- [x] docs/ocr.md (examples run in tests), docs/load.md, README, CHANGELOG, THIRD_PARTY (tesserocr bundled libraries, model, fixture)
- [ ] MinerU adapter: moved to Phase 6 with the other integrations (IDEAS.md)
- [x] Fresh review: blocker (a GIF's header does not bound its frames; GIF and animated WebP now refused) and 6 should-fix (CI job could skip, numbers in docs, time limits overstated, OCR pass ignored consecutive timeouts and failed restarts, rendering memory not capped (documented; IDEAS), broken table) plus nits, all fixed
- [ ] Maintainer: approve the Phase 5 API; verify OCR output on real scanned pages from corpus/private

## Phase 5b: OCR quality (added by the maintainer, 2026-12-08)

Goal: better text from real scans (legal and government documents), measured before and after.
(a) improve the built-in Tesseract path; (b) an optional provider for
`bakrianoo/arabic-legal-documents-ocr-1.0` (Abu Bakr Soliman; Gemma-3-4B fine-tune for Arabic legal scans).

- [ ] Plan (below), then tests first
- [x] (a1) Done: bench/ocr/ (make_pages.py, evaluate.py, vlm_run.py). Baseline and tries (scratch, not published): Tesseract `ara` best misreads most Arabic-Indic digits even on clean pages (ASCII digits are read well); ara+eng, script/Arabic and a digit-only re-read were not better; bidi marks Tesseract adds are removed by dhad's `strip_bidi_controls`
- [x] (b) First VLM runs on Kaggle (private notebooks, synthetic pages only, 2026-12-09; numbers in scratch, not published): bakrianoo/arabic-legal-documents-ocr-1.0 about half Tesseract's error rate but rewrites dates (day/month/year, drops zeros) and invents some digits; Nuqta-Arabic-OCR 0.8B (Apache-2.0, Qwen3.5 base) near-exact text and digits, about 80 s/page on a T4 with plain transformers; Nuqta 4B ran out of GPU memory on one T4 (to retry)
- [x] Maintainer (2026-12-09): "choose what is best for a library used by thousands; don't over-engineer it": `dhad.ocr.nuqta()` through Ollama, Tesseract stays the default (ADR-0031)
- [x] `dhad.ocr.nuqta()` / `OllamaOcr`: stdlib HTTP, no proxy, each page logged, stops when unavailable (`ProviderUnavailableError`), bounded replies; verified end to end with real Ollama on Kaggle CPU; fresh review fixes applied
- [x] Real scans (maintainer approved a private Kaggle notebook, 2026-12-10): 0.8B invented text on real pages; 4B read them well; maintainer verified one page and confirmed the date order is the page's own. Default is now 4B; loop guard added (ADR-0031 addenda)
- [ ] Phase 7: a committed real-page measurement with maintainer-verified text
- [ ] (a1, original plan) Measurement first: `scripts/ocr_eval.py` on synthetic "scanned" pages written for dhad (legal-style text with Hijri dates, decree numbers, article numbers; Noto Naskh Arabic, OFL; rendered with Edge, then degraded: noise, blur, slight rotation, a stamp overlay). Reports character error rate overall and on digits/dates separately, seconds per page. Real pages from corpus/private are shown to the maintainer only; real-page ground truth only if the maintainer verifies it
- [ ] (a2) Image preparation before Tesseract as named, toggleable steps (contrast stretch, as recommended on the bakrianoo model card; binarization), kept only where the measurement shows a gain
- [ ] (a3) Digits and dates: a second pass on low-confidence words that contain digits; Latin runs re-read with `eng` (IDEAS.md)
- [ ] (a4) Stamp and logo noise: use per-word confidences to report (not silently drop) noise; any removal is a named step, off unless measured safe
- [ ] (b0) Gemma Terms of Use and Prohibited Use Policy read and summarized for the maintainer (not yet read: fetch was blocked)
- [ ] (b1) Maintainer decisions: how dhad runs the model (local OpenAI-compatible server vs. transformers extra); where it is measured (this machine could not run a 2B VLM)
- [ ] (b2) Provider + prompt for full page text (the card's prompt returns JSON details, not the full page); compared with Tesseract on the same pages: error rate, seconds per page, memory
- [ ] Docs (docs/ocr.md), CHANGELOG, fresh review, maintainer sign-off

## Release 0.1.0a1 (2026-12-10)

- [x] Release review (correctness/security, new-user experience, packaging) and fixes: bidi controls no longer abort load(); limits for text files and NaN/bool; linear-time chunk patterns; tokenizer truncation/padding; error classes exported; issue-code table in docs/load.md (test-checked); lam-alef step runs last (ADR-0024 amendment)
- [x] Fresh reviewer: no blockers; should-fix items fixed
- [x] Maintainer approved: version 0.1.0a1, the API added in Phases 5/5b, the lam-alef behaviour change, keeping `dhad[ocr]` with libjbig (GPL-2.0-or-later) in the tesserocr Linux wheels documented in docs/THIRD_PARTY.md
- [x] Published: TestPyPI -> smoke test on 3 OS -> PyPI (maintainer approved the pypi environment); verified with a clean install from PyPI; GitHub pre-release created
- [x] Post-release direction: benchmark first, then a number/date integrity check if the benchmark shows the need (ADR-0032)

## Phase 6: benchmark (moved before integrations, ADR-0032)

Plan. One command, `python bench/run.py`, writes every number with the dataset, versions and date next to it.
- [x] (m0) bench/metrics.py: CER, WER, number recall, BM25, recall@k (tested; bench/ocr uses it)
- [x] (d0) Sources approved by the maintainer: GASTAT, Saudi laws/official documents (Copyright Law Art. 4), World Bank CC BY items, KITAB-Bench download-only (ADR-0032)
- [x] (d) 20 pages from 15 documents in bench/dataset.json (11 born-digital, 9 scanned), download only (maintainer's choice), URL, license and sha256 per file
- [x] (t0) 20 drafts transcribed from page images only (bench/out/review, not committed); transcription rules in bench/truth/README.md
- [ ] (t) Ground truth: page text verified by the maintainer (never generated from dhad's output); questions with known answer pages for retrieval
- [x] (t1) Trial run on the unverified drafts (`--truth bench/out/review`, output marked DRAFT, numbers not citable). Runner gained `--truth`, `--questions`, `--tessdata` and the `dhad+display` system (load + lossless "display" profile). Defects it surfaced in dhad, to confirm on verified truth (Phase 6b candidates):
  - rebuilt order (`order.rebuilt_from_positions`) splits dotted numbers (4.2.2 -> "2. 4.2"), inserts spaces inside words, swaps letters
  - brackets not mirrored in RTL text from the text layer (")المصدر")
  - punctuation lands on the wrong side of numbers (",2022" ".2.11")
  - combining marks detached from their letters or moved to another word (tanween, shadda, damma)
  - lam-alef stored alef-first inside words (خالل for خلال) is left alone by design (ADR-0024); it is the largest single error class on GASTAT/World Bank pages, and not fixable by rule (سالمة / سلامة are both words)
  - source defects shared by both systems: kashida stored as extra alefs (مساااح), glyph mapped to the wrong letter (الرياو)
  - Tesseract `ara` misreads most Arabic-Indic digits on the BOE scans (as in Phase 5b)
  - open: whether running headers and page numbers belong in the truth (drafts are not consistent)
- [ ] (m1) Extraction: CER and word error rate of the page text per tool (dhad.load, plain pypdfium2, related tools run in their own environment with pinned versions)
- [ ] (m2) Numbers, dates and amounts reproduced exactly (share of the ground truth's numbers found intact)
- [ ] (m3) Retrieval: recall@k for the questions, BM25 (pure Python, no model download) with and without dhad's normalization and chunking
- [ ] (m4) Cost: seconds per page and peak memory
- [ ] (r) docs/BENCHMARK.md: results, method, limitations; related tools credited, never disparaged; fresh review; maintainer sign-off

## Review of 0.1.0a1 (maintainer, 2026-12-14)

- [x] Fixture tests/data/review/regulation_16.txt; Chrome PDF + make_pdfs.py (versions recorded)
- [x] Reproduced: fix_order whole text 16/16, each line alone 0/16, pooled kind 16/16, forced kind reverses a logical heading; search profile keeps ٫ ٬ ٪
- [x] Chrome PDF: 104/148 Arabic words intact (70%), no duplicated characters
- [x] (1) fix_order_many / diagnose_order_many (maintainer approved 2026-12-14): 16/16 on the fixture, mixed batch keeps the 3 logical items, property tests
- [x] (2a) Duplicated letters in LibreOffice PDFs (LibreOffice 26.8.3.1): root cause is pdfium repeating an ActualText span's text for later glyphs of a multi-glyph cluster (damma, dots, body of «تُ»); each span's text is now taken once (ADR-0035). Invariant tests: the text layer and the loaded page have exactly the truth's characters. LibreOffice Arabic words intact 95/148 -> 100/148 from this fix alone
- [x] (2b) Word segmentation (ADR-0035): cluster spans get the box of all their glyphs, stray marks go to the letter under them, word gaps from a page-wide step near the page's space count (the per-line counts were wrong both ways). Arabic words intact: Chrome 100/148 -> 147/148, LibreOffice 95/148 -> 148/148 (scratch measurement; tests assert >= 95%). Benchmark page by page before/after (provisional truth, OCR off): no page worse, five slightly better
- [x] (2c) LibreOffice PDF fixture committed; make_pdfs.py keeps the other tool's VERSIONS line; tests and CI need neither tool
- [x] Fresh review of 2a-2c: blocker (nested ActualText spans lost letters: now innermost span, and only identical text is dropped) and should-fix (generated line breaks and doubled spaces left by dropped repeats; a false step near the gap floor; dedup depended on cluster spans elsewhere on the page) fixed with tests that fail without the fixes
- [x] (2d) reportlab 5.1.3 + arabic-reshaper 3.1.0 + python-bidi 0.6.12 (scratch env, approved; nothing committed): pdfium returns the Arabic in logical order but number and Latin runs keep visual-order edges (%87, .2026, "(PORTAL ("); the page is judged logical and kept. Same class as the Phase 6 trial's punctuation-side defect (Phase 6 (t1)); tracked there for Phase 6b. Harakat are lost by arabic_reshaper's default delete_harakat, not by dhad
- [x] (3) separators_to_ascii in the search profile (approved; ADR-0034, CHANGELOG, Manifest mismatch test)
- [x] ADR-0033 (load() rebuilds damaged text layers): maintainer approved 2026-12-14

## Phase 6b: number and date integrity check (only if Phase 6 shows the need)
- [x] Measured (OCR on, tessdata_best, provisional truth): numbers intact on text-layer pages (one exception: list markers 1-3 lost on portfolio p6); on the BOE scans Tesseract misreads most Arabic-Indic digits, up to every number on a page
- [x] Plan approved by the maintainer (2026-12-14): report, never correct. `ocr.suspect_numbers` on OCR'd pages with dates that cannot exist (dhad/io/dates.py, ADR-0036, docs/ocr.md "Numbers and dates"); calibrated: no warning on the truth texts or on 293 dates in private text layers; all 4 OCR'd pages with marked dates flagged
- [x] Fresh review: no blocker; should-fix fixed (a marker followed by tatweel, harakat, Persian/Urdu letters or digits no longer counts; day and month at most two digits; calibration numbers in ADR-0036 labelled internal), nits fixed (bidi isolates around the marker, softer message, more tests)
- [ ] Open: list markers lost on portfolio p6 (text layer); punctuation on the wrong side of numbers (Phase 6 t1, review 2d)

## Phase 7: integrations and CLI
- [ ] not started

## Phase 8: docs, demo, community files
- [ ] not started

## Phase 9: release preparation
- [ ] not started
