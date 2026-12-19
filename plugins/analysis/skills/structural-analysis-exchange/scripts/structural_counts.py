# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9", "numpy"]
# ///
"""Count the structural analysis entities of an IFC file, or compare two files of an exchange.

Counts analysis models, curve and surface members, point, curve and surface connections
(supports and joints), load groups by type (load cases, combinations), load cases and
actions. With two files (before and after an exchange) it reports every count that
changed, and the member names found in only one file.
``IfcStructuralLoadCase`` appears twice on purpose: once as its own entity and once as
``IfcStructuralLoadGroup.LOAD_CASE`` (a load case is a load group subtype).

``--deep`` (two files) also compares the curve members. A name used once in both files is
matched by name. Members that share a name, or have none, are matched by GlobalId, then by
equal data; those left without an equal are reported together (before and after). Compared:
profile names and material names (from the material profile set), length and end-node
coordinates in metres (``--tol``, default 0.01 m, ends in either order), and the names of
the boundary conditions on its member connections (releases). It sums the point forces
(IfcStructuralLoadSingleForce ForceX/Y/Z, kN when the file uses N) of the point actions
in each load group and compares the totals (``--load-tol``, relative, default 0.001).
Curve and surface actions are only counted, not summed: check their totals in the
analysis tool. Every ``--deep`` run says what it did not compare; a curve member with no
profile, material or length has nothing to compare and gives exit 1.
``--format issues`` writes bim-skills/issues@1 (stable ``data.key``).

Examples::

    uv run scripts/structural_counts.py analysis.ifc
    uv run scripts/structural_counts.py sent.ifc returned.ifc --format json
    uv run scripts/structural_counts.py sent.ifc returned.ifc --deep --format issues

Exit codes: 0 counts match (or one file with analysis entities), 1 counts or ``--deep`` data
differ, a curve member could not be compared, or a file has no
structural analysis entities, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

ENTITIES = (
    "IfcStructuralAnalysisModel",
    "IfcStructuralCurveMember",
    "IfcStructuralSurfaceMember",
    "IfcStructuralPointConnection",
    "IfcStructuralCurveConnection",
    "IfcStructuralSurfaceConnection",
    "IfcStructuralLoadCase",
    "IfcStructuralPointAction",
    "IfcStructuralCurveAction",
    "IfcStructuralSurfaceAction",
)
MEMBERS = ("IfcStructuralCurveMember", "IfcStructuralSurfaceMember")
UNNAMED = "(unnamed)"
NO_EQUAL = "members without an equal"
BARE = "curve members without section, material and length"


def open_model(path: Path):
    import ifcopenshell

    if not path.is_file():
        raise ValueError(f"{path} not found")
    try:
        return ifcopenshell.open(str(path))
    except Exception as exc:  # ifcopenshell raises several types for unreadable files
        raise ValueError(f"cannot read {path}: {exc}") from None


def node_xyz(connection, scale: float) -> tuple[float, float, float] | None:
    """World coordinates (m) of a point connection's vertex, or None without one."""
    import ifcopenshell.util.placement as up
    import numpy as np

    rep = connection.Representation
    for r in rep.Representations if rep else []:
        for item in r.Items or []:
            if item.is_a("IfcVertexPoint") and item.VertexGeometry.is_a("IfcCartesianPoint"):
                local = list(item.VertexGeometry.Coordinates) + [0.0] * (
                    3 - len(item.VertexGeometry.Coordinates)
                )
                matrix = (
                    up.get_local_placement(connection.ObjectPlacement) if connection.ObjectPlacement else None
                )
                xyz = np.array([*local, 1.0]) if matrix is None else matrix @ np.array([*local, 1.0])
                return tuple(round(float(c) * scale, 6) for c in xyz[:3])
    return None


