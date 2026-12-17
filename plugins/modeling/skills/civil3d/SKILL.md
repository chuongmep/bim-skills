---
name: civil3d
description: "Models civil and site works in Autodesk Civil 3D - drawing set-up and coordinate system, points and description keys, surfaces (TIN from points, breaklines, boundaries), alignments, profiles and assemblies, corridors and sections, grading and feature lines, gravity and pressure pipe networks, data shortcuts between drawings, quantity takeoff, and exchange through LandXML, IFC and DWG - with a LandXML check script. Use when the user designs roads, site grading, drainage or utilities in Civil 3D, structures a Civil 3D project, or exchanges civil data with other tools. Not for IFC 4.3 rules (ifc-infrastructure in civil), road design criteria and earthworks method (alignment-corridor, earthworks), Civil 3D API code (civil3d-api) or plain drafting (autocad)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Modelling steps need Autodesk Civil 3D; the script reads LandXML files without it."
---

# Civil 3D

## Project structure

* **Coordinate system first:** set it with the `MAPCSASSIGN` command or *Drawing Settings*
  (EPSG/zone) before you import survey data. Agree it with the survey and the
  other disciplines (see `shared-coordinates`).
* **One object family per drawing, linked with data shortcuts:**
  * `EG` (existing ground surface);
  * `ALG` (alignments and profiles);
  * `COR` (corridors);
  * `PIPE` (networks);
  * `SHEETS` (production).

  Data shortcuts keep the drawings small and the ownership clear. Use xrefs for
  background graphics only. On Autodesk Docs, use cloud data shortcuts (Collaboration
  for Civil 3D) instead of a file-server working folder; data for Forma goes through the
  Civil 3D data exchange (public beta in 2026, unverified for later releases).
* **Styles and label sets:** take them from the company template. Never format objects
  by hand.

## Core workflow

| Step | Key points |
|---|---|
| Points | Description keys map survey codes to layers and styles. Use point groups to build surfaces |
| Surfaces | Build from the point groups, then add breaklines (kerbs, ridges, ditches) and an outer boundary. Check for spikes and wrong triangles, edit them with rules not by hand, and set a sensible max triangle length |
| Alignments | Use design criteria (speed, minimum radius, superelevation) and check them against the design standard. Station equations only when needed |
| Profiles | Existing ground profile from the surface; the design profile with K-values and grades within the criteria |
| Assemblies | Subassemblies (lanes, kerbs, daylight) with target parameters, kept in a shared tool palette |
| Corridors | Regions and targets (width, elevation, surface). Use a frequency fine enough for curves. Build the corridor surfaces with boundaries |
| Sections | Sample lines, then material lists, then cut/fill volumes by average end area. Compare them with a TIN-to-TIN volume surface |
| Grading | Feature lines and grading groups for platforms and ponds. Check that the slopes close. Civil 3D 2027 adds *Daylight Feature Line* (Tech Preview), which builds the daylight line from grading criteria without a grading group |
| Pipes | Parts lists, then rules (cover, slope), then the network. Check for interference and the profile view clearances |
| Drainage | Catchments from the surface (flow paths, time of concentration), then analysis: the integrated drainage tools of Civil 3D 2027+ (catchments, channels, gravity pipes, ponds, underground storage, analysed by InfoDrainage cloud services), or Storm and Sanitary Analysis / InfoDrainage in older releases. Check flows, HGL and pond levels against the design storm the standard requires (last verified: 2026-12) |

## Exchange and check

* **LandXML:** for surfaces, alignments, profiles and pipes to other tools (12d,
  OpenRoads, InfraWorks, analysis tools). Check every export with:

  ```bash
  uv run scripts/landxml_summary.py corridor.xml
  ```

  It reports the units, coordinate system, surfaces (points, faces, Z range),
  alignments (length, geometry elements, profiles) and pipe networks. It flags a
  missing or empty coordinate system, empty surfaces, alignments without a design
  profile (`ProfAlign`), and zero length. It streams the file and drops each counted
  surface point, so large surfaces are fine. Exit code 1 means there are findings.
* **IFC:** for IFC 4.3 use the IFC 4.3 Extension (Autodesk, May 2023; Civil 3D 2024+)
  and its command `IFCINFRAEXPORT` (`IFCINFRAEXPORTSELECTED` for a selection). It
  writes corridors, pipe networks, bridges and other objects. The older `IFCEXPORT`
  writes IFC2x3 or IFC4x1, with alignments only when the schema is set to 4x1. What the
  extension writes for alignments depends on the release, so check that `IfcAlignment` is
  in the file. Set the IFC base point or `IfcMapConversion` so the file lands at the
  right place. IFC 4.3 rules: `ifc-infrastructure`; check the file with
  `model-health-check` (coordination plugin).
* **DWG for others:** export to AutoCAD with *Export Civil 3D Drawing* (it explodes the
  objects), and agree the layer mapping first.
* **Dynamo for Civil 3D:** use it for repetitive placement and checks, such as
  placing objects along alignments, or reports.

## Units

* *Drawing Settings > Units and Zone*: drawing units, angle units, scale and coordinate
  system. Check them before importing points or LandXML.
* On US projects confirm survey foot vs international foot (`cad-interop`); LandXML states
  its own units in the `Units` element.

## Before issue

* Rebuild the surfaces and corridors and resolve any out-of-date data shortcuts.
* Run a design criteria check on the alignments and profiles.
* Report quantities by material, with their source and date.
* Purge and audit the production drawings.

## Pitfalls

* **Points before the coordinate system:** survey imported before `MAPCSASSIGN` has no CRS
  behind it, so maps, GIS data and LandXML exports do not line up; set the system first.
* **Surface without a boundary:** the TIN triangulates across concave edges and gaps and
  inflates volumes; add an outer boundary and a maximum triangle length.
* **Coarse corridor frequency** cuts corners on curves and in superelevation transitions,
  and misstates sections and volumes; tighten it there.
* **Out-of-date data shortcuts:** a drawing keeps the old surface or alignment until the
  reference is synchronised; resolve every shortcut before issue.
* **Missing `IfcAlignment`:** `IFCEXPORT` writes alignments only with the 4x1 schema, and
  the 4.3 extension varies by release; search the file for `IfcAlignment`.
