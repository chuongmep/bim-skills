# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Forecast lifecycle replacement costs per year from an asset register CSV.

Each asset is replaced when its life runs out (install date + expected life) and again
every life after that, within the forecast window, to the month. The replacement falls in
the calendar year of that date: installed 2008-07 with a life of 20.5 years it is due
2029-01, so in 2029; a year-only install date counts from January. Costs are in today's
money escalated by ``--escalation`` per year (compound).

``--discount`` gives the present value of each event at the start year
(cost / (1 + discount) ** (year - start)) and the NPV of the forecast, as in the
life-cycle costing of ISO 15686-5. Use a nominal discount rate with a nominal escalation,
or a real rate with no escalation, not a mix. Columns (names configurable):

  asset             asset tag or id
  install_date      ISO date (2024-05-01) or a year (2024)
  expected_life     years (a number, or an ISO 8601 duration such as P20Y)
  replacement_cost  cost in today's money

Rows with missing or unreadable values are listed and left out (exit code 1).
An asset already past its life is due in the first forecast year ("overdue").

Examples::

    uv run scripts/replacement_forecast.py assets.csv --start-year 2027 --years 30 --escalation 0.03
    uv run scripts/replacement_forecast.py assets.csv --format json --detail details.csv
    uv run scripts/replacement_forecast.py assets.csv --escalation 0.03 --discount 0.05

Exit codes: 0 all rows used, 1 some rows skipped, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

_ISO_YEARS = re.compile(r"^P(?:(\d+(?:\.\d+)?)Y)?(?:(\d+(?:\.\d+)?)M)?$")


def install_month(value: str) -> int | None:
    """Install date as a month count (year * 12 + month - 1); a bare year is January."""
    value = (value or "").strip()
    match = re.match(r"^(\d{4})(?:-(\d{2}))?", value)
    if not match or (len(value) > 4 and not re.match(r"^\d{4}-\d{2}(-\d{2})?([T ].*)?$", value)):
        return None
    month = int(match.group(2) or 1)
    if not 1 <= month <= 12:
        return None
    return int(match.group(1)) * 12 + month - 1


def life_years(value: str) -> float | None:
    value = (value or "").strip().upper()
    try:
        return float(value) if value else None
    except ValueError:
        match = _ISO_YEARS.match(value)
        if not match or value == "P":
            return None
        return float(match.group(1) or 0) + float(match.group(2) or 0) / 12


def forecast(
    rows: list[dict],
    cols: dict[str, str],
    start: int,
    years: int,
    escalation: float,
    discount: float | None = None,
) -> dict:
    per_year: dict[int, float] = defaultdict(float)
    per_year_pv: dict[int, float] = defaultdict(float)
    events, skipped = [], []
    end = start + years - 1
    for row in rows:
        asset = row.get(cols["asset"], "")
        installed = install_month(row.get(cols["install"], ""))
        life = life_years(row.get(cols["life"], ""))
        try:
            cost = float(str(row.get(cols["cost"], "")).replace(",", ""))
        except ValueError:
            cost = None
        if installed is None or not life or life <= 0 or cost is None:
            skipped.append({"asset": asset, "reason": "missing or unreadable install date, life or cost"})
            continue
        months = max(1, round(life * 12))  # life to the nearest month
        due = installed + months  # month count of the replacement date
        while due // 12 <= end:
            year = max(start, due // 12)
            escalated = cost * (1 + escalation) ** (year - start)
            per_year[year] += escalated
            event = {"asset": asset, "year": year, "cost": round(escalated, 2), "overdue": due // 12 < start}
            if discount is not None:
                present = escalated / (1 + discount) ** (year - start)
                per_year_pv[year] += present
                event["present_value"] = round(present, 2)
            events.append(event)
            due = max(due, start * 12) + months
    result = {
        "start_year": start,
        "end_year": end,
        "escalation": escalation,
        "per_year": {y: round(per_year.get(y, 0.0), 2) for y in range(start, end + 1)},
        "total": round(sum(per_year.values()), 2),
        "events": sorted(events, key=lambda e: (e["year"], e["asset"])),
        "skipped": skipped,
    }
    if discount is not None:
        result["discount"] = discount
        result["per_year_present_value"] = {
            y: round(per_year_pv.get(y, 0.0), 2) for y in range(start, end + 1)
        }
        result["npv"] = round(sum(per_year_pv.values()), 2)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("register", type=Path, help="asset register CSV")
    parser.add_argument("--start-year", type=int, default=date.today().year)
    parser.add_argument("--years", type=int, default=30, help="forecast length (default 30)")
    parser.add_argument("--escalation", type=float, default=0.0, help="yearly cost escalation, e.g. 0.03")
    parser.add_argument(
        "--discount", type=float, help="yearly discount rate for present values and NPV, e.g. 0.05"
    )
    parser.add_argument("--asset-column", default="asset")
    parser.add_argument("--install-column", default="install_date")
    parser.add_argument("--life-column", default="expected_life")
    parser.add_argument("--cost-column", default="replacement_cost")
    parser.add_argument("--detail", type=Path, help="write one row per replacement event to this CSV")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.years < 1 or args.escalation <= -1 or (args.discount is not None and args.discount <= -1):
        print("error: --years must be >= 1, --escalation and --discount > -1", file=sys.stderr)
        return 2
    cols = {
        "asset": args.asset_column,
        "install": args.install_column,
        "life": args.life_column,
        "cost": args.cost_column,
    }
    try:
        with args.register.open(encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)
            missing = [c for c in cols.values() if c not in (reader.fieldnames or [])]
    except (OSError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if missing:
        print(f"error: missing column(s) {', '.join(missing)} in {args.register}", file=sys.stderr)
        return 2
    if not rows:
        print(f"warning: {args.register} has no rows", file=sys.stderr)
        return 1
    result = forecast(rows, cols, args.start_year, args.years, args.escalation, args.discount)
    if args.detail:
        fields = ["asset", "year", "cost", "overdue"] + (
            ["present_value"] if args.discount is not None else []
        )
        with args.detail.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(result["events"])
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"Replacement forecast {result['start_year']}-{result['end_year']}, "
            f"escalation {args.escalation:.1%}"
        )
        for year, cost in result["per_year"].items():
            if cost:
                print(f"  {year}: {cost:,.2f}")
        print(f"  total: {result['total']:,.2f}")
        if args.discount is not None:
            print(f"  NPV at {args.discount:.1%} ({result['start_year']} money): {result['npv']:,.2f}")
        overdue = sum(1 for e in result["events"] if e["overdue"])
        if overdue:
            print(f"  {overdue} asset(s) overdue, counted in {result['start_year']}")
    for s in result["skipped"]:
        print(f"skipped: {s['asset']}: {s['reason']}", file=sys.stderr)
    return 1 if result["skipped"] else 0


if __name__ == "__main__":
    sys.exit(main())
