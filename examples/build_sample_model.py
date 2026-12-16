# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8"]
# ///
"""Build the small IFC4 sample model used by the examples and the test suite.

The model is deliberately imperfect so that every QA/QC and clash skill has
something to find:

* a duct that runs through a beam (hard clash)
* two columns at the same location (duplicate)
* a wall without ``Pset_WallCommon.FireRating`` (incomplete data)
* a wall named "Wall" that breaks the naming convention
* a chair that is not contained in any storey (orphan element)

Usage::

    uv run examples/build_sample_model.py [output.ifc]
"""

from __future__ import annotations

import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.type
import ifcopenshell.api.unit
import numpy as np


def placement(x: float = 0.0, y: float = 0.0, z: float = 0.0, rotate_z_deg: float = 0.0) -> np.ndarray:
    """Return a 4x4 placement matrix (metres, rotation about Z)."""
    a = np.radians(rotate_z_deg)
    m = np.eye(4)
    m[0, 0], m[0, 1] = np.cos(a), -np.sin(a)
    m[1, 0], m[1, 1] = np.sin(a), np.cos(a)
    m[:3, 3] = (x, y, z)
    return m


def build(path: Path) -> Path:
    model = ifcopenshell.api.project.create_file(version="IFC4")
    project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="BIM Skills Sample")

    # SI units in metres keep the geometry easy to reason about.
    units = [
        ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT"),
        ifcopenshell.api.unit.add_si_unit(model, unit_type="AREAUNIT"),
        ifcopenshell.api.unit.add_si_unit(model, unit_type="VOLUMEUNIT"),
    ]
    ifcopenshell.api.unit.assign_unit(model, units=units)

    model3d = ifcopenshell.api.context.add_context(model, context_type="Model")
    body = ifcopenshell.api.context.add_context(
        model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=model3d
    )

    site = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSite", name="Sample Site")
    building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="Building A")
    level1 = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level 1")
    level2 = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name="Level 2")
    level1.Elevation, level2.Elevation = 0.0, 3.0
    ifcopenshell.api.aggregate.assign_object(model, products=[site], relating_object=project)
    ifcopenshell.api.aggregate.assign_object(model, products=[building], relating_object=site)
    ifcopenshell.api.aggregate.assign_object(model, products=[level1, level2], relating_object=building)
    for element in (site, building, level1):
        ifcopenshell.api.geometry.edit_object_placement(model, product=element, matrix=placement())
    ifcopenshell.api.geometry.edit_object_placement(model, product=level2, matrix=placement(z=3.0))

    def box(ifc_class: str, name: str, length: float, width: float, height: float, at: np.ndarray, storey):
        """Create an element whose body is an extruded box (length along local X)."""
        element = ifcopenshell.api.root.create_entity(model, ifc_class=ifc_class, name=name)
        rep = ifcopenshell.api.geometry.add_wall_representation(
            model, context=body, length=length, height=height, thickness=width
        )
        ifcopenshell.api.geometry.assign_representation(model, product=element, representation=rep)
        ifcopenshell.api.geometry.edit_object_placement(model, product=element, matrix=at)
        if storey is not None:
            ifcopenshell.api.spatial.assign_container(model, products=[element], relating_structure=storey)
        return element

    # --- Walls: a 10 m x 6 m rectangle, 200 mm thick, 3 m high -------------------------
    wall_type = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name="WAL-EXT-200")
    walls = [
        box("IfcWall", "WAL-EXT-200-01", 10.0, 0.2, 3.0, placement(0, 0, 0), level1),
        box("IfcWall", "WAL-EXT-200-02", 6.0, 0.2, 3.0, placement(10, 0, 0, 90), level1),
        box("IfcWall", "WAL-EXT-200-03", 10.0, 0.2, 3.0, placement(10, 6, 0, 180), level1),
        box("IfcWall", "Wall", 6.0, 0.2, 3.0, placement(0, 6, 0, 270), level1),  # bad name
    ]
    ifcopenshell.api.type.assign_type(model, related_objects=walls, relating_type=wall_type)
    for i, wall in enumerate(walls):
        pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="Pset_WallCommon")
        props = {"IsExternal": True, "LoadBearing": True}
        if i != 2:  # WAL-EXT-200-03 is missing its fire rating on purpose
            props["FireRating"] = "REI 120"
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties=props)

    # --- Slab on Level 2 ---------------------------------------------------------------
    slab = ifcopenshell.api.root.create_entity(model, ifc_class="IfcSlab", name="SLB-200-L2")
    slab.PredefinedType = "FLOOR"
    rep = ifcopenshell.api.geometry.add_slab_representation(
        model, context=body, depth=0.2, polyline=[(0, 0), (10, 0), (10, 6), (0, 6)]
    )
    ifcopenshell.api.geometry.assign_representation(model, product=slab, representation=rep)
    ifcopenshell.api.geometry.edit_object_placement(model, product=slab, matrix=placement(0, 0, 3.0))
    ifcopenshell.api.spatial.assign_container(model, products=[slab], relating_structure=level2)

    # --- Structure: two interior columns (one duplicated) and a beam -------------------
    box("IfcColumn", "COL-300x300-01", 0.3, 0.3, 3.0, placement(3.35, 2.85, 0), level1)
    box("IfcColumn", "COL-300x300-02", 0.3, 0.3, 3.0, placement(6.35, 2.85, 0), level1)
    box("IfcColumn", "COL-300x300-01", 0.3, 0.3, 3.0, placement(3.35, 2.85, 0), level1)  # duplicate
    for col in model.by_type("IfcColumn"):
        pset = ifcopenshell.api.pset.add_pset(model, product=col, name="Pset_ColumnCommon")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"LoadBearing": True})
    box("IfcBeam", "BEA-300x500-01", 9.6, 0.3, 0.5, placement(0.2, 2.85, 2.5), level1)

    # --- MEP: a duct that crosses the beam ---------------------------------------------
    duct = box("IfcDuctSegment", "DUC-400x300-01", 5.6, 0.4, 0.3, placement(5.2, 0.2, 2.6, 90), level1)
    pset = ifcopenshell.api.pset.add_pset(model, product=duct, name="Pset_DuctSegmentTypeCommon")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Reference": "SUPPLY-AIR"})

    # --- Spaces ------------------------------------------------------------------------
    space = box("IfcSpace", "101", 9.6, 5.6, 2.5, placement(0.2, 0.2, 0), None)
    space.LongName = "Office"
    ifcopenshell.api.aggregate.assign_object(model, products=[space], relating_object=level1)

    # --- An orphan element (not contained in any storey) -------------------------------
    box("IfcFurniture", "Chair", 0.5, 0.5, 0.9, placement(2, 2, 0), None)

    path.parent.mkdir(parents=True, exist_ok=True)
    model.write(str(path))
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("sample-model.ifc")
    print(f"Wrote {build(out)}")
