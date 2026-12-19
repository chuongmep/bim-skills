---
name: document-writer
description: "Plans, writes and checks Word documents (.docx) on an organisation's own template - reports, proposals, procedures and SOPs, policies and manuals, memos and specifications - with document control, consistent styles and headings, plain clear writing, accessibility, and checks for styles outside the template, fake headings, leftover placeholders, tracked changes, comments and personal metadata before release. Use when the user asks to write, draft, restructure or review a document, report, manual, procedure, memo or proposal, especially for a company or client. Not for slides (presentation-deck), meeting minutes (meeting-notes), software and system documentation (technical-writing) or test plans and reports (test-documentation), emails (email-writer) or translation (translation-glossary)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Document writer

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Step 0: template gate

If the document goes to a client, a team or a management system, it must use that
organisation's template. **Ask in one message** (full list in
[assets/document-intake.md](assets/document-intake.md)):

1. The Word template (`.dotx`/`.docx`), or a recent approved document of the same kind.
2. Document control: number or file name, revision, status, author, reviewer, approver,
   confidentiality marking.
3. Audience and purpose: who reads it and what decision or action it supports.
4. Language, length, deadline and source material.

| Answer | Do this |
|---|---|
| Template given | Use only its styles. No direct formatting and no new styles |
| Style guide only | Use the default Word styles changed to the guide's fonts and colours. Say so in the handover |
| Nothing, and the user confirms | Use clean default styles. Write "not on organisation template" in the handover |
| Personal draft | Skip the gate, but ask once whether a template exists |

Never invent logos, numbers, approvals or signatures. Leave a visible placeholder instead.

## Step 1: inspect the template

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/document-writer/scripts/docx_template.py inspect template.dotx      # styles, page setup, header/footer, placeholders
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/document-writer/scripts/docx_template.py convert template.dotx base.docx
```

Map each part of the document to a style by its exact name.

## Step 2: outline, then write

1. Pick a structure from [references/document-types.md](references/document-types.md)
   and confirm the outline with the user before writing the body.
2. Put the purpose and the key message on the first page. Each heading should state
   what its section concludes.
3. Write to [references/writing-style.md](references/writing-style.md).
4. Every number names its source. Mark inferences as `Assumption:`.

## Step 3: build

Create or edit the file with Anthropic's **docx** skill
(`/plugin install document-skills@anthropic-agent-skills` after
`/plugin marketplace add anthropics/skills`). Give it the converted template, the style
map and the approved text.

Without that skill, use python-docx on `base.docx`:
`doc.add_paragraph(text, style="Heading 1")` with the template's style names. Then fill
the placeholders and delete the sample text.

* **Numbering:** numbered headings and lists come from the template's multilevel list
  linked to the heading and list styles. Never type numbers. python-docx cannot create
  numbering definitions, so reuse the template's list styles.
* **Sections:** landscape pages and a different header need a section break. Unlink a
  section's header from the previous one only when it really differs.
* **Fields:** python-docx cannot refresh fields. Set `<w:updateFields w:val="true"/>` in
  `word/settings.xml`, so Word offers to update contents and cross-references when the
  file is opened, and say so in the handover.
* **Accessibility:** every picture has alt text (or is marked decorative), tables have
  a header row set to repeat, heading levels are not skipped, the document language is
  set, and colour is never the only carrier of meaning. Export PDFs with document
  structure tags (Word: Save as PDF, Options, "Document structure tags for
  accessibility"). Text contrast at least 4.5:1, 3:1 for large text (18 pt, or 14 pt
  bold), as in WCAG 2.2 SC 1.4.3. Last verified: 2026-12-17 (w3.org/TR/WCAG22).

## Step 4: check and hand over

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/document-writer/scripts/docx_template.py check report.docx --template template.dotx   # exit 1 = findings
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/document-writer/scripts/docx_template.py release-check report.docx                      # before it leaves the company
```

`check` reports styles not in the template, bold body text used as headings, skipped or
empty headings (also custom heading styles with an outline level, and headings inside
tables and text boxes), leftover placeholders and an empty Title property. Fix them.
On stderr it names other [bracketed] text, such as `[ISO 9001]` or a label in another
language (`[Projektname]`): decide for each whether it is a placeholder.

`release-check` lists what the reader must not see: tracked changes, comments, hidden
text (set directly or by a style), personal metadata (author, last modified by, company,
manager, reviewer names, custom properties, path of the attached template), links to
local or network files, pictures without alt text, tables without a repeating header row,
no proofing language, direct formatting on body text, and fields that will not refresh.
Accept or reject tracked changes only with the user's decision. `--allow-metadata` skips
all personal metadata when the user wants to keep it (document control often uses custom
properties); read the list once before you use it.
Then:

1. Update the fields: contents, cross-references, page numbers (Word: Ctrl+A, F9).
2. Read the first page as the audience would.
3. Confirm that document control matches Step 0.
4. Hand over the file path, the template used, the assumptions to confirm and the open
   placeholders.

## Pitfalls

* python-docx cannot open a `.dotx`; run `convert` first and build on `base.docx`.
* Bold body paragraphs used as headings are missing from the contents and the navigation
  pane; apply the template's heading styles.
* Template sample text and empty placeholders left behind; the check flags them, so fix
  every finding before handover.
* Accepting or rejecting reviewers' tracked changes without the user's say-so.

## Limits

* python-docx does not render, paginate or calculate fields, and cannot open `.doc` or
  run `.docm` macros. Page breaks, widows and the contents page are only right after
  Word (or LibreOffice) has laid the document out: open it and look.
* `check` reads the main body only for headings and styles (paragraphs in tables and
  text boxes included); headers, footers (first and even pages too) and notes are read for
  placeholders.
* `release-check` reads the package XML: it cannot see text that is white on white,
  covered by a shape, or inside embedded objects (an embedded workbook keeps its own
  data and metadata).
* The fake-heading rule is a heuristic (short, all bold, no final full stop, body style);
  bold one-line paragraphs on purpose are also reported.
