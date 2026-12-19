# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Sum IfcSpace areas per storey and type from an IFC model, and check them.

Reads the area quantity of every IfcSpace (``Qto_SpaceBaseQuantities``, or
``BaseQuantities`` in IFC2X3 exports), converts it to m2 with the quantity's own ``Unit``
or else the file's AREAUNIT, and reports totals grouped by storey (in elevation order), by
space type, or both. Storeys are kept apart by entity, not by name: when two buildings both
have a "Level 1" the rows read ``Tower A / Level 1`` and ``Tower B / Level 1``.
With ``--from-geometry`` a space without the quantity is measured from its body geometry
instead (plan footprint area, so gross of the space solid, not a net area to any standard);
the output says how many spaces came from each source.

Only one area basis goes into a total: spaces are filtered on ``PredefinedType``
(IFC4 ``IfcSpaceTypeEnum``: GFA, SPACE, INTERNAL, EXTERNAL, PARKING, ...). By default GFA
spaces are left out when room spaces are present too. Sub-spaces aggregated into another
IfcSpace are left out of the totals (their parent already covers them) and listed as
``nested``.

Findings (exit 1): no IfcSpace at all, spaces without the quantity or with an area of zero
or less, net area larger than gross area, spaces not placed on a storey, GFA and room spaces
mixed in one model, a ``--predefined-type`` filter that matches nothing, and (with
``--expect-total``) a total that differs from the figure you expect by more than
``--tolerance`` percent,
and (with ``--compare``) a group whose area moved by more than ``--compare-abs`` m2 plus
``--tolerance`` percent since a previous JSON run. ``--compare`` needs the same quantity,
grouping and ``predefined_type`` as the previous JSON (it stores ``group_by``), and the same
``--type-from`` when grouping by type; a different basis exits 2 instead of reporting false changes.

The script only adds up what is in the file: it does not re-measure boundaries to a
standard, find overlaps or gaps, or know which measurement standard the exporter used.

    uv run scripts/area_check.py model.ifc
    uv run scripts/area_check.py model.ifc --quantity GrossFloorArea --group-by storey+type
    uv run scripts/area_check.py model.ifc --expect-total 18250 --tolerance 0.5 --format json
    uv run scripts/area_check.py model.ifc --predefined-type GFA --quantity GrossFloorArea
    uv run scripts/area_check.py model.ifc --from-geometry --format issues > area-issues.json
    uv run scripts/area_check.py model.ifc --format json > issue-P02.json
    uv run scripts/area_check.py model-P03.ifc --compare issue-P02.json --compare-abs 1

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

QTO_SETS = ("Qto_SpaceBaseQuantities", "BaseQuantities")
SOURCE = "design/area-calculation"
SEVERITY = {
    "no-spaces": "major",
    "missing-quantity": "major",
    "non-positive-area": "major",
    "net-exceeds-gross": "major",
    "no-storey": "minor",
    "mixed-space-types": "minor",
    "no-matching-spaces": "minor",
    "total-mismatch": "major",
    "changed-since-previous": "info",
    "geometry-failed": "minor",
}


def _quantities(space, default_scale: float) -> dict[str, float]:
    """Area quantities of the space in m2, each converted with its own Unit when it has one."""
    for rel in getattr(space, "IsDefinedBy", None) or []:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        qto = rel.RelatingPropertyDefinition
        if not qto.is_a("IfcElementQuantity") or qto.Name not in QTO_SETS:
            continue
        found: dict[str, float] = {}
        for q in qto.Quantities or []:
            if q.is_a("IfcQuantityArea") and q.AreaValue is not None:
                scale = unit_to_si(q.Unit) if q.Unit is not None else default_scale
                found[q.Name] = float(q.AreaValue) * scale
        if found:
            return found
    return {}


def _storey_entity(space):
    import ifcopenshell.util.element as ue

    parent = ue.get_aggregate(space) or ue.get_container(space)
    while parent is not None and not parent.is_a("IfcBuildingStorey"):
        parent = ue.get_aggregate(parent)
    return parent


