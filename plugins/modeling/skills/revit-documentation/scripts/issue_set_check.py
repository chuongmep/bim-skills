# /// script
# requires-python = ">=3.10"
# ///
"""Check an exported drawing issue (PDF/DWG files in a folder) against the drawing register.

The register is a CSV export of the sheet list schedule (one row per sheet). Each file name
is parsed with --pattern (default "{number}_{rev}_{name}") and matched to the register by
sheet number.

Flags:
  missing         a register sheet with no exported file (per extension)
  extra           a file that matches no register sheet, or does not fit --pattern
  duplicate       two files for the same sheet number and extension
  rev-mismatch    the revision in the file name differs from the register
  name-mismatch   the sheet name in the file name differs from the register (compared
                  without case, spaces and punctuation, so "Ground_Floor" = "Ground Floor")

Standard library only. The register can be comma, semicolon or tab separated, UTF-8 (with
or without BOM), UTF-16 or cp1252.

Examples::

    uv run scripts/issue_set_check.py issue/ --register register.csv
    uv run scripts/issue_set_check.py issue/ --register register.csv --ext pdf,dwg --format json
    uv run scripts/issue_set_check.py issue/ --register register.csv --pattern "{number}-{rev} {name}"
    uv run scripts/issue_set_check.py issue/ --register register.csv --format issues > issue-issues.json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ("number", "rev", "name")
SEVERITY = {
    "missing": "major",
    "duplicate": "major",
    "rev-mismatch": "major",
    "extra": "minor",
    "name-mismatch": "minor",
}


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    elif raw.startswith(b"\xef\xbb\xbf"):
        text = raw[3:].decode("utf-8")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def pattern_regex(pattern: str) -> re.Pattern[str]:
    """{number}, {rev} and {name} become named groups; the last one is greedy."""
    parts = re.split(r"(\{(?:number|rev|name)\})", pattern)
    fields = [p[1:-1] for p in parts if p[1:-1] in FIELDS and p.startswith("{")]
    if "number" not in fields or len(fields) != len(set(fields)):
        raise ValueError("--pattern needs {number} once, and {rev} / {name} at most once")
    out = []
    for p in parts:
        if p.startswith("{") and p[1:-1] in FIELDS:
            last = p[1:-1] == fields[-1]
            out.append(f"(?P<{p[1:-1]}>.+)" if last else f"(?P<{p[1:-1]}>.*?)")
        else:
            out.append(re.escape(p))
    return re.compile("^" + "".join(out) + "$")


def squash(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFC", text).casefold())


def load_register(path: Path, columns: dict[str, str | None]) -> list[dict]:
    text = read_text(path)
    try:
        dialect = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    header = [h.strip() for h in reader.fieldnames or []]
    found = {}
    for field, wanted in columns.items():
        if wanted is None:
            continue
        match = next((h for h in header if h.casefold() == wanted.casefold()), None)
        if match is None:
            if field == "number":
                raise ValueError(f"register has no column {wanted!r} (columns: {', '.join(header)})")
            print(f"warning: register has no column {wanted!r}; {field} not checked", file=sys.stderr)
        found[field] = match
    rows = []
    for row in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        entry = {f: row.get(col, "") if col else None for f, col in found.items()}
        if entry.get("number"):
            rows.append(entry)
    if not rows:
        raise ValueError("register has no sheet rows")
    return rows


def check(folder: Path, register: list[dict], regex: re.Pattern[str], exts: list[str]) -> dict:
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower().lstrip(".") in exts)
    by_number = {r["number"].casefold(): r for r in register}
    findings: list[dict] = []
    seen: dict[tuple[str, str], str] = {}

    def add(rule: str, detail: str, sheet: str = "", file: str = "") -> None:
        findings.append({"rule": rule, "detail": detail, "sheet": sheet, "file": file})

    for path in files:
        ext = path.suffix.lower().lstrip(".")
        m = regex.match(unicodedata.normalize("NFC", path.stem))
        sheet = by_number.get(m["number"].strip().casefold()) if m else None
        if sheet is None:
            why = "does not fit --pattern" if m is None else f"sheet {m['number']!r} not in the register"
            add("extra", f"{path.name}: {why}", file=path.name)
            continue
        number = sheet["number"]
        if (number.casefold(), ext) in seen:
            add("duplicate", f"{path.name} and {seen[(number.casefold(), ext)]}", number, path.name)
            continue
        seen[(number.casefold(), ext)] = path.name
        groups = m.groupdict()
        if "rev" in groups and sheet.get("rev") is not None and groups["rev"].strip() != sheet["rev"]:
            add(
                "rev-mismatch",
                f"{path.name}: revision {groups['rev']!r}, register {sheet['rev']!r}",
                number,
                path.name,
            )
        if "name" in groups and sheet.get("name") and squash(groups["name"]) != squash(sheet["name"]):
            add("name-mismatch", f"{path.name}: register name {sheet['name']!r}", number, path.name)
    for sheet in register:
        for ext in exts:
            if (sheet["number"].casefold(), ext) not in seen:
                add(
                    "missing",
                    f"{sheet['number']} {sheet.get('name') or ''}: no .{ext} file".strip(),
                    sheet["number"],
                )
    return {
        "folder": str(folder),
        "extensions": exts,
        "sheets": len(register),
        "files": len(files),
        "findings": findings,
    }


def key(*parts: object) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def to_issues(info: dict) -> dict:
    issues = [
        {
            "id": f"IS-{n:04d}",
            "title": f"{f['rule']}: {f['detail']}"[:120],
            "description": f["detail"],
            "category": "naming" if f["rule"] in ("extra", "name-mismatch") else "data",
            "severity": SEVERITY[f["rule"]],
            "status": "open",
            "location": None,
            "elements": [],
            "labels": ["drawing-issue"],
            "assigned_to": None,
            "data": {
                "rule": f["rule"],
                "sheet": f["sheet"],
                "file": f["file"],
                "key": key("issue_set_check", f["rule"], f["sheet"], f["file"]),
            },
        }
        for n, f in enumerate(info["findings"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": "modeling/revit-documentation",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [info["folder"]],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="folder with the exported PDF/DWG files")
    parser.add_argument("--register", type=Path, required=True, help="CSV export of the sheet list")
    parser.add_argument("--pattern", default="{number}_{rev}_{name}", help="file name pattern (no extension)")
    parser.add_argument("--ext", default="pdf", help="comma-separated extensions expected per sheet (pdf)")
    parser.add_argument("--number-col", default="Sheet Number", help="register column (Sheet Number)")
    parser.add_argument("--rev-col", default="Current Revision", help="register column (Current Revision)")
    parser.add_argument("--name-col", default="Sheet Name", help="register column (Sheet Name)")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.folder.is_dir():
        print(f"error: {args.folder} is not a folder", file=sys.stderr)
        return 2
    if not args.register.is_file():
        print(f"error: {args.register} not found", file=sys.stderr)
        return 2
    exts = [e.strip().lower().lstrip(".") for e in args.ext.split(",") if e.strip()]
    if not exts:
        print("error: --ext is empty", file=sys.stderr)
        return 2
    try:
        regex = pattern_regex(args.pattern)
        fields = set(regex.groupindex)
        columns = {
            "number": args.number_col,
            "rev": args.rev_col if "rev" in fields else None,
            "name": args.name_col if "name" in fields else None,
        }
        register = load_register(args.register, columns)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    info = check(args.folder, register, regex, exts)
    if not info["files"]:
        print(f"warning: no .{'/.'.join(exts)} files in {args.folder}", file=sys.stderr)
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(info), indent=2, ensure_ascii=False))
    else:
        print(f"{info['folder']}: {info['files']} file(s), {info['sheets']} sheet(s) in the register")
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
