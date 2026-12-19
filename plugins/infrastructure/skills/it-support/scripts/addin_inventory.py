# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""List Revit add-in manifests (.addin) per year and scope, and flag the usual faults.

Reads every ``.addin`` under the per-user (``%AppData%``), all-users ProgramData and
Program Files add-in folders of this machine, or under ``--root`` (a copied folder or a
remote ``\\\\pc\\c$`` share). Flags:

* ``programdata-2027``  a manifest for Revit 2027 or later in ProgramData (2027 no longer reads it)
* ``missing-assembly``  the DLL named by ``<Assembly>`` does not exist
* ``duplicate-id``      two manifests for the same Revit year use one ``AddInId`` (a bundle counts
                        for every year it targets)
* ``framework``         the DLL targets a .NET runtime the Revit year cannot load
* ``unreadable``        the manifest is not valid XML
* ``bundle-year-unknown`` a ``.bundle`` manifest has no year in its path or PackageContents.xml
* ``not-standard`` / ``missing-standard``  with ``--expect``: add-ins not on, or missing from, the firm list

Bundle manifests (``ApplicationPlugins/<name>.bundle``) take their target year(s) from the
path (for example ``Contents/2027``) or, when the path has none, from ``SeriesMin`` /
``SeriesMax`` / ``AppVersion`` in the bundle's ``PackageContents.xml``. A bundle without
either is flagged ``bundle-year-unknown`` and does not count as missing for ``--expect``.

Read-only. Exit 0 nothing flagged, 1 something flagged, 2 usage or input error.

    uv run addin_inventory.py
    uv run addin_inventory.py --root D:/backup/pc-042 --expect standard.json --format json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SOURCE = "infrastructure/addin_inventory"
YEAR = re.compile(r"^20\d\d$")
SEVERITY = {
    "programdata-2027": "major",
    "missing-assembly": "major",
    "duplicate-id": "major",
    "framework": "major",
    "unreadable": "major",
    "missing-standard": "major",
    "not-standard": "minor",
    "bundle-year-unknown": "minor",
}


@dataclass
class AddIn:
    manifest: str
    year: str  # "2026", or "bundle" / "?" when the path does not say
    scope: str  # user, programdata, programfiles, other
    name: str = ""
    addin_id: str = ""
    assembly: str = ""
    kind: str = ""
    framework: str = ""
    flags: list[str] = field(default_factory=list)
    years: list[str] = field(default_factory=list)


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        text = data[3:].decode("utf-8")
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def scope_of(path: Path) -> str:
    """The add-in folder nearest to the manifest decides (a temp folder may sit under AppData)."""
    for part in reversed([p.lower() for p in path.parts]):
        if part in ("appdata", "roaming"):
            return "user"
        if part == "programdata":
            return "programdata"
        if part.startswith("program files"):
            return "programfiles"
    return "other"


def year_of(path: Path) -> str:
    for part in reversed(path.parts[:-1]):
        if YEAR.match(part):
            return part
    if any(p.lower() == "applicationplugins" for p in path.parts):
        return "bundle"
    return "?"


def in_bundle(path: Path) -> bool:
    return any(p.lower() == "applicationplugins" or p.lower().endswith(".bundle") for p in path.parts)


def years_in_path(path: Path) -> list[str]:
    return sorted({part for part in path.parts[:-1] if YEAR.match(part)})


def package_contents_years(path: Path) -> list[str]:
    """Target Revit years from the nearest bundle PackageContents.xml, if any."""
    current = path.parent
    for _ in range(6):
        for candidate in (
            current / "PackageContents.xml",
            current / "Contents" / "PackageContents.xml",
        ):
            if not candidate.is_file():
                continue
            try:
                text = re.sub(r"^\s*<\?xml[^>]*\?>", "", read_text(candidate))
                root = ET.fromstring(text)
            except (ET.ParseError, UnicodeDecodeError, OSError):
                continue
            direct: set[int] = set()
            minimums: list[int] = []
            maximums: list[int] = []
            for node in root.iter():
                for raw_key, raw_value in node.attrib.items():
                    key = raw_key.rsplit("}", 1)[-1].lower()
                    values = re.findall(r"(?:R|Revit\s*)?(20\d{2})", raw_value or "", re.I)
                    if key in {"seriesmin", "minversion", "minseries"}:
                        minimums.extend(int(value) for value in values)
                    elif key in {"seriesmax", "maxversion", "maxseries"}:
                        maximums.extend(int(value) for value in values)
                    elif key in {"appversion", "series", "targetversion"}:
                        direct.update(int(value) for value in values)
            if minimums or maximums:
                low = min(minimums or maximums)
                high = max(maximums or minimums)
                direct.update(range(low, high + 1))
            years = sorted(str(year) for year in direct if 2018 <= year <= 2035)
            if years:
                return years
        if current.parent == current:
            break
        current = current.parent
    return []


