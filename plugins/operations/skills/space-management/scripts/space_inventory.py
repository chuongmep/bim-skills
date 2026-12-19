# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""List the spaces (IfcSpace) of an IFC model with their areas in m2, check them and total them.

One row per space: GlobalId, number (Name), name (LongName), storey, zones (IfcZone),
classification, department (optional property) and area. Areas come from a quantity set
(NetFloorArea, else GrossFloorArea; Qto_SpaceBaseQuantities first, then any other
IfcElementQuantity such as the IFC2X3 ``BaseQuantities``) or from ``--area Pset.Prop``,
converted to m2 with the quantity's own unit or the file's AREAUNIT (an SI prefix applies to
the metre, so MILLI is mm2; conversion-based units such as square feet are followed). With
no AREAUNIT declared, the IFC SI default (square metre) is assumed, never the squared
length scale.

Findings:

  duplicate-number   the same space number on more than one space
  no-number          a space without a number (Name)
  missing-area       no area quantity or property
  zero-area          an area of 0 (typically a room that is not enclosed)
  no-storey          a space not aggregated under a building storey
  no-classification  a space without a classification reference

Every row says where its area came from (``AreaBasis``: ``net``, ``gross`` or the property
name). By default a space without NetFloorArea falls back to GrossFloorArea; when the
bases are mixed the script warns, because a total of net and gross areas means nothing.
``--basis net`` or ``--basis gross`` takes only that quantity (the others are missing-area).

Two kinds of space are listed but left out of every total, because their area is already in
it: gross-area boundaries (PredefinedType GFA) and a space inside another counted space that has
an area. The ``Counted`` column says ``yes``, ``no: GFA`` or ``no: inside <number>``. A zone
total leaves out an inner space only when the outer one is in the same zone.

Totals are given per storey, classification, zone and department. A space in several zones
(fire, HVAC, security) counts in each, so zone totals never add up to the total area.
``--format issues`` writes bim-skills/issues@1 (category ``data``, stable ``data.key``).

Examples::

    uv run scripts/space_inventory.py model.ifc
    uv run scripts/space_inventory.py model.ifc --csv spaces.csv --department Pset_SpaceCommon.Department
    uv run scripts/space_inventory.py model.ifc --format json --ignore no-classification

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "operations/space-management"
SEVERITY = {
    "duplicate-number": "major",
    "no-number": "major",
    "missing-area": "major",
    "zero-area": "major",
    "no-storey": "minor",
    "no-classification": "minor",
}
BASES = {"any": ("NetFloorArea", "GrossFloorArea"), "net": ("NetFloorArea",), "gross": ("GrossFloorArea",)}

RULES = ["duplicate-number", "no-number", "missing-area", "zero-area", "no-storey", "no-classification"]
AREA_QTOS = ("NetFloorArea", "GrossFloorArea")


def unit_to_si(unit) -> float:
    """Factor from a named unit to SI (m, m2, m3, kg); copied from qto_from_ifc.py.

    A prefix on SQUARE_METRE / CUBIC_METRE is squared / cubed (MILLI SQUARE_METRE = mm2) and
    conversion-based units (square foot) are followed to their SI unit.
    """
    import ifcopenshell.util.unit as uu

    scale = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        factor = unit.ConversionFactor
        scale *= factor.ValueComponent.wrappedValue
        unit = factor.UnitComponent
    if unit is not None and unit.is_a("IfcSIUnit"):
        power = {"SQUARE_METRE": 2, "CUBIC_METRE": 3}.get(unit.Name, 1)
        scale *= uu.get_prefix_multiplier(unit.Prefix) ** power
        if unit.Name == "GRAM":
            scale /= 1000.0
    return scale


