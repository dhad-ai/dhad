# dhad design

Status: **draft for maintainer review** (Phase 0). Nothing here is implemented yet.
The public API is not frozen until the end of Phase 1 (maintainer sign-off).

## 1. Goals and non-goals

**Goal:** turn Arabic (and later Persian/Urdu) text from PDFs, images or strings
into logically ordered, cleanly normalized, sensibly chunked text for embedding
and retrieval, and measure the things that silently hurt retrieval (token cost,
normalization mismatch).

**Design principles**

1. *Small surface.* A handful of top-level functions; everything else is an
   implementation detail behind a leading underscore.
2. *Explainable.* Every transformation is a named step; `explain()` shows what
   each step changed. Order repair returns a confidence and a reason.
3. *Refuse rather than guess.* Low-confidence repair leaves text untouched and
   says so. Pages that cannot be trusted get a verdict, not silent output.
4. *Pure Python core, offline, deterministic.* The same input and the same
   dhad version give the same output on every OS and every supported Python.
5. *Optional power via extras.* PDF, OCR, tokenizers and framework adapters
   are extras, imported lazily, with a clear `MissingExtraError` when absent.

**Non-goals for v0.1:** layout analysis (tables, columns, reading order across
blocks beyond a single column), morphological analysis, stemming,
lemmatization, diacritization, translation, dialect identification. No OCR
model is bundled: vision models are reached through a server the user runs
(`dhad.ocr.nuqta()`, ADR-0031).

## 2. Module map

```
src/dhad/
  __init__.py        public re-exports only
  _version.py
  errors.py          DhadError hierarchy (section 5)
  types.py           frozen dataclasses: Document, Page, Issue, Chunk, ... (section 4)
  _unicode/          generated, pinned character tables + generator script output
    tables.py        presentation-form map, joining types, bidi classes, mirroring
  normalization/     (not `normalize/`: see ADR-0014)
    steps.py         one small pure function per step (str -> str)
    profiles.py      Step + Profile registry, keyed by (language, name)
    api.py           normalize(), explain()
  order/              (bidi.py: own UAX #9, ADR-0019)
    detect.py        rule-based signals -> OrderDiagnosis(confidence, reasons)
    repair.py        reversal strategies (line / word / letter), LTR-run protection,
                     bracket mirroring
    visual.py        reference logical->visual renderer (test fixtures, round-trip)
    api.py           fix_order(), diagnose_order()
  io/
    limits.py        Limits dataclass + enforcement helpers
    text.py          .txt / .md loading
    pdf.py           [pdf] extra: glyph extraction, geometry-based line rebuild
    verdict.py       per-page verdict + issues (thresholds documented in code)
    api.py           load()
  chunk/
    split.py         paragraph / heading / sentence boundary detection (Arabic punctuation)
    api.py           chunk()
  tokens/
    counters.py      TokenCounter protocol; tiktoken / HF adapters ([tokens] extra);
                     char-length fallback
    report.py        tokens.report()
  manifest.py        Manifest: save/load JSON, check() for index/query mismatch
  ocr/
    base.py          OcrProvider protocol + registry
    <provider>.py    first CPU provider ([ocr] extra; choice pending approval)
  integrations/
    langchain.py     [langchain] extra, experimental
    llamaindex.py    [llamaindex] extra, experimental
    postprocess.py   clean the markdown/text output of other converters (no monkeypatching)
  cli/
    main.py          `dhad fix | doctor | tokens`, argparse only (no runtime dependency)
```

**Dependency direction** (lower layers never import upper ones):

```
cli, integrations
      |
     io  ->  ocr (optional)
      |
 chunk -> tokens
      |
 order, normalize, manifest
      |
 _unicode, types, errors
```

`normalize` and `order` are pure `str -> str` (plus diagnostics) and know
nothing about files. `io` composes them. Extras are imported inside the
function that needs them, never at module import time, so `import dhad` stays
fast and dependency-free.

