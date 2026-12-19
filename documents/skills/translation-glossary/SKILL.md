---
name: translation-glossary
description: "Translates documents, slides and spreadsheets between any pair of languages with a terminology glossary - building the glossary before translating, keeping the original layout and styles, locale rules for numbers, dates and addresses, what never to translate, and a check that approved terms were used and rejected ones were not. Use when the user asks to translate a document, deck or workbook, produce a bilingual version, or keep terminology consistent across translations. Not for writing new content (document-writer, presentation-deck), short emails (email-writer) or company term wikis (knowledge-management)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Translation with a glossary

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Step 1: glossary first

Before translating, build or reuse `glossary.csv` and confirm it with the user:

```csv
term,translation,avoid
Vertrag,contract,
Jahresabschluss,financial statements,financial report
maîtrise d'œuvre,design team,project management
```

One glossary per language pair and direction (the sample mixes German and French sources
only to show the format).

* Collect the terms from the source: job titles, contract terms, product or system
  names, and recurring technical terms.
* Ask whether the organisation or the client has a termbase or translation memory.
  Theirs takes priority. Ask for exchange formats (TBX for terms, TMX for translation
  memory, XLIFF for files in progress) and convert only the approved terms to
  `glossary.csv`.
* `avoid` lists the wrong translations you have seen. The check flags them. Separate
  several with `;`, or with `|` when the CSV itself uses `;` (Excel in many locales).
* Add inflected forms whose stem changes (Vertrag, Verträge) as separate rows: the check
  matches plural endings, not stem changes.
* The example above is only a format sample. Field-specific glossaries (law, finance,
  engineering) come from the user or the field's own skill; do not copy terms from
  memory.

## Step 2: translate in place

* **Edit a copy of the file** (with the docx, pptx or xlsx skill) and replace the text
  run by run. Keep the styles, numbering, tables, fields and layout. Do not rebuild the
  document.
* Translate the meaning, not each word. Keep the tone and level of formality of the
  original.
* **Do not translate** names of people and companies, codes and document numbers, file
  names, URLs, units, formulas, product names, or quoted legal titles (add a translation
  in brackets if it helps).