def area_scale(model) -> float:
    """Factor from the project AREAUNIT to m2.

    An SI prefix applies to the metre, so MILLI = mm2. When no AREAUNIT is declared,
    IFC's SI default is the square metre: use 1.0, never the squared length scale.
    """
    project = (model.by_type("IfcProject") or [None])[0]
    context = getattr(project, "UnitsInContext", None)
    unit = next(
        (u for u in (context.Units if context else []) if getattr(u, "UnitType", None) == "AREAUNIT"), None
    )
    if unit is None:
        return 1.0
    return unit_to_si(unit)


def space_area(
    space, model, default_scale: float, area_prop: str | None, basis: str = "any"
) -> tuple[float | None, str]:
    """(area in m2, basis) from ``area_prop`` (Pset.Prop) or a quantity set; (None, "") if absent."""
    import ifcopenshell.util.element as ue

    if area_prop:
        pset, prop = area_prop.split(".", 1)
        value = ue.get_psets(space).get(pset, {}).get(prop)
        try:
            return (None, "") if value in (None, "") else (float(value) * default_scale, area_prop)
        except (TypeError, ValueError):
            return None, ""
    qtos = [
        rel.RelatingPropertyDefinition
        for rel in getattr(space, "IsDefinedBy", []) or []
        if rel.is_a("IfcRelDefinesByProperties")
        and getattr(rel, "RelatingPropertyDefinition", None) is not None
        and rel.RelatingPropertyDefinition.is_a("IfcElementQuantity")
    ]
    qtos.sort(
        key=lambda q: (
            q.Name != "Qto_SpaceBaseQuantities",
            not (q.Name or "").startswith("Qto_"),
            q.Name or "",
        )
    )
    for name in BASES[basis]:
        for qto in qtos:
            for q in qto.Quantities or []:
                if q.is_a("IfcQuantityArea") and q.Name == name:
                    scale = unit_to_si(q.Unit) if q.Unit else default_scale
                    return float(q.AreaValue) * scale, "net" if name == "NetFloorArea" else "gross"
    return None, ""


def storey_of(space):
    import ifcopenshell.util.element as ue

    parent = ue.get_aggregate(space)
    while parent is not None and not parent.is_a("IfcBuildingStorey"):
        parent = ue.get_aggregate(parent)
    return parent


def is_gfa(space) -> bool:
    """Gross-area boundary: PredefinedType GFA on the space or its type, or a user-defined "GFA"."""
    import ifcopenshell.util.element as ue

    return str(ue.get_predefined_type(space) or "").strip().upper() == "GFA"


def outer_spaces(space) -> list[str]:
    """GlobalIds of the spaces that aggregate this one, innermost first."""
    import ifcopenshell.util.element as ue

    out, parent = [], ue.get_aggregate(space)
    while parent is not None and parent.is_a("IfcSpace"):
        out.append(parent.GlobalId)
        parent = ue.get_aggregate(parent)
    return out


def classification(space) -> str:
    import ifcopenshell.util.classification as uc
    import ifcopenshell.util.element as ue

    refs = uc.get_references(space)
    if not refs:
        # Spaces are often classified on their IfcSpaceType, not on the occurrence.
        space_type = ue.get_type(space)
        refs = uc.get_references(space_type) if space_type else []
    for ref in refs:
        code = getattr(ref, "Identification", None) or getattr(ref, "ItemReference", None)
        if code:
            return code
    return ""


