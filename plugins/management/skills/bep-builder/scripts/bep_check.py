# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check a Markdown BIM execution plan (BEP) for gaps before it is issued.

Checks:

* ``{{placeholders}}`` left from the template (each one reported with its line numbers);
* ``TBC`` / ``TBD`` / ``TBA`` items (any case): ``minor`` in a pre-appointment BEP, ``major``
  in a post-appointment BEP, where every proposal must have become a commitment;
* the sections of the bundled template for the BEP type (roles, delivery strategy,
  federation, exchange, CDE, mobilization, change control and so on) are present;
* post-appointment BEP: the information management roles table has rows, and every row names
  a person and an e-mail contact;
* with ``--eir-csv`` (the requirements CSV from the eir-air-oir skill): Appendix A (the
  compliance matrix) is required, every ``requirement_id`` appears in it, and its
  Compliance cell is not ``No``, ``Partial`` or blank (a ``No`` fails the BEP; a ``Yes``
  with a reservation such as ``except`` or ``subject to`` counts as ``Partial``);
* with ``--naming-config`` (a naming-convention config JSON): every code in the first
  column of the federation-strategy table is allowed by the config's volume /
  functional-breakdown field; a table without readable codes is a gap too.

A section runs to the next heading of the same or a higher level, so tables under
sub-headings belong to it.

The BEP type is read from the first heading (``post-appointment`` or ``pre-appointment``)
unless ``--type`` is given.

Examples::

    uv run scripts/bep_check.py BEP-post.md
    uv run scripts/bep_check.py BEP-post.md --eir-csv eir-requirements.csv \\
        --naming-config ../naming-convention/assets/naming-config.json --format issues

Exit codes: 0 no gaps, 1 gaps found, 2 usage or input error.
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

PLACEHOLDER = re.compile(r"\{\{\s*([^}]*?)\s*\}\}")
TBC = re.compile(r"\bTB[CDA]\b", re.IGNORECASE)
# A reservation after "Yes" makes the answer partial; "no exceptions" is not one.
NO_EXCEPTION = re.compile(r"\b(?:no|without)\s+(?:any\s+)?(?:exceptions?|exclusions?|reservations?)\b")
RESERVATION = re.compile(
    r"\b(?:except\w*|but|subject\s+to|apart\s+from|excluding|exclusions?|reservations?|unless|"
    r"pending|provided\s+that|partial\w*|partly|tb[cda]|not(?!\s+(?:limited|only)))\b"
)
NOBODY = {"", "-", "--", "?", "n/a", "na", "none", "vacant"}
EMAIL = re.compile(r"[^@\s|]+@[^@\s|]+\.[^@\s|]+")
FUNCTIONAL_FIELDS = ("volume", "functional")
REQUIRED_SECTIONS = {
    "pre": [
        ("information management roles", ("roles",)),
        ("information delivery strategy", ("delivery strategy",)),
        ("federation strategy", ("federation",)),
        ("software, hardware and IT", ("software",)),
        ("mobilization plan", ("mobilization",)),
        ("information delivery risks", ("risk",)),
    ],
    "post": [
        ("information delivery strategy", ("delivery strategy",)),
        ("federation strategy", ("federation",)),
        ("information standard", ("information standard",)),
        ("information production methods and procedures", ("production methods", "information production")),
        ("information exchange", ("exchange",)),
        ("common data environment", ("common data environment", "cde")),
        ("software, hardware and IT", ("software",)),
        ("mobilization and production tests", ("mobilization",)),
        ("risks", ("risk",)),
        ("handover and asset information", ("handover",)),
        ("BEP change control", ("change control",)),
    ],
}


class InputError(ValueError):
    """Raised for unreadable or structurally wrong input."""


def read_text_any(path: Path) -> str:
    """UTF-16 with BOM, UTF-8 with or without BOM, then cp1252; NFC-normalised."""
    if not path.is_file():
        raise InputError(f"not found: {path}")
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise InputError(f"cannot decode {path.name}: save it as UTF-8")


def sections(lines: list[str]) -> list[tuple[str, int, int]]:
    """(heading text, first line index, end index) for every Markdown heading.

    A section includes its sub-headings: it ends at the next heading of the same or a higher level.
    """
    heads = [
        (i, len(line) - len(line.lstrip("#")), line.lstrip("#").strip())
        for i, line in enumerate(lines)
        if line.startswith("#")
    ]
    return [
        (text, i, next((j for j, other, _ in heads[n + 1 :] if other <= level), len(lines)))
        for n, (i, level, text) in enumerate(heads)
    ]


