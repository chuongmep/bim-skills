---
name: translation-glossary
description: Translates documents, slides and spreadsheets between languages (Vietnamese and English first) with a terminology glossary - building the glossary before translating, keeping the original layout and styles, locale rules for numbers, dates and addresses, what never to translate, and a check that approved terms were used and rejected ones were not. Use when the user asks to translate a document, deck or workbook, produce a bilingual version, or keep terminology consistent across translations. Not for writing new content (document-writer, presentation-deck).
---

# Translation with a glossary

## Step 1: glossary first

Before translating, build or reuse `glossary.csv` and confirm it with the user:

```csv
term,translation,avoid
hợp đồng,contract,
báo cáo tài chính,financial statements,financial report
phòng nhân sự,HR department,personnel room
```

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
* Check text length. Vietnamese and English differ in length, so check slide text boxes
  and table cells for overflow.
* Mark anything ambiguous as `[TBC: …]` and list it for the user. Do not guess.

## Locale rules

| Item | Vietnamese (vi-VN) | English (en-GB / en-US) |
|---|---|---|
| Numbers | `1.234.567,89` | `1,234,567.89` |
| Dates | `16/12/2026` | `16 December 2026` / `December 16, 2026` (or ISO `2026-12-16` in technical documents) |
| Currency | `1.500.000 đồng` or `1.500.000 VNĐ` | `VND 1,500,000` |
| Address | Number, street, ward or commune (phường/xã), province or city (tỉnh/thành phố). No district level since 1 Jul 2025; old addresses may still show quận/huyện: keep them as in the source | The same order works, with commas |
| Forms of address | Kính gửi Ông/Bà, Anh/Chị | Dear Mr/Ms … |

Convert number and date formats when the target audience is in the other locale. Keep
amounts unchanged; never convert currencies unless asked.

## Step 3: check

```bash
uv run scripts/glossary_check.py target.docx --glossary glossary.csv --source source.docx
```

* `avoided-term`: a rejected translation is in the target.
* `missing-translation`: a glossary term appears in the source, but its approved
  translation is not in the target.

The script reads `.docx` (body, all headers and footers, text boxes, footnotes), `.pptx`
(including grouped shapes and notes), `.xlsx` (text cells and sheet names, not formulas),
`.txt` and `.md`, and exits with code 1 when it has
findings. After it passes, read the target once as a native reader would, then compare
the numbers, names and dates with the source.

## Hand over

Hand over the translated file, the updated glossary (with new terms added), the open
`[TBC]` items and the check result.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
