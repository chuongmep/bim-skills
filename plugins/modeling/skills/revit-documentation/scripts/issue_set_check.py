# /// script
# requires-python = ">=3.10"
# ///
"""Check an exported drawing issue (PDF/DWG files in a folder) against the drawing register.

The register is a CSV export of the sheet list schedule (one row per sheet). Each file name
is parsed with --pattern (default "{number}_{rev}_{name}") and matched to the register by
sheet number. When the register has the number more than once (Sheet Collections), the
sheet name and revision decide which row a file belongs to.

Flags:
  missing         a register sheet with no exported file (per extension)
  extra           a file that matches no register sheet, or does not fit --pattern
  duplicate       two files for the same sheet number and extension
  rev-mismatch    the revision in the file name differs from the register
  name-mismatch   the sheet name in the file name differs from the register (compared
                  without case, spaces and punctuation, so "Ground_Floor" = "Ground Floor")
  duplicate-number  a sheet number on two register rows; with --collection-col only when
                  both rows are in the same collection
  no-number       a register row with a name or revision but no sheet number
  not-checked     --pattern has {rev} or {name} but the register has no such column; pass
                  --rev-col "" or --name-col "" to leave it out on purpose

Standard library only. The register can be comma, semicolon or tab separated, UTF-8 (with
or without BOM), UTF-16 or cp1252. Title lines above the header row are skipped.

Examples::

    uv run scripts/issue_set_check.py issue/ --register register.csv
    uv run scripts/issue_set_check.py issue/ --register register.csv --ext pdf,dwg --format json
    uv run scripts/issue_set_check.py issue/ --register register.csv --pattern "{number}-{rev} {name}"
    uv run scripts/issue_set_check.py issue/ --register register.csv --collection-col "Sheet Collection"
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

FIELDS = ("number", "rev", "name", "collection")
TITLE_LINES = 10  # the header row is looked for in this many lines
SEVERITY = {
    "missing": "major",
    "duplicate": "major",
    "rev-mismatch": "major",
    "duplicate-number": "major",
    "no-number": "major",
    "not-checked": "major",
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
    """{number}, {rev}, {name} and {collection} become named groups; the last one is greedy."""
    parts = re.split(r"(\{(?:number|rev|name|collection)\})", pattern)
    fields = [p[1:-1] for p in parts if p[1:-1] in FIELDS and p.startswith("{")]
    if "number" not in fields or len(fields) != len(set(fields)):
        raise ValueError("--pattern needs {number} once, and {rev} / {name} / {collection} at most once")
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


def sniff(line: str) -> type[csv.Dialect]:
    try:
        return csv.Sniffer().sniff(line, delimiters=",;\t")
    except csv.Error:
        return csv.excel


def header_line(lines: list[str], number_col: str) -> int:
    """Index of the header row: Revit can export the schedule title above it."""
    for i, line in enumerate(lines[:TITLE_LINES]):
        for cells in csv.reader([line], dialect=sniff(line)):
            if any(c.strip().casefold() == number_col.casefold() for c in cells):
                return i
    return 0


def load_register(path: Path, columns: dict[str, str | None]) -> tuple[list[dict], list[dict]]:
    """The sheet rows, and the findings about the register itself."""
    lines = read_text(path).split("\n")
    start = header_line(lines, columns["number"] or "")
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])), dialect=sniff(lines[start]))
    findings: list[dict] = []
    header = [h.strip() for h in reader.fieldnames or []]
    found = {}
    for field, wanted in columns.items():
        if wanted is None:
            continue
        match = next((h for h in header if h.casefold() == wanted.casefold()), None)
        if match is None:
            if field in ("number", "collection"):
                raise ValueError(f"register has no column {wanted!r} (columns: {', '.join(header)})")
            detail = f"register has no column {wanted!r}: {field} not checked"
            print(f"warning: {detail}", file=sys.stderr)
            findings.append(
                {"rule": "not-checked", "detail": detail, "sheet": "", "file": "", "scope": field}
            )
        found[field] = match
    rows = []
    for row in reader:
        line = start + reader.line_num
        if any(v.strip() for v in row.pop(None, None) or []):
            raise ValueError(f"register line {line} has more values than the header")
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        entry = {f: row.get(col, "") if col else None for f, col in found.items()}
        if entry.get("number"):
            rows.append(entry)
        elif any(entry.values()):
            text = " ".join(v for v in entry.values() if v)
            detail = f"register line {line}: {text!r} has no sheet number"
            findings.append({"rule": "no-number", "detail": detail, "sheet": "", "file": "", "scope": text})
    if not rows:
        raise ValueError("register has no sheet rows")
    return rows, findings


def match_score(groups: dict[str, str], sheet: dict) -> int:
    """How well a file name fits a register row with the same number: name first, then revision."""
    same_name = bool(sheet.get("name")) and squash(groups.get("name", "")) == squash(sheet["name"])
    return 2 * same_name + (sheet.get("rev") is not None and groups.get("rev", "").strip() == sheet["rev"])


def check(
    folder: Path, register: list[dict], regex: re.Pattern[str], exts: list[str], findings: list[dict]
) -> dict:
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower().lstrip(".") in exts)
    by_number: dict[str, list[int]] = {}  # number -> register rows; collections can repeat a number
    for i, sheet in enumerate(register):
        by_number.setdefault(sheet["number"].casefold(), []).append(i)

    def add(rule: str, detail: str, sheet: str = "", file: str = "", scope: str = "") -> None:
        findings.append({"rule": rule, "detail": detail, "sheet": sheet, "file": file, "scope": scope})

    def label(sheet: dict) -> str:
        place = f" [{sheet['collection']}]" if sheet.get("collection") else ""
        return f"{sheet['number']} {sheet.get('name') or ''}".strip() + place

    for rows in by_number.values():
        groups: dict[str, list[int]] = {}
        for i in rows:
            groups.setdefault((register[i].get("collection") or "").casefold(), []).append(i)
        for same in groups.values():
            if len(same) > 1:
                first = register[same[0]]
                names = ", ".join(repr(register[i].get("name") or "") for i in same)
                where = f" in collection {first['collection']!r}" if first.get("collection") else ""
                detail = f"{first['number']} is on {len(same)} register rows{where}: {names}"
                add("duplicate-number", detail, first["number"], scope=first.get("collection") or "")

    # (number, extension) -> files with their parsed name and candidate register rows
    wanted: dict[tuple[str, str], list[tuple[Path, dict[str, str], list[int]]]] = {}
    for path in files:
        ext = path.suffix.lower().lstrip(".")
        m = regex.match(unicodedata.normalize("NFC", path.stem))
        parsed = m.groupdict() if m else {}
        number = parsed.get("number", "").strip().casefold()
        rows = by_number.get(number, [])
        if rows and "collection" in parsed:
            own = squash(parsed["collection"])
            rows = [i for i in rows if squash(register[i].get("collection") or "") == own]
        if not rows:
            what = f"sheet {parsed['number']!r}" if m else ""
            if m and "collection" in parsed:
                what += f" in collection {parsed['collection']!r}"
            why = f"{what} not in the register" if m else "does not fit --pattern"
            add("extra", f"{path.name}: {why}", file=path.name)
            continue
        wanted.setdefault((number, ext), []).append((path, parsed, rows))

    matched: dict[tuple[int, str], str] = {}
    for (number, ext), group in wanted.items():
        pairs = [(n, i) for n, (_, _, rows) in enumerate(group) for i in rows]
        if len(by_number[number]) > 1:  # the best name and revision match first
            pairs.sort(key=lambda p, group=group: -match_score(group[p[0]][1], register[p[1]]))
        taken: set[int] = set()
        for n, i in pairs:
            if n in taken or (i, ext) in matched:
                continue
            taken.add(n)
            path, parsed, _ = group[n]
            sheet = register[i]
            matched[i, ext] = path.name
            if "rev" in parsed and sheet.get("rev") is not None and parsed["rev"].strip() != sheet["rev"]:
                detail = f"{path.name}: revision {parsed['rev']!r}, register {sheet['rev']!r}"
                add("rev-mismatch", detail, sheet["number"], path.name)
            name = sheet.get("name")
            if "name" in parsed and name is not None and squash(parsed["name"]) != squash(name):
                add("name-mismatch", f"{path.name}: register name {name!r}", sheet["number"], path.name)
        for n, (path, _, rows) in enumerate(group):
            if n not in taken:
                others = ", ".join(matched[i, ext] for i in rows)
                add("duplicate", f"{path.name} and {others}", register[rows[0]]["number"], path.name)
    for i, sheet in enumerate(register):
        for ext in exts:
            if (i, ext) not in matched:
                # more goes into the key only where the plain one would repeat
                scope = [ext] if len(exts) > 1 else []
                scope += [label(sheet)] if len(by_number[sheet["number"].casefold()]) > 1 else []
                add("missing", f"{label(sheet)}: no .{ext} file", sheet["number"], scope="|".join(scope))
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
                "key": key(
                    "issue_set_check", f["rule"], f["sheet"], f["file"], *([f["scope"]] if f["scope"] else [])
                ),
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
    parser.add_argument(
        "--collection-col",
        help="register column with the Sheet Collection: numbers must be unique per collection only",
    )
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
            "rev": (args.rev_col or None) if "rev" in fields else None,
            "name": (args.name_col or None) if "name" in fields else None,
            "collection": args.collection_col or None,
        }
        if "collection" in fields and not args.collection_col:
            raise ValueError("--pattern with {collection} needs --collection-col")
        register, findings = load_register(args.register, columns)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    info = check(args.folder, register, regex, exts, findings)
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
