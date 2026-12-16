# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Run a model health check on an IFC file.

Checks (see references/check-catalogue.md for the rationale of each):

  H01 units          a length unit is assigned to the project
  H02 georeference   IfcMapConversion (IFC4+) or IfcSite latitude/longitude present
  H03 guid-unique    no two rooted entities share a GlobalId
  H04 contained      every physical element sits in the spatial structure
  H05 duplicates     no two elements of the same class occupy the same bounding box
  H06 geometry       every physical element has a representation
  H07 typed          every physical element has a type object
  H08 proxies        IfcBuildingElementProxy is not used
  H09 named          every physical element has a Name
  H10 empty-storeys  every storey contains something

Usage::

    uv run scripts/model_health.py model.ifc                      # table on stdout
    uv run scripts/model_health.py model.ifc --format json -o health.json
    uv run scripts/model_health.py model.ifc --format issues -o health-issues.json
    uv run scripts/model_health.py model.ifc --no-geometry        # skip H05 (fast)

Exit codes: 0 no findings (info only), 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.util.element as uel

SOURCE = "coordination/model-health-check"
SEVERITY_ORDER = ["critical", "major", "minor", "info"]

CHECKS: dict[str, dict[str, str]] = {
    "H01": {"key": "units", "title": "Project units assigned", "severity": "critical"},
    "H02": {"key": "georeference", "title": "Georeferencing present", "severity": "minor"},
    "H03": {"key": "guid-unique", "title": "GlobalIds are unique", "severity": "critical"},
    "H04": {"key": "contained", "title": "Elements contained in a storey/space", "severity": "major"},
    "H05": {"key": "duplicates", "title": "No duplicate elements", "severity": "major"},
    "H06": {"key": "geometry", "title": "Elements have geometry", "severity": "minor"},
    "H07": {"key": "typed", "title": "Elements have a type", "severity": "minor"},
    "H08": {"key": "proxies", "title": "No IfcBuildingElementProxy", "severity": "minor"},
    "H09": {"key": "named", "title": "Elements have a Name", "severity": "minor"},
    "H10": {"key": "empty-storeys", "title": "Storeys are not empty", "severity": "info"},
}


def physical_elements(model: ifcopenshell.file) -> list[ifcopenshell.entity_instance]:
    """IfcElement instances that represent physical things (no openings or other features)."""
    return [e for e in model.by_type("IfcElement") if not e.is_a("IfcFeatureElement")]


def element_ref(e: ifcopenshell.entity_instance, model_name: str) -> dict[str, Any]:
    return {
        "guid": getattr(e, "GlobalId", None),
        "ifc_class": e.is_a(),
        "name": getattr(e, "Name", None),
        "model": model_name,
        "step_id": e.id(),
    }


def is_contained(e: ifcopenshell.entity_instance) -> bool:
    """True if the element, or the assembly/host it belongs to, is in the spatial structure."""
    seen = set()
    current = e
    while current is not None and current.id() not in seen:
        seen.add(current.id())
        if uel.get_container(current) is not None:
            return True
        # Parts of an aggregate (e.g. stair flights) and nested elements inherit containment.
        parent = uel.get_aggregate(current) or uel.get_nest(current)
        if parent is None:
            # Doors and windows fill an opening that voids a contained wall.
            for rel in getattr(current, "FillsVoids", None) or []:
                opening = rel.RelatingOpeningElement
                for void in getattr(opening, "VoidsElements", None) or []:
                    parent = void.RelatingBuildingElement
        current = parent
    return False


def is_container_only(e: ifcopenshell.entity_instance) -> bool:
    """True for an aggregate whose parts carry the geometry (assembly, curtain wall, stair)."""
    parts = uel.get_parts(e) if hasattr(uel, "get_parts") else []
    return bool(parts) and any(getattr(p, "Representation", None) for p in parts)


def duplicate_groups(elements, boxes: dict, tolerance: float) -> list[list]:
    """Same-class elements whose bounding boxes match within ``tolerance`` on every coordinate.

    Compares distances (sorted sweep on min x), so two boxes 1 mm apart are matched even
    when they fall on both sides of a rounding boundary.
    """
    items = sorted(((boxes[e.id()], e) for e in elements if e.id() in boxes), key=lambda t: t[0][0][0])
    parent = {e.id(): e.id() for _, e in items}

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for n, (box_a, a) in enumerate(items):
        for box_b, b in items[n + 1 :]:
            if box_b[0][0] - box_a[0][0] > tolerance:
                break
            if a.is_a() != b.is_a():
                continue
            if all(
                abs(p - q) <= tolerance for p, q in zip(box_a[0] + box_a[1], box_b[0] + box_b[1], strict=True)
            ):
                parent[root(a.id())] = root(b.id())
    groups: dict[int, list] = defaultdict(list)
    for _, e in items:
        groups[root(e.id())].append(e)
    return [g for g in groups.values() if len(g) > 1]


