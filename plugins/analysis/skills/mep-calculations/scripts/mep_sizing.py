# /// script
# requires-python = ">=3.10"
# ///
"""Size round ducts and water pipes by velocity and pressure-drop limits (Darcy-Weisbach).

The friction factor comes from the Swamee-Jain approximation of Colebrook-White (laminar
flow uses 64/Re). Results with 2300 < Re < 4000 are marked ``"regime": "transitional"``:
the friction factor is uncertain there, so prefer the next size up. The smallest size
from the size list that meets both the velocity limit and the pressure-drop limit is
chosen. For ducts the equal-friction rectangular size for an aspect ratio is also given
(Huebscher equivalent diameter).

Defaults (override them for your project):
  duct  air 20 C: density 1.2 kg/m3, kinematic viscosity 1.5e-5 m2/s, roughness 0.09 mm
        (galvanised steel), sizes 100-1250 mm round
  pipe  water 20 C: density 998 kg/m3, kinematic viscosity 1.0e-6 m2/s, roughness 0.045 mm
        (commercial steel), sizes = internal diameters of steel pipe schedule 40 DN15-DN300

Water at other temperatures: ``--fluid water-7c|water-20c|water-50c|water-80c`` (density
and kinematic viscosity from standard water property tables; water at 80 C has about a
third of the viscosity of cold water, so the pressure drop falls). Glycol mixtures depend on
the product and concentration: pass ``--density`` and ``--viscosity`` from its data sheet.
Override with ``--density``, ``--viscosity`` (kinematic, m2/s), ``--roughness-mm`` or a
``--material`` preset (typical absolute roughness; check the manufacturer's value), and
``--sizes`` (comma-separated internal diameters in mm, for copper, PPR, PVC or other series).

Examples::

    uv run scripts/mep_sizing.py duct --flow 1200 --flow-unit l/s --max-velocity 6 --max-dp 1.0
    uv run scripts/mep_sizing.py pipe --flow 2.5 --flow-unit l/s --max-velocity 2.0 --max-dp 300
    uv run scripts/mep_sizing.py pipe --flow 1.2 --material ppr --sizes 16.2,20.4,26,32.6,40.8
    uv run scripts/mep_sizing.py batch rows.csv     # columns: id,system,flow,flow_unit[,max_velocity,max_dp]

In a batch these options apply to every row, so they are refused when the CSV holds both duct
and pipe rows: size each system in its own batch.

Exit codes: 0 all sized, 1 some flows cannot be sized within the limits, 2 usage error.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

DUCT_SIZES_MM = [
    100,
    125,
    150,
    160,
    200,
    250,
    315,
    355,
    400,
    450,
    500,
    560,
    630,
    710,
    800,
    900,
    1000,
    1120,
    1250,
]
# DN: internal diameter in mm, steel pipe schedule 40 (ASME B36.10M)
PIPE_SIZES_MM = {
    15: 15.8,
    20: 20.9,
    25: 26.6,
    32: 35.1,
    40: 40.9,
    50: 52.5,
    65: 62.7,
    80: 77.9,
    100: 102.3,
    125: 128.2,
    150: 154.1,
    200: 202.7,
    250: 254.5,
    300: 303.2,
}
FLUIDS = {
    "duct": {"rho": 1.2, "nu": 1.5e-5, "eps_mm": 0.09, "max_velocity": 6.0, "max_dp": 1.0},
    "pipe": {"rho": 998.0, "nu": 1.0e-6, "eps_mm": 0.045, "max_velocity": 2.0, "max_dp": 300.0},
}
# Typical absolute roughness in mm (design-guide values; use the manufacturer's when known).
MATERIAL_ROUGHNESS_MM = {
    "steel": 0.045,  # commercial steel pipe
    "galvanised": 0.15,  # galvanised steel pipe
    "galvanised-duct": 0.09,  # galvanised sheet duct with joints
    "copper": 0.0015,
    "ppr": 0.007,
    "pvc": 0.0015,
    "ductile-iron": 0.25,  # cement-lined
}
# Water at 1 atm: density kg/m3, kinematic viscosity m2/s (standard property tables).
WATER = {
    "water-7c": (999.9, 1.429e-6),
    "water-20c": (998.2, 1.003e-6),
    "water-50c": (988.0, 0.553e-6),
    "water-80c": (971.8, 0.365e-6),
}
FLOW_TO_M3S = {"m3/s": 1.0, "l/s": 1e-3, "m3/h": 1 / 3600, "cfm": 0.000471947, "gpm": 6.30902e-5}


def regime(reynolds: float) -> str:
    if reynolds < 2300:
        return "laminar"
    return "transitional" if reynolds < 4000 else "turbulent"


def friction_factor(reynolds: float, rel_roughness: float) -> float:
    if reynolds < 2300:
        return 64 / reynolds
    return 0.25 / math.log10(rel_roughness / 3.7 + 5.74 / reynolds**0.9) ** 2


def evaluate(q_m3s: float, d_m: float, fluid: dict) -> dict:
    area = math.pi * d_m**2 / 4
    v = q_m3s / area
    re = v * d_m / fluid["nu"]
    f = friction_factor(re, fluid["eps_mm"] / 1000 / d_m)
    dp = f / d_m * fluid["rho"] * v**2 / 2
    return {
        "velocity_m_s": round(v, 3),
        "dp_pa_m": round(dp, 3),
        "reynolds": round(re),
        "regime": regime(re),
    }


def rect_for(d_eq_mm: float, aspect: float, step: int | None = None) -> tuple[int, int]:
    """Smallest a x b (b = a / aspect, both multiples of step) with Huebscher De >= d_eq.

    The step is 25 mm below 300 mm equivalent diameter and 50 mm above, unless given.
    """
    step = step or (25 if d_eq_mm < 300 else 50)
    b = step
    while True:
        a = max(step, math.ceil(b * aspect / step) * step)
        de = 1.30 * (a * b) ** 0.625 / (a + b) ** 0.25
        if de >= d_eq_mm:
            return a, b
        b += step


def size(
    system: str,
    flow: float,
    flow_unit: str,
    max_velocity: float | None = None,
    max_dp: float | None = None,
    aspect: float = 2.0,
    fluid_overrides: dict | None = None,
    sizes_mm: list[float] | None = None,
) -> dict:
    system = (system or "").strip().lower()
    if system not in FLUIDS:
        raise ValueError(f"unknown system {system!r} (use duct or pipe)")
    flow_unit = (flow_unit or "l/s").strip().lower()
    if flow_unit not in FLOW_TO_M3S:
        raise ValueError(f"unknown flow unit {flow_unit!r} (use {', '.join(sorted(FLOW_TO_M3S))})")
    fluid = {**FLUIDS[system], **{k: v for k, v in (fluid_overrides or {}).items() if v is not None}}
    for name, limit in (("max_velocity", max_velocity), ("max_dp", max_dp)):
        if limit is not None and not limit > 0:
            raise ValueError(f"{name} must be positive")
    vmax = max_velocity if max_velocity is not None else fluid["max_velocity"]
    dpmax = max_dp if max_dp is not None else fluid["max_dp"]
    q = flow * FLOW_TO_M3S[flow_unit]
    if sizes_mm:
        candidates = [(f"ID{d:g}", d) for d in sorted(sizes_mm)]
    elif system == "duct":
        candidates = [(f"Ø{d}", d) for d in DUCT_SIZES_MM]
    else:
        candidates = [(f"DN{dn}", d) for dn, d in PIPE_SIZES_MM.items()]
    for label, d_mm in candidates:
        r = evaluate(q, d_mm / 1000, fluid)
        if r["velocity_m_s"] <= vmax and r["dp_pa_m"] <= dpmax:
            out = {
                "system": system,
                "flow_m3_s": round(q, 6),
                "size": label,
                "diameter_mm": d_mm,
                **r,
                "limits": {"max_velocity": vmax, "max_dp": dpmax},
            }
            if system == "duct":
                a, b = rect_for(d_mm, aspect)
                out["rectangular_mm"] = f"{a}x{b}"
            return out
    return {
        "system": system,
        "flow_m3_s": round(q, 6),
        "size": None,
        "limits": {"max_velocity": vmax, "max_dp": dpmax},
        "error": "no size in the list meets the limits",
    }


def parse_sizes(text: str | None) -> list[float] | None:
    if not text:
        return None
    sizes = [float(x) for x in text.split(",") if x.strip()]
    if not sizes or any(d <= 0 for d in sizes):
        raise ValueError("--sizes needs positive internal diameters in mm, e.g. 16.2,20.4,26")
    return sizes


def fluid_overrides(args: argparse.Namespace) -> dict:
    rough = args.roughness_mm
    if args.fluid:
        if args.cmd == "duct":
            raise ValueError("--fluid is for water pipes")
        rho, nu = WATER[args.fluid]
        args.density = args.density or rho
        args.viscosity = args.viscosity or nu
    if rough is None and args.material:
        rough = MATERIAL_ROUGHNESS_MM[args.material]
    for name, value in (("--density", args.density), ("--viscosity", args.viscosity)):
        if value is not None and value <= 0:
            raise ValueError(f"{name} must be positive")
    if rough is not None and rough < 0:
        raise ValueError("--roughness-mm must not be negative")
    return {"rho": args.density, "nu": args.viscosity, "eps_mm": rough}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("duct", "pipe"):
        p = sub.add_parser(name)
        p.add_argument("--flow", type=float, required=True)
        p.add_argument("--flow-unit", choices=sorted(FLOW_TO_M3S), default="l/s")
        p.add_argument("--max-velocity", type=float, help="m/s")
        p.add_argument("--max-dp", type=float, help="Pa/m")
    b = sub.add_parser("batch", help="CSV columns: id,system,flow,flow_unit[,max_velocity,max_dp]")
    b.add_argument("csv", type=Path)
    for p in (*sub.choices.values(),):
        p.add_argument("--aspect", type=float, default=2.0, help="duct rectangular width/height ratio")
        p.add_argument("--density", type=float, help="fluid density, kg/m3")
        p.add_argument("--viscosity", type=float, help="kinematic viscosity, m2/s")
        p.add_argument("--fluid", choices=sorted(WATER), help="water temperature preset (pipes)")
        p.add_argument("--roughness-mm", type=float, help="absolute roughness, mm")
        p.add_argument("--material", choices=sorted(MATERIAL_ROUGHNESS_MM), help="roughness preset")
        p.add_argument("--sizes", help="internal diameters in mm, comma-separated (replaces the size list)")
        p.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        overrides = fluid_overrides(args)
        sizes = parse_sizes(args.sizes)
        if args.aspect < 1:
            raise ValueError("--aspect must be >= 1 (width / height)")
        if args.cmd == "batch":
            with args.csv.open(encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            results = []
            if not rows or not {"system", "flow"} <= set(rows[0]):
                raise ValueError("batch CSV needs the columns id,system,flow[,flow_unit,max_velocity,max_dp]")
            systems = {(row.get("system") or "").strip().lower() for row in rows}
            one_fluid = ("density", "viscosity", "roughness_mm", "material", "sizes")
            given = [f"--{k.replace('_', '-')}" for k in one_fluid if getattr(args, k) is not None]
            if given and not args.fluid and {"duct", "pipe"} <= systems:
                raise ValueError(
                    f"{', '.join(given)} cannot fit both ducts and pipes: use a batch per system"
                )
            for n, row in enumerate(rows, start=2):
                try:
                    flow = float(row.get("flow") or "")
                    if not (flow > 0 and math.isfinite(flow)):
                        raise ValueError("flow must be positive")
                    if args.fluid and (row.get("system") or "").strip().lower() == "duct":
                        raise ValueError("--fluid is for water pipes; size ducts in a separate batch")
                    r = size(
                        row.get("system") or "",
                        flow,
                        row.get("flow_unit") or "l/s",
                        float(row["max_velocity"]) if row.get("max_velocity") else None,
                        float(row["max_dp"]) if row.get("max_dp") else None,
                        args.aspect,
                        overrides,
                        sizes,
                    )
                except ValueError as exc:
                    raise ValueError(f"line {n}: {exc}") from None
                results.append({"id": row.get("id", ""), **r})
        else:
            if not (args.flow > 0 and math.isfinite(args.flow)):
                raise ValueError("--flow must be positive")
            results = [
                size(
                    args.cmd,
                    args.flow,
                    args.flow_unit,
                    args.max_velocity,
                    args.max_dp,
                    args.aspect,
                    overrides,
                    sizes,
                )
            ]
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            head = f"{r.get('id', '')} {r['system']} {r['flow_m3_s']} m3/s".strip()
            if r["size"]:
                rect = f", rect {r['rectangular_mm']}" if "rectangular_mm" in r else ""
                note = " (transitional flow)" if r["regime"] == "transitional" else ""
                print(f"{head}: {r['size']}{rect}, v {r['velocity_m_s']} m/s, dp {r['dp_pa_m']} Pa/m{note}")
            else:
                print(f"{head}: {r['error']} {r['limits']}")
    return 0 if all(r["size"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
