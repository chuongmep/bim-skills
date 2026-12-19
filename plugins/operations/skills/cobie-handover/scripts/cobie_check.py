# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1"]
# ///
"""Check an existing COBie workbook (from any tool) for the errors that fail handover.

Input: a COBie .xlsx, or a folder of one CSV per sheet (``Space.csv``...). The version is
detected from the sheets (``Floor``: COBie 2.4; ``Level``: COBie V3) or set with ``--version``.

COBie 2.4 checks (rule names):

  missing-sheet       Contact, Facility, Floor, Space, Type or Component is absent
  missing-column      a key column (Name, CreatedBy, CreatedOn, references) or a required
                      column (below) is absent
  facility-count      the Facility sheet does not have exactly one row
  missing-value       an empty key (Name, Email, Attribute.SheetName, Attribute.RowName) or
                      required field: Contact Category, Company, Phone; Space Category,
                      FloorName, GrossArea, NetArea; Type Category, AssetType, Manufacturer,
                      ModelNumber; Component TypeName, Space, SerialNumber
  duplicate-name      the same Name twice in a sheet (Email on Contact)
  duplicate-attribute the same Attribute key Name + SheetName + RowName twice
  broken-reference    a value that must name a row of another sheet does not
                      (Space.FloorName, Component.TypeName, Component.Space, Zone.SpaceNames,
                      System.ComponentNames, every CreatedBy and warranty guarantor e-mail,
                      Attribute.SheetName and RowName)
  comma-name          a Space or Component name with a comma: other sheets list those names
                      comma separated, so an importer splits it
  date-format         CreatedOn (and Component dates) not ISO 8601 yyyy-mm-ddThh:mm:ss
  placeholder         count of "n/a", "tbc", "-" per sheet and column (info: allowed only
                      where the responsibility matrix says so)
  picklist            a value outside ``--picklist`` (CSV ``sheet,column,value``)

An early drop has no manufacturer or serial number yet: ``--stage design`` does not require
Type.Manufacturer, Type.ModelNumber and Component.SerialNumber. ``--not-required Sheet.Column``
(repeatable) switches off any required field the responsibility matrix leaves out. The fields
not checked are printed on stderr and in the JSON output.

COBie V3 (NBIMS-US V4) renames Floor to Level and Contact to Company; for V3 only the
generic checks run (sheets present, unique Name, dates, placeholders, picklist), not the
cross-references, whose V3 column names this script does not encode.

Output: ``--format table`` (default), ``json`` or ``issues`` (bim-skills/issues@1 with a
stable ``data.key``).

Examples::

    uv run scripts/cobie_check.py handover.xlsx
    uv run scripts/cobie_check.py stage3.xlsx --stage design --not-required Contact.Phone
    uv run scripts/cobie_check.py cobie_csv/ --picklist picklists.csv --format issues > cobie.issues.json

Exit codes: 0 no findings (placeholders are info and do not count), 1 findings,
2 usage or read error.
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
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

SOURCE = "operations/cobie-handover"
REQUIRED_SHEETS = {
    "2.4": ["Contact", "Facility", "Floor", "Space", "Type", "Component"],
    "3": ["Company", "Facility", "Level", "Space", "Type", "Component"],
}
KEY_COLUMNS = {
    "Contact": ["Email", "CreatedBy", "CreatedOn"],
    "Facility": ["Name", "CreatedBy", "CreatedOn"],
    "Floor": ["Name", "CreatedBy", "CreatedOn"],
    "Space": ["Name", "CreatedBy", "CreatedOn", "Category", "FloorName"],
    "Zone": ["Name", "CreatedBy", "CreatedOn", "SpaceNames"],
    "Type": ["Name", "CreatedBy", "CreatedOn", "Category"],
    "Component": ["Name", "CreatedBy", "CreatedOn", "TypeName", "Space"],
    "System": ["Name", "CreatedBy", "CreatedOn", "ComponentNames"],
    "Attribute": ["Name", "CreatedBy", "CreatedOn", "SheetName", "RowName", "Value"],
}
# Key fields that can never be empty.
NOT_EMPTY = {
    "Contact": ["Email"],
    "Facility": ["Name"],
    "Floor": ["Name"],
    "Space": ["Name"],
    "Zone": ["Name"],
    "Type": ["Name"],
    "Component": ["Name"],
    "System": ["Name"],
    "Attribute": ["Name", "SheetName", "RowName"],
}
# Required unless switched off; same table as cobie_extract.py (a test compares them).
REQUIRED = {
    "Contact": ["Category", "Company", "Phone"],
    "Space": ["Category", "FloorName", "GrossArea", "NetArea"],
    "Type": ["Category", "AssetType", "Manufacturer", "ModelNumber"],
    "Component": ["TypeName", "Space", "SerialNumber"],
}
# Known only once the product is bought: not required in a design-stage drop.
DESIGN_STAGE = ["Component.SerialNumber", "Type.Manufacturer", "Type.ModelNumber"]
# COBie 2.4 sheets an Attribute row can point at.
COBIE_SHEETS = {
    *("Contact", "Facility", "Floor", "Space", "Zone", "Type", "Component", "System", "Assembly"),
    *("Connection", "Spare", "Resource", "Job", "Impact", "Document", "Attribute", "Coordinate", "Issue"),
}
UNIQUE_SHEETS = ["Floor", "Level", "Space", "Zone", "Type", "Component", "System", "Company"]
# (sheet, column, target sheet, target column, comma-separated list?)
REFERENCES = [
    ("Space", "FloorName", "Floor", "Name", False),
    ("Component", "TypeName", "Type", "Name", False),
    ("Component", "Space", "Space", "Name", True),
    ("Zone", "SpaceNames", "Space", "Name", True),
    ("System", "ComponentNames", "Component", "Name", True),
    ("Type", "WarrantyGuarantorParts", "Contact", "Email", False),
    ("Type", "WarrantyGuarantorLabor", "Contact", "Email", False),
]
DATE_COLUMNS = ["CreatedOn", "InstallationDate", "WarrantyStartDate"]
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$")
PLACEHOLDERS = {"n/a", "na", "tbc", "tbd", "-", "none", "unknown"}
SEVERITY = {
    "missing-sheet": "critical",
    "missing-column": "major",
    "facility-count": "major",
    "missing-value": "major",
    "duplicate-name": "major",
    "duplicate-attribute": "major",
    "broken-reference": "major",
    "comma-name": "minor",
    "date-format": "minor",
    "picklist": "minor",
    "placeholder": "info",
}


class InputError(Exception):
    """Unreadable input (exit code 2)."""


def read_text_any(path: Path) -> str:
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeError:
            continue
    raise InputError(f"cannot decode {path}: save it as UTF-8")


def cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.replace(microsecond=0).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return unicodedata.normalize("NFC", str(value)).strip()


def load(path: Path) -> dict[str, list[dict]]:
    """Sheets as lists of row dicts (header row first); blank rows dropped."""
    sheets: dict[str, list[dict]] = {}
    if path.is_dir():
        for file in sorted(path.glob("*.csv")):
            reader = csv.DictReader(io.StringIO(read_text_any(file), newline=""))
            rows = [{k.strip(): cell(v) for k, v in r.items() if k} for r in reader]
            sheets[file.stem] = [r for r in rows if any(r.values())]
            sheets[file.stem + "#columns"] = [{c.strip(): "" for c in reader.fieldnames or []}]
        if not sheets:
            raise InputError(f"no CSV files in {path}")
        return sheets
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # not an xlsx, corrupt zip
        raise InputError(f"cannot read {path}: {exc}") from exc
    for ws in workbook.worksheets:
        values = list(ws.iter_rows(values_only=True))
        if not values:
            sheets[ws.title], sheets[ws.title + "#columns"] = [], [{}]
            continue
        header = [cell(h) for h in values[0]]
        rows = [{h: cell(v) for h, v in zip(header, row, strict=False) if h} for row in values[1:]]
        sheets[ws.title] = [r for r in rows if any(r.values())]
        sheets[ws.title + "#columns"] = [{h: "" for h in header if h}]
    return sheets


def detect_version(sheets: dict) -> str:
    return "3" if "Level" in sheets and "Floor" not in sheets else "2.4"


def split_names(raw: str, known: set) -> list[str]:
    """Names in a comma-separated COBie list; a known name that contains a comma stays whole."""
    parts = raw.split(",")
    longest = 1 + max((str(n).count(",") for n in known if n), default=0)
    out, i = [], 0
    while i < len(parts):
        for size in range(min(longest, len(parts) - i), 0, -1):
            name = ",".join(parts[i : i + size]).strip()
            if size == 1 or name in known:
                break
        if name:
            out.append(name)
        i += size
    return out


def check(
    sheets: dict[str, list[dict]],
    version: str,
    picklist: dict | None = None,
    not_required: list[str] | None = None,
) -> list[dict]:
    findings: list[dict] = []

    def add(rule: str, sheet: str, row: str, column: str, detail: str) -> None:
        findings.append({"rule": rule, "sheet": sheet, "row": row, "column": column, "detail": detail})

    def name_of(sheet: str, r: dict) -> str:
        return r.get("Email" if sheet == "Contact" else "Name", "")

    present = {k for k in sheets if not k.endswith("#columns")}
    for sheet in REQUIRED_SHEETS[version]:
        if sheet not in present:
            add("missing-sheet", sheet, "", "", f"COBie {version} needs a {sheet} sheet")
    if "Facility" in present and len(sheets["Facility"]) != 1:
        add(
            "facility-count",
            "Facility",
            "",
            "",
            f"{len(sheets['Facility'])} rows; one workbook is one facility",
        )

    for sheet in sorted(present):
        columns = set(sheets[sheet + "#columns"][0])
        if version == "2.4":
            required = [c for c in REQUIRED.get(sheet, []) if f"{sheet}.{c}" not in (not_required or [])]
            for column in dict.fromkeys([*KEY_COLUMNS.get(sheet, []), *required]):
                if column not in columns:
                    add("missing-column", sheet, "", column, "key column absent")
            for column in [*NOT_EMPTY.get(sheet, []), *required]:
                for r in sheets[sheet]:
                    if column in columns and not r.get(column):
                        add("missing-value", sheet, name_of(sheet, r), column, "empty")
        key = "Email" if sheet == "Contact" else "Name"
        if sheet in UNIQUE_SHEETS or sheet == "Contact":
            for value, n in Counter(r.get(key, "") for r in sheets[sheet] if r.get(key)).items():
                if n > 1:
                    add("duplicate-name", sheet, value, key, f"{n} rows")
        if sheet in ("Space", "Component"):
            for name in dict.fromkeys(r.get("Name", "") for r in sheets[sheet]):
                if "," in name:
                    add("comma-name", sheet, name, "Name", "comma in a name that other sheets list")
        for column in DATE_COLUMNS:
            for r in sheets[sheet]:
                value = r.get(column, "")
                if value and not ISO_DATE.match(value):
                    add("date-format", sheet, name_of(sheet, r), column, f"{value!r} is not ISO 8601")
        placeholders: Counter = Counter()
        for r in sheets[sheet]:
            for column, value in r.items():
                if value.casefold() in PLACEHOLDERS:
                    placeholders[column] += 1
        for column, n in sorted(placeholders.items()):
            add("placeholder", sheet, "", column, f"{n} placeholder value(s)")
        for column, allowed in (picklist or {}).get(sheet, {}).items():
            for r in sheets[sheet]:
                value = r.get(column, "")
                if value and value.casefold() not in PLACEHOLDERS and value not in allowed:
                    add("picklist", sheet, name_of(sheet, r), column, f"{value!r} not in the picklist")

    if version != "2.4":
        return findings
    if "Attribute" in present:
        keys = Counter((a.get("Name"), a.get("SheetName"), a.get("RowName")) for a in sheets["Attribute"])
        for (name, sheet, row), n in keys.items():
            if n > 1:
                add("duplicate-attribute", "Attribute", f"{sheet} {row}", name or "", f"{n} rows")
        targets: dict[str, set] = {s: {name_of(s, r) for r in sheets[s]} for s in present & COBIE_SHEETS}
        for a in sheets["Attribute"]:
            sheet, row = a.get("SheetName", ""), a.get("RowName", "")
            if sheet and sheet not in targets:
                why = "is not in this workbook" if sheet in COBIE_SHEETS else "is not a COBie sheet"
                add("broken-reference", "Attribute", a.get("Name", ""), "SheetName", f"{sheet!r} {why}")
            elif sheet and row and row not in targets[sheet]:
                add("broken-reference", "Attribute", a.get("Name", ""), "RowName", f"{row!r} not on {sheet}")
    for sheet, column, target, target_col, is_list in REFERENCES:
        if sheet not in present or target not in present:
            continue
        known = {r.get(target_col, "") for r in sheets[target]}
        for r in sheets[sheet]:
            raw = r.get(column, "")
            values = split_names(raw, known) if is_list else [raw]
            for value in filter(None, values):
                if value.casefold() not in PLACEHOLDERS and value not in known:
                    add("broken-reference", sheet, name_of(sheet, r), column, f"{value!r} not on {target}")
    if "Contact" in present:
        emails = {r.get("Email", "") for r in sheets["Contact"]}
        missing = Counter(
            r.get("CreatedBy", "")
            for s in present
            if s in KEY_COLUMNS
            for r in sheets[s]
            if r.get("CreatedBy") and r.get("CreatedBy") not in emails
        )
        for email, n in missing.items():
            add("broken-reference", "Contact", email, "CreatedBy", f"used on {n} row(s), not on Contact")
    return findings


def read_picklist(path: Path) -> dict[str, dict[str, set]]:
    out: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    reader = csv.DictReader(io.StringIO(read_text_any(path), newline=""))
    if not {"sheet", "column", "value"} <= set(reader.fieldnames or []):
        raise InputError(f"{path} needs the columns sheet,column,value")
    for r in reader:
        sheet, column, value = ((r[k] or "").strip() for k in ("sheet", "column", "value"))
        out[sheet][column].add(unicodedata.normalize("NFC", value))
    return out


def to_issues(findings: list[dict], source_name: str) -> dict:
    issues = []
    for i, f in enumerate(findings, start=1):
        key = hashlib.sha1("|".join([f["rule"], f["sheet"], f["row"], f["column"]]).encode()).hexdigest()[:12]
        where = " ".join(filter(None, [f["sheet"], f["row"], f["column"]]))
        issues.append(
            {
                "id": f"COBIE-{i:04d}",
                "title": f"{f['rule']}: {where}",
                "description": f["detail"],
                "category": "data",
                "severity": SEVERITY[f["rule"]],
                "status": "open",
                "elements": [],
                "labels": ["COBie"],
                "assigned_to": None,
                "data": {"key": key, **f},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [source_name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cobie", type=Path, help="COBie .xlsx, or a folder of one CSV per sheet")
    parser.add_argument("--version", choices=["auto", "2.4", "3"], default="auto")
    parser.add_argument("--picklist", type=Path, help="CSV sheet,column,value of allowed values")
    parser.add_argument(
        "--stage",
        choices=["handover", "design"],
        default="handover",
        help=f"design: do not require {', '.join(DESIGN_STAGE)} (default handover)",
    )
    parser.add_argument(
        "--not-required",
        action="append",
        default=[],
        metavar="SHEET.COLUMN",
        help="required field that the responsibility matrix leaves out (repeatable)",
    )
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    parser.add_argument("--limit", type=int, default=30, help="findings listed in the table (default 30)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    switchable = {f"{s}.{c}" for s, columns in REQUIRED.items() for c in columns}
    unknown = sorted(set(args.not_required) - switchable)
    if unknown:
        print(
            f"error: --not-required {', '.join(unknown)}: choose from {', '.join(sorted(switchable))}",
            file=sys.stderr,
        )
        return 2
    not_required = sorted({*args.not_required, *(DESIGN_STAGE if args.stage == "design" else [])})
    if not args.cobie.exists():
        print(f"error: {args.cobie} not found", file=sys.stderr)
        return 2
    try:
        sheets = load(args.cobie)
        picklist = read_picklist(args.picklist) if args.picklist else None
    except (OSError, csv.Error, InputError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    version = detect_version(sheets) if args.version == "auto" else args.version
    findings = check(sheets, version, picklist, not_required)
    if not_required:
        print(f"note: not checked for empty values: {', '.join(not_required)}", file=sys.stderr)
    for sheet, columns in (picklist or {}).items():
        for column in columns:
            if column not in (sheets.get(sheet + "#columns") or [{}])[0]:
                print(f"warning: picklist for {sheet}.{column}: no such column, not checked", file=sys.stderr)
    if version == "3":
        print("note: COBie V3: generic checks only (no cross-references)", file=sys.stderr)
    counted = [f for f in findings if f["rule"] != "placeholder"]
    rows = {k: len(v) for k, v in sheets.items() if not k.endswith("#columns")}
    if not any(rows.values()):
        print("warning: the workbook has no data rows: nothing was checked", file=sys.stderr)
    if args.format == "issues":
        print(json.dumps(to_issues(findings, args.cobie.name), indent=2, ensure_ascii=False))
    elif args.format == "json":
        result = {
            "file": str(args.cobie),
            "version": version,
            "rows": rows,
            "not_required": not_required,
            "findings": findings,
        }
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"{args.cobie}: COBie {version}, " + ", ".join(f"{k} {v}" for k, v in rows.items()))
        for rule, n in sorted(Counter(f["rule"] for f in findings).items()):
            print(f"  [{rule}] {n}")
        for f in findings[: args.limit]:
            where = " ".join(filter(None, [f["sheet"], f["row"], f["column"]]))
            print(f"    {f['rule']}: {where}: {f['detail']}")
        if len(findings) > args.limit:
            print(f"    ... and {len(findings) - args.limit} more (use --format json or issues)")
    return 1 if counted or not any(rows.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
