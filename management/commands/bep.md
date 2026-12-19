---
description: "Interview the user and draft a BIM Execution Plan (pre- or post-appointment) to ISO 19650-2"
argument-hint: "[pre|post] [path to EIR or project notes]"
---

Draft a BIM Execution Plan using the `bep-builder` skill.

Input from the user: $ARGUMENTS

1. Work out the BEP type: `pre` (tender response, ISO 19650-2 5.3.2) or `post`
   (post-appointment, 5.4.1). If the arguments don't say, ask.
2. If a file path is given (EIR, project brief, meeting notes), read it first and extract
   every requirement into an EIR compliance list.
3. Interview the user with the skill's question bank, **one topic at a time** and in
   short batches of at most 5 questions. Offer sensible defaults and let the user accept
   them: the IFC version from the rule in the `eir-air-oir` skill ("Choosing the IFC
   exchange version"), BCF 2.1 (3.0 when every tool in the chain supports it), Uniclass
   with its release date. Record unknowns as `TBC`; never invent names, dates or codes.
4. Fill the matching template from the skill's `assets/` folder. Save it under the
   project's container name for the BEP (ask for it; the `naming-convention` skill can
   generate the next number), falling back to `BEP-<project_code>-<pre|post>.md` only when
   no naming convention is agreed. Ask before overwriting.
5. Run `scripts/bep_check.py` from the skill on the saved file (with `--eir-csv` when an
   EIR CSV exists) and fix what it reports, including any Appendix A row marked No,
   Partial or blank.
6. Finish with: the file path, the EIR compliance summary (compliant / partial / missing
   counts) and the list of `TBC` items with who should answer each.
