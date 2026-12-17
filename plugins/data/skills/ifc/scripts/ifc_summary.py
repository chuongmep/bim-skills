# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Summarise an IFC model: header, units, spatial structure, element counts and red flags.

Examples::

    uv run scripts/ifc_summary.py model.ifc
    uv run scripts/ifc_summary.py model.ifc --format json > summary.json

Counts are of physical elements (``IfcElement`` without openings, other feature elements and
virtual elements); ports, openings and virtual elements are counted apart, because an MEP
model can hold several ports per element. Storey elevations are in metres.

``flags`` lists export problems found without any rules file: proxies, no quantity sets,
orphan elements (no spatial container), storeys without elements (often reference levels),
tool-named property sets, duplicate GlobalIds, no georeferencing, IFC2X3. Each flag has a
one-line fix. The summary always exits 0 on a readable file: flags are hints, not a check
(use model-health-check in the coordination plugin for a pass/fail check).

Exit codes: 0 summary written, 2 missing or unreadable file.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.element
import ifcopenshell.util.unit

SPATIAL = ("IfcSite", "IfcBuilding", "IfcBuildingStorey", "IfcSpace", "IfcFacility", "IfcFacilityPart")


def _header(model: ifcopenshell.file) -> dict:
    header = model.header
    try:
        name = header.file_name
        return {
            "file_name": name.name,
            "timestamp": name.time_stamp,
            "authoring_tool": name.originating_system,
            "preprocessor": name.preprocessor_version,
            "view_definition": list(header.file_description.description),
        }
    except Exception:  # malformed headers are common; do not fail the summary
        return {}


def _units(model: ifcopenshell.file) -> dict:
    result: dict[str, str] = {}
    for assignment in model.by_type("IfcUnitAssignment"):
        for unit in assignment.Units:
            unit_type = getattr(unit, "UnitType", None)
            if unit_type in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT", "MASSUNIT", "PLANEANGLEUNIT"):
                if unit.is_a("IfcSIUnit"):
                    result[unit_type] = f"{unit.Prefix or ''}{unit.Name}".lower()
                else:
                    result[unit_type] = getattr(unit, "Name", unit.is_a())
    return result


def _spatial_tree(model: ifcopenshell.file, length_scale: float) -> list[dict]:
    def node(element) -> dict:
        contained = ifcopenshell.util.element.get_contained(element)
        children = [
            child
            for child in ifcopenshell.util.element.get_decomposition(element, is_recursive=False)
            if child.is_a("IfcSpatialElement") or child.is_a("IfcSpatialStructureElement")
        ]
        item = {
            "class": element.is_a(),
            "name": element.Name,
            "guid": element.GlobalId,
            "elements": len(contained),
        }
        if element.is_a("IfcBuildingStorey") and element.Elevation is not None:
            item["elevation_m"] = round(float(element.Elevation) * length_scale, 6)
        if children:
            # storeys in height order, not file order (exporters often write Level 2 first)
            children.sort(
                key=lambda c: (getattr(c, "Elevation", None) is None, getattr(c, "Elevation", 0) or 0)
            )
            item["children"] = [node(child) for child in children]
        return item

    return [node(project) for project in model.by_type("IfcProject")]


# Revit writes parameter groups as property set names when no mapping file is used.
TOOL_PSET_NAMES = {
    "Constraints",
    "Construction",
    "Data",
    "Dimensions",
    "Electrical",
    "General",
    "Graphics",
    "Identity Data",
    "Materials and Finishes",
    "Mechanical",
    "Other",
    "Phasing",
    "Plumbing",
    "Structural",
    "Text",
}


def _physical(model: ifcopenshell.file) -> list:
    """IfcElement without openings and other feature elements or virtual elements."""
    return [
        e
        for e in model.by_type("IfcElement")
        if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")
    ]


def _spatial_container(element):
    """Container of the element or of the assembly it is part of (None for an orphan)."""
    node = element
    for _ in range(32):  # guard against cyclic decomposition
        container = ifcopenshell.util.element.get_container(node)
        if container is not None:
            return container
        parent = ifcopenshell.util.element.get_aggregate(node) or ifcopenshell.util.element.get_nest(node)
        if parent is None or parent.is_a("IfcSpatialElement") or parent.is_a("IfcSpatialStructureElement"):
            return parent
        node = parent
    return None


