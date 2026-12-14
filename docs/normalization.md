# Normalization

`dhad.normalize(text, profile)` cleans Arabic text with a named **profile**: a
fixed set of small, documented **steps**. Every step can be turned on or off on
its own, every profile is idempotent (`normalize(normalize(x)) == normalize(x)`),
and `dhad.explain()` shows exactly what each step changed.

```python
import dhad

dhad.normalize("ﺍﻟﻌﺮﺑﻴﺔ", "display")         # presentation forms -> "العربية"
dhad.normalize("مُحَمَّد", "search")            # -> "محمد"
dhad.normalize(text, "search", disable=["strip_harakat"])
dhad.normalize(text, "search", enable=["teh_marbuta_to_heh"])

dhad.profiles()   # {"search": ("map_presentation_forms", ...), ...}
dhad.steps()      # name, lossy flag and summary of every step
dhad.explain("مـد", "embedding")   # one StepChange per step, with the edits
```

There is **no default profile**: `dhad.normalize(text)` raises `ProfileError`
listing the choices (`ProfileError` is also raised for an unknown step or
language). `enable` and `disable` take a list of step names. Use the **same profile for your index and your queries**;
mixing them silently hurts retrieval.

## Profiles

| Profile | Steps (in order) | Use it for |
|---|---|---|
| `quran-safe` | `strip_bidi_controls` | Quranic or other text where no letter or mark may change. |
| `display` | `map_presentation_forms`, `strip_stray_bidi_controls`, `fix_lam_alef_order` | Text shown to people. Nothing lossy. |
| `embedding` | `map_presentation_forms`, `strip_tatweel`, `strip_bidi_controls`, `fix_lam_alef_order` | Text sent to an embedding model. Light: models were trained on natural text. |
| `search` | `map_presentation_forms`, `strip_tatweel`, `strip_harakat`, `strip_quranic_recitation_marks`, `strip_quranic_pause_marks`, `strip_bidi_controls`, `unify_alef`, `digits_to_ascii`, `separators_to_ascii`, `fix_lam_alef_order` | Keyword / BM25 indexes and their queries. **Lossy** (see below). |

`teh_marbuta_to_heh` and `alef_maqsura_to_yeh` are available but **off in every
profile**; turn them on with `enable=[...]` if you need them.

Steps always run in one global order (the order of the table below), whatever
profile or `enable`/`disable` you use, so the same set of steps always gives the
same result.

## Steps

