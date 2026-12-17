---
name: translation-glossary
description: "Translates documents, slides and spreadsheets between any pair of languages with a terminology glossary - building the glossary before translating, keeping the original layout and styles, locale rules for numbers, dates and addresses, what never to translate, and a check that approved terms were used and rejected ones were not. Use when the user asks to translate a document, deck or workbook, produce a bilingual version, or keep terminology consistent across translations. Not for writing new content (document-writer, presentation-deck)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Translation with a glossary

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
* Ask whether the organisation or the client has a glossary or a translation memory.
  Theirs takes priority.
* `avoid` lists the wrong translations you have seen. The check flags them.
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
* Check text length. Languages differ in length (German often runs about 30 % longer
  than English; Chinese or Japanese much shorter), so check slide text boxes and table
  cells for overflow.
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

## Step 3: check

```bash
uv run scripts/glossary_check.py target.docx --glossary glossary.csv --source source.docx
```

* `avoided-term`: a rejected translation is in the target.
* `missing-translation`: a glossary term appears in the source, but its approved
  translation is not in the target.
* Text is compared after Unicode NFC normalisation, so decomposed accents still match.
  Translations may carry the target's plural endings: `--plural-suffixes "s,es"` is the
  default (English); set it for other targets (German: `"e,en,n,s"`) or `""` for none.

The script reads `.docx` (body, all headers and footers, text boxes, footnotes), `.pptx`
(including grouped shapes and notes), `.xlsx` (text cells and sheet names, not formulas),
`.txt` and `.md`, and exits with code 1 when it has
findings. After it passes, read the target once as a native reader would, then compare
the numbers, names and dates with the source.

## Hand over

Hand over the translated file, the updated glossary (with new terms added), the open
`[TBC]` items and the check result.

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

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
