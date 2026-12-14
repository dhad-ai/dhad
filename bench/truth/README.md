# Ground truth for dhad's benchmark

One file per scored page: `<document id>-p<page>.txt` (ids and pages in
`bench/dataset.json`). A file is committed here only after the maintainer has
checked it against the page image. It is never generated from dhad's output,
and never from the text layer of the PDF: the text layers in this dataset have
the defects dhad repairs (lam-alef stored alef-first, reversed words, mirrored
brackets, stretched letters), so correcting them by rule would be running dhad.
Drafts are transcribed from the rendered page image and then verified.

**Status (2026-12-13): provisional.** The maintainer adopted the 20 drafts as
they are, to be checked against the page images later. Until then results from
these files are labelled provisional and are not published as verified. Words
the transcriber doubted are kept with their best reading (the `[?]` marks were
removed); known gaps: some drafts leave out the running header, and diacritics
on the low-resolution BOE images are a best reading. `../questions.json` has the
same status; its `evidence` field quotes the answering phrase from the page.

## Transcription rules

- **What:** all printed text of the page, in reading order (right to left, top
  to bottom; right column first). Includes running headers and footers, page
  numbers, letterhead text (المملكة العربية السعودية، الرقم، التاريخ ...),
  headings, list numbers, footnotes and figure or table captions and source
  notes.
- **Left out:** text inside stamps and seals, the emblem, handwriting, and text
  inside charts, maps and diagrams (axis labels, legends). Tables: transcribed
  row by row, cells separated by a space, right cell first.
- **Characters exactly as printed:** Arabic-Indic digits stay Arabic-Indic,
  ASCII digits stay ASCII; hamza, alef forms, ta marbuta and alef maqsura as
  printed; diacritics only where printed. Latin text as printed.
- **Not transcribed:** tatweel (kashida) used to stretch words for
  justification, and blank fill-in lines (`ــــــ`).
- **Brackets and punctuation** in logical order: `(المصدر)`, `«...»`. List
  markers as printed (`-`, `•`, `■`, `١-`). A footnote marker as `(1)`.
- **Dates and references with slashes** in the order they are read and typed
  in Saudi documents, day first: `٥/٦/١٤٣٦هـ` (displayed with the year on the
  left), `(أ/٩٠)`, `م/٢٠`. **Percentages** number first: `61%`, `75٪` (the
  sign as printed). Superscript digits are written as ordinary digits (`م3`).
- **Tatweel** is kept only where it is part of an abbreviation: `هـ`, `الـ`,
  `لـ`, `بـ`.
- **Logos** (the organization's logo and the text that is part of it, such as
  a bilingual name on a sidebar) are left out like the emblem; a calligraphic
  basmala at the top of a page is transcribed.
- **Lines:** one line per printed line. Whitespace runs count as one space in
  the metrics, so line breaks and spacing do not change the score.
- **Unsure:** a draft may mark a doubtful word with `[?]`; the maintainer
  resolves every mark before the file is committed.