def bounding_boxes(model: ifcopenshell.file, elements: list[ifcopenshell.entity_instance]):
    """Return {step_id: (min_xyz, max_xyz)} in world coordinates (metres)."""
    import ifcopenshell.geom

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    boxes: dict[int, tuple[tuple[float, ...], tuple[float, ...]]] = {}
    if not elements:
        return boxes
    iterator = ifcopenshell.geom.iterator(
        settings, model, max(1, multiprocessing.cpu_count() - 1), include=elements
    )
    if not iterator.initialize():
        return boxes
    while True:
        shape = iterator.get()
        verts = shape.geometry.verts
        if verts:
            xs, ys, zs = verts[0::3], verts[1::3], verts[2::3]
            boxes[shape.id] = ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))
        if not iterator.next():
            break
    return boxes


def run_checks(path: Path, use_geometry: bool = True, tolerance: float = 0.01) -> dict[str, Any]:
    model = ifcopenshell.open(str(path))
    name = path.name
    elements = physical_elements(model)
    findings: dict[str, list[dict[str, Any]]] = defaultdict(list)
    notes: dict[str, str] = {}

    # H01 units
    assignments = model.by_type("IfcUnitAssignment")
    length_units = [u for a in assignments for u in a.Units if getattr(u, "UnitType", None) == "LENGTHUNIT"]
    if not length_units:
        findings["H01"].append({"title": "No length unit assigned to the project", "elements": []})

    # H02 georeference: map conversion to a projected CRS passes; lat/long only is
    # approximate (Revit always writes the project location); 0,0 or nothing fails.
    has_map = model.schema != "IFC2X3" and any(
        m.TargetCRS is not None and m.TargetCRS.is_a("IfcProjectedCRS")
        for m in model.by_type("IfcMapConversion")
    )
    sites = model.by_type("IfcSite")
    latlong = [(s.RefLatitude, s.RefLongitude) for s in sites if s.RefLatitude and s.RefLongitude]
    if not has_map:
        if latlong and any(any(lat) or any(lon) for lat, lon in latlong):
            findings["H02"].append(
                {
                    "title": "Only IfcSite RefLatitude/RefLongitude: approximate location, no projected CRS",
                    "elements": [],
                    "severity": "info",
                }
            )
        elif latlong:
            findings["H02"].append({"title": "IfcSite RefLatitude/RefLongitude is 0,0", "elements": []})
        else:
            findings["H02"].append(
                {"title": "No IfcMapConversion and no IfcSite RefLatitude/RefLongitude", "elements": []}
            )

    # H03 duplicate GlobalIds
    guids = Counter(r.GlobalId for r in model.by_type("IfcRoot"))
    for guid, count in guids.items():
        if count > 1:
            dupes = [r for r in model.by_type("IfcRoot") if r.GlobalId == guid]
            findings["H03"].append(
                {
                    "title": f"GlobalId {guid} used {count} times",
                    "elements": [element_ref(d, name) for d in dupes],
                }
            )

    # H04 containment
    for e in elements:
        if not is_contained(e):
            findings["H04"].append(
                {"title": f"{e.is_a()} '{e.Name}' is not in the spatial structure", "elements": [e]}
            )

    # H05 duplicates (geometry)
    boxes: dict[int, Any] = {}
    if use_geometry:
        try:
            boxes = bounding_boxes(model, elements)
        except Exception as exc:  # geometry kernels fail on broken models; keep the other checks
            notes["H05"] = f"geometry processing failed: {exc}"
        for group in duplicate_groups(elements, boxes, tolerance):
            findings["H05"].append(
                {
                    "title": f"{len(group)} x {group[0].is_a()} at the same location "
                    f"({', '.join(sorted({str(g.Name) for g in group}))})",
                    "elements": group,
                }
            )
    else:
        notes["H05"] = "skipped (--no-geometry)"

    # H06-H09 per element
    for e in elements:
        # Assemblies (IfcElementAssembly, curtain walls, stairs made of parts) carry geometry
        # and types on their parts by design.
        container_only = is_container_only(e)
        if e.Representation is None and not container_only:
            findings["H06"].append({"title": f"{e.is_a()} '{e.Name}' has no geometry", "elements": [e]})
        if uel.get_type(e) is None and not container_only:
            findings["H07"].append({"title": f"{e.is_a()} '{e.Name}' has no type", "elements": [e]})
        if e.is_a("IfcBuildingElementProxy"):
            findings["H08"].append({"title": f"Proxy element '{e.Name}'", "elements": [e]})
        if not (e.Name or "").strip():
            findings["H09"].append({"title": f"{e.is_a()} #{e.id()} has no Name", "elements": [e]})

    # H10 empty storeys
    for storey in model.by_type("IfcBuildingStorey"):
        if not uel.get_decomposition(storey):
            findings["H10"].append({"title": f"Storey '{storey.Name}' is empty", "elements": [storey]})

    # Normalise element references and attach locations.
    for items in findings.values():
        for item in items:
            refs = []
            location = None
            for e in item["elements"]:
                if isinstance(e, dict):
                    refs.append(e)
                    continue
                refs.append(element_ref(e, name))
                box = boxes.get(e.id())
                if box and location is None:
                    location = [round((a + b) / 2, 3) for a, b in zip(box[0], box[1], strict=True)]
            item["elements"] = refs
            item["location"] = location

    counts = Counter(e.is_a() for e in elements)
    return {
        "model": name,
        "schema": model.schema,
        "summary": {
            "physical_elements": len(elements),
            "storeys": len(model.by_type("IfcBuildingStorey")),
            "spaces": len(model.by_type("IfcSpace")),
            "types": len(model.by_type("IfcTypeObject")),
            "by_class": dict(sorted(counts.items())),
        },
        "checks": [
            {
                "id": cid,
                "key": meta["key"],
                "title": meta["title"],
                "severity": meta["severity"],
                "status": check_status(findings.get(cid, []), meta["severity"], cid in notes),
                "count": len(findings.get(cid, [])),
                "note": notes.get(cid),
                "findings": findings.get(cid, []),
            }
            for cid, meta in CHECKS.items()
        ],
    }


