# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Compare two versions of an IFC model by GlobalId and report what changed.

For every IfcProduct (or the classes given with ``--class``) the script reports:

* added and removed elements;
* class changes (for example an IfcWall exported as IfcWallStandardCase);
* changed attributes: Name, ObjectType, Tag, PredefinedType, Description;
* a changed type (IfcRelDefinesByType) or container (storey or space);
* changed, added or removed property and quantity values (``--no-psets`` to skip);
* moved elements: placement origin shifted by more than ``--tolerance`` metres;
* rotated elements: placement axes turned by more than ``--angle-tolerance`` rad;
* elements that lost or gained their representation (a beam exported without geometry);
* with ``--geometry``: shape changes in place, as a change of the world bounding-box size
  (a thicker wall, a longer beam) by more than ``--tolerance``,
  and elements that produce a shape in one version only.

Shape changes that keep the bounding box (a new opening) are not detected; check them
visually. GlobalIds must be stable between exports (see the skill). Issues carry a stable
``data.key`` (hash of the change kind and the GlobalId). A ``--class`` that is not an IFC
class of the models' schema is an input error. Elements that share a GlobalId inside one file
cannot be compared one to one: they are named on stderr and the run exits 1.

When fewer than half of the GlobalIds match, the export probably regenerated them and a
GUID diff is meaningless: the script warns. ``--match-by tag`` (class + Tag, the Revit
element id) or ``--match-by name-placement`` (class + Name + origin to the mm) matches
elements without GlobalIds; ambiguous keys (two elements with the same key) stay
unmatched, and a changed GlobalId is reported as a change.

Usage::

    uv run scripts/ifc_diff.py old.ifc new.ifc
    uv run scripts/ifc_diff.py old.ifc new.ifc --class IfcWall --class IfcDoor --format json
    uv run scripts/ifc_diff.py old.ifc new.ifc --format issues -o diff-issues.json
    uv run scripts/ifc_diff.py old.ifc new.ifc --class IfcWall --geometry
    uv run scripts/ifc_diff.py old.ifc new.ifc --match-by tag

Exit codes: 0 no differences, 1 differences found (or a GlobalId used twice in one file),
2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.ifcopenshell_wrapper as wrapper
import ifcopenshell.util.element as uel
import ifcopenshell.util.placement as upl
import ifcopenshell.util.unit as uun

SOURCE = "coordination/model-diff"
ATTRS = ("Name", "ObjectType", "Tag", "PredefinedType", "Description")
QUANTITY_UNITS = {
    "IfcQuantityLength": "LENGTHUNIT",
    "IfcQuantityArea": "AREAUNIT",
    "IfcQuantityVolume": "VOLUMEUNIT",
    "IfcQuantityWeight": "MASSUNIT",
}


def unit_to_si(unit) -> float:
    """SI factor (m, m2, m3, kg) of one IFC named unit.

    ifcopenshell.util.unit.calculate_unit_scale applies an SI prefix once and measures mass
    from grams. Here the prefix applies to the metre before the exponent (MILLI SQUARE_METRE
    is mm2, 1e-6 m2) and mass is in kilograms.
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


def project_unit_scale(model, unit_type: str) -> float:
    """SI factor of the project's unit of one type (1.0 when the type is not assigned)."""
    import ifcopenshell.util.unit as uu

    unit = uu.get_project_unit(model, unit_type)
    return unit_to_si(unit) if unit is not None else 1.0


def si_factors(model: ifcopenshell.file) -> dict[str, float]:
    return {u: project_unit_scale(model, u) for u in QUANTITY_UNITS.values()}


def quantities_si(e, factors: dict[str, float]) -> dict[str, Any]:
    """Qto values in SI, each with its own unit (type values first, instance values win)."""
    out: dict[str, Any] = {}
    for owner in (uel.get_type(e), e):
        if owner is None:
            continue
        for qset_name, qtos in uel.get_psets(owner, qtos_only=True, should_inherit=False).items():
            if "id" not in qtos:
                continue
            for q in e.file.by_id(qtos["id"]).Quantities or []:
                raw = q[3] if len(q) > 3 else None
                if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                    continue
                unit_type = QUANTITY_UNITS.get(q.is_a())
                unit = getattr(q, "Unit", None)
                factor = unit_to_si(unit) if unit is not None else (factors[unit_type] if unit_type else 1.0)
                out[f"{qset_name}.{q.Name}"] = round(float(raw) * factor, 9)
    return out


def finding_key(*parts: Any) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


class UnknownClass(ValueError):
    """A --class the schema does not declare."""


def check_classes(model: ifcopenshell.file, classes: list[str]) -> None:
    for cls in classes:
        try:
            wrapper.schema_by_name(model.schema).declaration_by_name(cls)
        except Exception:  # RuntimeError / IndexError for unknown names, depending on version
            raise UnknownClass(f"unknown IFC class {cls!r} in {model.schema} (typo?)") from None


