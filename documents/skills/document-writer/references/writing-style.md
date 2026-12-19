# Writing style

The organisation's style guide wins. Where it says nothing, use these defaults.

Other skills (technical-writing, test-documentation) point here: this file is the one
home for these conventions.

## Language

* Name the actor: "The supplier delivers within 5 days", not "Delivery is to be made".
  Put the conclusion first, then the evidence.
* Use one term for each concept throughout. Define each abbreviation at its first use.
* Requirement words: **shall** means mandatory, **should** means recommended, **may**
  means allowed. Do not use "must" or "will" for requirements.
* Replace vague words ("approximately", "as required", "etc.", "appropriate") with the
  number, the rule or the list.

## Structure and formatting

* Use heading styles only, at most three levels.
* Format through styles. Do not use manual bold for headings, spaces for indents, or
  empty paragraphs for spacing.
* Use numbered lists for sequences and bullets for unordered items. Keep the items of a
  list grammatically parallel.
* Tables: caption above ("Table n – …"), header row repeated on every page, units in the
  column headers.
* Figures: caption below ("Figure n – …"), referred to in the text, with the source and
  date.
* Generate contents, caption numbers, cross-references and page numbers with fields.
  Never type them by hand.

## Numbers and dates

* Put a space between a number and its unit. Write numbers in the template locale's
  format, and do not mix units in one table.
* Use one date format throughout, ISO (2026-12-16) unless the template says otherwise.
* Give every percentage its base: "62% of 230".
* Round to the precision of the source.

## Traceability

* Cite standards and documents with their number, revision and year.
* Attach a source and a date to every number taken from data.
* Mark inferences `Assumption:` and list them in the handover.
* Leave unknowns as `[TBC: …]`. Never fill them with plausible values.
