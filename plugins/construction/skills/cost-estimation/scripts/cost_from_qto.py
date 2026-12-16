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

Examples::

    uv run scripts/cost_from_qto.py qto.csv rates.csv --key type --out estimate.csv
    uv run scripts/cost_from_qto.py qto.csv rates.csv --key type --compare estimate-rev1.csv --format json

Exit codes: 0 every row priced, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import json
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


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def number(text) -> float | None:
    try:
        return float(str(text).replace(",", "")) if str(text).strip() != "" else None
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
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for p in (args.qto, args.rates, args.compare):
        if p is not None and not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    try:
        rates = read_csv(args.rates)
        if not rates or not RATE_COLUMNS <= set(rates[0]):
            raise ValueError(f"rates CSV needs the columns {', '.join(sorted(RATE_COLUMNS))}")
        lines, findings = price(read_csv(args.qto), rates, args.key)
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
    result = {"lines": lines, "total": total, "findings": findings}
    if deltas is not None:
        result["changes"] = deltas
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(" | ".join(OUT_FIELDS[:-2]))
        for line in lines:
            print(" | ".join(str(line[c]) for c in OUT_FIELDS[:-2]))
        print(f"total: {total}")
        for d in deltas or []:
            print(f"  [{d['status']}] {d['key']} {d['code']}: {d['amount_before']} -> {d['amount_now']}")
        for f in findings:
            print(f"  [{f['rule']}] {f['detail']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
