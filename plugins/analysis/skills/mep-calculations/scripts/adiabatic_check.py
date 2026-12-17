# /// script
# requires-python = ">=3.10"
# ///
"""Check that a conductor withstands a short circuit: the adiabatic equation k^2 S^2 >= I^2 t.

``S`` is the conductor cross-section (mm2), ``I`` the prospective fault current (kA, rms),
``t`` the disconnection time of the protective device (s) and ``k`` the factor for the
conductor and insulation materials and their initial and final temperatures (take it from
the standard's table for the cable used; it is not built in). The minimum size is
``S_min = I * sqrt(t) / k``.

The equation assumes no heat leaves the conductor, which holds for short times only (the
IEC 60364-4-43 approach applies it up to 5 s). For devices that clear in less than about
0.1 s (current-limiting fuses and breakers) use the device's let-through energy ``I^2 t``
from the manufacturer instead: ``--let-through`` in A2s replaces I and t.

Examples::

    uv run scripts/adiabatic_check.py --fault-ka 6 --time 0.4 --size 16 --k 115
    uv run scripts/adiabatic_check.py --let-through 45000 --size 2.5 --k 115
    uv run scripts/adiabatic_check.py --fault-ka 10 --time 1 --k 143 --format json   # smallest size

Exit codes: 0 the size withstands the fault (or a size was found), 1 it does not, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import math
import sys

SIZES_MM2 = [1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300, 400, 500, 630]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fault-ka", type=float, help="prospective fault current, kA rms")
    parser.add_argument("--time", type=float, help="disconnection time, s")
    parser.add_argument("--let-through", type=float, help="device let-through energy I2t, A2s")
    parser.add_argument("--size", type=float, help="conductor cross-section, mm2 (omit to find the smallest)")
    parser.add_argument("--k", type=float, required=True, help="k factor from the standard's table")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.k <= 0:
            raise ValueError("--k must be positive")
        if args.let_through is not None:
            if args.let_through <= 0:
                raise ValueError("--let-through must be positive")
            i2t = args.let_through
        else:
            if args.fault_ka is None or args.time is None or args.fault_ka <= 0 or args.time <= 0:
                raise ValueError("give --fault-ka and --time (both positive), or --let-through")
            i2t = (args.fault_ka * 1000) ** 2 * args.time
        if args.size is not None and args.size <= 0:
            raise ValueError("--size must be positive")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    notes = []
    if args.time is not None and args.let_through is None:
        if args.time > 5:
            notes.append("t above 5 s: heat loss is no longer negligible, the adiabatic check is not valid")
        elif args.time < 0.1:
            notes.append("t below 0.1 s: use the device's let-through I2t (--let-through)")
    s_min = math.sqrt(i2t) / args.k
    result = {"i2t_a2s": round(i2t, 1), "k": args.k, "s_min_mm2": round(s_min, 2), "notes": notes}
    if args.size is not None:
        result["size_mm2"] = args.size
        result["withstands"] = (args.k * args.size) ** 2 >= i2t
    else:
        result["size_mm2"] = next((s for s in SIZES_MM2 if s >= s_min), None)
        result["withstands"] = result["size_mm2"] is not None
    for note in notes:
        print(f"warning: {note}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        verdict = "withstands" if result["withstands"] else "does NOT withstand"
        print(
            f"I2t {result['i2t_a2s']:,.0f} A2s, k {args.k}: S_min {result['s_min_mm2']} mm2;"
            f" {result['size_mm2']} mm2 {verdict}"
        )
    return 0 if result["withstands"] else 1


if __name__ == "__main__":
    sys.exit(main())