def _storey_of(spatial):
    node = spatial
    for _ in range(32):
        if node is None or node.is_a("IfcBuildingStorey"):
            return node
        node = ifcopenshell.util.element.get_aggregate(node)
    return None


def _count(model: ifcopenshell.file, ifc_class: str) -> int:
    return len(model.by_type(ifc_class)) if _has(model, ifc_class) else 0


def _flags(model, elements, orphans, empty_storeys, pset_names, georeferenced) -> list[dict]:
    flags: list[dict] = []

    def add(flag: str, count: int, message: str, fix: str) -> None:
        flags.append({"flag": flag, "count": count, "message": message, "fix": fix})

    proxies = sum(1 for e in elements if e.is_a("IfcBuildingElementProxy"))
    if proxies:
        add(
            "proxies",
            proxies,
            f"{proxies} IfcBuildingElementProxy element(s)",
            "map the categories to IFC classes in the exporter (ifc references/export-mapping.md)",
        )
    if elements and not model.by_type("IfcElementQuantity"):
        add(
            "no-qto",
            len(elements),
            "no Qto_ quantity sets in the file",
            "re-export with base quantities on (Revit: 'Export base quantities')",
        )
    if orphans:
        add(
            "orphans",
            len(orphans),
            f"{len(orphans)} element(s) without a spatial container",
            "assign them to a storey in the authoring tool, or in Python (ifc references/edit.md)",
        )
    if empty_storeys:
        add(
            "empty-storeys",
            len(empty_storeys),
            "storey(s) without elements: " + ", ".join(sorted(str(n) for n in empty_storeys))[:200],
            "often reference levels exported as storeys; export only building storeys",
        )
    tool_named = sorted(n for n in pset_names if n.removesuffix(" (type)") in TOOL_PSET_NAMES)
    if tool_named:
        add(
            "tool-named-psets",
            len(tool_named),
            "property sets named after Revit parameter groups: " + ", ".join(tool_named[:6]),
            "use a property set mapping file to standard Pset_ or project sets",
        )
    guids = Counter(e.GlobalId for e in model.by_type("IfcRoot"))
    duplicates = sum(1 for n in guids.values() if n > 1)
    if duplicates:
        add(
            "duplicate-guids",
            duplicates,
            f"{duplicates} GlobalId(s) used more than once",
            "fix in the authoring tool; BCF, COBie and clash history depend on unique GlobalIds",
        )
    if model.schema == "IFC2X3":
        add("ifc2x3", 1, "IFC2X3 file", "export IFC4 (Reference View) unless the recipient needs IFC2X3")
    elif not georeferenced:
        add(
            "no-georef",
            1,
            "no IfcMapConversion (not georeferenced)",
            "set the survey point / shared coordinates and export with georeferencing",
        )
    return flags


