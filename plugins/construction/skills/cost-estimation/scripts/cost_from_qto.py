# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Price a quantity takeoff CSV with a rates CSV and compare it with a previous estimate.

Inputs:

* the takeoff CSV from ``qto_from_ifc.py --csv`` (one row per group, quantity columns with
  their SI unit suffix such as ``NetVolume_m3``), or any CSV with a key column and quantity
  columns;
* a rates CSV with the columns ``key,quantity,code,description,unit,rate,source,date``:
  ``key`` is the value of the takeoff column chosen with ``--key`` (a type name, a
  classification code or a cost code), ``quantity`` names the takeoff column to price (or
  ``count``), ``unit`` is the bill unit (m, m2, m3, kg, t, nr) and must agree with the
  column's suffix (kg columns may be priced per t). A key can have several rate rows (for
  example concrete by m3 and formwork by m2).

Findings: unmapped (a takeoff row with no rate), unit-mismatch, no-quantity (the rate names
a column that is empty or missing), no-source (a rate without source or date), unused-rate.

``--compare previous.csv`` reads an earlier ``--out`` file of this script and reports, per
key and code, the quantity and amount change, largest first.

``--adjustments adj.csv`` adds percentage lines after the measured items, in file order:
columns ``code,description,percent[,base]`` where ``base`` is ``measured`` (percent of the
measured total, the default; for preliminaries) or ``running`` (percent of the measured
total plus the adjustments above it; for contingency and escalation). They are written with
key ``(adjustment)``, the base amount as quantity, unit ``%`` and the percent as rate.

Numbers: a comma is read as a thousands separator only in the pattern ``1,234,567.8``. A
value such as ``1,5`` is refused (it would otherwise be read as 15); give
``--decimal-comma`` for files that use a decimal comma (``1.234,5``).

Examples::

    uv run scripts/cost_from_qto.py qto.csv rates.csv --key type --out estimate.csv
    uv run scripts/cost_from_qto.py qto.csv rates.csv --key type --compare estimate-rev1.csv --format json
    uv run scripts/cost_from_qto.py qto.csv rates.csv --adjustments adj.csv --out estimate.csv

Exit codes: 0 every row priced, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

RATE_COLUMNS = {"key", "quantity", "code", "description", "unit", "rate", "source", "date"}
OUT_FIELDS = [
    "key",
    "code",
    "description",
    "quantity_column",
    "quantity",
    "unit",
    "rate",
    "amount",
    "source",
    "date",
]
SUFFIX_UNITS = {"_m": {"m"}, "_m2": {"m2"}, "_m3": {"m3"}, "_kg": {"kg", "t"}}
THOUSANDS = re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$")
DECIMAL_COMMA = False  # set by --decimal-comma


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def number(text) -> float | None:
    """A float, None for empty or non-numeric text; ValueError for an ambiguous comma."""
    s = str(text if text is not None else "").strip().replace(" ", "")
    if not s:
        return None
    if DECIMAL_COMMA:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        if THOUSANDS.match(s):
            s = s.replace(",", "")
        elif re.fullmatch(r"[-+]?[\d.,]+", s):
            raise ValueError(
                f"ambiguous number {text!r}: use --decimal-comma if the comma is the decimal mark"
            )
    try:
        return float(s)
    except ValueError:
        return None


def column_units(column: str) -> set[str]:
    if column == "count":
        return {"nr", "no", "ea", "each", "item"}
    for suffix in sorted(SUFFIX_UNITS, key=len, reverse=True):
        if column.endswith(suffix):
            return SUFFIX_UNITS[suffix]
    return set()


def price(qto: list[dict], rates: list[dict], key: str) -> tuple[list[dict], list[dict]]:
    if qto and key not in qto[0]:
        raise ValueError(f"takeoff CSV has no column {key!r} (columns: {', '.join(qto[0])})")
    by_key: dict[str, list[dict]] = defaultdict(list)
    for rate in rates:
        by_key[rate["key"].strip()].append(rate)
    quantities: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in qto:
        for column, value in row.items():
            v = number(value)
            if column != key and v is not None:
                quantities[row[key].strip()][column] += v
    lines, findings = [], []
    for k in sorted(quantities):
        if k not in by_key:
            findings.append({"rule": "unmapped", "detail": f"{key}={k}"})
            continue
        for rate in by_key[k]:
            column, unit = rate["quantity"].strip(), rate["unit"].strip()
            allowed = column_units(column)
            if allowed and unit.lower() not in allowed:
                findings.append(
                    {"rule": "unit-mismatch", "detail": f"{k} {rate['code']}: {column} priced per {unit}"}
                )
                continue
            if not (rate.get("source") or "").strip() or not (rate.get("date") or "").strip():
                findings.append(
                    {"rule": "no-source", "detail": f"{k} {rate['code']}: rate without source or date"}
                )
            qty = quantities[k].get(column)
            rate_value = number(rate["rate"])
            if qty is None:
                findings.append(
                    {"rule": "no-quantity", "detail": f"{k} {rate['code']}: no {column} in the takeoff"}
                )
                continue
            if rate_value is None:
                raise ValueError(f"rate for {k} {rate['code']} is not a number: {rate['rate']!r}")
            if unit.lower() == "t" and column.endswith("_kg"):
                qty /= 1000.0
            lines.append(
                {
                    "key": k,
                    "code": rate["code"].strip(),
                    "description": rate.get("description", "").strip(),
                    "quantity_column": column,
                    "quantity": round(qty, 6),
                    "unit": unit,
                    "rate": rate_value,
                    "amount": round(qty * rate_value, 2),
                    "source": (rate.get("source") or "").strip(),
                    "date": (rate.get("date") or "").strip(),
                }
            )
    for k in sorted(set(by_key) - set(quantities)):
        findings.append({"rule": "unused-rate", "detail": f"{key}={k}"})
    return lines, findings


