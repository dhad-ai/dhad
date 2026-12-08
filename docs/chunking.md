# Chunking, token counts and manifests

```python
import dhad

text = "# المقدمة\nذهب الطالب إلى المكتبة. قرأ كتابا عن تاريخ العلوم.\n\n# الخاتمة\nعاد إلى البيت."
chunks = dhad.chunk(text, tokenizer="chars", max_tokens=100)
assert [c.heading for c in chunks] == ["المقدمة", "الخاتمة"]
assert chunks[0].text == "# المقدمة\nذهب الطالب إلى المكتبة. قرأ كتابا عن تاريخ العلوم."
assert chunks[0].token_count == len(chunks[0].text)
```

`dhad.chunk(source, *, tokenizer, max_tokens=512, overlap=0)` splits a string
or a loaded `Document` into `Chunk`s of at most `max_tokens` tokens. Each chunk
has `text`, `index`, `token_count`, `tokenizer`, `pages`, `source` and
`heading`.

## Tokenizers

There is **no default tokenizer**: a token budget only means something for the
model you embed with, so the choice is always visible. Pass one of:

| `tokenizer=` | Needs | Counts |
|---|---|---|
| `"chars"` | nothing | code points (a rough stand-in) |
| `"o200k_base"`, `"cl100k_base"`, ... or `"tiktoken:<name>"` | `pip install "dhad[tokens]"` | tokens of that tiktoken encoding |
| `"hf:<model id>"` or `"hf:<model id>@<revision>"` | `dhad[tokens]` | tokens of the model's `tokenizer.json` |
| a path to a `tokenizer.json` | `dhad[tokens]` | the same, from a file |
| a `tiktoken.Encoding` or `tokenizers.Tokenizer` object | the library | its tokens |
| any object with `name` and `count(text) -> int` | nothing | whatever it counts |

**Offline by default.** Named tokenizers are read from the local cache only
(tiktoken's cache, or the Hugging Face cache). If a tokenizer is not cached,
dhad raises `TokenizerError` instead of downloading it. Pass
`allow_download=True` to allow the download; dhad then logs a warning on the
`dhad` logger for each one. Counting special-token text such as
`<|endoftext|>` treats it as ordinary text.

<!-- skip: needs a downloaded tokenizer -->
```python
chunks = dhad.chunk(doc, tokenizer="o200k_base", max_tokens=512, allow_download=True)
```

`dhad.tokens.counter(tokenizer)` returns the counter itself, to reuse it.
`fallback="chars"` counts characters, with a `FallbackTokenizerWarning`, when
the tokenizer's library is not installed.

## Where chunks are cut

Boundaries, coarsest first:

1. **Markdown headings** (`#` to `######` at the start of a line, indented at
   most 3 spaces, outside fenced code blocks) always start a new chunk.
   `Chunk.heading` is the nearest heading before the chunk's text. A heading
   longer than the budget is split like any other text.
2. **Paragraphs** (separated by a blank line) and **pages**.
3. Only when a piece is over budget: **sentence ends** (`.` `!` `?` `؟` `۔`
   `…`), then **semicolons** (`؛` `;`), then **commas** (`،` `,`), then
   **spaces**.

A delimiter counts only when whitespace follows it, so `1,000`, `3.5`, URLs
and e-mail addresses are never split. Text is **never cut inside a word**; a
single word longer than the budget (a very long URL, say) becomes a chunk of
its own, with a `token_count` above `max_tokens`.

Within a page, a chunk's text is an exact slice of the page's text; a chunk that
spans pages joins its page slices with a blank line. `chunk()` does not
normalize, reorder or clean anything.

## Documents and pages

```python
doc = dhad.Document(
    pages=(
        dhad.Page(number=1, text="الصفحة الأولى.", verdict="ok", issues=(), source="text-layer"),
        dhad.Page(number=2, text="الصفحة الثانية.", verdict="ok", issues=(), source="text-layer"),
    ),
    source="report.pdf",
    language="ar",
)
(c,) = dhad.chunk(doc, tokenizer="chars")
assert c.pages == (1, 2)
assert c.source == "report.pdf"
```

Pages with the verdict `needs_ocr` are left out. To normalize and keep page
numbers, normalize the document, not its text:

```python
clean = doc.normalized("embedding")
chunks = dhad.chunk(clean, tokenizer="chars")
assert chunks[0].pages == (1, 2)
```

## Overlap

`overlap=n` repeats up to `n` tokens from the end of a chunk at the start of the
next one, in **whole units** (sentences, or smaller pieces where a sentence was
split). A unit longer than `n` is not repeated, so the actual overlap can be
smaller than `n`, or zero. There is no overlap across a heading. `overlap` must
be less than `max_tokens`.

```python
text = "الجملة الأولى قصيرة. الجملة الثانية قصيرة. الجملة الثالثة قصيرة."
a, b = dhad.chunk(text, tokenizer="chars", max_tokens=45, overlap=25)
assert a.text == "الجملة الأولى قصيرة. الجملة الثانية قصيرة."
assert b.text == "الجملة الثانية قصيرة. الجملة الثالثة قصيرة."
```

## Token cost report

Arabic usually needs more tokens than English for the same content, and the gap
differs between tokenizers. `dhad.tokens.report` counts a text with several
tokenizers; with `baseline=` (the same content in English) it also gives the
ratio. Cost appears only if you pass `price_per_million`: dhad never assumes a
price.

```python
arabic, english = dhad.tokens.sample()  # a short paragraph written for dhad, in both languages
r = dhad.tokens.report(arabic, tokenizers=["chars"], baseline=english)
(chars,) = r.stats
assert chars.tokens == len(arabic)
assert chars.ratio_to_baseline == len(arabic) / len(english)
print(r.table())  # Markdown
```

<!-- skip: needs downloaded tokenizers -->
```python
r = dhad.tokens.report(arabic, tokenizers=["o200k_base", "hf:<model id>"], baseline=english,
                       price_per_million={"o200k_base": 0.10}, allow_download=True)
```

The sample is one paragraph, so its ratios describe that paragraph only;
measure your own documents before drawing conclusions.

## Manifests: index and queries must match

If documents are normalized with one profile and queries with another (harakat
stripped from documents but not from queries, for example), retrieval quietly
gets worse. A `Manifest` records how an index was built: dhad version,
language, profile, the exact steps that ran (after `enable`/`disable`),
tokenizer and chunk budget. Save it next to the index.

```python
m = dhad.Manifest(profile="search", tokenizer="chars", max_tokens=512)
assert m.steps == dhad.profiles()["search"]

import warnings
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    mismatches = m.check("embedding")      # queries normalized with another profile
assert mismatches[0].field == "steps"
assert caught[0].category is dhad.NormalizationMismatchWarning

query = m.normalize("مُحَمَّد")             # the index's settings, applied to a query
assert query == dhad.normalize("مُحَمَّد", "search")
```

`m.save(path)` writes UTF-8 JSON; `dhad.Manifest.load(path)` reads it back
(`InputError` if the file is malformed). `check()` compares **steps**, not
profile names, so `search` with `disable=["strip_harakat"]` is a mismatch with
plain `search`. A manifest made by another dhad version is reported as an
`info` mismatch, because a step's behaviour can change between versions; if
this version resolves the profile to other steps, `normalize()` warns.

## What chunking does not do

* No semantic or embedding-based splitting: boundaries are structural.
* Headings are detected only in Markdown form (`# Title`). PDF headings
  (larger fonts) are not detected yet.
* Tables and lists are chunked as paragraphs.
* `"chars"` is not a token count; use the tokenizer of your embedding model.