def display_year(addin: AddIn) -> str:
    if addin.year == "bundle" and addin.years:
        return ", ".join(addin.years)
    return addin.year


def target_framework(dll: Path) -> str:
    """The TargetFrameworkAttribute string compiled into a .NET assembly, if any."""
    try:
        data = dll.read_bytes()
    except OSError:
        return ""
    m = re.search(rb"\.NET(Framework|CoreApp),Version=v(\d+\.\d+)", data)
    if not m:
        return ""
    return ("netfx" if m.group(1) == b"Framework" else "net") + m.group(2).decode()


def framework_fault(year: str, framework: str) -> str | None:
    if not YEAR.match(year) or not framework:
        return None
    y = int(year)
    if y <= 2024 and framework.startswith("net") and not framework.startswith("netfx"):
        return f"Revit {year} runs on .NET Framework 4.8; this DLL targets {framework}"
    if y >= 2025 and framework.startswith("netfx"):
        return f"Revit {year} runs on .NET 8/10; this DLL targets .NET Framework ({framework})"
    if y in (2025, 2026) and framework == "net10.0":
        return f"targets net10.0: loads only on Revit {year}.5 or later (.NET 10 update)"
    return None


def parse_manifest(path: Path, shown: str) -> list[AddIn]:
    years = years_in_path(path) or package_contents_years(path)
    base = AddIn(shown, year_of(path), scope_of(path), years=years)
    try:
        text = re.sub(r"^\s*<\?xml[^>]*\?>", "", read_text(path))
        root = ET.fromstring(text)
    except (ET.ParseError, UnicodeDecodeError, OSError) as exc:
        base.flags.append(f"unreadable: {exc}")
        return [base]
    found: list[AddIn] = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] != "AddIn":
            continue

        def child(tag: str, node: ET.Element = node) -> str:
            for c in node:
                if c.tag.rsplit("}", 1)[-1] == tag and c.text:
                    return c.text.strip()
            return ""

        item = AddIn(shown, base.year, base.scope, kind=node.get("Type", ""), years=list(base.years))
        item.name = child("Name") or child("Text") or child("FullClassName")
        item.addin_id = (child("AddInId") or child("ClientId")).lower().strip("{}")
        item.assembly = child("Assembly")
        found.append(item)
    if not found:
        base.flags.append("unreadable: no <AddIn> element")
        return [base]
    return found


def check(addins: list[AddIn], manifests: dict[str, Path]) -> None:
    for a in addins:
        if a.flags:
            continue
        years = a.years or ([a.year] if YEAR.match(a.year) else [])
        late_years = [year for year in years if int(year) >= 2027]
        if late_years and a.scope == "programdata":
            if in_bundle(manifests[a.manifest]):
                target = "%ProgramFiles%\\Autodesk\\ApplicationPlugins"
            else:
                target = f"%ProgramFiles%\\Autodesk\\Revit\\Addins\\{sorted(late_years)[0]}"
            a.flags.append(
                f"programdata-2027: Revit {', '.join(sorted(late_years))} does not read ProgramData; "
                f"install under {target}"
            )
        if a.assembly:
            dll = Path(a.assembly.replace("\\", os.sep))
            if not dll.is_absolute() and not re.match(r"^[A-Za-z]:", a.assembly):
                dll = manifests[a.manifest].parent / dll
            if not dll.exists():
                a.flags.append(f"missing-assembly: {a.assembly} not found")
            else:
                a.framework = target_framework(dll)
                faults = []
                for year in years:
                    fault = framework_fault(year, a.framework)
                    if fault and fault not in faults:
                        faults.append(fault)
                if faults:
                    a.flags.append(f"framework: {'; '.join(faults)}")
        if a.year == "bundle" and not a.years and not a.flags:
            a.flags.append(
                "bundle-year-unknown: target Revit year(s) not found in the path or "
                "PackageContents.xml; verify the bundle supports the installed Revit version"
            )
    seen: dict[tuple[str, str], list[AddIn]] = {}
    for a in addins:
        for year in a.years or [a.year]:
            seen.setdefault((year, a.addin_id), []).append(a)
    for a in addins:
        # One flag per add-in, however many years of a bundle clash.
        others: dict[str, set[str]] = {}
        for year in a.years or [a.year]:
            for x in seen[(year, a.addin_id)]:
                if a.addin_id and x.manifest != a.manifest:
                    others.setdefault(x.manifest, set()).add(year)
        if others:
            shown = ", ".join(f"{m} ({', '.join(sorted(years))})" for m, years in sorted(others.items()))
            a.flags.append(f"duplicate-id: {a.addin_id} also in {shown}")


