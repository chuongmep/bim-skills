---
name: structural-analysis-exchange
description: "Exchanges structural models between BIM and analysis software without losing or corrupting data - physical vs analytical model, preparing the Revit analytical model (nodes, alignment, releases, supports, loads), routes (Robot, ETABS, SAP2000 and SAFE via CSiXRevit, midas, Dlubal RFEM, Tekla Structural Designer, SCIA, SAF, IFC structural analysis entities, Speckle), what each route loses, section and material mapping, round-tripping changes, and a script that counts and compares IFC analysis models (members, supports, loads, sections, materials, node positions). Use when the user sends a structural model to analysis software, brings analysis changes back to Revit or Tekla, fixes a broken analytical model, or checks an exchange. Not for structural design checks, detailing (tekla-structures) or Speckle setup (speckle)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Structural analysis exchange

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Physical and analytical models

* The **physical model** (Revit, Tekla) is what is built; the **analytical model** is
  nodes, members, panels, supports and loads for analysis. They are related, not equal.
* In Revit 2023 and later the analytical model is a separate set of elements that can be
  associated with the physical ones; in older versions it was generated from them.
* Revit 2023.1 and later can generate it with **Analytical Automation** (Analyze tab,
  Dynamo-based routines; check the routines of your version). Review its output like a
  hand-made model.
* Decide who owns what: the analysis model is the engineer's; the BIM model follows its
  sections and positions after each design cycle. The exchange only moves data; it does
  not validate the design.

## 2. Prepare the analytical model

| Check | Why |
|---|---|
| Members connect at nodes (no small gaps or offsets) | Disconnected members make mechanisms or wrong load paths |
| A node merge tolerance chosen and recorded | Too large merges distinct nodes, too small leaves gaps and mechanisms |
| Analytical alignment (centroid, top of slab) set on purpose | Eccentricities change moments |
| Members split at levels for story-based tools (ETABS), diaphragms assigned | A column running two storeys arrives as one member |
| Supports and releases set | Boundary conditions decide the results |
| Panels (slabs, walls) with openings and correct thickness | Stiffness and load distribution |
| Sections and materials mapped to the analysis library | Unmapped sections are dropped or replaced by defaults |
| Load cases, combinations and loads (if done in BIM) | Usually defined in the analysis tool; agree where |

## 3. Routes

| Target | Route |
|---|---|
| Autodesk Robot | Direct link from Revit (send, update, results back as needed) |
| ETABS / SAP2000 / SAFE | CSiXRevit (CSI plug-in): Revit to CSI and back (new model or update) |
| midas Gen / midas Civil | midas Link for Revit (midas plug-in) |
| Dlubal RFEM / RSTAB | Dlubal's Revit add-on, or SAF |
| Tekla Structures analysis model | Direct links per analysis application, file export, or the Open API; supported applications: Tekla user assistance "About analysis applications" for your version (checked 2026-12 for Tekla Structures 2025) |
| Tekla Structural Designer | Integration with Revit and Tekla Structures |
| SCIA and others | **SAF** (Structural Analysis Format, an open Excel-based exchange format; specification 2.2.0, last verified: 2026-12-19, saf.guide), or vendor links |
| Several tools | **Speckle** connectors (Revit, CSI, Tekla, others) as a neutral hub (`speckle`; which analysis properties each connector carries is unverified: test) |
| Any (IFC) | IFC2x3 with the **Structural Analysis View** MVD, or IFC4 `IfcStructuralAnalysisModel` with members, connections and loads. IFC4 has no certified analysis MVD and few tools read IFC4 analysis entities |

Agree the route and the plug-in versions with the engineer at the start (plug-ins follow
specific Revit and solver versions), and run a test exchange on a small part of the model.

**What usually does not survive an exchange** (list them per route in the test):
rigid links and member offsets, partial-fixity releases, tapered and built-up sections,
curved members (split into segments), panel openings and edge conditions, load
combinations, and design parameters (buckling and effective lengths, design groups).

## 4. Mapping

* Keep a **mapping table** for sections (`UC 254x254x73` ↔ `UC254x254x73`) and materials
  (`C30/37`, `S355`) per tool pair. Unmapped items are reported, never silently replaced.
* The same project origin and units in both tools (`shared-coordinates`). Agree force,
  moment and length units (kN, kN·m, m vs N, mm, kip, ft) per exchange: a wrong unit
  system scales loads silently.

## 5. Check every exchange

1. Counts of members, panels, supports and load cases before and after; for IFC:

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/structural-analysis-exchange/scripts/structural_counts.py sent.ifc returned.ifc
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/structural-analysis-exchange/scripts/structural_counts.py sent.ifc returned.ifc --deep --tol 0.01
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/structural-analysis-exchange/scripts/structural_counts.py sent.ifc returned.ifc --deep --format issues > issues.json
   ```

   It lists every count that changed and member names found in only one file. `--deep`
   also compares the curve members found in both files: profile and material names,
   length and end-node positions (within `--tol` m), boundary-condition names on its
   connections, and the point-force totals per load group (exit 1 on any difference). It
   ends with a `not compared` list: check those items by hand.
   `--format issues` gives issues JSON for `bcf-workflow`. For native links, compare the
   counts in each tool's model summary.
2. A few key members by hand: section, material, length, end releases.
3. Total self-weight and applied load per load case (sum of reactions = loads); check one
   reaction and one member length after import for the unit system.
4. Geometry overlaid on the physical model: nothing moved or lost.
5. When results or changes come back, a list of changed elements, reviewed before
   accepting.

## 6. Round-trip discipline

Round-trip only section sizes and member positions back to BIM, one direction per cycle;
never let the analysis tool overwrite geometry that architecture or MEP depend on without
a change list. Record each cycle (date, versions, changes) and re-run clash and model
checks after the structural model updates the BIM.

## Limits

* `structural_counts.py` reads IFC only, not native links (Robot, CSiXRevit, midas). It
  compares curve members
  only (not surface members' thickness or openings), reads node positions from vertex
  representations, and sums point forces only: curve and surface action totals must be
  checked in the analysis tool.
* Members that share a name, or have none, are matched by GlobalId, then by equal section,
  material, releases and geometry; the rest are listed as `members without an equal`, without
  saying which became which. Unique names give a field-by-field result. Load groups that
  share a name are matched by GlobalId only, so new GlobalIds show as differences.
* A clean IFC count does not mean the receiving tool imported the entities: open the
  model there and check its own summary.
* `IfcStructuralLoadCase` appears twice in the counts (as an entity and as
  `IfcStructuralLoadGroup.LOAD_CASE`); that is the schema, not a duplicate.
* Units: general unit rules for IFC files are in `ifc`.

## Pitfalls

* Links can replace an unmapped section or material by a default without an error:
  compare the section and material lists after every exchange (`--deep`).
* Self-weight is usually generated by the analysis tool; sending it again as loads from
  BIM doubles it. Check the sum of reactions per load case.
* Updating the BIM from the analysis model overwrites geometry changed by others since the
  last send: freeze such edits during a cycle.
* Generated analytical models (Analytical Automation and others) still have gaps at
  nodes, wrong alignments and default releases: check them against section 2.

## Resources and evals

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
Output-quality test cases: [evals/evals.json](evals/evals.json).
