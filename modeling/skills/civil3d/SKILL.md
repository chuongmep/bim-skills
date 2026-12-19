---
name: civil3d
description: "Models roads, site grading, drainage and utilities in Autodesk Civil 3D, with a LandXML check script. Use when the user builds surfaces from survey, sets the coordinate system or data shortcuts, creates alignments, profiles, assemblies and corridors, grades with feature lines, lays out pipe networks, computes cut and fill, or exchanges Civil 3D data through LandXML, IFC 4.3 or DWG. Not for road design criteria and earthworks method (alignment-corridor, earthworks), IFC 4.3 schema rules (ifc-infrastructure), Civil 3D API code (civil3d-api) or plain drafting (autocad)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Modelling steps need Autodesk Civil 3D; the script reads LandXML files without it."
---

# Civil 3D

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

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

  Data shortcuts keep the drawings small and the ownership clear. They are read-only
  references: the consumer cannot edit the object, and a renamed or moved source breaks
  the path until it is fixed with *Data Shortcuts > Repair Broken References*. Use xrefs for
  background graphics only. On Forma Data Management (formerly Autodesk Docs), use cloud data shortcuts (Collaboration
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
| Sections | Sample lines, then material lists, then cut/fill volumes by average end area. Average end area errs on curves and with sparse sample lines: treat the TIN-to-TIN volume surface as the reference and explain the difference |
| Grading | Feature lines and grading groups for platforms and ponds. Check that the slopes close. Civil 3D 2026.1 and later add *Daylight Feature Line* (Tech Preview; still a preview in 2027), which builds the daylight line from grading criteria without a grading group |
| Pipes | Parts lists, then rules (cover, slope), then the network. Check for interference and the profile view clearances |
| Drainage | Catchments from the surface (flow paths, time of concentration), then analysis: the integrated drainage tools of Civil 3D 2026.2 and later (catchments, channels, gravity pipes, ponds, underground storage, analysed by InfoDrainage cloud services), or Storm and Sanitary Analysis / InfoDrainage in older releases. Check flows, HGL and pond levels against the design storm the standard requires (last verified: 2026-12-17) |

## Exchange and check

* **LandXML:** for surfaces, alignments, profiles and pipes to other tools (12d,
  OpenRoads, InfraWorks, analysis tools). Check every export with:

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/modeling/skills/civil3d/scripts/landxml_summary.py corridor.xml
  ```

  It reports the units, coordinate system, surfaces (points, faces, Z range),
  alignments (length, geometry elements, profiles) and pipe networks, with lengths and
  elevations also in metres (`length_m`, `z_range_m`). If an alignment omits the optional
  `length` attribute, it sums the `CoordGeom` element lengths, but only when every element
  has one; otherwise the length is null (`length-missing`, `length-incomplete`). It flags a missing or empty coordinate system, empty surfaces, alignments
  without a design profile (`ProfAlign`), zero length, a length that is not a number, an unknown unit,
  and `linearUnit="foot"` (`ambiguous-foot`: LandXML has `USSurveyFoot` for survey feet).
  It streams the file and keeps only counts and the Z range, so memory does not grow with
  the surface. Exit code 1 means there are findings; `--format issues` writes issues@1.
* **IFC:** for IFC 4.3 use the IFC 4.3 Extension (Autodesk, May 2023; Civil 3D 2024+)
  and its command `IFCINFRAEXPORT` (`IFCINFRAEXPORTSELECTED` for a selection; unverified
  in Civil 3D 2027: check the command list of your release). It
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

* Rebuild the surfaces and corridors and resolve any out-of-date data shortcuts. While
  editing, keep *Rebuild - Automatic* off on large surfaces and corridors (a
  multi-million-triangle rebuild stalls every edit) and rebuild once before quantities.
* Run a design criteria check on the alignments and profiles.
* Report quantities by material, with their source and date.
* Purge and audit the production drawings.

## Pitfalls

* **Survey that does not line up with GIS or LandXML:** points were imported before the
  coordinate system was set.
* **Inflated volumes:** a surface without an outer boundary or maximum triangle length
  triangulates across concave edges and gaps.
* **Sections and volumes wrong on curves:** corridor frequency too coarse on curves and
  superelevation transitions.
* **Old surface or alignment in a sheet drawing:** the data shortcut was not synchronised.

## Limits

* LandXML carries geometry (points, surfaces, alignments, profiles, pipes), not corridors,
  assemblies, styles or labels; the receiver rebuilds the design intent.
* *Export Civil 3D Drawing* explodes objects: the result has no dynamic behaviour.
* Which IFC 4.3 entities the Infrastructure extension writes changes per release; check
  the file, not the documentation.
* `landxml_summary.py` checks structure and units only: not geometry continuity (gaps
  between alignment elements), triangle quality or design criteria.
