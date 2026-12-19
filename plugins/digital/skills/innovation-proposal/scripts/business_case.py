# /// script
# requires-python = ">=3.10"
# ///
"""Compute a low / expected / high business case for a time-saving technology pilot.

Input: a JSON file. Each driver is a number or {"low": ..., "expected": ..., "high": ...}.
"low" is the value in the pessimistic outcome and "high" in the optimistic one, so a
cost driver has its larger figure under "low".

  hours_per_week       hours spent today on the task (all staff together)
  weeks_per_year       working weeks (default 46)
  time_cut             share of the task time removed on suitable work (0-1)
  applies_share        share of jobs where the tool applies (0-1)
  review_hours_per_week  checking time added by the new method
  redeploy_share       share of saved hours that turns into value: billable work, a hire
                       or overtime avoided, a shorter programme (0-1, default 1 with a
                       warning: unredeployed hours are capacity, not money)
  rate                 loaded cost per hour (salary plus overhead), or billing rate
  licence_per_year     running cost per year (licences, support, hosting)
  one_off              setup, integration, data preparation, training
  discount_rate        firm hurdle rate per year (default 0.08)
  life_years           expected life of the tool (default 3); a part year counts pro rata
  currency             label only (default "")
  notes, _anything     ignored; any other key is an error (a typo would fall back to a default)

Output: per case the gross and net hours, value, net per year, simple and discounted
payback, NPV over life_years; then a sensitivity table (each driver swung from low to high
with the others at expected), largest NPV swing first.

Exit codes: 0 the expected case pays back within life_years with NPV zero or more,
1 it does not (the reason is on stderr), 2 bad input. Standard library only; the figures
are inputs for a decision, not financial advice.

Examples::

    uv run scripts/business_case.py case.json
    uv run scripts/business_case.py case.json --format json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

CASES = ("low", "expected", "high")
DRIVERS = (
    "hours_per_week",
    "time_cut",
    "applies_share",
    "review_hours_per_week",
    "redeploy_share",
    "rate",
    "licence_per_year",
    "one_off",
)
SHARES = {"time_cut", "applies_share", "redeploy_share"}
DEFAULTS = {"weeks_per_year": 46, "redeploy_share": 1.0, "discount_rate": 0.08, "life_years": 3}


class InputError(Exception):
    pass


def triple(name: str, value: object) -> dict[str, float]:
    if isinstance(value, bool):
        raise InputError(f"{name}: not a number")
    if isinstance(value, (int, float)):
        out = {c: float(value) for c in CASES}
    elif isinstance(value, dict) and set(value) == set(CASES):
        try:
            out = {c: float(value[c]) for c in CASES}
        except (TypeError, ValueError) as exc:
            raise InputError(f"{name}: low, expected and high must be numbers") from exc
    else:
        raise InputError(f'{name}: give a number or {{"low", "expected", "high"}}')
    for c, v in out.items():
        if not math.isfinite(v) or v < 0:
            raise InputError(f"{name}.{c} = {v}: must be zero or more")
        if name in SHARES and v > 1:
            raise InputError(f"{name}.{c} = {v}: a share is between 0 and 1 (write 40% as 0.4)")
    return out


def load(path: Path) -> tuple[dict[str, dict[str, float]], dict, list[str]]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror or exc}") from exc
    try:
        text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
        data = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InputError(f"{path}: not valid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise InputError(f"{path}: expected a JSON object")
    known = {*DRIVERS, *DEFAULTS, "currency", "notes"}
    unknown = [k for k in data if k not in known and not k.startswith("_")]
    if unknown:
        raise InputError(f"unknown key(s): {', '.join(unknown)} (put remarks under notes or a _key)")
    warnings = []
    if "redeploy_share" not in data:
        warnings.append(
            "redeploy_share not given: all saved hours are valued as money; "
            "hours nobody reuses are capacity, not cash"
        )
    missing = [d for d in DRIVERS if d not in data and d not in DEFAULTS]
    if missing:
        raise InputError(f"missing: {', '.join(missing)}")
    drivers = {d: triple(d, data.get(d, DEFAULTS.get(d))) for d in DRIVERS}
    params = {}
    for key in ("weeks_per_year", "discount_rate", "life_years"):
        value = data.get(key, DEFAULTS[key])
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < math.inf:
            raise InputError(f"{key}: must be a number, zero or more")
        params[key] = float(value)
    if params["discount_rate"] > 1:
        raise InputError(f"discount_rate {params['discount_rate']:g}: write 8% as 0.08")
    if params["life_years"] < 1:
        raise InputError("life_years: at least 1")
    params["currency"] = str(data.get("currency", ""))
    return drivers, params, warnings


def compute(v: dict[str, float], p: dict) -> dict:
    gross = v["hours_per_week"] * v["time_cut"] * v["applies_share"]
    net_hours = (gross - v["review_hours_per_week"]) * p["weeks_per_year"]
    value = net_hours * v["redeploy_share"] * v["rate"]
    net = value - v["licence_per_year"]
    life = p["life_years"]
    years = int(life)
    r = p["discount_rate"]
    npv = -v["one_off"] + sum(net / (1 + r) ** t for t in range(1, years + 1))
    npv += (life - years) * net / (1 + r) ** life  # part of a last year
    simple = v["one_off"] / net if net > 0 else None
    discounted, cumulative = None, -v["one_off"]
    if net > 0:
        discounted = None if v["one_off"] else 0.0
        t = 0
        while cumulative < 0 and t < 100:
            t += 1
            step = net / (1 + r) ** t
            if cumulative + step >= 0:
                discounted = t - 1 + (-cumulative / step)
            cumulative += step
    return {
        "gross_hours_per_week": gross,
        "net_hours_per_year": net_hours,
        "value_per_year": value,
        "net_per_year": net,
        "payback_years": simple,
        "discounted_payback_years": discounted,
        "npv": npv,
    }


def fmt_years(y: float | None) -> str:
    if y is None:
        return "never"
    return f"{y * 12:.0f} months" if y < 1 else f"{y:.1f} years"


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("case", type=Path, help="JSON file with the drivers")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    try:
        drivers, params, warnings = load(args.case)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    results = {c: compute({d: drivers[d][c] for d in DRIVERS}, params) for c in CASES}
    expected = {d: drivers[d]["expected"] for d in DRIVERS}
    sensitivity = []
    for d in DRIVERS:
        if drivers[d]["low"] == drivers[d]["high"]:
            continue
        lo = compute({**expected, d: drivers[d]["low"]}, params)["npv"]
        hi = compute({**expected, d: drivers[d]["high"]}, params)["npv"]
        sensitivity.append({"driver": d, "npv_at_low": lo, "npv_at_high": hi, "swing": abs(hi - lo)})
    sensitivity.sort(key=lambda s: -s["swing"])
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps({"params": params, "cases": results, "sensitivity": sensitivity}, indent=2))
    else:
        cur = params["currency"]
        rows = [
            ("Gross hours saved per week", lambda r: f"{r['gross_hours_per_week']:.1f}"),
            ("Net hours per year", lambda r: f"{r['net_hours_per_year']:.0f}"),
            (f"Value per year {cur}".strip(), lambda r: f"{r['value_per_year']:,.0f}"),
            (f"Net per year {cur}".strip(), lambda r: f"{r['net_per_year']:,.0f}"),
            ("Simple payback", lambda r: fmt_years(r["payback_years"])),
            (
                f"Discounted payback ({params['discount_rate']:.0%})",
                lambda r: fmt_years(r["discounted_payback_years"]),
            ),
            (f"NPV over {params['life_years']:g} years {cur}".strip(), lambda r: f"{r['npv']:,.0f}"),
        ]
        print(f"{'Line':<34}{'Low':>14}{'Expected':>14}{'High':>14}")
        for label, f in rows:
            print(f"{label:<34}" + "".join(f"{f(results[c]):>14}" for c in CASES))
        if sensitivity:
            print("\nSensitivity of NPV (one driver low to high, others expected):")
            for s in sensitivity:
                print(
                    f"  {s['driver']:<24}{s['npv_at_low']:>14,.0f}{s['npv_at_high']:>14,.0f}"
                    f"  swing {s['swing']:,.0f}"
                )
    payback, npv = results["expected"]["payback_years"], results["expected"]["npv"]
    reasons = []
    if payback is None or payback > params["life_years"]:
        reasons.append(f"simple payback {fmt_years(payback)}, tool life {params['life_years']:g} years")
    if npv < 0:
        reasons.append(f"NPV {npv:,.0f} is negative")
    if reasons:
        print(f"expected case does not pay back: {'; '.join(reasons)}", file=sys.stderr)
    return 1 if reasons else 0


if __name__ == "__main__":
    sys.exit(main())
