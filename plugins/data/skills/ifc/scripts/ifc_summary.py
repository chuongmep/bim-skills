# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Summarise an IFC model: header, units, spatial structure and element counts.

Examples::

    uv run scripts/ifc_summary.py model.ifc
    uv run scripts/ifc_summary.py model.ifc --format json > summary.json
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
            if unit_type in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT", "PLANEANGLEUNIT"):
                if unit.is_a("IfcSIUnit"):
                    result[unit_type] = f"{unit.Prefix or ''}{unit.Name}".lower()
                else:
                    result[unit_type] = getattr(unit, "Name", unit.is_a())
    return result


def _spatial_tree(model: ifcopenshell.file) -> list[dict]:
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
            item["elevation"] = element.Elevation
        if children:
            # storeys in height order, not file order (exporters often write Level 2 first)
            children.sort(
                key=lambda c: (getattr(c, "Elevation", None) is None, getattr(c, "Elevation", 0) or 0)
            )
            item["children"] = [node(child) for child in children]
        return item

    return [node(project) for project in model.by_type("IfcProject")]


def summarise(path: Path) -> dict:
    model = ifcopenshell.open(str(path))
    products = [
        p
        for p in model.by_type("IfcProduct")
        if not p.is_a("IfcSpatialElement")
        and not p.is_a("IfcSpatialStructureElement")
        and not p.is_a("IfcOpeningElement")
        and not p.is_a("IfcAnnotation")
        and not p.is_a("IfcGrid")
    ]
    counts = Counter(p.is_a() for p in products)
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
    project = (model.by_type("IfcProject") or [None])[0]
    return {
        "file": str(path),
        "size_mb": round(path.stat().st_size / 1_048_576, 2),
        "schema": model.schema,
        "header": _header(model),
        "project": getattr(project, "Name", None),
        "units": _units(model),
        "unit_scale_to_metre": ifcopenshell.util.unit.calculate_unit_scale(model),
        "georeferenced": bool(model.schema != "IFC2X3" and model.by_type("IfcMapConversion")),
        "spatial_structure": _spatial_tree(model),
        "spatial_counts": {cls: len(model.by_type(cls)) for cls in SPATIAL if _has(model, cls)},
        "element_count": len(products),
        "elements_by_class": dict(counts.most_common()),
        "types": len(model.by_type("IfcTypeObject")),
        "property_sets": dict(pset_names.most_common(25)),
        "proxies": counts.get("IfcBuildingElementProxy", 0),
    }


def _has(model: ifcopenshell.file, ifc_class: str) -> bool:
    try:
        model.by_type(ifc_class)
        return True
    except RuntimeError:  # class not in this schema
        return False


def _print_tree(nodes: list[dict], indent: int = 0) -> None:
    for item in nodes:
        extra = f" @ {item['elevation']}" if "elevation" in item else ""
        print(f"{'  ' * indent}- {item['class']} '{item['name']}'{extra}: {item['elements']} elements")
        _print_tree(item.get("children", []), indent + 1)


def print_table(summary: dict) -> None:
    print(f"File:      {summary['file']} ({summary['size_mb']} MB)")
    print(f"Schema:    {summary['schema']}")
    print(f"Project:   {summary['project']}")
    tool = summary["header"].get("authoring_tool")
    if tool:
        print(f"Authoring: {tool}")
    print(f"Units:     {summary['units']}  (1 model unit = {summary['unit_scale_to_metre']} m)")
    print(f"Georef:    {'yes (IfcMapConversion)' if summary['georeferenced'] else 'no'}")
    print("\nSpatial structure:")
    _print_tree(summary["spatial_structure"], 1)
    print(f"\nElements: {summary['element_count']} (types: {summary['types']})")
    for cls, n in summary["elements_by_class"].items():
        print(f"  {cls:<32} {n:>7}")
    if summary["proxies"]:
        print(f"\nWarning: {summary['proxies']} IfcBuildingElementProxy elements - check export mapping.")
    print("\nMost used property sets:")
    for name, n in summary["property_sets"].items():
        print(f"  {name:<40} {n:>7}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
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