def adjustments(lines: list[dict], rows: list[dict]) -> list[dict]:
    """Percentage lines on the measured total (base measured) or the running total."""
    if rows and not {"code", "percent"} <= set(rows[0]):
        raise ValueError("adjustments CSV needs the columns code,description,percent[,base]")
    measured = sum(line["amount"] for line in lines)
    running = measured
    out = []
    for n, row in enumerate(rows, start=2):
        percent = number(row.get("percent"))
        base_kind = (row.get("base") or "measured").strip().lower()
        if percent is None or base_kind not in ("measured", "running"):
            raise ValueError(f"adjustments line {n}: percent must be a number and base measured or running")
        base = measured if base_kind == "measured" else running
        amount = round(base * percent / 100, 2)
        running += amount
        out.append(
            {
                "key": "(adjustment)",
                "code": (row.get("code") or "").strip(),
                "description": (row.get("description") or "").strip(),
                "quantity_column": f"{base_kind} total",
                "quantity": round(base, 2),
                "unit": "%",
                "rate": percent,
                "amount": amount,
                "source": (row.get("source") or "").strip(),
                "date": (row.get("date") or "").strip(),
            }
        )
    return out


def compare(lines: list[dict], previous: list[dict]) -> list[dict]:
    def index(rows):
        out = {}
        for r in rows:
            out[(r["key"], r["code"])] = (number(r["quantity"]) or 0.0, number(r["amount"]) or 0.0)
        return out

    now, before = index(lines), index(previous)
    deltas = []
    for item in sorted(set(now) | set(before)):
        q1, a1 = now.get(item, (0.0, 0.0))
        q0, a0 = before.get(item, (0.0, 0.0))
        if abs(a1 - a0) < 0.005 and abs(q1 - q0) < 1e-9:
            continue
        deltas.append(
            {
                "key": item[0],
                "code": item[1],
                "quantity_before": q0,
                "quantity_now": q1,
                "amount_before": round(a0, 2),
                "amount_now": round(a1, 2),
                "amount_change": round(a1 - a0, 2),
                "status": "new" if item not in before else "removed" if item not in now else "changed",
            }
        )
    return sorted(deltas, key=lambda d: -abs(d["amount_change"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("qto", type=Path, help="takeoff CSV (qto_from_ifc.py --csv)")
    parser.add_argument(
        "rates", type=Path, help="rates CSV: key,quantity,code,description,unit,rate,source,date"
    )
    parser.add_argument("--key", default="type", help="takeoff column that rates are keyed on (default type)")
    parser.add_argument("--compare", type=Path, help="previous --out CSV of this script")
    parser.add_argument("--out", type=Path, help="write the priced lines to this CSV")
    parser.add_argument(
        "--adjustments", type=Path, help="CSV of percentage lines: code,description,percent[,base]"
    )
    parser.add_argument("--decimal-comma", action="store_true", help="numbers use a decimal comma (1.234,5)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    global DECIMAL_COMMA
    DECIMAL_COMMA = args.decimal_comma
    for p in (args.qto, args.rates, args.compare, args.adjustments):
        if p is not None and not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    try:
        rates = read_csv(args.rates)
        if not rates or not RATE_COLUMNS <= set(rates[0]):
            raise ValueError(f"rates CSV needs the columns {', '.join(sorted(RATE_COLUMNS))}")
        lines, findings = price(read_csv(args.qto), rates, args.key)
        measured_total = round(sum(line["amount"] for line in lines), 2)
        if args.adjustments:
            lines += adjustments(lines, read_csv(args.adjustments))
        deltas = compare(lines, read_csv(args.compare)) if args.compare else None
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    total = round(sum(line["amount"] for line in lines), 2)
    if args.out:
        with args.out.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=OUT_FIELDS)
            writer.writeheader()
            writer.writerows(lines)
    result = {"lines": lines, "measured_total": measured_total, "total": total, "findings": findings}
    if deltas is not None:
        result["changes"] = deltas
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(" | ".join(OUT_FIELDS[:-2]))
        for line in lines:
            print(" | ".join(str(line[c]) for c in OUT_FIELDS[:-2]))
        if total != measured_total:
            print(f"measured total: {measured_total}")
        print(f"total: {total}")
        for d in deltas or []:
            print(f"  [{d['status']}] {d['key']} {d['code']}: {d['amount_before']} -> {d['amount_now']}")
        for f in findings:
            print(f"  [{f['rule']}] {f['detail']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
