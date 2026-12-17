# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Validate ISO 19650 information-container names, or generate the next free name.

The field rules come from a JSON config (default: ``../templates/naming-config.json``,
shaped like the UK National Annex to BS EN ISO 19650-2). Edit a copy of that file to
match your project information standard and pass it with ``--config``.

Examples::

    uv run scripts/iso19650_name.py validate PRJ1-ABC-ZZ-01-DR-A-0001
    uv run scripts/iso19650_name.py validate --file register.txt --format json
    uv run scripts/iso19650_name.py validate --register register.csv --name-col container_name \\
        --status-col status --revision-col revision
    uv run scripts/iso19650_name.py next --project PRJ1 --originator ABC --volume ZZ \\
        --level 01 --type DR --role A --existing register.txt

``--register`` reads a CSV document register and also checks each row's status
(suitability) code, revision code and the pairing between them, using ``status_rules``
from the config (UK NA defaults: S0 with WIP versions P01.01, S1-S4/S6/S7 and B with
preliminary revisions P01, A and CR with contractual revisions C01).

Exit codes: 0 all names valid, 1 at least one invalid name, 2 usage or config error.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "templates" / "naming-config.json"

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


class ConfigError(ValueError):
    """Raised when the naming config is unusable."""


def load_config(path: Path | None) -> dict[str, Any]:
    if path is None:
        if not DEFAULT_CONFIG.exists():
            return FALLBACK_CONFIG
        path = DEFAULT_CONFIG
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


def validate_name(name: str, config: dict[str, Any]) -> dict[str, Any]:
    """Return ``{"name", "valid", "fields", "errors"}`` for one container name."""
    raw = name.strip()
    base = strip_extension(raw, config.get("extensions")) if config.get("strip_extension", True) else raw
    delimiter = config["delimiter"]
    parts = base.split(delimiter)
    fields_cfg = config["fields"]
    errors: list[str] = []
    parsed: dict[str, str] = {}

    required = [f for f in fields_cfg if f.get("required", True)]
    if len(parts) < len(required) or len(parts) > len(fields_cfg):
        errors.append(
            f"expected {len(required)}"
            + (f"-{len(fields_cfg)}" if len(fields_cfg) != len(required) else "")
            + f" fields separated by '{delimiter}', found {len(parts)}"
        )
    for field, value in zip(fields_cfg, parts, strict=False):
        parsed[field["name"]] = value
        if value != value.strip() or not value:
            errors.append(f"{field['name']}: empty or padded value")
            continue
        if "codes" in field:
            if value not in field["codes"]:
                allowed = ", ".join(sorted(field["codes"]))
                errors.append(f"{field['name']}: '{value}' is not an allowed code ({allowed})")
        elif not re.fullmatch(field["pattern"].strip("^$"), value):
            errors.append(f"{field['name']}: '{value}' does not match {field['pattern']}")
    return {"name": raw, "valid": not errors, "fields": parsed, "errors": errors}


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
        if field["name"] not in values:
            raise ConfigError(f"missing value for field '{field['name']}'")
        prefix_values.append(values[field["name"]])
    prefix = delimiter.join(prefix_values) + delimiter

    used: list[str] = []
    for item in existing:
        base = strip_extension(item.strip(), config.get("extensions"))
        if base.startswith(prefix):
            tail = base[len(prefix) :]
            if tail.isdigit():
                used.append(tail)
    match = re.search(r"\{(\d+)(?:,(\d+))?\}", number_field.get("pattern", ""))
    width = max([len(u) for u in used] + [int(match.group(1)) if match else 4])
    nxt = max([int(u) for u in used], default=0) + 1
    candidate = prefix + str(nxt).zfill(width)
    result = validate_name(candidate, config)
    if not result["valid"]:
        raise ConfigError("generated name is invalid: " + "; ".join(result["errors"]))
    return candidate


def check_status_revision(status: str, revision: str, config: dict[str, Any]) -> list[str]:
    """Errors for a status (suitability) code and revision that do not fit or do not pair."""
    status, revision = status.strip(), revision.strip()
    rules = config["status_rules"]
    errors = []
    if not status:
        errors.append("status: missing")
    if not revision:
        errors.append("revision: missing")
    if errors:
        return errors
    rule = next((r for r in rules if re.fullmatch(r["status"].strip("^$"), status)), None)
    if rule is None:
        return [f"status: '{status}' is not an allowed status code"]
    if not any(re.fullmatch(r["revision"].strip("^$"), revision) for r in rules):
        return [f"revision: '{revision}' is not a valid revision code"]
    if not re.fullmatch(rule["revision"].strip("^$"), revision):
        return [f"status {status} ({rule.get('state', '')}) does not pair with revision {revision}"]
    return []


