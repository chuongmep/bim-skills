# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Build an asset register from an IFC model and check it against the client's requirements.

One row per maintainable asset: GlobalId, tag, name, class, type, storey, space, systems,
plus every property asked for with ``--require Pset.Property``. Findings:

  missing-value   a required property is empty or absent
  duplicate-tag   the same tag (asset code) on more than one asset
  no-location     an asset without a storey or space
  no-tag          an asset without a tag

Location: the containing space or storey, else a space or storey that references the
element (IfcRelReferencedInSpatialStructure). The output also gives the percentage
complete per field (tag, location, type and each ``--require`` property).

The default asset classes are the maintainable assets defined in this skill's SKILL.md
(IfcEnergyConversionDevice, IfcFlowController, IfcFlowMovingDevice, IfcFlowStorageDevice,
IfcFlowTerminal, IfcFlowTreatmentDevice, IfcDistributionControlElement, IfcTransportElement).
Segments, fittings and ports (IfcFlowSegment, IfcFlowFitting, IfcDistributionPort) are
always left out. Use ``--class`` to set your own list from the client's AIR.

Examples::

    uv run scripts/asset_register.py model.ifc --csv assets.csv
    uv run scripts/asset_register.py model.ifc --require Pset_ManufacturerTypeInformation.Manufacturer \\
        --require Pset_ManufacturerOccurrence.SerialNumber --format json

Exit codes: 0 complete, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

DEFAULT_CLASSES = [
    "IfcEnergyConversionDevice",
    "IfcFlowController",
    "IfcFlowMovingDevice",
    "IfcFlowStorageDevice",
    "IfcFlowTerminal",
    "IfcFlowTreatmentDevice",
    "IfcDistributionControlElement",
    "IfcTransportElement",
]
# Never assets, even under a broad --class such as IfcDistributionElement.
EXCLUDED_CLASSES = ("IfcFlowSegment", "IfcFlowFitting", "IfcDistributionPort")


def location(element) -> tuple[str, str]:
    import ifcopenshell.util.element as ue

    container = ue.get_container(element)
    if container is None or not container.is_a("IfcSpace"):
        # equipment referenced to a room (IfcRelReferencedInSpatialStructure) keeps its storey container
        referenced = ue.get_referenced_structures(element)
        ref_space = next((s for s in referenced if s.is_a("IfcSpace")), None)
        if ref_space is not None:
            container = ref_space
        elif container is None:
            container = next((s for s in referenced if s.is_a("IfcBuildingStorey")), None)
    space = ""
    if container is not None and container.is_a("IfcSpace"):
        space = container.Name or container.LongName or ""
        parent = ue.get_aggregate(container)
        while parent is not None and not parent.is_a("IfcBuildingStorey"):
            parent = ue.get_aggregate(parent)
        container = parent
    storey = container.Name if container is not None and container.is_a("IfcBuildingStorey") else ""
    return storey or "", space


def register(path: Path, classes: list[str], required: list[str]) -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue
    import ifcopenshell.util.system as us

    model = ifcopenshell.open(str(path))
    assets = {
        e.id(): e for c in classes for e in model.by_type(c) if not any(e.is_a(x) for x in EXCLUDED_CLASSES)
    }
    rows, findings = [], []
    for element in sorted(assets.values(), key=lambda e: (e.is_a(), e.Name or "")):
        etype = ue.get_type(element)
        storey, space = location(element)
        psets = ue.get_psets(element)  # occurrence values override type values
        row = {
            "GlobalId": element.GlobalId,
            "Tag": getattr(element, "Tag", None) or "",
            "Name": element.Name or "",
            "Class": element.is_a(),
            "Type": (etype.Name if etype else "") or "",
            "Storey": storey,
            "Space": space,
            "Systems": "; ".join(s.Name or "" for s in us.get_element_systems(element)),
        }
        label = f"{row['Class']} {row['Name'] or row['GlobalId']}"
        for req in required:
            pset, prop = req.split(".", 1)
            value = psets.get(pset, {}).get(prop)
            row[req] = "" if value is None else value
            if value in (None, ""):
                findings.append({"rule": "missing-value", "asset": label, "detail": req})
        if not row["Tag"]:
            findings.append({"rule": "no-tag", "asset": label, "detail": ""})
        if not storey and not space:
            findings.append({"rule": "no-location", "asset": label, "detail": ""})
        rows.append(row)
    for tag, n in Counter(r["Tag"] for r in rows if r["Tag"]).items():
        if n > 1:
            findings.append({"rule": "duplicate-tag", "asset": tag, "detail": f"{n} assets"})
    fields = ["Tag", "Type", "Location", *required]
    complete = {}
    for f in fields:
        if f == "Location":
            filled = sum(1 for r in rows if r["Storey"] or r["Space"])
        else:
            filled = sum(1 for r in rows if r.get(f) not in (None, ""))
        complete[f] = round(100.0 * filled / len(rows), 1) if rows else 0.0
    return {"file": str(path), "assets": rows, "completeness": complete, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("--class", dest="classes", action="append", help="asset class (repeatable)")
    parser.add_argument("--require", action="append", default=[], help="required Pset.Property (repeatable)")
    parser.add_argument("--csv", type=Path, help="write the register to this CSV")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if any("." not in r for r in args.require):
        print("error: --require takes Pset.Property", file=sys.stderr)
        return 2
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    try:
        result = register(args.ifc, args.classes or DEFAULT_CLASSES, args.require)
    except Exception as exc:  # unreadable IFC, unknown class
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not result["assets"]:
        print("warning: no element matched the asset classes", file=sys.stderr)
    if args.csv:
        fields = ["GlobalId", "Tag", "Name", "Class", "Type", "Storey", "Space", "Systems", *args.require]
        with args.csv.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(result["assets"])
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"{result['file']}: {len(result['assets'])} asset(s)")
        print("  complete: " + ", ".join(f"{k} {v:.0f}%" for k, v in result["completeness"].items()))
        counts = Counter(f["rule"] for f in result["findings"])
        for rule, n in counts.items():
            print(f"  [{rule}] {n}")
        for f in result["findings"][:20]:
            print(f"    {f['rule']}: {f['asset']} {f['detail']}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
