# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Occupant load and capacity-based egress width per space and storey, from IFC spaces
and factors YOU supply from the code.

Egress steps 1, 2 and 4 of the building-codes skill, repeated on every project: occupant
load = area / area per person (or a fixed number of occupants), summed per storey, and
required width = load x width per person, not below a minimum width. The script holds no
code values at all: every factor comes from ``--factors``, a CSV you fill from the code
text, one row per use:

    use,area_per_person_m2,width_per_person_mm,min_width_mm,quantity,clause
    Office,<A>,<W>,<M>,NetFloorArea,"<code> <edition> cl. x.y"
    Assembly,<A>,<W>,<M>,GrossFloorArea,"<code> <edition> cl. x.z"

where <A>, <W> and <M> are the numbers read from the cited clause (the skill's
``assets/egress_factors_template.csv`` has the header).

``quantity`` (optional) is the space area quantity the code measures for that use
(NetFloorArea or GrossFloorArea, default ``--quantity``). ``fixed_occupants`` may replace
``area_per_person_m2`` for fixed-seat uses (the space's own value, ``--fixed-from``, wins).

The space use is read with ``--use-from`` (objecttype, longname, name or
pset:Pset_Name.Property). Areas use ``Qto_SpaceBaseQuantities`` (``BaseQuantities`` in
IFC2X3), converted with the quantity's own unit or the file's AREAUNIT.

Only one area basis is summed: sub-spaces aggregated into another IfcSpace are left out
(listed as ``nested``), and by default GFA spaces are left out when room spaces are present
too (finding ``mixed-space-types``; choose ``--predefined-type GFA``, ``all`` or a list).
This is the same rule as ``area_check.py`` in the area-calculation skill.

Storeys are kept apart by entity, not by name: when two buildings both have a "Level 1" the
rows read ``Tower A / Level 1`` and ``Tower B / Level 1``.

A factors file with the same use twice, a value that is not a number, or a negative or
infinite one is rejected (exit 2).

Findings (exit 1): a space use with no row in the factors file, a space without the area
quantity or with an area of zero or less, a ``--fixed-from`` value that is not a number of
people (``bad-fixed-occupants``), no IfcSpace at all, mixed GFA/room spaces, a
``--predefined-type`` filter that matches nothing. A space with a finding is not in the
storey load. Results are a screening aid for the code-analysis sheet: exit
distribution, converging routes, travel distance and the code's rounding rules still need
the designer.

    uv run scripts/egress_calc.py model.ifc --factors factors.csv
    uv run scripts/egress_calc.py model.ifc --factors factors.csv \\
        --use-from pset:Pset_SpaceOccupancyRequirements.OccupancyType
    uv run scripts/egress_calc.py model.ifc --factors factors.csv --format issues > egress-issues.json

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

QTO_SETS = ("Qto_SpaceBaseQuantities", "BaseQuantities")
SOURCE = "design/building-codes"


def unit_to_si(unit) -> float:
    """SI factor (m, m2, m3, kg) of one IFC named unit; copied from qto_from_ifc.py."""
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


def _norm(text: object) -> str:
    return unicodedata.normalize("NFC", str(text)).strip()


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def _num(row: dict, key: str, where: str) -> float | None:
    value = (row.get(key) or "").strip()
    if not value:
        return None
    try:
        number = float(value)
    except ValueError:
        number = math.nan
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{where}: {key} must be a number of 0 or more, not {value!r}")
    return number


def _occupants(value: object) -> float | None:
    """A fixed occupant number from a space property; None when it is not one."""
    if isinstance(value, bool):
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def load_factors(path: Path) -> dict[str, dict]:
    reader = csv.DictReader(io.StringIO(_read_text(path)))
    fields = {(f or "").strip() for f in reader.fieldnames or []}
    if "use" not in fields or "width_per_person_mm" not in fields:
        raise ValueError(
            "factors CSV needs columns use, width_per_person_mm and area_per_person_m2 or fixed_occupants"
        )
    factors = {}
    for n, raw in enumerate(reader, 2):
        row = {(k or "").strip(): v for k, v in raw.items()}
        use = _norm(row.get("use", ""))
        if not use:
            if any(isinstance(v, str) and v.strip() for v in row.values()):
                raise ValueError(f"line {n}: the row has values but no use")
            continue
        where = f"line {n} ({use})"
        if use.casefold() in factors:
            raise ValueError(f"{where}: this use is listed twice; keep one row per use")
        per_person, fixed = _num(row, "area_per_person_m2", where), _num(row, "fixed_occupants", where)
        width = _num(row, "width_per_person_mm", where)
        if (
            width is None
            or (per_person is None and fixed is None)
            or (per_person is not None and per_person <= 0)
        ):
            raise ValueError(
                f"{where}: need width_per_person_mm and a positive area_per_person_m2 or fixed_occupants"
            )
        factors[use.casefold()] = {
            "use": use,
            "area_per_person_m2": per_person,
            "fixed_occupants": fixed,
            "width_per_person_mm": width,
            "min_width_mm": _num(row, "min_width_mm", where) or 0.0,
            "quantity": (row.get("quantity") or "").strip() or None,
            "clause": (row.get("clause") or "").strip(),
        }
    if not factors:
        raise ValueError("factors CSV has no rows")
    return factors


def _areas(space, default_scale: float) -> dict[str, float]:
    for rel in getattr(space, "IsDefinedBy", None) or []:
        if not rel.is_a("IfcRelDefinesByProperties"):
            continue
        qto = rel.RelatingPropertyDefinition
        if not qto.is_a("IfcElementQuantity") or qto.Name not in QTO_SETS:
            continue
        found = {
            q.Name: float(q.AreaValue) * (unit_to_si(q.Unit) if q.Unit is not None else default_scale)
            for q in qto.Quantities or []
            if q.is_a("IfcQuantityArea") and q.AreaValue is not None
        }
        if found:
            return found
    return {}


def _read_field(space, spec: str):
    import ifcopenshell.util.element as ue

    if spec.startswith("pset:"):
        pset, _, prop = spec[5:].partition(".")
        return ue.get_psets(space).get(pset, {}).get(prop)
    return {"objecttype": space.ObjectType, "longname": space.LongName, "name": space.Name}[spec]


def _storey(space):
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


def _parent_space(space):
    """The IfcSpace this space is aggregated into, if any."""
    import ifcopenshell.util.element as ue

    parent = ue.get_aggregate(space)
    return parent if parent is not None and parent.is_a("IfcSpace") else None


def _predefined(space) -> str:
    import ifcopenshell.util.element as ue

    value = ue.get_predefined_type(space)
    return str(value).upper() if value else "(none)"


def _key(*parts: object) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def calculate(
    model,
    factors: dict,
    use_from: str,
    quantity: str,
    fixed_from: str | None,
    rounding: str,
    predefined_type: str = "auto",
) -> dict:
    import ifcopenshell.util.unit as uu

    area_unit = uu.get_project_unit(model, "AREAUNIT")
    scale = unit_to_si(area_unit) if area_unit is not None else 1.0
    all_spaces = model.by_type("IfcSpace")
    nested = [s for s in all_spaces if _parent_space(s) is not None]
    top = [s for s in all_spaces if _parent_space(s) is None]
    kinds = {_predefined(s) for s in top}
    rows, findings = [], []
    if predefined_type == "auto":
        if "GFA" in kinds and kinds - {"GFA"}:
            findings.append(
                {
                    "rule": "mixed-space-types",
                    "space": None,
                    "detail": "the model has GFA spaces and room spaces; GFA spaces were left out "
                    "(use --predefined-type GFA, all or a list to change)",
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
                    "space": None,
                    "detail": f"no IfcSpace has PredefinedType {', '.join(sorted(wanted))}; "
                    f"found {', '.join(sorted(kinds))}",
                }
            )
    labels = storey_labels(model)
    storeys: dict[int | None, dict] = defaultdict(
        lambda: {"load": 0.0, "width_mm": 0.0, "elevation": math.inf}
    )
    for space in spaces:
        use_value = _read_field(space, use_from)
        use = _norm(use_value) if use_value not in (None, "") else "(none)"
        storey = _storey(space)
        storey_name = labels[storey.id()] if storey is not None else "(no storey)"
        factor = factors.get(use.casefold())
        if factor is None:
            findings.append(
                {"rule": "missing-factor", "space": space, "detail": f"use '{use}' not in factors"}
            )
            continue
        fixed = _read_field(space, fixed_from) if fixed_from else None
        if fixed not in (None, ""):
            occupants = _occupants(fixed)
            if occupants is None:
                findings.append(
                    {
                        "rule": "bad-fixed-occupants",
                        "space": space,
                        "detail": f"{fixed_from} is {fixed!r}, not a number of people",
                    }
                )
                continue
            load, basis = occupants, "fixed (space)"
        elif factor["area_per_person_m2"] is None:
            load, basis = float(factor["fixed_occupants"]), "fixed (factors)"
        else:
            qname = factor["quantity"] or quantity
            area = _areas(space, scale).get(qname)
            if area is None:
                findings.append({"rule": "missing-area", "space": space, "detail": f"no {qname}"})
                continue
            if area <= 0:
                findings.append(
                    {"rule": "missing-area", "space": space, "detail": f"{qname} is {area:.2f} m2"}
                )
                continue
            load, basis = area / factor["area_per_person_m2"], f"{area:.2f} m2 {qname}"
        if rounding == "up-per-space":
            load = math.ceil(load - 1e-9)
        width = max(load * factor["width_per_person_mm"], factor["min_width_mm"])
        rows.append(
            {
                "storey": storey_name,
                "storey_guid": storey.GlobalId if storey is not None else None,
                "space": space.Name or space.GlobalId,
                "guid": space.GlobalId,
                "use": factor["use"],
                "basis": basis,
                "occupant_load": round(load, 2),
                "required_width_mm": round(width, 1),
                "clause": factor["clause"],
            }
        )
        s = storeys[storey.id() if storey is not None else None]
        s["label"] = storey_name
        s["guid"] = storey.GlobalId if storey is not None else None
        s["load"] += load
        s["width_mm"] += load * factor["width_per_person_mm"]
        if storey is not None and getattr(storey, "Elevation", None) is not None:
            s["elevation"] = float(storey.Elevation)
    if not all_spaces:
        findings.append({"rule": "no-spaces", "space": None, "detail": "the model has no IfcSpace"})
    storey_rows = [
        {
            "storey": v["label"],
            "storey_guid": v["guid"],
            "occupant_load": math.ceil(v["load"] - 1e-9)
            if rounding == "up-per-storey"
            else round(v["load"], 2),
            "capacity_width_mm": round(v["width_mm"], 1),
        }
        for v in sorted(storeys.values(), key=lambda v: (v["elevation"], v["label"]))
    ]
    return {
        "spaces": rows,
        "storeys": storey_rows,
        "nested": [s.Name or s.GlobalId for s in nested],
        "predefined_type": predefined_type,
        "findings": findings,
    }


def to_issues(result: dict, model_name: str) -> dict:
    issues = []
    for n, f in enumerate(result["findings"], 1):
        space = f["space"]
        elements = (
            [{"guid": space.GlobalId, "ifc_class": "IfcSpace", "name": space.Name, "model": model_name}]
            if space is not None
            else []
        )
        issues.append(
            {
                "id": f"EGR-{n:04d}",
                "title": f"IfcSpace {space.Name or space.GlobalId}: {f['rule']}"
                if space
                else f"Egress: {f['rule']}",
                "description": f["detail"],
                "category": "data",
                "severity": "major",
                "status": "open",
                "elements": elements,
                "labels": ["CODE", "EGRESS"],
                "assigned_to": None,
                "data": {"key": _key(f["rule"], space.GlobalId if space else model_name), "rule": f["rule"]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [model_name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n", 1)[0],
        epilog=__doc__.split("\n\n", 1)[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("model", type=Path, help="IFC file with IfcSpace")
    parser.add_argument("--factors", type=Path, required=True, help="CSV of factors you took from the code")
    parser.add_argument(
        "--use-from",
        default="objecttype",
        help="objecttype (default), longname, name or pset:Pset_Name.Property",
    )
    parser.add_argument("--quantity", default="NetFloorArea", help="default area quantity (NetFloorArea)")
    parser.add_argument(
        "--predefined-type",
        default="auto",
        metavar="TYPES",
        help="IfcSpace PredefinedType(s) to include, comma separated (GFA, SPACE, INTERNAL, ...), "
        "'all', or 'auto' (default: leave GFA out when room spaces are present too)",
    )
    parser.add_argument(
        "--fixed-from", metavar="pset:P.Prop", help="space property with a fixed occupant number"
    )
    parser.add_argument(
        "--round",
        dest="rounding",
        choices=["up-per-space", "up-per-storey", "none"],
        default="up-per-space",
        help="rounding of occupant loads; the code decides (default up-per-space)",
    )
    parser.add_argument("--format", choices=["table", "json", "csv", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for spec in filter(None, [args.use_from, args.fixed_from]):
        if spec not in ("objecttype", "longname", "name") and not (spec.startswith("pset:") and "." in spec):
            print(
                f"error: {spec!r} must be objecttype, longname, name or pset:Pset_Name.Property",
                file=sys.stderr,
            )
            return 2
    for path in (args.model, args.factors):
        if not path.is_file():
            print(f"error: {path} is not an existing file", file=sys.stderr)
            return 2
    try:
        factors = load_factors(args.factors)
    except (ValueError, UnicodeDecodeError, csv.Error) as exc:
        print(f"error: cannot use --factors {args.factors}: {exc}", file=sys.stderr)
        return 2
    import ifcopenshell

    try:
        model = ifcopenshell.open(str(args.model))
    except Exception as exc:  # ifcopenshell raises plain errors on unreadable files
        print(f"error: cannot read {args.model}: {exc}", file=sys.stderr)
        return 2
    result = calculate(
        model,
        factors,
        args.use_from,
        args.quantity,
        args.fixed_from,
        args.rounding,
        args.predefined_type,
    )
    for f in result["findings"]:
        name = (f["space"].Name or f["space"].GlobalId) if f["space"] is not None else "-"
        print(f"[{f['rule']}] {name}: {f['detail']}", file=sys.stderr)
    if result["nested"]:
        shown = ", ".join(result["nested"][:10]) + (" ..." if len(result["nested"]) > 10 else "")
        print(
            f"note: {len(result['nested'])} nested sub-space(s) left out of the totals: {shown}",
            file=sys.stderr,
        )
    if args.format == "issues":
        print(json.dumps(to_issues(result, args.model.name), indent=2, ensure_ascii=False))
    elif args.format == "json":
        out = {
            **result,
            "findings": [
                {**f, "space": f["space"].GlobalId if f["space"] else None} for f in result["findings"]
            ],
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
    elif args.format == "csv":
        fields = [
            "storey",
            "space",
            "guid",
            "use",
            "basis",
            "occupant_load",
            "required_width_mm",
            "clause",
            "storey_guid",
        ]
        writer = csv.DictWriter(sys.stdout, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(result["spaces"])
    else:
        print(f"{'Storey':<16} {'Space':<16} {'Use':<14} {'Load':>8} {'Width mm':>9}  Clause")
        for r in result["spaces"]:
            print(
                f"{r['storey']:<16} {r['space']:<16} {r['use']:<14} {r['occupant_load']:>8} "
                f"{r['required_width_mm']:>9}  {r['clause']}"
            )
        print("Per storey (capacity width before exit distribution and minimums):")
        for s in result["storeys"]:
            print(f"  {s['storey']:<30} load {s['occupant_load']:>8}  width {s['capacity_width_mm']:>9} mm")
        print(f"Findings ({len(result['findings'])})")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
