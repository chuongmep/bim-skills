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
  H11 schema-valid   the file passes ifcopenshell.validate (schema types, cardinality,
                     GlobalId syntax); --no-validate skips it
  H12 far-from-origin  no geometry further than --max-distance (default 10 km) from 0,0,0
  H13 shape-failed   elements with a representation produce a shape (triangulation)
  H14 storeys        within one building, no two storeys at the same elevation or with the
                     same name, and every storey has an elevation
  H15 site-building  an IfcSite and an IfcBuilding exist; the model context has a
                     TrueNorth (missing TrueNorth is info)

The summary prints the header first: originating application, exporter (preprocessor)
and model view definition (MVD). Most findings are exporter settings, and the fix
depends on which exporter wrote the file.

``--group-by-class`` reports H04, H06, H07, H08, H09 and H13 as one finding per IFC class
(``data.count`` elements) instead of one per element: the pattern view a reviewer needs,
and what keeps a QA score meaningful on large models.

Every issue has a stable ``data.key`` (hash of check id and element GlobalIds). The issues
JSON lists the checks that did not run under ``skipped_checks``; ``qaqc-report`` prints them
next to the score. A model without physical elements skips the element checks.

Usage::

    uv run scripts/model_health.py model.ifc                      # table on stdout
    uv run scripts/model_health.py model.ifc --format json -o health.json
    uv run scripts/model_health.py model.ifc --format issues -o health-issues.json
    uv run scripts/model_health.py model.ifc --no-geometry        # skip H05, H12, H13 (fast)
    uv run scripts/model_health.py model.ifc --group-by-class --format issues -o health.json

Exit codes: 0 no findings (info only), 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.util.element as uel
import ifcopenshell.validate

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
    "H11": {"key": "schema-valid", "title": "File is valid against the schema", "severity": "major"},
    "H12": {"key": "far-from-origin", "title": "Geometry near the origin", "severity": "minor"},
    "H13": {"key": "shape-failed", "title": "Representations produce a shape", "severity": "minor"},
    "H14": {"key": "storeys", "title": "Storey names and elevations", "severity": "minor"},
    "H15": {"key": "site-building", "title": "Site, building and true north", "severity": "minor"},
}
ELEMENT_CHECKS = ("H04", "H05", "H06", "H07", "H08", "H09", "H12", "H13")
GROUPABLE = ("H04", "H06", "H07", "H08", "H09", "H13")  # per-element checks (--group-by-class)
STOREY_TOLERANCE = 0.01  # m: two storeys closer than this share an elevation
VALIDATE_CAP = 50  # schema errors listed; the rest are counted in the note
# IFC2X3 georeferencing property sets on IfcProject/IfcSite. Implementers use both
# spellings (the buildingSMART guide and IfcOpenShell use ePSet_, older guides ePset_).
IFC2X3_GEOREF_PSETS = (
    "ePSet_MapConversion",
    "ePset_MapConversion",
    "ePSet_ProjectedCRS",
    "ePset_ProjectedCRS",
)


def finding_key(check_id: str, item: dict[str, Any], model_name: str) -> str:
    """Stable identity of a finding: check id plus the sorted GlobalIds (else its title)."""
    guids = sorted(str(e.get("guid") or e.get("step_id")) for e in item.get("elements", []))
    parts = [check_id, *guids] if guids else [check_id, model_name, item.get("title", "")]
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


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


def header_info(model: ifcopenshell.file) -> dict[str, str | None]:
    """Originating application, exporter and MVD from the STEP header (None when missing)."""
    info: dict[str, str | None] = {"originating_system": None, "preprocessor": None, "mvd": None}
    try:
        info["originating_system"] = model.header.file_name.originating_system or None
        info["preprocessor"] = model.header.file_name.preprocessor_version or None
        for text in model.header.file_description.description or ():
            match = re.search(r"ViewDefinition\s*\[([^\]]*)\]", str(text))
            if match:
                info["mvd"] = match.group(1).strip()
    except Exception:  # minimal or broken headers
        pass
    return info


def building_id(storey: ifcopenshell.entity_instance) -> int:
    """Step id of the IfcBuilding a storey belongs to (0 when there is none)."""
    current, seen = uel.get_aggregate(storey), set()
    while current is not None and current.id() not in seen:
        if current.is_a("IfcBuilding"):
            return current.id()
        seen.add(current.id())
        current = uel.get_aggregate(current)
    return 0


