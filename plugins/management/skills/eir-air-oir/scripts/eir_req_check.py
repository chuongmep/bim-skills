# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check that an EIR requirements CSV is measurable before it goes to the BEP and IDS authors.

Input: the CSV from step 7 of the eir-air-oir workflow, one row per requirement::

    requirement_id,stage,element_group,spec,threshold,check_method,accepted_by
    EIR-A01,3,All containers,naming-config.json,100 %,naming check,Client IM
    EIR-A02,3,Walls,project.ids,100 %,IDS validation,Client IM
    EIR-A03,3,All models,clash matrix,<= 25 mm,clash detection,Lead IM

Checks per row:

* ``requirement_id`` present, unique and shaped like ``EIR-A01`` (``--id-pattern``);
* ``stage``, ``check_method`` and ``accepted_by`` filled;
* ``threshold`` is measurable: optional comparator (``<=``, ``>=``, ``<``, ``>``, ``=``), a
  number and an optional unit (``%``, ``mm``, ``m``, ``deg``, ``days``), e.g. ``100 %``,
  ``<= 25 mm``, ``0``;
* ``check_method`` starts with a known method word (``--methods``; default ids, naming,
  clash, model, audit, cobie, bcf, schedule, survey, review, manual);
* an IDS method names a ``.ids`` file in ``spec``; with ``--spec-root`` (default: the CSV's
  folder) a named ``.ids`` file must exist.

The CSV may be UTF-8 (with or without BOM), UTF-16 with a BOM or cp1252, with ``,``, ``;``
or tab as delimiter.

Examples::

    uv run scripts/eir_req_check.py eir-requirements.csv
    uv run scripts/eir_req_check.py eir-requirements.csv --format issues > eir-issues.json
    uv run scripts/eir_req_check.py eir-requirements.csv --spec-root ids/ --methods ids,naming,clash

Exit codes: 0 every requirement is measurable, 1 issues found, 2 usage or input error.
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
from typing import Any

COLUMNS = ["requirement_id", "stage", "element_group", "spec", "threshold", "check_method", "accepted_by"]
DEFAULT_ID_PATTERN = r"^EIR-[A-Z]{1,3}[0-9]+(\.[0-9]+)?$"
DEFAULT_METHODS = "ids,naming,clash,model,audit,cobie,bcf,schedule,survey,review,manual"
THRESHOLD = re.compile(
    r"^(<=|>=|<|>|=|==)?\s*[0-9]+(\.[0-9]+)?\s*(%|mm|m|deg|°|day|days|items?|issues?|clashes?)?$",
    re.IGNORECASE,
)


class InputError(ValueError):
    """Raised for unreadable or structurally wrong input."""


def read_text_any(path: Path) -> str:
    """UTF-16 with BOM, UTF-8 with or without BOM, then cp1252; NFC-normalised."""
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise InputError(f"cannot decode {path.name}: save it as UTF-8 CSV")


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise InputError(f"not found: {path}")
    text = read_text_any(path)
    try:
        dialect: Any = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text, newline=""), dialect=dialect)
    header = [(h or "").strip() for h in reader.fieldnames or []]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise InputError(f"{path.name}: missing columns: {', '.join(missing)}")
    rows = []
    for line_no, row in enumerate(reader, start=2):
        clean = {(k or "").strip(): (v or "").strip() for k, v in row.items() if k}
        if any(clean.values()):
            clean["_line"] = str(line_no)
            rows.append(clean)
    if not rows:
        raise InputError(f"{path.name}: no requirements")
    return rows


def issue_key(kind: str, subject: str) -> str:
    """Stable identity of a finding across runs (conventions section 4)."""
    return hashlib.sha1(f"{kind}|{subject}".encode()).hexdigest()[:12]