def storey_labels(model) -> dict[int, str]:
    """Label per storey entity id: its name, with the building when the name is not unique.

    Two buildings in one file often both have a "Level 1"; their areas must not be added up.
    A name used twice in one building gets the GlobalId as well.
    """
    import ifcopenshell.util.element as ue

    def building(storey) -> str:
        parent = ue.get_aggregate(storey)
        while parent is not None and not parent.is_a("IfcBuilding"):
            parent = ue.get_aggregate(parent)
        return (parent.Name or parent.GlobalId).strip() if parent is not None else "(no building)"

    storeys = model.by_type("IfcBuildingStorey")
    labels = {s.id(): (s.Name or s.GlobalId).strip() for s in storeys}
    names = Counter(labels.values())
    for s in storeys:
        if names[labels[s.id()]] > 1:
            labels[s.id()] = f"{building(s)} / {labels[s.id()]}"
    names = Counter(labels.values())
    for s in storeys:
        if names[labels[s.id()]] > 1:
            labels[s.id()] += f" [{s.GlobalId}]"
    return labels


def _footprint_m2(space, settings) -> float | None:
    """Plan footprint area of the space body in m2 (None when it has no usable geometry)."""
    import ifcopenshell.geom
    import ifcopenshell.util.shape as us

    try:
        shape = ifcopenshell.geom.create_shape(settings, space)
    except Exception:  # no representation, or the kernel could not build it
        return None
    area = us.get_footprint_area(shape.geometry)
    return float(area) if area and area > 0 else None


def _key(*parts: object) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def _parent_space(space):
    import ifcopenshell.util.element as ue

    parent = ue.get_aggregate(space)
    return parent if parent is not None and parent.is_a("IfcSpace") else None


def _predefined(space) -> str:
    import ifcopenshell.util.element as ue

    value = ue.get_predefined_type(space)
    return str(value).upper() if value else "(none)"


def _space_type(space, type_from: str) -> str:
    import ifcopenshell.util.element as ue

    if type_from.startswith("pset:"):
        pset, _, prop = type_from[5:].partition(".")
        value = ue.get_psets(space).get(pset, {}).get(prop)
    elif type_from == "longname":
        value = space.LongName
    elif type_from == "name":
        value = space.Name
    else:
        value = space.ObjectType or getattr(space, "PredefinedType", None)
    return str(value) if value not in (None, "") else "(none)"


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


