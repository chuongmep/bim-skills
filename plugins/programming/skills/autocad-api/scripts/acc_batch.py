# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Run an AutoCAD script (.scr) over many DWG files with accoreconsole, safely.

For each drawing: copy it to --out (the source is never opened), run
`accoreconsole.exe /i <copy> /s <script> /l <language>` (plus `/product C3D` and
`/isolate` when asked), decode the console log (UTF-16 with NULs, or UTF-8/cp1252), save it
to <out>/logs, look for error lines, and check that the copy was saved when the script is
meant to save. The exit code of accoreconsole is not trusted; the log and the file are.

Examples::

    uv run scripts/acc_batch.py in/ --script run.scr --out out/
    uv run scripts/acc_batch.py in/ --script c3d.scr --product C3D --version 2027 --format json
    uv run scripts/acc_batch.py a.dwg b.dwg --script audit.scr --out out/ --no-save-check --isolate

The copies keep the drawing's file name, so two drawings with the same name (in different
folders) are refused before anything runs: batch them into separate --out folders.

Windows only for real runs (accoreconsole ships with AutoCAD and its verticals).

Exit codes: 0 every drawing ran clean, 1 at least one drawing failed, timed out, logged an
error or was not saved, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

# Lines that mean a command did not do what the script asked (case-insensitive).
ERROR_PATTERNS = [
    r"Unknown command",
    r"\*Invalid\*",
    r"\berror\b",
    r"\bfailed\b",
    r"\bexception\b",
    r"Cannot find",
    r"not loaded",
]

Runner = Callable[[list[str], float], tuple[int | None, bytes]]


def run_process(cmd: list[str], timeout: float) -> tuple[int | None, bytes]:
    """Run accoreconsole; returns (exit code or None on timeout, combined output)."""
    try:
        done = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, check=False
        )
        return done.returncode, done.stdout
    except subprocess.TimeoutExpired as err:
        return None, err.stdout or b""


