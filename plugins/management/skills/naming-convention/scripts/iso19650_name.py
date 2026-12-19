# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Validate ISO 19650 information-container names, or generate the next free name.

The field rules come from a JSON config. Two are bundled, shaped like the UK National
Annex (NA) to BS EN ISO 19650-2:

* ``--edition pre-2021`` (default): ``../assets/naming-config.json``. Fields project,
  originator, volume, level, type, role, number; 2-character volume and level codes;
  the Type and Role code lists as widely published before 2021.
* ``--edition 2021``: ``../assets/naming-config-2021.json``. Fields project, originator,
  functional (breakdown), spatial (breakdown), form, discipline, number. The 2021 annex
  removed the recommended field lengths, so any length of A-Z/0-9 passes. Form and
  Discipline codes outside the bundled ``reference_codes`` (a published reproduction of the
  annex lists) give a warning, not an error: load the project's lists into ``codes`` in a copy.

Edit a copy to match your project information standard and pass it with ``--config``.
``next`` accepts both editions' field names (``--volume`` or ``--functional`` ...).

Examples::

    uv run scripts/iso19650_name.py validate PRJ1-ABC-ZZ-01-DR-A-0001
    uv run scripts/iso19650_name.py validate --file register.txt --format json
    uv run scripts/iso19650_name.py --edition 2021 validate PRJ1-ABC-ZZ-Z1L02-M-A-0001
    uv run scripts/iso19650_name.py validate --file names.txt --format issues > naming-issues.json
    uv run scripts/iso19650_name.py validate --register register.csv --name-col container_name \\
        --status-col status --revision-col revision
    uv run scripts/iso19650_name.py next --project PRJ1 --originator ABC --volume ZZ \\
        --level 01 --type DR --role A --existing register.txt

``--register`` reads a CSV document register and also checks each row's status
(suitability) code, revision code and the pairing between them, using ``status_rules``
from the config (UK NA defaults: S0 with WIP versions P01.01, S1-S4/S6/S7 and B with
preliminary revisions P01, A and CR with contractual revisions C01). Give either or both
of ``--status-col`` and ``--revision-col``: a supplied code is validated on its own, and
the pairing is checked when both columns are present.

Container names must be unique: a name listed twice is flagged (in a ``--file`` list only
when the extension repeats too, since ``.pdf`` and ``.dwg`` renditions share one ID; in a
register unless ``--allow-history`` and the revisions differ). A register row that has data
but no name is invalid.

``next`` compares the prefix with ``--existing`` ignoring case, counts the number of a name
with an unknown extension or suffix (``0007_rev2.pdf``) as used, and warns about names with
that prefix it cannot read cleanly.

Exit codes: 0 all names valid, 1 at least one invalid name, 2 usage or config error.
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

ASSETS = Path(__file__).resolve().parent.parent / "assets"
DEFAULT_CONFIG = ASSETS / "naming-config.json"
EDITION_CONFIGS = {"pre-2021": DEFAULT_CONFIG, "2021": ASSETS / "naming-config-2021.json"}
# Field names of the two UK NA editions, so `next` takes either spelling.
FIELD_ALIASES = {"volume": "functional", "level": "spatial", "type": "form", "role": "discipline"}
FIELD_ALIASES.update({v: k for k, v in FIELD_ALIASES.items()})

# Used only when the skill folder was copied without its templates.
DEFAULT_EXTENSIONS = [
    "pdf", "ifc", "ifczip", "ifcxml", "rvt", "rfa", "dwg", "dxf", "dgn", "nwc", "nwd", "nwf",
    "docx", "doc", "xlsx", "xls", "csv", "pptx", "zip", "jpg", "png", "bcf", "bcfzip", "ids",
    "skp", "pln", "txt", "xml", "json",
]  # fmt: skip

DEFAULT_STATUS_RULES: list[dict[str, str]] = [
    {"status": "^S0$", "revision": "^P[0-9]{2}\\.[0-9]{1,2}$", "state": "WIP"},
    {"status": "^S[1-467]$", "revision": "^P[0-9]{2}$", "state": "Shared"},
    {"status": "^A[0-9]+$", "revision": "^C[0-9]{2}$", "state": "Published"},
    {"status": "^B[0-9]+$", "revision": "^P[0-9]{2}$", "state": "Published"},
    {"status": "^CR$", "revision": "^C[0-9]{2}$", "state": "Published"},
]

