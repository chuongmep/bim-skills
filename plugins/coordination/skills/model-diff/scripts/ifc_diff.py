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
* with ``--geometry``: shape changes in place, as a change of the world bounding-box size
  (a thicker wall, a longer beam) by more than ``--tolerance``.

Shape changes that keep the bounding box (a new opening) are not detected; check them
visually. GlobalIds must be stable between exports (see the skill). Issues carry a stable
``data.key`` (hash of the change kind and the GlobalId). A ``--class`` that is not an IFC
class of the models' schema is an input error.

Usage::

    uv run scripts/ifc_diff.py old.ifc new.ifc
    uv run scripts/ifc_diff.py old.ifc new.ifc --class IfcWall --class IfcDoor --format json
    uv run scripts/ifc_diff.py old.ifc new.ifc --format issues -o diff-issues.json
    uv run scripts/ifc_diff.py old.ifc new.ifc --class IfcWall --geometry

Exit codes: 0 no differences, 1 differences found, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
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
            for q in e.wrapped_data.file.by_id(qtos["id"]).Quantities or []:
                raw = q[3] if len(q) > 3 else None
                if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                    continue
                unit_type = QUANTITY_UNITS.get(q.is_a())
                factor = factors[unit_type] if unit_type else 1.0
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
        rec: dict[str, Any] = {"class": e.is_a()}
        for a in ATTRS:
            if hasattr(e, a):
                rec[a] = getattr(e, a)
        t = uel.get_type(e)
        rec["type"] = t.Name if t else None
        c = uel.get_container(e)
        rec["container"] = c.Name if c else None
        rec["origin"] = None
        if getattr(e, "ObjectPlacement", None):
            try:
                m = upl.get_local_placement(e.ObjectPlacement)
                rec["origin"] = [round(float(m[i][3]) * scale, 6) for i in range(3)]
            except Exception:  # IfcGridPlacement and other placements util.placement cannot solve
                rec["origin"] = None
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


def diff(old: dict, new: dict, tolerance: float) -> dict[str, list]:
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    changed = []
    for gid in sorted(set(old) & set(new)):
        a, b = old[gid], new[gid]
        changes = []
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
        if a.get("bbox_size") and b.get("bbox_size"):
            grow = max(abs(p - q) for p, q in zip(a["bbox_size"], b["bbox_size"], strict=True))
            if grow > tolerance:
                changes.append({"field": "bbox_size", "old": a["bbox_size"], "new": b["bbox_size"]})
        if "props" in a:
            for k in sorted(set(a["props"]) | set(b["props"])):
                if not _num_equal(a["props"].get(k), b["props"].get(k)):
                    changes.append({"field": k, "old": a["props"].get(k), "new": b["props"].get(k)})
        if changes:
            changed.append({"guid": gid, "class": b["class"], "name": b.get("Name"), "changes": changes})
    return {
        "added": [{"guid": g, "class": new[g]["class"], "name": new[g].get("Name")} for g in added],
        "removed": [{"guid": g, "class": old[g]["class"], "name": old[g].get("Name")} for g in removed],
        "changed": changed,
    }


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
        f"{s['changed']} changed",
        "",
    ]
    for e in result["added"]:
        lines.append(f"+ {e['class']:<22} {e['name'] or ''}  {e['guid']}")
    for e in result["removed"]:
        lines.append(f"- {e['class']:<22} {e['name'] or ''}  {e['guid']}")
    for e in result["changed"]:
        lines.append(f"~ {e['class']:<22} {e['name'] or ''}  {e['guid']}")
        for c in e["changes"]:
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
        old = snapshot(old_m, classes, not args.no_psets, args.geometry)
        new = snapshot(new_m, classes, not args.no_psets, args.geometry)
    except UnknownClass as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: cannot read models: {exc}", file=sys.stderr)
        return 2

    result: dict[str, Any] = {
        "old": args.old.name,
        "new": args.new.name,
        "classes": classes,
        **diff(old, new, args.tolerance),
    }
    result["summary"] = {
        "old": len(old),
        "new": len(new),
        "added": len(result["added"]),
        "removed": len(result["removed"]),
        "changed": len(result["changed"]),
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
    return 1 if s["added"] or s["removed"] or s["changed"] else 0


if __name__ == "__main__":
    sys.exit(main())