def decode_log(raw: bytes) -> str:
    """accoreconsole writes UTF-16 LE on most releases: NUL bytes give it away."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="replace")
    elif raw.count(b"\x00") > len(raw) // 4:
        text = raw.decode("utf-16-le", errors="replace")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
    return text.replace("\x00", "").replace("\r\n", "\n")


def read_script(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def find_accoreconsole(version: int, explicit: str | None) -> Path | None:
    if explicit:
        return Path(explicit)
    base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Autodesk"
    for folder in (f"AutoCAD {version}", f"AutoCAD LT {version}"):
        candidate = base / folder / "accoreconsole.exe"
        if candidate.is_file():
            return candidate
    return None


def collect(inputs: list[Path]) -> list[Path]:
    """The drawings to run, each once. ValueError on a bad input or two drawings with one name."""
    files: dict[Path, Path] = {}  # resolved path -> path as given
    for path in inputs:
        if path.is_dir():
            found = sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() == ".dwg")
            if not found:
                print(f"warning: no .dwg files in {path}", file=sys.stderr)
        elif path.is_file() and path.suffix.lower() == ".dwg":
            found = [path]
        else:
            raise ValueError(f"{path} is not an existing .dwg file or folder")
        for p in found:
            files.setdefault(p.resolve(), p)
    by_name: dict[str, Path] = {}
    for p in files.values():
        other = by_name.setdefault(p.name.casefold(), p)
        if other is not p:
            raise ValueError(
                f"{other} and {p} have the same name and would overwrite each other in --out; "
                "run them separately with different --out folders"
            )
    return list(files.values())


def run_batch(args: argparse.Namespace, sources: list[Path], acc: Path, runner: Runner) -> list[dict]:
    out = Path(args.out)
    logs = out / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    patterns = [re.compile(p, re.I) for p in ERROR_PATTERNS + (args.error_pattern or [])]
    results = []
    profile_root = Path(tempfile.mkdtemp(prefix="acc_batch_")) if args.isolate else None
    for source in sources:
        copy = out / source.name
        if copy.resolve() == source.resolve():
            results.append({"file": source.name, "status": "error", "detail": "--out is the input folder"})
            continue
        shutil.copy2(source, copy)
        before = copy.stat().st_mtime_ns
        cmd = [str(acc), "/i", str(copy), "/s", str(Path(args.script).resolve()), "/l", args.language]
        if args.product:
            cmd += ["/product", args.product]
        if profile_root is not None:
            cmd += ["/isolate", "acc_batch", str(profile_root)]
        code, raw = runner(cmd, args.timeout)
        log = decode_log(raw)
        (logs / f"{source.stem}.log").write_text(log, encoding="utf-8")
        errors = [line.strip() for line in log.splitlines() if any(p.search(line) for p in patterns)]
        saved = copy.stat().st_mtime_ns > before
        if code is None:
            status = "timeout"
        elif errors:
            status = "error"
        elif not args.no_save_check and not saved:
            status = "not-saved"
        else:
            status = "ok"
        results.append(
            {
                "file": source.name,
                "status": status,
                "exit_code": code,
                "saved": saved,
                "errors": errors[:10],
                "log": str(logs / f"{source.stem}.log"),
            }
        )
        print(f"{source.name}: {status}", file=sys.stderr)
    return results


def main(argv: list[str] | None = None, runner: Runner | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("inputs", nargs="+", type=Path, help="DWG files or folders (not recursive)")
    parser.add_argument("--script", required=True, type=Path, help=".scr file, one command per line")
    parser.add_argument("--out", required=True, type=Path, help="folder for the copies and logs")
    parser.add_argument("--version", type=int, default=2027, help="AutoCAD year to find (default 2027)")
    parser.add_argument("--accoreconsole", help="full path to accoreconsole.exe (overrides --version)")
    parser.add_argument("--product", help="vertical to load, e.g. C3D for Civil 3D")
    parser.add_argument("--language", default="en-US", help="language pack (default en-US)")
    parser.add_argument(
        "--isolate", action="store_true", help="run with a throw-away user profile (/isolate)"
    )
    parser.add_argument("--timeout", type=float, default=600, help="seconds per drawing (default 600)")
    parser.add_argument(
        "--no-save-check", action="store_true", help="the script does not save (audit, export)"
    )
    parser.add_argument(
        "--error-pattern", action="append", help="extra regex that marks a log line as an error"
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.script.is_file():
        print(f"error: script {args.script} not found", file=sys.stderr)
        return 2
    try:
        script = read_script(args.script)
    except (OSError, UnicodeDecodeError) as err:
        print(f"error: cannot read {args.script}: {err}", file=sys.stderr)
        return 2
    if not script.endswith(("\n", "\r")):
        print(
            "warning: the script does not end with a newline; its last command may never run", file=sys.stderr
        )
    if not re.search(r"(?im)^\s*_?\.?(Q?SAVE|SAVEAS)\b", script) and not args.no_save_check:
        print(
            "warning: no SAVE/QSAVE/SAVEAS in the script; pass --no-save-check if that is intended",
            file=sys.stderr,
        )
    try:
        sources = collect(args.inputs)
    except (OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    if not sources:
        print("error: no .dwg files in the inputs", file=sys.stderr)
        return 2
    acc = find_accoreconsole(args.version, args.accoreconsole)
    if runner is None and (acc is None or not acc.is_file()):
        print(
            f"error: accoreconsole.exe not found for AutoCAD {args.version}; pass --accoreconsole PATH",
            file=sys.stderr,
        )
        return 2
    try:
        results = run_batch(args, sources, acc or Path("accoreconsole.exe"), runner or run_process)
    except OSError as err:  # unreadable drawing, --out not writable, accoreconsole does not start
        print(f"error: {err}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            first = r.get("errors", [""])[0] if r.get("errors") else r.get("detail", "")
            print(f"{r['status']:<10} {r['file']}  {first}".rstrip())
        bad = sum(r["status"] != "ok" for r in results)
        print(f"{len(results)} drawing(s), {bad} with problems")
    return 1 if any(r["status"] != "ok" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
