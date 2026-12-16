---
name: ifc-edit
description: Modifies existing IFC models with IfcOpenShell - bulk-set property values and attributes, add missing property sets, rename elements, delete elements safely, reassign types, storeys and classifications, and patch exports from Revit, Archicad or Tekla without re-exporting. Use when the user asks to fix, enrich, clean or update data in an .ifc file, fill in missing properties, rename or remove elements, or merge/patch IFC data.
---

# IFC edit

Editing IFC is safe when you follow three rules:

1. **Never overwrite the source.** Write to a new file (`-o`). `--in-place` keeps a `.bak`.
2. **Dry-run first.** Show the user which elements match before changing them.
3. **Edit through `ifcopenshell.api`, never by editing STEP text.** The API keeps
   relationships, owner history and inverse links consistent.

## Bulk edits with `ifc_bulk_edit.py`

```bash
uv run scripts/ifc_bulk_edit.py IN.ifc "<selector>" [--set-property PSET.PROP=VALUE ...]
                                 [--set-attribute ATTR=VALUE ...] [--delete]
                                 (-o OUT.ifc | --in-place) [--dry-run]
```

Selectors are the same as in the `ifc-query` skill. Values `true`/`false` become
booleans and numbers become numbers; anything else is text.

```bash
# 1. preview
uv run scripts/ifc_bulk_edit.py arch.ifc "IfcWall, Pset_WallCommon.FireRating=NULL" \
    --set-property Pset_WallCommon.FireRating="REI 60" --dry-run
# 2. apply to a copy
uv run scripts/ifc_bulk_edit.py arch.ifc "IfcWall, Pset_WallCommon.FireRating=NULL" \
    --set-property Pset_WallCommon.FireRating="REI 60" -o arch_fixed.ifc
# rename
uv run scripts/ifc_bulk_edit.py arch.ifc "IfcWall, Name=Wall" --set-attribute Name=WAL-EXT-200-04 -o out.ifc
# remove furniture before sending to the structural engineer
uv run scripts/ifc_bulk_edit.py arch.ifc "IfcFurniture + IfcFurnishingElement" --delete -o arch_nofurn.ifc
```

`--set-property` creates the property set when it does not exist, and edits an existing
`Qto_` quantity when the name points to one.

## Edits that need Python

Use `ifcopenshell.api` modules (0.8 style: call the function directly).

```python
import ifcopenshell, ifcopenshell.api.pset, ifcopenshell.api.spatial, ifcopenshell.api.type
import ifcopenshell.api.classification, ifcopenshell.util.selector as S

model = ifcopenshell.open("in.ifc")

# move elements to another storey
level2 = next(s for s in model.by_type("IfcBuildingStorey") if s.Name == "Level 2")
elements = S.filter_elements(model, 'IfcElement, location="Level 1", Name=/.*-L2-.*/')
ifcopenshell.api.spatial.assign_container(model, products=list(elements), relating_structure=level2)

# put a property on the TYPE so every occurrence inherits it
for wall_type in model.by_type("IfcWallType"):
    pset = ifcopenshell.api.pset.add_pset(model, product=wall_type, name="Pset_WallCommon")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"AcousticRating": "Rw 45"})

# add a classification reference (Uniclass 2015)
system = ifcopenshell.api.classification.add_classification(model, classification="Uniclass 2015")
for door in model.by_type("IfcDoor"):
    ifcopenshell.api.classification.add_reference(
        model, products=[door], classification=system, identification="Pr_30_59_24", name="Doors")

model.write("out.ifc")
```

Other common operations: `ifcopenshell.api.root.remove_product` (delete with cleanup),
`ifcopenshell.api.type.assign_type`, `ifcopenshell.api.material.assign_material`,
`ifcopenshell.api.root.reassign_class` (turn proxies into real classes),
`ifcopenshell.api.pset.remove_pset`, `ifcopenshell.api.owner` for owner history in IFC2X3.

Check the identification codes you write against the official classification table;
the Uniclass code above is an example.

## Fixing proxies

`IfcBuildingElementProxy` usually means a missing export mapping. Prefer fixing the
mapping and re-exporting (see `ifc-export-mapping`). If you must patch the file:

```python
import ifcopenshell.api.root
for proxy in S.filter_elements(model, "IfcBuildingElementProxy, Name=/.*Bollard.*/"):
    ifcopenshell.api.root.reassign_class(model, product=proxy, ifc_class="IfcBollard" if model.schema == "IFC4X3" else "IfcFurniture")
```

## Verify after every edit

1. Re-run `ifc_query.py` with the original selector: the count of non-compliant elements
   should be 0.
2. Open the result in a viewer (Bonsai, BIMcollab Zoom, Solibri, usBIM) or run the
   `model-health-check` skill (coordination plugin).
3. Report what changed: number of elements, which properties, the output path.

Patched IFC files diverge from the authoring model. Tell the user to also fix the source
(Revit, Archicad) or the next export will bring the problem back.
