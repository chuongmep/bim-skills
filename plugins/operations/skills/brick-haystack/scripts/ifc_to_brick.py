# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Write a Brick Schema model (Turtle) from an IFC model's spaces, equipment and systems.

Creates Site, Building, Floor and Space (or Room) entities with brick:hasPart, equipment
with brick:hasLocation to its space or floor, systems with brick:hasPart to their
equipment, and keeps the link to the IFC model through ref:hasExternalReference
(ref:IFCReference with ref:ifcGlobalID and ref:ifcName).

The IFC-to-Brick class map is conservative; anything not in it becomes brick:Equipment.
Override or extend it with ``--map map.csv`` (columns ``ifc_class,brick_class``, e.g.
``IfcAirTerminal,Air_Diffuser``), and check the class names against the Brick version you
use. Points (sensors' data streams) are not in IFC: add them from the BMS (see SKILL.md).

Examples::

    uv run scripts/ifc_to_brick.py model.ifc building.ttl
    uv run scripts/ifc_to_brick.py model.ifc b.ttl --namespace https://example.org/bldg-a# --map map.csv

Exit codes: 0 written, 1 written but some elements had no location, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

SPATIAL = {"IfcSite": "Site", "IfcBuilding": "Building", "IfcBuildingStorey": "Floor", "IfcSpace": "Space"}
EQUIPMENT = {
    "IfcFan": "Fan",
    "IfcPump": "Pump",
    "IfcChiller": "Chiller",
    "IfcBoiler": "Boiler",
    "IfcDamper": "Damper",
    "IfcValve": "Valve",
    "IfcSensor": "Sensor",
    "IfcFlowMeter": "Meter",
    "IfcCoolingTower": "Cooling_Tower",
    "IfcAirTerminalBox": "Terminal_Unit",
    "IfcLightFixture": "Luminaire",
    "IfcElectricDistributionBoard": "Electrical_Equipment",
    "IfcUnitaryEquipment": "HVAC_Equipment",
    "IfcAirTerminal": "HVAC_Equipment",
    "IfcSpaceHeater": "HVAC_Equipment",
    "IfcFilter": "Filter",
    "IfcHeatExchanger": "Heat_Exchanger",
    "IfcTransportElement": "Equipment",
}
EQUIPMENT_ROOTS = ["IfcDistributionElement", "IfcTransportElement"]
SKIP = ("IfcFlowSegment", "IfcFlowFitting", "IfcDistributionPort")


def literal(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def convert(ifc_path: Path, ns: str, overrides: dict[str, str]) -> tuple[str, dict]:
    import ifcopenshell
    import ifcopenshell.util.element as ue

    model = ifcopenshell.open(str(ifc_path))
    eq_map = {**EQUIPMENT, **overrides}
    lines = [
        "@prefix brick: <https://brickschema.org/schema/Brick#> .",
        "@prefix ref: <https://brickschema.org/schema/Brick/ref#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "",
    ]
    stats = {"spatial": 0, "equipment": 0, "systems": 0, "unlocated": 0}

    def iri(entity) -> str:
        return f"<{ns}{entity.GlobalId}>"

    def entity(e, brick_class: str) -> None:
        name = e.Name or e.GlobalId
        lines.append(f"{iri(e)} a brick:{brick_class} ;")
        lines.append(f"    rdfs:label {literal(name)} ;")
        lines.append("    ref:hasExternalReference [ a ref:IFCReference ;")
        lines.append(f"        ref:ifcGlobalID {literal(e.GlobalId)} ;")
        lines.append(f"        ref:ifcName {literal(name)} ] .")

    for ifc_class, brick_class in SPATIAL.items():
        for e in model.by_type(ifc_class):
            entity(e, overrides.get(ifc_class, brick_class))
            stats["spatial"] += 1
            for child in ue.get_parts(e) or []:
                if child.is_a() in SPATIAL:
                    lines.append(f"{iri(e)} brick:hasPart {iri(child)} .")

    equipment = {e.id(): e for root in EQUIPMENT_ROOTS for e in model.by_type(root)}
    for e in equipment.values():
        if any(e.is_a(s) for s in SKIP):
            continue
        brick_class = eq_map.get(e.is_a()) or next((v for k, v in eq_map.items() if e.is_a(k)), "Equipment")
        entity(e, brick_class)
        stats["equipment"] += 1
        container = ue.get_container(e)
        if container is not None and container.is_a() in SPATIAL:
            lines.append(f"{iri(e)} brick:hasLocation {iri(container)} .")
        else:
            stats["unlocated"] += 1

    for system in model.by_type("IfcSystem"):
        if system.is_a("IfcZone") or system.is_a("IfcStructuralAnalysisModel"):
            continue
        entity(system, overrides.get(system.is_a(), "System"))
        stats["systems"] += 1
        for rel in system.IsGroupedBy or []:
            for member in rel.RelatedObjects:
                if member.id() in equipment and not any(member.is_a(s) for s in SKIP):
                    lines.append(f"{iri(system)} brick:hasPart {iri(member)} .")
    return "\n".join(lines) + "\n", stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("output", type=Path, help="Turtle file to write (.ttl)")
    parser.add_argument("--namespace", default="urn:building:", help="IRI prefix for the building's entities")
    parser.add_argument("--map", type=Path, help="CSV ifc_class,brick_class to extend or override the map")
    args = parser.parse_args(argv)
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    overrides = {}
    try:
        if args.map:
            with args.map.open(encoding="utf-8-sig", newline="") as fh:
                overrides = {r["ifc_class"].strip(): r["brick_class"].strip() for r in csv.DictReader(fh)}
        text, stats = convert(args.ifc, args.namespace, overrides)
    except Exception as exc:  # unreadable IFC or map
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.output.write_text(text, encoding="utf-8")
    print(
        f"{args.output}: {stats['spatial']} spatial, {stats['equipment']} equipment, "
        f"{stats['systems']} system(s); {stats['unlocated']} equipment without a location"
    )
    return 1 if stats["unlocated"] else 0


if __name__ == "__main__":
    sys.exit(main())