FALLBACK_CONFIG: dict[str, Any] = {
    "edition": "pre-2021",
    "delimiter": "-",
    "strip_extension": True,
    "extensions": DEFAULT_EXTENSIONS,
    "status_rules": DEFAULT_STATUS_RULES,
    "fields": [
        {"name": "project", "required": True, "pattern": "^[A-Z0-9]{2,6}$"},
        {"name": "originator", "required": True, "pattern": "^[A-Z0-9]{3,6}$"},
        {"name": "volume", "required": True, "pattern": "^[A-Z0-9]{2}$"},
        {"name": "level", "required": True, "pattern": "^[A-Z0-9]{2}$"},
        {"name": "type", "required": True, "pattern": "^[A-Z0-9]{2}$"},
        {"name": "role", "required": True, "pattern": "^[A-Z]{1,2}$"},
        {"name": "number", "required": True, "pattern": "^[0-9]{4,6}$"},
    ],
}

FALLBACK_2021: dict[str, Any] = {
    **FALLBACK_CONFIG,
    "edition": "2021",
    "fields": [
        {"name": name, "required": True, "pattern": "^[0-9]+$" if name == "number" else "^[A-Z0-9]+$"}
        for name in ("project", "originator", "functional", "spatial", "form", "discipline", "number")
    ],
}


class ConfigError(ValueError):
    """Raised when the naming config is unusable."""


def load_config(path: Path | None, edition: str | None = None) -> dict[str, Any]:
    """Load ``path``, or the bundled config of ``edition`` (default ``pre-2021``)."""
    if path is not None and edition is not None:
        raise ConfigError("give --config or --edition, not both")
    if path is None:
        edition = edition or "pre-2021"
        if edition not in EDITION_CONFIGS:
            raise ConfigError(f"unknown edition {edition!r}; use {' or '.join(EDITION_CONFIGS)}")
        path = EDITION_CONFIGS[edition]
        if not path.exists():  # skill folder copied without its assets
            return FALLBACK_2021 if edition == "2021" else FALLBACK_CONFIG
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read config {path}: {exc}") from exc
    fields = config.get("fields")
    if not isinstance(fields, list) or not fields:
        raise ConfigError("config needs a non-empty 'fields' list")
    for field in fields:
        if "name" not in field or not ("pattern" in field or "codes" in field):
            raise ConfigError(f"field {field!r} needs 'name' and 'pattern' or 'codes'")
    config.setdefault("delimiter", "-")
    config.setdefault("extensions", DEFAULT_EXTENSIONS)
    config.setdefault("status_rules", DEFAULT_STATUS_RULES)
    try:
        for rule in config["status_rules"]:
            re.compile(rule["status"])
            re.compile(rule["revision"])
    except (KeyError, TypeError, re.error) as exc:
        raise ConfigError(f"bad 'status_rules' entry: {exc}") from exc
    return config


def strip_extension(name: str, extensions: list[str] | None = None) -> str:
    """Drop a known file extension such as ``.pdf`` or ``.ifc``.

    Only extensions in the list are removed, so a suffix such as ``.P01`` (a revision
    written into the file name) stays and makes the name fail validation.
    """
    stem, dot, ext = name.rpartition(".")
    known = {e.lower().lstrip(".") for e in (extensions or DEFAULT_EXTENSIONS)}
    return stem if dot and stem and ext.lower() in known else name


def _field_errors(parts: list[str], fields_cfg: list[dict[str, Any]], delimiter: str) -> list[str]:
    errors: list[str] = []
    required = [f for f in fields_cfg if f.get("required", True)]
    if len(parts) < len(required) or len(parts) > len(fields_cfg):
        errors.append(
            f"expected {len(required)}"
            + (f"-{len(fields_cfg)}" if len(fields_cfg) != len(required) else "")
            + f" fields separated by '{delimiter}', found {len(parts)}"
        )
    for field, value in zip(fields_cfg, parts, strict=False):
        if value != value.strip() or not value:
            errors.append(f"{field['name']}: empty or padded value")
            continue
        if "codes" in field:
            if value not in field["codes"]:
                allowed = ", ".join(sorted(field["codes"]))
                errors.append(f"{field['name']}: '{value}' is not an allowed code ({allowed})")
        elif not re.fullmatch(field["pattern"].strip("^$"), value):
            errors.append(f"{field['name']}: '{value}' does not match {field['pattern']}")
    return errors


