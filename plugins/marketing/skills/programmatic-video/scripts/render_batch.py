# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Render one video per CSV row with Remotion.

Reads a CSV (UTF-8, UTF-16 with BOM or cp1252; comma, semicolon or tab separated),
validates each row (id, required fields, maximum text lengths, numbers, booleans), writes
``<data-dir>/<id>.json`` and runs ``npx remotion render <composition> <out-dir>/<id>.mp4
--props=<json>`` in the Remotion project for each valid row. Every row gets a line in the
log CSV (id, status, output, seconds, error, run time); a failed render also keeps its full
output in ``<out-dir>/<id>.log``. ``--timeout`` stops the render and every process it
started. Ids that differ only in letter case are duplicates (Windows and macOS would write
the same file). ``--dry-run`` and ``--emit-node-script`` log to ``validate-log.csv``, so they
do not erase the failures in ``render-log.csv``. ``--only-failed <log>`` re-runs only the rows
that failed or were invalid in that log and keeps the other entries.

The CLI bundles the project again for every row. For more than a few dozen rows use
``--emit-node-script render-dataset.mjs``: it validates the rows, writes
``<data-dir>/manifest.json`` and a Node script that bundles once and renders each row
with ``selectComposition()`` + ``renderMedia()``. Put the script in the Remotion project and
run it there: Node looks for ``@remotion/*`` from the folder of the script.

Exit codes: 0 all rows rendered (or validated), 1 one or more rows failed validation or
rendering, 2 usage or input error (bad CSV, not a Remotion project, npx missing).

Examples:
    uv run scripts/render_batch.py rows.csv --composition Update --required title \
        --max-length title=40 --numeric value --dry-run
    uv run scripts/render_batch.py rows.csv --composition Update --project ../video \
        --required title --timeout 300 --render-arg=--crf=18
    uv run scripts/render_batch.py rows.csv --composition Update --only-failed render-log.csv
    uv run scripts/render_batch.py rows.csv --composition Update \
        --emit-node-script ../video/render-dataset.mjs
"""

from __future__ import annotations

import argparse
import codecs
import csv
import io
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]+$")
SAFE_EXT = re.compile(r"^[A-Za-z0-9]+$")
# Passed through cmd.exe on Windows (npx is a .cmd): no spaces, quotes or shell metacharacters.
SAFE_ARG = re.compile(r"^--?[A-Za-z0-9][A-Za-z0-9._=:/+-]*$")
LOG_FIELDS = ["id", "status", "output", "seconds", "error", "run"]
RETRY = {"failed", "invalid"}
TRUE = {"true", "yes", "1", "y"}
FALSE = {"false", "no", "0", "n"}
CODECS = {"mp4": "h264", "mov": "h264", "mkv": "h264", "webm": "vp8", "gif": "gif"}


def decode(data: bytes) -> str:
    """UTF-8 (with or without BOM), UTF-16 with BOM, else cp1252; NFC-normalised."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252")  # raises UnicodeDecodeError on undefined bytes
    return unicodedata.normalize("NFC", text)


def sniff_delimiter(text: str) -> str:
    header = text.split("\n", 1)[0]
    counts = {d: header.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] else ","


def visible_length(text: str) -> int:
    """Approximate user-perceived characters: combining marks, ZWJ sequences, variation
    selectors and skin-tone modifiers do not add to the count (close to grapheme clusters)."""
    count = 0
    joined = False
    for char in text:
        code = ord(char)
        if code == 0x200D:
            joined = True
            continue
        if unicodedata.combining(char) or 0xFE00 <= code <= 0xFE0F or 0x1F3FB <= code <= 0x1F3FF:
            continue
        if joined:
            joined = False
            continue
        count += 1
    return count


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
    """int or float; raises ValueError for text and OverflowError for nan or inf (invalid JSON)."""
    try:
        return int(text)
    except ValueError:
        value = float(text)
    if not math.isfinite(value):
        raise OverflowError(text)
    return value


def validate_row(
    row: dict[str, str],
    id_column: str,
    required: list[str],
    limits: dict[str, int],
    numeric: list[str],
    seen: set[str],
    boolean: list[str] | None = None,
) -> tuple[dict[str, object] | None, list[str]]:
    """Return (props, errors) for one row; props is None when the row is invalid.

    ``seen`` holds the case-folded ids already used.
    """
    errors: list[str] = []
    row_id = (row.get(id_column) or "").strip()
    if not row_id:
        errors.append(f"empty {id_column}")
    elif not SAFE_ID.match(row_id):
        errors.append(f"{id_column} {row_id!r} must use letters, digits, '-' or '_'")
    elif row_id.casefold() in seen:
        errors.append(f"duplicate {id_column} {row_id!r} (upper and lower case count as the same file)")
    if None in row:
        errors.append("more cells than the header: quote values that contain the delimiter")
    for column in required:
        if not (row.get(column) or "").strip():
            errors.append(f"missing {column}")
    for column, limit in limits.items():
        length = visible_length(row.get(column) or "")
        if length > limit:
            errors.append(f"{column} is {length} characters (max {limit})")
    props: dict[str, object] = {k: v for k, v in row.items() if k is not None}
    for column in numeric:
        value = (row.get(column) or "").strip()
        if not value:
            props[column] = None
            continue
        try:
            props[column] = to_number(value)
        except OverflowError:
            errors.append(f"{column} {value!r} is not a finite number")
        except ValueError:
            errors.append(f"{column} {value!r} is not a number")
    for column in boolean or []:
        value = (row.get(column) or "").strip().lower()
        if not value:
            props[column] = None
        elif value in TRUE:
            props[column] = True
        elif value in FALSE:
            props[column] = False
        else:
            errors.append(f"{column} {row.get(column)!r} is not a boolean (true/false, yes/no, 1/0)")
    return (None if errors else props), errors


def is_remotion_project(project: Path) -> bool:
    try:
        package = json.loads((project / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    deps = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    return "remotion" in deps


def stop_tree(process: subprocess.Popen) -> None:
    """Stop a process started by run_command and everything it started, nothing else."""
    if os.name == "nt":
        # npx.cmd runs node below cmd.exe. The open handle in ``process`` keeps the pid ours.
        if process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)  # group of its own: start_new_session
        except ProcessLookupError:
            pass
    if process.poll() is None:
        process.kill()


def run_command(
    command: list[str], cwd: str, timeout: float | None = None
) -> subprocess.CompletedProcess[str]:
    """Like subprocess.run with captured text, but a timeout ends the whole process tree.

    subprocess.run would stop only npx, then wait for the node child that still holds the pipes.
    """
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        start_new_session=os.name != "nt",
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        stop_tree(process)
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            stdout, stderr = "", "a child process outlived the timeout and may still be running\n"
        raise subprocess.TimeoutExpired(command, timeout or 0, stdout, stderr) from None
    except BaseException:  # Ctrl+C: do not leave a render behind
        stop_tree(process)
        raise
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def error_line(output: str, returncode: int) -> str:
    """The line that names the cause: the first one mentioning an error, else the last line."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in lines:
        low = line.lower()
        if "error" in low and "complete log of this run" not in low:
            return line[:300]
    return lines[-1][:300] if lines else f"exit {returncode}"


NODE_SCRIPT = """// Generated by render_batch.py: bundle once, then render every row of the manifest.
// Keep this file in the Remotion project and run it there: node {name}
// Needs @remotion/bundler and @remotion/renderer (same version as remotion).
import {{bundle}} from '@remotion/bundler';
import {{renderMedia, selectComposition}} from '@remotion/renderer';
import {{readFileSync}} from 'node:fs';
import path from 'node:path';

const manifest = JSON.parse(readFileSync({manifest}, 'utf-8'));
const serveUrl = await bundle({{entryPoint: path.resolve({entry})}});
let failed = 0;
for (const row of manifest) {{
  const inputProps = JSON.parse(readFileSync(row.props, 'utf-8'));
  try {{
    const composition = await selectComposition({{serveUrl, id: {composition}, inputProps}});
    // One video at a time: renderMedia already uses the machine's cores (concurrency).
    await renderMedia({{composition, serveUrl, codec: {codec}, outputLocation: row.output, inputProps}});
    console.log(`rendered ${{row.id}}`);
  }} catch (err) {{
    failed += 1;
    console.error(`failed ${{row.id}}: ${{err.message}}`);
  }}
}}
process.exit(failed ? 1 : 0);
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("csv", type=Path, help="input CSV, one row per video")
    parser.add_argument("--composition", required=True, help="Remotion composition id")
    parser.add_argument(
        "--project", type=Path, default=Path("."), help="Remotion project folder (default: .)"
    )
    parser.add_argument("--id-column", default="id", help="column used for file names (default: id)")
    parser.add_argument("--delimiter", choices=[",", ";", "\t"], help="CSV delimiter (default: detect)")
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
        help="maximum text length in visible characters (repeatable)",
    )
    parser.add_argument(
        "--numeric",
        action="append",
        default=[],
        metavar="COLUMN",
        help="column converted to a number in the props; empty cells become null (repeatable)",
    )
    parser.add_argument(
        "--boolean",
        action="append",
        default=[],
        metavar="COLUMN",
        help="column converted to true/false (true/false, yes/no, 1/0); empty cells become null (repeatable)",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"), help="where props JSON files go (default: data)"
    )
    parser.add_argument("--out-dir", type=Path, default=Path("out"), help="where videos go (default: out)")
    parser.add_argument(
        "--log",
        type=Path,
        help="status log CSV (default: render-log.csv; validate-log.csv with --dry-run or "
        "--emit-node-script)",
    )
    parser.add_argument("--extension", default="mp4", help="output file extension (default: mp4)")
    parser.add_argument("--timeout", type=int, help="seconds before one render is stopped and marked failed")
    parser.add_argument(
        "--render-arg",
        action="append",
        default=[],
        metavar="FLAG",
        help="extra flag for 'remotion render', written as --render-arg=--crf=18 (repeatable)",
    )
    parser.add_argument("--dry-run", action="store_true", help="validate and write JSON only; do not render")
    parser.add_argument(
        "--emit-node-script",
        type=Path,
        metavar="MJS",
        help="validate, write <data-dir>/manifest.json and a Node script that bundles once; do not render",
    )
    parser.add_argument(
        "--entry-point", default="src/index.ts", help="Remotion entry point for --emit-node-script"
    )
    parser.add_argument(
        "--format", choices=["table", "json"], default="table", help="summary format on stdout"
    )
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
    bad_args = [a for a in args.render_arg if not SAFE_ARG.match(a)]
    if bad_args:
        print(
            f"error: --render-arg must be one plain flag such as --crf=18, got {bad_args[0]!r}",
            file=sys.stderr,
        )
        return 2
    if args.timeout is not None and args.timeout <= 0:
        print("error: --timeout must be a positive number of seconds", file=sys.stderr)
        return 2
    if args.log is None:
        args.log = Path("validate-log.csv" if args.dry_run or args.emit_node_script else "render-log.csv")
    previous: list[dict[str, str]] = []
    if args.only_failed:
        try:
            previous = read_log(args.only_failed)
        except (OSError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            print(f"error: cannot read --only-failed log: {exc}", file=sys.stderr)
            return 2
    try:
        text = decode(args.csv.read_bytes())
        reader = csv.DictReader(
            io.StringIO(text, newline=""), delimiter=args.delimiter or sniff_delimiter(text)
        )
        header = reader.fieldnames or []
        rows = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        print(f"error: cannot read {args.csv}: {exc}", file=sys.stderr)
        return 2
    wanted = {args.id_column, *args.required, *limits, *args.numeric, *args.boolean}
    missing = sorted(c for c in wanted if c not in header)
    if missing:
        print(
            f"error: column(s) not in the CSV header: {', '.join(missing)} (header: {', '.join(header)}; "
            "check --delimiter)",
            file=sys.stderr,
        )
        return 2
    if any(c and header.count(c) > 1 for c in header):
        print("error: the CSV header has duplicate column names", file=sys.stderr)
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
                f"warning: no failed or invalid rows in {args.only_failed} match {args.csv}",
                file=sys.stderr,
            )
            return 1 if retry else 0
        gone = retry - {(r.get(args.id_column) or "").strip() or f"line-{n}" for n, r in numbered}
        if gone:
            print(
                f"warning: failed or invalid in {args.only_failed} but not in {args.csv}: "
                + ", ".join(sorted(gone)),
                file=sys.stderr,
            )
    else:
        numbered = list(enumerate(rows, start=2))  # line 1 is the header
    run_at = time.strftime("%Y-%m-%dT%H:%M:%S")

    render = not (args.dry_run or args.emit_node_script)
    npx = shutil.which("npx") if render else None
    project = args.project.resolve()
    if render:
        if npx is None:
            print("error: npx not found on PATH (install Node.js) or use --dry-run", file=sys.stderr)
            return 2
        if not is_remotion_project(project):
            print(
                f"error: {project} is not a Remotion project (package.json without a 'remotion' "
                "dependency); pass --project or use --dry-run",
                file=sys.stderr,
            )
            return 2

    data_dir = args.data_dir.resolve()
    out_dir = args.out_dir.resolve()
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        if render or args.emit_node_script:
            out_dir.mkdir(parents=True, exist_ok=True)
        args.log.parent.mkdir(parents=True, exist_ok=True)
        if args.emit_node_script:
            args.emit_node_script.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"error: cannot create output folder: {exc}", file=sys.stderr)
        return 2
    # With --only-failed, the rows left out keep their files: their ids stay taken.
    redo = {n for n, _ in numbered}
    seen = {
        (r.get(args.id_column) or "").strip().casefold() for n, r in enumerate(rows, start=2) if n not in redo
    }
    log_rows: list[dict[str, str]] = []
    manifest: list[dict[str, str]] = []
    failed = 0
    for number, row in numbered:
        props, errors = validate_row(
            row, args.id_column, args.required, limits, args.numeric, seen, args.boolean
        )
        row_id = (row.get(args.id_column) or "").strip() or f"line-{number}"
        if args.emit_node_script and row_id.casefold() == "manifest":
            props, errors = None, [*errors, "id 'manifest' is taken by <data-dir>/manifest.json"]
        if props is None:
            failed += 1
            log_rows.append(
                {
                    "id": row_id,
                    "status": "invalid",
                    "output": "",
                    "seconds": "",
                    "error": "; ".join(errors),
                }
            )
            print(f"line {number} ({row_id}): {'; '.join(errors)}", file=sys.stderr)
            continue
        seen.add(row_id.casefold())
        props_path = data_dir / f"{row_id}.json"
        props_path.write_text(
            json.dumps(props, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
        )
        output = out_dir / f"{row_id}.{args.extension}"
        if not render:
            manifest.append({"id": row_id, "props": str(props_path), "output": str(output)})
            log_rows.append(
                {
                    "id": row_id,
                    "status": "validated",
                    "output": str(props_path),
                    "seconds": "",
                    "error": "",
                }
            )
            continue
        start = time.monotonic()
        timed_out = ""
        command = [npx, "remotion", "render", args.composition, str(output), f"--props={props_path}"]
        command += args.render_arg
        print(f"rendering {row_id} ...", file=sys.stderr)
        try:
            result = run_command(command, cwd=str(project), timeout=args.timeout)
            returncode, stdout, stderr = result.returncode, result.stdout or "", result.stderr or ""
        except subprocess.TimeoutExpired as exc:
            timed_out = f"timed out after {args.timeout} s"
            returncode, stdout, stderr = -1, exc.stdout or "", f"{exc.stderr or ''}{timed_out}\n"
        seconds = f"{time.monotonic() - start:.1f}"
        if returncode == 0:
            log_rows.append(
                {
                    "id": row_id,
                    "status": "rendered",
                    "output": str(output),
                    "seconds": seconds,
                    "error": "",
                }
            )
        else:
            failed += 1
            if stdout.strip() and stderr.strip():
                # Keep both streams: the cause is usually in stderr, progress and context in stdout.
                full = f"--- stdout ---\n{stdout.rstrip()}\n--- stderr ---\n{stderr.rstrip()}\n"
            else:
                full = stdout or stderr
            (out_dir / f"{row_id}.log").write_text(full, encoding="utf-8")
            log_rows.append(
                {
                    "id": row_id,
                    "status": "failed",
                    "output": str(out_dir / f"{row_id}.log"),
                    "seconds": seconds,
                    "error": timed_out or error_line(full, returncode),
                }
            )

    if args.emit_node_script:
        manifest_path = data_dir / "manifest.json"
        try:
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            args.emit_node_script.write_text(
                NODE_SCRIPT.format(
                    name=args.emit_node_script.name,
                    manifest=json.dumps(str(manifest_path)),
                    entry=json.dumps(args.entry_point),
                    composition=json.dumps(args.composition),
                    codec=json.dumps(CODECS.get(args.extension.lower(), "h264")),
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"error: cannot write {args.emit_node_script}: {exc}", file=sys.stderr)
            return 2
        print(
            f"wrote {args.emit_node_script} and {manifest_path}; run in the Remotion project: "
            f"node {args.emit_node_script.name}",
            file=sys.stderr,
        )
        if not any(is_remotion_project(p) for p in args.emit_node_script.resolve().parents):
            print(
                f"warning: {args.emit_node_script} is not inside a Remotion project: Node will not find "
                "@remotion/bundler from there",
                file=sys.stderr,
            )

    for entry in log_rows:
        entry["run"] = run_at
    if args.only_failed:
        redone = {e["id"]: e for e in log_rows}
        kept = [{k: r.get(k, "") for k in LOG_FIELDS} for r in previous if r["id"] not in redone]
        log_rows = kept + log_rows
    try:
        with args.log.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=LOG_FIELDS)
            writer.writeheader()
            writer.writerows(log_rows)
    except OSError as exc:
        print(f"error: cannot write {args.log}: {exc}", file=sys.stderr)
        return 2
    verb = "rendered" if render else "validated"
    if args.format == "json":
        summary = {
            "rows": len(numbered),
            "csv_rows": total,
            "ok": len(numbered) - failed,
            "failed": failed,
            "status": verb,
            "log": str(args.log),
        }
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"{len(numbered) - failed} of {len(numbered)} rows {verb} (CSV has {total}); {failed} failed; "
            f"log: {args.log}"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