def storey_findings(model: ifcopenshell.file) -> list[dict[str, Any]]:
    """H14, per building: duplicate names, shared elevations and storeys without an elevation."""
    groups: dict[int, list] = defaultdict(list)
    for storey in model.by_type("IfcBuildingStorey"):
        groups[building_id(storey)].append(storey)
    return [f for storeys in groups.values() for f in building_storey_findings(model, storeys)]


def building_storey_findings(model: ifcopenshell.file, storeys: list) -> list[dict[str, Any]]:
    import ifcopenshell.util.placement as upl
    import ifcopenshell.util.unit as uun

    scale = uun.calculate_unit_scale(model)
    found: list[dict[str, Any]] = []
    levels = []
    for storey in storeys:
        z = None
        if storey.ObjectPlacement is not None:
            try:
                z = float(upl.get_local_placement(storey.ObjectPlacement)[2][3]) * scale
            except Exception:  # placements util.placement cannot solve
                z = None
        if z is None and storey.Elevation is not None:
            z = float(storey.Elevation) * scale
        if z is None:
            found.append({"title": f"Storey '{storey.Name}' has no elevation", "elements": [storey]})
        else:
            levels.append((z, storey))
    names: dict[str, list] = defaultdict(list)
    for storey in storeys:
        names[(storey.Name or "").strip().lower()].append(storey)
    for _name, group in sorted(names.items()):
        if len(group) > 1:
            found.append(
                {"title": f"{len(group)} storeys share the name '{group[0].Name}'", "elements": group}
            )
    levels.sort(key=lambda t: t[0])
    for (za, a), (zb, b) in zip(levels, levels[1:], strict=False):
        if zb - za <= STOREY_TOLERANCE:
            found.append(
                {
                    "title": f"Storeys '{a.Name}' and '{b.Name}' at the same elevation ({za:+.3f} m)",
                    "elements": [a, b],
                }
            )
    return found


def site_findings(model: ifcopenshell.file) -> list[dict[str, Any]]:
    """H15: spatial root present and a true north in the model context."""
    found: list[dict[str, Any]] = []
    for cls in ("IfcSite", "IfcBuilding"):
        if not model.by_type(cls):
            found.append({"title": f"No {cls} in the spatial structure", "elements": []})
    contexts = [
        c
        for c in model.by_type("IfcGeometricRepresentationContext")
        if not c.is_a("IfcGeometricRepresentationSubContext") and c.ContextType == "Model"
    ]
    if contexts and not any(c.TrueNorth is not None for c in contexts):
        found.append(
            {
                "title": "No TrueNorth in the model context: north is assumed to be +Y",
                "elements": [],
                "severity": "info",
            }
        )
    return found


def group_findings(items: list[dict[str, Any]], check_title: str) -> list[dict[str, Any]]:
    """One finding per IFC class: the elements of all per-element findings, with a count."""
    by_class: dict[str, list] = defaultdict(list)
    for item in items:
        for e in item["elements"]:
            by_class[e.is_a() if not isinstance(e, dict) else e.get("ifc_class", "-")].append(e)
    return [
        {"title": f"{len(els)} x {cls}: {check_title.lower()} fails", "elements": els, "count": len(els)}
        for cls, els in sorted(by_class.items())
    ]