| Step | Lossy | What it does |
|---|---|---|
| `map_presentation_forms` | no* | Maps Arabic presentation forms (U+FB50–FDFF, U+FE70–FEFF), which PDFs often contain instead of real letters, to base letters. Uses an explicit table generated from the Unicode Character Database 18.0.0: 712 code points. A lam-alef ligature becomes two letters, lam then alef. |
| `fix_lam_alef_order` | no | Restores lam-alef ligatures that PDF producers (seen in Word and macOS output) store alef-first: an alef, then another alef form, then lam, at the start of a word (after an optional one-letter prefix `و ف ب ك`; not `ل`, because li- before al- is written `للـ` with no alef, so `لاإله` is the negation `لا` glued to the next word and is kept), becomes alef, lam, alef form: `اإلصدار` → `الإصدار`, `واألوامر` → `والأوامر`. That sequence never starts a correct Arabic word (maintainer's ruling, ADR-0024). It is not applied inside words, because text layers that lose spaces glue words together (`ذهباإلى`). It runs **last** in every profile, after the steps that delete or unify letters (tatweel, marks, alef forms), so that their output is repaired too and `normalize` stays idempotent. |
| `strip_tatweel` | no* | Removes tatweel (kashida) U+0640, a purely visual elongation: `مــحمد` → `محمد`. |
| `strip_harakat` | **yes** | Removes the harakat U+064B–0652 (fathatan, dammatan, kasratan, fatha, damma, kasra, shadda, sukun) and superscript alef U+0670: `مُحَمَّد` → `محمد`, `هٰذا` → `هذا`. |
| `strip_quranic_recitation_marks` | **yes** | Removes 16 Uthmani recitation marks attached to letters: Uthmani sukun U+06E1, open tanween U+08F0–08F2, small madd letters U+06E5–06E7 and U+08F3, small high madda U+06E4, the silent-letter zeros U+06DF/06E0, the iqlab meem U+06E2/06ED, small seen U+06DC/06E3 and small high noon U+06E8. Lets Uthmani text match plain spelling in search. |
| `strip_quranic_pause_marks` | **yes** | Removes the Quranic pause (waqf) marks attached to letters, U+06D6–06DB and U+06EA–06EC. |
| `strip_bidi_controls` | no* | Removes all 12 bidi controls: LRM U+200E, RLM U+200F, ALM U+061C, U+202A–202E, U+2066–2069. |
| `strip_stray_bidi_controls` | no | Removes only bidi controls that have no effect on display (see below). |
| `unify_alef` | **yes** | Maps `أ إ آ ٱ` (U+0623, 0625, 0622, 0671), and alef followed by combining maddah/hamza marks (U+0653–0655, also after harakat, as in canonical NFD order), to bare alef `ا`. Harakat are kept. |
| `teh_marbuta_to_heh` | **yes** | `ة` → `ه`. Off in every profile. |
| `alef_maqsura_to_yeh` | **yes** | `ى` → `ي`. Off in every profile. |
| `digits_to_ascii` | no* | Arabic-Indic digits U+0660–0669 and Persian/Urdu digits U+06F0–06F9 → `0`–`9`: `١٤٤٦` → `1446`. Separators are a separate step, `separators_to_ascii`. |
| `separators_to_ascii` | no* | The Arabic decimal separator `٫` U+066B → `.`, thousands separator `٬` U+066C → `,`, percent sign `٪` U+066A → `%`: `١٥٫٥٪` → `15.5%` and `٢٬٠٠٠` → `2,000` with `digits_to_ascii`, so ASCII queries match. The Arabic comma `،`, semicolon `؛` and question mark `؟` are not changed. Added to `search` after 0.1.0a1: an index built with 0.1.0a1 should be rebuilt (a saved `Manifest` reports the difference). |

\* Not lossy for meaning, but the original code points cannot be recovered.

### What the lossy steps cost

- **`strip_harakat`** merges words that differ only in vowels: `عَلِم` (he knew),
  `عِلْم` (knowledge) and `عَلَم` (flag) all become `علم`. This is usually what
  you want for search, because most real text has no harakat and queries rarely
  do. It is wrong when the vowels carry the meaning you need (Quranic, poetic or
  pedagogical text).
- **`unify_alef`** merges `أ`, `إ`, `آ`, `ٱ` and `ا`. Writers use them
  inconsistently, so unifying helps recall, but it loses the hamza and can merge
  distinct words (`أمل` hope, `آمل` I hope).
- **`teh_marbuta_to_heh`** and **`alef_maqsura_to_yeh`** fix common spelling
  variation (`مدرسة`/`مدرسه`, `مصطفى`/`مصطفي`) but merge real distinctions
  (`على` on / `علي` Ali). That is why they are off by default.

### What is deliberately left alone

- **ZWNJ U+200C and ZWJ U+200D** are never removed: ZWNJ carries meaning in
  Persian (`می‌خواهم`), and ZWJ builds emoji sequences.
- **Hamza and madda marks** U+0653–0655 are not harakat. Only `unify_alef`
  removes them, and only after an alef.
- **Marks for other languages** (U+0656–065F, most of U+08CA–08FF) are not removed
  by any step. Quranic marks are removed only by the two `strip_quranic_*` steps
  (in `search` only, never in `quran-safe`); the separate symbols end of ayah
  U+06DD, rub el hizb U+06DE and place of sajdah U+06E9 are always kept.
- **Presentation forms not mapped** (19, listed in `dhad/_unicode/tables.py`):
  spacing harakat such as U+FE70, the shadda ligatures U+FC5E–FC63, the phrase
  ligatures U+FDFA (ﷺ) and U+FDFB, whose expansion contains spaces, the Quranic
  stop signs U+FDF0/FDF1 (pause marks, not words), and the rial sign U+FDFC, a
  currency symbol. Code points in those blocks that are not
  presentation forms (U+FEFF, the ornate parentheses U+FD3E/FD3F, symbols,
  noncharacters) are not touched either.
- dhad does **not** apply blanket Unicode NFKC: it would expand ﷺ into a
  phrase, turn ﷼ into letters and change non-Arabic text.

### Stray bidi controls

`display` keeps bidi controls that can change how mixed Arabic/English text is
shown, and removes only those that provably do nothing under the Unicode
Bidirectional Algorithm (UAX #9):

- a PDF U+202C with no open embedding to close (UAX #9 rule X7 ignores it);
- an embedding or override initiator (U+202A, 202B, 202D, 202E) immediately
  followed by its PDF (an empty embedding);
- repeats of the same mark (`LRM LRM` → `LRM`).

Everything else is kept: unmatched initiators, unmatched PDIs and empty isolate
pairs can all change how neighbouring characters are displayed. In plain text
UAX #9 restarts pairing at each paragraph separator (newline, U+2029, ...), but in
HTML or Markdown a newline is just whitespace; a control is removed only if it has
no effect under **both** readings.
`embedding` and `search` remove all bidi controls, because they carry no meaning
for a model or an index.

## explain()

`dhad.explain(text, profile)` returns one `StepChange` per step that ran, in
order, with that step's input (`before`), output (`after`) and its `changes`.
Each `Change` has `start`, `old` and `new`; **`start` is an offset into that
step's input, not into the original text**, and adjacent edits are merged into
one `Change`. `explain()` runs in linear time, like `normalize()`.

## Reference for Arabic correctness

The **primary reference** for Arabic linguistic correctness in dhad (spelling,
terminology, the meaning of words, what a step may merge) is the
**King Salman Global Academy for Arabic Language** (مجمع الملك سلمان العالمي
للغة العربية), in particular:

- its *Arabic Computational Linguistics Standards* (معايير الحوسبة اللغوية
  العربية, published 2026-11-26), especially the section on supporting Arabic
  in software (معايير دعم اللُّغة العربية في التطبيقات الحاسوبية):
  <https://ksaa.gov.sa/ar/standards/computational-linguistics>;
- the *Riyadh Dictionary of Contemporary Arabic* (معجم الرياض للغة العربية
  المعاصرة) for word meanings: <https://dictionary.ksaa.gov.sa/>.

Code points and character properties come from the **Unicode Standard**
(UCD 18.0.0, UAX #9). Where the two meet, the Academy decides what is correct
Arabic and Unicode decides how it is encoded. Quranic orthography (Uthmani
marks) is outside the Academy's dictionaries; those choices were made by the
maintainer and are recorded in DECISIONS.md (ADR-0017).

**Status (2026-12-07):** dhad has been compared with the Academy's section on
supporting Arabic in software (معايير دعم اللُّغة العربية في التطبيقات الحاسوبية):
no conflict was found, and its standard on text cleaning before training
(remove diacritics only when the purpose calls for it, and decide the purpose
first) matches dhad's design. The full comparison is in
[STANDARDS_ALIGNMENT.md](STANDARDS_ALIGNMENT.md). The individual step choices
and the word meanings in the examples are not covered by that section; for
those the maintainer's review is the authority. dhad is an independent project and is not affiliated
with or endorsed by the Academy.

## Unicode version

Character tables are generated from the Unicode Character Database **18.0.0**
by `scripts/gen_unicode_tables.py` and committed, so results are the same on
every supported Python version (each Python ships a different Unicode version).
