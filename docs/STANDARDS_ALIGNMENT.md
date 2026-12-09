# Alignment with the Academy's standards

dhad's primary reference for Arabic correctness is the King Salman Global
Academy for Arabic Language (مجمع الملك سلمان العالمي للغة العربية). This page
compares dhad with the Academy's *Arabic Computational Linguistics Standards*
(معايير الحوسبة اللغوية العربية, published 2026-11-26,
<https://ksaa.gov.sa/ar/standards/computational-linguistics>).

dhad is an independent project. This is our own reading of the published
standards, not an assessment, certification or endorsement by the Academy.
Standard titles are quoted in Arabic as published; section labels follow the
page's own numbering.

## Sections reviewed

| Section | Reviewed | Relevant to dhad |
|---|---|---|
| معايير بناء المنصات الرقمية لتعليم اللغة العربية لغة ثانية (110 standards) | 2026-12-07 | No: e-learning platforms. |
| **معايير دعم اللُّغة العربية في التطبيقات الحاسوبية** (70 standards) | 2026-12-07 | **Yes**, see below. |
| معايير بناء المعاجم الرقمية العامة | not yet | Unlikely. |
| معايير بناء المعاجم المختصة (122 standards) | 2026-12-07 | No: dictionary design. Its search standards (prefixes, suffixes, morphological patterns, spelling suggestions) concern dictionary search engines and echo the gap noted below. |
| **معايير بناء المدونات اللُّغوية** (47 standards) | 2026-12-07 | **Yes**, see below. |
| معايير توسيم المدونات اللُّغوية العربية | not yet | Possibly. |

## معايير دعم اللُّغة العربية في التطبيقات الحاسوبية

| Standard (section) | What it asks | dhad | Status |
|---|---|---|---|
| حفظ الحروف العربية بصيغة الرمز المُوحَّد Unicode (أولًا) | Arabic stored as Unicode. | `map_presentation_forms` turns presentation-form code points, which many PDFs contain, back into standard Unicode letters, using tables generated from the Unicode Character Database 18.0.0. | Aligned |
| استخدام ترميز UTF-8 لدعم الأحرف العربية (سابعًا) | UTF-8 everywhere; no garbled characters. | All file I/O in dhad's code is UTF-8, enforced by a lint rule and tested on Windows without UTF-8 mode. `load()` flags garbled lines (U+FFFD, private-use characters, Arabic decoded with the wrong code page) with `text.garbled_lines`. | Implemented (0.1.0a1) |
| إزالة علامات التشكيل عند الرغبة في تدريب نموذج يتجاهل الحركات / تنقية النصوص من الأخطاء (ثامنًا، معالجة النصوص قبل التدريب) | Removing diacritics suits some applications; others (e.g. training a model for case endings) should keep them. **The purpose must be decided first** and the cleaning set before training. | Diacritics are removed only by the `strip_harakat` step, which runs in the `search` profile and nowhere else by default; `display`, `embedding` and `quran-safe` keep them, and every step can be turned on or off. There is **no default profile**, so the caller always states the purpose. | Aligned |
| مراعاة اتجاه الخط العربي من اليمين إلى اليسار؛ دعم استخدام علامات التشكيل؛ ظهور الحروف بشكلها الطبيعي … كالمدود (ثانيًا) | Correct right-to-left direction; support diacritics; elongations (e.g. «مـثـال») shown properly. | The `display` profile keeps diacritics and tatweel and removes only bidi controls that have no effect on display. `fix_order` repairs reversed (visual-order) text; `load()` applies it to PDF pages. | Implemented (0.1.0a1) |
| كتابة الحروف والأرقام العربية بصيغة رقمية على شكل نص (ثانيًا) | Arabic as text, not images. | dhad outputs text. Pages without a usable text layer are marked `needs_ocr`, and can be recognized with an OCR provider (`load(path, ocr=...)`). | Implemented (0.1.0a1) |
| استعمال المُقسِّمات المعتمدة؛ التحقُّق من كون المُقسِّم مُهيَّأً للُّغة العربية (ثامنًا) | Use established tokenizers (BPE, SentencePiece) and check they suit Arabic. | `dhad.tokens.report()` measures how each tokenizer handles Arabic text (tokens per word and per character, ratio to an English text with the same content). | Implemented (0.1.0a1) |
| استعمال المرادفات والتصريفات في بحث التطبيق (سابعًا، استعمال خصائص العربية في البحث) | Search should understand synonyms and inflections. | **Not covered.** The `search` profile unifies spelling variants (alef forms, diacritics, digits) but does no stemming, lemmatization or synonym expansion. | Gap, documented in "What dhad does not do" |
| استعمال المعالجات النصية الشائعة، مثل فراسة وتقسيم (ثامنًا) | Use established Arabic text processors. | dhad does not bundle one. Any integration would first need a license review under dhad's rules (no copyleft or non-commercial licenses in the core). | Not applicable now |
| التحقُّق من الفواصل العشرية حسب الشائع في البلد (خامسًا، التوطين) | Respect local decimal separators. | `digits_to_ascii` converts digits only and leaves `٫` U+066B and `٬` U+066C unchanged. | Consistent |

## معايير بناء المدونات اللُّغوية

| Standard (section) | What it asks | dhad | Status |
|---|---|---|---|
| وضوح الهدف المُحدَّد من بناء المدونة (أولًا) | State the purpose of the corpus before building it. | Same principle as above: a profile must always be named; there is no default. | Aligned |
| الاتساق في مواد المدونة المُعالَجة (ثالثًا، تنظيف النصوص من الرموز وتوحيد هيكلها) | Apply the same cleaning rules consistently to every item. | Steps always run in one global order, every profile is idempotent (property-tested), and `explain()` shows what changed. `Manifest` records the profile and exact step list next to an index and warns when queries are processed differently. | Aligned |
| حذف علامات التنسيق الخاصة، مثل HTML (ثالثًا) | Remove markup such as HTML from collected text. | **Not done by dhad.** dhad cleans Arabic text; removing HTML is left to the caller's HTML parser. | Out of scope, documented |
| توافق الترميز (encoding)؛ التحقق من اتساق الترميز (ثالثًا، استخدام ترميز معياري) | UTF-8, consistent across all items. | UTF-8 throughout; `load()` flags pages with garbled encoding (`text.garbled_lines`) and rejects files that are not UTF-8. | Implemented (0.1.0a1) |
| التحقق من التوافق مع رخصة استخدام المواد اللُّغوية (ثانيًا) | Check the license of every collected text. | Hard rule: real documents are committed only if openly licensed, with source and license in `corpus/MANIFEST.yaml`; private samples are git-ignored. | Aligned |
| فصل البيانات الوصفية عن مواد المدونة (رابعًا) | Keep metadata separate from the text. | Chunks carry page, source and heading as fields, never mixed into the text. | Implemented (0.1.0a1) |
| ترقيم الإصدارات؛ توثيق الإصدارات (رابعًا) | Version and document every release. | Semantic versioning, CHANGELOG, and pinned Unicode data, so a given version always gives the same output. | Aligned |
| حماية البيانات وضمان خصوصيتها (رابعًا) | Protect data and privacy. | Offline by default, no telemetry, no network calls. | Aligned |

### What these standards do not settle

The section does not specify the individual choices inside dhad's steps:
unifying alef forms, teh marbuta and alef maqsura, hamza, Quranic recitation
and pause marks, presentation-form exceptions, or bidi controls. Those remain
documented decisions (DECISIONS.md, ADR-0011 to ADR-0017), made by the
maintainer. The meanings used in the examples in docs/normalization.md have not
yet been checked against the Riyadh Dictionary, because its entries could not
be read programmatically.