def read_text_any(path: Path) -> str:
    """Decode a text file written by any common Windows or Unix tool.

    UTF-16 with a BOM (Windows PowerShell 5.1 ``>``), UTF-8 with or without a BOM, then
    cp1252 (``Out-File -Encoding Default``). Undecodable input raises ConfigError (exit 2).
    """
    data = Path(path).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeError:
            continue
    raise ConfigError(f"cannot decode {path}: save it as UTF-8 (Out-File -Encoding utf8)")


def validate_register(path: Path, name_col: str, status_col: str | None, revision_col: str | None, config):
    """Validate every row of a CSV register: name, and status/revision when columns are given."""
    try:
        reader = csv.DictReader(io.StringIO(read_text_any(path), newline=""))
        columns = reader.fieldnames or []
        for col in filter(None, (name_col, status_col, revision_col)):
            if col not in columns:
                raise ConfigError(f"{path} has no column '{col}' (columns: {', '.join(columns)})")
        rows = list(reader)
    except csv.Error as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    results = []
    for row in rows:
        name = (row.get(name_col) or "").strip()
        if not name:
            continue
        result = validate_name(name, config)
        if status_col or revision_col:
            extra = check_status_revision(
                row.get(status_col or "", "") or "", row.get(revision_col or "", "") or "", config
            )
            if not status_col:
                extra = [e for e in extra if not e.startswith("status")]
            if not revision_col:
                extra = [e for e in extra if not e.startswith("revision")]
            result["errors"].extend(extra)
            result["valid"] = not result["errors"]
            result["status"] = (row.get(status_col or "") or "").strip()
            result["revision"] = (row.get(revision_col or "") or "").strip()
        results.append(result)
    return results


def read_names(args: argparse.Namespace) -> list[str]:
    names = list(args.names or [])
    if args.file:
        text = read_text_any(Path(args.file))
        names.extend(line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#"))
    return names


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
        lines.append(f"{mark} {r['name']}")
        lines.extend(f"      - {e}" for e in r["errors"])
    valid = sum(r["valid"] for r in results)
    lines.append(f"\n{valid}/{len(results)} names valid")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--config", type=Path, help="naming config JSON (default: templates/naming-config.json)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    v = sub.add_parser("validate", help="validate one or more names")
    v.add_argument("names", nargs="*", help="container names or file names")
    v.add_argument("--file", help="text file with one name per line")
    v.add_argument("--register", type=Path, help="CSV document register (checks status and revision too)")
    v.add_argument("--name-col", default="container_name", help="register column with the name")
    v.add_argument("--status-col", help="register column with the status / suitability code")
    v.add_argument("--revision-col", help="register column with the revision code")
    v.add_argument("--format", choices=["table", "json", "csv"], default="table")

    n = sub.add_parser("next", help="generate the next free name")
    n.add_argument("--existing", help="text file with names already in use")
    n.add_argument(
        "--set", action="append", default=[], metavar="FIELD=VALUE", help="value for any field (repeatable)"
    )
    for field in ("project", "originator", "volume", "level", "type", "role"):
        n.add_argument(f"--{field}")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        config = load_config(args.config)
        if args.command == "validate":
            names = read_names(args)
            results = [validate_name(n, config) for n in names]
            if args.register:
                results += validate_register(
                    args.register, args.name_col, args.status_col, args.revision_col, config
                )
            if not results:
                print("error: no names given", file=sys.stderr)
                return 2
            print(render(results, args.format))
            return 0 if all(r["valid"] for r in results) else 1

        values = {k: getattr(args, k) for k in ("project", "originator", "volume", "level", "type", "role")}
        values = {k: v for k, v in values.items() if v}
        for item in args.set:
            key, _, value = item.partition("=")
            values[key] = value
        existing = []
        if args.existing:
            existing = read_text_any(Path(args.existing)).splitlines()
        print(next_name(values, existing, config))
        return 0
    except (ConfigError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