**Unicode data pinning.** Python's `unicodedata` follows a different Unicode
version per Python release (3.10 → 13.0, 3.13 → 15.1). To keep behavior
identical across the CI matrix, the tables dhad depends on (presentation-form
decompositions, Arabic joining types, bidi classes, bidi mirroring) are
**generated once from a pinned Unicode Character Database release by a script
in `scripts/`, then committed** with the UCD version and file hashes in a
header. The generator downloads UCD files only when a developer runs it by
hand; the library never makes network calls. Tests compare the tables against
`unicodedata` where the versions agree. (Open question Q3.)

## 3. Public API (proposal, refined in Phase 1)

```python
import dhad

doc = dhad.load(path, *, language="ar", limits=None, ocr=None, repair_order=True)
doc.text                 # logical-order text of the whole document
doc.pages                # tuple[Page, ...]

dhad.normalize(text, profile, *, language="ar", enable=(), disable=())   # profile required (Q7)
dhad.explain(text, profile, *, language="ar", enable=(), disable=())
dhad.profiles(language="ar")          # names + step lists, for discoverability

dhad.fix_order(text, *, min_confidence=0.9)   # returns text unchanged below threshold
dhad.diagnose_order(text)                     # OrderDiagnosis, never changes text

dhad.chunk(doc_or_text, *, max_tokens=512, tokenizer, overlap=0)   # tokenizer required (Q8)
dhad.tokens.report(text, *, tokenizers=(...), baseline=None, price_per_million=None)

m = dhad.Manifest(profile="search", language="ar")
m.save(path); dhad.Manifest.load(path)
m.check(query_profile="embedding")   # returns list[Mismatch]; warns by default
```

Proposed changes from the sketch in the brief, for review:

- `enable=` / `disable=` on `normalize`/`explain` let users toggle any single
  step without defining a new profile (hard rule: every step toggleable).
- `fix_order` gets `min_confidence`; a separate `diagnose_order` gives the
  reasons without changing anything.
- `dhad.profiles()` lists profiles and their steps so behavior is never hidden.
- `Manifest` records the dhad version, language, profile **and the resolved
  step list** (after enable/disable). `check()` compares step lists, not just
  profile names, so an index built with `search, disable=[strip_harakat]` is
  correctly flagged against a plain `search` query.
- `language` is keyword-only everywhere, default `"ar"`.
- `profile` has **no default**. A bare `normalize(text)` would otherwise apply
  some profile silently, and the most useful one for retrieval (`search`) is
  lossy and unsafe for Quranic text. Requiring the name keeps the choice
  visible in every call and makes index/query mismatches easier to spot. (Q7.)
- `tokenizer` has **no default** in `chunk()`. Real tokenizers can download
  files on first use (verified: tiktoken's `load.py` fetches encodings over
  HTTP and caches them in the temp dir), which would break offline-by-default.
  The user passes a name, a `TokenCounter`, or `"chars"` explicitly. Named
  tokenizers load from a local cache only, unless the user passes
  `allow_download=True`; any download is logged. (Q8.)

## 4. Data model

All public data types are frozen dataclasses with `slots=True`. Text is always
a Python `str` in logical order.

```python
Verdict = Literal["ok", "repaired", "needs_ocr", "mixed", "empty"]

@dataclass(frozen=True, slots=True)
class Issue:
    code: str            # stable machine-readable id, e.g. "order.reversed_line", "text.replacement_chars"
    message: str         # human-readable, English
    severity: Literal["info", "warning", "error"]
    detail: tuple[tuple[str, str | int | float], ...]   # e.g. (("share", 0.31), ("threshold", 0.05)); hashable

@dataclass(frozen=True, slots=True)
class Page:
    number: int          # 1-based
    text: str
    verdict: Verdict
    issues: tuple[Issue, ...]
    source: str          # "text-layer" | "ocr:<provider>" | "plain"

@dataclass(frozen=True, slots=True)
class Document:
    pages: tuple[Page, ...]
    source: str          # file name only; full path not stored (privacy in logs/manifests)
    language: str
    @property
    def text(self) -> str: ...   # pages joined with "\n\n"

@dataclass(frozen=True, slots=True)
class Chunk:
    text: str
    pages: tuple[int, ...]       # every page the chunk spans
    source: str
    index: int
    token_count: int
    tokenizer: str               # "o200k_base" | "chars" (fallback)
    heading: str | None          # nearest preceding heading, if detected

@dataclass(frozen=True, slots=True)
class StepChange:                # one entry of explain()
    step: str
    before: str
    after: str
    changes: tuple[tuple[int, str, str], ...]   # (position, old, new) code-point spans

@dataclass(frozen=True, slots=True)
class OrderDiagnosis:
    kind: Literal["logical", "reversed_line", "reversed_words", "reversed_letters", "unknown"]
    confidence: float            # 0..1
    reasons: tuple[str, ...]     # each names a signal and its measured value
```