def bbox_sizes(model: ifcopenshell.file, elements: list) -> dict[int, list[float]]:
    """World bounding-box size (dx, dy, dz in m) per element step id."""
    import ifcopenshell.geom

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    sizes: dict[int, list[float]] = {}
    todo = [e for e in elements if getattr(e, "Representation", None)]
    if not todo:
        return sizes
    iterator = ifcopenshell.geom.iterator(settings, model, 1, include=todo)
    if not iterator.initialize():
        return sizes
    while True:
        shape = iterator.get()
        v = shape.geometry.verts
        if v:
            xs, ys, zs = v[0::3], v[1::3], v[2::3]
            sizes[shape.id] = [round(max(c) - min(c), 6) for c in (xs, ys, zs)]
        if not iterator.next():
            break
    return sizes


def snapshot(
    model: ifcopenshell.file, classes: list[str], psets: bool, geometry: bool = False
) -> dict[str, dict[str, Any]]:
    scale = uun.calculate_unit_scale(model)
    factors = si_factors(model) if psets else {}
    elements = {e.id(): e for c in classes for e in model.by_type(c)}
    sizes = bbox_sizes(model, list(elements.values())) if geometry else {}
    out = {}
    for e in elements.values():
        if not getattr(e, "GlobalId", None):
            continue
        rec: dict[str, Any] = {"class": e.is_a(), "guid": e.GlobalId}
        rec["representation"] = "present" if getattr(e, "Representation", None) else "missing"
        for a in ATTRS:
            if hasattr(e, a):
                rec[a] = getattr(e, a)
        t = uel.get_type(e)
        rec["type"] = t.Name if t else None
        c = uel.get_container(e)
        rec["container"] = c.Name if c else None
        rec["origin"] = rec["axes"] = None
        if getattr(e, "ObjectPlacement", None):
            try:
                m = upl.get_local_placement(e.ObjectPlacement)
                rec["origin"] = [round(float(m[i][3]) * scale, 6) for i in range(3)]
                rec["axes"] = [[round(float(m[i][col]), 9) for i in range(3)] for col in (0, 2)]
            except Exception:  # IfcGridPlacement and other placements util.placement cannot solve
                rec["origin"] = rec["axes"] = None
        if psets:
            rec["props"] = {
                f"{ps}.{k}": _plain(v)
                for ps, props in uel.get_psets(e, psets_only=True).items()
                for k, v in props.items()
                if k != "id"
            }
            rec["props"].update(quantities_si(e, factors))
        if geometry:
            rec["bbox_size"] = sizes.get(e.id())
        out[e.GlobalId] = rec
    return out


def repeated_guids(model: ifcopenshell.file, classes: list[str]) -> list[str]:
    """GlobalIds that more than one compared element uses (a snapshot keeps only the last)."""
    elements = {e.id(): e.GlobalId for c in classes for e in model.by_type(c)}
    return [g for g, n in Counter(elements.values()).items() if g and n > 1]


