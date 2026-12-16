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
    uv run scripts/iso19650_name.py next --project PRJ1 --originator ABC --volume ZZ \\
        --level 01 --type DR --role A --existing register.txt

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
FALLBACK_CONFIG: dict[str, Any] = {
    "delimiter": "-",
    "strip_extension": True,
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
    return config


def strip_extension(name: str) -> str:
    """Drop a file extension such as ``.pdf`` or ``.ifc`` (but keep dotted revisions inside)."""
    return re.sub(r"\.[A-Za-z][A-Za-z0-9]{1,4}$", "", name)


def validate_name(name: str, config: dict[str, Any]) -> dict[str, Any]:
    """Return ``{"name", "valid", "fields", "errors"}`` for one container name."""
    raw = name.strip()
    base = strip_extension(raw) if config.get("strip_extension", True) else raw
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
        base = strip_extension(item.strip())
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


def read_names(args: argparse.Namespace) -> list[str]:
    names = list(args.names or [])
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8-sig")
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
    try:
        config = load_config(args.config)
        if args.command == "validate":
            names = read_names(args)
            if not names:
                print("error: no names given", file=sys.stderr)
                return 2
            results = [validate_name(n, config) for n in names]
            print(render(results, args.format))
            return 0 if all(r["valid"] for r in results) else 1

        values = {k: getattr(args, k) for k in ("project", "originator", "volume", "level", "type", "role")}
        values = {k: v for k, v in values.items() if v}
        for item in args.set:
            key, _, value = item.partition("=")
            values[key] = value
        existing = []
        if args.existing:
            existing = Path(args.existing).read_text(encoding="utf-8-sig").splitlines()
        print(next_name(values, existing, config))
        return 0
    except (ConfigError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