def validate_name(name: str, config: dict[str, Any]) -> dict[str, Any]:
    """Return ``{"name", "valid", "fields", "errors"}`` for one container name."""
    raw = unicodedata.normalize("NFC", name.strip())
    base = strip_extension(raw, config.get("extensions")) if config.get("strip_extension", True) else raw
    delimiter = config["delimiter"]
    fields_cfg = config["fields"]
    parsed: dict[str, str] = {}

    # A dot left in the last field is an unknown extension or a revision suffix.
    stem, dot, suffix = base.rpartition(".")
    if dot and stem and delimiter not in suffix and config.get("strip_extension", True):
        if re.fullmatch(config.get("revision_pattern", r"[PC][0-9]{2}(\.[0-9]{1,2})?").strip("^$"), suffix):
            message = (
                f"revision '.{suffix}' appended to the name: keep revision in the register, not the name"
            )
        else:
            message = f"unknown extension '.{suffix}' (add it to 'extensions' in the config)"
        if not _field_errors(stem.split(delimiter), fields_cfg, delimiter):
            parsed = dict(zip((f["name"] for f in fields_cfg), stem.split(delimiter), strict=False))
            return {"name": raw, "valid": False, "fields": parsed, "errors": [message]}

    parts = base.split(delimiter)
    parsed = dict(zip((f["name"] for f in fields_cfg), parts, strict=False))
    errors = _field_errors(parts, fields_cfg, delimiter)
    if (
        errors
        and base != base.upper()
        and not _field_errors(base.upper().split(delimiter), fields_cfg, delimiter)
    ):
        lowered = [f["name"] for f, v in zip(fields_cfg, parts, strict=False) if v != v.upper()]
        errors = [f"lower case in {', '.join(lowered)}: use upper case ('{base.upper()}' would be valid)"]
    return {"name": raw, "valid": not errors, "fields": parsed, "errors": errors}


def field_value(field: dict[str, Any], values: dict[str, str]) -> str | None:
    """Value for ``field`` given under its own name, a config alias or the other edition's name."""
    names = [field["name"], *field.get("aliases", [])]
    if field["name"] in FIELD_ALIASES:
        names.append(FIELD_ALIASES[field["name"]])
    return next((values[n] for n in names if values.get(n)), None)


def next_name(values: dict[str, str], existing: list[str], config: dict[str, Any]) -> str:
    """Build the next free name for the given field values.

    The last field is treated as the sequential number; its width comes from the
    widest number already used with the same prefix, else from the config pattern.
    """
    fields_cfg = config["fields"]
    number_field = fields_cfg[-1]
    delimiter = config["delimiter"]
    prefix_values = []
    for field in fields_cfg[:-1]:
        value = field_value(field, values)
        if value is None:
            raise ConfigError(f"missing value for field '{field['name']}'")
        prefix_values.append(unicodedata.normalize("NFC", value))
    prefix = delimiter.join(prefix_values) + delimiter

    used: list[str] = []
    unclear: list[str] = []
    # A prefix after a separator (path, CSV column) counts; one inside a longer code does not.
    start = re.compile(rf"(?<![A-Z0-9{re.escape(delimiter)}]){re.escape(prefix)}([0-9]*)(.*)", re.IGNORECASE)
    for item in existing:
        base = strip_extension(unicodedata.normalize("NFC", item.strip()), config.get("extensions"))
        found = start.search(base)
        if found is None:
            continue
        if found.group(1):
            used.append(found.group(1))
        if found.start() or found.group(2) or not found.group(1):
            unclear.append(item.strip())
    if unclear:
        print(
            f"warning: {len(unclear)} existing name(s) with this prefix are not clean container names; "
            f"check their numbers: {', '.join(unclear[:5])}" + (", ..." if len(unclear) > 5 else ""),
            file=sys.stderr,
        )
    match = re.search(r"\{(\d+)(?:,(\d+))?\}", number_field.get("pattern", ""))
    width = max([len(u) for u in used] + [int(match.group(1)) if match else 4])
    nxt = max([int(u) for u in used], default=0) + 1
    if len(str(nxt)) > width:
        print(
            f"warning: number {nxt} is wider than the {width}-digit width used so far; "
            "the register will mix number widths",
            file=sys.stderr,
        )
    candidate = prefix + str(nxt).zfill(width)
    result = validate_name(candidate, config)
    if not result["valid"]:
        raise ConfigError("generated name is invalid: " + "; ".join(result["errors"]))
    return candidate