def tables(lines: list[str], start: int, end: int) -> list[list[list[str]]]:
    """Markdown tables between ``start`` and ``end`` as lists of rows (header first, no separator)."""
    found: list[list[list[str]]] = []
    current: list[list[str]] = []
    for line in [*lines[start:end], ""]:
        stripped = line.strip()
        if stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c):
                current.append(cells)
        elif current:
            found.append(current)
            current = []
    return found


def find_section(secs: list[tuple[str, int, int]], *words: str) -> tuple[str, int, int] | None:
    return next((s for s in secs if all(w in s[0].lower() for w in words)), None)


def has_section(secs: list[tuple[str, int, int]], *alternatives: str) -> bool:
    """True when any heading contains one of the alternative phrases."""
    return any(any(term in heading.lower() for term in alternatives) for heading, _, _ in secs)


def compliance_value(raw: str) -> str:
    """Classify an Appendix A compliance cell: yes, partial, no, empty or unknown."""
    value = re.sub(r"[*_`]", "", raw or "").strip().lower()
    if not value or value in {"n/a", "na", "n.a.", "-", "tbd", "tbc", "tba"}:
        return "empty"
    first = re.match(r"[a-z]+", value)
    word = first.group(0) if first else ""
    if word in {"yes", "y", "compliant", "met", "complete", "completed", "done", "satisfied"}:
        return "partial" if RESERVATION.search(NO_EXCEPTION.sub("", value)) else "yes"
    if word in {"partial", "partially", "partly"}:
        return "partial"
    if word in {"no", "n", "not", "non", "noncompliant", "fail", "failed", "unmet"}:
        return "no"
    if "non-compliant" in value or "not compliant" in value or "not met" in value:
        return "no"
    if "partial" in value:
        return "partial"
    return "unknown"


def appendix_rows(
    lines: list[str], appendix: tuple[str, int, int], eir_ids: list[str]
) -> tuple[dict[str, list[str]], bool, bool]:
    """Read the compliance matrix.

    Returns ({requirement_id: [compliance cells]}, table found, compliance column found).
    """
    by_id: dict[str, list[str]] = {}
    found_table = False
    has_compliance = False
    for table in tables(lines, appendix[1], appendix[2]):
        if not table:
            continue
        header = [h.lower() for h in table[0]]
        id_cols = [i for i, h in enumerate(header) if any(key in h for key in ("eir", "clause", "ref", "id"))]
        if not id_cols:
            id_cols = [i for i, h in enumerate(header) if "requirement" in h]
        if not id_cols:
            continue
        id_col = id_cols[0]
        found_table = True
        comp_col = next((i for i, h in enumerate(header) if "complian" in h or h in ("status", "met")), None)
        if comp_col is None:
            continue
        has_compliance = True
        for row in table[1:]:
            if not row or not any(cell.strip() for cell in row):
                continue
            ident_cell = row[id_col] if id_col < len(row) else " ".join(row)
            comp = row[comp_col] if comp_col < len(row) else ""
            for rid in eir_ids:
                if re.search(rf"(?<![\w.-]){re.escape(rid)}(?![\w-])", ident_cell):
                    by_id.setdefault(rid, []).append(comp)
    return by_id, found_table, has_compliance


def issue_key(kind: str, subject: str) -> str:
    """Stable identity of a finding across runs (conventions section 4)."""
    return hashlib.sha1(f"{kind}|{subject}".encode()).hexdigest()[:12]


