# /// script
# requires-python = ">=3.10"
# ///
"""Compute CV(RMSE) and NMBE of a calibrated energy model against metered data.

Input: one CSV with a measured and a simulated column per period (month or hour), for
example ``period,measured,simulated`` in kWh. Rows with an empty value are skipped and
counted.

    NMBE     = sum(m - s) / ((n - p) * mean(m)) * 100
    CV(RMSE) = sqrt(sum((m - s)^2) / (n - p)) / mean(m) * 100

with m measured, s simulated, n periods and p ``--params`` (default 1). This is the
ASHRAE Guideline 14 form; other protocols divide by n or n - 1, so state the formula with
the result. A positive NMBE means the model under-predicts.

Pass/fail limits: ``--interval monthly`` defaults to CV(RMSE) 15 % and NMBE 5 %,
``--interval hourly`` to 30 % and 10 % (Guideline 14-2014 values; whether the 2023 edition
keeps them is unverified). ``--cvrmse`` and ``--nmbe`` override them with the limits the
project or programme states.

Limits met on less than a full year (12 months, 8760 hours) are not evidence of calibration:
the script warns and sets ``enough_periods`` to false; the exit code still only says whether
the limits are met.

Examples::

    uv run scripts/calibration_stats.py bills.csv --interval monthly
    uv run scripts/calibration_stats.py hourly.csv --interval hourly --measured meter --simulated model

Exit codes: 0 within the limits, 1 outside the limits, 2 usage or input error.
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

LIMITS = {"monthly": (15.0, 5.0), "hourly": (30.0, 10.0)}
FULL_YEAR = {"monthly": 12, "hourly": 8760}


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


def stats(pairs: list[tuple[float, float]], params: int) -> dict:
    n = len(pairs)
    if n - params < 1:
        raise ValueError(f"{n} periods is too few for --params {params}")
    mean_m = sum(m for m, _ in pairs) / n
    if mean_m == 0:
        raise ValueError("the mean of the measured values is 0")
    diff = [m - s for m, s in pairs]
    nmbe = sum(diff) / ((n - params) * mean_m) * 100
    cvrmse = math.sqrt(sum(d * d for d in diff) / (n - params)) / mean_m * 100
    return {
        "n": n,
        "mean_measured": round(mean_m, 3),
        "nmbe_percent": round(nmbe, 2),
        "cvrmse_percent": round(cvrmse, 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path, help="CSV with measured and simulated columns")
    parser.add_argument("--interval", choices=sorted(LIMITS), required=True)
    parser.add_argument("--measured", default="measured", help="measured column name")
    parser.add_argument("--simulated", default="simulated", help="simulated column name")
    parser.add_argument("--params", type=int, default=1, help="p in n - p (default 1)")
    parser.add_argument("--cvrmse", type=float, help="CV(RMSE) limit, %% (overrides the interval default)")
    parser.add_argument("--nmbe", type=float, help="NMBE limit, +/- %% (overrides the interval default)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if not args.csv.is_file():
            raise ValueError(f"{args.csv} not found")
        if args.params < 0:
            raise ValueError("--params must not be negative")
        rows = list(csv.DictReader(io.StringIO(read_text(args.csv))))
        if not rows or not {args.measured, args.simulated} <= set(rows[0]):
            raise ValueError(f"CSV needs the columns {args.measured} and {args.simulated}")
        pairs, skipped = [], 0
        for n, row in enumerate(rows, start=2):
            m, s = (row.get(args.measured) or "").strip(), (row.get(args.simulated) or "").strip()
            if not m or not s:
                skipped += 1
                continue
            try:
                pair = (float(m), float(s))
            except ValueError:
                raise ValueError(f"line {n}: values must be numbers") from None
            if not all(map(math.isfinite, pair)):
                raise ValueError(f"line {n}: values must be finite numbers")
            pairs.append(pair)
        result = stats(pairs, args.params)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    cv_limit, nmbe_limit = LIMITS[args.interval]
    cv_limit = args.cvrmse if args.cvrmse is not None else cv_limit
    nmbe_limit = args.nmbe if args.nmbe is not None else nmbe_limit
    ok = result["cvrmse_percent"] <= cv_limit and abs(result["nmbe_percent"]) <= nmbe_limit
    enough = result["n"] >= FULL_YEAR[args.interval]
    result.update(
        {
            "interval": args.interval,
            "skipped_rows": skipped,
            "limits": {"cvrmse_percent": cv_limit, "nmbe_percent": nmbe_limit},
            "enough_periods": enough,
            "pass": ok,
        }
    )
    if skipped:
        print(f"warning: {skipped} row(s) with an empty value skipped", file=sys.stderr)
    if not enough:
        print(
            f"warning: {result['n']} {args.interval} periods, a full year needs {FULL_YEAR[args.interval]}",
            file=sys.stderr,
        )
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        verdict = "pass" if ok else "FAIL"
        if ok and not enough:
            verdict = "within the limits, but under a full year: not evidence of calibration"
        print(
            f"{args.csv.name}: n {result['n']}, CV(RMSE) {result['cvrmse_percent']} % (limit {cv_limit}),"
            f" NMBE {result['nmbe_percent']} % (limit +/-{nmbe_limit}): {verdict}"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
