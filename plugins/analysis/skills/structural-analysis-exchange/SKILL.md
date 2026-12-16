---
name: structural-analysis-exchange
description: Exchanges structural models between BIM and analysis software without losing or corrupting data - the physical vs analytical model, preparing the Revit analytical model (nodes, alignment, releases, supports, loads), exchange routes (Revit to Robot, ETABS and SAP2000 through CSiXRevit, Tekla Structural Designer, SCIA, SAF format, IFC structural analysis view), mapping sections and materials, round-tripping results and design changes, and checks after every exchange. Use when the user sends a structural model to analysis software, brings analysis changes back to Revit or Tekla, fixes a broken analytical model, or sets up a structural BIM-analysis workflow. Not for structural design checks themselves or detailing (tekla-structures).
---

# Structural analysis exchange

## 1. Physical and analytical models

* The **physical model** (Revit, Tekla) is what is built; the **analytical model** is
  nodes, members, panels, supports and loads for analysis. They are related, not equal.
* In Revit 2023 and later the analytical model is a separate set of elements that can be
  associated with the physical ones; in older versions it was generated from them. Check
  the version and the team's workflow.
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
| ETABS / SAP2000 | CSiXRevit (CSI plug-in) |
| Tekla Structural Designer | Integration with Revit and Tekla Structures |
| SCIA, others | **SAF** (Structural Analysis Format, an open Excel-based format), or vendor links |
| Any | IFC with the structural analysis view (support varies by tool; test first) |

Agree the route at the start, with a test exchange of a small part of the model.

## 4. Mapping

* Keep a **mapping table** for sections (`UC 254x254x73` ↔ `UC254x254x73`) and materials
  (`C30/37`, `S355`) per tool pair. Unmapped items are reported, never silently replaced.
* Units and coordinates: the same project origin and units in both tools
  (`shared-coordinates`).

## 5. Check every exchange

1. Counts of members, panels, supports and load cases before and after.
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

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
