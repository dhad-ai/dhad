# Decisions (ADR log)

Short records: decision, alternatives, reason. Newest at the bottom.

## ADR-0001: Name: `dhad` on PyPI, `dhad-ai` on GitHub and npm (2026-12-07)

- **Decision:** PyPI distribution and import name `dhad`. GitHub org `dhad-ai`, repo `dhad-ai/dhad`. npm scope `@dhad-ai`. The maintainer creates the GitHub and npm orgs from their personal account.
- **Availability check (2026-12-07):** PyPI `dhad` free (404). npm unscoped `dhad` taken. npm scope `@dhad` taken (org/user exists, no public packages). GitHub user `dhad` taken. `dhad-ai` free on PyPI, GitHub and npm.
- **Known look-alikes** (avoid confusion in docs and search):
  - npm `dhad`: "Arabic Programming compiler", MIT, v1.0.0, 2016.
  - `maljefairi/dhad`: Arabic programming language, MIT; README says `pip install dhad-lang` (that name was not on PyPI at check time).
  - `tahaalrowaily/dhad`: volunteer AI agents for Arabic language and heritage work, MIT.
  - `hasanalaaa/dhad`: no description, AGPL-3.0. Do not read or copy its code.
  - Also seen: `daadturki1/Dhad` (a dataset), GitHub user `DHad`.
- **Alternatives:** `dhadlib` everywhere; `dhad-text` / `dhad_text`.
- **Reason:** keeps `pip install dhad` / `import dhad` exactly as planned; only the repo URL differs.
- **Name claim:** no placeholder upload. At the end of Phase 1, prepare a real `0.0.1a1` alpha (working, tested `normalize()`, README marked alpha). Publish only with explicit approval.

## ADR-0002: License Apache-2.0 with NOTICE (2026-12-07)

- **Decision:** Apache-2.0 (official text from apache.org), NOTICE copyright "The dhad Authors". Both ship in the wheel via `license-files`.
- **Alternatives:** MIT (no patent grant), MPL-2.0.
- **Reason:** given by the brief; the patent grant matters to companies adopting it in production.

## ADR-0003: Build with hatchling, manage with uv, src/ layout (2026-12-07)

- **Decision:** hatchling backend, version in `src/dhad/_version.py`, `uv.lock` committed, dev tools in a PEP 735 `[dependency-groups] dev` (not an extra, so they never appear in published metadata).
- **Alternatives:** setuptools; poetry; hatch-vcs for git-derived versions.
- **Reason:** given by the brief. A static version file is simplest and works from an sdist without git.

## ADR-0004: Pure-Python core, zero runtime dependencies (2026-12-07)

- **Decision:** `dependencies = []`. Anything else lives behind extras, each approved one by one.
- **Reason:** hard rule; makes `pip install dhad` trivial to audit and install everywhere.

## ADR-0005: Dev-only tools approved as a batch (2026-12-07)

- **Decision:** ruff, mypy, pytest, hypothesis, pytest-cov, pip-licenses, pre-commit, actionlint are approved as dev-only and are not distributed. Listed in docs/THIRD_PARTY.md. Runtime dependencies still need approval one by one.

## ADR-0006: CI pins third-party actions by commit SHA (2026-12-07)

- **Decision:** every `uses:` is pinned to a full commit SHA with the tag as a comment. actionlint is downloaded at a pinned version.
- **Alternatives:** tag pins (`@v7`).
- **Reason:** a moved tag cannot silently change what CI runs. Cost: updates are manual (Dependabot for actions can be added later; see IDEAS.md).

## ADR-0007: License check scans runtime dependencies only (2026-12-07)

