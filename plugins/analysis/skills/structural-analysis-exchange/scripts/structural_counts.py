# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Count the structural analysis entities of an IFC file, or compare two files of an exchange.

Counts analysis models, curve and surface members, point, curve and surface connections
(supports and joints), load groups by type (load cases, combinations), load cases and
actions. With two files (before and after an exchange) it reports every count that
changed, and the member names found in only one file (members without a name are only
counted).

Examples::

    uv run scripts/structural_counts.py analysis.ifc
    uv run scripts/structural_counts.py sent.ifc returned.ifc --format json

Exit codes: 0 counts match (or one file with analysis entities), 1 counts differ or the
file has no structural analysis entities, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import sys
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


def count(path: Path) -> dict:
    import ifcopenshell

    if not path.is_file():
        raise ValueError(f"{path} not found")
    try:
        model = ifcopenshell.open(str(path))
    except Exception as exc:  # ifcopenshell raises several types for unreadable files
        raise ValueError(f"cannot read {path}: {exc}") from None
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
    return {"file": str(path), "schema": model.schema, "counts": counts, "member_names": names}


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
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        first = count(args.ifc)
        second = count(args.other) if args.other else None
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
    if args.format == "json":
        print(
            json.dumps({**diff, "counts_before": first["counts"], "counts_after": second["counts"]}, indent=2)
        )
    else:
        print(f"{diff['before']} -> {diff['after']}")
        if not diff["changed"]:
            print("  all counts match")
        for k, v in diff["changed"].items():
            print(f"  {k}: {v['before']} -> {v['after']}")
        for label in ("members_only_before", "members_only_after"):
            if diff[label]:
                print(f"  {label.replace('_', ' ')}: {', '.join(diff[label][:20])}")
    differs = diff["changed"] or diff["members_only_before"] or diff["members_only_after"]
    return 1 if differs or empty else 0


if __name__ == "__main__":
    sys.exit(main())
