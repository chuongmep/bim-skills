---
name: transmittal
description: "Issues project information with a transmittal - transmittal content (number, from and to, date, purpose of issue, ISO 19650 status and suitability codes, revisions), document register with revision and suitability, issue checks before sending (file names, revisions, sheet versus register match, PDF, DWG and IFC sets, file integrity, superseded files removed), distribution matrix, CDE-based issue versus email or file share, acknowledgement and record keeping, and revision cloud and revision schedule consistency. Use when the user prepares a drawing or model issue, writes a transmittal or document register, checks an issue set before sending, or sets up a distribution matrix. Not for defining status codes or naming rules (iso-19650, naming-convention) or CDE setup (cde-administration)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Transmittal

A transmittal records what was issued, to whom, when, for what purpose and at which
revision. It is the evidence when someone later says "we never received that".

## 1. Transmittal content

| Field | Content |
|---|---|
| Transmittal no. | Project prefix + sequential number; never reused |
| From / to | Organisation and person; cc from the distribution matrix |
| Date | Issue date |
| Purpose of issue | For information, coordination, review and comment, approval, construction, ... |
| Status / suitability | ISO 19650 code per document: S-codes for shared (UK NA S1-S4, S6, S7; S0 is work in progress and is not issued), A1..An (authorised) and B1..Bn (partially authorised, with comments) for published, CR for as-constructed records; definitions in `iso-19650`, project codes in the BEP |
| Document list | Number, title, revision, suitability, format, size (or sheet count) |
| Method | CDE link, file share, email |
| Remarks | What changed since the last issue, known limitations, RFIs answered |
| Acknowledgement | Requested by date |

Document numbers follow the project naming standard (`naming-convention`); do not
invent fields on the transmittal. Start from [assets/transmittal.md](assets/transmittal.md).

## 2. Document register

One register per project (or per package), updated with every issue:

| Doc no. | Title | Rev | Suitability | Date | Transmittal | Superseded by |
|---|---|---|---|---|---|---|

Columns per issue (date across, revision in the cell) show the history at a glance.
Build it with `spreadsheet-builder` or export from the CDE. The minimal CSV form the
check script reads is [assets/document-register.csv](assets/document-register.csv)
(`document_number`, `revision`, optional `format` such as `pdf;dwg`).

## 3. Issue checks before sending

Automate the register-versus-folder lines first:

```bash
uv run scripts/check_issue_set.py issue-folder/ document-register.csv
```

It reports register lines without a file, files not on the register, two revisions of
one document, a file-name revision that differs from the register, missing formats,
empty (0-byte) files, Windows copies (`name (1).pdf`), and register lines with
suitability `S0` or, with `--allowed-status S1 S2 ...`, codes outside the project list
(exit 0 match, 1 problems, 2 bad input). The rest of the list is manual (whether a
non-empty PDF is blank or cropped still needs a look).

- [ ] File names match the naming convention (`naming-convention-check`)
- [ ] Revision and suitability in the file name / metadata = title block = register
- [ ] Every sheet in the set is on the register, and every register line has a file
- [ ] Revision clouds and tags exist for each change; revision schedule on each sheet
      lists the current revision with date and description (Revit: `revit-documentation`)
- [ ] Formats complete: PDF set, DWG with xrefs bound or included, IFC with agreed
      MVD/schema, native files only if contracted
- [ ] Files open; PDFs are not blank or cropped; DWG and IFC load; file sizes plausible
- [ ] Superseded files removed from the issue folder (never send two revisions of one doc)
- [ ] Purpose of issue matches the suitability codes (no S0 work-in-progress issued
      for construction)
- [ ] Transmittal number, date and recipients correct

## 4. Distribution matrix

Rows = document types or packages; columns = recipients; cells = format and purpose
(for example "PDF / info", "PDF+DWG / coord"). Agree it at project start, keep it in
the BEP appendix, and issue from it rather than from memory.

## 5. CDE issue vs email or file share

| Method | Pros | Cons |
|---|---|---|
| CDE workflow (shared/published state) | Audit trail, metadata, status codes enforced, one version | Recipients need access; setup effort (`cde-administration`) |
| File share link | Large files, quick | Links expire; weak audit; versions drift |
| Email attachment | Universal | Size limits, no control, copies multiply |

On ISO 19650 projects the CDE transition is the issue; the transmittal is generated
from it or attached to it. If email is unavoidable, send the transmittal PDF with a
link, not loose attachments.

## 6. Acknowledgement and records

* Request acknowledgement; chase it if not received by the date.
* Keep the transmittal, the exact files issued and the acknowledgement together,
  read-only, in the CDE archive.
* Note issues returned with comments and link them to the next revision.
* Write the cover note or issue report with `document-writer` when it is more than a line.

## Pitfalls

* A revision cloud without a schedule entry, or a schedule entry without a visible
  change, is the most common issue error. Check both on every sheet; the scheme, cloud
  style and description wording come from the project standard.
* Two revisions of one document in the issue folder: the recipient builds from the wrong
  one. Remove superseded files; `check_issue_set.py` flags them.
* `S0` (work in progress) on a register line issued for construction: S0 is never
  issued. Fix the code or the purpose of issue.
* `check_issue_set.py` cannot see a blank or cropped PDF or an unbound DWG xref. Open a
  sample of every format before sending.
* Loose email attachments multiply copies and lose the audit trail. Send the
  transmittal PDF with a CDE link instead.
