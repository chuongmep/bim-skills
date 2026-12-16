# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Estimate embodied carbon (usually modules A1-A3) of an IFC model from a factor table.

Factors CSV: ``material,unit,factor[,density][,source]``

* ``material``: material name as in the model, case-insensitive; ``*`` and ``?`` wildcards
  allowed (``Concrete C30*``). The first matching row wins.
* ``unit``: ``m3`` (factor x volume), ``kg`` (factor x volume x density, or element weight),
  ``m2`` (factor x area) or ``item`` (factor per element).
* ``factor``: kgCO2e per unit, taken from an EPD or a database, with the ``source`` noted.

Volumes are split between materials by layer thickness (layer sets) or constituent
fraction. Quantities come from the elements' quantity sets (NetVolume, GrossVolume,
NetSideArea, NetWeight...) and are converted to m3, m2 and kg with the file's own
VOLUMEUNIT, AREAUNIT and MASSUNIT. ``--compute-volume`` falls back to the volume of the
element's body geometry when it has no volume quantity.

Only leaf elements are counted: an aggregate (IfcCurtainWall, IfcStair, IfcRoof,
IfcElementAssembly...) that is decomposed into parts is skipped and its parts are counted,
so nothing is counted twice. Skipped aggregates are listed under ``aggregates_skipped``.

Findings: no-material, no-factor, no-quantity. ``--elements-csv`` writes one row per element
and material (GlobalId, class, name, material, quantity, unit, kgCO2e) to trace hotspots.

Examples::

    uv run scripts/carbon_from_ifc.py model.ifc factors.csv
    uv run scripts/carbon_from_ifc.py model.ifc factors.csv --floor-area 5400 --format json
    uv run scripts/carbon_from_ifc.py model.ifc factors.csv --compute-volume --elements-csv el.csv

Exit codes: 0 every element was counted, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import json
import sys
from collections import defaultdict
from pathlib import Path

VOLUME = ("NetVolume", "GrossVolume", "Volume")
AREA = ("NetSideArea", "NetArea", "NetFootprintArea", "GrossSideArea", "GrossArea", "Area")
WEIGHT = ("NetWeight", "GrossWeight", "Weight")
UNITS = {"m3", "kg", "m2", "item"}