**Verdicts**

| Verdict | Meaning |
|---|---|
| `ok` | Text layer present and plausible; no repair needed. |
| `repaired` | Text layer present; dhad changed order or mapped presentation forms. Issues say what. |
| `needs_ocr` | No usable text: no text layer, or too many U+FFFD / private-use characters, or a low Arabic-plausibility score (garbled glyph mapping). |
| `mixed` | Part of the page is usable and part is not (e.g. some lines garbled, or large image regions with no text). **Exact definition pending (Q5).** |
| `empty` | Page has no text and no meaningful image content. |

Every threshold is a named constant in `io/verdict.py` with a comment giving
its rationale, and is echoed in the `Issue.detail` that fires.

## 5. Error model

```
DhadError
├── InputError                 corrupt or unreadable input
│   ├── UnsupportedFormatError
│   └── ResourceLimitError     size / pages / per-page timeout exceeded
├── MissingExtraError          (also ImportError) feature needs dhad[pdf|ocr|tokens|...]
├── ProfileError               (also ValueError) unknown profile/step/language
├── OrderRepairError           unsafe repair request
├── TokenizerError
└── ProviderError              OCR provider failed
```

Rules:

- **Errors vs issues.** Something wrong with the *whole call* (unreadable file,
  limit exceeded, missing extra, bad argument) raises. Something wrong with
  *content* (a garbled page, reversed text, low confidence) is reported as a
  verdict plus `Issue`s and never raises. One bad page never fails a document.
- Messages say what to do next, e.g. `MissingExtraError: PDF support needs the
  optional extra: pip install "dhad[pdf]"`.
- Exceptions from third-party libraries are wrapped (`raise ... from exc`) at
  the extra's boundary so callers only need to catch `DhadError`.
- Warnings use the stdlib `warnings` module with dhad-specific subclasses
  (`DhadWarning`, `NormalizationMismatchWarning`, `FallbackTokenizerWarning`),
  so users can filter or escalate them.
- Logging uses `logging.getLogger("dhad")` with no handlers configured.
  Network activity (only ever opt-in) is logged at INFO.

## 6. Normalization model

A **step** is `Step(name, func, lossy: bool, summary: str)`, where `func` is a
pure `str -> str`. A **profile** is an ordered tuple of step names. Profiles
are registered per language: `(language, name) -> Profile`.

Initial step catalogue (names provisional; exact character sets are verified
against the Unicode charts in Phase 1 and listed in the docs):

| Step | What it does | Lossy |
|---|---|---|
| `map_presentation_forms` | Arabic presentation forms → base letters via an explicit, per-code-point table (no blanket NFKC and no blanket ranges). The blocks FB50–FDFF and FE70–FEFF also contain code points that are **not** presentation forms and stay untouched: U+FEFF (ZWNBSP/BOM), noncharacters U+FDD0–FDEF, ornate parentheses U+FD3E/FD3F, and the rial sign U+FDFC (to be re-verified against the UCD in Phase 1). Multi-word ligatures (e.g. U+FDFA) are listed exceptions, left as-is by default. | no* |
| `strip_bidi_controls` | LRM, RLM, ALM, U+202A–202E, U+2066–2069. Keeps ZWJ/ZWNJ. | no* |
| `strip_tatweel` | U+0640 | no* |
| `strip_harakat` | U+064B–0652 (and which of U+0653–065F, U+0670: decided in Phase 1 with sources) | yes |
| `unify_alef` | أ إ آ ٱ → ا | yes |
| `digits_to_ascii` | U+0660–0669 and U+06F0–06F9 → 0–9 | no* |
| `teh_marbuta_to_heh`, `alef_maqsura_to_yeh`, `drop_hamza`, ... | opt-in only | yes |

