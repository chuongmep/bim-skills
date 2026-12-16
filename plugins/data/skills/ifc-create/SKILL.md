---
name: ifc-create
description: Creates new IFC models from scratch with IfcOpenShell - project, site, building, storeys, walls, slabs, columns, beams and spaces from a JSON building spec, plus Python patterns for custom geometry, types, materials and property sets. Use when the user asks to generate an IFC file, build a test or massing model, convert a list or spreadsheet of elements into IFC, or write code that authors IFC.
---

# IFC create

## Fast path: JSON spec -> IFC

```bash
uv run scripts/ifc_from_spec.py templates/building-spec.json -o building.ifc
```

[templates/building-spec.json](templates/building-spec.json) is a complete example
(two storeys, walls, slab, columns, beam, spaces). Spec rules:

* All dimensions in the spec are **metres**. `length_unit` (`"m"` or `"mm"`) only
  chooses the unit written into the IFC.
* Walls: `start`/`end` are the centreline in plan; `thickness`, optional `height`
  (defaults to the storey height).
* Slabs: `outline` polygon in plan, `thickness`; the **top** of the slab sits at the
  storey elevation (like Revit floors).
* Columns: `at` is the centre point; `size` is `[width, depth]`.
* Beams: `start`/`end` centreline, `size` `[width, depth]`, `top` = height of the top of
  the beam above the storey elevation.
* Spaces: `outline` and `height`; `name` is the room number, `long_name` the room name.
* Any element may have `name`, `type` (creates/reuses an `Ifc<Class>Type` of that name),
  `predefined_type` and `psets` (`{"Pset_WallCommon": {"IsExternal": true}}`).

To build a spec from a spreadsheet or a sketch, write the JSON first, show it to the
user, then run the script. Verify with the `ifc-query` summary.

## Custom models in Python

Follow this order; skipping a step gives files that viewers reject.

```python
import numpy as np, ifcopenshell
import ifcopenshell.api.project, ifcopenshell.api.root, ifcopenshell.api.unit
import ifcopenshell.api.context, ifcopenshell.api.aggregate, ifcopenshell.api.spatial
import ifcopenshell.api.geometry, ifcopenshell.api.material, ifcopenshell.api.pset

model = ifcopenshell.api.project.create_file(version="IFC4")
project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="My Project")
ifcopenshell.api.unit.assign_unit(model)            # default: millimetres, m², m³
ctx = ifcopenshell.api.context.add_context(model, context_type="Model")
body = ifcopenshell.api.context.add_context(model, context_type="Model",
        context_identifier="Body", target_view="MODEL_VIEW", parent=ctx)

site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Site")
building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Building")
storey = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level 1")
ifcopenshell.api.aggregate.assign_object(model, products=[site], relating_object=project)
ifcopenshell.api.aggregate.assign_object(model, products=[building], relating_object=site)
ifcopenshell.api.aggregate.assign_object(model, products=[storey], relating_object=building)

wall = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall", name="WAL-01")
ifcopenshell.api.geometry.edit_object_placement(model, product=wall, matrix=np.eye(4))
rep = ifcopenshell.api.geometry.add_wall_representation(model, context=body, length=5, height=3, thickness=0.2)
ifcopenshell.api.geometry.assign_representation(model, product=wall, representation=rep)
ifcopenshell.api.spatial.assign_container(model, products=[wall], relating_structure=storey)

concrete = ifcopenshell.api.material.add_material(model, name="C30/37", category="concrete")
ifcopenshell.api.material.assign_material(model, products=[wall], material=concrete)
model.write("out.ifc")
```

Geometry API arguments (`length`, `height`, `thickness`, placement matrices) are in
**metres** whatever the project unit; the API converts them.

Other representation helpers: `add_slab_representation(polyline=...)`,
`add_profile_representation(profile=...)` with `model.create_entity("IfcRectangleProfileDef", ...)`
or `IfcCircleProfileDef` for columns, beams, pipes; `add_mesh_representation` for
triangulated meshes (imports from other tools).

## Checklist for a valid model

* Exactly one `IfcProject`, with units and a `Model` context.
* Every element contained in a storey (or aggregated into an assembly).
* Spaces aggregated into a storey, not contained.
* Types assigned with `ifcopenshell.api.type.assign_type`, standard Pset names only.
* Validate: `python -m ifcopenshell.validate out.ifc` (schema rules), then open in a viewer.
