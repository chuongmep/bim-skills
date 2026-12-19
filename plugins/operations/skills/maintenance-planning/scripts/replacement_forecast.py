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

Numbers are read strictly: ``1234.5``, ``1,234.50`` and ``1 234.50`` are accepted; a value
such as ``1.234,50`` or ``1,5`` is refused (never guessed) unless ``--decimal-comma`` says the
file uses a decimal comma (then ``1.234,50`` and ``1,5`` are read and ``1,234.50`` is refused).
``12.500`` can be 12.5 or 12 500: the other numbers of the file settle it (``99.95`` proves a
decimal point, ``20,5`` a decimal comma; a cell that contradicts them is refused). When nothing
settles it, it is read as 12.5 and listed as ambiguous (exit code 1) until ``--decimal-point``
or ``--decimal-comma`` confirms the format.
Rows with missing or unreadable values are listed and left out (exit code 1).

An asset already past its life is due in the first forecast year ("overdue");
``--phase-overdue N`` spreads the overdue assets over the first N years instead (oldest due
first, round robin), and each one's next replacement counts from its phased year.

Discounting uses whole years with a start-of-year convention: an event in year Y is
discounted (Y - start) years, so events in the start year are not discounted. Costs are in one
currency (``--currency`` only labels the output); one escalation rate applies to every asset.

Examples::

    uv run scripts/replacement_forecast.py assets.csv --start-year 2027 --years 30 --escalation 0.03
    uv run scripts/replacement_forecast.py assets.csv --format json --detail details.csv
    uv run scripts/replacement_forecast.py assets.csv --escalation 0.03 --discount 0.05
    uv run scripts/replacement_forecast.py assets.csv --decimal-comma --phase-overdue 3 --currency EUR

Exit codes: 0 all rows used, 1 some rows skipped or ambiguous, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