def member_details(model) -> dict[str, dict]:
    """Profile, material, end nodes and release names of each curve member.

    Members with an identical Name are keyed by name plus their GlobalId instead of
    overwriting each other; names are not unique in real structural exports.
    """
    import ifcopenshell.util.element as ue
    import ifcopenshell.util.unit as uu

    scale = uu.calculate_unit_scale(model)
    out: dict[str, dict] = {}
    curve_members = model.by_type("IfcStructuralCurveMember")
    name_counts: dict[str, int] = {}
    for member in curve_members:
        name = member.Name or UNNAMED
        name_counts[name] = name_counts.get(name, 0) + 1
    for member in curve_members:
        name = member.Name or UNNAMED
        mat = ue.get_material(member, should_inherit=True)
        if mat is not None and mat.is_a("IfcMaterialProfileSetUsage"):
            mat = mat.ForProfileSet
        profiles, materials = [], []
        if mat is not None and mat.is_a("IfcMaterialProfileSet"):
            for mp in mat.MaterialProfiles or []:
                if mp.Profile is not None and mp.Profile.ProfileName:
                    profiles.append(mp.Profile.ProfileName)
                if mp.Material is not None:
                    materials.append(mp.Material.Name)
        elif mat is not None and mat.is_a("IfcMaterial"):
            materials.append(mat.Name)
        nodes, releases = [], []
        for rel in member.ConnectedBy or []:
            xyz = node_xyz(rel.RelatedStructuralConnection, scale)
            if xyz is not None:
                nodes.append(xyz)
            cond = rel.AppliedCondition
            releases.append(cond.Name if cond is not None and cond.Name else "-")
        length = math.dist(nodes[0], nodes[1]) if len(nodes) == 2 else None
        member_key = (
            name
            if name_counts[name] == 1 and name != UNNAMED
            else f"{name} [{member.GlobalId or member.id()}]"
        )
        out[member_key] = {
            "name": name,
            "guid": member.GlobalId,
            "profile": sorted(profiles),
            "material": sorted(m or "" for m in materials),
            "nodes": sorted(nodes),
            "length_m": round(length, 6) if length is not None else None,
            "releases": sorted(releases),
        }
    return out


def load_totals(model) -> dict[str, list[float]]:
    """Sum of point forces per load group name, in kN (force unit of the file converted)."""
    import ifcopenshell.util.unit as uu

    try:
        force = uu.calculate_unit_scale(model, "FORCEUNIT")  # to N
    except Exception:  # no force unit declared: SI newton
        force = 1.0
    totals: dict[str, list[float]] = {}
    groups = list(model.by_type("IfcStructuralLoadGroup"))
    name_counts: dict[str, int] = {}
    for group in groups:
        name = group.Name or f"#{group.id()}"
        name_counts[name] = name_counts.get(name, 0) + 1
    for group in groups:
        sums = [0.0, 0.0, 0.0]
        for rel in group.IsGroupedBy or []:
            for action in rel.RelatedObjects or []:
                load = getattr(action, "AppliedLoad", None)
                if (
                    action.is_a("IfcStructuralPointAction")
                    and load is not None
                    and load.is_a("IfcStructuralLoadSingleForce")
                ):
                    for i, attr in enumerate(("ForceX", "ForceY", "ForceZ")):
                        sums[i] += (getattr(load, attr) or 0.0) * force / 1000.0
        name = group.Name or f"#{group.id()}"
        key = name if name_counts[name] == 1 else f"{name} [{group.GlobalId or group.id()}]"
        totals[key] = [round(v, 6) for v in sums]
    return totals


def member_diffs(label: str, ma: dict, mb: dict, tol: float) -> list[dict]:
    """Fields that differ between two curve members."""

    def row(field: str) -> dict:
        return {"member": label, "guid": mb["guid"], "field": field, "before": ma[field], "after": mb[field]}

    diffs = [row(field) for field in ("profile", "material", "releases") if ma[field] != mb[field]]
    la, lb = ma["length_m"], mb["length_m"]
    if (la is None) != (lb is None) or (la is not None and abs(la - lb) > tol):
        diffs.append(row("length_m"))
    elif len(ma["nodes"]) == len(mb["nodes"]) == 2:
        if any(math.dist(p, q) > tol for p, q in zip(ma["nodes"], mb["nodes"], strict=True)):
            diffs.append(row("nodes"))
    return diffs


def compare_group(name: str, before: list[dict], after: list[dict], tol: float) -> list[dict]:
    """Compare members that share a name (or have none): by GlobalId, then as a multiset."""
    diffs = []
    by_guid = {m["guid"]: m for m in after}
    rest_before, rest_after = [], list(after)
    for ma in before:
        mb = by_guid.pop(ma["guid"], None)
        if mb is None:
            rest_before.append(ma)
        else:
            rest_after.remove(mb)
            diffs.extend(member_diffs(f"{name} [{mb['guid']}]", ma, mb, tol))
    left_before = []
    for ma in rest_before:
        twin = next((mb for mb in rest_after if not member_diffs(name, ma, mb, tol)), None)
        if twin is None:
            left_before.append(ma)
        else:
            rest_after.remove(twin)
    if left_before or rest_after:
        fields = ("guid", "profile", "material", "length_m", "nodes", "releases")
        diffs.append(
            {
                "member": name,
                "guid": None,
                "guids": [m["guid"] for m in rest_after],
                "field": NO_EQUAL,
                "before": [{f: m[f] for f in fields} for m in left_before],
                "after": [{f: m[f] for f in fields} for m in rest_after],
            }
        )
    return diffs


