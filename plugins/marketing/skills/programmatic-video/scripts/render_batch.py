# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Render one video per CSV row with Remotion.

Reads a CSV, validates each row (id, required fields, maximum text lengths, numbers),
writes ``<data-dir>/<id>.json`` and runs ``npx remotion render <composition>
<out-dir>/<id>.mp4 --props=<json>`` for each valid row. Every row gets a line in the
log CSV (id, status, output, seconds, error).

Exit codes: 0 all rows rendered (or validated with --dry-run), 1 one or more rows failed
validation or rendering, 2 usage or input error.

Examples:
    uv run scripts/render_batch.py rows.csv --composition Update --required title \
        --max-length title=40 --numeric value --dry-run
    uv run scripts/render_batch.py rows.csv --composition Update --required title
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
LOG_FIELDS = ["id", "status", "output", "seconds", "error"]


def parse_limits(items: list[str]) -> dict[str, int]:
    limits: dict[str, int] = {}
    for item in items:
        column, sep, number = item.partition("=")
        if not sep or not column or not number.isdigit():
            raise ValueError(f"--max-length expects COLUMN=N, got {item!r}")
        limits[column] = int(number)
    return limits


def to_number(text: str) -> int | float:
    try:
        return int(text)
    except ValueError:
        return float(text)


def validate_row(
    row: dict[str, str],
    id_column: str,
    required: list[str],
    limits: dict[str, int],
    numeric: list[str],
    seen: set[str],
) -> tuple[dict[str, object] | None, list[str]]:
    """Return (props, errors) for one row; props is None when the row is invalid."""
    errors: list[str] = []
    row_id = (row.get(id_column) or "").strip()
    if not row_id:
        errors.append(f"empty {id_column}")
    elif not SAFE_ID.match(row_id):
        errors.append(f"{id_column} {row_id!r} must use letters, digits, '-' or '_'")
    elif row_id in seen:
        errors.append(f"duplicate {id_column} {row_id!r}")
    for column in required:
        if not (row.get(column) or "").strip():
            errors.append(f"missing {column}")
    for column, limit in limits.items():
        value = row.get(column) or ""
        if len(value) > limit:
            errors.append(f"{column} is {len(value)} characters (max {limit})")
    props: dict[str, object] = {k: v for k, v in row.items() if k is not None}
    for column in numeric:
        value = (row.get(column) or "").strip()
        if not value:
            continue
        try:
            props[column] = to_number(value)
        except ValueError:
            errors.append(f"{column} {value!r} is not a number")
    return (None if errors else props), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("csv", type=Path, help="input CSV, one row per video")
    parser.add_argument("--composition", required=True, help="Remotion composition id")
    parser.add_argument("--id-column", default="id", help="column used for file names (default: id)")
    parser.add_argument(
        "--required",
        action="append",
        default=[],
        metavar="COLUMN",
        help="column that must not be empty (repeatable)",
    )
    parser.add_argument(
        "--max-length",
        action="append",
        default=[],
        metavar="COLUMN=N",
        help="maximum text length (repeatable)",
    )
    parser.add_argument(
        "--numeric",
        action="append",
        default=[],
        metavar="COLUMN",
        help="column converted to a number in the props (repeatable)",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"), help="where props JSON files go (default: data)"
    )
    parser.add_argument("--out-dir", type=Path, default=Path("out"), help="where videos go (default: out)")
    parser.add_argument(
        "--log", type=Path, default=Path("render-log.csv"), help="status log CSV (default: render-log.csv)"
    )
    parser.add_argument("--extension", default="mp4", help="output file extension (default: mp4)")
    parser.add_argument("--dry-run", action="store_true", help="validate and write JSON only; do not render")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        limits = parse_limits(args.max_length)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        with args.csv.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            header = reader.fieldnames or []
            rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        print(f"error: cannot read {args.csv}: {exc}", file=sys.stderr)
        return 2
    wanted = {args.id_column, *args.required, *limits, *args.numeric}
    missing = sorted(c for c in wanted if c not in header)
    if missing:
        print(f"error: column(s) not in the CSV header: {', '.join(missing)}", file=sys.stderr)
        return 2
    if not rows:
        print(f"error: {args.csv} has no data rows", file=sys.stderr)
        return 2

    npx = None if args.dry_run else shutil.which("npx")
    if not args.dry_run and npx is None:
        print("error: npx not found on PATH (install Node.js) or use --dry-run", file=sys.stderr)
        return 2

    args.data_dir.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        args.out_dir.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    log_rows: list[dict[str, str]] = []
    failed = 0
    for number, row in enumerate(rows, start=2):  # line 1 is the header
        props, errors = validate_row(row, args.id_column, args.required, limits, args.numeric, seen)
        row_id = (row.get(args.id_column) or "").strip() or f"line-{number}"
        if props is None:
            failed += 1
            log_rows.append(
                {"id": row_id, "status": "invalid", "output": "", "seconds": "", "error": "; ".join(errors)}
            )
            print(f"line {number} ({row_id}): {'; '.join(errors)}", file=sys.stderr)
            continue
        seen.add(row_id)
        props_path = args.data_dir / f"{row_id}.json"
        props_path.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")
        output = args.out_dir / f"{row_id}.{args.extension}"
        if args.dry_run:
            log_rows.append(
                {"id": row_id, "status": "validated", "output": str(props_path), "seconds": "", "error": ""}
            )
            continue
        start = time.monotonic()
        command = [npx, "remotion", "render", args.composition, str(output), f"--props={props_path}"]
        print(f"rendering {row_id} ...", file=sys.stderr)
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        seconds = f"{time.monotonic() - start:.1f}"
        if result.returncode == 0:
            log_rows.append(
                {"id": row_id, "status": "rendered", "output": str(output), "seconds": seconds, "error": ""}
            )
        else:
            failed += 1
            tail = (result.stderr or result.stdout).strip().splitlines()[-1:] or [f"exit {result.returncode}"]
            log_rows.append(
                {"id": row_id, "status": "failed", "output": "", "seconds": seconds, "error": tail[0]}
            )

    with args.log.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=LOG_FIELDS)
        writer.writeheader()
        writer.writerows(log_rows)
    done = len(rows) - failed
    verb = "validated" if args.dry_run else "rendered"
    print(f"{done} of {len(rows)} rows {verb}; {failed} failed; log: {args.log}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
