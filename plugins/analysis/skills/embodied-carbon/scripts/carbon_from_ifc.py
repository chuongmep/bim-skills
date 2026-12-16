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
NetSideArea...). Findings: no-material, no-factor, no-quantity.

Examples::

    uv run scripts/carbon_from_ifc.py model.ifc factors.csv
    uv run scripts/carbon_from_ifc.py model.ifc factors.csv --floor-area 5400 --format json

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
        return [(mat.Name, 1.0)]
    if mat.is_a("IfcMaterialLayerSet"):
        layers = [
            (la.Material.Name if la.Material else "(no material)", la.LayerThickness or 0.0)
            for la in mat.MaterialLayers
        ]
        total = sum(t for _, t in layers)
        return [(n, t / total if total else 1 / len(layers)) for n, t in layers]
    if mat.is_a("IfcMaterialConstituentSet"):
        parts = [
            (c.Material.Name if c.Material else "(no material)", c.Fraction)
            for c in mat.MaterialConstituents or []
        ]
        if parts and all(f for _, f in parts):
            return [(n, float(f)) for n, f in parts]
        return [(n, 1 / len(parts)) for n, _ in parts]
    if mat.is_a("IfcMaterialProfileSet"):
        profs = [p.Material.Name if p.Material else "(no material)" for p in mat.MaterialProfiles]
        return [(n, 1 / len(profs)) for n in profs]
    if mat.is_a("IfcMaterialList"):
        return [(m.Name, 1 / len(mat.Materials)) for m in mat.Materials]
    return []


def first(qtos: dict, names: tuple[str, ...]) -> float | None:
    for name in names:
        for qto in qtos.values():
            value = qto.get(name)
            if isinstance(value, (int, float)) and value > 0:
                return float(value)
    return None


def assess(ifc_path: Path, factors: list[dict], floor_area: float | None) -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue
    import ifcopenshell.util.unit as uu

    model = ifcopenshell.open(str(ifc_path))
    vol_scale = uu.calculate_unit_scale(model, "VOLUMEUNIT")
    area_scale = uu.calculate_unit_scale(model, "AREAUNIT")
    by_material: dict[str, float] = defaultdict(float)
    by_class: dict[str, float] = defaultdict(float)
    findings: dict[str, set] = defaultdict(set)
    sources = {}
    elements = [
        e
        for e in model.by_type("IfcElement")
        if not e.is_a("IfcFeatureElement") and not e.is_a("IfcVirtualElement")
    ]
    for element in elements:
        label = f"{element.is_a()} {element.Name or element.GlobalId}"
        parts = materials_of(element)
        if not parts:
            findings["no-material"].add(label)
            continue
        qtos = ue.get_psets(element, qtos_only=True)
        volume = first(qtos, VOLUME)
        area = first(qtos, AREA)
        weight = first(qtos, WEIGHT)
        for name, share in parts:
            row = next((f for f in factors if fnmatch.fnmatch(name.lower(), f["pattern"])), None)
            if row is None:
                findings["no-factor"].add(name)
                continue
            if row["unit"] == "m3":
                qty = volume * vol_scale * share if volume else None
            elif row["unit"] == "kg":
                if weight and len(parts) == 1:
                    qty = weight
                elif volume and row["density"]:
                    qty = volume * vol_scale * share * row["density"]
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
        "findings": [{"rule": r, "detail": sorted(v)} for r, v in sorted(findings.items())],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("factors", type=Path, help="CSV: material,unit,factor[,density][,source]")
    parser.add_argument("--floor-area", type=float, help="gross floor area in m2, to report kgCO2e/m2")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    for p in (args.ifc, args.factors):
        if not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    try:
        result = assess(args.ifc, load_factors(args.factors), args.floor_area)
    except Exception as exc:  # bad CSV, unreadable IFC
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(
            f"{result['file']}: {result['total_kgCO2e']:,.1f} kgCO2e"
            + (f" ({result['per_m2_floor']:,.1f} kgCO2e/m2)" if result["per_m2_floor"] else "")
        )
        for row in result["by_material"]:
            print(f"  {row['material']}: {row['kgCO2e']:,.1f}  [{row['source'] or 'no source'}]")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {len(f['detail'])}: {', '.join(f['detail'][:8])}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
