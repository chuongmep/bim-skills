---
description: Interview the user and draft a BIM Execution Plan (pre- or post-appointment) to ISO 19650-2
argument-hint: "[pre|post] [path to EIR or project notes]"
---

Draft a BIM Execution Plan using the `bep-builder` skill.

Input from the user: $ARGUMENTS

1. Work out the BEP type: `pre` (tender response, ISO 19650-2 5.3.2) or `post`
   (post-appointment, 5.4.1). If the arguments don't say, ask.
2. If a file path is given (EIR, project brief, meeting notes), read it first and extract
   every requirement into an EIR compliance list.
3. Interview the user with the skill's question bank, **one topic at a time** and in
   short batches of at most 5 questions. Offer sensible defaults (for example IFC 4.3 ADD2 or
   IFC 4 ADD2 TC1 Reference View, BCF 3.0 (2.1 if a tool requires it), Uniclass 2015) and let the user accept them. Record unknowns
   as `TBC`; never invent names, dates or codes.
4. Fill the matching template from the skill's `templates/` folder and save it as
   `BEP-<project_code>-<pre|post>.md` in the current folder (ask before overwriting).
5. Finish with: the file path, the EIR compliance summary (compliant / partial / missing
   counts) and the list of `TBC` items with who should answer each.
