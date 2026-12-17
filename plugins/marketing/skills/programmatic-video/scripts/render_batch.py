# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Render one video per CSV row with Remotion.

Reads a CSV, validates each row (id, required fields, maximum text lengths, numbers),
writes ``<data-dir>/<id>.json`` and runs ``npx remotion render <composition>
<out-dir>/<id>.mp4 --props=<json>`` for each valid row. Every row gets a line in the
log CSV (id, status, output, seconds, error, run time). ``--only-failed <log>`` re-runs
only the rows that failed or were invalid in that log and keeps the other entries.

Exit codes: 0 all rows rendered (or validated with --dry-run), 1 one or more rows failed
validation or rendering, 2 usage or input error.

Examples:
    uv run scripts/render_batch.py rows.csv --composition Update --required title \
        --max-length title=40 --numeric value --dry-run
    uv run scripts/render_batch.py rows.csv --composition Update --required title
    uv run scripts/render_batch.py rows.csv --composition Update --only-failed render-log.csv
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
SAFE_EXT = re.compile(r"^[A-Za-z0-9]+$")
LOG_FIELDS = ["id", "status", "output", "seconds", "error", "run"]
RETRY = {"failed", "invalid"}


def read_log(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if rows and not {"id", "status"} <= set(rows[0]):
        raise ValueError(f"{path} is not a render log (needs id and status columns)")
    return rows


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
    parser.add_argument(
        "--only-failed",
        type=Path,
        metavar="LOG",
        help="re-run only the rows whose status is failed or invalid in this earlier log; the other "
        "rows keep their entry, so the new log is still complete",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        limits = parse_limits(args.max_length)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    # On Windows npx is a .cmd run through cmd.exe: only plain ids reach the command line.
    if not SAFE_ID.match(args.composition):
        print("error: --composition must use letters, digits, '-' or '_'", file=sys.stderr)
        return 2
    if not SAFE_EXT.match(args.extension):
        print("error: --extension must use letters and digits only", file=sys.stderr)
        return 2
    previous: list[dict[str, str]] = []
    if args.only_failed:
        try:
            previous = read_log(args.only_failed)
        except (OSError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            print(f"error: cannot read --only-failed log: {exc}", file=sys.stderr)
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
    total = len(rows)
    if args.only_failed:
        retry = {r["id"] for r in previous if r.get("status") in RETRY}
        numbered = [
            (n, r)
            for n, r in enumerate(rows, start=2)
            if ((r.get(args.id_column) or "").strip() or f"line-{n}") in retry
        ]
        if not numbered:
            print(
                f"warning: no failed or invalid rows in {args.only_failed} match {args.csv}", file=sys.stderr
            )
            return 1 if retry else 0
    else:
        numbered = list(enumerate(rows, start=2))  # line 1 is the header
    run_at = time.strftime("%Y-%m-%dT%H:%M:%S")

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
    for number, row in numbered:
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

    for entry in log_rows:
        entry["run"] = run_at
    if args.only_failed:
        redone = {e["id"]: e for e in log_rows}
        kept = [{k: r.get(k, "") for k in LOG_FIELDS} for r in previous if r["id"] not in redone]
        log_rows = kept + log_rows
    with args.log.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=LOG_FIELDS)
        writer.writeheader()
        writer.writerows(log_rows)
    verb = "validated" if args.dry_run else "rendered"
    print(
        f"{len(numbered) - failed} of {len(numbered)} rows {verb} (CSV has {total}); {failed} failed; "
        f"log: {args.log}"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