def check_status_revision(
    status: str,
    revision: str,
    config: dict[str, Any],
    *,
    check_status: bool = True,
    check_revision: bool = True,
) -> list[str]:
    """Errors for the status (suitability) code and revision supplied.

    Each supplied field is validated even when the other column is absent; pairing is only
    checked when both are present.
    """
    status, revision = status.strip(), revision.strip()
    rules = config["status_rules"]
    errors = []
    if check_status and not status:
        errors.append("status: missing")
    if check_revision and not revision:
        errors.append("revision: missing")
    if errors:
        return errors
    rule = None
    if check_status:
        rule = next((r for r in rules if re.fullmatch(r["status"].strip("^$"), status)), None)
        if rule is None:
            return [f"status: '{status}' is not an allowed status code"]
    if check_revision and not any(re.fullmatch(r["revision"].strip("^$"), revision) for r in rules):
        return [f"revision: '{revision}' is not a valid revision code"]
    if (
        rule is not None
        and check_revision
        and revision
        and not re.fullmatch(rule["revision"].strip("^$"), revision)
    ):
        return [f"status {status} ({rule.get('state', '')}) does not pair with revision {revision}"]
    return []


def read_text_any(path: Path) -> str:
    """Decode a text file written by any common Windows or Unix tool.

    UTF-16 with a BOM (Windows PowerShell 5.1 ``>``), UTF-8 with or without a BOM, then
    cp1252 (``Out-File -Encoding Default``). Undecodable input raises ConfigError (exit 2).
    The text is normalised to Unicode NFC.
    """
    data = Path(path).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise ConfigError(f"cannot decode {path}: save it as UTF-8 (Out-File -Encoding utf8)")


def validate_register(
    path: Path,
    name_col: str,
    status_col: str | None,
    revision_col: str | None,
    config: dict[str, Any],
    allow_history: bool = False,
) -> list[dict[str, Any]]:
    """Validate every row of a CSV register: name, and status/revision when columns are given."""
    try:
        text = read_text_any(path)
        delimiter = ","
        try:
            # Only the delimiter: a header without quotes makes the sniffed dialect misread "" in the rows.
            delimiter = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t").delimiter
        except csv.Error:
            pass
        reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
        columns = reader.fieldnames or []
        for col in filter(None, (name_col, status_col, revision_col)):
            if col not in columns:
                raise ConfigError(f"{path} has no column '{col}' (columns: {', '.join(columns)})")
        rows = list(reader)
    except csv.Error as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    results = []
    seen: dict[tuple[str, str], int] = {}
    for line_no, row in enumerate(rows, start=2):
        surplus = any(row.pop(None, None) or [])
        name = (row.get(name_col) or "").strip()
        if not name and not surplus and not any((v or "").strip() for v in row.values()):
            continue
        if name:
            result = validate_name(name, config)
        else:
            result = {"name": "", "fields": {}, "errors": [f"name: missing on line {line_no}"]}
        if surplus:
            result["errors"].append("row has more fields than the header (an unquoted delimiter?)")
        result["line"] = line_no
        if status_col or revision_col:
            extra = check_status_revision(
                row.get(status_col or "", "") or "",
                row.get(revision_col or "", "") or "",
                config,
                check_status=bool(status_col),
                check_revision=bool(revision_col),
            )
            result["errors"].extend(extra)
            result["status"] = (row.get(status_col or "") or "").strip()
            result["revision"] = (row.get(revision_col or "") or "").strip()
        key = (result["name"], result.get("revision", "") if allow_history else "")
        if name and key in seen:
            result["errors"].append(f"duplicate: container already listed on line {seen[key]}")
        else:
            seen[key] = line_no
        result["valid"] = not result["errors"]
        results.append(result)
    return results