def group_by_name(members: dict[str, dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = {}
    for member in members.values():
        groups.setdefault(member["name"], []).append(member)
    return groups


def not_compared(a: dict, b: dict) -> dict[str, int]:
    """What --deep leaves out: the larger number of the two files, per kind."""

    def larger(*entities: str) -> int:
        return max(sum(r["counts"].get(e, 0) for e in entities) for r in (a, b))

    bare = [
        sum(not (m["profile"] or m["material"] or m["length_m"] is not None) for m in r["members"].values())
        for r in (a, b)
    ]
    out = {
        BARE: max(bare),
        "surface members": larger("IfcStructuralSurfaceMember"),
        "curve and surface actions": larger("IfcStructuralCurveAction", "IfcStructuralSurfaceAction"),
    }
    return {k: v for k, v in out.items() if v}


def deep_compare(a: dict, b: dict, tol: float, load_tol: float) -> list[dict]:
    """Field-by-field differences of members found in both files, and of load totals."""
    diffs = []
    groups_a, groups_b = group_by_name(a["members"]), group_by_name(b["members"])
    for name in sorted(set(groups_a) & set(groups_b)):
        before, after = groups_a[name], groups_b[name]
        if len(before) == len(after) == 1 and name != UNNAMED:
            diffs.extend(member_diffs(name, before[0], after[0], tol))
        else:
            diffs.extend(compare_group(name, before, after, tol))
    for group in sorted(set(a["loads"]) | set(b["loads"])):
        ta, tb = a["loads"].get(group), b["loads"].get(group)
        if ta is None or tb is None:
            changed = True
        else:
            scale = max(1e-9, max(abs(v) for v in ta + tb))
            changed = any(abs(x - y) > load_tol * scale for x, y in zip(ta, tb, strict=True))
        if changed:
            diffs.append(
                {
                    "member": None,
                    "guid": None,
                    "field": f"point loads {group} (kN)",
                    "before": ta,
                    "after": tb,
                }
            )
    return diffs


def count(path: Path, deep: bool = False) -> dict:
    model = open_model(path)
    counts: dict[str, int] = {}
    for entity in ENTITIES:
        try:
            counts[entity] = len(model.by_type(entity, include_subtypes=False))
        except RuntimeError:  # entity not in this schema (IfcStructuralLoadCase in IFC2X3)
            counts[entity] = 0
    for group in model.by_type("IfcStructuralLoadGroup", include_subtypes=True):
        kind = str(group.PredefinedType or "NOTDEFINED")
        counts[f"IfcStructuralLoadGroup.{kind}"] = counts.get(f"IfcStructuralLoadGroup.{kind}", 0) + 1
    names = sorted({e.Name for cls in MEMBERS for e in model.by_type(cls) if e.Name})
    result = {"file": str(path), "schema": model.schema, "counts": counts, "member_names": names}
    if deep:
        result["members"] = member_details(model)
        result["loads"] = load_totals(model)
    return result


def describe(d: dict) -> str:
    """One line per difference; members without an equal show section, material and length."""

    def text(value):
        if d["field"] != NO_EQUAL:
            return value
        return [
            f"{'+'.join(m['profile']) or '-'} {'+'.join(m['material']) or '-'} {m['length_m'] or '-'}"
            for m in value
        ]

    return f"{d['member'] or 'loads'}: {d['field']} {text(d['before'])} -> {text(d['after'])}"


def as_issues(diff: dict, deep: list[dict]) -> dict:
    """bim-skills/issues@1 from a comparison: one issue per changed count, member or field."""
    items = []
    for k, v in diff["changed"].items():
        items.append((f"count|{k}", f"{k}: {v['before']} -> {v['after']}", None, "data"))
    for label in ("members_only_before", "members_only_after"):
        for name in diff[label]:
            items.append((f"{label}|{name}", f"{name}: {label.replace('_', ' ')}", None, "data"))
    for d in deep:
        items.append(
            (
                f"deep|{d['member']}|{d['field']}",
                describe(d),
                d.get("guids") or d["guid"],
                "geometry" if d["field"] in ("length_m", "nodes") else "data",
            )
        )
    names = f"{Path(diff['before']).name} -> {Path(diff['after']).name}"
    issues = []
    for key, title, guids, category in items:
        guids = [guids] if isinstance(guids, str) else guids or []
        issues.append(
            {
                "id": f"STR-{len(issues) + 1:04d}",
                "title": title,
                "description": f"Structural exchange {names}",
                "category": category,
                "severity": "major",
                "status": "open",
                "elements": [{"guid": g, "model": Path(diff["after"]).name} for g in guids],
                "labels": ["STR", "exchange"],
                "assigned_to": None,
                "data": {"key": hashlib.sha1(f"structural_counts|{key}".encode()).hexdigest()[:12]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "analysis/structural-analysis-exchange",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [Path(diff["before"]).name, Path(diff["after"]).name],
        "issues": issues,
    }


def compare(a: dict, b: dict) -> dict:
    keys = sorted(set(a["counts"]) | set(b["counts"]))
    changed = {
        k: {"before": a["counts"].get(k, 0), "after": b["counts"].get(k, 0)}
        for k in keys
        if a["counts"].get(k, 0) != b["counts"].get(k, 0)
    }
    names_a, names_b = set(a["member_names"]), set(b["member_names"])
    return {
        "before": a["file"],
        "after": b["file"],
        "changed": changed,
        "members_only_before": sorted(names_a - names_b),
        "members_only_after": sorted(names_b - names_a),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path, help="IFC file (before the exchange)")
    parser.add_argument("other", type=Path, nargs="?", help="IFC file after the exchange")
    parser.add_argument("--deep", action="store_true", help="also compare sections, materials, nodes, loads")
    parser.add_argument("--tol", type=float, default=0.01, help="length and node tolerance, m")
    parser.add_argument("--load-tol", type=float, default=0.001, help="relative tolerance on load totals")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if (args.deep or args.format == "issues") and not args.other:
        print("error: --deep and --format issues compare two files", file=sys.stderr)
        return 2
    if args.tol < 0 or args.load_tol < 0:
        print("error: tolerances must not be negative", file=sys.stderr)
        return 2
    try:
        first = count(args.ifc, args.deep)
        second = count(args.other, args.deep) if args.other else None
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    empty = [r["file"] for r in (first, second) if r and not any(r["counts"].values())]
    for name in empty:
        print(f"warning: {name} has no structural analysis entities", file=sys.stderr)

    if second is None:
        result = {k: v for k, v in first.items() if k != "member_names"}
        result["members_named"] = len(first["member_names"])
        if args.format == "json":
            print(json.dumps(result, indent=2))
        else:
            print(f"{first['file']} ({first['schema']})")
            for k, v in first["counts"].items():
                if v:
                    print(f"  {k}: {v}")
        return 1 if empty else 0

    diff = compare(first, second)
    deep = deep_compare(first, second, args.tol, args.load_tol) if args.deep else []
    skipped = not_compared(first, second) if args.deep else {}
    if args.format == "issues":
        print(json.dumps(as_issues(diff, deep), indent=2))
        for what, n in skipped.items():
            print(f"warning: not compared: {n} {what}", file=sys.stderr)
    elif args.format == "json":
        out = {**diff, "counts_before": first["counts"], "counts_after": second["counts"]}
        if args.deep:
            out["deep"] = deep
            out["not_compared"] = skipped
        print(json.dumps(out, indent=2))
    else:
        print(f"{diff['before']} -> {diff['after']}")
        if not diff["changed"]:
            print("  all counts match")
        for k, v in diff["changed"].items():
            print(f"  {k}: {v['before']} -> {v['after']}")
        for label in ("members_only_before", "members_only_after"):
            if diff[label]:
                print(f"  {label.replace('_', ' ')}: {', '.join(diff[label][:20])}")
        for d in deep:
            print(f"  {describe(d)}")
        for what, n in skipped.items():
            print(f"  not compared: {n} {what}")
    differs = diff["changed"] or diff["members_only_before"] or diff["members_only_after"] or deep
    return 1 if differs or empty or BARE in skipped else 0


if __name__ == "__main__":
    sys.exit(main())
