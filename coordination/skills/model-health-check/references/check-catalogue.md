# Model health check catalogue

For each check: why it matters, common false positives, and how to fix it in the
authoring tool.

## H01 - Project units assigned (critical)

**Why:** without an `IfcUnitAssignment` length unit, every coordinate is ambiguous.
Viewers guess (often millimetres) and federated models end up 1000x apart.

**Fix:** re-export; in hand-made files call `ifcopenshell.api.unit.assign_unit`.

## H02 - Georeferencing present (minor)

**Why:** federation and GIS integration need a common coordinate reference. IFC4+
uses `IfcMapConversion` (or `IfcRigidOperation`) + `IfcProjectedCRS`; IFC2X3 can only carry
`IfcSite.RefLatitude/RefLongitude/RefElevation` (or the `ePSet_MapConversion` workaround).

**Levels:** an `IfcCoordinateOperation` (`IfcMapConversion`, `IfcMapConversionScaled` or
`IfcRigidOperation`) to an `IfcProjectedCRS` or `IfcGeographicCRS` passes. In IFC2X3 the
buildingSMART guide's `ePSet_MapConversion` / `ePSet_ProjectedCRS` on `IfcProject` or
`IfcSite` pass; the `ePset_` spelling is accepted as an alias (property names unverified for
the 2027 exporter). Site latitude/longitude
alone is reported as `info` ("approximate only"): Revit writes it from the project
location in every export, so it proves little. Latitude/longitude of 0,0, or nothing at
all, fails.

**False positives:** early design models with an agreed local origin; the BEP may
waive it.

**Fix:**
- Revit: set the Survey Point/Project Base Point, then in the IFC exporter choose
  *Coordinate Base = Shared Coordinates* and fill the exporter's georeference
  settings (projected CRS, EPSG code) where your exporter version offers them
  (unverified: the dialog name and the first version vary).
- Archicad: *Survey Point* + *Geo-location* in the IFC translator.
- Tekla: *Base point* with coordinate system, export with "Base point" location.

## H03 - Unique GlobalIds (critical)

**Why:** GlobalIds key every BCF issue, clash result and COBie row. Duplicates break
change tracking and make viewers drop elements.

**Fix:** find the duplicated source (often two exports appended, or copy-pasted IFC
lines). Re-export; never "fix" by regenerating all GUIDs on a live model, because
downstream issues will lose their references.

## H04 - Elements contained in the spatial structure (major)

**Why:** an element that is not in `IfcRelContainedInSpatialStructure` (directly, or
via its aggregate/host) is invisible in storey-based views, schedules and many
viewers' trees, and often missing from quantity take-off.

**False positives:** elements deliberately outside a building (site furniture placed
under `IfcSite` *is* contained - not reported).

**Fix:**
- Revit: elements without a level (some families, model groups); check the *Level*
  parameter and the exporter's *Split walls and columns by level*.
- Archicad: elements on a story that is not exported.
- Bonsai/ifcopenshell: `ifcopenshell.api.spatial.assign_container`.

## H05 - Duplicate elements (major)

**Why:** duplicates double quantities and cost, create phantom clashes and confuse
contractors.

**Method:** same IFC class and world bounding boxes whose corners all lie within
`--tolerance` (default 10 mm) of each other, compared by distance, not by rounding.

**False positives:** symmetrical stacked elements of exactly identical size placed
in the same spot are by definition duplicates; but two disciplines modelling the
same beam is a *coordination* issue, not an authoring mistake - route it to the
coordination meeting.

**Fix:** Revit *Warnings > Identical instances in the same place*; Archicad *Find &
Select* by position; delete the copy, keep the one with the richer data.

## H06 - Physical elements have geometry (minor)

**Why:** elements without a representation cannot be seen, clashed or measured.

**False positives:** analytical-only or schedule-only elements by design. Assemblies
(`IfcElementAssembly`, curtain walls, stairs) whose parts carry the geometry are not
reported.

## H07 - Elements have a type (minor)

**Why:** types carry shared data (manufacturer, model, fire rating) once instead of
per instance; COBie and asset registers need them.

**False positives:** survey/existing-condition models; in-place elements allowed by
the BEP.

**Fix:** Revit exports family types as `Ifc*Type` automatically; untyped results
usually come from in-place families or from exporters set to "Export as proxy".

## H08 - No IfcBuildingElementProxy (minor)

**Why:** proxies carry no semantics - checkers, quantity rules and FM systems skip
them.

**Fix:** map the category or family to the right IFC class (Revit: *IFC Export
Classes* table or the family parameter `IfcExportAs`; Archicad: *IFC Translator >
Type mapping*).

## H09 - Elements have a Name (minor)

**Why:** names are what people see in every viewer, BCF topic and schedule.

## H10 - Storeys are not empty (info)

**Why:** empty storeys clutter the tree and may indicate missing exports (an entire
level was filtered out). Confirm with the author before deleting.

## H11 - File is valid against the schema (major)

**Why:** a file with wrong attribute types, missing mandatory attributes or malformed
GlobalIds breaks strict readers (checkers, CDE viewers) before any content check.
Uses `ifcopenshell.validate` (schema level, not the EXPRESS WHERE rules); the first 50
errors are listed. `--no-validate` skips it on very large files.

**Fix:** usually an exporter bug or a hand/script edit; re-export, or fix with
`ifcopenshell.api` (see `ifc`, `references/edit.md`).

## H12 - Geometry near the origin (minor)

**Why:** viewers and clash engines often work in single precision; coordinates beyond
about 10 km lose millimetre accuracy (jittering, false clashes). Large map coordinates
belong in `IfcMapConversion`, not in the placements. `--max-distance` changes the limit.

**Fix:** export with a project/survey base point near the model and georeference it
(H02).

## H13 - Representations produce a shape (minor)

**Why:** the geometry kernel silently drops representations it cannot triangulate
(broken BReps, unsupported curves, point clouds as `Body`), so the element exists but
is invisible in viewers and never clashes. H06 only catches a missing representation.

**Fix:** re-export with a different geometry option (BRep vs extrusion), or remodel the
element in the authoring tool.

## H14 - Storey names and elevations (minor)

**Why:** two storeys at the same elevation, two storeys with one name, or a storey
without an elevation break level-based schedules, quantity take-off per level and
clash grouping by level. Across a federation, the same storey at different elevations
in two models means the models are not aligned (`clash-detection`,
`federation_check.py` F04). Elevation is read from the storey placement, else from the
`Elevation` attribute; two storeys within 10 mm count as the same elevation. Storeys
are compared within one `IfcBuilding`, so two buildings may both have a `Level 1` at 0.

**Fix:** delete unused or duplicated levels in the authoring tool, or exclude them from
the export (Revit: only levels with the *Building Story* property ticked become
`IfcBuildingStorey`; check the name in your version).

## H15 - Site, building and true north (minor; true north info)

**Why:** some checkers, viewers and CDEs expect `IfcProject > IfcSite > IfcBuilding >
IfcBuildingStorey`; a model without a site or building is placed oddly or rejected. A
model context without `TrueNorth` leaves north at +Y, which is wrong for solar studies
and site plans when the project is rotated.

**Fix:** export with the project site and building (Revit: project information and the
site are exported by default; a hand-built IFC must create them); set true north in the
authoring tool (Revit: Manage > Position > Rotate True North).

## Beyond this script

H11 is schema-level only. For a submission, also run the buildingSMART Validation
Service, which checks the normative rules and implementer agreements beyond the schema
and gives a report the receiving party can reproduce (see
[resources.md](resources.md)).
