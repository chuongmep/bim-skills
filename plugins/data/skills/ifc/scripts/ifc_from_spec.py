# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Create an IFC model from a JSON building specification.

The spec describes storeys with walls, slabs, columns, beams and spaces. All
dimensions in the spec are in metres; ``length_unit`` only chooses the unit
written into the IFC file. See ``assets/building-spec.json`` for an example. Unknown keys
(``doors``, a typo) are an error, exit 2; keys starting with ``_`` are comments.

Example::

    uv run scripts/ifc_from_spec.py assets/building-spec.json -o new-building.ifc
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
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

ITEM_KEYS = {"name", "type", "predefined_type", "psets"}
STOREY_ITEMS = {
    "walls": ITEM_KEYS | {"start", "end", "thickness", "height"},
    "slabs": ITEM_KEYS | {"outline", "thickness"},
    "columns": ITEM_KEYS | {"at", "size", "height"},
    "beams": ITEM_KEYS | {"start", "end", "size", "top"},
    "spaces": ITEM_KEYS | {"outline", "height", "long_name"},
}


def check_keys(item: dict, allowed: set[str], where: str) -> None:
    """An unknown key is an error, not a silently missing door. ``_comment`` keys are allowed."""
    if not isinstance(item, dict):
        raise ValueError(f"{where}: expected an object, got {item!r}")
    for key in item:
        if key in allowed or key.startswith("_"):
            continue
        close = difflib.get_close_matches(key, sorted(allowed), n=1)
        hint = f"did you mean {close[0]!r}?" if close else f"allowed: {', '.join(sorted(allowed))}"
        raise ValueError(f"{where}: unknown key {key!r} ({hint})")


def check_spec(spec: dict) -> None:
    check_keys(spec, {"schema", "project", "site", "building", "length_unit", "storeys"}, "spec")
    if not spec.get("storeys"):
        raise ValueError("spec: no storeys, so there is nothing to build")
    for n, storey in enumerate(spec["storeys"], start=1):
        check_keys(storey, {"name", "elevation", "height", *STOREY_ITEMS}, f"storey {n}")
        for group, allowed in STOREY_ITEMS.items():
            for m, item in enumerate(storey.get(group, []), start=1):
                check_keys(item, allowed, f"storey {n}, {group} {m}")


def matrix(x: float, y: float, z: float, angle: float = 0.0) -> np.ndarray:
    m = np.eye(4)
    m[0, 0], m[0, 1], m[1, 0], m[1, 1] = math.cos(angle), -math.sin(angle), math.sin(angle), math.cos(angle)
    m[:3, 3] = (x, y, z)
    return m


