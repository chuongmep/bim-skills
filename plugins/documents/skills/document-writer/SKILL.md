---
name: document-writer
description: "Plans, writes and checks Word documents (.docx) on an organisation's own template - reports, proposals, procedures and SOPs, policies and manuals, memos and specifications - with document control, consistent styles and headings, plain clear writing, and a final check for styles outside the template, fake headings and leftover placeholders. Use when the user asks to write, draft, restructure or review a document, report, manual, procedure, memo or proposal, especially for a company or client. Not for slides (presentation-deck), meeting minutes (meeting-notes), software and system documentation (technical-writing) or test plans and reports (test-documentation)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Document writer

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
uv run scripts/docx_template.py inspect template.dotx      # styles, page setup, header/footer, placeholders
uv run scripts/docx_template.py convert template.dotx base.docx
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

## Step 4: check and hand over

```bash
uv run scripts/docx_template.py check report.docx --template template.dotx   # exit 1 = findings
```

The check reports styles not in the template, bold body text used as headings, skipped
or empty headings, leftover placeholders and an empty Title property. Fix them. Then:

1. Update the fields: contents, cross-references, page numbers.
2. Read the first page as the audience would.
3. Confirm that document control matches Step 0.
4. Hand over the file path, the template used, the assumptions to confirm and the open
   placeholders.

## Pitfalls

* python-docx cannot open a `.dotx`; run `convert` first and build on `base.docx`.
* python-docx does not update fields: contents, cross-references and page numbers stay
  stale until they are updated in Word (or LibreOffice).
* Bold body paragraphs used as headings are missing from the contents and the navigation
  pane; apply the template's heading styles.
* Template sample text and empty placeholders left behind; the check flags them, so fix
  every finding before handover.
* Accepting or rejecting reviewers' tracked changes without the user's say-so.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