def load_factors(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or not {"material", "unit", "factor"} <= set(rows[0]):
        raise ValueError("factors CSV needs the columns material, unit, factor")
    factors = []
    for i, row in enumerate(rows, start=2):
        unit = row["unit"].strip().lower()
        if unit not in UNITS:
            raise ValueError(f"line {i}: unit must be one of {', '.join(sorted(UNITS))}")
        density = (row.get("density") or "").strip()
        factors.append(
            {
                "pattern": row["material"].strip().lower(),
                "unit": unit,
                "factor": float(row["factor"]),
                "density": float(density) if density else None,
                "source": (row.get("source") or "").strip(),
            }
        )
    return factors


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


def materials_of(element) -> list[tuple[str, float]]:
    """(material name, share of the element volume)."""
    import ifcopenshell.util.element as ue

    mat = ue.get_material(element, should_inherit=True)
    if mat is None:
        return []
    if mat.is_a("IfcMaterialLayerSetUsage"):
        mat = mat.ForLayerSet
    if mat.is_a("IfcMaterialProfileSetUsage"):
        mat = mat.ForProfileSet
    if mat.is_a("IfcMaterial"):
        return [(_name(mat), 1.0)]
    if mat.is_a("IfcMaterialLayerSet"):
        layers = [(_name(la.Material), la.LayerThickness or 0.0) for la in mat.MaterialLayers or []]
        if not layers:
            return []
        total = sum(t for _, t in layers)
        return [(n, t / total if total else 1 / len(layers)) for n, t in layers]
    if mat.is_a("IfcMaterialConstituentSet"):
        parts = [(_name(c.Material), c.Fraction) for c in mat.MaterialConstituents or []]
        if not parts:
            return []
        if parts and all(f for _, f in parts):
            return [(n, float(f)) for n, f in parts]
        return [(n, 1 / len(parts)) for n, _ in parts]
    if mat.is_a("IfcMaterialProfileSet"):
        profs = [_name(p.Material) for p in mat.MaterialProfiles or []]
        return [(n, 1 / len(profs)) for n in profs]
    if mat.is_a("IfcMaterialList"):
        mats = mat.Materials or []
        return [(_name(m), 1 / len(mats)) for m in mats]
    return []


def first(qtos: dict, names: tuple[str, ...]) -> float | None:
    for name in names:
        for qto in qtos.values():
            value = qto.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
                return float(value)
    return None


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
) -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue

    model = ifcopenshell.open(str(ifc_path))
    scales = project_scales(model)
    vol_scale, area_scale, mass_scale = scales["VOLUMEUNIT"], scales["AREAUNIT"], scales["MASSUNIT"]
    by_material: dict[str, float] = defaultdict(float)
    by_class: dict[str, float] = defaultdict(float)
    findings: dict[str, set] = defaultdict(set)
    sources = {}
    rows: list[dict] = []
    skipped: list[str] = []
    elements = [
        e
        for e in model.by_type("IfcElement")
        if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")
    ]
    for element in elements:
        label = f"{element.is_a()} {element.Name or element.GlobalId}"
        if is_aggregate(element):
            skipped.append(label)  # its parts are counted instead
            continue
        parts = materials_of(element)
        if not parts:
            findings["no-material"].add(label)
            continue
        qtos = ue.get_psets(element, qtos_only=True)
        volume = first(qtos, VOLUME)
        volume_m3 = volume * vol_scale if volume else None
        if volume_m3 is None and compute_volume:
            volume_m3 = geometry_volume(element)
        area = first(qtos, AREA)
        weight = first(qtos, WEIGHT)
        for name, share in parts:
            row = next((f for f in factors if fnmatch.fnmatch(name.lower(), f["pattern"])), None)
            if row is None:
                findings["no-factor"].add(name)
                continue
            if row["unit"] == "m3":
                qty = volume_m3 * share if volume_m3 else None
            elif row["unit"] == "kg":
                if weight and len(parts) == 1:
                    qty = weight * mass_scale
                elif volume_m3 and row["density"]:
                    qty = volume_m3 * share * row["density"]
                else:
                    qty = None
            elif row["unit"] == "m2":
                qty = area * area_scale if area else None
            else:
                qty = 1.0
            if qty is None:
                findings["no-quantity"].add(f"{label} ({name}, needs {row['unit']})")
                continue
            kg = qty * row["factor"]
            by_material[name] += kg
            by_class[element.is_a()] += kg
            sources[name] = row["source"]
            rows.append(
                {
                    "GlobalId": element.GlobalId,
                    "class": element.is_a(),
                    "name": element.Name or "",
                    "material": name,
                    "quantity": round(qty, 6),
                    "unit": row["unit"],
                    "kgCO2e": round(kg, 3),
                }
            )
    total = sum(by_material.values())
    return {
        "file": str(ifc_path),
        "total_kgCO2e": round(total, 3),
        "per_m2_floor": round(total / floor_area, 3) if floor_area else None,
        "by_material": [
            {"material": k, "kgCO2e": round(v, 3), "source": sources[k]}
            for k, v in sorted(by_material.items(), key=lambda kv: -kv[1])
        ],
        "by_class": {k: round(v, 3) for k, v in sorted(by_class.items(), key=lambda kv: -kv[1])},
        "aggregates_skipped": sorted(skipped),
        "findings": [{"rule": r, "detail": sorted(v)} for r, v in sorted(findings.items())],
        "elements": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("factors", type=Path, help="CSV: material,unit,factor[,density][,source]")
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
    try:
        result = assess(args.ifc, load_factors(args.factors), args.floor_area, args.compute_volume)
    except Exception as exc:  # bad CSV, unreadable IFC
        print(f"error: {exc}", file=sys.stderr)
        return 2
    rows = result.pop("elements")
    if args.elements_csv:
        fields = ["GlobalId", "class", "name", "material", "quantity", "unit", "kgCO2e"]
        with args.elements_csv.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(
            f"{result['file']}: {result['total_kgCO2e']:,.1f} kgCO2e"
            + (f" ({result['per_m2_floor']:,.1f} kgCO2e/m2)" if result["per_m2_floor"] else "")
        )
        for row in result["by_material"]:
            print(f"  {row['material']}: {row['kgCO2e']:,.1f}  [{row['source'] or 'no source'}]")
        if result["aggregates_skipped"]:
            print(f"  aggregates counted through their parts: {len(result['aggregates_skipped'])}")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {len(f['detail'])}: {', '.join(f['detail'][:8])}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