def summarise(path: Path) -> dict:
    model = ifcopenshell.open(str(path))
    length_scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    elements = _physical(model)
    counts = Counter(e.is_a() for e in elements)
    pset_names = Counter(
        rel.RelatingPropertyDefinition.Name
        for rel in model.by_type("IfcRelDefinesByProperties")
        if rel.RelatingPropertyDefinition.is_a("IfcPropertySet")
    )
    # sets on types (Revit puts Pset_WallCommon there) are not in IfcRelDefinesByProperties
    for type_obj in model.by_type("IfcTypeObject"):
        for pset in type_obj.HasPropertySets or ():
            if pset.is_a("IfcPropertySet"):
                pset_names[f"{pset.Name} (type)"] += 1
    orphans, used_storeys, without_qto = [], set(), 0
    for element in elements:
        container = _spatial_container(element)
        if container is None:
            orphans.append(element)
        else:
            storey = _storey_of(container)
            if storey is not None:
                used_storeys.add(storey.id())
        if not ifcopenshell.util.element.get_psets(element, qtos_only=True):
            without_qto += 1
    empty_storeys = [s.Name for s in model.by_type("IfcBuildingStorey") if s.id() not in used_storeys]
    georeferenced = bool(model.schema != "IFC2X3" and model.by_type("IfcMapConversion"))
    project = (model.by_type("IfcProject") or [None])[0]
    return {
        "file": str(path),
        "size_mb": round(path.stat().st_size / 1_048_576, 2),
        "schema": model.schema,
        "header": _header(model),
        "project": getattr(project, "Name", None),
        "units": _units(model),
        "unit_scale_to_metre": length_scale,
        "georeferenced": georeferenced,
        "spatial_structure": _spatial_tree(model, length_scale),
        "spatial_counts": {cls: len(model.by_type(cls)) for cls in SPATIAL if _has(model, cls)},
        "element_count": len(elements),
        "elements_by_class": dict(counts.most_common()),
        "other_products": {
            "ports": _count(model, "IfcPort"),
            "openings": _count(model, "IfcOpeningElement"),
            "virtual": _count(model, "IfcVirtualElement"),
        },
        "orphans": [{"guid": e.GlobalId, "class": e.is_a(), "name": e.Name} for e in orphans[:50]],
        "orphan_count": len(orphans),
        "elements_without_qto": without_qto,
        "storeys_without_elements": empty_storeys,
        "types": len(model.by_type("IfcTypeObject")),
        "property_sets": dict(pset_names.most_common(25)),
        "proxies": counts.get("IfcBuildingElementProxy", 0),
        "flags": _flags(model, elements, orphans, empty_storeys, pset_names, georeferenced),
    }


def _has(model: ifcopenshell.file, ifc_class: str) -> bool:
    try:
        model.by_type(ifc_class)
        return True
    except RuntimeError:  # class not in this schema
        return False


def _print_tree(nodes: list[dict], indent: int = 0) -> None:
    for item in nodes:
        extra = f" @ {round(item['elevation_m'], 3):g} m" if "elevation_m" in item else ""
        print(f"{'  ' * indent}- {item['class']} '{item['name']}'{extra}: {item['elements']} elements")
        _print_tree(item.get("children", []), indent + 1)


def print_table(summary: dict) -> None:
    print(f"File:      {summary['file']} ({summary['size_mb']} MB)")
    print(f"Schema:    {summary['schema']}")
    print(f"Project:   {summary['project']}")
    tool = summary["header"].get("authoring_tool")
    if tool:
        print(f"Authoring: {tool}")
    units = ", ".join(f"{k.removesuffix('UNIT').lower()} {v}" for k, v in summary["units"].items())
    print(
        f"Units:     {units or 'none assigned'}  (1 model length unit = {summary['unit_scale_to_metre']:g} m)"
    )
    print(f"Georef:    {'yes (IfcMapConversion)' if summary['georeferenced'] else 'no'}")
    print("\nSpatial structure (elevations in m):")
    _print_tree(summary["spatial_structure"], 1)
    other = summary["other_products"]
    print(
        f"\nElements: {summary['element_count']} (types: {summary['types']}; not counted: "
        f"{other['ports']} ports, {other['openings']} openings, {other['virtual']} virtual)"
    )
    for cls, n in summary["elements_by_class"].items():
        print(f"  {cls:<32} {n:>7}")
    print("\nMost used property sets:")
    for name, n in summary["property_sets"].items():
        print(f"  {name:<40} {n:>7}")
    if summary["flags"]:
        print("\nFlags:")
        for flag in summary["flags"]:
            print(f"  [{flag['flag']}] {flag['message']}\n      fix: {flag['fix']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Example: ifc_summary.py model.ifc --format json > summary.json. "
        "Exit codes: 0 summary written, 2 missing or unreadable file.",
    )
    parser.add_argument("ifc", type=Path, help="path to the .ifc file")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    try:
        summary = summarise(args.ifc)
    except Exception as exc:  # IfcOpenShell raises several error types on broken files
        print(f"error: cannot read {args.ifc}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(summary, indent=2, default=str))
    else:
        print_table(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