_ISO_YEARS = re.compile(r"^P(?:(\d+(?:\.\d+)?)Y)?(?:(\d+(?:\.\d+)?)M)?$")
_GROUPED_DOT = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")  # 1,234.50
_GROUPED_COMMA = re.compile(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$")  # 1.234,50
_AMBIGUOUS = re.compile(r"^-?[1-9]\d{0,2}[.,]\d{3}$")  # 12.500 or 12,500: decimals or thousands
_SPACES = (" ", "\u00a0", "\u202f", "\u2009", "'")


class InputError(Exception):
    """Unreadable input file (exit code 2)."""


def read_text_any(path: Path) -> str:
    """UTF-16 with a BOM, UTF-8 with or without a BOM, then cp1252; NFC-normalised."""
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise InputError(f"cannot decode {path}: save it as UTF-8")


def parse_number(text, decimal_comma: bool = False) -> float | None:
    """A number written with a decimal point (default) or a decimal comma; None if ambiguous.

    Never guesses: with a decimal point, commas must be thousands groups (``1,234.5``), so
    ``1.234,50`` and ``1,5`` are refused; with ``decimal_comma`` the roles swap.
    """
    s = str(text if text is not None else "").strip()
    for ch in _SPACES:
        s = s.replace(ch, "")
    if not s:
        return None
    if decimal_comma:
        if "." in s and not _GROUPED_COMMA.match(s):
            return None
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        if not _GROUPED_DOT.match(s):
            return None
        s = s.replace(",", "")
    try:
        value = float(s)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _compact(text) -> str:
    s = str(text if text is not None else "").strip()
    for ch in _SPACES:
        s = s.replace(ch, "")
    return s


def separator_evidence(cells: list) -> set[str]:
    """Decimal separators (``.`` and/or ``,``) proved by cells that can be read in one way only."""
    proved = set()
    for text in cells:
        s = _compact(text)
        if not re.match(r"^-?\d[\d.,]*$", s) or _AMBIGUOUS.match(s):
            continue
        dot, comma = parse_number(s), parse_number(s, decimal_comma=True)
        if ("." in s or "," in s) and (dot is None) != (comma is None):
            proved.add("," if dot is None else ".")
    return proved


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


def life_years(value: str, decimal_comma: bool = False) -> float | None:
    value = (value or "").strip().upper()
    if not value:
        return None
    number = parse_number(value, decimal_comma)
    if number is not None:
        return number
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
    decimal_comma: bool = False,
    phase_overdue: int = 1,
) -> dict:
    per_year: dict[int, float] = defaultdict(float)
    per_year_pv: dict[int, float] = defaultdict(float)
    events, skipped, items, ambiguous = [], [], [], []
    end = start + years - 1
    proved = separator_evidence([r.get(cols[c]) for r in rows for c in ("cost", "life")])
    contrary = ("." if decimal_comma else ",") in proved
    for row in rows:
        asset = row.get(cols["asset"], "")
        installed = install_month(row.get(cols["install"], ""))
        life = life_years(row.get(cols["life"], ""), decimal_comma)
        raw_cost = row.get(cols["cost"], "")
        cost = parse_number(raw_cost, decimal_comma)
        two_ways = bool(_AMBIGUOUS.match(_compact(raw_cost)))
        if two_ways and contrary:
            cost = None  # the rest of the file uses the other separator
        reasons = []
        if installed is None:
            reasons.append("missing or unreadable install date")
        if not life or life <= 0:
            reasons.append("missing or unreadable expected life")
        if cost is None:
            other = "--decimal-point" if decimal_comma else "--decimal-comma"
            hint = f"; check the decimal separator of the file ({other})"
            reasons.append(
                f"cost {raw_cost!r} is not a readable number{hint}" if raw_cost else "missing cost"
            )
        elif cost < 0:
            reasons.append("negative cost")
        if reasons:
            skipped.append({"asset": asset, "reason": "; ".join(reasons)})
            continue
        if two_ways and not proved and ("," in raw_cost) == decimal_comma:
            ambiguous.append({"asset": asset, "value": raw_cost, "read_as": cost})
        months = max(1, round(life * 12))  # life to the nearest month
        items.append((asset, installed + months, months, cost))
    # overdue assets, oldest first, get a phased first year (round robin over phase_overdue years)
    overdue = sorted((i for i in items if i[1] // 12 < start), key=lambda i: (i[1], i[0]))
    slot = {id(item): start + k % max(1, phase_overdue) for k, item in enumerate(overdue)}
    for item in items:
        asset, due, months, cost = item
        while due // 12 <= end:
            late = due // 12 < start
            year = slot[id(item)] if late else due // 12
            escalated = cost * (1 + escalation) ** (year - start)
            per_year[year] += escalated
            event = {"asset": asset, "year": year, "cost": round(escalated, 2), "overdue": late}
            if discount is not None:
                present = escalated / (1 + discount) ** (year - start)
                per_year_pv[year] += present
                event["present_value"] = round(present, 2)
            events.append(event)
            due = max(due, year * 12) + months
    result = {
        "start_year": start,
        "end_year": end,
        "escalation": escalation,
        "per_year": {y: round(per_year.get(y, 0.0), 2) for y in range(start, end + 1)},
        "total": round(sum(per_year.values()), 2),
        "events": sorted(events, key=lambda e: (e["year"], e["asset"])),
        "skipped": skipped,
        "ambiguous": ambiguous,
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
    separator = parser.add_mutually_exclusive_group()
    separator.add_argument(
        "--decimal-point",
        action="store_true",
        help="confirm that numbers use a decimal point (12.500 is 12.5)",
    )
    separator.add_argument(
        "--decimal-comma",
        action="store_true",
        help="numbers use a decimal comma (1.234,50); default decimal point",
    )
    parser.add_argument(
        "--phase-overdue",
        type=int,
        default=1,
        metavar="N",
        help="spread overdue assets over the first N years",
    )
    parser.add_argument("--currency", default="", help="currency label for the output, e.g. EUR")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.years < 1 or args.escalation <= -1 or (args.discount is not None and args.discount <= -1):
        print("error: --years must be >= 1, --escalation and --discount > -1", file=sys.stderr)
        return 2
    if not 1 <= args.phase_overdue <= args.years:
        print("error: --phase-overdue must be between 1 and --years", file=sys.stderr)
        return 2
    cols = {
        "asset": args.asset_column,
        "install": args.install_column,
        "life": args.life_column,
        "cost": args.cost_column,
    }
    try:
        reader = csv.DictReader(io.StringIO(read_text_any(args.register), newline=""))
        rows = list(reader)
        missing = [c for c in cols.values() if c not in (reader.fieldnames or [])]
    except (OSError, csv.Error, InputError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if missing:
        print(f"error: missing column(s) {', '.join(missing)} in {args.register}", file=sys.stderr)
        return 2
    if not rows:
        print(f"warning: {args.register} has no rows", file=sys.stderr)
        return 1
    result = forecast(
        rows,
        cols,
        args.start_year,
        args.years,
        args.escalation,
        args.discount,
        args.decimal_comma,
        args.phase_overdue,
    )
    result["currency"] = args.currency
    if args.decimal_point or args.decimal_comma:
        result["ambiguous"] = []  # the user confirmed the format
    if args.detail:
        fields = ["asset", "year", "cost", "overdue"] + (
            ["present_value"] if args.discount is not None else []
        )
        try:
            with args.detail.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fields)
                writer.writeheader()
                writer.writerows(result["events"])
        except OSError as exc:
            print(f"error: cannot write {args.detail}: {exc}", file=sys.stderr)
            return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        unit = f" ({args.currency})" if args.currency else ""
        print(
            f"Replacement forecast {result['start_year']}-{result['end_year']}{unit}, "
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
            span = result["start_year"] + args.phase_overdue - 1
            years_text = (
                str(result["start_year"]) if args.phase_overdue == 1 else f"{result['start_year']}-{span}"
            )
            print(f"  {overdue} asset(s) overdue, counted in {years_text}")
    for s in result["skipped"]:
        print(f"skipped: {s['asset']}: {s['reason']}", file=sys.stderr)
    for a in result["ambiguous"]:
        print(
            f"ambiguous: {a['asset']}: cost {a['value']} read as {a['read_as']:g}; if the dot groups "
            "thousands pass --decimal-comma, else confirm with --decimal-point",
            file=sys.stderr,
        )
    return 1 if result["skipped"] or result["ambiguous"] else 0


if __name__ == "__main__":
    sys.exit(main())
