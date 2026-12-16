# Model health check catalogue

For each check: why it matters, common false positives, and how to fix it in the
authoring tool.

## H01 - Project units assigned (critical)

**Why:** without an `IfcUnitAssignment` length unit, every coordinate is ambiguous.
Viewers guess (often millimetres) and federated models end up 1000x apart.

**Fix:** re-export; in hand-made files call `ifcopenshell.api.unit.assign_unit`.

## H02 - Georeferencing present (minor)

**Why:** federation and GIS integration need a common coordinate reference. IFC4+
uses `IfcMapConversion` + `IfcProjectedCRS`; IFC2X3 can only carry
`IfcSite.RefLatitude/RefLongitude/RefElevation` (or the ePSet_MapConversion workaround).

**False positives:** early design models with an agreed local origin; the BEP may
waive it.

**Fix:**
- Revit: set the Survey Point/Project Base Point, then in the IFC exporter choose
  *Coordinate Base = Shared Coordinates* and (2023+) fill *IFC Georeference*.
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

**Method:** same IFC class and identical world bounding box (rounded to
`--tolerance`, default 10 mm).

**False positives:** symmetrical stacked elements of exactly identical size placed
in the same spot are by definition duplicates; but two disciplines modelling the
same beam is a *coordination* issue, not an authoring mistake - route it to the
coordination meeting.

**Fix:** Revit *Warnings > Identical instances in the same place*; Archicad *Find &
Select* by position; delete the copy, keep the one with the richer data.

## H06 - Physical elements have geometry (minor)

**Why:** elements without a representation cannot be seen, clashed or measured.

**False positives:** analytical-only or schedule-only elements by design.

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