def _plain(value: Any) -> Any:
    """Enumerated, list, bounded, table and complex values: drop the nested ``id`` keys."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if k != "id"}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _num_equal(a: Any, b: Any) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        try:
            return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
        except (TypeError, ValueError):
            return False
    return a == b


MATCH_MODES = ("guid", "tag", "name-placement")


def match_key(rec: dict[str, Any], mode: str) -> str | None:
    if mode == "guid":
        return rec["guid"]
    if mode == "tag":
        return f"{rec['class']}|{rec['Tag']}" if rec.get("Tag") else None
    if rec.get("origin") is None or not rec.get("Name"):
        return None
    return f"{rec['class']}|{rec['Name']}|" + ",".join(f"{v:.3f}" for v in rec["origin"])


def rekey(snap: dict[str, dict[str, Any]], mode: str) -> tuple[dict[str, dict[str, Any]], int]:
    """Re-key a snapshot by the match mode; (keyed snapshot, ambiguous elements)."""
    if mode == "guid":
        return snap, 0
    keys = {gid: match_key(rec, mode) for gid, rec in snap.items()}
    counts = Counter(k for k in keys.values() if k)
    out = {}
    ambiguous = 0
    for gid, rec in snap.items():
        key = keys[gid]
        if not key or counts[key] > 1:
            ambiguous += bool(key)
            key = f"unmatched:{gid}"
        out[key] = rec
    return out, ambiguous


def _angle(u: list[float], v: list[float]) -> float:
    dot = sum(a * b for a, b in zip(u, v, strict=True))
    norm = math.sqrt(sum(a * a for a in u) * sum(b * b for b in v)) or 1.0
    return math.acos(max(-1.0, min(1.0, dot / norm)))


def diff(old: dict, new: dict, tolerance: float, angle_tolerance: float = 0.001) -> dict[str, list]:
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    changed = []
    for gid in sorted(set(old) & set(new)):
        a, b = old[gid], new[gid]
        changes = []
        if a.get("guid") != b.get("guid"):
            changes.append({"field": "GlobalId", "old": a.get("guid"), "new": b.get("guid")})
        for key in ("class", *ATTRS, "type", "container"):
            if key in a or key in b:
                if not _num_equal(a.get(key), b.get(key)):
                    changes.append({"field": key, "old": a.get(key), "new": b.get(key)})
        if a["origin"] and b["origin"]:
            dist = math.dist(a["origin"], b["origin"])
            if dist > tolerance:
                changes.append(
                    {"field": "placement", "old": a["origin"], "new": b["origin"], "moved_m": round(dist, 4)}
                )
        if a.get("axes") and b.get("axes"):
            turn = max(_angle(p, q) for p, q in zip(a["axes"], b["axes"], strict=True))
            if turn > angle_tolerance:
                changes.append(
                    {"field": "rotation", "old": a["axes"], "new": b["axes"], "rotated_rad": round(turn, 4)}
                )
        size_a, size_b = a.get("bbox_size"), b.get("bbox_size")
        if a.get("representation") != b.get("representation"):
            changes.append(
                {"field": "representation", "old": a.get("representation"), "new": b.get("representation")}
            )
        elif bool(size_a) != bool(size_b):  # the shape fails in one version only
            changes.append({"field": "bbox_size", "old": size_a, "new": size_b})
        if size_a and size_b:
            grow = max(abs(p - q) for p, q in zip(a["bbox_size"], b["bbox_size"], strict=True))
            if grow > tolerance:
                changes.append({"field": "bbox_size", "old": a["bbox_size"], "new": b["bbox_size"]})
        if "props" in a:
            for k in sorted(set(a["props"]) | set(b["props"])):
                if not _num_equal(a["props"].get(k), b["props"].get(k)):
                    changes.append({"field": k, "old": a["props"].get(k), "new": b["props"].get(k)})
        if changes:
            changed.append(
                {"guid": b["guid"], "class": b["class"], "name": b.get("Name"), "changes": changes}
            )
    return {
        "added": [
            {"guid": new[g]["guid"], "class": new[g]["class"], "name": new[g].get("Name")} for g in added
        ],
        "removed": [
            {"guid": old[g]["guid"], "class": old[g]["class"], "name": old[g].get("Name")} for g in removed
        ],
        "changed": changed,
    }


def by_class(result: dict[str, Any]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for kind in ("added", "removed", "changed"):
        for e in result[kind]:
            out.setdefault(e["class"], {"added": 0, "removed": 0, "changed": 0})[kind] += 1
    return dict(sorted(out.items()))


def to_issues(result: dict[str, Any]) -> dict[str, Any]:
    issues = []

    def add(kind: str, e: dict, description: str, severity: str) -> None:
        model = result["new"] if kind != "removed" else result["old"]
        issues.append(
            {
                "id": f"DF-{len(issues) + 1:04d}",
                "title": f"{kind.capitalize()}: {e['class']} {e.get('name') or e['guid']}",
                "description": description,
                "category": "data",
                "severity": severity,
                "status": "open",
                "location": None,
                "elements": [
                    {"guid": e["guid"], "ifc_class": e["class"], "name": e.get("name"), "model": model}
                ],
                "labels": ["model-diff", kind],
                "assigned_to": None,
                "data": {"changes": e.get("changes", []), "key": finding_key("model-diff", kind, e["guid"])},
            }
        )

    for e in result["added"]:
        add("added", e, "Element only in the new version", "info")
    for e in result["removed"]:
        add("removed", e, "Element only in the old version", "minor")
    for e in result["changed"]:
        fields = ", ".join(c["field"] for c in e["changes"])
        add("changed", e, f"Changed: {fields}", "info")
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [result["old"], result["new"]],
        "issues": issues,
    }


def to_table(result: dict[str, Any]) -> str:
    s = result["summary"]
    lines = [
        f"{result['old']} -> {result['new']}",
        f"Compared {s['old']} / {s['new']} elements: {s['added']} added, {s['removed']} removed, "
        f"{s['changed']} changed (matched by {result['match_by']}; "
        f"{s['guid_match_percent']}% of GlobalIds match)",
        "",
    ]
    if s["by_class"]:
        lines.append("By class (added / removed / changed):")
        lines += [
            f"  {cls:<28} +{c['added']:<4} -{c['removed']:<4} ~{c['changed']}"
            for cls, c in s["by_class"].items()
        ]
        lines.append("")
    for e in result["added"]:
        lines.append(f"+ {e['class']:<22} {e['name'] or ''}  {e['guid']}")
    for e in result["removed"]:
        lines.append(f"- {e['class']:<22} {e['name'] or ''}  {e['guid']}")
    for e in result["changed"]:
        lines.append(f"~ {e['class']:<22} {e['name'] or ''}  {e['guid']}")
        for c in e["changes"]:
            if "rotated_rad" in c:
                lines.append(f"      rotation: turned {c['rotated_rad']} rad")
            else:
                lines.append(f"      {c['field']}: {c['old']!r} -> {c['new']!r}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("old", type=Path, help="previous IFC version")
    parser.add_argument("new", type=Path, help="current IFC version")
    parser.add_argument("--class", dest="classes", action="append", help="IFC class to compare (repeatable)")
    parser.add_argument("--no-psets", action="store_true", help="skip property and quantity values")
    parser.add_argument(
        "--tolerance", type=float, default=0.001, help="placement and bounding-box tolerance in metres"
    )
    parser.add_argument(
        "--geometry",
        action="store_true",
        help="also compare bounding-box sizes (shape changed in place; slower)",
    )
    parser.add_argument(
        "--angle-tolerance", type=float, default=0.001, help="rotation tolerance in radians (default 0.001)"
    )
    parser.add_argument(
        "--match-by",
        choices=MATCH_MODES,
        default="guid",
        help="guid (default); tag = class + Tag; name-placement = class + Name + origin (GUIDs regenerated)",
    )
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    parser.add_argument("-o", "--output", type=Path, help="write the result to this file")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for path in (args.old, args.new):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    classes = args.classes or ["IfcProduct"]
    try:
        old_m, new_m = ifcopenshell.open(str(args.old)), ifcopenshell.open(str(args.new))
        if old_m.schema != new_m.schema:
            print(f"warning: schemas differ ({old_m.schema} vs {new_m.schema})", file=sys.stderr)
        check_classes(new_m, classes)
        check_classes(old_m, classes)
        repeated = [(args.old, repeated_guids(old_m, classes)), (args.new, repeated_guids(new_m, classes))]
        old = snapshot(old_m, classes, not args.no_psets, args.geometry)
        new = snapshot(new_m, classes, not args.no_psets, args.geometry)
    except UnknownClass as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: cannot read models: {exc}", file=sys.stderr)
        return 2

    for path, guids in repeated:
        if guids:
            print(
                f"warning: {path}: {len(guids)} GlobalId(s) used by more than one element, only one of "
                f"each was compared: {', '.join(guids[:10])}",
                file=sys.stderr,
            )
    if not old and not new:
        print(f"warning: neither model has any {', '.join(classes)}; nothing was compared", file=sys.stderr)
    no_origin = sum(
        1 for g in set(old) & set(new) if (old[g]["origin"] is None) != (new[g]["origin"] is None)
    )
    if no_origin:
        print(
            f"warning: {no_origin} element(s) have a readable placement in one version only; "
            "their position was not compared",
            file=sys.stderr,
        )
    common = len(set(old) & set(new))
    guid_match = round(100 * common / min(len(old), len(new)), 1) if old and new else 100.0
    if guid_match < 50 and args.match_by == "guid":
        print(
            f"warning: only {guid_match}% of GlobalIds match; the export probably regenerated GlobalIds, "
            "so this diff is not meaningful. Fix the export, or try --match-by tag or name-placement",
            file=sys.stderr,
        )
    old_keyed, amb_old = rekey(old, args.match_by)
    new_keyed, amb_new = rekey(new, args.match_by)
    if amb_old or amb_new:
        print(
            f"warning: {amb_old + amb_new} element(s) share a {args.match_by} key with another one and "
            "were left unmatched (reported as added/removed)",
            file=sys.stderr,
        )
    result: dict[str, Any] = {
        "old": args.old.name,
        "new": args.new.name,
        "classes": classes,
        "match_by": args.match_by,
        **diff(old_keyed, new_keyed, args.tolerance, args.angle_tolerance),
    }
    result["summary"] = {
        "old": len(old),
        "new": len(new),
        "added": len(result["added"]),
        "removed": len(result["removed"]),
        "changed": len(result["changed"]),
        "guid_match_percent": guid_match,
        "by_class": by_class(result),
    }
    if args.format == "table":
        text = to_table(result)
    elif args.format == "json":
        text = json.dumps(result, indent=2, ensure_ascii=False, default=str)
    else:
        text = json.dumps(to_issues(result), indent=2, ensure_ascii=False, default=str)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(text)
    s = result["summary"]
    return 1 if s["added"] or s["removed"] or s["changed"] or any(guids for _, guids in repeated) else 0


if __name__ == "__main__":
    sys.exit(main())