def inventory(path: Path, department: str | None, area_prop: str | None, basis: str = "any") -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue

    model = ifcopenshell.open(str(path))
    scale = area_scale(model)
    zones = defaultdict(list)
    for zone in model.by_type("IfcZone"):
        for rel in zone.IsGroupedBy or []:
            for obj in rel.RelatedObjects:
                if obj.is_a("IfcSpace"):
                    zones[obj.id()].append(zone.Name or zone.GlobalId)
    rows, findings = [], []
    outer: dict[str, list[str]] = {}
    for space in model.by_type("IfcSpace"):
        storey = storey_of(space)
        area, area_basis = space_area(space, model, scale, area_prop, basis)
        unread = ""
        if area is None and area_prop:
            pset, prop = area_prop.split(".", 1)
            raw = ue.get_psets(space).get(pset, {}).get(prop)
            unread = "" if raw in (None, "") else f"{area_prop} = {raw!r} is not a number"
        dept = ""
        if department:
            pset, prop = department.split(".", 1)
            dept = str(ue.get_psets(space).get(pset, {}).get(prop) or "")
        row = {
            "GlobalId": space.GlobalId,
            "Number": space.Name or "",
            "Name": space.LongName or "",
            "Storey": (storey.Name or "") if storey is not None else "",
            "Zones": "; ".join(zones.get(space.id(), [])),
            "Classification": classification(space),
            "Department": dept,
            "Area_m2": None if area is None else round(area, 3),
            "AreaBasis": area_basis,
            "Counted": "no: GFA" if is_gfa(space) else "yes",
        }
        outer[space.GlobalId] = outer_spaces(space)
        label = row["Number"] or row["GlobalId"]
        ids = [space.GlobalId]
        if not row["Number"]:
            findings.append({"rule": "no-number", "space": label, "detail": row["Name"], "guids": ids})
        if area is None:
            findings.append({"rule": "missing-area", "space": label, "detail": unread, "guids": ids})
        elif area <= 0:
            findings.append({"rule": "zero-area", "space": label, "detail": "", "guids": ids})
        if storey is None:
            findings.append({"rule": "no-storey", "space": label, "detail": "", "guids": ids})
        if not row["Classification"]:
            findings.append({"rule": "no-classification", "space": label, "detail": "", "guids": ids})
        rows.append(row)
    by_number = defaultdict(list)
    for r in rows:
        if r["Number"]:
            by_number[r["Number"]].append(r["GlobalId"])
    for number, guids in by_number.items():
        if len(guids) > 1:
            findings.append(
                {
                    "rule": "duplicate-number",
                    "space": number,
                    "detail": f"{len(guids)} spaces",
                    "guids": guids,
                }
            )

    by_guid = {r["GlobalId"]: r for r in rows}

    def enclosing(r: dict, zone: str | None = None) -> dict | None:
        """The space around ``r`` whose area already contains it (in ``zone`` if given)."""
        around = (by_guid[g] for g in outer[r["GlobalId"]])
        return next(
            (
                o
                for o in around
                if o["Area_m2"]
                and o["Counted"] != "no: GFA"
                and (zone is None or zone in o["Zones"].split("; "))
            ),
            None,
        )

    for r in rows:
        around = enclosing(r) if r["Counted"] == "yes" else None
        if around is not None:
            r["Counted"] = f"no: inside {around['Number'] or around['GlobalId']}"
    counted = [r for r in rows if r["Counted"] == "yes"]

    def totals(key: str) -> dict[str, float]:
        out: dict[str, float] = defaultdict(float)
        for r in rows if key == "Zones" else counted:
            if key != "Zones":
                out[r[key] or "(none)"] += r["Area_m2"] or 0.0
                continue
            for k in r[key].split("; "):
                if k and r["Counted"] != "no: GFA" and enclosing(r, k) is None:
                    out[k] += r["Area_m2"] or 0.0
                elif not k and r["Counted"] == "yes":
                    out["(none)"] += r["Area_m2"] or 0.0
        return {k: round(v, 3) for k, v in sorted(out.items()) if v or k != "(none)"}

    return {
        "file": str(path),
        "spaces": sorted(rows, key=lambda r: (r["Storey"], r["Number"])),
        "total_area_m2": round(sum(r["Area_m2"] or 0.0 for r in counted), 3),
        "not_counted": {
            "GFA": sum(1 for r in rows if r["Counted"] == "no: GFA"),
            "nested": sum(1 for r in rows if r["Counted"].startswith("no: inside")),
        },
        "by_storey": totals("Storey"),
        "by_classification": totals("Classification"),
        "by_zone": totals("Zones"),
        "by_department": totals("Department") if department else {},
        "area_bases": dict(Counter(r["AreaBasis"] for r in counted if r["AreaBasis"])),
        "findings": findings,
    }


