# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Estimate embodied carbon (usually modules A1-A3) of an IFC model from a factor table.

Factors CSV: ``material,unit,factor[,density][,source][,module][,biogenic]``

* ``material``: material name as in the model, case-insensitive; ``*`` and ``?`` wildcards
  allowed (``Concrete C30*``). The first matching pattern wins; when the CSV has a
  ``module`` column, every row with that pattern applies (one row per module).
* ``unit``: ``m3`` (factor x volume), ``kg`` (factor x volume x density, or element weight),
  ``m2`` (factor x area) or ``item`` (factor per element).
* ``factor``: kgCO2e per unit, taken from an EPD or a database, with the ``source`` noted.
* ``module``: life-cycle module of the factor (``A1-A3``, ``A4``, ``A5``, ``C3``...); totals are
  reported per module. ``D``, ``D1`` and ``D2`` rows are reported as ``module_d_kgCO2e``, never in
  the total. An unknown label, or one that mixes D with A-C, is an input error.
* ``biogenic``: biogenic carbon per unit (kgCO2e, usually negative), reported as its own line
  and never added to the total.

Volumes are split between materials by layer thickness (layer sets) or constituent
fraction; an ``m2`` factor takes the whole element area for each layer, and the fraction of
it for a constituent set. Quantities come from the elements' quantity sets (Qto_* sets
first, then other sets such as IFC2X3 ``BaseQuantities``: NetVolume, GrossVolume,
NetSideArea, NetWeight...) and are converted to m3, m2 and kg with the quantity's own unit,
else the file's VOLUMEUNIT, AREAUNIT and MASSUNIT. ``--compute-volume`` falls back to the
volume of the element's body geometry when it has no volume quantity.

Scope: building elements by default. Distribution (MEP), furnishing, transport and
geographic elements are counted when they have a material and a factor, but a gap on them
is listed under ``not_assessed`` (info) instead of being a finding; ``--strict`` makes them
findings. ``--class IfcWall --class IfcSlab`` restricts the run to those classes.

Only leaf elements are counted: an aggregate (IfcCurtainWall, IfcStair, IfcRoof,
IfcElementAssembly...) that is decomposed into parts is skipped and its parts are counted,
so nothing is counted twice. Skipped aggregates are listed under ``aggregates_skipped``.

Findings: no-material, no-factor, no-quantity, and two about the split: ``assumed-split`` (a
constituent set with a missing fraction, a material list, a profile set or layers without
thickness: the volume was divided equally, which is a guess) and ``fraction-sum`` (constituent
fractions that do not add up to 1). Warning ``module-gap`` (does not change the
exit code): a material lacks a module that other materials have, so that module's total
is short. ``by_material`` gives the source of each module (``{"A1-A3": "EPD x", ...}``).
``--elements-csv`` writes one row per element
and material (GlobalId, class, name, material, quantity, unit, kgCO2e) to trace hotspots.

Examples::

    uv run scripts/carbon_from_ifc.py model.ifc factors.csv
    uv run scripts/carbon_from_ifc.py model.ifc factors.csv --floor-area 5400 --format json
    uv run scripts/carbon_from_ifc.py model.ifc factors.csv --compute-volume --elements-csv el.csv
    uv run scripts/carbon_from_ifc.py model.ifc factors.csv --class IfcWall --class IfcSlab

Exit codes: 0 every element was counted, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import json
import math
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

VOLUME = ("NetVolume", "GrossVolume", "Volume")
AREA = ("NetSideArea", "NetArea", "NetFootprintArea", "GrossSideArea", "GrossArea", "Area")
WEIGHT = ("NetWeight", "GrossWeight", "Weight")
UNITS = {"m3", "kg", "m2", "item"}
# Classes outside the building fabric: a gap on them is info unless --strict.
INFO_CLASSES = (
    "IfcDistributionElement",
    "IfcFurnishingElement",
    "IfcTransportElement",
    "IfcGeographicElement",
)
UNIT_TYPE = {
    "IfcQuantityArea": "AREAUNIT",
    "IfcQuantityVolume": "VOLUMEUNIT",
    "IfcQuantityWeight": "MASSUNIT",
}


_STAGE = r"(?:A[0-5](?:\.\d|[AW])?|B[1-8](?:\.\d)?|C[1-4]|[ABC])"
_MODULE_D = r"D[12]?"
MODULE_LABEL = re.compile(rf"{_STAGE}(?:[-+,/&]{_STAGE})*|{_MODULE_D}(?:[-+,/&]{_MODULE_D})*")