\* Not lossy for retrieval purposes, but not byte-reversible. The docs will
say exactly what is lost.

Proposed profiles (from the brief; finalized in Phase 1):

- `quran-safe`: `strip_bidi_controls` only. Property test: no letter or mark is changed.
- `display`: `map_presentation_forms`, `strip_bidi_controls`. Caveat: removing
  RLM/ALM and isolates can change how mixed-direction text *renders*. The brief
  says "strip **stray** bidi controls"; whether `display` should remove only
  unpaired/dangling controls and keep meaningful ones is Q9.
- `embedding`: display + `strip_tatweel`.
- `search`: embedding + `strip_harakat`, `unify_alef`, `digits_to_ascii`.

**Open tension for the maintainer:** the brief says lossy steps are off by
default "unless documented otherwise", while `search` includes `strip_harakat`
and `unify_alef`, which are lossy. Proposal: `search` keeps them (that is its
purpose, and it must be applied identically to index and query, which is what
`Manifest` enforces), and the docs explain the trade-off. The ة→ه, ى→ي and
hamza steps stay off in every profile. (Q1.)

**Step order.** There is one global, documented order of all steps per
language. A profile is a *set* of enabled steps; the resolved list (profile +
`enable` − `disable`) is always sorted into that global order, so where an
enabled step runs is never ambiguous and two calls with the same set of steps
always behave the same.

Invariants enforced by tests: every step is idempotent, and every resolved step
list is idempotent, including random `enable`/`disable` combinations drawn by
hypothesis; `quran-safe` changes no code point outside the bidi-control set;
ZWNJ is never removed by any built-in profile.

## 7. Order repair model (Phase 2 outline)

1. **Diagnose** each line with independent, explainable signals: presentation
   forms in impossible positions (initial form at word end, final form at word
   start); share of words starting with ال versus ending with لا; Arabic joining
   violations; bracket and punctuation placement.
2. **Classify** as logical / reversed_line / reversed_words / reversed_letters /
   unknown with a confidence.
3. **Repair** only above `min_confidence`; otherwise return the text unchanged
   and record an issue. LTR runs (Latin, digits, numbers with separators) are
   kept intact; mirrored brackets are swapped.
4. **Geometry first** in `load()`: when glyph coordinates exist, lines are
   rebuilt from positions: glyphs are grouped into lines by baseline, then
   ordered within each line by running the UAX #9 reordering on the visual
   sequence, **not** by a plain x-descending sort (which would reverse
   embedded Latin words and digit runs). String-based repair is only the
   fallback.
5. **Test oracle:** a reference visualizer (`order/visual.py`) implementing the
   relevant parts of UAX #9 produces visual-order fixtures from known-good
   logical text; the property `fix_order(to_visual(x)) == x` runs over a large
   generated set.

## 8. Loading and resource limits

```python
@dataclass(frozen=True, slots=True)
class Limits:
    max_file_bytes: int = 100 * 1024 * 1024   # 100 MiB
    max_pages: int = 2000
    page_timeout_s: float = 30.0
```

Defaults are proposals (Q4). Size is checked before parsing; page count right
after opening; the per-page timeout is the hard part. Pure-Python in-process
timeouts are not portable (`signal.alarm` is Unix-only and only works on the
main thread), so the proposal is to run PDF extraction in a worker **process**
that can be killed on timeout, with an in-process mode for trusted input.
Decided in Phase 3 with measurements.

Untrusted-input rules: no `eval`/`exec`/`pickle`; the file is opened read-only;
paths are never interpolated into shell commands; ruff's bandit rules (`S`)
run in CI.

## 9. Chunking and tokens

- Boundaries in priority order: heading, paragraph, sentence (`. ! ? ؟ ۔`,
  then `؛`, then `،` as a last resort), whitespace. Never mid-word; never split
  an LTR run such as a URL or a number with separators.
- Token budget from a `TokenCounter` protocol (`count(text) -> int`, `name`).
  Real counters come from the `[tokens]` extra. If the user asks for a named
  tokenizer whose library is missing, `chunk()` raises `MissingExtraError`
  unless the user passed `fallback="chars"`, in which case it counts characters
  and emits `FallbackTokenizerWarning` once. `tokenizer="chars"` is always
  available and never warns.
