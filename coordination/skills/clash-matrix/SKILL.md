---
name: clash-matrix
description: "Design a clash matrix for a project - which discipline pairs to test, hard vs clearance tests, tolerances per element pair, exclusions and priorities - and turn it into a runnable config for ifc_clash.py or a Navisworks test plan. Use when the user asks to plan clash tests, set clash tolerances, define a clash matrix or coordination strategy, write the clash section of a BEP, or reduce false positives and noisy clash reports. Not for running the tests (clash-detection, navisworks-clash) or grouping and assigning results (clash-triage)."
license: MIT
compatibility: "matrix_to_table.py needs uv and Python 3.10+ (standard library only)."
---

# Clash matrix

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

A clash matrix decides **what is tested against what, how strictly, and who fixes it**.
A good matrix keeps reports small enough that teams actually fix the clashes.

## Steps

1. **List the models and disciplines** (ARC, STR, HVAC, PLU, DRN, FP, ELE, plus any
   specialist: façade, lifts, kitchens). Note the file naming so tests can use globs.
2. **Pick the pairs** from [references/discipline-matrix.md](references/discipline-matrix.md).
   Start with STR x MEP and MEP x MEP: they produce most of the real problems.
3. **Set tolerances** per pair from [references/tolerances.md](references/tolerances.md).
   Use hard tests for physical conflicts and clearance tests for access, insulation and
   maintenance zones. The values there are agreed defaults, not figures from a standard;
   manufacturer data and local rules override them.
4. **Write exclusions** for known false positives (insulation vs host, sleeves, embedded
   items, structural connections), see the tolerances reference.
5. **Agree priorities**: which discipline moves when two collide (the less flexible
   system stays). Record them in the BEP so triage is not argued in every meeting.
6. **Encode it** as `assets/clash-matrix.json` (runs directly with
   `ifc_clash.py --config`) or as a Navisworks test list (see the `navisworks-clash` skill;
   from Navisworks 2027, Add Tests creates several tests at once and folders hold one
   discipline pair each).
7. **Stage it** by project phase: fewer tests and larger tolerances at concept/schematic
   design, the full matrix with tight tolerances from developed design onwards.

## Config template

`assets/clash-matrix.json` holds eighteen tests: STR x HVAC/PLU/ELE, ARC x STR, ARC x
MEP (ceilings only, so duct and pipe insulation does not clash with its host), MEP x MEP
pairs, a clearance test under slabs and beams, a duplicate check, four more clearance
tests (11-14, disabled until the BEP asks for them), **15 MEP x fire-rated walls** and
**16 MEP x zones** (disabled), and **17-18 for IFC2X3 models** (STR and fire-rated walls x
`IfcFlowSegment` and its siblings; skipped when no model is IFC2X3). Its `description` says what each test is for. Every test
runs on every loaded file until you restrict it. To adapt it:

* add `"models": ["*STR*"]` style globs to `a`/`b` when models are split by discipline
  (`"a": {"query": "IfcBeam, IfcColumn", "models": ["*STR*"]}`); a test whose globs match
  no loaded file is logged as `skipped`,
* run the duplicates test per model, not on a large federation: it triangulates every
  element of every file (disable test 10 in your matrix copy when you do that),
* change `tolerance` / `clearance` to the BEP values,
* set `"enabled": false` to switch a test off without deleting it,
* keep test names numbered (`01 ...`) so reports sort in matrix order.

The clash runner is a script of the sibling `clash-detection` skill: both ship in the
`coordination` plugin. `<plugin>` below is that plugin folder (`$CLAUDE_PLUGIN_ROOT` when
set, otherwise locate it from the loaded skill path). If you installed `clash-matrix` on
its own, install `clash-detection` as well; `clash-matrix` can plan tests but cannot run
them.

```bash
uv run "https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-detection/scripts/ifc_clash.py" ARC.ifc STR.ifc MEP.ifc \
  --config assets/clash-matrix.json --format issues --output clashes.json
```

## Tests a clash-free model still needs

* **Services through walls (test 15).** Every duct, pipe or tray crossing a wall with a
  `Pset_WallCommon.FireRating` needs a coordinated opening with a firestop detail.
  Openings already modelled are cut from the wall, so those services no longer clash. The
  builder's-work list is therefore test 15 plus a schedule of the `IfcOpeningElement` voids
  in fire-rated walls; check both for a firestop detail.
* **Zones (test 16).** Hard-clash-free MEP can still be impossible to install or
  maintain. Model the ceiling void (ceiling top plus hanger allowance), the headroom
  over escape routes and the manufacturer access zones as solids, export them as proxies
  named `ZONE-...` (or as spaces and set `include_spaces`), and clash services against
  them.

## Matrix as a table (for the BEP)

Generate the BEP table from the config, so the two cannot drift:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/clash-matrix/scripts/matrix_to_table.py assets/clash-matrix.json --enabled-only
```

It prints one row per test: `H 10` (hard, 10 mm), `C 50` (clearance 50 mm), `S`
(self-check), sets, model globs, severity. For the symmetric discipline-pair view use
[references/discipline-matrix.md](references/discipline-matrix.md); add the responsible
discipline and the test frequency (weekly, per milestone) in the BEP.

## Limits

* Tolerances and clearances here are coordination conventions, not requirements of any
  standard; fire separation, cable segregation and maintenance spaces come from local
  rules and manufacturer data.
* The matrix is per IFC class. Pipe systems (domestic water, drainage, sprinkler) share
  `IfcPipeSegment`; the template cannot separate them unless the export carries a system
  property or one model per system (test 02 mixes PLU and FP pipes).
* IFC2X3 has one class for ducts, pipes and trays, so the template tests no service against
  another, nor services against ceilings and doors, in IFC2X3 models. Add those pairs with
  `models` globs (one file per service) or a property filter, or ask for IFC4.
* Test 15 relies on `Pset_WallCommon.FireRating` being exported; walls without it are
  not tested, fire-rated or not.
* A matrix cannot see design intent: agreed openings and sleeves still clash until they
  are modelled.

## Pitfalls

* Everything against everything gives thousands of results nobody reads. Test discipline
  pairs from the discipline matrix, STR x MEP and MEP x MEP first.
* Zero tolerance turns every touching joint into a clash. Keep 10 mm hard tests for
  coordination and go tighter only for fabrication checks.
* Temporary works and demolition elements in a new-build run produce false clashes; keep
  them in their own test or out of the export.
* A test's `severity` is only a starting value: `clash-triage` recomputes it (rules and
  thresholds live there), so put severity rules in its `--rules`, not only in the matrix.
* Never tune tolerances mid-stage to reduce counts: a changed tolerance changes the clash
  population, so trend charts before and after are not comparable. Change them at a
  stage gate and record the matrix version.
* Models that are not aligned make every result meaningless: check one grid
  intersection in each model before the first run.