def check(
    path: Path,
    quantity: str,
    group_by: str,
    type_from: str,
    expect_total: float | None,
    tolerance: float,
    predefined_type: str = "auto",
    *,
    model=None,
    from_geometry: bool = False,
    previous: dict | None = None,
    compare_abs: float = 1.0,
) -> dict:
    import ifcopenshell

    if model is None:
        model = ifcopenshell.open(str(path))
    area_scale = project_unit_scale(model, "AREAUNIT")
    all_spaces = model.by_type("IfcSpace")
    findings: list[dict] = []

    nested = [s for s in all_spaces if _parent_space(s) is not None]
    top = [s for s in all_spaces if _parent_space(s) is None]
    kinds = {_predefined(s) for s in top}
    if predefined_type == "auto":
        if "GFA" in kinds and kinds - {"GFA"}:
            findings.append(
                {
                    "rule": "mixed-space-types",
                    "detail": "the model has GFA spaces and room spaces; GFA spaces were left out "
                    "of the total (use --predefined-type GFA or --predefined-type all to change)",
                }
            )
            spaces = [s for s in top if _predefined(s) != "GFA"]
        else:
            spaces = top
    elif predefined_type.lower() == "all":
        spaces = top
    else:
        wanted = {t.strip().upper() for t in predefined_type.split(",") if t.strip()}
        spaces = [s for s in top if _predefined(s) in wanted]
        if top and not spaces:
            findings.append(
                {
                    "rule": "no-matching-spaces",
                    "detail": f"no IfcSpace has PredefinedType {', '.join(sorted(wanted))}; "
                    f"found {', '.join(sorted(kinds))}",
                }
            )

    settings = None
    if from_geometry:
        import ifcopenshell.geom

        settings = ifcopenshell.geom.settings()
    groups: dict[tuple[str, ...], dict] = defaultdict(lambda: {"spaces": 0, "area_m2": 0.0})
    missing, no_storey, net_gross, geom_failed, non_positive = [], [], [], [], []
    sources = {"quantity": 0, "geometry": 0}
    labels = storey_labels(model)
    storey_order: dict[str, tuple[float, str]] = {}
    total = 0.0
    for space in spaces:
        qtys = _quantities(space, area_scale)
        storey_entity = _storey_entity(space)
        storey = labels[storey_entity.id()] if storey_entity is not None else None
        if storey is None:
            no_storey.append(space)
        else:
            elevation = getattr(storey_entity, "Elevation", None)
            storey_order[storey] = (float(elevation) if elevation is not None else float("inf"), storey)
        net, gross = qtys.get("NetFloorArea"), qtys.get("GrossFloorArea")
        if net is not None and gross is not None and net > gross * (1 + 1e-6):
            net_gross.append((space, f"{net:.2f} > {gross:.2f} m2"))
        area = qtys.get(quantity)
        if area is not None:
            sources["quantity"] += 1
        elif settings is not None:
            area = _footprint_m2(space, settings)
            if area is None:
                geom_failed.append(space)
            else:
                sources["geometry"] += 1
        if area is None:
            if space not in geom_failed:
                missing.append(space)
            continue
        if area <= 0:
            non_positive.append((space, f"{area:.2f} m2"))
        total += area
        key = {
            "storey": (storey or "(no storey)",),
            "type": (_space_type(space, type_from),),
            "storey+type": (storey or "(no storey)", _space_type(space, type_from)),
        }[group_by]
        groups[key]["spaces"] += 1
        groups[key]["area_m2"] += area

    if not all_spaces:
        findings.append({"rule": "no-spaces", "detail": "the model has no IfcSpace; nothing to measure"})
    per_space = (
        (
            "missing-quantity",
            [(s, "") for s in missing],
            f"space(s) without {quantity} in {' or '.join(QTO_SETS)}",
        ),
        (
            "geometry-failed",
            [(s, "") for s in geom_failed],
            f"space(s) without {quantity} and without usable body geometry",
        ),
        ("non-positive-area", non_positive, f"space(s) with {quantity} of zero or less"),
        ("no-storey", [(s, "") for s in no_storey], "space(s) not placed on a storey"),
        ("net-exceeds-gross", net_gross, "space(s) with NetFloorArea larger than GrossFloorArea"),
    )
    for rule, items, text in per_space:
        if items:
            labels = [(s.Name or s.GlobalId) + (f" ({extra})" if extra else "") for s, extra in items]
            shown = ", ".join(labels[:10]) + (" ..." if len(labels) > 10 else "")
            findings.append(
                {
                    "rule": rule,
                    "detail": f"{len(items)} {text}: {shown}",
                    "spaces": [{"guid": s.GlobalId, "name": s.Name, "note": extra} for s, extra in items],
                }
            )
    if expect_total is not None:
        diff = total - expect_total
        if abs(diff) > abs(expect_total) * tolerance / 100:
            findings.append(
                {
                    "rule": "total-mismatch",
                    "detail": f"total {total:.2f} m2 differs from expected {expect_total:.2f} m2 "
                    f"by {diff:+.2f} m2 (tolerance {tolerance}%)",
                }
            )

    def order(item: tuple[tuple[str, ...], dict]) -> tuple:
        key = item[0]
        if group_by == "type":
            return key
        return (*storey_order.get(key[0], (float("inf"), key[0])), *key[1:])

    columns = group_by.split("+")
    rows = [
        {**dict(zip(columns, key, strict=True)), "spaces": g["spaces"], "area_m2": round(g["area_m2"], 3)}
        for key, g in sorted(groups.items(), key=order)
    ]
    changes: list[dict] = []
    if previous is not None:

        def label_of(row: dict) -> str:
            return " / ".join(str(row.get(c, "")) for c in columns)

        before = {label_of(r): float(r.get("area_m2", 0.0)) for r in previous.get("groups", [])}
        now = {label_of(r): r["area_m2"] for r in rows}
        for label in [*now, *(k for k in before if k not in now)]:
            old, new = before.get(label, 0.0), now.get(label, 0.0)
            if abs(new - old) > compare_abs + abs(old) * tolerance / 100:
                changes.append(
                    {"group": label, "previous_m2": old, "current_m2": new, "diff_m2": round(new - old, 3)}
                )
        if changes:
            shown = ", ".join(f"{c['group']} {c['diff_m2']:+.2f} m2" for c in changes[:10])
            findings.append(
                {
                    "rule": "changed-since-previous",
                    "detail": f"{len(changes)} group(s) moved more than {compare_abs} m2 + {tolerance}% "
                    f"since the previous run: {shown}",
                }
            )
    return {
        "file": str(path),
        "schema": model.schema,
        "quantity": quantity,
        "group_by": group_by,
        "type_from": type_from,
        "area_unit_to_m2": area_scale,
        "predefined_type": predefined_type,
        "spaces": len(spaces),
        "nested": [s.Name or s.GlobalId for s in nested],
        "sources": sources,
        "groups": rows,
        "total_m2": round(total, 3),
        "changes": changes,
        "findings": findings,
    }


