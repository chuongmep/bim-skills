---
name: template-setup
description: "Builds, audits and upgrades a company Revit project template (RTE). Use when the user decides what belongs in the template (units, view templates, styles, title blocks, parameters, export setups), upgrades it to a new Revit year, splits discipline variants, controls changes with release notes, repairs Transfer Project Standards damage, tests it with a sample project, or slims a heavy template. Not for project modelling (revit-modeling), families (revit-families), a project's sheets and views (revit-documentation) or software deployment (software-deployment)."
license: MIT
compatibility: "Needs Autodesk Revit."
---

# Revit template setup

## 1. What belongs in the template

| Area | Contents |
|---|---|
| Units | Length, area, volume, angle, slope; rounding and symbols per discipline |
| Browser organisation | Views and sheets grouped by parameters (for example `View_Discipline`, `View_Purpose`) |
| View templates | Plans, RCPs, sections, elevations, 3D, working vs presentation; with filters |
| Object styles | Category line weights, colours, patterns, materials |
| Lines | Line styles, line weights (model, perspective, annotation tables), line patterns |
| Fill patterns | Drafting and model patterns, named and purged |
| Annotation | Text types, dimension types, tags, keynote settings, spot elevations, arrowheads |
| Title blocks | Company title blocks with shared parameters for project and sheet data |
| Sheets and revisions | Sheet Collections per package or discipline (Revit 2025+); revision numbering sequences (Revit 2022+) |
| Schedules | Standard schedules (doors, rooms, sheets, QA schedules) |
| Parameters | Shared parameter file reference, project parameters bound to categories |
| Phases | Standard phases and phase filters |
| Worksets | Default names (created on enabling worksharing; document them or set with a script) |
| Export settings | DWG export setups with layer and line weight mapping (`cad-interop`); IFC: see below |
| Materials | A small, named library with identity data and appearance |
| Starting view | A cover view with template version, help links and rules |

**IFC export in the template:** keep the IFC export classes mapping file, a saved IFC setup
per purpose (IFC version and MVD, *Coordinate Base = Shared Coordinates*, common property
sets, base quantities, classification), its property mapping (Revit 2026.3 and later: a
property mapping setup edited in *Modify Setup* and exported to a file; older: the
user-defined property set `.txt`; last verified: 2026-12-17), and the built-in IFC type parameters on the
template's types. Store the files next to the
template in the controlled folder. How to set each option: `ifc`,
references/export-mapping.md.

## 2. What does not belong

* Project model content (walls, rooms, links) beyond a few basic types and levels.
* Large loadable families; load them from the library (`revit-families`) when needed.
* Imported CAD, raster images, unused view templates and test views.
* Rule: if it is not used on most projects, keep it in the library, not the template.

## 3. Naming and variants

* Name every type, view template, filter and parameter by the company standard (`naming-convention`).
* File name carries discipline, Revit version and template version, for example `CO_ARC_R2027_v3.2.rte`.
* One core template plus discipline variants (ARC, STR, MEP) built from it, or one combined template with discipline view templates. Variants are easier to use, harder to keep in sync; record which approach and why.

## 4. Version upgrade (each Revit release)

1. Open the template in the new version and save as a new file; never overwrite the old one.
2. Upgrade the families and title blocks in the library in the same pass.
3. Purge unused (repeat until nothing changes) and check warnings.
4. Open with *Audit* ticked; then *Save As > Options > Compact file*.
5. Check new release features and default settings that may need configuring (check current release notes).
6. Run the test project (section 6) before release.

## 5. Change control

* One owner (BIM manager or a template group); changes by request, not by direct edit.
* Keep the master template in the CDE or a controlled folder; users get read-only copies.
* Release notes per version: what changed, why, impact on live projects.
* Live projects do not auto-update: decide per change whether to push it, and how.
* Record decisions and how-tos in the knowledge base (`knowledge-management`).

**Transfer Project Standards caveats:** it copies whole categories of settings, can overwrite same-named types and view templates, and may bring in unwanted dependent items (fill patterns, line styles). It moves only what its list shows in your Revit version (recent lists include browser organisation, project parameters and revision numbering sequences); anything not in the list, such as worksets, the starting view or loadable families, must be set up by another route (unverified per version: read the list in the dialog). Test on a copy first, and use *New Only* where available.

## 6. Test with a sample project

- [ ] New project from the template opens with the starting view and no warnings
- [ ] Model a small test building: walls, floors, doors, rooms, one MEP system
- [ ] Place views from each view template and check graphics and filters
- [ ] Tag, dimension and schedule; check text sizes at the usual scales
- [ ] Print to PDF and export DWG and IFC with the saved setups; check layers and properties
- [ ] Enable worksharing; check default worksets
- [ ] File size and load time of a new project recorded against the previous version (a
      template above roughly 50 MB slows every project; indicative, not a norm)

## Units

* Project units (*Manage > Project Units*: length, area, volume, angle, slope, rounding) are set here and inherited by every project.
* DWG and IFC export setups carry their own unit setting; check it matches (mm vs m) per discipline.

## Pitfalls

* **Overwriting on upgrade:** save the upgraded template as a new file; live projects may
  still need the old one.
* **Library content in the template:** large families, imported CAD and test views slow
  every new project.
* **Expecting live projects to update:** they keep the template they started from; decide
  per change whether and how to push it.

## Limits

* A template (`.rte`) cannot be workshared. Worksets, links and Shared Sites exist only
  after a project is created from it, so set them in a post-creation script or checklist.
* Transfer Project Standards cannot move loadable families or worksets, and has no
  dry run or difference report (caveats in section 5).
* Revit has no built-in template diff: to write release notes, export the lists of view
  templates, filters, line styles and parameters through the API (`revit-api`) for both
  versions and compare them.