def check(
    text: str, bep_type: str, eir_ids: list[str], functional: dict[str, Any] | None
) -> list[dict[str, Any]]:
    lines = text.splitlines()
    secs = sections(lines)
    issues: list[dict[str, Any]] = []

    def add(kind: str, subject: str, severity: str, title: str, description: str) -> None:
        issues.append(
            {
                "id": f"BEP-{len(issues) + 1:04d}",
                "title": title,
                "description": description,
                "category": "data",
                "severity": severity,
                "status": "open",
                "elements": [],
                "labels": [bep_type],
                "assigned_to": None,
                "data": {"key": issue_key(kind, subject)},
            }
        )

    placeholders: dict[str, list[int]] = {}
    tbc_lines: list[int] = []
    for number, line in enumerate(lines, start=1):
        for name in PLACEHOLDER.findall(line):
            placeholders.setdefault(name, []).append(number)
        if TBC.search(line):
            tbc_lines.append(number)
    for name, where in placeholders.items():
        add("placeholder", name, "major", f"Unfilled placeholder {{{{{name}}}}}", f"lines {where}")
    if tbc_lines:
        severity = "major" if bep_type == "post" else "minor"
        add("tbc", "tbc", severity, f"{len(tbc_lines)} TBC item(s)", f"lines {tbc_lines}")

    for label, alternatives in REQUIRED_SECTIONS.get(bep_type, []):
        if not has_section(secs, *alternatives):
            add(
                "section",
                label,
                "major",
                f"Missing section: {label}",
                f"add the {label} section of the {bep_type}-appointment BEP template",
            )

    if bep_type == "post":
        roles = find_section(secs, "roles")
        if roles is None:
            add(
                "no-roles", "roles", "major", "No information management roles section", "add the roles table"
            )
        else:
            role_rows = 0
            for table in tables(lines, roles[1], roles[2]):
                header = [h.lower() for h in table[0]]
                name_cols = [i for i, h in enumerate(header) if re.search(r"\b(?:name|person)\b", h)]
                if not name_cols:
                    continue
                name_col = header.index("name") if "name" in header else name_cols[0]
                contact_col = next((i for i, h in enumerate(header) if "contact" in h or "mail" in h), None)
                role_rows += len(table) - 1
                if contact_col is None and len(table) > 1:
                    add(
                        "no-contact-column",
                        table[0][0],
                        "minor",
                        "Roles table has no contact column",
                        "add a Contact column with an e-mail address per role",
                    )
                for row in table[1:]:
                    role = row[0] if row else "?"
                    name = row[name_col] if name_col < len(row) else ""
                    if name.lower() in NOBODY or PLACEHOLDER.search(name) or TBC.search(name):
                        add(
                            "role-name",
                            role,
                            "major",
                            f"No named person: {role}",
                            "a post-appointment BEP names people",
                        )
                    contact = row[contact_col] if contact_col is not None and contact_col < len(row) else ""
                    if contact_col is not None and not EMAIL.search(contact):
                        add(
                            "role-contact",
                            role,
                            "minor",
                            f"No e-mail contact: {role}",
                            f"contact is '{contact}'",
                        )
            if not role_rows:
                add(
                    "roles-empty",
                    "roles",
                    "major",
                    "Roles table names nobody",
                    "the roles section needs a table with a Name column and one row per role",
                )

    if eir_ids:
        appendix = find_section(secs, "appendix a") or find_section(secs, "compliance")
        if appendix is None:
            add(
                "no-appendix",
                "appendix a",
                "major",
                "No EIR compliance matrix (Appendix A)",
                "add Appendix A with a row and a Compliance value for every EIR requirement",
            )
        else:
            scope = "\n".join(lines[appendix[1] : appendix[2]])
            by_id, found_table, has_compliance = appendix_rows(lines, appendix, eir_ids)
            if not found_table or not has_compliance:
                add(
                    "compliance-unparsed",
                    "appendix a",
                    "major",
                    "EIR compliance matrix not readable",
                    "Appendix A needs a table with an EIR clause column and a Compliance column",
                )
                # Fall back to presence in the appendix so a missing requirement is still reported.
                for rid in eir_ids:
                    if not re.search(rf"(?<![\w.-]){re.escape(rid)}(?![\w-])", scope):
                        add(
                            "eir-missing",
                            rid,
                            "major",
                            f"EIR requirement not answered: {rid}",
                            f"{rid} is not in Appendix A",
                        )
            else:
                for rid in eir_ids:
                    cells = by_id.get(rid)
                    if not cells:
                        add(
                            "eir-missing",
                            rid,
                            "major",
                            f"EIR requirement not answered: {rid}",
                            f"{rid} is not in Appendix A",
                        )
                        continue
                    values = [cell for cell in cells if not PLACEHOLDER.search(cell)]
                    if not values:
                        continue  # unresolved placeholder is reported by the placeholder check
                    classes = [compliance_value(cell) for cell in values]
                    worst = max(classes, key=["yes", "partial", "unknown", "empty", "no"].index)
                    raw = values[classes.index(worst)].strip()
                    if worst == "no":
                        add(
                            "eir-not-compliant",
                            rid,
                            "major",
                            f"EIR requirement not compliant: {rid}",
                            f"Compliance is {raw!r}: a 'No' on an EIR requirement fails the BEP",
                        )
                    elif worst == "partial":
                        add(
                            "eir-partial",
                            rid,
                            "major",
                            f"EIR requirement only partially compliant: {rid}",
                            f"Compliance is {raw!r}: resolve the gap or agree it with the appointing party",
                        )
                    elif worst in {"empty", "unknown"}:
                        add(
                            "eir-compliance",
                            rid,
                            "major",
                            f"EIR compliance not stated: {rid}",
                            f"Compliance is {raw!r}: state Yes, Partial or No and explain any gap",
                        )

    if functional is not None:
        federation = find_section(secs, "federation")
        rows: list[str] = []
        if federation is not None:
            found = tables(lines, federation[1], federation[2])
            # Sub-sections may hold other "System" or "Model" tables: prefer the code table.
            picked = [t for t in found if re.search(r"volume|functional", t[0][0], re.IGNORECASE)]
            picked = picked or [t for t in found if re.search(r"system|model", t[0][0], re.IGNORECASE)]
            rows = [re.sub(r"[*_`]", "", r[0]).strip() for t in picked for r in t[1:] if any(r)]
            if not any(rows):
                add(
                    "no-volume-codes",
                    "federation",
                    "major",
                    "Federation codes not readable",
                    "the federation section needs a table with the volume / functional breakdown "
                    "codes in its first column; no code was checked against the naming config",
                )
                rows = []
        for code in rows:
            if PLACEHOLDER.search(code):
                continue
            allowed = (
                code in functional["codes"]
                if "codes" in functional
                else re.fullmatch(functional["pattern"].strip("^$"), code) is not None
            )
            if not allowed:
                add(
                    "bad-volume",
                    code,
                    "major",
                    f"Federation code not in the naming convention: {code or '(blank)'}",
                    f"'{code}' is not allowed by the '{functional['name']}' field of the naming config",
                )
    return issues