- **Decision:** `scripts/check_runtime_licenses.py` builds a fresh venv, installs only the built wheel (plus extras once they exist), and runs pip-licenses 6.0.1 against it from outside (`--python`), with an allowlist of MIT, BSD, Apache-2.0, ISC and PSF variants.
- **Alternatives:** scan the dev environment (fails on MPL-2.0 hypothesis and pathspec, which are dev-only); install pip-licenses into the scanned venv (pollutes the result with pip-licenses' own dependencies).
- **Reason:** only what we distribute matters for users.
- **Revision (same day, after review):** pip-licenses' own `--allow-only` passes a package if *any one* of its `;`-separated licenses is allowed (verified by the reviewer: "Artistic License; GPL; GPLv2+" passed). The script now reads pip-licenses' JSON and requires *every* part to be allowed, with a reviewed per-package `EXCEPTIONS` dict for justified cases. Unit-tested in `tests/test_license_check.py`. SPDX compound expressions (`A OR B`) are not parsed and fail until added on purpose after review.

## ADR-0008: Enforce explicit encoding with ruff PLW1514 (preview) (2026-12-07)

- **Decision:** enable `PLW1514` via `preview = true` + `explicit-preview-rules = true`, so no other preview rule is turned on. Verified with a canary file that `Path.read_text()` without encoding is flagged (ruff 0.17.6).
- **Also:** `PYTHONUTF8=1` in CI and in contributor docs; `.gitattributes` forces LF; tests never depend on printing Arabic.
- **Reason:** Windows defaults to a legacy code page; a missing `encoding=` silently corrupts Arabic.
- **Also:** ruff's RUF001–003 ("ambiguous unicode character") are ignored project-wide, because Arabic in strings, docstrings and comments is intentional here.

## ADR-0009: Test-install the built artifacts, not just the source tree (2026-12-07)

- **Decision:** CI builds the sdist and wheel once, then installs each into a clean venv on 3 OSes × Python {3.10, 3.13} and runs the test suite against the installed package (asserting it was imported from site-packages).
- **Alternatives:** the full 3×4 matrix for install too.
- **Reason:** catches packaging mistakes (missing py.typed, missing files) at the lowest and highest supported versions; the full 3×4 matrix already runs from source.
- **Also:** the install jobs install test tools from `uv.lock` (`uv export`), not unpinned. One extra job (Windows, py3.13, wheel) runs with `PYTHONUTF8=0`, the Windows default most users have, because PLW1514 does not cover everything (e.g. `subprocess(..., text=True)`, console output).

## ADR-0010: mypy runs on the full matrix and on scripts/ and tests/ (2026-12-07)

- **Decision:** `mypy --python-version <matrix version>` runs in every test-matrix cell; `files = ["src", "scripts", "tests"]`.
- **Reason:** OS- and version-specific typing issues (e.g. `sys.platform` branches) would otherwise only be checked on ubuntu/3.12.
- **Also:** hatchling ≥ 1.27 is required for the PEP 639 `license` / `license-files` form we use (the hatchling changelog shows `license-files` became a plain glob array in the 1.26 line, with License-Expression fixes in 1.27).

## ADR-0011: Maintainer answers to DESIGN Q1, Q3, Q7, Q9 (2026-12-07)

- **Q1 (maintainer):** `search` turns on `strip_harakat` and `unify_alef` (lossy, documented, each can be disabled). ة→ه, ى→ي and hamza dropping stay off in every profile.
- **Q7 (maintainer):** `normalize()` has no default profile. Calling it without one raises `ProfileError` whose message lists the profiles. (Implemented as `profile: str | None = None` so the runtime message can list choices; static checkers therefore do not flag the omission. Noted in the API-freeze proposal.)
- **Q9 (maintainer):** `display` removes only *stray* bidi controls; `embedding` and `search` remove all of them.
  - Engineering definition of "stray" (judgment call): only controls that provably have no effect under UAX #9: a PDF with no matching embedding initiator (ignored by rule X7, then removed by X9), an embedding initiator immediately followed by its matching PDF (an empty embedding), and runs of the same implicit mark (LRM LRM → LRM). Unmatched PDIs, unmatched initiators and empty isolate pairs are kept, because they can change how neighbouring characters display.
- **Q3 (engineering):** pin Unicode tables generated from UCD **18.0.0** (`UnicodeData.txt`, sha256 `0736451d…08950`) by `scripts/gen_unicode_tables.py`, committed with version and hash. Python's `unicodedata` is 13.0 on 3.10 and 15.x on 3.12–3.13, so using it at runtime would give different output per Python version.

## ADR-0012: Presentation-form mapping rule (2026-12-07)

- **Decision:** map a code point in FB50–FDFF or FE70–FEFF iff its UCD decomposition is positional (`<isolated>`, `<initial>`, `<medial>`, `<final>`), its general category is Lo, and the decomposition contains no U+0020. UCD 18.0.0: 714 mapped. Deliberately unmapped: 16 with a space (spacing harakat forms FE70…, shadda ligatures FC5E–FC63, phrase ligatures FDFA/FDFB) and U+FDFC RIAL SIGN (Sc). Code points with no decomposition (FEFF, FD3E/FD3F, symbols, noncharacters) are untouched.
- **Alternatives:** blanket NFKC (expands FDFA into a phrase, turns the rial sign into letters, touches non-Arabic text).
- **Reason:** derived from data, testable, no surprises.

## ADR-0013: `strip_harakat` character set (2026-12-07)

- **Decision:** remove U+064B–0652 (fathatan … sukun, incl. shadda) and U+0670 (superscript alef). Keep U+0653–0655 (maddah, hamza above/below: removing them is hamza dropping, a separate lossy step), U+0656–065F (marks mostly for other languages) and the Quranic annotation marks U+06D6–06ED.
- **Status:** engineering proposal, **to be verified by the maintainer**.

## ADR-0014: Subpackage named `normalization`, not `normalize` (2026-12-07)

- **Decision:** the implementation lives in `dhad.normalization`; `dhad.normalize` is the function.
- **Reason:** a subpackage and a function with the same name on the `dhad` namespace shadow each other depending on import order.

## ADR-0015: No invisible characters in Python source (2026-12-07)

- **Decision:** Python files must not contain bidi controls, zero-width characters, combining marks or other invisible code points; write them as Unicode escape sequences instead. Enforced by ruff PLE2502/PLE2510-2515 and by `scripts/escape_invisible.py --check` (pre-commit and CI). Visible Arabic letters in strings and comments are allowed.
- **Reason:** invisible characters make source display differently from what runs ("Trojan Source", CVE-2021-42574), and an Arabic text library handles exactly these characters. Found when the editor tooling turned escapes into literal characters during Phase 1.

## ADR-0016: Phase 1 review fixes (2026-12-07)

- **Quranic stop signs:** U+FDF0/FDF1 ("... USED AS KORANIC STOP SIGN") are not mapped; they are pause marks, not words. Generator rule: names containing "STOP SIGN" are excluded. Now 712 mapped, 19 exceptions.
- **Stray bidi controls and newlines:** a control is removed only if it has no effect both when newlines separate paragraphs (plain text, UAX #9) and when they are whitespace (HTML, Markdown). Single linear pass; also correct past UAX #9's depth limit of 125 (tested at 130).
- **`unify_alef`:** also handles canonical (NFD) order, where harakat come before hamza (alef, fatha, hamza above). Harakat are kept. The earlier test that expected that spelling to be left alone was wrong and was changed.
- **`explain()`:** each step reports its own edits in one linear pass (no `difflib`); offsets refer to the step's input; adjacent edits are merged. 20,000 characters: 59 s before, 0.014 s after.
- **`enable`/`disable`:** a bare string raises `TypeError` instead of being split into characters.
- **Generator:** emits lowercase escapes, so its output is byte-identical to the committed (ruff-formatted) file; a reverse test checks nothing selectable is missing.

## ADR-0017: Quranic marks in the search profile (2026-12-07, maintainer decision)

- **Decision (maintainer):** `search` removes Uthmani recitation marks and Quranic pause marks, as two separate, lossy, toggleable steps, so Uthmani text matches plain spelling. `quran-safe` is unchanged.
  - `strip_quranic_recitation_marks` (16): U+06DC, 06DF, 06E0, 06E1, 06E2, 06E3, 06E4, 06E5, 06E6, 06E7, 06E8, 06ED, 08F0, 08F1, 08F2, 08F3.
  - `strip_quranic_pause_marks` (9): U+06D6-06DB, 06EA, 06EB, 06EC.
  - Kept: U+06DD end of ayah, U+06DE rub el hizb, U+06E9 place of sajdah (symbols, not marks); U+08CA-08EF and U+08F4-08FF (marks for other languages).
- **Open:** the maintainer reviewed the list from UCD names and uses; the exact use of U+06E8 (small high noon) was flagged as uncertain by the engineer.

## ADR-0018: Primary reference for Arabic correctness (2026-12-07, maintainer decision)

- **Decision (maintainer):** the King Salman Global Academy for Arabic Language is the primary reference for Arabic linguistic correctness: its Arabic Computational Linguistics Standards (published 2026-11-26, https://ksaa.gov.sa/ar/standards/computational-linguistics) and the Riyadh Dictionary of Contemporary Arabic (https://dictionary.ksaa.gov.sa/). Unicode stays the reference for code points; Quranic orthography choices stay with the maintainer (ADR-0017).
- **Wording rule:** dhad cites the Academy as its reference and never claims affiliation or endorsement. The dictionary's terms (section 7.3) require naming "معجم الرياض للغة العربية المعاصرة" and the Academy when its content is used.
- **Status:** verification of the existing linguistic statements against the standards is pending: the standards' detailed text, the book (https://library.ksaa.gov.sa/index/book/429) and the dictionary entries are rendered by JavaScript and could not be read by the engineer's tools on 2026-12-07. Docs say so explicitly.
- **Update (2026-12-07):** the maintainer supplied a PDF print of the standards page. It contains only the first of six sections, "معايير بناء المنصات الرقمية لتعليم اللغة العربية لغة ثانية" (110 detailed standards on e-learning platforms: content, assessment, AI in learning, accessibility, security). None concerns text normalization or encoding, so it neither confirms nor contradicts dhad's steps. The relevant sections still to review: "معايير دعم اللُّغة العربية في التطبيقات الحاسوبية" (primary), "معايير بناء المدونات اللُّغوية" and "معايير توسيم المدونات اللُّغوية العربية". The PDF stays outside the repository (all rights reserved by the Academy).
- **Update (2026-12-07):** the maintainer supplied the section "معايير دعم اللُّغة العربية في التطبيقات الحاسوبية" (70 standards). Compared in docs/STANDARDS_ALIGNMENT.md: no conflict; the pre-training cleaning standard (remove diacritics only when the purpose calls for it; decide the purpose first) matches dhad's profile design and the no-default-profile decision (ADR-0011, Q7). One documented gap: search with synonyms and inflections (dhad does no stemming). Corpus sections (بناء المدونات, توسيم المدونات) not yet reviewed.
- **Update (2026-12-07):** reviewed "معايير بناء المدونات اللُّغوية" (47): no conflict; consistency, encoding, licensing, versioning and privacy standards match dhad's rules; HTML removal documented as out of scope. Reviewed "معايير بناء المعاجم المختصة" (122): not applicable. Not yet reviewed: المعاجم الرقمية العامة, توسيم المدونات (low relevance expected).
- **Closed (2026-12-07, maintainer agreed):** the remaining sections (المعاجم الرقمية العامة, توسيم المدونات) are not reviewed: their scope (dictionary building, corpus annotation) does not overlap dhad's text normalization. Revisit if dhad adds annotation or dictionary features.

## ADR-0019: Own UAX #9 implementation, conformance-tested (2026-12-08)

- **Decision:** implement the Unicode Bidirectional Algorithm ourselves (`dhad.order.bidi`) for single paragraphs without explicit embedding, override or isolate characters (P2-P3, X9-X10, W1-W7, N0-N2, I1-I2, L1-L2, L4 mirroring), from the specification, with bidi class, bracket and mirroring tables generated from UCD 18.0.0.
- **Verification:** all 91,605 lines of BidiCharacterTest.txt (UCD 18.0.0) without explicit formatting characters pass (`DHAD_BIDI_FULL=1`); CI checks every 7th line. Mutation check: disabling N0 or treating EN as neutral makes the test fail. The subset is committed gzipped (386 KB) under tests/data with its source hash.
- **Alternatives:** python-bidi and GNU FriBidi (LGPL, not allowed by the hard rules); ICU via PyICU (a large compiled dependency for one test oracle).
- **Reason:** the repair needs an exact reference renderer, and Phase 3 needs the same algorithm to rebuild lines from glyph positions.

## ADR-0020: Order detection design and the 0.8 default (2026-12-08; answers DESIGN Q2)

- **Decision:** three rule-based signals (letter order in words, punctuation attached before/after words, sentence punctuation at line edges), each turned into a confidence with a one-sided 95% Wilson lower bound (z = 1.645). The letter signal is ignored when its confidence is below 0.5 (judgment call: text dense in words ending in "la", such as mathalan, made it a coin flip). `fix_order` repairs only at confidence >= 0.8 (default), else returns the text unchanged.
- **Calibration:** `scripts/order_calibration.py` on 400 generated 16-line texts per case: kind always correct, 0 wrong outputs, 13/400 reversed-word texts left unchanged (docs/order.md). 0.9 would leave many more real pages untouched; real-document calibration happens in Phase 7.
- **Repair of visual lines:** the inverse of UAX #9 is not unique; two candidates are combined stretch by stretch (between Arabic letters) until the result renders back to exactly the input. Known non-invertible case: number followed by Latin word; the Latin-then-number reading is preferred.

## ADR-0021: Phase 2 review fixes: never return a wrong line (2026-12-08)

- **Contract (tightened):** every output line is either the correct repair or the input line unchanged. Lines that cannot be verified, or that have more than one possible logical order (a Latin token and a digit token as neighbours with no Arabic letter between, or a bracketed Latin token next to another Latin token), are left unchanged and counted in an `OrderRepairWarning`. Supersedes the "prefer Latin then number" choice in ADR-0020, which produced wrong lines (reviewer: 954 of 9,600 hard lines; now 0).
- **`on_ambiguous="guess"`** (opt-in) restores the previous behaviour; its accuracy is measured and documented (clean set: 1,001/1,001; hard set: 1,892/2,599).
- **Units:** `20 MB`, `5 kg`, `3 GHz` (a fixed list in `repair.UNITS`) are read number first, also by default.
- **Word-order signal:** only `. ! ? ؟` count, not `:` (labels, Q&A), and the first token must be a word of 2+ Arabic letters (not "1." or "أ."). Cost: reversed word order needs about 30 lines (measured: 16 lines 170/400 repaired, 30 lines 399/400).
- **No evidence → unknown:** letters reversed with no punctuation returns kind "unknown" (was "reversed_line" with confidence 0).
- **Line endings** are preserved exactly (LF, CRLF, form feed), using `str.splitlines(keepends=True)` in both detection and repair.
- **Long lines:** at most 64 trial renderings per line; then the line is left unchanged. Lines already known to be ambiguous are not searched at all. Rule N0 in bidi.py now uses prefix counts (was quadratic in the number of bracket pairs): a 16,800-character line renders in 0.06 s.

## ADR-0022: pypdfium2 for the `pdf` extra (2026-12-08, maintainer approved)

- **Decision:** `dhad[pdf]` will depend on pypdfium2 (5.15.2 at the time; BSD-3-Clause and Apache-2.0; no Python dependencies; largest wheel 5.4 MB; last release 2026-11-09). The core stays dependency-free.
- **Alternatives:** pdfplumber (MIT, but needs pdfminer.six, Pillow and pypdfium2 itself); pdfminer.six alone (MIT, slower); PyMuPDF (AGPL, excluded by the hard rules).
- **Reason:** per-character boxes for rebuilding lines from glyph positions (DESIGN section 7), permissive license, smallest footprint.

## ADR-0023: qalam as a benchmark baseline (2026-12-08, maintainer approved)

- **Decision:** include qalam (Misraj AI) as a baseline in the Phase 7 benchmark, run as a separate program; no code copied, imported into dhad, or redistributed. Its repository is GPL-3.0 while its PyPI page says MIT; the benchmark records the exact version and license as published.
- **Reason:** a fair comparison must include the closest existing tool. This deviates from the brief's "permissive licenses only" rule for baselines, with the maintainer's explicit approval.
- **Related work** (qalam, versed, arabic-repair, mini-rag, KITAB-Bench) is credited in docs/RELATED_WORK.md.

## ADR-0024: fix_lam_alef_order step (2026-12-08, maintainer ruling)

- **Decision:** a non-lossy normalization step, in `display`, `embedding` and `search` (not `quran-safe`), running right after `map_presentation_forms`: at the start of a word (after an optional one-letter prefix و ف ب ك ل), alef + (alef | alef with hamza above | below | madda) + lam becomes alef + lam + that alef form.
- **Linguistic basis:** the maintainer (native speaker, the project's authority for Arabic correctness) confirmed that this sequence never starts a correct Arabic word. The KSGAAL standards reviewed (ADR-0018) do not address it.
- **Why only at word start:** text layers without spaces glue words, e.g. "dhahaba ila" -> one token containing the sequence mid-word.
- **Evidence:** a Ministry of Justice PDF made with Word 2016 (corpus/private): 152 repairs in pages 1-20; 22 occurrences left because the words were glued.
- **Not fixed (limitation):** lam-meem ligatures stored meem-first by the same producer (e.g. al-malaki stored as alef, meem, lam, lam...), because alef + meem + lam also starts real words (amal, imla written without hamza).
- **Amended (2026-12-10, release review), changes profile output:** (1) lam was removed from the prefixes: li- before al- is written lam-lam with no alef, so lam + alef + hamza-alef + lam is the negation "la" glued to the next word (la ilaha) and must be kept. (2) The step now runs **last** in every profile, not right after `map_presentation_forms`: run early, a later step (strip_tatweel, strip_harakat, unify_alef) could create the alef-first sequence, so `normalize(normalize(x)) != normalize(x)`. Found by the release review; dense property tests now cover it. Indexes built with 0.0.x should be re-normalized.

## ADR-0025: How load() decides the order of a PDF page (2026-12-08)

- **Decision:** text layer first. Per page: `diagnose_order` on the extracted text (falling back to the whole document when the page has little evidence); keep if logical, `fix_order` if reversed with confidence >= 0.8; rebuild lines from glyph positions only when neither is confident. Replaces the geometry-first plan in DESIGN section 7.
- **Evidence:** public PDFs from five producers (corpus/private): Word, Illustrator and web-print text layers were already logical (diagnosed 0.96-0.98) and position-based rebuilding made them worse; Quartz had letters reversed in words; Chrome was jumbled. pdfium itself reorders text when extracting it, which explains part of this.
- **Rebuild quality:** readable but not exact on real pages (word spacing, brackets, diacritics, dates); always flagged with the warning issue `order.rebuilt_from_positions`.
- **Worker isolation:** PDF pages are read in a subprocess (JSON lines), killed and restarted when a page exceeds `page_timeout_s`. Not multiprocessing, so callers need no `__main__` guard on Windows and macOS. Amended after review: the worker is started with `-c` code that drops the working directory from `sys.path` (with `-m`, a `json.py` in the caller's working directory ran in the worker); replies use a private copy of stdout; a crash is reported as `page.error`, not a timeout; reading stops after `max_consecutive_timeouts` (3) timeouts in a row or when the document has taken `max_total_s` (600 s), shared by both passes over the pages (the remaining pages get `page.skipped`); pages over `max_chars_per_page` (100,000) are not read. Isolation is not a security sandbox.
- **Rebuild from positions is experimental:** reported as such in the issue message and docs, and measured separately in the benchmark so it does not hide or inflate the text-layer results.
- **repaired means changed:** a page is `repaired` only if dhad's text differs from the text layer.
- **Limits (answers DESIGN Q4, engineering default):** 100 MiB, 2000 pages, 30 s per page; all configurable with `dhad.Limits`.
- **mixed (answers DESIGN Q5):** a page where some, but fewer than half, of the non-empty lines are garbled. Thresholds in `dhad/io/verdict.py` and docs/load.md.
- **Test fixtures:** the page pipeline is tested on synthetic extractor output (exact expectations); PDFs for integration tests are generated by pypdfium2 (empty and image pages, Latin text). pdfium's own PDF writing produced broken character maps for Arabic text (U+0000, NBSP), so it is not used for Arabic fixtures.
- **pypdfium2 in the license check:** listed as a reviewed exception (its declared license is a compound string); bundled licenses reviewed in docs/THIRD_PARTY.md.

## ADR-0026: Restoring word spaces lost from the text layer (2026-12-08, maintainer requested)

- **Problem:** Word output (corpus/private) leaves out the space character between many words, so the text layer glues them (an example: 22 lam-alef repairs blocked in ADR-0024). The glyph positions still show the gap.
- **Decision:** a named step that can be turned off on its own (`load(restore_spaces=False)`; independent of `repair_order`). For pages whose text layer is diagnosed logical, insert a space where the horizontal gap between the ink boxes of two neighbouring characters on one baseline reaches a per-page threshold. Reported as issue `text.spaces_inserted` with the count and threshold; the page becomes `repaired`.
- **Threshold:** learned per page from the gaps at the spaces it does contain: 0.9 x their 10th percentile, raised to at least 0.12 font sizes. **A page is left alone** when it has fewer than 8 real spaces, when the learned threshold is above 0.35, or when it would get more new spaces than it already has. Why: on public PDFs from four other producers (Illustrator, InDesign and two others in corpus/private) the gap after a non-joining letter was as wide as a word gap; the first version (which clamped the threshold to 0.35 and used 0.17 without samples) split correct words there ("alef | lam..."), on every page. On those files the learned threshold was above 0.35 on every page; on the Word document it was 0.17-0.28. The 0.12/0.35 bounds and the 1.3 factor below were chosen by looking at these six documents: they are fitted to them, not validated on others.
- **Rules:** insert only before a letter and after a letter or punctuation, with an Arabic letter on at least one side (digits such as 18 were split; letter-spaced Latin headings would be); after punctuation only before an Arabic letter (e-mail addresses and URLs were split); after non-joining letters (alef forms, dal, thal, reh, zain, waw, teh marbuta, alef maqsura, hamza, waw with hamza) require 1.3 x the threshold, because their in-word gap is wider; marks extend their letter's box, so a vowel mark does not move the point the gap is measured from (review finding). If the result differs from the text layer in anything but spaces, it is dropped.
- **Result:** `scripts/space_report.py`, dhad 0.0.1a1, 2026-12-08. Pages 4-20 of the Word document: 416 spaces inserted in 278 tokens (2 pages without a reliable threshold); learned thresholds 0.172-0.284. The five other documents in corpus/private: 0 spaces inserted. In two random samples checked by hand (40, then 25 tokens) the inserted spaces were right except one the producer itself had misplaced; but recall is partial: many glued words remained where the producer left almost no gap (often after a non-joining letter or before alef-lam). Informal: one document, no labelled set. The benchmark (Phase 7) will measure it.
- **Research:** a fixed character-gap threshold is the usual approach (pdfminer.six `word_margin`, pdfplumber `x_tolerance`); pdfplumber issue #964 reports that one value does not fit all files, hence learning it per page. Model-based Arabic word segmentation is out of scope for the pure-Python core.
- **Alternatives:** a fixed threshold (does not fit all pages); dictionary-based segmentation (needs a lexicon and a license review; parked in IDEAS.md); leaving words glued (the previous behaviour).

## ADR-0027: The `tokens` extra: tiktoken and Hugging Face tokenizers (2026-12-08, maintainer approved)

- **Decision:** `pip install "dhad[tokens]"` installs tiktoken (MIT, 0.14.0), tokenizers (Apache-2.0, 0.23.3) and huggingface-hub (Apache-2.0, 2.6.0). The core stays dependency-free; `tokenizer="chars"` and any object with `name` and `count(text)` work without the extra.
- **Licenses brought in:** certifi (MPL-2.0) and tqdm (MPL-2.0 AND MIT), regex (Apache-2.0 AND CNRI-Python), packaging (Apache-2.0 OR BSD-2-Clause). Approved by the maintainer when choosing this option; each is a named exception in `scripts/check_runtime_licenses.py`, so MPL is not allowed in general. CI checks the wheel with `--extras pdf,tokens`.
- **Offline (answers DESIGN Q8):** `chunk()` and `tokens.report()` require an explicit tokenizer. Named tokenizers load from the local cache only; with `allow_download=True` they may download, and dhad logs each download (logger `dhad`). How: tiktoken fetches a file only on a cache miss, in `tiktoken.load.read_file` (read in 0.14.0); dhad replaces that function while loading an encoding, refusing or logging. Hugging Face: `hf_hub_download(..., local_files_only=True)` first; only if the file is not cached and `allow_download=True`, a second call that may download (logged); then `Tokenizer.from_file`. The tiktoken replacement acts only in the loading thread and only on URLs (review finding).
- **Alternatives:** no extra, users install tokenizers themselves (the maintainer preferred a one-line install); tiktoken only (leaves out open models' tokenizers, which matter for Arabic).

## ADR-0028: Maintainer approvals at the end of Phase 4 (2026-12-08)

- **Phase 4 API approved:** `chunk(source, *, tokenizer, max_tokens=512, overlap=0, allow_download=False, fallback=None)`; `tokens.counter`, `tokens.report`, `tokens.sample`, `TokenCounter`, `TokenReport`, `TokenStats`; `Manifest(profile, *, language, enable, disable, tokenizer, max_tokens, overlap)` with `check`, `normalize`, `to_dict`/`from_dict`, `save`/`load`; `Mismatch`; `Chunk`; `Document.normalized`. Changes from here on are recorded as API changes.
- **Parallel sample:** the Arabic paragraph in `dhad.tokens.sample()` was checked by the maintainer (native speaker).
- **pypdfium2 licenses (extends ADR-0022):** the musllinux wheels' libgcc/libstdc++ (GPL with the GCC Runtime Library Exception) and FreeType (FTL) are accepted.
- **Rebuild from glyph positions (macOS and Chrome output):** stays in dhad, labelled experimental; the Phase 7 benchmark reports it as its own row, so it neither hides nor inflates the text-layer results. Improving it is postponed.

## ADR-0029: OCR engine for `dhad[ocr]`: Tesseract through tesserocr (2026-12-08, maintainer approved)

- **Measurement (informal, not a benchmark):** 4 pages of text written for dhad (Noto Naskh Arabic, Arial, Tahoma, Times New Roman; numbers, Latin, a few harakat), printed by Edge, rendered at 300 dpi, clean and scan-like (rotation up to 1.5 degrees, blur, noise, JPEG); 8 images; character error rate after collapsing whitespace; one Windows laptop, 16 CPU threads, no GPU, 2026-12-08. Scripts and images stayed in a scratch folder; the Phase 7 benchmark will redo this with a committed script and verified real pages.
  - Tesseract 5.5 (tesserocr 2.13.0), `ara` from tessdata_best: CER 0.6-4.6%, about 0.4 s per page. Weak spot: Latin words read as digits (`ara+eng` was worse overall).
  - MinerU 4.4.0, local "standard" tier: CER 2.9-5.5%, 9-26 s per page. Keeps numbers and Latin, but sometimes replaces a word with a plausible different one.
  - RapidOCR 3.10.1, Arabic PP-OCRv5 mobile: CER 5-20%, about 3.7 s per page; dropped numbers and Latin words entirely.
  - QARI-OCR v0.3 (Qwen2-VL-2B, Apache-2.0): did not fit in the memory left on a 15 GB machine (float32 or bfloat16). v0.2.2.1 is a LoRA adapter on a 4-bit GPU-only base and ships a pickle file; a third-party merged copy declares no license. Not usable as a CPU default.
- **Decision:** `dhad[ocr]` installs tesserocr (MIT; its wheels bundle Tesseract 5.5 for Windows, Linux and macOS 15, Python 3.10-3.15). The maintainer approved the libraries bundled in the Windows wheel, including libiconv (LGPL, a separate DLL) and the Microsoft C++ runtime; the Linux and macOS wheels' bundled licenses must be read the same way before a release.
- **Arabic model:** `ara.traineddata` from tessdata_best (Apache-2.0, 12.6 MB), pinned to commit 9ddc24e750eec0994223a9edc3fcb434a2244f3b and SHA-256 ab9d157d8e38ca00e7e39c7d5363a5239e053f5b0dbdb3167dde9d8124335896. Downloaded only with `allow_download=True` (logged, verified); a local tessdata folder can be given instead.
- **MinerU:** not a dependency (its license adds commercial thresholds, mandatory attribution and automatic termination to Apache-2.0). An optional adapter for users who install it, and a benchmark row. Found in 4.4.0: its document server has telemetry on by default (sent to mineru.net; `MINERU_TELEMETRY_DISABLED=1` turns it off) and parses remotely unless local mode is configured; an adapter must make both explicit.
- **RapidOCR:** rejected as the default (dropped numbers and Latin; its Arabic mode also needs python-bidi, LGPL).
- **LightRAG / RAG-Anything (MIT):** a retrieval system, not OCR: a Phase 6 integration (dhad prepares Arabic text, chunks and a Manifest for it).

## ADR-0030: How OCR fits into load() (2026-12-08)

- **Only pages that need it:** OCR runs on pages whose verdict is `needs_ocr` and on image files. Pages with a usable text layer are never OCR'd (faster, and exact text is not replaced by recognized text). Pages that failed to read (`page.timeout`, `page.too_large`, `page.skipped`, `page.error`) are not retried with OCR.
- **Where it runs:** with `isolate=True`, the built-in Tesseract provider runs in the worker process (passed as plain data, rebuilt there), so `page_timeout_s` applies; for PDFs also `max_total_s` and `max_consecutive_timeouts` (review fix). Other providers run in the caller's process without a time limit: for PDF pages they receive the page rendered in the worker as 8-bit grayscale pixels, for image files the path. With `isolate=False`, everything runs in-process.
- **Untrusted images:** a PDF page is rendered at a lower resolution if 300 dpi would exceed `Limits.max_ocr_pixels` (50 million); an image file's header is read first (PNG, JPEG, GIF, BMP, TIFF, WebP, in dhad's own code) and a file declaring more pixels, or whose header cannot be read, is not passed to the engine. GIF and animated WebP are refused: a review showed a GIF declaring 10 x 10 pixels whose frame leptonica decoded at 1500 x 1500. `max_ocr_pixels` caps the rendered bitmap, not PDFium's memory while decoding embedded images; a memory cap for the worker is in IDEAS.md.
- **Same checks as a text layer:** OCR text gets the verdict rules of `dhad/io/verdict.py`; its order is repaired only if confidently reversed (no `order.uncertain` warning: engines emit logical order, and short pages give little evidence). `Page.source` gains the value `"ocr"`.
- **Confidence threshold 80** for `ocr.low_confidence`: from a handful of pages (clean printed pages about 92 with nearly exact text; real scans from corpus/private 63-80, readable but noisy, with misread dates). To be calibrated in the benchmark.
- **Observed on real scans (4 public documents in corpus/private):** body text mostly readable; noise from stamps and logos; Arabic-Indic digits and dates often misread; empty decorative pages correctly reported as `ocr.no_text`.
- **Module name:** the provider lives in `dhad/ocr/_tesseract.py`, because a submodule named `tesseract` would be shadowed by the function `dhad.ocr.tesseract` (same reason as `dhad/chunking/`).

## ADR-0031: A more accurate OCR provider: Nuqta-Arabic-OCR through Ollama (2026-12-09, maintainer: "choose what is best for a library used by thousands, don't over-engineer it")

- **Problem:** Tesseract `ara` (tessdata_best) misreads most Arabic-Indic digits even on clean pages, so dates and decree numbers in Saudi legal and government scans come out wrong. Tried and not better: `ara+eng`, `script/Arabic`, a digit-only re-read of words with digits. The problem is known upstream (tesseract-ocr/tesseract #2864, #2263, #2897), with no released fix.
- **Measurement:** `bench/ocr/` (committed): 5 pages of legal-style text written for dhad (Hijri dates, decree and article numbers, an email, an IBAN-format code; stamps on 2 pages), Noto Naskh Arabic, each as clean, scan and poor images (15 images, 51 numbers per variant). Scored by `bench/ocr/evaluate.py`: CER after `dhad.normalize(profile="embedding")`, numbers found intact (digit form ignored), seconds per page. Engines run 2026-12-09:

  | Engine | CER clean / scan / poor | Numbers found (of 51) | s/page | Where |
  |---|---|---|---|---|
  | Tesseract 5.5.4 `ara` best (dhad 0.0.1a1) | 12.0% / 14.1% / 16.1% | 17 / 17 / 14 | 0.9 | Windows laptop, CPU |
  | bakrianoo/arabic-legal-documents-ocr-1.0 (Gemma-3-4B fine-tune), transformers 4.57.6, float32 | 7.5% / 6.8% / 6.3% | 31 / 30 / 35 | 19 | Kaggle, 2 x T4 |
  | Nuqta-Arabic-OCR 0.8B, nuqta-ocr 0.3.0, transformers 5.20.2 | 0.4% / 1.7% / 0.5% | 48 / 51 / 49 | 80 | Kaggle, T4 |
  | **Nuqta-Arabic-OCR 0.8B GGUF Q4_K_M, Ollama 0.40.21, through `dhad.ocr.nuqta()`**, images at 150 dpi | **0.3% / 0.5% / 0.7%** | **50 / 48 / 47** | **66** | Kaggle, 4 CPU cores, no GPU |

  The same Ollama setup on the clean images at 300 dpi: CER 1.7%, 50/51 numbers, about 165 s per page (larger images are slower and not more accurate).
- **Observed errors:** the bakrianoo model rewrites dates (`١٤٤٦/٠٣/١٢` became `١٢/٣/١٤٤٦`), invents digits and changes words; its own JSON prompt was worse. Rejected: a wrong number that looks right is the most dangerous error in a legal document. Nuqta changed one digit under a stamp, read the stamp's word, and wrote `ه` for `هـ`. Nuqta 4B ran out of memory on one T4 with transformers (measured later through Ollama; see the addendum below). These are synthetic pages; real scans (stamps, skew, faded print) still need a measurement on verified pages (Phase 7).
- **Decision:** Tesseract stays the default (`dhad[ocr]`, fast, CPU). `dhad.ocr.nuqta()` is an optional provider that sends page images to an Ollama server (default `http://127.0.0.1:11434`) with the standard library: no new dependency, dhad never downloads the model, no proxy, every page sent is logged (WARNING if the server is not this machine). PDF pages are rendered at 150 dpi. If the server is unreachable or lacks the model, OCR stops for the rest of the document (`ProviderUnavailableError`, `ocr.skipped`). `dhad.ocr.OllamaOcr` serves other Ollama models.
- **Alternatives:** the `nuqta-ocr` package as an extra (pulls in torch and transformers, too heavy for a default); a Tesseract-then-Nuqta hybrid for digit lines (more code; revisit only if measurement shows a need); bakrianoo's model (see above; Gemma Terms of Use).
- **License:** Nuqta-Arabic-OCR models are Apache-2.0 (model cards read 2026-12-09); its base is Qwen3.5. Ollama (MIT) is not a dependency.
- **Addendum (2026-12-10), the bakrianoo model as an option:** the maintainer asked whether to make it optional. Decision: no preset in dhad (a preset reads as a recommendation, and it rewrote dates and digits in the measurement; Gemma Terms of Use not yet reviewed; no Ollama build). Users can still run it through `OllamaOcr` or their own `OcrProvider`; docs/ocr.md says what was observed.
- **Addendum (2026-12-10), real scans and the default size:** with the maintainer's approval, 15 pages that need OCR from two public documents in corpus/private (13 from a Council of Ministers decisions collection, 2 from a dictionary) were run on a private Kaggle notebook (Ollama, T4), never committed. Nuqta 0.8B took 5-8 s per page but invented text on real scans: two pages were loops ("الجبار الجبار ...", a repeated invented name) and one gained an invented vowelled line. Nuqta 4B took 11-24 s per page, read the text and digits plausibly, and failed one page. On one page the maintainer transcribed (not committed), 4B and 0.8B had the digits of 17 of 18 numbers right, Tesseract 1. Dates came out year first, `١٤٣٩/٥/٢٧`, where the maintainer wrote `٢٧/٥/١٤٣٩`: the maintainer checked the scan and confirmed the year is on the left there, so the engine kept the page's order. dhad does not reorder dates.
  On the synthetic pages, Nuqta 4B GGUF via Ollama (`bench/ocr/evaluate.py`, 2026-12-10): T4: CER 2.1% / 2.2% / 2.0%, numbers 43 / 42 / 49 of 51, about 7 s per page after the first (on one page it wrote every `١٤٤٦` as `١٤٦`); 4 CPU cores, 3 clean pages: CER 0.0-0.7%, every number found, 320-350 s per page.
  **Decision:** `nuqta()` defaults to `size="4b"` (real documents matter more than synthetic pages; a model that invents text is worse than a slow one). `"0.8b"` stays available for speed. New guard: a reply that repeats one phrase 8 or more times in a row fails the page (`ocr.failed`) instead of returning invented text; on all outputs above it flagged the two 0.8B loops and nothing else.

## ADR-0032: Benchmark before integrations (2026-12-10, maintainer: "choose what you think is best")

- **Decision:** the benchmark (old Phase 7) becomes Phase 6; integrations and CLI move to Phase 7. A number and date integrity check is planned as Phase 6b, built only if the benchmark shows the problem on real documents.
- **Reason:** after 0.1.0a1 the open question is not features but evidence: does dhad change extraction, OCR and retrieval quality on real Arabic government, legal and financial documents, and by how much compared with related tools? An outside review of the project asked for exactly this. The honesty rule also allows no quality claim without numbers from a script in this repo. Integrations (LangChain, LlamaIndex, CLI) are easier to justify once the numbers exist.
- **Alternatives:** integrations first (more reach sooner, but nothing measured to recommend); number integrity check first (the OCR measurements in ADR-0031 suggest it matters, but on synthetic pages and 18 numbers from real scans only).
- **Not in scope:** tables, bilingual layout, document understanding (IDEAS.md).
- **Data sources (maintainer approved, 2026-12-10).** Terms read 2026-12-10:
  - GASTAT publications (https://stats.gov.sa/en/use-policy, 1.2.2): copying, redistribution and modification allowed, including commercial use, with GASTAT credited as the official source and modifications marked. Committed with attribution.
  - Saudi laws and official documents (Bureau of Experts, Umm al-Qura): Saudi Copyright Law Art. 4 excludes laws, judgments, decisions of administrative bodies and official documents from protection, "subject to the provisions concerning the circulation of such documents". The maintainer accepted this reading; the BOE site's terms are to be read before any file is committed.
  - World Bank Open Knowledge Repository: only items whose `dc.rights` is CC BY 3.0 IGO (checked by the script); NC/ND items excluded.
  - KITAB-Bench: data license unclear (no license tag on 23 of 24 Hugging Face sets), so download-only for measurement, never committed; its transcriptions are not ground truth until the maintainer verifies them.
  - Rejected: UN documents (non-commercial, no redistribution), share-alike or non-commercial Hugging Face sets, Wikisource (CC BY-SA); the national open data portal's license could not be read.
- **Size of the first round:** about 20 pages (about 10 born-digital, 10 scanned), ground truth verified by the maintainer.

## ADR-0033: Rebuild damaged text layers from glyph positions (2026-12-14, maintainer: "solve the biggest problem")

Decision: a PDF page whose text layer is in logical order overall, but has at
least 3 word-level defects (words with reversed letters, mirrored brackets,
words starting with a mark), is rebuilt from glyph positions, and the rebuilt
text is used when it has less than half the defects. Pages where most long
lines have a gutter (columns) keep the text layer. Same issue code as other
rebuilt pages (`order.rebuilt_from_positions`) with both counts.

Alternatives: always rebuild (better on every one of the 11 born-digital
benchmark pages, but joins columns); repair each defect by rule in the text
(brackets and reversed words are fixable, but lam-alef inside words is not:
`سالمة` and `سلامة` are both words, while the glyph positions keep the
ligature in the right place); leave the text layer (the old behaviour).

Reason: the benchmark showed these defects are the largest source of error on
born-digital pages (bench/run.py and per-page scoring with bench/metrics.py,
bench/dataset.json, provisional truth in bench/truth, dhad 0.1.0a1 + this
change, pypdfium2 5.15.2, 2026-12-14; output in bench/out, not committed; not
citable until the truth is verified). Counting defects in both candidates makes
the choice explainable and testable.

Amended after a fresh review (2026-12-14): the defect threshold is also relative
(0.5% of Arabic words); the rebuild must keep the same letters and about the
same word count; ambiguous rebuilt lines take the text layer's line or count as
damaged; columns are also detected by an empty x-range across the page; number
gaps as wide as word gaps are breaks (`100 200`).

## ADR-0034: Arabic number separators in the search profile (2026-12-14, maintainer approved after the 0.1.0a1 review)

Decision: a new step, `separators_to_ascii` (U+066B → ".", U+066C → ",",
U+066A → "%"), in the `search` profile only.

Alternatives: extend `digits_to_ascii` (one step would do two things, against
"every transformation is a named step"); leave it (queries typed with ASCII
"15.5%" or "2,000" never match Arabic numbers).

Reason: found by the maintainer's review. It changes the search profile after a
release, so the CHANGELOG says to rebuild indexes and `Manifest.check` reports
the old step list as a mismatch (tested).

## ADR-0035: ActualText clusters and page-wide word gaps in rebuilt lines (2026-12-14, review items 2a and 2b; maintainer: "do the best option and go")

Decision: (1) when reading a PDF page, the text of an ActualText span is taken
once: where a later object of the same (innermost) span gives exactly the text
its first object gave, those characters, and the line break or space pdfium
generated before them, are left out of the text layer and of the glyphs. (2) Characters of a span of one
cluster (at most 2 letters, with marks) get the extent of all the span's
objects. (3) A mark not drawn over the glyph before it goes to the glyph of its
line it is drawn over. (4) Rebuilt lines take as word gaps every gap at or above
a clear step in the page's gaps (in median glyph advances), looked for within
25% of the page's count of spaces; the count per line is the fallback.

Alternatives: de-duplicate by comparing boxes of equal characters (the dots and
the body of one letter do not overlap enough, and `لل` would be at risk);
reading the content stream ourselves (a second PDF parser to secure); fixing
word gaps by rules about letters (no one-letter words, wider gaps after `ا`
and `د`): considered, and not needed once the
cluster boxes were right; keeping the count per line (wrong on both fixtures,
in both directions).

Reason: the review's LibreOffice PDF doubled letters (`بلغغت`, `تُتُطبق`); the
cause is pdfium repeating ActualText for multi-glyph clusters, shown on the
fixture (objects of one span share one mark handle). The same span handling
also removes a stray repeated `ةَّ` on a public benchmark page. With cluster
boxes, gaps inside words and between words separate cleanly on both review
fixtures, while the layer's spaces are counted on the wrong lines. Tested on
both fixtures (no letter lost or doubled, at least 95% of words intact) and by
a page-by-page benchmark comparison before and after (bench/run.py, provisional
truth, OCR off, 2026-12-14): no page worse, five slightly better. Limits:
headings set in another size, and pages without a clear step, fall back to the
count per line. The span handle sharing is observed pdfium behaviour (pinned
pypdfium2 5.x); a drop also needs the repeated text to be identical, so a wrong
identity cannot lose text (fresh review: nested spans, tested with both
defences removed in turn).

## ADR-0036: report impossible dates on OCR'd pages (2026-12-14, Phase 6b; maintainer approved the plan)

Decision: `ocr_page` adds the warning `ocr.suspect_numbers` when the OCR text
has a date that cannot exist. A date is three `/`-separated digit groups
followed by a calendar marker (هـ, ه or م as a word of its own); it is possible
if some reading (year first or last, day and month either way) has a year of
four digits in 1300-1500 (Hijri, days up to 30) or 1900-2100 (Gregorian), or of
two digits, a month 1-12 and a day 1-31. The text is never changed. Text-layer
pages are not checked. No `load()` parameter: like `ocr.low_confidence`, it only
reports, and callers filter issues by code.

Alternatives: correcting digits (the right digits are not in the text); a
second Tesseract pass on digits (tried in Phase 5b, not better); checking
every three-part number without the marker (on real legal PDFs, case numbers
such as `40/10/413` have the date shape: 15 false alarms in one document);
checking text-layer pages too (their dates are the author's characters);
a `load()` switch (more API for a check that changes nothing).

Reason: the Phase 6 benchmark showed numbers intact on text-layer pages, and
lost on the scanned pages with Tesseract `ara` (Arabic-Indic digits misread, up
to every number on a page) with nothing in the output to tell. Calibration
(an internal observation from scratch scripts, not reproducible from this repo
and not for citing; 2026-12-14): on the 20 benchmark pages the drafted
truth texts give no warning (34 dates), and the 4 OCR'd pages whose dates have
a marker after them all get it (21 of 26 dates found impossible); on the
maintainer's private PDFs' text layers, 293 dates with a marker and no
false alarm (without the marker rule, 15). Limits: a misread that still makes a
possible date, and numbers that are not dates, are not noticed; dates before
1300 AH or 1900 CE would be reported (docs/ocr.md).
