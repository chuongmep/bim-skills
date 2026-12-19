# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check Revit .addin manifests before you ship or after an install.

Reads every `.addin` file in the given files or folders and checks: well-formed XML with a
`RevitAddIns` root; each `AddIn` has a known `Type`, an `Assembly`, a valid `AddInId` (or
legacy `ClientId`) GUID and a `FullClassName`, plus `Name` (applications) or `Text`
(commands); `VendorId` is filled in; no GUID is used twice across the manifests; the
assembly exists (relative paths resolve from the manifest's folder); and the folder suits
the Revit year: from Revit 2027 the all-users folder is
`C:\\Program Files\\Autodesk\\Revit\\Addins\\<year>`, and `ProgramData` is no longer read.

Examples::

    uv run scripts/addin_manifest_check.py "%AppData%/Autodesk/Revit/Addins/2027"
    uv run scripts/addin_manifest_check.py build/ --year 2027 --no-assembly-check
    uv run scripts/addin_manifest_check.py dist/ --format issues > manifests.issues.json

The year is read from an `Addins/<year>` folder in the path, or given with `--year`.

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
import uuid
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TYPES = {"Application", "Command", "DBApplication"}
FIRST_PROGRAM_FILES_YEAR = 2027  # Revit 2027 SDK notes, last verified: 2026-12-17
SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def _child(node: ET.Element, *names: str) -> str | None:
    """Text of the first child with one of these names, case-insensitive (Revit is lenient)."""
    wanted = {n.lower() for n in names}
    for child in node:
        if child.tag.lower() in wanted:
            return (child.text or "").strip()
    return None


def _resolve_assembly(folder: Path, assembly: str) -> Path | None:
    """Resolve `<Assembly>` against the manifest folder; None if it is a Windows path on another OS."""
    normalized = assembly.replace("\\", "/")
    target = Path(normalized)
    if re.match(r"^[A-Za-z]:/", normalized) and not target.is_absolute():
        return None
    return target if target.is_absolute() else folder / target


def _year_of(path: Path, override: int | None) -> int | None:
    if override:
        return override
    match = re.search(r"[\\/]addins[\\/](\d{4})(?:[\\/]|$)", str(path.resolve()), re.I)
    return int(match.group(1)) if match else None


def check_manifest(
    path: Path, year: int | None, check_assembly: bool
) -> tuple[list[dict], list[tuple[str, str]]]:
    findings: list[dict] = []
    ids: list[tuple[str, str]] = []

    def add(rule: str, severity: str, message: str, addin: str = "") -> None:
        findings.append(
            {"file": str(path), "addin": addin, "rule": rule, "severity": severity, "message": message}
        )

    try:
        root = ET.fromstring(read_text(path))
    except ET.ParseError as err:
        add("xml", "critical", f"not well-formed XML: {err}")
        return findings, ids
    if root.tag.lower() != "revitaddins":
        add("root", "critical", f"root element is <{root.tag}>, expected <RevitAddIns>")
        return findings, ids
    addins = [n for n in root if n.tag.lower() == "addin"]
    if not addins:
        add("empty", "major", "no <AddIn> element")
    for node in addins:
        kind = node.get("Type") or node.get("type") or ""
        name = _child(node, "Name") or _child(node, "Text") or "?"
        if kind not in TYPES:
            add("type", "critical", f"Type={kind!r}; expected one of {', '.join(sorted(TYPES))}", name)
        guid = _child(node, "AddInId", "ClientId")
        if not guid:
            add("addin-id", "critical", "missing <AddInId>", name)
        else:
            try:
                ids.append((str(uuid.UUID(guid)).lower(), f"{path.name}:{name}"))
            except ValueError:
                add("addin-id", "critical", f"<AddInId> {guid!r} is not a GUID", name)
        if not _child(node, "FullClassName"):
            add("class", "critical", "missing <FullClassName>", name)
        if kind == "Application" and not _child(node, "Name"):
            add("name", "major", "Application without <Name>", name)
        if kind == "Command" and not _child(node, "Text"):
            add("text", "minor", "Command without <Text> (the External Tools label)", name)
        if not _child(node, "VendorId"):
            add("vendor", "minor", "missing <VendorId> (shown in Revit's load prompt)", name)
        assembly = _child(node, "Assembly")
        if not assembly:
            add("assembly", "critical", "missing <Assembly>", name)
        elif check_assembly:
            target = _resolve_assembly(path.parent, assembly)
            # A Windows absolute path cannot be checked on another platform.
            if target is not None and not target.is_file():
                add("assembly", "major", f"assembly not found: {target}", name)
    if year is not None:
        text = str(path.resolve()).lower().replace("/", "\\")
        if year >= FIRST_PROGRAM_FILES_YEAR and "\\programdata\\autodesk\\" in text:
            add(
                "folder",
                "critical",
                f"Revit {year} no longer loads add-ins from ProgramData; "
                f"use C:\\Program Files\\Autodesk\\Revit\\Addins\\{year} (all users) or %AppData% (one user)",
            )
        if year < FIRST_PROGRAM_FILES_YEAR and "\\program files\\autodesk\\revit\\addins\\" in text:
            add(
                "folder",
                "major",
                f"Revit {year} reads all-users add-ins from %ProgramData%, not Program Files",
            )
    return findings, ids


def collect(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            files += sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() == ".addin")
    return files


def key_names(files: list[str]) -> dict[str, str]:
    """File name for the issue key; the path as given when two files share that name."""
    counts = Counter(Path(f).name for f in files)
    return {f: Path(f).name if counts[Path(f).name] == 1 else Path(f).as_posix() for f in files}


def to_issues(findings: list[dict], paths: list[Path]) -> dict:
    issues = []
    names = key_names([str(p) for p in collect(paths)])
    for n, f in enumerate(findings, 1):
        identity = f"addin|{f['rule']}|{names[f['file']]}|{f['addin']}"
        key = hashlib.sha1(identity.encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"AM-{n:04d}",
                "title": f"{Path(f['file']).name} {f['addin']}: {f['message']}".strip(),
                "description": f["message"],
                "category": "other",
                "severity": f["severity"],
                "status": "open",
                "location": None,
                "elements": [],
                "labels": ["revit-api", "deployment"],
                "assigned_to": None,
                "data": {"key": key, "rule": f["rule"], "file": f["file"]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "programming/revit-api/addin_manifest_check",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [str(p) for p in paths],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path, help=".addin files or folders (searched recursively)")
    parser.add_argument(
        "--year", type=int, help="Revit year these manifests are for (default: from the path)"
    )
    parser.add_argument(
        "--no-assembly-check", action="store_true", help="do not check that <Assembly> files exist (staging)"
    )
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    missing = [p for p in args.paths if not p.exists()]
    if missing:
        print(f"error: {missing[0]} does not exist", file=sys.stderr)
        return 2
    files = collect(args.paths)
    if not files:
        print("error: no .addin files found", file=sys.stderr)
        return 2
    findings: list[dict] = []
    seen: dict[str, str] = {}
    no_year: list[str] = []
    for path in files:
        year = _year_of(path, args.year)
        if year is None:
            no_year.append(path.name)
        try:
            found, ids = check_manifest(path, year, not args.no_assembly_check)
        except (OSError, UnicodeDecodeError) as err:
            print(f"error: cannot read {path}: {err}", file=sys.stderr)
            return 2
        findings += found
        for guid, where in ids:
            # the same GUID in two years' folders is normal (one manifest per Revit year)
            scope = f"{year}|{guid}"
            if scope in seen:
                findings.append(
                    {
                        "file": str(path),
                        "addin": where.split(":", 1)[1],
                        "rule": "duplicate-id",
                        "severity": "major",
                        "message": f"AddInId {guid} also used by {seen[scope]}: Revit loads only one of them",
                    }
                )
            else:
                seen[scope] = where
    if no_year:
        print(
            "warning: no Addins/<year> folder in the path and no --year: folder rules not checked for "
            + ", ".join(no_year[:10])
            + (f" and {len(no_year) - 10} more" if len(no_year) > 10 else ""),
            file=sys.stderr,
        )
    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["file"]))
    if args.format == "json":
        print(json.dumps(findings, indent=2, ensure_ascii=False))
    elif args.format == "issues":
        print(json.dumps(to_issues(findings, args.paths), indent=2, ensure_ascii=False))
    else:
        for f in findings:
            print(f"{f['severity']:<8} {Path(f['file']).name} {f['addin']}: {f['message']}")
        print(f"{len(files)} manifest(s), {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