- `tokens.report()` gives tokens/word and tokens/char per tokenizer, next to an
  English baseline (user-supplied or a short parallel sample we write
  ourselves). Cost appears only if the user passes `price_per_million`. No
  prices are ever hardcoded.

## 10. Extension points

| Point | Mechanism | Future use |
|---|---|---|
| Language | `language="ar"` keyword everywhere; registries keyed by language | `"fa"`, `"ur"` add profiles and steps (e.g. ی/ک handling, ZWNJ rules) without changing signatures |
| Normalization steps and profiles | `Step` / `Profile` registry; `register_profile()` kept private until a real need appears | dialect spellings, custom pipelines |
| OCR providers | `OcrProvider` Protocol: `name`, `license`, `recognize(image, language) -> list[OcrLine]`; selected by name or instance | Nuqta-OCR, Tesseract, cloud OCR (opt-in, logged) |
| Tokenizers | `TokenCounter` Protocol; strings resolve to tiktoken encodings or HF tokenizer ids | any tokenizer |
| Input formats | loader table keyed by detected type | DOCX, HTML later |
| Framework adapters | thin modules under `integrations/`, each its own extra | Haystack, etc. |

An unknown language raises `ProfileError` listing the supported ones. Adding
a language is additive: new registry entries and tests, no API change.

## 11. CLI

`dhad fix in.pdf -o out.md`, `dhad doctor ./folder`, `dhad tokens file.txt`,
each with `--json`. Built on `argparse`, so the core stays dependency-free.

| Exit code | Meaning |
|---|---|
| 0 | success, nothing flagged |
| 1 | success, but issues found (`doctor`: at least one page not `ok`) |
| 2 | usage error (bad arguments) |
| 3 | input error (unreadable, unsupported, limit exceeded) |
| 4 | missing optional extra |

## 12. Testing strategy

- Table-driven unit tests per step; hypothesis for idempotency, quran-safety
  and order round-trips.
- Synthetic fixtures are generated by scripts in the repo and the generation is
  recorded. Real documents only with an open license, listed in
  `corpus/MANIFEST.yaml`. Ground truth for real pages comes only from the
  maintainer, never from dhad's output.
- Tests never print Arabic to the console; they compare strings and code points.
- Coverage ≥ 90% on core modules (`normalize`, `order`, `chunk`, `manifest`,
  `io/verdict`), enforced in CI. In Phase 0, every module is core and CI
  enforces 90% on the whole package; when extras land, the CI gate is narrowed
  to the core modules and extras get their own tests.
- `filterwarnings = error` stays on; when extras bring third-party deprecation
  warnings, they get targeted per-module ignores, not a blanket opt-out.

## 13. Open questions for the maintainer

- **Q1.** `search` profile: keep `strip_harakat` and `unify_alef` on (lossy but
  the point of the profile), as proposed in section 6?
- **Q2.** Answered in Phase 2: default `min_confidence=0.8`, calibrated on generated text (ADR-0020); recalibrate on real documents in Phase 7.
- **Q3.** Pin our own Unicode tables generated from a fixed UCD release
  (section 2), or accept small behavior differences across Python versions by
  using `unicodedata` directly? Proposal: pin.
- **Q4.** Answered in Phase 3 (ADR-0025): 100 MiB, 2000 pages, 30 s per page, configurable.
- **Q5.** Answered in Phase 3 (ADR-0025): `mixed` = some, but fewer than half, of the lines garbled.
- **Q6.** `Document.source` stores only the file name, not the full path, so
  manifests and logs don't leak directory structure. OK?
- **Q7.** `normalize(text, profile)` with **no default profile** (section 3)?
  Alternative: default to `display`, the safest non-trivial profile.
- **Q8.** Answered in Phase 4 (ADR-0027): yes, `tokenizer` is required and named
  tokenizers never download unless `allow_download=True`.
- **Q9.** `display` profile: remove all bidi controls, or only stray ones
  (unpaired embeddings/isolates, controls at line edges), keeping RLM/ALM that
  affect rendering?