def check(
    rows: list[dict[str, str]], id_pattern: str, methods: list[str], spec_root: Path | None
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    id_re = re.compile(id_pattern)
    seen: dict[str, str] = {}

    def add(row: dict[str, str], kind: str, severity: str, title: str, description: str) -> None:
        subject = row.get("requirement_id") or f"line {row['_line']}"
        issues.append(
            {
                "id": f"EIR-CHK-{len(issues) + 1:04d}",
                "title": f"{title}: {subject}",
                "description": f"line {row['_line']}: {description}",
                "category": "data",
                "severity": severity,
                "status": "open",
                "elements": [],
                "labels": [row["stage"]] if row.get("stage") else [],
                "assigned_to": row.get("accepted_by") or None,
                "data": {"key": issue_key(kind, subject), "requirement_id": row.get("requirement_id", "")},
            }
        )

    for row in rows:
        rid = row.get("requirement_id", "")
        if not rid:
            add(row, "missing-id", "major", "Missing requirement_id", "every requirement needs an ID")
        elif not id_re.match(rid):
            add(row, "bad-id", "minor", "Unexpected ID format", f"'{rid}' does not match {id_pattern}")
        if rid and rid in seen:
            add(row, "duplicate-id", "major", "Duplicate requirement_id", f"also on line {seen[rid]}")
        elif rid:
            seen[rid] = row["_line"]
        for column in ("stage", "check_method", "accepted_by"):
            if not row.get(column):
                add(row, f"missing-{column}", "major", f"Missing {column}", f"'{column}' is empty")
        threshold = row.get("threshold", "")
        if not threshold:
            add(row, "missing-threshold", "major", "No threshold", "state the pass level, e.g. '100 %'")
        elif not THRESHOLD.match(threshold):
            add(
                row,
                "vague-threshold",
                "major",
                "Threshold not measurable",
                f"'{threshold}': use a comparator, a number and a unit, e.g. '<= 25 mm' or '100 %'",
            )
        method = row.get("check_method", "")
        first = re.split(r"[^a-z0-9]+", method.lower(), maxsplit=1)[0] if method else ""
        if method and first not in methods:
            add(
                row,
                "unknown-method",
                "minor",
                "Unknown check method",
                f"'{method}' does not start with one of: {', '.join(methods)}",
            )
        spec = row.get("spec", "")
        if first == "ids":
            if not spec.lower().endswith(".ids"):
                add(
                    row,
                    "ids-without-file",
                    "major",
                    "IDS check without an IDS file",
                    "name the .ids file in 'spec'",
                )
            elif spec_root is not None and not (spec_root / spec).is_file():
                add(row, "ids-missing", "major", "IDS file not found", f"{spec} not in {spec_root}")
    return issues


def render(issues: list[dict[str, Any]], rows: int, fmt: str, source: str) -> str:
    if fmt == "issues":
        envelope = {
            "schema": "bim-skills/issues@1",
            "source": "management/eir-air-oir",
            "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "models": [source],
            "issues": issues,
        }
        return json.dumps(envelope, indent=2)
    lines = [f"{i['severity']:<6} {i['title']} - {i['description']}" for i in issues]
    lines.append(f"\n{rows} requirement(s), {len(issues)} issue(s)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("csv", type=Path, help="EIR requirements CSV")
    parser.add_argument("--format", choices=["table", "issues"], default="table")
    parser.add_argument("--id-pattern", default=DEFAULT_ID_PATTERN, help="regex for requirement IDs")
    parser.add_argument(
        "--methods", default=DEFAULT_METHODS, help="comma-separated first words of check_method"
    )
    parser.add_argument(
        "--spec-root", type=Path, help="folder holding the .ids files (default: the CSV's folder)"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        re.compile(args.id_pattern)
        rows = read_rows(args.csv)
    except (InputError, OSError, re.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    methods = [m.strip().lower() for m in args.methods.split(",") if m.strip()]
    spec_root = args.spec_root or args.csv.resolve().parent
    issues = check(rows, args.id_pattern, methods, spec_root)
    print(render(issues, len(rows), args.format, args.csv.name))
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
