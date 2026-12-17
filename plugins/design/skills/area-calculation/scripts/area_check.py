# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Sum IfcSpace areas per storey and type from an IFC model, and check them.

Reads the area quantity of every IfcSpace (``Qto_SpaceBaseQuantities``, or
``BaseQuantities`` in IFC2X3 exports), converts it to m2 with the file's own AREAUNIT,
and reports totals grouped by storey, by space type, or both.

Only one area basis goes into a total: spaces are filtered on ``PredefinedType``
(IFC4 ``IfcSpaceTypeEnum``: GFA, SPACE, INTERNAL, EXTERNAL, PARKING, ...). By default GFA
spaces are left out when room spaces are present too. Sub-spaces aggregated into another
IfcSpace are left out of the totals (their parent already covers them) and listed as
``nested``.

Findings (exit 1): no IfcSpace at all, spaces without the quantity, net area larger
than gross area, spaces not placed on a storey, GFA and room spaces mixed in one model,
a ``--predefined-type`` filter that matches nothing, and (with ``--expect-total``) a
total that differs from the figure you expect by more than ``--tolerance`` percent.

    uv run scripts/area_check.py model.ifc
    uv run scripts/area_check.py model.ifc --quantity GrossFloorArea --group-by storey+type
    uv run scripts/area_check.py model.ifc --expect-total 18250 --tolerance 0.5 --format json
    uv run scripts/area_check.py model.ifc --predefined-type GFA --quantity GrossFloorArea

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

QTO_SETS = ("Qto_SpaceBaseQuantities", "BaseQuantities")


def _quantities(space) -> dict[str, float]:
    import ifcopenshell.util.element as ue

    qtos = ue.get_psets(space, qtos_only=True)
    for name in QTO_SETS:
        if name in qtos:
            return {k: v for k, v in qtos[name].items() if isinstance(v, (int, float)) and k != "id"}
    return {}


def _storey(space) -> str | None:
    import ifcopenshell.util.element as ue

    parent = ue.get_aggregate(space) or ue.get_container(space)
    while parent is not None and not parent.is_a("IfcBuildingStorey"):
        parent = ue.get_aggregate(parent)
    return (parent.Name or parent.GlobalId) if parent is not None else None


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
) -> dict:
    import ifcopenshell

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

    groups: dict[tuple[str, ...], dict] = defaultdict(lambda: {"spaces": 0, "area_m2": 0.0})
    missing, no_storey, net_gross = [], [], []
    total = 0.0
    for space in spaces:
        label = space.Name or space.GlobalId
        qtys = _quantities(space)
        storey = _storey(space)
        if storey is None:
            no_storey.append(label)
        net, gross = qtys.get("NetFloorArea"), qtys.get("GrossFloorArea")
        if net is not None and gross is not None and net > gross * (1 + 1e-6):
            net_gross.append(f"{label} ({net * area_scale:.2f} > {gross * area_scale:.2f} m2)")
        value = qtys.get(quantity)
        if value is None:
            missing.append(label)
            continue
        area = value * area_scale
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
    for rule, items, text in (
        ("missing-quantity", missing, f"space(s) without {quantity} in {' or '.join(QTO_SETS)}"),
        ("no-storey", no_storey, "space(s) not placed on a storey"),
        ("net-exceeds-gross", net_gross, "space(s) with NetFloorArea larger than GrossFloorArea"),
    ):
        if items:
            shown = ", ".join(items[:10]) + (" ..." if len(items) > 10 else "")
            findings.append({"rule": rule, "detail": f"{len(items)} {text}: {shown}"})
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

    columns = group_by.split("+")
    rows = [
        {**dict(zip(columns, key, strict=True)), "spaces": g["spaces"], "area_m2": round(g["area_m2"], 3)}
        for key, g in sorted(groups.items())
    ]
    return {
        "file": str(path),
        "schema": model.schema,
        "quantity": quantity,
        "area_unit_to_m2": area_scale,
        "predefined_type": predefined_type,
        "spaces": len(spaces),
        "nested": [s.Name or s.GlobalId for s in nested],
        "groups": rows,
        "total_m2": round(total, 3),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", type=Path, help="IFC file")
    parser.add_argument(
        "--quantity",
        default="NetFloorArea",
        help="area quantity to sum: NetFloorArea (default), GrossFloorArea, ...",
    )
    parser.add_argument("--group-by", choices=["storey", "type", "storey+type"], default="storey")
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
    parser.add_argument("--format", choices=["table", "json", "csv"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.model.is_file():
        print(f"error: {args.model} is not an existing file", file=sys.stderr)
        return 2
    if args.type_from not in ("objecttype", "longname", "name") and not (
        args.type_from.startswith("pset:") and "." in args.type_from
    ):
        print(
            "error: --type-from must be objecttype, longname, name or pset:Pset_Name.Property",
            file=sys.stderr,
        )
        return 2
    try:
        info = check(
            args.model,
            args.quantity,
            args.group_by,
            args.type_from,
            args.expect_total,
            args.tolerance,
            args.predefined_type,
        )
    except Exception as exc:  # ifcopenshell raises plain errors on unreadable files
        print(f"error: cannot read {args.model}: {exc}", file=sys.stderr)
        return 2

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
        print(f"Findings ({len(info['findings'])})")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
