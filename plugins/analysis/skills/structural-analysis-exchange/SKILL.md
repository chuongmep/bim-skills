---
name: structural-analysis-exchange
description: "Exchanges structural models between BIM and analysis software without losing or corrupting data - the physical vs analytical model, preparing the Revit analytical model (nodes, alignment, releases, supports, loads), exchange routes (Revit to Robot, ETABS, SAP2000 and SAFE through CSiXRevit, midas Gen through midas Link for Revit, Dlubal RFEM, Tekla Structural Designer, SCIA, SAF format, IFC2x3 structural analysis view and IFC4 structural analysis entities), mapping sections and materials, round-tripping results and design changes, and checks after every exchange (a script that counts and compares IFC structural analysis entities). Use when the user sends a structural model to analysis software, brings analysis changes back to Revit or Tekla, fixes a broken analytical model, or sets up a structural BIM-analysis workflow. Not for structural design checks themselves or detailing (tekla-structures)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Structural analysis exchange

## 1. Physical and analytical models

* The **physical model** (Revit, Tekla) is what is built; the **analytical model** is
  nodes, members, panels, supports and loads for analysis. They are related, not equal.
* In Revit 2023 and later the analytical model is a separate set of elements that can be
  associated with the physical ones; in older versions it was generated from them. Check
  the version and the team's workflow.
* Revit 2023.1 and later can generate the analytical model from the physical one with
  **Analytical Automation** (Analyze tab, Dynamo-based routines; check the routines
  available in your version). Review its output like a hand-made model.
* Decide who owns what: the analysis model is usually the engineer's; the BIM model
  follows its sections and positions after each design cycle.

## 2. Prepare the analytical model

| Check | Why |
|---|---|
| Members connect at nodes (no small gaps or offsets) | Disconnected members make mechanisms or wrong load paths |
| Analytical alignment (centroid, top of slab) set on purpose | Eccentricities change moments |
| Supports and releases set | Boundary conditions decide the results |
| Panels (slabs, walls) with openings and correct thickness | Stiffness and load distribution |
| Sections and materials mapped to the analysis library | Unmapped sections are dropped or replaced by defaults |
| Load cases, combinations and loads (if done in BIM) | Usually defined in the analysis tool; agree where |

## 3. Routes

| Target | Route |
|---|---|
| Autodesk Robot | Direct link from Revit (send, update, results back as needed) |
| ETABS / SAP2000 / SAFE | CSiXRevit (CSI plug-in): Revit to CSI and CSI back to Revit (new model or update) |
| midas Gen / midas Civil | midas Link for Revit (midas plug-in) |
| Dlubal RFEM / RSTAB | Dlubal's Revit interface (add-on), or SAF |
| Tekla Structures analysis model to other tools | A direct link installed per analysis application, file export, or the Tekla Open API; the supported applications are listed in the Tekla user assistance page "About analysis applications" for your version (Last verified: 2026-12, Tekla Structures 2025) |
| Tekla Structural Designer | Integration with Revit and Tekla Structures |
| SCIA, others | **SAF** (Structural Analysis Format, an open Excel-based format), or vendor links |
| Any (IFC) | IFC2x3 with the **Structural Analysis View** MVD, or IFC4 with `IfcStructuralAnalysisModel` and its members, supports and loads. IFC4 has no certified analysis MVD, and few tools read IFC4 analysis entities: test first |

Agree the version of the plug-in with the engineer, as plug-ins follow specific Revit and
solver versions.

Agree the route at the start, with a test exchange of a small part of the model.

## 4. Mapping

* Keep a **mapping table** for sections (`UC 254x254x73` ↔ `UC254x254x73`) and materials
  (`C30/37`, `S355`) per tool pair. Unmapped items are reported, never silently replaced.
* Units and coordinates: the same project origin and units in both tools
  (`shared-coordinates`).

## 5. Check every exchange

1. Counts of members, panels, supports and load cases before and after. For IFC
   exchanges the script counts them and compares two files:

   ```bash
   uv run scripts/structural_counts.py sent.ifc returned.ifc
   ```

   It lists every count that changed and the member names found in only one file (exit 1).
   For native links, compare the counts in each tool's model summary.
2. A few key members: section, material, length, end releases.
3. Total self-weight and total applied loads per load case (sum of reactions = loads).
4. Model geometry overlaid on the physical model: nothing moved or lost.
5. When results or changes come back, a list of changed elements, reviewed before
   accepting.

## 6. Round-trip discipline

Change sizes in one place per cycle, record the cycle (date, version, changes), and
re-run clash and model checks after the structural model updates the BIM. The engineer
of record is responsible for the analysis; the exchange only moves data.

## Units

* Agree force, moment and length units (kN, kN·m, m vs N, mm, kip, ft) per exchange; a
  wrong unit system scales loads silently. Check one support reaction and one member length
  after import.
* General unit checks: `cad-interop`.

## Pitfalls

* Links can replace an unmapped section or material by a default without an error:
  compare the section and material lists after every exchange against the mapping table.
* Self-weight is usually generated by the analysis tool from sections and density;
  sending it again as loads from BIM doubles it. Check the sum of reactions per load case.
* Updating the BIM from the analysis model overwrites geometry changed by others since the
  last send: freeze such edits during a cycle and review the change list before accepting.
* Analytical Automation and other generated analytical models still have gaps at nodes,
  wrong alignments and default releases: check them against section 2 like a hand-made
  model.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