def read_eir_ids(path: Path) -> list[str]:
    text = read_text_any(path)
    try:
        # Only the delimiter: a header without quotes makes the sniffed dialect misread "" in the rows.
        delimiter = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    reader.fieldnames = [(h or "").strip() for h in reader.fieldnames or []]
    if "requirement_id" not in reader.fieldnames:
        raise InputError(f"{path.name}: no 'requirement_id' column")
    ids = []
    for line_no, row in enumerate(reader, start=2):
        rid = (row.get("requirement_id") or "").strip()
        if rid:
            ids.append(rid)
        elif any(row.values()):
            raise InputError(f"{path.name} line {line_no}: no requirement_id (run eir_req_check.py on it)")
    if not ids:
        raise InputError(f"{path.name}: lists no requirement IDs")
    return list(dict.fromkeys(ids))


def read_functional_field(path: Path) -> dict[str, Any]:
    try:
        config = json.loads(read_text_any(path))
    except json.JSONDecodeError as exc:
        raise InputError(f"cannot read {path.name}: {exc}") from exc
    for field in config.get("fields", []):
        names = {field.get("name"), *field.get("aliases", [])}
        if names & set(FUNCTIONAL_FIELDS) and ("codes" in field or "pattern" in field):
            return field
    raise InputError(f"{path.name}: no 'volume' or 'functional' field with codes or a pattern")


def detect_type(text: str) -> str:
    first = next((line.lower() for line in text.splitlines() if line.startswith("#")), "")
    if "post-appointment" in first or "post appointment" in first:
        return "post"
    if "pre-appointment" in first or "pre appointment" in first:
        return "pre"
    raise InputError("cannot tell pre- from post-appointment BEP from the first heading; give --type")


def render(issues: list[dict[str, Any]], fmt: str, source: str, bep_type: str) -> str:
    if fmt == "issues":
        envelope = {
            "schema": "bim-skills/issues@1",
            "source": "management/bep-builder",
            "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "models": [source],
            "issues": issues,
        }
        return json.dumps(envelope, indent=2)
    lines = [f"{i['severity']:<6} {i['title']} ({i['description']})" for i in issues]
    lines.append(f"\n{bep_type}-appointment BEP {source}: {len(issues)} gap(s)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("bep", type=Path, help="BEP in Markdown")
    parser.add_argument("--type", choices=["pre", "post"], help="BEP type (default: from the first heading)")
    parser.add_argument("--eir-csv", type=Path, help="EIR requirements CSV with a requirement_id column")
    parser.add_argument("--naming-config", type=Path, help="naming-convention config JSON")
    parser.add_argument("--format", choices=["table", "issues"], default="table")
    args = parser.parse_args(argv)
    try:
        text = read_text_any(args.bep)
        bep_type = args.type or detect_type(text)
        eir_ids = read_eir_ids(args.eir_csv) if args.eir_csv else []
        functional = read_functional_field(args.naming_config) if args.naming_config else None
    except (InputError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    issues = check(text, bep_type, eir_ids, functional)
    print(render(issues, args.format, args.bep.name, bep_type))
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