* Check text length. Short strings grow most: from English into European languages, text
  under 10 characters can double or triple, text over 70 characters grows by about 30 %.
  Chinese, Japanese and Korean use fewer characters, but each is about twice as wide as a
  Latin letter and needs more line height, so the box does not shrink. Check slide titles,
  table headers and buttons first. Last verified: 2026-12-17 (W3C "Text size in
  translation").
* Do not send a confidential document to an external machine-translation service without
  the user's approval.
* Mark anything ambiguous as `[TBC: …]` and list it for the user. Do not guess.

## Locale rules

Look up each item for the target locale; the columns below are examples.

| Item | en-GB | en-US | de-DE | fr-FR |
|---|---|---|---|---|
| Decimal and thousands separators | `1,234,567.89` | `1,234,567.89` | `1.234.567,89` | `1 234 567,89` (narrow space) |
| Date order | `16/12/2026`, `16 December 2026` | `12/16/2026`, `December 16, 2026` | `16.12.2026` | `16/12/2026` |
| Currency placement | `£1,500` | `$1,500` | `1.500 €` | `1 500 €` |
| Address order | house number before street | house number before street | street before house number, postcode before town | house number before street, postcode before town |
| Forms of address | Dear Ms Smith | Dear Ms. Smith | Sehr geehrte Frau Schmidt | Madame, |

* ISO `2026-12-16` is safe in technical documents in any locale.
* Convert number and date formats when the target audience is in the other locale.
* Keep addresses as written in the source (official names and administrative units),
  and translate only the labels around them.

## Target script and layout

* **Proofing language:** set the language of the translated text to the target (`w:lang`
  on Word runs and styles, `lang` on PowerPoint runs). Otherwise spell check and screen
  readers treat it as the source language.
* **Fonts:** check that the template fonts contain the target script. Missing glyphs show
  as boxes or are replaced. PowerPoint themes and Word styles hold separate fonts for
  East Asian and complex scripts; set those, not only the Latin font.
* **Right-to-left** (Arabic, Hebrew): set paragraph and table direction to RTL, check
  mirrored tables, lists and page layout, and keep numbers, codes and Latin names
  left-to-right.

## Step 3: check

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/translation-glossary/scripts/glossary_check.py target.docx --glossary glossary.csv --source source.docx
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/translation-glossary/scripts/glossary_check.py target.docx --glossary glossary.csv --source source.docx --compare-counts --compounds
```

* `avoided-term`: a rejected translation is in the target.
* `missing-translation`: a glossary term appears in the source, but its approved
  translation is not in the target.
* `count-mismatch` (with `--compare-counts`): the approved translation appears fewer times
  than the term in the source. A hint only: pronouns and merged sentences change counts.
* `--compounds` also finds source terms inside compound words (Vertrag in Mietvertrag).
* Terms in scripts without spaces (Chinese, Japanese, Korean, Thai, Lao, Khmer, Myanmar)
  match as substrings, because there are no word boundaries to respect.
* The glossary and `.txt`/`.md` files may be UTF-8, UTF-16 or cp1252; `,`, `;` or tab
  separators are detected.
* Decomposed accents, curly quotes, tabs, line breaks and non-breaking spaces do not hide a
  match. Glossary rows without a term or a translation are named on stderr, not checked.
  Translations may carry the target's plural endings: `--plural-suffixes "s,es"` is the
  default (English); set it for other targets (German: `"e,en,n,s"`) or `""` for none.

The script reads `.docx` (body, all headers and footers, text boxes, footnotes), `.pptx`
(including grouped shapes and notes), `.xlsx` (text cells and sheet names, not formulas),
`.txt` and `.md`, and exits with code 1 when it has
findings. After it passes, read the target once as a native reader would, then compare
the numbers, names and dates with the source.

## Hand over

Hand over the translated file, the updated glossary (with new terms added), the open
`[TBC]` items and the check result. For important documents also hand over a
two-column review table, so a reviewer can check line by line:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/translation-glossary/scripts/bilingual_table.py source.docx target.docx --glossary glossary.csv --output review.csv
```

`https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/translation-glossary/scripts/bilingual_table.py` pairs paragraphs (`.docx`), slide paragraphs (`.pptx`) or
text cells (`.xlsx`) by position and flags segments left untranslated, numbers that
differ in value, sign or `%`, and glossary terms missing in the pair. It does not read
headers, footers, footnotes or speaker notes. A lone `1.234` can mean 1234 or 1.234, so
check such numbers by eye. It assumes the
translation was edited in place; when the segment counts differ it warns, because the
pairs after the first difference are shifted.

For a formal review process, ISO 17100 (translation services: translation plus a revision
by a second linguist) and ISO 18587 (full post-editing of machine translation) describe
the steps; cite them, do not reproduce them. Editions current at last check: ISO
17100:2015 with Amd 1:2017, ISO 18587:2017; second editions of both are in preparation.
Last verified: 2026-12-17 (iso.org).

## Pitfalls

* A sentence is often split across several runs (formatting, spell-check marks);
  translating run by run breaks the grammar. Translate the paragraph, then reapply the
  formatting to the matching words.
* Text inside formulas (`="Total "&A1`) is neither translated by cell edits nor read by
  the check; review formulas by hand.
* Translated sheet names over 31 characters are rejected by Excel; shorten them.
* Converting amounts or currencies: keep amounts unchanged unless the user asks.
* `missing-translation` on inflected target languages: set `--plural-suffixes` for the
  target, then review the remaining findings by hand.

## Limits

* This skill does not produce certified or sworn translations; those need a qualified
  translator. Legal, medical and safety texts need a review by a qualified native speaker.
* `glossary_check.py` checks that terms are present or absent, not that each sentence is
  translated correctly. It does not align sentences.
* It does not match stem changes or case endings that are not suffixes (Vertrag,
  Verträge; Slavic cases), and in scripts without spaces a short term can match inside a
  longer word.
* It does not read charts, SmartArt, slide masters and layouts, Excel comments, or text
  in images and formulas.

## Resources

When the user wants machine translation run on their own machines (confidential texts,
offline work), read [references/resources.md](references/resources.md).