def read_names(args: argparse.Namespace) -> list[str]:
    names = list(args.names or [])
    if args.file:
        text = read_text_any(Path(args.file))
        names.extend(line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#"))
    return names


def flag_duplicate_files(results: list[dict[str, Any]]) -> None:
    """A file name listed twice (same container and same extension) is a duplicate."""
    seen: set[str] = set()
    for result in results:
        if result["name"] in seen:
            result["errors"].append("duplicate: the same file name is listed twice")
            result["valid"] = False
        seen.add(result["name"])


def warn_reference_codes(results: list[dict[str, Any]], config: dict[str, Any]) -> None:
    """Warn about codes outside a field's ``reference_codes`` (a list that is not enforced)."""
    for field in config["fields"]:
        known = field.get("reference_codes")
        if not known:
            continue
        values = {r["fields"].get(field["name"], "") for r in results if r["valid"]}
        unknown = sorted(v for v in values if v not in known)
        if unknown:
            print(
                f"warning: {field['name']}: {', '.join(unknown)} not in the {config.get('edition', '')} "
                f"annex list as reproduced here ({', '.join(known)}); check the project's code list",
                file=sys.stderr,
            )


def issue_key(kind: str, subject: str) -> str:
    """Stable identity of a finding across runs (conventions section 4)."""
    return hashlib.sha1(f"{kind}|{subject}".encode()).hexdigest()[:12]


def to_issues(results: list[dict[str, Any]], sources: list[str]) -> str:
    issues = []
    for result in results:
        if result["valid"]:
            continue
        label = result["name"] or f"(missing, line {result.get('line')})"
        duplicate = any(e.startswith("duplicate") for e in result["errors"])
        kind = "duplicate-name" if duplicate else "invalid-name"
        subject = f"{result['name']}|{result.get('revision', '')}" if duplicate else label
        issues.append(
            {
                "id": f"NAME-{len(issues) + 1:04d}",
                "title": f"{'Duplicate' if duplicate else 'Invalid'} container name {label}",
                "description": "; ".join(result["errors"]),
                "category": "naming",
                "severity": "major",
                "status": "open",
                "elements": [],
                "labels": [],
                "assigned_to": None,
                "data": {
                    "key": issue_key(kind, subject),
                    "name": result["name"],
                    "errors": result["errors"],
                    **({"line": result["line"]} if "line" in result else {}),
                },
            }
        )
    envelope = {
        "schema": "bim-skills/issues@1",
        "source": "management/naming-convention",
        "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "models": sources,
        "issues": issues,
    }
    return json.dumps(envelope, indent=2)


def render(results: list[dict[str, Any]], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(results, indent=2)
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["name", "valid", "errors"])
        for r in results:
            writer.writerow([r["name"], r["valid"], " | ".join(r["errors"])])
        return buffer.getvalue()
    lines = []
    for r in results:
        mark = "OK " if r["valid"] else "BAD"
        lines.append(f"{mark} {r['name'] or '(no name)'}")
        lines.extend(f"      - {e}" for e in r["errors"])
    valid = sum(r["valid"] for r in results)
    lines.append(f"\n{valid}/{len(results)} names valid")
    return "\n".join(lines)


NEXT_FIELDS = ("project", "originator", "volume", "level", "type", "role",
               "functional", "spatial", "form", "discipline")  # fmt: skip


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", type=Path, help="naming config JSON (default: the --edition config)")
    parser.add_argument(
        "--edition",
        choices=sorted(EDITION_CONFIGS),
        help="bundled UK National Annex config: pre-2021 (default) or 2021",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    v = sub.add_parser("validate", help="validate one or more names")
    v.add_argument("names", nargs="*", help="container names or file names")
    v.add_argument("--file", help="text file with one name per line")
    v.add_argument("--register", type=Path, help="CSV document register (checks status and revision too)")
    v.add_argument("--name-col", default="container_name", help="register column with the name")
    v.add_argument("--status-col", help="register column with the status / suitability code")
    v.add_argument("--revision-col", help="register column with the revision code")
    v.add_argument(
        "--allow-history",
        action="store_true",
        help="register is a revision history: a name may repeat with different revisions",
    )
    v.add_argument(
        "--format", choices=["table", "json", "csv", "issues"], default="table",
        help="issues = bim-skills issues@1 JSON (category naming)",
    )  # fmt: skip

    n = sub.add_parser("next", help="generate the next free name")
    n.add_argument("--existing", help="text file with names already in use")
    n.add_argument(
        "--set", action="append", default=[], metavar="FIELD=VALUE", help="value for any field (repeatable)"
    )
    for field in NEXT_FIELDS:
        n.add_argument(f"--{field}")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        config = load_config(args.config, args.edition)
        if args.command == "validate":
            names = read_names(args)
            results = [validate_name(n, config) for n in names]
            flag_duplicate_files(results)
            if args.register:
                results += validate_register(
                    args.register,
                    args.name_col,
                    args.status_col,
                    args.revision_col,
                    config,
                    args.allow_history,
                )
            if not results:
                print("error: no names given", file=sys.stderr)
                return 2
            warn_reference_codes(results, config)
            if args.format == "issues":
                sources = [str(p) for p in (args.file, args.register) if p]
                print(to_issues(results, sources))
            else:
                print(render(results, args.format))
            return 0 if all(r["valid"] for r in results) else 1

        values = {k: getattr(args, k) for k in NEXT_FIELDS}
        values = {k: v for k, v in values.items() if v}
        for item in args.set:
            key, _, value = item.partition("=")
            values[key] = value
        existing = []
        if args.existing:
            existing = read_text_any(Path(args.existing)).splitlines()
            if not any(line.strip() for line in existing):
                print(f"warning: {args.existing} lists no names", file=sys.stderr)
        name = next_name(values, existing, config)
        warn_reference_codes([validate_name(name, config)], config)
        print(name)
        return 0
    except (ConfigError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
