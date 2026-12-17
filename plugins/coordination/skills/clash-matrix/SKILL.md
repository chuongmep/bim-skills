---
name: clash-matrix
description: "Design a clash matrix for a project - which discipline pairs to test, hard vs clearance tests, tolerances per element pair, exclusions and priorities - and turn it into a runnable config for ifc_clash.py or a Navisworks test plan. Use when the user asks to plan clash tests, set clash tolerances, define a clash matrix or coordination strategy, write the clash section of a BEP, or reduce false positives and noisy clash reports. Not for running the tests (clash-detection, navisworks-clash) or grouping and assigning results (clash-triage)."
license: MIT
---

# Clash matrix

A clash matrix decides **what is tested against what, how strictly, and who fixes it**.
A good matrix keeps reports small enough that teams actually fix the clashes.

## Steps

1. **List the models and disciplines** (ARC, STR, HVAC, PLU, DRN, FP, ELE, plus any
   specialist: façade, lifts, kitchens). Note the file naming so tests can use globs.
2. **Pick the pairs** from [references/discipline-matrix.md](references/discipline-matrix.md).
   Start with STR x MEP and MEP x MEP: they produce most of the real problems.
3. **Set tolerances** per pair from [references/tolerances.md](references/tolerances.md).
   Use hard tests for physical conflicts and clearance tests for access, insulation and
   maintenance zones.
4. **Write exclusions** for known false positives (insulation vs host, sleeves, embedded
   items, structural connections), see the tolerances reference.
5. **Agree priorities**: which discipline moves when two collide (the less flexible
   system stays). Record them in the BEP so triage is not argued in every meeting.
6. **Encode it** as `assets/clash-matrix.json` (runs directly with
   `ifc_clash.py --config`) or as a Navisworks test list (see the `navisworks-clash` skill).
7. **Stage it** by project phase: fewer tests and larger tolerances at concept/schematic
   design, the full matrix with tight tolerances from developed design onwards.

## Config template

`assets/clash-matrix.json` holds fourteen tests: STR x HVAC/PLU/ELE, ARC x STR, ARC x
MEP (ceilings only, so duct and pipe insulation does not clash with its host), MEP x MEP
pairs, a clearance test under slabs and beams, a duplicate check, and four more clearance
tests (11-14, disabled until the BEP asks for them). Every test
runs on every loaded file until you restrict it. To adapt it:

* add `"models": ["*STR*"]` style globs to `a`/`b` when models are split by discipline
  (`"a": {"query": "IfcBeam, IfcColumn", "models": ["*STR*"]}`); a test whose globs match
  no loaded file is logged as `skipped`,
* run the duplicates test per model, not on a large federation: it triangulates every
  element of every file,
* change `tolerance` / `clearance` to the BEP values,
* set `"enabled": false` to switch a test off without deleting it,
* keep test names numbered (`01 ...`) so reports sort in matrix order.

```bash
uv run ../clash-detection/scripts/ifc_clash.py ARC.ifc STR.ifc MEP.ifc \
  --config assets/clash-matrix.json --format issues --output clashes.json
```

## Matrix as a table (for the BEP)

Produce the matrix as a symmetric table, one cell per pair: `H 10` (hard, 10 mm),
`C 50` (clearance 50 mm), `-` (not tested), `S` (self-check). Add a column for the
responsible discipline and the test frequency (weekly, per milestone). Keep the config
file and the BEP table in sync; the config is the source of truth for automation.

## Pitfalls

* Everything against everything gives thousands of results nobody reads. Test discipline
  pairs from the discipline matrix, STR x MEP and MEP x MEP first.
* Zero tolerance turns every touching joint into a clash. Keep 10 mm hard tests for
  coordination and go tighter only for fabrication checks.
* Hard-clash-free MEP can still be impossible to install or maintain: add clearance
  tests for access, insulation and maintenance zones.
* Temporary works and demolition elements in a new-build run produce false clashes; keep
  them in their own test or out of the export.
* A test's `severity` is only a starting value: `clash-triage` recomputes it from
  penetration depth, so put severity rules in its `--rules`, not only in the matrix.
* Models that are not aligned make every result meaningless: check one grid
  intersection in each model before the first run.
