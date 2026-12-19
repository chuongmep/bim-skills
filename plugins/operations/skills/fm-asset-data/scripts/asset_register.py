# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Build an asset register from an IFC model and check it against the client's requirements.

One row per maintainable asset: GlobalId, tag, name, class, type, storey, space, systems,
plus every property asked for with ``--require Pset.Property``. Findings:

  missing-value    a required property is empty or absent
  duplicate-tag    the same tag (asset code) on more than one asset
  duplicate-value  the same value of a ``--unique`` property (serial number, barcode) on
                   more than one asset; typically a value set on the type, inherited by
                   every occurrence
  no-location      an asset without a storey or space
  no-tag           an asset without a tag

The tag is the IFC ``Tag`` attribute unless ``--tag Pset.Prop`` names the agreed asset-tag
property. Revit's IFC exporter writes the Revit ElementId into ``Tag`` (unless an ``IfcTag``
parameter overrides it), so a Revit export has a numeric Tag on every element that is not an
asset code: the script warns when most tags are plain integers.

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
    uv run scripts/asset_register.py model.ifc --tag CPset_FM.AssetTag \\
        --unique Pset_ManufacturerOccurrence.SerialNumber --format issues > assets.issues.json

``--format issues`` writes bim-skills/issues@1 JSON (category ``data``, a stable
``data.key`` per finding) for the BCF tool and QA reports.

Exit codes: 0 complete, 1 findings or no asset matched, 2 usage or read error.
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

SOURCE = "operations/fm-asset-data"
SEVERITY = {
    "duplicate-tag": "major",
    "duplicate-value": "major",
    "missing-value": "major",
    "no-tag": "major",
    "no-location": "minor",
}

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


def prop(psets: dict, spec: str):
    pset, name = spec.split(".", 1)
    return psets.get(pset, {}).get(name)


def register(
    path: Path,
    classes: list[str],
    required: list[str],
    tag_prop: str | None = None,
    unique: list[str] | None = None,
) -> dict:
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
        tag = prop(psets, tag_prop) if tag_prop else getattr(element, "Tag", None)
        row = {
            "GlobalId": element.GlobalId,
            "Tag": "" if tag is None else str(tag).strip(),
            "Name": element.Name or "",
            "Class": element.is_a(),
            "Type": (etype.Name if etype else "") or "",
            "Storey": storey,
            "Space": space,
            "Systems": "; ".join(s.Name or "" for s in us.get_element_systems(element)),
        }
        label = f"{row['Class']} {row['Name'] or row['GlobalId']}"
        ids = [row["GlobalId"]]
        for req in dict.fromkeys([*required, *(unique or [])]):
            value = prop(psets, req)
            row[req] = "" if value is None else value
            if req in required and value in (None, ""):
                findings.append({"rule": "missing-value", "asset": label, "detail": req, "guids": ids})
        if not row["Tag"]:
            findings.append({"rule": "no-tag", "asset": label, "detail": "", "guids": ids})
        if not storey and not space:
            findings.append({"rule": "no-location", "asset": label, "detail": "", "guids": ids})
        rows.append(row)
    by_tag = defaultdict(list)
    for r in rows:
        if r["Tag"]:
            by_tag[r["Tag"]].append(r["GlobalId"])
    for tag, guids in by_tag.items():
        if len(guids) > 1:
            findings.append(
                {"rule": "duplicate-tag", "asset": tag, "detail": f"{len(guids)} assets", "guids": guids}
            )
    for spec in unique or []:
        by_value = defaultdict(list)
        for r in rows:
            if r.get(spec) not in (None, ""):
                by_value[str(r[spec])].append(r["GlobalId"])
        for value, guids in by_value.items():
            if len(guids) > 1:
                findings.append(
                    {
                        "rule": "duplicate-value",
                        "asset": value,
                        "detail": f"{spec} on {len(guids)} assets",
                        "guids": guids,
                    }
                )
    fields = ["Tag", "Type", "Location", *dict.fromkeys([*required, *(unique or [])])]
    complete = {}
    for f in fields:
        if f == "Location":
            filled = sum(1 for r in rows if r["Storey"] or r["Space"])
        else:
            filled = sum(1 for r in rows if r.get(f) not in (None, ""))
        complete[f] = round(100.0 * filled / len(rows), 1) if rows else 0.0
    numeric = sum(1 for r in rows if r["Tag"].isdigit())
    proxies = len(model.by_type("IfcBuildingElementProxy"))
    return {
        "file": str(path),
        "assets": rows,
        "completeness": complete,
        "findings": findings,
        "numeric_tags": numeric,
        "proxies": proxies,
    }