def to_issues(info: dict) -> dict:
    """issues@1 document: one issue per space for per-space findings, one per model-level finding."""
    issues: list[dict] = []
    model_name = Path(info["file"]).name
    for finding in info["findings"]:
        rule = finding["rule"]
        common = {
            "category": "data",
            "severity": SEVERITY.get(rule, "minor"),
            "status": "open",
            "labels": ["AREA"],
            "assigned_to": None,
        }
        for space in finding.get("spaces") or []:
            name = space["name"] or space["guid"]
            note = f" ({space['note']})" if space["note"] else ""
            issues.append(
                {
                    "title": f"IfcSpace {name}: {rule}",
                    "description": f"{rule}{note}; quantity {info['quantity']}",
                    **common,
                    "elements": [
                        {
                            "guid": space["guid"],
                            "ifc_class": "IfcSpace",
                            "name": space["name"],
                            "model": model_name,
                        }
                    ],
                    "data": {"key": _key(rule, info["quantity"], space["guid"]), "rule": rule},
                }
            )
        if not finding.get("spaces"):
            issues.append(
                {
                    "title": f"Area check: {rule}",
                    "description": finding["detail"],
                    **common,
                    "elements": [],
                    "data": {"key": _key(rule, info["quantity"], model_name), "rule": rule},
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [model_name],
        "issues": [{"id": f"AREA-{n:04d}", **issue} for n, issue in enumerate(issues, 1)],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("model", type=Path, help="IFC file")
    parser.add_argument(
        "--quantity",
        default="NetFloorArea",
        help="area quantity to sum: NetFloorArea (default), GrossFloorArea, ...",
    )
    parser.add_argument(
        "--group-by",
        choices=["storey", "type", "storey+type"],
        default="storey",
        help="group totals by storey (elevation order, default), by space type, or both",
    )
    parser.add_argument(
        "--type-from",
        default="objecttype",
        help="space type: objecttype (default), longname, name, or pset:Pset_Name.Property",
    )
    parser.add_argument(
        "--predefined-type",
        default="auto",
        metavar="TYPES",
        help="IfcSpace PredefinedType(s) to sum, comma separated (GFA, SPACE, INTERNAL, ...), "
        "'all', or 'auto' (default: leave GFA out when room spaces are present too)",
    )
    parser.add_argument("--expect-total", type=float, metavar="M2", help="total you expect, in m2")
    parser.add_argument(
        "--tolerance", type=float, default=0.5, help="percent for --expect-total (default 0.5)"
    )
    parser.add_argument(
        "--from-geometry",
        action="store_true",
        help="measure spaces without the quantity from their body geometry (plan footprint)",
    )
    parser.add_argument(
        "--compare", type=Path, metavar="JSON", help="a previous --format json output to compare groups with"
    )
    parser.add_argument(
        "--compare-abs",
        type=float,
        default=1.0,
        metavar="M2",
        help="absolute allowance per group for --compare, added to --tolerance percent (default 1)",
    )
    parser.add_argument(
        "--format",
        choices=["table", "json", "csv", "issues"],
        default="table",
        help="table (default), json, csv (groups), or issues (bim-skills/issues@1 for bcf-workflow)",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.model.is_file():
        print(f"error: {args.model} is not an existing file", file=sys.stderr)
        return 2
    for name in ("expect_total", "tolerance", "compare_abs"):
        value = getattr(args, name)
        if value is not None and (not math.isfinite(value) or value < 0):
            print(f"error: --{name.replace('_', '-')} must be a number of 0 or more", file=sys.stderr)
            return 2
    if args.type_from not in ("objecttype", "longname", "name") and not (
        args.type_from.startswith("pset:") and "." in args.type_from
    ):
        print(
            "error: --type-from must be objecttype, longname, name or pset:Pset_Name.Property",
            file=sys.stderr,
        )
        return 2
    previous = None
    if args.compare is not None:
        try:
            previous = json.loads(_read_text(args.compare))
            if not isinstance(previous, dict) or not isinstance(previous.get("groups"), list):
                raise ValueError("no 'groups' list (use a --format json output of this script)")
            for row in previous["groups"]:
                if not math.isfinite(float(row["area_m2"])):
                    raise ValueError(f"group without a usable area_m2: {row}")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"error: cannot use --compare {args.compare}: {exc}", file=sys.stderr)
            return 2
        mismatches = []
        if previous.get("quantity") != args.quantity:
            mismatches.append(f"quantity {previous.get('quantity')!r} vs {args.quantity!r}")
        if previous.get("predefined_type") != args.predefined_type:
            mismatches.append(
                f"predefined_type {previous.get('predefined_type')!r} vs {args.predefined_type!r}"
            )
        prev_group = previous.get("group_by")
        if prev_group is None:
            mismatches.append("the previous JSON has no group_by (regenerate it without --compare)")
        elif prev_group != args.group_by:
            mismatches.append(f"group_by {prev_group!r} vs {args.group_by!r}")
        if "type" in args.group_by:
            prev_type = previous.get("type_from")
            if prev_type is None:
                mismatches.append("the previous JSON has no type_from (regenerate it without --compare)")
            elif prev_type != args.type_from:
                mismatches.append(f"type_from {prev_type!r} vs {args.type_from!r}")
        if (previous.get("sources") or {}).get("geometry") and not args.from_geometry:
            mismatches.append("the previous run measured spaces with --from-geometry, this one does not")
        if mismatches:
            print(
                f"error: --compare needs the same basis as the previous run: {'; '.join(mismatches)}",
                file=sys.stderr,
            )
            return 2
    import ifcopenshell

    try:
        model = ifcopenshell.open(str(args.model))
    except Exception as exc:  # ifcopenshell raises plain errors on unreadable files
        print(f"error: cannot read {args.model}: {exc}", file=sys.stderr)
        return 2
    if previous is not None and "type_from" not in previous and "storey" in args.group_by:
        names = Counter((s.Name or s.GlobalId).strip() for s in model.by_type("IfcBuildingStorey"))
        repeated = sorted(name for name, n in names.items() if n > 1)
        if repeated:
            print(
                f"error: --compare {args.compare} comes from an older version that added up storeys "
                f"with the same name ({', '.join(repeated[:5])}); regenerate it from the previous model",
                file=sys.stderr,
            )
            return 2
    # Only opening the file is guarded: a bug in the check itself must not look like bad input.
    info = check(
        args.model,
        args.quantity,
        args.group_by,
        args.type_from,
        args.expect_total,
        args.tolerance,
        args.predefined_type,
        model=model,
        from_geometry=args.from_geometry,
        previous=previous,
        compare_abs=args.compare_abs,
    )

    for finding in info["findings"]:
        print(f"[{finding['rule']}] {finding['detail']}", file=sys.stderr)
    if info["nested"]:
        shown = ", ".join(info["nested"][:10]) + (" ..." if len(info["nested"]) > 10 else "")
        print(
            f"note: {len(info['nested'])} nested sub-space(s) left out of the totals: {shown}",
            file=sys.stderr,
        )
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(info), indent=2, ensure_ascii=False))
    elif args.format == "csv":
        columns = list(info["groups"][0]) if info["groups"] else ["group", "spaces", "area_m2"]
        writer = csv.DictWriter(sys.stdout, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(info["groups"])
    else:
        print(f"File: {info['file']} ({info['schema']}), {info['spaces']} spaces, {info['quantity']} in m2")
        for row in info["groups"]:
            label = " / ".join(str(v) for k, v in row.items() if k not in ("spaces", "area_m2"))
            print(f"  {label:<40} {row['spaces']:>5}  {row['area_m2']:>12.2f}")
        print(f"  {'Total':<40} {'':>5}  {info['total_m2']:>12.2f}")
        if info["sources"]["geometry"]:
            print(f"  ({info['sources']['geometry']} space(s) measured from geometry, plan footprint)")
        print(f"Findings ({len(info['findings'])})")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