def run_checks(
    path: Path,
    use_geometry: bool = True,
    tolerance: float = 0.01,
    validate: bool = True,
    max_distance: float = 10_000.0,
    group_by_class: bool = False,
) -> dict[str, Any]:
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

    # H02 georeference: a coordinate operation to a projected/geographic CRS passes; lat/long
    # only is approximate (Revit always writes the project location); 0,0 or nothing fails.
    has_map = False
    if model.schema != "IFC2X3":
        has_map = any(
            op.TargetCRS is not None
            and any(op.TargetCRS.is_a(c) for c in ("IfcProjectedCRS", "IfcGeographicCRS"))
            for op in model.by_type("IfcCoordinateOperation")
        )
    if not has_map and model.schema == "IFC2X3":
        has_map = any(
            any(p in uel.get_psets(obj) for p in IFC2X3_GEOREF_PSETS)
            for obj in model.by_type("IfcProject") + model.by_type("IfcSite")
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
            # H12 and H13 also depend on the bounding boxes: report them skipped, not passed.
            notes["H12"] = notes["H13"] = notes["H05"]
        for group in duplicate_groups(elements, boxes, tolerance):
            findings["H05"].append(
                {
                    "title": f"{len(group)} x {group[0].is_a()} at the same location "
                    f"({', '.join(sorted({str(g.Name) for g in group}))})",
                    "elements": group,
                }
            )
    else:
        notes["H05"] = notes["H12"] = notes["H13"] = "skipped (--no-geometry)"

    if use_geometry and "H05" not in notes:
        # H12 far from origin: single precision in viewers and clash engines loses mm accuracy
        far = []
        for e in elements:
            box = boxes.get(e.id())
            if box:
                reach = max(abs(v) for v in box[0] + box[1])
                if reach > max_distance:
                    far.append((reach, e))
        if far:
            far.sort(key=lambda t: -t[0])
            findings["H12"].append(
                {
                    "title": f"{len(far)} element(s) more than {max_distance / 1000:g} km from the origin "
                    f"(furthest {far[0][0] / 1000:.1f} km): move the model near 0,0,0 and georeference it",
                    "elements": [e for _, e in far[:20]],
                }
            )
        # H13 representation present but the geometry kernel produced nothing
        for e in elements:
            if e.Representation is not None and e.id() not in boxes and not is_container_only(e):
                findings["H13"].append(
                    {"title": f"{e.is_a()} '{e.Name}' has a representation but no shape", "elements": [e]}
                )

    # H11 schema validity
    if validate:
        logger = ifcopenshell.validate.json_logger()
        try:
            ifcopenshell.validate.validate(model, logger)
        except Exception as exc:  # the validator itself can fail on very broken files
            notes["H11"] = f"validation failed to run: {exc}"
        errors = [st for st in logger.statements if st.get("level") == "error"]
        for st in errors[:VALIDATE_CAP]:
            inst = st.get("instance")
            message = " ".join(str(st.get("message", "")).split())
            title = message.split("Violated by:")[0][-160:] if "Violated by:" in message else message[:160]
            findings["H11"].append(
                {
                    "title": f"#{inst.id() if inst is not None else '?'} {title}",
                    "elements": [inst] if inst is not None and hasattr(inst, "GlobalId") else [],
                }
            )
        if len(errors) > VALIDATE_CAP:
            notes["H11"] = f"{len(errors)} schema errors, first {VALIDATE_CAP} listed"
    else:
        notes["H11"] = "skipped (--no-validate)"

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

    # H14 storeys, H15 site / building / true north
    findings["H14"].extend(storey_findings(model))
    findings["H15"].extend(site_findings(model))

    if not elements:
        for cid in ELEMENT_CHECKS:
            notes.setdefault(cid, "no physical elements in the file")

    if group_by_class:
        for cid in GROUPABLE:
            if findings.get(cid):
                findings[cid] = group_findings(findings[cid], CHECKS[cid]["title"])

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
        "header": header_info(model),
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
                    "data": {
                        "check": check["id"],
                        "key": finding_key(check["id"], item, result["model"]),
                        **({"count": item["count"]} if "count" in item else {}),
                    },
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [result["model"]],
        "skipped_checks": [
            {"check": c["id"], "title": c["title"], "reason": c["note"]}
            for c in result["checks"]
            if c["status"] == "skipped"
        ],
        "issues": issues,
    }


def to_table(result: dict[str, Any], detail_limit: int = 5) -> str:
    s = result["summary"]
    h = result.get("header") or {}
    lines = [
        f"Model: {result['model']} ({result['schema']}, MVD {h.get('mvd') or '-'})",
        f"Written by: {h.get('originating_system') or '-'} / exporter {h.get('preprocessor') or '-'}",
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
    parser.add_argument(
        "--no-geometry", action="store_true", help="skip geometry-based checks (H05, H12, H13)"
    )
    parser.add_argument("--no-validate", action="store_true", help="skip the schema validation (H11)")
    parser.add_argument(
        "--group-by-class",
        action="store_true",
        help="one finding per IFC class for H04, H06-H09 and H13 (data.count) instead of one per element",
    )
    parser.add_argument(
        "--max-distance",
        type=float,
        default=10_000.0,
        help="H12 distance from the origin in m (default 10000)",
    )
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
        result = run_checks(
            args.model,
            use_geometry=not args.no_geometry,
            tolerance=args.tolerance,
            validate=not args.no_validate,
            max_distance=args.max_distance,
            group_by_class=args.group_by_class,
        )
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