def to_issues(result: dict) -> dict:
    """bim-skills/issues@1 with a stable data.key (rule, detail and element GUIDs)."""
    by_guid = {a["GlobalId"]: a for a in result["assets"]}
    issues = []
    for i, f in enumerate(result["findings"], start=1):
        guids = sorted(f["guids"])
        key = hashlib.sha1("|".join([f["rule"], f["detail"], *guids]).encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"FM-{i:04d}",
                "title": f"{f['rule']}: {f['asset']}",
                "description": f"{f['rule']} {f['detail']}".strip(),
                "category": "data",
                "severity": SEVERITY[f["rule"]],
                "status": "open",
                "elements": [
                    {
                        "guid": g,
                        "ifc_class": by_guid[g]["Class"],
                        "name": by_guid[g]["Name"],
                        "model": Path(result["file"]).name,
                    }
                    for g in guids
                ],
                "labels": ["FM"],
                "assigned_to": None,
                "data": {"key": key, "rule": f["rule"], "detail": f["detail"]},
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
    parser.add_argument("--class", dest="classes", action="append", help="asset class (repeatable)")
    parser.add_argument("--require", action="append", default=[], help="required Pset.Property (repeatable)")
    parser.add_argument(
        "--tag", metavar="PSET.PROP", help="read the asset tag from this property, not IFC Tag"
    )
    parser.add_argument(
        "--unique",
        action="append",
        default=[],
        help="Pset.Property whose values must differ per asset (repeatable)",
    )
    parser.add_argument("--csv", type=Path, help="write the register to this CSV")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if any("." not in r for r in [*args.require, *args.unique, *([args.tag] if args.tag else [])]):
        print("error: --require, --unique and --tag take Pset.Property", file=sys.stderr)
        return 2
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    try:
        result = register(args.ifc, args.classes or DEFAULT_CLASSES, args.require, args.tag, args.unique)
    except Exception as exc:  # unreadable IFC, unknown class
        print(f"error: {exc}", file=sys.stderr)
        return 2
    n_assets = len(result["assets"])
    if not n_assets:
        print("warning: no element matched the asset classes: nothing was checked", file=sys.stderr)
    if result["proxies"]:
        print(
            f"note: {result['proxies']} IfcBuildingElementProxy in the model are never assets here; "
            "equipment from unmapped families exports as proxies: fix the IFC class mapping",
            file=sys.stderr,
        )
    if not args.tag and n_assets and result["numeric_tags"] * 2 >= n_assets:
        print(
            f"warning: {result['numeric_tags']} of {n_assets} tags are plain integers: Revit writes the "
            "ElementId into IFC Tag, which is not an asset code. Pass --tag Pset.Prop with the agreed "
            "asset-tag property",
            file=sys.stderr,
        )
    if args.csv:
        extra = list(dict.fromkeys([*args.require, *args.unique]))
        fields = ["GlobalId", "Tag", "Name", "Class", "Type", "Storey", "Space", "Systems", *extra]
        try:
            with args.csv.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields)
                writer.writeheader()
                writer.writerows(result["assets"])
        except OSError as exc:
            print(f"error: cannot write {args.csv}: {exc}", file=sys.stderr)
            return 2
    if args.format == "issues":
        print(json.dumps(to_issues(result), indent=2, ensure_ascii=False))
    elif args.format == "json":
        print(json.dumps(result, indent=2, default=str, ensure_ascii=False))
    else:
        print(f"{result['file']}: {len(result['assets'])} asset(s)")
        print("  complete: " + ", ".join(f"{k} {v:.0f}%" for k, v in result["completeness"].items()))
        counts = Counter(f["rule"] for f in result["findings"])
        for rule, n in counts.items():
            print(f"  [{rule}] {n}")
        for f in result["findings"][:20]:
            print(f"    {f['rule']}: {f['asset']} {f['detail']}")
        if len(result["findings"]) > 20:
            print(f"    ... and {len(result['findings']) - 20} more (use --format json or issues)")
    return 1 if result["findings"] or not n_assets else 0


if __name__ == "__main__":
    sys.exit(main())
