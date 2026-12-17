---
name: clash-triage
description: "Triage clash results into actionable issues - group clashes by shared element or by spatial grid cell, assign the responsible discipline with priority rules (the more flexible system moves), set severity from penetration depth, and output grouped issues JSON and a summary per discipline. Use when the user has a clash report (from IFC clash runs or Navisworks) that is too long to act on, asks who should fix which clash, wants clashes prioritised or grouped, or needs to prepare clashes for BCF or a coordination meeting. Not for running clash tests (clash-detection, navisworks-clash), planning tests and tolerances (clash-matrix) or writing the BCF file (bcf-workflow)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Clash triage

Raw clash runs produce hundreds of results for a handful of real problems. Triage turns
them into a short list of issues, each with an owner and a severity.

`scripts/triage_clashes.py` takes bim-skills issues JSON (from `ifc_clash.py --format
issues` or `navisworks_xml_to_issues.py`) and returns issues JSON again.

```bash
uv run scripts/triage_clashes.py clashes.json --output triaged.json        # group by element (default)
uv run scripts/triage_clashes.py clashes.json --group-by cell --cell 6 --format table
uv run scripts/triage_clashes.py clashes.json --group-by none --output annotated.json   # annotate only
uv run scripts/triage_clashes.py clashes.json --rules project-rules.json --output triaged.json
```

With `--output`, the summary table is also printed to stderr.

## What it does

1. **Discipline per element** from the IFC class (`IfcDuctSegment` -> HVAC, `IfcBeam` ->
   STR). Name keywords (drain/sewer/waste/soil/storm -> DRN, sprinkler/`FP-` -> FP,
   case-insensitive) only re-classify pipes, flow and distribution elements, proxies and
   items without an IFC class (`name_override_classes`), so a wall named `WAL-FIRE-200`
   stays ARC. Walls and slabs take a discipline token from their model file name when
   there is one (`PRJ-STR-01.ifc` -> STR, `model_first_classes`); otherwise they are ARC.
   IFC2X3 exports use generic MEP classes (`IfcFlowSegment`, `IfcFlowFitting`,
   `IfcFlowTerminal`, `IfcEnergyConversionDevice`, ...) for ducts, pipes and trays alike:
   these take the model file token first, then name keywords (duct/air -> HVAC,
   pipe/water -> PLU, cable/tray -> ELE; `generic_mep_keywords`), else `MEP` (rank 45).
2. **Responsible discipline** = the lower-ranked discipline of the pair (the more
   flexible system moves): STR 100 > ARC 80 > DRN 70 > HVAC 60 > PLU 50 > MEP 45 > FP 40 >
   ELE 30 > OTHER 10.
   Both elements in one discipline = internal clash, that discipline fixes it.
   An existing `assigned_to` (for example from Navisworks) is kept.
3. **Severity** for hard clashes from `data.distance`: >= 0.10 m critical, >= 0.025 m
   major, otherwise minor. Clearance = minor (an overlap found by a clearance run, `clash_type`
   collision, = major), duplicates = major. A clash with any class
   in `critical_classes` (empty by default, e.g. `["IfcColumn"]`) is critical. The
   severity set per test in the clash matrix is replaced by these rules.
4. **Grouping**
   * `element`: each clash goes to the element it shares with the most other clashes,
     so one beam hit by twelve ducts becomes one issue.
   * `cell`: clashes are bucketed by location in a grid (`--cell` m in plan, `--cell-z`
     m vertically, default 5 m x 3 m): good for area-based meetings.
   * `none`: one issue per clash, annotated only.
   * Closed and resolved clashes are never grouped or reopened: they pass through with
     their own id and status.
5. Groups are sorted by severity, then size. Each group issue lists its members in
   `data.members` and `data.member_keys`, the responsible discipline in `assigned_to`
   (majority of members) and the deepest penetration in `data.max_distance`.
6. **Stable keys**: every output issue has `data.key`. Single clashes keep the clash's own
   key; a group's key is a hash of its anchor element (or cell).

Non-clash issues in the input (QA findings) are left out, with a count on stderr. Exit
codes: 0 nothing to triage, 1 issues written, 2 bad input or bad `--rules`.

## Project rules

Override any part with `--rules rules.json` (merged into the defaults; your
`disciplines` and `name_overrides` entries are checked before the default ones):

```json
{
  "ranks": {"STR": 100, "ARC": 90, "DRN": 75, "HVAC": 60, "PLU": 50, "FP": 45, "ELE": 30, "OTHER": 10},
  "disciplines": {"FAC": ["IfcCurtainWall", "IfcPlate"]},
  "name_overrides": {"DRN": ["drain", "sewer", "waste", "storm", "SAN-"]},
  "critical_classes": ["IfcColumn"],
  "severity": {"critical": 0.05, "major": 0.02}
}
```

Take the ranks from the BEP or the clash matrix (`clash-matrix` skill) so automated
triage matches what was agreed.

## Review before publishing

Automation proposes; the coordinator decides. Before sending issues out:

* Read the critical groups and check the owner makes sense (a beam-duct clash at a
  planned opening is a structural task, not HVAC).
* Mark false positives (insulation, sleeves, connections) and fix the clash matrix so
  they do not come back.
* Merge groups that are one design decision (a duct run hitting five beams).
* Then export to BCF (`bcf-workflow` skill in `data`, if installed) or to the tracker
  in `coordination-meeting`.

## Pitfalls

* `CG-nnnn` ids are renumbered every run: trackers and BCF topic GUIDs must follow
  `data.key`, never `id`.
* A group's anchor element can change when clashes come and go, and its key with it. For
  exactly one tracker row per clash, use `--group-by none`.
* Navisworks items often have no IFC class ("Solid", a family name). Without a name
  keyword or a discipline token in the model file name they become OTHER, the lowest
  rank, and every clash they touch is assigned to OTHER. Add keywords in `--rules`.
* Walls and slabs are ARC unless the model file name carries a discipline token
  (`PRJ-STR-01.ifc`); a structural model named without one hands its walls to ARC.
* The severity set per test in the clash matrix is overwritten. Put project thresholds
  and `critical_classes` in `--rules`.
* Non-clash issues (QA findings) are dropped from the output with only a count on
  stderr; merge them back after triage, not before.
