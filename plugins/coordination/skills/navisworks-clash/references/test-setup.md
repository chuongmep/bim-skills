# Clash test setup

## Test types

| Type | Finds | Notes |
|---|---|---|
| Hard | triangles that intersect | standard choice |
| Hard (Conservative) | also items that may intersect between triangle samples | more results, fewer misses; use for curved and thin elements |
| Clearance | items closer than the tolerance | access zones, insulation, separation |
| Duplicates | identical items in the same place | run per model first |

## Tolerance

The tolerance is the overlap (hard) or the gap (clearance) ignored or required. Use the
clash matrix values (`clash-matrix` skill). Too small floods the report with joints.

## Selection A / Selection B

* Pick search sets (Standard view > Sets) on each side, never raw tree selections.
* Geometry type toggles under each side: surfaces (default), lines (centre lines of pipes
  in some exports), points (laser scans). Normally surfaces only.
* "Self-intersect" tests items of one side against each other too; switch it off for
  discipline-vs-discipline tests.

## Rules tab

Common rules to enable:

* Items in same layer: useful for self-tests of a single model.
* Items in same file: for discipline-vs-discipline tests where each side is one file.
* Items in same composite object: prevents clashes between parts of one family.
* Insulation Clearance / Specified selection sets: custom rules to skip insulation vs
  its host or sleeves vs their pipe.

## Running and refreshing

* Test All after every model refresh. Results keep their status if the items still exist;
  new geometry produces New results, fixed ones become Resolved automatically.
* Export the tests (Import/Export Clash Tests) to an XML file in the CDE so the setup can
  be reused and versioned.

## Composite objects and merge

Turn on Merge Composites (in the test settings, where available) so a family with
nested parts produces one clash, not one per part.
