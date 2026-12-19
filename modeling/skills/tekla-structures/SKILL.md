---
name: tekla-structures
description: "Models, details and issues steel and concrete structures in Tekla Structures. Use when the user sets up a Tekla environment, firm folder or catalogues, models parts, assemblies, cast units and connections, sets numbering, creates GA, assembly or single-part drawings, NC/DSTV files and reports, works with Tekla Model Sharing and Trimble Connect, or exchanges IFC with design models. Not for analysis model exchange (structural-analysis-exchange), Allplan rebar (allplan) or IFC mapping in general (ifc)."
license: MIT
compatibility: "Needs Tekla Structures."
---

# Tekla Structures

Yearly releases (2025, 2026, ...); facts below are for Tekla Structures 2026 unless a
version is named. The **subscription** decides what you can do (last verified:
2026-12-17, help.trimble.com `ts_configurations`): *Diamond* for detailing and production,
*Graphite* for modelling and design documentation (no numbering of steel or precast
assemblies; CNC and MIS export only from models numbered in Diamond), *Carbon* for
viewing and collaboration. Check the subscription before promising drawings, numbering
or NC files.

## Set-up

* Use the right **environment and role** (region and company settings). They decide the
  profiles, materials, bolts, drawing settings and reports. Keep the firm folder under
  version control.
* Set grids and work planes first, and agree the origin and coordinates with the design
  team (`shared-coordinates`).
* Check that the profile and material catalogues hold the national sections the project
  specifies (for example EN, AISC, JIS or GB); add missing ones to the firm folder
  catalogue, not per model.
* **Phases:** use them for erection or delivery sequence. Each part gets a phase, and
  drawings and reports can be filtered by phase.

## Modelling

* **Parts** use catalogue profiles and materials only. User-defined profiles go into
  the profile catalogue with a clear name.
* **Assemblies** (steel) and **cast units** (concrete): each one has one main part.
  Check them in Organizer before numbering.
* **Components:** use system connections and details (base plates, end plates,
  splices) with saved attributes per project. Custom components go in the firm folder.
* Bolts and welds come from components where possible. Every loose bolt and weld is
  something that can be missed.
* Run **clash check** in the model before numbering. Fix it, or document it as accepted.

## Numbering

* Set up the numbering series per assembly type (for example `B` beams, `C` columns,
  `PL` plates) with start numbers that do not overlap between phases or areas.
* Number after every modelling change that affects fabrication. Identical parts get
  the same number, so check that "identical" means identical: same profile, material,
  holes and welds.
* Never renumber issued parts without a revision process.

## Drawings and outputs

| Output | Rule |
|---|---|
| General arrangement (GA) | Saved view settings per drawing type. Marks show the assembly positions |
| Assembly / single-part / cast-unit drawings | Create them with saved drawing settings (wizards). Check the dimensions and marks before issue |
| Revisions | Revise and issue through Document Manager. Never edit issued drawings without a revision |
| Reports | Material lists, bolt lists and assembly lists from report templates, filtered by phase |
| NC files | DSTV NC (and DXF) for CNC, generated per part after numbering |

## Collaboration and IFC

* Use multi-user mode or **Tekla Model Sharing** for teams. Write out and read in often.
* **Trimble Connect** is the usual project space around Tekla: Model Sharing stores its
  data there, reference models can be attached from it, and ToDos (BCF-compatible)
  carry the coordination issues (`bcf-workflow`). Platform set-up: `cde-administration`.
* Use **IFC** to and from design models: reference the architectural and structural
  design IFC as reference models.
* IFC export (*File > Export > IFC*). Since **Tekla Structures 2026** (released March
  2026) one *Export IFC* dialog covers IFC2x3, IFC4 and IFC 4.3 (buildingSMART 4.3.2, the
  `IFC4X3_ADD2` release); earlier versions had separate IFC2x3 and IFC4 dialogs, with IFC
  4.3 as export types of the IFC4 one: *Bridge view* since 2022, and *Reference view* and
  *Design transfer view (IFC4.3)* for buildings since 2025 SP7. Last verified: 2026-12-19
  against the 2022, 2025 SP7 and 2026 release notes (help.trimble.com).
  * Schema: IFC4 *Reference view* for coordination, *Design transfer view* only when the
    receiver edits geometry; IFC 4.3 (bridges or buildings) when the receiver asks for it.
    Check the receiver can read 4.3 before switching.
  * Entity mapping: 2026 adds `IfcCovering`, `IfcCurtainWall`, `IfcRampFlight` and
    `IfcStairFlight`, a choosable entity for rebar, and *None* for assemblies (parts
    exported without an `IfcElementAssembly`). Older versions map these to
    `IfcBuildingElementProxy` or plates.
  * property sets from the property set definition files (`.xml`, *Additional property
    sets*), mapping UDAs to `Pset_*` names;
  * *Location by*: model origin, work plane or a named base point; use the same base
    point as `shared-coordinates` on every export.
  Mapping rules and checks: `ifc` (its references/export-mapping.md).
* Use **Organizer** for categories, property reports and model quantity checks before
  issue.

## Units

* Tekla works in mm. When inserting reference models (DWG, IFC, DGN) set the scale or unit
  on insert; IFC from Tekla is normally in mm. Unit checks: `cad-interop`.

## Pitfalls

* **Stale marks on drawings and NC files:** numbering ran before the last clash fix or
  fabrication change; number again before issue.
* **False identicals:** parts with one number must match in profile, material, holes and
  welds; numbering compares only what its settings list.
* **A profile or component missing in the next model:** it was added to one model's
  catalogue, not to the firm folder.
* **Model shifts between IFC issues:** a different *Location by* per export; use the
  agreed base point every time.

## Limits

* Model Sharing does not lock objects: two users changing the same object conflict at
  *Read in*, and one change wins. Agree who models what (by phase or area).
* Numbering is only as strict as the numbering settings; it does not compare attributes
  they leave out.
* Open API plug-ins are built against one version's assemblies; rebuild and test them
  for each yearly release.
* IFC 4.3 export of buildings needs Tekla Structures 2025 SP7 or later; 2022 to 2025 SP6
  write 4.3 for bridges only.
* Graphite and Carbon subscriptions cannot number steel or precast assemblies or start
  production output on their own (see the subscription note above).

## Resources

Read [references/resources.md](references/resources.md) when you need Tekla Open API
examples (no skill here covers Open API code yet), libraries or tools.
