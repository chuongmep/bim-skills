# /// script
# requires-python = ">=3.10"
# ///
"""Check cable voltage drop, or pick the smallest cross-section that meets a drop limit.

    three-phase   dU = sqrt(3) * I * L * (R cos(phi) + X sin(phi))   % of line-to-line voltage
    single-phase  dU = 2 * I * L * (R cos(phi) + X sin(phi))         % of phase voltage

R is the conductor resistance (ohm/m). ``--rho temperature`` (default): resistivity at 20 C
(copper 0.017241, aluminium 0.028264 ohm mm2/m) corrected with alpha (0.00393 / 0.00403 per K)
to 70 C (PVC) or 90 C (XLPE, EPR); copper PVC gives 0.0206. ``--rho iec-annex-g``: the
simplified method of IEC 60364-5-52 Annex G, 1.25 x the resistivity at 20 C (copper 0.0225,
aluminium 0.036 ohm mm2/m, from memory, unverified), which gives a drop about 9 % higher for
copper PVC. Stranded conductors and the manufacturer's tables differ slightly: pass
``--r-ohm-km`` (single circuit) or an ``r_ohm_km`` column (batch) to use catalogue values.
X defaults to 0.08 mohm/m (multicore cable); single cores in trefoil or spaced are higher.

This checks voltage drop only. The cross-section must also meet current-carrying capacity
for the installation method and the protective device (IEC 60364-5-52, IEC 60364-4-43, or
the national code): that check is not done here.

Examples::

    uv run scripts/voltage_drop.py --current 63 --length 85 --size 16 --limit 4
    uv run scripts/voltage_drop.py --power 30 --pf 0.85 --length 120 --limit 4      # picks a size
    uv run scripts/voltage_drop.py --batch circuits.csv --limit 5 --format json

Batch CSV columns: ``id,length`` and ``current`` or ``power``, optional ``size,phases,voltage,
pf,conductor,insulation,r_ohm_km`` (``r_ohm_km`` is the catalogue resistance of that row's
size). An empty cell takes the value of the flag (``--phases``, ``--voltage``, ``--pf``,
``--conductor``, ``--insulation``); flags that describe one circuit (``--current``, ``--power``,
``--length``, ``--size``, ``--r-ohm-km``) are refused with ``--batch``. Without a size, ``--limit``
is required: the size is picked to meet it.

Exit codes: 0 all within the limit (or no limit), 1 a circuit exceeds the limit or no size
meets it, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

RHO20 = {"cu": 0.017241, "al": 0.028264}  # ohm mm2 / m
ALPHA = {"cu": 0.00393, "al": 0.00403}  # 1/K
TEMP = {"pvc": 70.0, "xlpe": 90.0}  # conductor operating temperature, C
RHO_ANNEX_G = {"cu": 0.0225, "al": 0.036}  # IEC 60364-5-52 Annex G, 1.25 x rho20
SIZES_MM2 = [1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300, 400, 500, 630]


def finite(value, name: str) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, not {value!r}") from None
    if not math.isfinite(x):
        raise ValueError(f"{name} must be a finite number")
    return x


def resistance_ohm_m(size_mm2: float, conductor: str, insulation: str, method: str = "temperature") -> float:
    if method == "iec-annex-g":
        return RHO_ANNEX_G[conductor] / size_mm2
    rho = RHO20[conductor] * (1 + ALPHA[conductor] * (TEMP[insulation] - 20))
    return rho / size_mm2


def drop(
    current: float,
    length: float,
    r_ohm_m: float,
    x_ohm_m: float,
    pf: float,
    phases: int,
    voltage: float,
) -> tuple[float, float]:
    """(volts, percent). ``voltage`` is line-to-line for three-phase, phase for single-phase."""
    sin = math.sqrt(max(0.0, 1 - pf**2))
    k = math.sqrt(3) if phases == 3 else 2.0
    volts = k * current * length * (r_ohm_m * pf + x_ohm_m * sin)
    return volts, 100 * volts / voltage


def circuit(
    spec: dict, limit: float | None, x_mohm_m: float, r_ohm_km: float | None, method: str = "temperature"
) -> dict:
    phases = int(spec.get("phases") or 3)
    if phases not in (1, 3):
        raise ValueError("phases must be 1 or 3")
    voltage = finite(spec.get("voltage") or (400 if phases == 3 else 230), "voltage")
    pf = finite(spec.get("pf") or 0.85, "pf")
    conductor = (spec.get("conductor") or "cu").lower()
    insulation = (spec.get("insulation") or "pvc").lower()
    if conductor not in RHO20 or insulation not in TEMP:
        raise ValueError("conductor must be cu or al, insulation pvc or xlpe")
    length = finite(spec["length"], "length")
    if not 0 < pf <= 1 or length <= 0 or voltage <= 0:
        raise ValueError("pf must be in (0, 1], length and voltage positive")
    if spec.get("current"):
        current = finite(spec["current"], "current")
    elif spec.get("power"):
        watts = finite(spec["power"], "power") * 1000
        current = watts / ((math.sqrt(3) if phases == 3 else 1.0) * voltage * pf)
    else:
        raise ValueError("give current (A) or power (kW)")
    if current <= 0:
        raise ValueError("current or power must be positive")
    x = x_mohm_m / 1000
    if spec.get("r_ohm_km"):
        r_ohm_km = finite(spec["r_ohm_km"], "r_ohm_km")
        if r_ohm_km <= 0:
            raise ValueError("r_ohm_km must be positive")
        if not spec.get("size"):
            raise ValueError("r_ohm_km needs the size it belongs to")
    if spec.get("size") in (None, ""):
        if limit is None:
            raise ValueError("give a size, or --limit so that the smallest size meeting it can be picked")
        sizes = SIZES_MM2
    else:
        sizes = [finite(spec["size"], "size")]
        if sizes[0] <= 0:
            raise ValueError("size must be positive")
    out = {
        "id": spec.get("id", ""),
        "current_a": round(current, 2),
        "length_m": length,
        "phases": phases,
        "voltage": voltage,
        "pf": pf,
    }
    for size in sizes:
        r = (
            r_ohm_km / 1000
            if r_ohm_km and spec.get("size")
            else resistance_ohm_m(size, conductor, insulation, method)
        )
        volts, pct = drop(current, length, r, x, pf, phases, voltage)
        ok = limit is None or pct <= limit
        if ok or len(sizes) == 1:
            out.update(size_mm2=size, drop_v=round(volts, 2), drop_pct=round(pct, 2), ok=ok, limit_pct=limit)
            return out
    out.update(size_mm2=None, drop_v=None, drop_pct=None, ok=False, limit_pct=limit)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--current", type=float, help="design current, A")
    parser.add_argument("--power", type=float, help="load, kW (current is derived with --pf)")
    parser.add_argument("--length", type=float, help="route length, m (one way)")
    parser.add_argument(
        "--size", type=float, help="cross-section, mm2 (omit to pick the smallest that meets --limit)"
    )
    parser.add_argument("--phases", type=int, choices=[1, 3], default=3)
    parser.add_argument("--voltage", type=float, help="V; default 400 (three-phase) or 230 (single-phase)")
    parser.add_argument("--pf", type=float, default=0.85, help="power factor cos(phi)")
    parser.add_argument("--conductor", choices=sorted(RHO20), default="cu")
    parser.add_argument("--insulation", choices=sorted(TEMP), default="pvc")
    parser.add_argument("--x-mohm-m", type=float, default=0.08, help="reactance, mohm/m")
    parser.add_argument("--r-ohm-km", type=float, help="catalogue AC resistance, ohm/km (with --size)")
    parser.add_argument(
        "--rho",
        choices=["temperature", "iec-annex-g"],
        default="temperature",
        help="resistivity: corrected to the operating temperature, or IEC 60364-5-52 Annex G (1.25 x rho20)",
    )
    parser.add_argument("--limit", type=float, help="maximum drop, percent (from the project criteria)")
    parser.add_argument("--batch", type=Path, help="CSV of circuits")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        if args.batch and args.r_ohm_km is not None:
            raise ValueError("--r-ohm-km applies to one size: in --batch give an r_ohm_km column per row")
        if args.batch:
            for flag in ("current", "power", "length", "size"):
                if getattr(args, flag) is not None:
                    raise ValueError(f"--{flag} describes one circuit: in --batch give a {flag} column")
        if args.limit is not None and not args.limit > 0:
            raise ValueError("--limit must be positive")
        if args.r_ohm_km is not None and not args.r_ohm_km > 0:
            raise ValueError("--r-ohm-km must be positive")
        if args.r_ohm_km is not None and args.size is None:
            raise ValueError("--r-ohm-km needs --size")
        if args.batch:
            with args.batch.open(encoding="utf-8-sig", newline="") as fh:
                specs = list(csv.DictReader(fh))
            if not specs or "length" not in specs[0]:
                raise ValueError("batch CSV needs at least the columns id,length,current or power")
            for spec in specs:
                own_phases = (spec.get("phases") or "").strip()
                if args.voltage is not None and own_phases not in ("", str(args.phases)):
                    spec["mixed_voltage"] = not (spec.get("voltage") or "").strip()
                for key in ("phases", "voltage", "pf", "conductor", "insulation"):
                    spec[key] = (spec.get(key) or "").strip() or getattr(args, key)
        else:
            if args.length is None:
                raise ValueError("--length is required (or use --batch)")
            specs = [
                {
                    "current": args.current,
                    "power": args.power,
                    "length": args.length,
                    "size": args.size,
                    "phases": args.phases,
                    "voltage": args.voltage,
                    "pf": args.pf,
                    "conductor": args.conductor,
                    "insulation": args.insulation,
                }
            ]
        results, errors = [], []
        for n, spec in enumerate(specs, start=2):
            try:
                if spec.pop("mixed_voltage", False):
                    raise ValueError("--voltage is for --phases rows only: give this row a voltage")
                results.append(circuit(spec, args.limit, args.x_mohm_m, args.r_ohm_km, args.rho))
            except (KeyError, ValueError) as exc:
                where = f"line {n}: " if args.batch else ""
                errors.append(f"{where}{exc}")
        if errors:
            raise ValueError("; ".join(errors))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(results, indent=2))
    else:
        for r in results:
            head = f"{r['id']} {r['phases']}ph {r['current_a']} A x {r['length_m']} m".strip()
            if r["size_mm2"] is None:
                print(f"{head}: no size up to {SIZES_MM2[-1]} mm2 meets {r['limit_pct']} %")
            else:
                flag = "" if r["ok"] else f"  EXCEEDS {r['limit_pct']} %"
                print(f"{head}: {r['size_mm2']:g} mm2, {r['drop_v']} V ({r['drop_pct']} %){flag}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
