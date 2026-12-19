---
name: bep-builder
description: "Drafts and reviews BIM Execution Plans (BEP) in line with ISO 19650-2 - the pre-appointment BEP submitted with a tender and the post-appointment BEP confirmed at appointment - by interviewing the user and filling structured templates (information management roles, delivery strategy, federation strategy, responsibility matrix, information standard, production methods, software and IT, CDE, LOIN, milestones, mobilization tests, handover) - and checks a BEP for placeholders, TBC items, unnamed roles, required sections, unanswered, non-compliant or partial EIR requirements and federation codes outside the naming convention. Use when the user asks to write, review, update or check a BEP, BIM execution plan, BIM plan, project execution plan for BIM, a tender BIM response, an information delivery strategy, or to respond to an EIR. Not for writing the client's EIR (see eir-air-oir), the MIDP/TIDP register (see midp-tidp) or LOD/LOIN matrices (see lod-loin-guide)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# BEP builder

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Two versions under ISO 19650-2:

| Version | Clause | When | Purpose |
|---|---|---|---|
| Pre-appointment BEP | 5.3.2 | Tender response | Shows how the prospective delivery team would meet the EIR; used to evaluate the bid |
| Post-appointment (delivery team's) BEP | 5.4.1 | After appointment, before mobilization | Confirms and details the approach; becomes part of the appointment |

Who signs: the pre-appointment BEP is submitted by the prospective lead appointed party;
the post-appointment BEP is confirmed by the lead appointed party and agreed with the
appointing party (5.4.1). After that it is a controlled appointment document: change it
only by a new revision with a change log and the appointing party's agreement.

Templates: [assets/bep-pre-appointment.md](assets/bep-pre-appointment.md),
[assets/bep-post-appointment.md](assets/bep-post-appointment.md).

## Workflow: drafting a BEP

1. **Collect inputs.** Ask for (or read, if files are provided) the EIR, the project
   information standard, production methods and procedures, information protocol,
   programme and the list of task teams. Without an EIR, say so and draft against
   stated assumptions, listed in an "Assumptions" section.
2. **Interview, one topic at a time.** Use the question bank below. Accept "unknown" and
   mark the field `TBC` rather than inventing.
3. **Fill the template.** Copy the right template and replace every `{{placeholder}}`.
   Keep the template's section numbers so reviewers can compare BEPs.
4. **Cross-check against the EIR.** Build an EIR-to-BEP compliance table (EIR clause, BEP
   section, compliant / partially / not, comment). Every EIR requirement must appear.
   Then, as lead appointed party, build the detailed responsibility matrix (ISO 19650-2
   5.4.2, template Appendix B) and issue an EIR to each appointed party (5.4.3) derived
   from the BEP and that matrix. Write those second-tier EIRs with `eir-air-oir`.
5. **Flag risks.** Anything not achievable (software, capacity, timing) goes to the
   information delivery risk register section with an owner and mitigation.
6. **Deliver** as Markdown (or a doc/docx if the user asks) and list the `TBC` items.

## Question bank

* Project: name, code, location, appointing party, lead appointed party, contract form, stages.
* People: information manager(s), task team leaders, contact details, authorities.
* Goals and uses: which BIM uses (design coordination, clash detection, quantity take-off,
  4D, 5D, FM handover, COBie, digital twin)? Link each to a PIR/AIR.
* Information standard: naming convention (fields, codes and UK NA edition), classification
  system (Uniclass with release and table versions, OmniClass, national), units,
  coordinates and origin, LOIN definitions.
* Federation strategy: how models are split (by discipline, zone, level), who owns which
  volume/system (functional breakdown) code, federation frequency, coordination tool. Model
  size and split rules (for example split by volume when a native model makes
  coordination slow) are a project decision; state them, do not quote a universal limit.
* Production methods: modelling guidelines, clash detection process and tolerances, model
  checking (IDS, rules), drawing production from models, quality checks before Shared.
* Exchange: formats (native, IFC version per the rule in `eir-air-oir`, "Choosing the IFC
  exchange version", BCF, COBie, PDF), exchange frequency, CDE platform and workflow
  states, status codes.
* Software and hardware: products and versions per task team, interoperability tests.
* Programme: information delivery milestones, links to MIDP/TIDP.
* Security: sensitivity assessment outcome (ISO 19650-5), access rules.
* Mobilization (5.5): how production methods are tested before the first Shared
  exchange (below).
* Handover: AIM strategy, COBie or IFC asset data against the AIR, H&S information
  (ISO 19650-6).

## Mobilization tests (post-appointment)

Before the first Shared exchange, test the production methods end to end and record the
results in the BEP (section 11 of the post template) or a mobilization report: shared
coordinates round trip (export, federate, check the origin to about 1 mm), IFC export
against the IDS, naming validation (`naming-convention`), CDE upload and status change,
BCF round trip. A failed test is a risk register entry with an owner.

## Check a BEP with the script

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/bep-builder/scripts/bep_check.py BEP-post.md
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/bep-builder/scripts/bep_check.py BEP-post.md --eir-csv eir-requirements.csv \
    --naming-config naming-config.json --format issues
```

[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/bep-builder/scripts/bep_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/management/skills/bep-builder/scripts/bep_check.py) reports `{{placeholders}}` left from the
template, `TBC`/`TBD`/`TBA` items (major in a post-appointment BEP), an empty roles table
or roles without a named person or e-mail (post), missing sections of the bundled
template, EIR requirements missing from Appendix A or marked No, Partial or blank (`--eir-csv`, the CSV from `eir-air-oir`; a
`No` on a mandatory requirement fails the BEP; `Yes, except ...` counts as Partial), and
federation codes that the naming config does not allow or that cannot be read
(`--naming-config`, from `naming-convention`). Exit 1 on gaps. Run it
before every issue of the BEP. With `--eir-csv`, Appendix A is required: the script no
longer treats an EIR ID mentioned in the body as an answer.

## Reviewing an existing BEP

Run the script first, then score each template section 0-2 (missing, partial, complete).
Weight sections that answer a mandatory EIR item x2; a "No" on any mandatory EIR item
fails the BEP whatever the total. Check:

* Every EIR requirement is answered (compliance table).
* Roles are named people, not only companies.
* Federation strategy and volume codes match the naming convention.
* Clash tolerances, model checking rules and acceptance criteria are measurable.
* IFC version, MVD or exchange requirement (IDS) and exchange frequency are stated.
* The lead appointed party's EIR to each appointed party (5.4.3) exists.
* The responsibility matrix covers every deliverable in the MIDP.

Report results as a table plus a prioritised list of fixes.

## Limits

* Drafts and checks structure. It cannot judge whether the delivery team really has the
  capability and capacity it claims (5.3.3-5.3.4), nor the legal terms of the appointment.
* Software versions, certifications and named people must come from each task team;
  never assume them.
* `bep_check.py` reads Markdown only (export a Word BEP to Markdown first) and finds
  sections and tables by their headings in the bundled templates; a BEP with a different
  structure may need `--type` and will report missing sections and fewer role and
  federation checks. It checks that Appendix A rows are marked Yes, Partial or No; it
  cannot judge whether a "Yes" is true or the supporting evidence exists.

## Pitfalls

* Writing "IFC 4.3 Reference View" as if it were a certified MVD: name the exchange
  requirement or the IDS file instead (rule in `eir-air-oir`).
* Filling the post-appointment BEP like the tender version: after appointment (5.4.1) it
  must name people, confirm the detailed responsibility matrix and turn every proposal
  ("we would") into a commitment.
* Stopping at the BEP: the lead appointed party still owes each appointed party its own
  EIR (5.4.3); without it the requirements never reach the task teams.
* Volume/system codes in the federation strategy that differ from the naming
  convention's code list: every container name then fails validation.
* Qualitative acceptance criteria ("minimal clashes", "accurate model"): give tolerances
  in mm, clash counts by priority and IDS pass rates, or nobody can accept a delivery.

## Related skills

`eir-air-oir` (what the BEP answers), `midp-tidp` (delivery plans the BEP references),
`naming-convention` (container IDs), `iso-19650` (process background).