def to_issues(result: dict) -> dict:
    """bim-skills/issues@1 with a stable data.key (rule and space GUIDs)."""
    names = {r["GlobalId"]: r["Number"] for r in result["spaces"]}
    issues = []
    for i, f in enumerate(result["findings"], start=1):
        guids = sorted(f["guids"])
        key = hashlib.sha1("|".join([f["rule"], *guids]).encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"SP-{i:04d}",
                "title": f"{f['rule']}: {f['space']}",
                "description": f"{f['rule']} {f['detail']}".strip(),
                "category": "data",
                "severity": SEVERITY[f["rule"]],
                "status": "open",
                "elements": [
                    {
                        "guid": g,
                        "ifc_class": "IfcSpace",
                        "name": names.get(g, ""),
                        "model": Path(result["file"]).name,
                    }
                    for g in guids
                ],
                "labels": ["FM", "space"],
                "assigned_to": None,
                "data": {"key": key, "rule": f["rule"]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [Path(result["file"]).name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("--department", metavar="PSET.PROP", help="property that holds the department")
    parser.add_argument("--area", metavar="PSET.PROP", help="take the area from this property (model units)")
    parser.add_argument(
        "--basis",
        choices=list(BASES),
        default="any",
        help="any: NetFloorArea, else GrossFloorArea (default); net or gross: only that quantity",
    )
    parser.add_argument("--ignore", action="append", default=[], choices=RULES, help="rule to skip")
    parser.add_argument("--csv", type=Path, help="write one row per space to this CSV")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for opt in (args.department, args.area):
        if opt and "." not in opt:
            print("error: --department and --area take Pset.Property", file=sys.stderr)
            return 2
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    try:
        result = inventory(args.ifc, args.department, args.area, args.basis)
    except Exception as exc:  # unreadable IFC
        print(f"error: cannot read {args.ifc}: {exc}", file=sys.stderr)
        return 2
    result["findings"] = [f for f in result["findings"] if f["rule"] not in args.ignore]
    if not result["spaces"]:
        print("warning: the model has no IfcSpace: nothing was checked", file=sys.stderr)
    if len(result["area_bases"]) > 1:
        mix = ", ".join(f"{k} {v}" for k, v in sorted(result["area_bases"].items()))
        print(
            f"warning: areas mix bases ({mix}): the total adds net and gross areas; "
            "use --basis net or --basis gross, or fix the quantities",
            file=sys.stderr,
        )
    if args.csv:
        fields = list(result["spaces"][0]) if result["spaces"] else ["GlobalId"]
        try:
            with args.csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields)
                writer.writeheader()
                writer.writerows(result["spaces"])
        except OSError as exc:
            print(f"error: cannot write {args.csv}: {exc}", file=sys.stderr)
            return 2
    if args.format == "issues":
        print(json.dumps(to_issues(result), indent=2, ensure_ascii=False))
    elif args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{result['file']}: {len(result['spaces'])} space(s), {result['total_area_m2']:.2f} m2")
        left_out = result["not_counted"]
        if any(left_out.values()):
            print(f"  not in the totals: {left_out['GFA']} GFA, {left_out['nested']} inside another space")
        for title in ("by_storey", "by_classification", "by_zone", "by_department"):
            if result[title]:
                print(f"  {title.replace('_', ' ')}:")
                for k, v in result[title].items():
                    print(f"    {k}: {v:.2f} m2")
        for rule, n in Counter(f["rule"] for f in result["findings"]).items():
            print(f"  [{rule}] {n}")
        for f in result["findings"][:20]:
            print(f"    {f['rule']}: {f['space']} {f['detail']}")
        if len(result["findings"]) > 20:
            print(f"    ... and {len(result['findings']) - 20} more (use --format json or issues)")
    return 1 if result["findings"] or not result["spaces"] else 0


if __name__ == "__main__":
    sys.exit(main())