def module_label(text: str) -> str:
    """Canonical EN 15978 module label (``a1-a3`` -> ``A1-A3``); ValueError when not one.

    A label that mixes D with A-C is refused: module D is never part of the A-C total.
    """
    label = re.sub(r"\s+", "", text.upper()).replace("\u2013", "-").replace("\u2014", "-")
    label = re.sub(r"^MODULES?", "", label)
    label = re.sub(r"^([ABC])(\d)-(\d)$", r"\1\2-\1\3", label)
    if label in ("", "UNSPECIFIED"):
        return "unspecified"
    if not MODULE_LABEL.fullmatch(label):
        raise ValueError(f"unknown module {text!r} (use A1-A3, A4, B6.1, C3-C4, D, D1 or D2; keep D apart)")
    return label


def is_module_d(label: str) -> bool:
    return label.startswith("D")


def finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{text} is not a finite number")
    return value


def load_factors(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or not {"material", "unit", "factor"} <= set(rows[0]):
        raise ValueError("factors CSV needs the columns material, unit, factor")
    factors = []
    seen: set[tuple[str, str]] = set()
    for i, row in enumerate(rows, start=2):
        unit = (row["unit"] or "").strip().lower()
        if unit not in UNITS:
            raise ValueError(f"line {i}: unit must be one of {', '.join(sorted(UNITS))}")
        pattern = (row["material"] or "").strip().lower()
        try:
            module = module_label(row.get("module") or "")
        except ValueError as exc:
            raise ValueError(f"line {i}: {exc}") from None
        if (pattern, module) in seen:
            raise ValueError(f"line {i}: {pattern!r} has two factors for module {module}")
        seen.add((pattern, module))
        try:
            density = (row.get("density") or "").strip()
            biogenic = (row.get("biogenic") or "").strip()
            factors.append(
                {
                    "pattern": pattern,
                    "unit": unit,
                    "factor": finite(row["factor"]),
                    "density": finite(density) if density else None,
                    "source": (row.get("source") or "").strip(),
                    "module": module,
                    "biogenic": finite(biogenic) if biogenic else 0.0,
                }
            )
        except (TypeError, ValueError):
            raise ValueError(f"line {i}: factor, density and biogenic must be numbers") from None
    return factors


def matching_factors(name: str, factors: list[dict]) -> list[dict]:
    """Rows of the first pattern that matches the material name (one per module)."""
    lowered = name.lower()
    first_row = next((f for f in factors if fnmatch.fnmatch(lowered, f["pattern"])), None)
    if first_row is None:
        return []
    return [f for f in factors if f["pattern"] == first_row["pattern"]]


def unit_to_si(unit) -> float:
    """Factor from an IfcNamedUnit to m, m2, m3 or kg.

    An SI prefix applies to the metre before the exponent (MILLI SQUARE_METRE is mm2, 1e-6 m2),
    which ifcopenshell.util.unit.calculate_unit_scale does not do; mass is returned in kg
    (the SI mass unit is GRAM, so KILO GRAM gives 1.0).
    """
    import ifcopenshell.util.unit as uu

    scale = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        scale *= unit.ConversionFactor.ValueComponent.wrappedValue
        unit = unit.ConversionFactor.UnitComponent
    if unit is not None and unit.is_a("IfcSIUnit"):
        power = {"SQUARE_METRE": 2, "CUBIC_METRE": 3}.get(unit.Name, 1)
        scale *= uu.get_prefix_multiplier(unit.Prefix) ** power
        if unit.Name == "GRAM":
            scale /= 1000.0
    return scale


def project_scales(model) -> dict[str, float]:
    """SI factor per unit type declared on IfcProject (1.0 when the type is not declared)."""
    scales = {"AREAUNIT": 1.0, "VOLUMEUNIT": 1.0, "MASSUNIT": 1.0}
    projects = model.by_type("IfcProject")
    units = projects[0].UnitsInContext if projects else None
    for unit in getattr(units, "Units", None) or []:
        if getattr(unit, "UnitType", None) in scales:
            scales[unit.UnitType] = unit_to_si(unit)
    return scales


def _name(material) -> str:
    return (material.Name if material is not None else None) or "(unnamed material)"


def materials_of(element) -> tuple[list[tuple[str, float, float]], str | None]:
    """(material name, share of the element volume, share of the element area), and a problem.

    The problem is ``assumed-split`` when the model gives no shares and the parts are
    divided equally, ``fraction-sum`` when the given fractions do not add up to 1.
    Layers each cover the whole element area; constituents and profiles share it.
    """
    import ifcopenshell.util.element as ue

    mat = ue.get_material(element, should_inherit=True)
    if mat is None:
        return [], None
    if mat.is_a("IfcMaterialLayerSetUsage"):
        mat = mat.ForLayerSet
    if mat.is_a("IfcMaterialProfileSetUsage"):
        mat = mat.ForProfileSet
    if mat.is_a("IfcMaterial"):
        return [(_name(mat), 1.0, 1.0)], None
    if mat.is_a("IfcMaterialLayerSet"):
        layers = [(_name(la.Material), la.LayerThickness or 0.0) for la in mat.MaterialLayers or []]
        total = sum(t for _, t in layers)
        if total:
            return [(n, t / total, 1.0) for n, t in layers], None
        return [(n, 1 / len(layers), 1.0) for n, _ in layers], "assumed-split"
    if mat.is_a("IfcMaterialConstituentSet"):
        parts = [(_name(c.Material), c.Fraction) for c in mat.MaterialConstituents or []]
        total = sum(f or 0.0 for _, f in parts)
        if total and all(f is not None for _, f in parts):
            problem = None if abs(total - 1) <= 0.01 else "fraction-sum"
            return [(n, float(f), float(f)) for n, f in parts], problem
        return [(n, 1 / len(parts), 1 / len(parts)) for n, _ in parts], "assumed-split"
    if mat.is_a("IfcMaterialProfileSet"):
        profs = [_name(p.Material) for p in mat.MaterialProfiles or []]
        return [(n, 1 / len(profs), 1 / len(profs)) for n in profs], "assumed-split"
    if mat.is_a("IfcMaterialList"):
        mats = mat.Materials or []
        return [(_name(m), 1 / len(mats), 1 / len(mats)) for m in mats], "assumed-split"
    return [], None


def si_quantities(model, element, scales: dict[str, float]) -> dict[str, float]:
    """Area, volume and weight quantities of an element in m2, m3 and kg.

    A name is taken from the first set that has it, Qto_* sets first, then other sets
    (IFC2X3 BaseQuantities) in name order. A quantity's own Unit wins over the project unit.
    """
    import ifcopenshell.util.element as ue

    qtos = ue.get_psets(element, qtos_only=True)
    values: dict[str, float] = {}
    for set_name in sorted(qtos, key=lambda n: (not n.startswith("Qto_"), n)):
        for q in getattr(model.by_id(qtos[set_name]["id"]), "Quantities", None) or []:
            unit_type = UNIT_TYPE.get(q.is_a())
            if unit_type is None or q.Name in values:
                continue
            value = q[3]
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
                continue
            scale = unit_to_si(q.Unit) if getattr(q, "Unit", None) is not None else scales[unit_type]
            values[q.Name] = float(value) * scale
    return values


def first(values: dict[str, float], names: tuple[str, ...]) -> float | None:
    return next((values[n] for n in names if n in values), None)


def geometry_volume(element) -> float | None:
    """Volume of the element's body geometry in m3 (ifcopenshell.geom works in metres)."""
    import ifcopenshell.geom
    import ifcopenshell.util.shape

    if not element.Representation:
        return None
    try:
        settings = ifcopenshell.geom.settings()
        shape = ifcopenshell.geom.create_shape(settings, element)
        volume = ifcopenshell.util.shape.get_volume(shape.geometry)
    except Exception:  # no body, or geometry the kernel cannot process
        return None
    return abs(volume) if volume else None


def is_aggregate(element) -> bool:
    """True when the element is decomposed into parts (IfcRelAggregates)."""
    return any(rel.RelatedObjects for rel in getattr(element, "IsDecomposedBy", None) or [])


def assess(
    ifc_path: Path,
    factors: list[dict],
    floor_area: float | None,
    compute_volume: bool = False,
    classes: list[str] | None = None,
    strict: bool = False,
) -> dict:
    import ifcopenshell

    model = ifcopenshell.open(str(ifc_path))
    scales = project_scales(model)
    by_material: dict[str, float] = defaultdict(float)
    by_class: dict[str, float] = defaultdict(float)
    by_module: dict[str, float] = defaultdict(float)
    biogenic: dict[str, float] = defaultdict(float)
    module_d: dict[str, float] = defaultdict(float)
    module_d_by_module: dict[str, float] = defaultdict(float)
    findings: dict[str, set] = defaultdict(set)
    not_assessed: dict[str, set] = defaultdict(set)
    sources: dict[str, dict[str, str]] = defaultdict(dict)
    modules_of: dict[str, set[str]] = defaultdict(set)
    rows: list[dict] = []
    skipped: list[str] = []
    if classes:
        for cls in classes:
            try:
                model.by_type(cls)
            except RuntimeError:
                raise ValueError(f"{cls} is not an IFC class of {model.schema}") from None
        pool = {e.id(): e for cls in classes for e in model.by_type(cls) if e.is_a("IfcElement")}.values()
    else:
        pool = model.by_type("IfcElement")
    elements = [e for e in pool if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")]
    for element in elements:
        label = f"{element.is_a()} {element.Name or element.GlobalId}"
        info = not strict and not classes and any(element.is_a(c) for c in INFO_CLASSES)
        gaps = not_assessed if info else findings
        if is_aggregate(element):
            skipped.append(label)  # its parts are counted instead
            continue
        parts, split_problem = materials_of(element)
        if split_problem == "assumed-split" and len({name for name, _, _ in parts}) < 2:
            split_problem = None  # one material: an equal split changes nothing
        if not parts:
            gaps["no-material"].add(label)
            continue
        quantities = si_quantities(model, element, scales)
        volume_m3 = first(quantities, VOLUME)
        if volume_m3 is None and compute_volume:
            volume_m3 = geometry_volume(element)
        area = first(quantities, AREA)
        weight = first(quantities, WEIGHT)
        for name, share, area_share in parts:
            matched = matching_factors(name, factors)
            if not matched:
                gaps["no-factor"].add(name)
                continue
            for row in matched:
                if row["unit"] == "m3":
                    qty = volume_m3 * share if volume_m3 else None
                elif row["unit"] == "kg":
                    if weight and len(parts) == 1:
                        qty = weight
                    elif volume_m3 and row["density"]:
                        qty = volume_m3 * share * row["density"]
                    else:
                        qty = None
                elif row["unit"] == "m2":
                    qty = area * area_share if area else None
                else:
                    qty = 1.0
                if qty is None:
                    gaps["no-quantity"].add(f"{label} ({name}, needs {row['unit']})")
                    continue
                kg = qty * row["factor"]
                uses_split = row["unit"] in ("m3", "kg") or (row["unit"] == "m2" and area_share != 1.0)
                if split_problem and uses_split:
                    gaps[split_problem].add(f"{label} ({', '.join(n for n, _, _ in parts)})")
                if is_module_d(row["module"]):  # beyond the boundary: never in the A-C total
                    module_d[name] += kg
                    module_d_by_module[row["module"]] += kg
                    continue
                by_material[name] += kg
                by_class[element.is_a()] += kg
                by_module[row["module"]] += kg
                if row["biogenic"]:
                    biogenic[name] += qty * row["biogenic"]
                sources[name][row["module"]] = row["source"]
                modules_of[name].add(row["module"])
                rows.append(
                    {
                        "GlobalId": element.GlobalId,
                        "class": element.is_a(),
                        "name": element.Name or "",
                        "material": name,
                        "quantity": round(qty, 6),
                        "unit": row["unit"],
                        "kgCO2e": round(kg, 3),
                        "module": row["module"],
                    }
                )
    total = sum(by_material.values())
    # A module that some materials have and others lack leaves that module's total short.
    all_modules = set().union(*modules_of.values()) if modules_of else set()
    warnings: dict[str, list[str]] = defaultdict(list)
    if len(all_modules) > 1:
        for name in sorted(modules_of):
            missing = sorted(all_modules - modules_of[name] - {"unspecified"})
            if missing:
                warnings["module-gap"].append(f"{name}: no {', '.join(missing)}")
    return {
        "file": str(ifc_path),
        "schema": model.schema,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elements_in_scope": len(elements),
        "total_kgCO2e": round(total, 3),
        "per_m2_floor": round(total / floor_area, 3) if floor_area else None,
        "by_module": {k: round(v, 3) for k, v in sorted(by_module.items())},
        "by_material": [
            {"material": k, "kgCO2e": round(v, 3), "source": dict(sorted(sources[k].items()))}
            for k, v in sorted(by_material.items(), key=lambda kv: -kv[1])
        ],
        "by_class": {k: round(v, 3) for k, v in sorted(by_class.items(), key=lambda kv: -kv[1])},
        "biogenic_kgCO2e": round(sum(biogenic.values()), 3),
        "biogenic_by_material": {k: round(v, 3) for k, v in sorted(biogenic.items())},
        "module_d_kgCO2e": round(sum(module_d.values()), 3),
        "module_d_by_module": {k: round(v, 3) for k, v in sorted(module_d_by_module.items())},
        "module_d_by_material": {k: round(v, 3) for k, v in sorted(module_d.items())},
        "aggregates_skipped": sorted(skipped),
        "findings": [{"rule": r, "detail": sorted(v)} for r, v in sorted(findings.items())],
        "warnings": [{"rule": r, "detail": v} for r, v in sorted(warnings.items())],
        "not_assessed": [{"rule": r, "detail": sorted(v)} for r, v in sorted(not_assessed.items())],
        "elements": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument(
        "factors", type=Path, help="CSV: material,unit,factor[,density][,source][,module][,biogenic]"
    )
    parser.add_argument(
        "--class", dest="classes", action="append", help="IFC class to assess (repeatable; subclasses too)"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="report gaps on MEP, furnishing and transport elements as findings",
    )
    parser.add_argument("--floor-area", type=float, help="gross floor area in m2, to report kgCO2e/m2")
    parser.add_argument(
        "--compute-volume",
        action="store_true",
        help="use the body geometry volume when an element has no volume quantity (slower)",
    )
    parser.add_argument(
        "--elements-csv", type=Path, help="write one row per element and material to this CSV"
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for p in (args.ifc, args.factors):
        if not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    if args.floor_area is not None and args.floor_area <= 0:
        print("error: --floor-area must be positive", file=sys.stderr)
        return 2
    try:
        factors = load_factors(args.factors)
        result = assess(args.ifc, factors, args.floor_area, args.compute_volume, args.classes, args.strict)
    except Exception as exc:  # bad CSV, unreadable IFC
        print(f"error: {exc}", file=sys.stderr)
        return 2
    rows = result.pop("elements")
    if not result["elements_in_scope"]:
        print("warning: no element matches the selected classes", file=sys.stderr)
        result["findings"].append({"rule": "no-elements", "detail": args.classes or ["IfcElement"]})
    if args.elements_csv:
        fields = ["GlobalId", "class", "name", "material", "quantity", "unit", "kgCO2e"]
        if any(f["module"] != "unspecified" for f in factors):
            fields.append("module")
        try:
            args.elements_csv.parent.mkdir(parents=True, exist_ok=True)
            with args.elements_csv.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            print(f"error: cannot write {args.elements_csv}: {exc}", file=sys.stderr)
            return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(
            f"{result['file']}: {result['total_kgCO2e']:,.1f} kgCO2e"
            + (f" ({result['per_m2_floor']:,.1f} kgCO2e/m2)" if result["per_m2_floor"] else "")
        )
        if len(result["by_module"]) > 1 or "unspecified" not in result["by_module"]:
            for module, kg in result["by_module"].items():
                print(f"  module {module}: {kg:,.1f}")
        for row in result["by_material"]:
            src = "; ".join(
                f"{m}: {s or 'no source'}" if m != "unspecified" else (s or "no source")
                for m, s in row["source"].items()
            )
            print(f"  {row['material']}: {row['kgCO2e']:,.1f}  [{src}]")
        if result["biogenic_by_material"]:
            print(f"  biogenic carbon (not in the total): {result['biogenic_kgCO2e']:,.1f} kgCO2e")
        if result["module_d_by_material"]:
            for module, kg in result["module_d_by_module"].items():
                print(f"  module {module} (not in the total): {kg:,.1f} kgCO2e")
        if result["aggregates_skipped"]:
            print(f"  aggregates counted through their parts: {len(result['aggregates_skipped'])}")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {len(f['detail'])}: {', '.join(f['detail'][:8])}")
        for f in result["warnings"]:
            print(f"  warning [{f['rule']}] {len(f['detail'])}: {', '.join(f['detail'][:8])}")
        for f in result["not_assessed"]:
            print(f"  info, not assessed [{f['rule']}] {len(f['detail'])}: {', '.join(f['detail'][:8])}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