class Builder:
    def __init__(self, spec: dict):
        self.spec = spec
        self.model = ifcopenshell.api.project.create_file(version=spec.get("schema", "IFC4"))
        self.project = ifcopenshell.api.root.create_entity(
            self.model, ifc_class="IfcProject", name=spec.get("project", "Project")
        )
        prefix = {"m": None, "mm": "MILLI"}[spec.get("length_unit", "m")]
        units = [
            ifcopenshell.api.unit.add_si_unit(self.model, unit_type="LENGTHUNIT", prefix=prefix),
            ifcopenshell.api.unit.add_si_unit(self.model, unit_type="AREAUNIT"),
            ifcopenshell.api.unit.add_si_unit(self.model, unit_type="VOLUMEUNIT"),
        ]
        ifcopenshell.api.unit.assign_unit(self.model, units=units)
        root = ifcopenshell.api.context.add_context(self.model, context_type="Model")
        self.body = ifcopenshell.api.context.add_context(
            self.model, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=root
        )
        self.types: dict[tuple[str, str], ifcopenshell.entity_instance] = {}

    # -- helpers ---------------------------------------------------------------------
    def entity(self, ifc_class: str, item: dict, storey, at: np.ndarray, representation):
        element = ifcopenshell.api.root.create_entity(self.model, ifc_class=ifc_class, name=item.get("name"))
        if item.get("predefined_type"):
            element.PredefinedType = item["predefined_type"]
        ifcopenshell.api.geometry.assign_representation(
            self.model, product=element, representation=representation
        )
        ifcopenshell.api.geometry.edit_object_placement(self.model, product=element, matrix=at)
        if ifc_class == "IfcSpace":
            ifcopenshell.api.aggregate.assign_object(self.model, products=[element], relating_object=storey)
            if item.get("long_name"):
                element.LongName = item["long_name"]
        else:
            ifcopenshell.api.spatial.assign_container(
                self.model, products=[element], relating_structure=storey
            )
        if item.get("type"):
            type_class = ifc_class + "Type"
            key = (type_class, item["type"])
            if key not in self.types:
                self.types[key] = ifcopenshell.api.root.create_entity(
                    self.model, ifc_class=type_class, name=item["type"]
                )
            ifcopenshell.api.type.assign_type(
                self.model,
                related_objects=[element],
                relating_type=self.types[key],
                should_map_representations=False,
            )
        for pset_name, props in (item.get("psets") or {}).items():
            pset = ifcopenshell.api.pset.add_pset(self.model, product=element, name=pset_name)
            ifcopenshell.api.pset.edit_pset(self.model, pset=pset, properties=props)
        return element

    def box(self, length: float, width: float, height: float, offset: float = 0.0):
        return ifcopenshell.api.geometry.add_wall_representation(
            self.model, context=self.body, length=length, height=height, thickness=width, offset=offset
        )

    def prism(self, outline: list[list[float]], depth: float):
        return ifcopenshell.api.geometry.add_slab_representation(
            self.model, context=self.body, depth=depth, polyline=[tuple(p) for p in outline]
        )

    # -- build -----------------------------------------------------------------------
    def build(self) -> ifcopenshell.file:
        m = self.model
        site = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSite", name=self.spec.get("site", "Site"))
        building = ifcopenshell.api.root.create_entity(
            m, ifc_class="IfcBuilding", name=self.spec.get("building", "Building")
        )
        ifcopenshell.api.aggregate.assign_object(m, products=[site], relating_object=self.project)
        ifcopenshell.api.aggregate.assign_object(m, products=[building], relating_object=site)
        for element in (site, building):
            ifcopenshell.api.geometry.edit_object_placement(m, product=element, matrix=matrix(0, 0, 0))

        for storey_spec in self.spec.get("storeys", []):
            z = float(storey_spec.get("elevation", 0.0))
            height = float(storey_spec.get("height", 3.0))
            storey = ifcopenshell.api.root.create_entity(
                m, ifc_class="IfcBuildingStorey", name=storey_spec["name"]
            )
            storey.Elevation = self._to_model_units(z)  # attribute values are in model units
            ifcopenshell.api.aggregate.assign_object(m, products=[storey], relating_object=building)
            ifcopenshell.api.geometry.edit_object_placement(m, product=storey, matrix=matrix(0, 0, z))

            for wall in storey_spec.get("walls", []):
                (x1, y1), (x2, y2) = wall["start"], wall["end"]
                length = math.hypot(x2 - x1, y2 - y1)
                thickness = float(wall.get("thickness", 0.2))
                rep = self.box(length, thickness, float(wall.get("height", height)), offset=-thickness / 2)
                self.entity("IfcWall", wall, storey, matrix(x1, y1, z, math.atan2(y2 - y1, x2 - x1)), rep)

            for slab in storey_spec.get("slabs", []):
                thickness = float(slab.get("thickness", 0.2))
                slab.setdefault("predefined_type", "FLOOR")
                # the top of the slab sits on the storey elevation, as in most authoring tools
                self.entity(
                    "IfcSlab",
                    slab,
                    storey,
                    matrix(0, 0, z - thickness),
                    self.prism(slab["outline"], thickness),
                )

            for column in storey_spec.get("columns", []):
                w, d = column.get("size", [0.3, 0.3])
                x, y = column["at"]
                rep = self.box(w, d, float(column.get("height", height)))
                self.entity("IfcColumn", column, storey, matrix(x - w / 2, y - d / 2, z), rep)

            for beam in storey_spec.get("beams", []):
                (x1, y1), (x2, y2) = beam["start"], beam["end"]
                w, d = beam.get("size", [0.3, 0.5])
                angle = math.atan2(y2 - y1, x2 - x1)
                top = z + float(beam.get("top", height))  # top of beam relative to storey
                rep = self.box(math.hypot(x2 - x1, y2 - y1), w, d, offset=-w / 2)
                self.entity("IfcBeam", beam, storey, matrix(x1, y1, top - d, angle), rep)

            for space in storey_spec.get("spaces", []):
                rep = self.prism(space["outline"], float(space.get("height", height)))
                self.entity("IfcSpace", space, storey, matrix(0, 0, z), rep)
        return m

    def _to_model_units(self, metres: float) -> float:
        return metres * 1000.0 if self.spec.get("length_unit") == "mm" else metres


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Example: ifc_from_spec.py assets/building-spec.json -o model.ifc. Builds extruded "
        "boxes only: no openings, doors, windows, layered materials or georeferencing. "
        "Exit codes: 0 written, 2 bad input.",
    )
    parser.add_argument("spec", type=Path, help="JSON building specification")
    parser.add_argument("-o", "--output", type=Path, required=True, help="output .ifc path")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        check_spec(spec)
        model = Builder(spec).build()
    except KeyError as exc:
        print(f"error: missing or unsupported value {exc} in the spec", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    model.write(str(args.output))
    counts = {
        c: len(model.by_type(c))
        for c in ("IfcBuildingStorey", "IfcWall", "IfcSlab", "IfcColumn", "IfcBeam", "IfcSpace")
    }
    print(f"wrote {args.output}: " + ", ".join(f"{n} {c}" for c, n in counts.items()), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
