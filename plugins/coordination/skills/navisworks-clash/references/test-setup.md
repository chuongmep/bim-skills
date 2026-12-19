# Clash test setup

## Test types

| Type | Finds | Notes |
|---|---|---|
| Hard | triangles that intersect | standard choice |
| Hard (Conservative) | also pairs whose geometry triangles do not intersect, treated as clashing | fewer misses, more false positives; use for curved and thin elements |
| Clearance | items closer than the tolerance, hard clashes included | access zones, insulation, separation |
| Duplicates | identical items in the same place | run per model first |

Source: Navisworks 2027 help, Clash Detective test types (last verified: 2026-12-19).

## Tolerance

The tolerance is the overlap (hard) or the gap (clearance) ignored or required. Use the
clash matrix values (`clash-matrix` skill). Too small floods the report with joints.

## Selection A / Selection B

Up to 2026 these settings are on the Select tab; in 2027 they are in the main Clash
Detective window, and Add Tests creates several A/B combinations at once.

* Pick search sets (Standard view > Sets) on each side, never raw tree selections.
* Geometry type toggles under each side: surfaces (default), lines (centre lines of pipes
  in some exports), points (laser scans). Normally surfaces only.
* "Self-intersect" tests items of one side against each other too; switch it off for
  discipline-vs-discipline tests.

## Rules

Rules tab up to 2026; Rules window in 2027, where a rule set on a folder applies to
every test in it. Common rules to enable:

* Items in same layer: useful for self-tests of a single model.
* Items in same file: for discipline-vs-discipline tests where each side is one file.
* Items in same composite object: prevents clashes between parts of one family.
* Insulation Thickness (use with a Clearance test), Specified Selection Sets and Same
  Property Value templates: custom rules to skip insulation vs its host or sleeves vs
  their pipe. Template names vary between releases; check the help for your version.

## Running and refreshing

* Test All after every model refresh. Results keep their status if the items still exist;
  new geometry produces New results, fixed ones become Resolved automatically.
* Export the tests (Import/Export Clash Tests) to an XML file in the CDE so the setup can
  be reused and versioned.
* In 2027, keep one folder per discipline pair (`01 STR x MEP`): Update, Reset and Compact
  then work on the whole pair, and the folder shows the new clashes it contains.

## Composite objects and merge

Composite objects (a window of frame and pane, a layered wall) can produce one clash per
part. The Select settings (tab up to 2026, main window in 2027) have a checkbox that
includes or excludes clashes inside one composite object or between a pair of composite
objects, and Rules has "Items in
Same Composite Object" and "Items in Previously Found Pair of Composite Objects". Use them
so a family with nested parts produces one clash, not one per part. Labels differ between
releases; check the Clash Detective help (Select, Set Clash Rules) for your version.
