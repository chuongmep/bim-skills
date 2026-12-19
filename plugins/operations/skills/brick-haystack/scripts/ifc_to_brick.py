# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Write a Brick Schema model (Turtle) from an IFC model's spaces, equipment and systems.

Creates site, building, level and space (or room) entities with brick:hasPart, equipment
with brick:hasLocation to its space or level, systems with their equipment, and keeps the
link to the IFC model through ref:hasExternalReference (ref:IFCReference with
ref:ifcGlobalID and ref:ifcName).

Brick 1.4 deprecated brick:Site/Building/Floor/Space/Room in favour of the RealEstateCore
classes rec:Site, rec:Building, rec:Level and rec:Room (IfcSpace is written as rec:Room: the
generic rec:Space fails Brick's equipment-location shape), and wants rec:includes for system
membership. Brick 1.5 (the default; released October 2026) keeps this and makes
brick:Collection a subclass of rec:Collection, so the output is the same as for 1.4; none of
the mapped equipment classes was removed in 1.5. ``--brick-version 1.3`` writes the older
brick: classes and brick:hasPart for platforms that have not moved to 1.4.

IfcSpace with PredefinedType GFA (gross-area boundaries that overlap the rooms) are left
out. Map other space kinds with ``--map`` keys such as ``IfcSpace.EXTERNAL`` or
``IfcSpace.PARKING`` (the PredefinedType, or the ObjectType for USERDEFINED), after checking
that the target class exists in your REC/Brick version.

The IFC-to-Brick class map is conservative. An element is mapped by its own class or, for
IFC2X3 files (where a pump is an IfcFlowMovingDevice), by the class of its type
(IfcPumpType -> Pump). Only mapped elements are written by default; ``--all-distribution``
also writes every other distribution element (outlets, switches, sanitary terminals...)
as brick:Equipment. Override or extend the map with ``--map map.csv`` (columns
``ifc_class,brick_class``, e.g. ``IfcAirTerminal,Air_Diffuser``; type classes such as
``IfcFanType`` work too), and check the class names against the Brick version you use.

brick:Sensor is a Point, not Equipment, and Brick forbids a location on a point: a sensor
is written as a point of its space or level (``<space> brick:hasPoint <sensor>``) and is not
made part of a system; link it to its equipment with brick:isPointOf from the BMS data.
Other points (setpoints, commands, data streams) are not in IFC: add them from the BMS.

Examples::

    uv run scripts/ifc_to_brick.py model.ifc building.ttl
    uv run scripts/ifc_to_brick.py model.ifc b.ttl --namespace https://example.org/bldg-a# --map map.csv

Equipment is located in its containing space, else a space it is referenced to, else its
container (storey), else a referenced storey: the same rule as fm-asset-data and COBie.

Exit codes: 0 written, 1 written but some elements had no location, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

SPATIAL = {
    "1.4": {
        "IfcSite": "rec:Site",
        "IfcBuilding": "rec:Building",
        "IfcBuildingStorey": "rec:Level",
        "IfcSpace": "rec:Room",
    },
    "1.3": {"IfcSite": "Site", "IfcBuilding": "Building", "IfcBuildingStorey": "Floor", "IfcSpace": "Space"},
}
SPATIAL["1.5"] = SPATIAL["1.4"]
VERSIONS = ["1.5", "1.4", "1.3"]
DEFAULT_NAMESPACE = "urn:example:building:"
SPATIAL_CLASSES = tuple(SPATIAL["1.4"])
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
# IFC2X3 has no occurrence classes such as IfcFan: map the type class instead.
TYPE_MAP = {f"{k}Type": v for k, v in EQUIPMENT.items() if k != "IfcTransportElement"}
TYPE_MAP["IfcTransportElementType"] = "Equipment"
POINT_CLASSES = {"Sensor"}  # Brick classes that are Points, not Equipment
EQUIPMENT_ROOTS = ["IfcDistributionElement", "IfcTransportElement"]
SKIP = ("IfcFlowSegment", "IfcFlowFitting", "IfcDistributionPort")


def brick_class_of(e, eq_map: dict[str, str], ue) -> str | None:
    """Brick class from the occurrence class, else from its type class (IFC2X3), else None."""
    if e.is_a() in eq_map:
        return eq_map[e.is_a()]
    etype = ue.get_type(e)
    if etype is not None:
        for k, v in eq_map.items():
            if k.endswith("Type") or k.endswith("Style"):
                if etype.is_a(k):
                    return v
    return next((v for k, v in eq_map.items() if not k.endswith("Type") and e.is_a(k)), None)


def literal(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def curie(value: str, default_prefix: str = "brick") -> str:
    """``Fan`` -> ``brick:Fan``; a value that already has a prefix (``rec:Room``) is kept."""
    return value if ":" in value else f"{default_prefix}:{value}"


def location_of(element):
    """Containing space, else a referenced space, else the container, else a referenced storey.

    Same rule as ``asset_register.location`` (fm-asset-data) and the COBie Space column, so a
    pump contained in a level and referenced to a room is located in the room.
    """
    import ifcopenshell.util.element as ue

    container = ue.get_container(element)
    if container is not None and container.is_a("IfcSpace"):
        return container
    referenced = ue.get_referenced_structures(element)
    space = next((s for s in referenced if s.is_a("IfcSpace")), None)
    if space is not None:
        return space
    if container is not None:
        return container
    return next((s for s in referenced if s.is_a("IfcBuildingStorey")), None)


def convert(
    ifc_path: Path,
    ns: str,
    overrides: dict[str, str],
    all_distribution: bool = False,
    version: str = "1.5",
) -> tuple[str, dict]:
    import ifcopenshell
    import ifcopenshell.util.element as ue

    model = ifcopenshell.open(str(ifc_path))
    eq_map = {**EQUIPMENT, **TYPE_MAP, **overrides}
    lines = [
        "@prefix brick: <https://brickschema.org/schema/Brick#> .",
        "@prefix ref: <https://brickschema.org/schema/Brick/ref#> .",
        "@prefix rec: <https://w3id.org/rec#> .",
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
        "",
    ]
    stats = {
        "spatial": 0,
        "equipment": 0,
        "points": 0,
        "systems": 0,
        "unlocated": 0,
        "skipped": 0,
        "gfa_spaces": 0,
    }

    def iri(entity) -> str:
        return f"<{ns}{entity.GlobalId}>"

    spatial_prefix = "brick" if version == "1.3" else "rec"
    includes = "brick:hasPart" if version == "1.3" else "rec:includes"
    written: set[int] = set()

    def spatial_class(e, cls: str) -> str | None:
        """Class of a spatial element; None for spaces that are not rooms (GFA boundaries)."""
        if e.is_a("IfcSpace"):
            kind = str(getattr(e, "PredefinedType", None) or "")
            if kind == "USERDEFINED":
                kind = getattr(e, "ObjectType", None) or kind
            if f"IfcSpace.{kind}" in overrides:
                return curie(overrides[f"IfcSpace.{kind}"], spatial_prefix)
            if kind == "GFA":
                stats["gfa_spaces"] += 1
                return None
        return curie(overrides.get(e.is_a(), cls), spatial_prefix)

    def entity(e, cls: str) -> None:
        name = e.Name or e.GlobalId
        lines.append(f"{iri(e)} a {cls} ;")
        lines.append(f"    rdfs:label {literal(name)} ;")
        lines.append("    ref:hasExternalReference [ a ref:IFCReference ;")
        lines.append(f"        ref:ifcGlobalID {literal(e.GlobalId)} ;")
        lines.append(f"        ref:ifcName {literal(name)} ] .")

    parts = []
    for ifc_class, cls in SPATIAL[version].items():
        for e in model.by_type(ifc_class):
            target = spatial_class(e, cls)
            if target is None:
                continue
            entity(e, target)
            written.add(e.id())
            stats["spatial"] += 1
            parts += [(e, c) for c in ue.get_parts(e) or [] if c.is_a() in SPATIAL_CLASSES]
    lines += [f"{iri(e)} brick:hasPart {iri(c)} ." for e, c in parts if c.id() in written]

    candidates = {e.id(): e for root in EQUIPMENT_ROOTS for e in model.by_type(root)}
    equipment, points = {}, set()
    for e in candidates.values():
        if any(e.is_a(s) for s in SKIP):
            continue
        brick_class = brick_class_of(e, eq_map, ue)
        if brick_class is None:
            if not all_distribution:
                stats["skipped"] += 1
                continue
            brick_class = "Equipment"
        equipment[e.id()] = e
        entity(e, curie(brick_class))
        is_point = brick_class.split(":")[-1] in POINT_CLASSES
        if is_point:
            points.add(e.id())
            stats["points"] += 1
        else:
            stats["equipment"] += 1
        container = location_of(e)
        if container is not None and container.id() not in written:  # a GFA space: use its storey
            container = ue.get_aggregate(container)
        if container is None or container.is_a() not in SPATIAL_CLASSES or container.id() not in written:
            stats["unlocated"] += 1
        elif is_point:  # points cannot have a location in Brick
            lines.append(f"{iri(container)} brick:hasPoint {iri(e)} .")
        else:
            lines.append(f"{iri(e)} brick:hasLocation {iri(container)} .")

    for system in model.by_type("IfcSystem"):
        if system.is_a("IfcZone") or system.is_a("IfcStructuralAnalysisModel"):
            continue
        entity(system, curie(overrides.get(system.is_a(), "System")))
        stats["systems"] += 1
        for rel in system.IsGroupedBy or []:
            for member in rel.RelatedObjects:
                if member.id() in equipment and member.id() not in points:
                    lines.append(f"{iri(system)} {includes} {iri(member)} .")
    return "\n".join(lines) + "\n", stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("output", type=Path, help="Turtle file to write (.ttl)")
    parser.add_argument(
        "--namespace",
        help=f"IRI prefix for the entities, e.g. https://example.org/bldg-a# (default {DEFAULT_NAMESPACE})",
    )
    parser.add_argument("--map", type=Path, help="CSV ifc_class,brick_class to extend or override the map")
    parser.add_argument(
        "--all-distribution",
        action="store_true",
        help="also write unmapped distribution elements as brick:Equipment",
    )
    parser.add_argument(
        "--brick-version",
        choices=VERSIONS,
        default="1.5",
        help="1.5 (default) and 1.4: rec: location classes and rec:includes; 1.3: brick: classes and hasPart",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    if not args.namespace:
        print(
            f"warning: no --namespace; using {DEFAULT_NAMESPACE}. Give the building a stable IRI "
            "you control (https://.../bldg-a#) before the graph is shared or merged",
            file=sys.stderr,
        )
    namespace = args.namespace or DEFAULT_NAMESPACE
    overrides = {}
    try:
        if args.map:
            with args.map.open(encoding="utf-8-sig", newline="") as fh:
                overrides = {r["ifc_class"].strip(): r["brick_class"].strip() for r in csv.DictReader(fh)}
        text, stats = convert(args.ifc, namespace, overrides, args.all_distribution, args.brick_version)
    except Exception as exc:  # unreadable IFC or map
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        args.output.write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
        return 2
    print(
        f"{args.output}: {stats['spatial']} spatial, {stats['equipment']} equipment, "
        f"{stats['points']} sensor point(s), {stats['systems']} system(s); "
        f"{stats['unlocated']} without a location"
    )
    if stats["gfa_spaces"]:
        print(
            f"note: {stats['gfa_spaces']} GFA space(s) left out (area boundaries, not rooms)", file=sys.stderr
        )
    if stats["skipped"]:
        print(
            f"note: {stats['skipped']} unmapped distribution element(s) left out "
            "(extend --map or use --all-distribution)",
            file=sys.stderr,
        )
    return 1 if stats["unlocated"] else 0


if __name__ == "__main__":
    sys.exit(main())
