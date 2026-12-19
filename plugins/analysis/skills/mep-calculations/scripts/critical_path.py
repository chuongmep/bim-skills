# /// script
# requires-python = ">=3.10"
# ///
"""Find the critical path (index circuit) of a duct or pipe tree and each branch's surplus.

Input CSV, one row per section, from the fan or pump (the section without a parent) to
the terminals::

    id,parent,flow,length,diameter_mm,sum_zeta,equip_pa,dp_pa_m
    S1,,1.2,20,560,1.5,250,
    S2,S1,0.6,15,400,0.9,,
    T1,S2,0.3,8,315,2.0,60,

* ``flow`` in ``--flow-unit`` (default l/s); ``length`` in m; ``diameter_mm`` internal
  diameter of a round section.
* ``width_mm,height_mm`` (optional columns): internal sides of a rectangular duct. Friction uses
  its Huebscher equivalent diameter; fittings and the reported velocity use the real area
  (an equivalent diameter alone overstates the fitting losses, by 20 % for 500x250). When both
  are given, the diameter must be the equivalent one (within 5 %).
* ``sum_zeta``: sum of the fitting loss coefficients of the section (from ASHRAE, CIBSE or
  manufacturer tables, referred to the section velocity).
* ``equip_pa``: losses of coils, filters (at the design dirt state), valves, terminals.
* ``dp_pa_m`` (optional): friction per metre from another tool; empty means Darcy-Weisbach
  with the Swamee-Jain friction factor for the ``--system`` fluid (air or water at 20 C,
  or ``--density``, ``--viscosity``, ``--roughness-mm``).

Section loss = friction x length + sum_zeta x rho v^2 / 2 + equip_pa. A path runs from the
root to a terminal (a section with no children); the critical path is the one with the
largest total, and the fan or pump duty is that total plus ``--margin`` percent. Every
other path's surplus (critical total minus its own) is what its balancing device must
absorb. It does not do static regain, system effect at fan inlets and outlets, or duct
leakage: add them as ``equip_pa`` when the project accounts for them.

Examples::

    uv run scripts/critical_path.py sections.csv --system duct
    uv run scripts/critical_path.py sections.csv --system pipe --margin 10 --format json

Exit codes: 0 computed, 2 usage or input error (unknown parent, loop, two roots, bad number).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
import unicodedata
from pathlib import Path

FLUIDS = {
    "duct": {"rho": 1.2, "nu": 1.5e-5, "eps_mm": 0.09},
    "pipe": {"rho": 998.2, "nu": 1.003e-6, "eps_mm": 0.045},
}
FLOW_TO_M3S = {"m3/s": 1.0, "l/s": 1e-3, "m3/h": 1 / 3600, "cfm": 0.000471947, "gpm": 6.30902e-5}


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError:
                raise ValueError(f"{path.name}: cannot decode (use UTF-8)") from None
    return unicodedata.normalize("NFC", text)


def friction_pa_m(q_m3s: float, d_m: float, fluid: dict) -> tuple[float, float]:
    """(Pa/m, velocity m/s): Darcy-Weisbach, Swamee-Jain (64/Re when laminar)."""
    v = q_m3s / (math.pi * d_m**2 / 4)
    re = v * d_m / fluid["nu"]
    if re < 2300:
        f = 64 / re if re > 0 else 0.0
    else:
        f = 0.25 / math.log10(fluid["eps_mm"] / 1000 / d_m / 3.7 + 5.74 / re**0.9) ** 2
    return f / d_m * fluid["rho"] * v**2 / 2, v


def section_size(row: dict, line: int) -> tuple[float, float | None]:
    """(diameter for friction in m, real area in m2 of a rectangular duct or None)."""
    if not any((row.get(key) or "").strip() for key in ("width_mm", "height_mm")):
        d = num(row, "diameter_mm", line) / 1000
        if d <= 0:
            raise ValueError(f"line {line}: diameter_mm must be positive")
        return d, None
    a, b = num(row, "width_mm", line), num(row, "height_mm", line)
    if a <= 0 or b <= 0:
        raise ValueError(f"line {line}: width_mm and height_mm must be positive")
    de = 1.30 * (a * b) ** 0.625 / (a + b) ** 0.25
    given = num(row, "diameter_mm", line, de)
    if abs(given - de) > 0.05 * de:
        raise ValueError(
            f"line {line}: diameter_mm {given:g} is not the equivalent diameter of {a:g}x{b:g} ({de:.0f})"
        )
    return de / 1000, a * b / 1e6


def num(row: dict, key: str, line: int, default: float | None = None) -> float:
    value = (row.get(key) or "").strip()
    if not value:
        if default is None:
            raise ValueError(f"line {line}: {key} is required")
        return default
    try:
        x = float(value)
    except ValueError:
        raise ValueError(f"line {line}: {key} must be a number") from None
    if not math.isfinite(x):
        raise ValueError(f"line {line}: {key} must be a finite number")
    if x < 0:
        raise ValueError(f"line {line}: {key} must not be negative")
    return x


def load(path: Path, fluid: dict, flow_scale: float) -> dict[str, dict]:
    rows = list(csv.DictReader(io.StringIO(read_text(path))))
    need = {"id", "parent", "flow", "length"}
    sizes = ({"diameter_mm"}, {"width_mm", "height_mm"})
    if not rows or not need <= set(rows[0]) or not any(s <= set(rows[0]) for s in sizes):
        raise ValueError(
            "CSV needs the columns id,parent,flow,length,diameter_mm (or width_mm,height_mm)"
            "[,sum_zeta,equip_pa,dp_pa_m]"
        )
    sections: dict[str, dict] = {}
    for n, row in enumerate(rows, start=2):
        sid = (row.get("id") or "").strip()
        if not sid or sid in sections:
            raise ValueError(f"line {n}: id is empty or repeated")
        q = num(row, "flow", n) * flow_scale
        d, area = section_size(row, n)
        given = (row.get("dp_pa_m") or "").strip()
        r, v = friction_pa_m(q, d, fluid)
        if area is not None:
            v = q / area
        if given:
            r = num(row, "dp_pa_m", n)
        length = num(row, "length", n)
        zeta = num(row, "sum_zeta", n, 0.0)
        equip = num(row, "equip_pa", n, 0.0)
        friction, fittings = r * length, zeta * fluid["rho"] * v**2 / 2
        sections[sid] = {
            "parent": (row.get("parent") or "").strip() or None,
            "velocity_m_s": round(v, 3),
            "friction_pa": round(friction, 2),
            "fittings_pa": round(fittings, 2),
            "equip_pa": round(equip, 2),
            "loss_pa": friction + fittings + equip,
        }
    roots = [s for s, sec in sections.items() if sec["parent"] is None]
    if len(roots) != 1:
        raise ValueError(f"the tree needs exactly one root section (no parent), found {len(roots)}")
    for sid, sec in sections.items():
        if sec["parent"] is not None and sec["parent"] not in sections:
            raise ValueError(f"section {sid}: parent {sec['parent']} is not a section of the file")
    return sections


def paths(sections: dict[str, dict]) -> list[dict]:
    parents = {sec["parent"] for sec in sections.values()}
    out = []
    for leaf in sorted(s for s in sections if s not in parents):
        route, node, total = [], leaf, 0.0
        while node is not None:
            if node in route:
                raise ValueError(f"loop in the section tree at {node}")
            route.append(node)
            total += sections[node]["loss_pa"]
            node = sections[node]["parent"]
        out.append({"terminal": leaf, "route": list(reversed(route)), "total_pa": total})
    if not out:
        raise ValueError("no terminal section found (the tree is a loop)")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path, help="sections CSV: id,parent,flow,length,diameter_mm,...")
    parser.add_argument("--system", choices=sorted(FLUIDS), default="duct")
    parser.add_argument("--flow-unit", choices=sorted(FLOW_TO_M3S), default="l/s")
    parser.add_argument("--density", type=float, help="kg/m3")
    parser.add_argument("--viscosity", type=float, help="kinematic, m2/s")
    parser.add_argument("--roughness-mm", type=float)
    parser.add_argument("--margin", type=float, default=0.0, help="duty margin on the critical path, %%")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if not args.csv.is_file():
            raise ValueError(f"{args.csv} not found")
        fluid = dict(FLUIDS[args.system])
        for key, value in (("rho", args.density), ("nu", args.viscosity)):
            if value is not None:
                if value <= 0:
                    raise ValueError("--density and --viscosity must be positive")
                fluid[key] = value
        if args.roughness_mm is not None:
            if args.roughness_mm < 0:
                raise ValueError("--roughness-mm must not be negative")
            fluid["eps_mm"] = args.roughness_mm
        if args.margin < 0:
            raise ValueError("--margin must not be negative")
        sections = load(args.csv, fluid, FLOW_TO_M3S[args.flow_unit])
        routes = paths(sections)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    critical = max(routes, key=lambda r: r["total_pa"])
    for r in routes:
        r["surplus_pa"] = round(critical["total_pa"] - r["total_pa"], 1)
        r["total_pa"] = round(r["total_pa"], 1)
    duty = round(critical["total_pa"] * (1 + args.margin / 100), 1)
    result = {
        "system": args.system,
        "critical_terminal": critical["terminal"],
        "critical_route": critical["route"],
        "critical_pa": critical["total_pa"],
        "duty_pa": duty,
        "margin_percent": args.margin,
        "paths": routes,
        "sections": {k: {kk: vv for kk, vv in v.items() if kk != "loss_pa"} for k, v in sections.items()},
    }
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(
            f"critical path to {critical['terminal']}: {critical['total_pa']} Pa"
            f" ({' > '.join(critical['route'])})"
        )
        print(f"  duty with {args.margin} % margin: {duty} Pa")
        for r in sorted(routes, key=lambda r: -r["total_pa"]):
            print(f"  {r['terminal']}: {r['total_pa']} Pa, surplus {r['surplus_pa']} Pa to balance")
    return 0


if __name__ == "__main__":
    sys.exit(main())