def check_status(items: list[dict[str, Any]], severity: str, has_note: bool) -> str:
    if not items:
        return "skipped" if has_note else "pass"
    if all(item.get("severity", severity) == "info" for item in items):
        return "info"
    return "fail"


def to_issues(result: dict[str, Any]) -> dict[str, Any]:
    issues = []
    for check in result["checks"]:
        for item in check["findings"]:
            issues.append(
                {
                    "id": f"HC-{len(issues) + 1:04d}",
                    "title": item["title"],
                    "description": f"{check['id']} {check['title']}",
                    "category": "geometry" if check["key"] == "duplicates" else "model-health",
                    "severity": item.get("severity", check["severity"]),
                    "status": "open",
                    "location": item.get("location"),
                    "elements": item["elements"],
                    "labels": [check["id"], check["key"]],
                    "assigned_to": None,
                    "data": {"check": check["id"]},
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [result["model"]],
        "issues": issues,
    }


def to_table(result: dict[str, Any], detail_limit: int = 5) -> str:
    s = result["summary"]
    lines = [
        f"Model: {result['model']} ({result['schema']})",
        f"Physical elements: {s['physical_elements']}  storeys: {s['storeys']}  "
        f"spaces: {s['spaces']}  types: {s['types']}",
        "",
        f"{'ID':<4} {'Check':<38} {'Severity':<9} {'Status':<8} {'Count':>5}",
        "-" * 68,
    ]
    for c in result["checks"]:
        lines.append(f"{c['id']:<4} {c['title']:<38} {c['severity']:<9} {c['status']:<8} {c['count']:>5}")
        for f in c["findings"][:detail_limit]:
            lines.append(f"       - {f['title']}")
        if c["count"] > detail_limit:
            lines.append(f"       ... and {c['count'] - detail_limit} more")
        if c["note"]:
            lines.append(f"       note: {c['note']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("model", type=Path, help="IFC file to check")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    parser.add_argument("-o", "--output", type=Path, help="write the result to this file instead of stdout")
    parser.add_argument("--no-geometry", action="store_true", help="skip geometry-based checks (H05)")
    parser.add_argument(
        "--tolerance", type=float, default=0.01, help="duplicate-location tolerance in metres (default 0.01)"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.model.is_file():
        print(f"error: {args.model} not found", file=sys.stderr)
        return 2
    try:
        result = run_checks(args.model, use_geometry=not args.no_geometry, tolerance=args.tolerance)
    except Exception as exc:
        print(f"error: cannot read {args.model}: {exc}", file=sys.stderr)
        return 2

    if args.format == "table":
        text = to_table(result)
    elif args.format == "json":
        text = json.dumps(result, indent=2, ensure_ascii=False)
    else:
        text = json.dumps(to_issues(result), indent=2, ensure_ascii=False)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(text)

    failing = [c for c in result["checks"] if c["status"] == "fail" and c["severity"] != "info"]
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