def check_expected(addins: list[AddIn], expect: dict[str, list[str]]) -> list[AddIn]:
    missing: list[AddIn] = []
    for year, names in expect.items():
        have = {
            a.name.lower()
            for a in addins
            if a.name and (a.year == year or year in a.years or (a.year == "bundle" and not a.years))
        }
        wanted = {n.lower() for n in names}
        for a in addins:
            if not a.name:
                continue
            in_year = a.year == year or year in a.years
            if in_year and a.name.lower() not in wanted:
                flag = f"not-standard: {a.name!r} is not on the {year} standard list"
                if flag not in a.flags:
                    a.flags.append(flag)
        for n in names:
            if n.lower() not in have:
                missing.append(
                    AddIn(
                        "(none)",
                        year,
                        "-",
                        name=n,
                        flags=[f"missing-standard: {n!r} not installed for {year}"],
                    )
                )
    return missing


def default_roots() -> list[Path]:
    roots = []
    for var, tail in (
        ("APPDATA", "Autodesk/Revit/Addins"),
        ("APPDATA", "Autodesk/ApplicationPlugins"),
        ("PROGRAMDATA", "Autodesk/Revit/Addins"),
        ("PROGRAMDATA", "Autodesk/ApplicationPlugins"),
        ("PROGRAMFILES", "Autodesk/Revit/Addins"),
        ("PROGRAMFILES", "Autodesk/ApplicationPlugins"),
    ):
        base = os.environ.get(var)
        if base and (Path(base) / tail).is_dir():
            roots.append(Path(base) / tail)
    return roots


def key(flag: str, a: AddIn) -> str:
    check_name = flag.split(":", 1)[0]
    return hashlib.sha1(f"{check_name}|{a.manifest}|{a.addin_id or a.name}".encode()).hexdigest()[:12]


def to_issues(addins: list[AddIn]) -> dict:
    issues = []
    for a in addins:
        for flag in a.flags:
            check_name, _, text = flag.partition(":")
            issues.append(
                {
                    "id": f"AI-{len(issues) + 1:04d}",
                    "title": f"Revit {display_year(a)} add-in {a.name or a.manifest}: {check_name}",
                    "description": text.strip(),
                    "category": "other",
                    "severity": SEVERITY.get(check_name, "major"),
                    "status": "open",
                    "elements": [],
                    "labels": ["it", "revit-addin", check_name],
                    "assigned_to": None,
                    "data": {"key": key(flag, a), "manifest": a.manifest, "addin_id": a.addin_id},
                }
            )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [],
        "issues": issues,
    }


def to_table(addins: list[AddIn]) -> str:
    rows = [("Year", "Scope", "Name", "Framework", "Manifest", "Flags")]
    for a in sorted(addins, key=lambda x: (display_year(x), x.scope, x.name.lower())):
        rows.append(
            (
                display_year(a),
                a.scope,
                a.name or "-",
                a.framework or "-",
                a.manifest,
                "; ".join(a.flags) or "ok",
            )
        )
    widths = [min(max(len(r[i]) for r in rows), 60) for i in range(5)]
    out = []
    for r in rows:
        out.append("  ".join(r[i][:60].ljust(widths[i]) for i in range(5)) + "  " + r[5])
    flagged = sum(1 for a in addins if a.flags)
    out.append(f"\n{len(addins)} add-in(s), {flagged} flagged")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--root", action="append", type=Path, help="folder to scan instead of this machine (repeatable)"
    )
    ap.add_argument("--expect", type=Path, help='JSON {"2026": ["Add-in name", ...]} of the firm standard')
    ap.add_argument("--format", choices=["table", "json", "issues"], default="table")
    ap.add_argument("-o", "--output", type=Path, help="write the report here instead of stdout")
    args = ap.parse_args(argv)

    roots = args.root or default_roots()
    for r in roots:
        if not r.is_dir():
            print(f"error: {r} is not a folder", file=sys.stderr)
            return 2
    expect: dict[str, list[str]] = {}
    if args.expect:
        try:
            expect = json.loads(read_text(args.expect))
            if not isinstance(expect, dict) or not all(isinstance(v, list) for v in expect.values()):
                raise ValueError("expected an object of year -> list of names")
        except (OSError, ValueError) as exc:
            print(f"error: cannot read {args.expect}: {exc}", file=sys.stderr)
            return 2

    manifests: dict[str, Path] = {}
    for r in roots:
        for path in sorted(r.rglob("*.addin")):
            manifests[str(path)] = path
    if not manifests:
        print(
            "warning: no .addin manifests found in " + (", ".join(map(str, roots)) or "the default folders"),
            file=sys.stderr,
        )
    addins = [a for shown, path in manifests.items() for a in parse_manifest(path, shown)]
    check(addins, manifests)
    if expect:
        addins += check_expected(addins, {str(k): v for k, v in expect.items()})

    if args.format == "json":
        text = json.dumps([asdict(a) for a in addins], indent=2, ensure_ascii=False)
    elif args.format == "issues":
        text = json.dumps(to_issues(addins), indent=2, ensure_ascii=False)
    else:
        text = to_table(addins)
    if args.output:
        try:
            args.output.write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
    else:
        print(text)
    return 1 if any(a.flags for a in addins) else 0


if __name__ == "__main__":
    sys.exit(main())
