# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Check element, type, storey and file names in an IFC model against a rules file.

Rules file (JSON, see assets/naming-rules.json)::

    {
      "name": "Project naming rules v1",
      "file_name": {"pattern": "^[A-Z0-9]{2,6}-...$", "description": "ISO 19650-2 container name"},
      "rules": [
        {"ifc_class": "IfcWall", "pattern": "^WAL-(EXT|INT)-\\\\d{3}-\\\\d{2}$",
         "description": "WAL-<EXT|INT>-<thickness mm>-<nn>", "severity": "minor", "unique": false},
        {"ifc_class": "IfcWallType", "pattern": "^WAL-(EXT|INT)-\\\\d{3}$"}
      ]
    }

The first rule whose ``ifc_class`` matches an entity (subclasses included, unless
``"include_subtypes": false``) applies; put specific classes before general ones.
``"unique": true`` also flags names used by more than one entity of that rule.
``"attribute"`` checks another attribute than ``Name`` (``LongName``, ``ObjectType``,
``Tag``, ``Description``), for example room names that Revit exports to
``IfcSpace.LongName``. The rules file may be UTF-8 (with or without BOM), UTF-16 with BOM
or cp1252; names are compared after Unicode NFC normalisation.
Entities with no matching rule are not checked; use ``--report-unmatched`` to list them.
A rule whose ``ifc_class`` is not an IFC class (typo) or that has an unknown key is an input
error; a rule that matches nothing in the model is warned about on stderr, and a run that
checks no name exits 1.
Every issue carries a stable ``data.key`` (hash of check kind, rule class and GlobalIds).

Usage::

    uv run scripts/check_names.py model.ifc --rules assets/naming-rules.json
    uv run scripts/check_names.py model.ifc --rules rules.json --format issues -o naming-issues.json

Exit codes: 0 all names comply, 1 violations found (or nothing checked), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.ifcopenshell_wrapper as wrapper

SOURCE = "coordination/naming-convention-check"
CHECKED_ROOTS = ("IfcElement", "IfcTypeObject", "IfcSpatialElement")
# IfcSpatialElement is IFC4+; IFC2X3 only has IfcSpatialStructureElement.
IFC2X3_ROOTS = ("IfcElement", "IfcTypeObject", "IfcSpatialStructureElement")
SCHEMAS = ("IFC2X3", "IFC4", "IFC4X3_ADD2")
ATTRIBUTES = ("Name", "LongName", "ObjectType", "Tag", "Description")
SEVERITIES = ("critical", "major", "minor", "info")


def read_text(path: Path) -> str:
    """UTF-8 (BOM optional), UTF-16 with BOM, else cp1252; NFC-normalised."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError as exc:
                raise ValueError(f"{path}: cannot decode as UTF-8, UTF-16 or cp1252") from exc
    return unicodedata.normalize("NFC", text)


def known_in(cls: str) -> list[str]:
    """The IFC schemas that declare an entity of this name."""
    found = []
    for schema in SCHEMAS:
        try:
            wrapper.schema_by_name(schema).declaration_by_name(cls)
            found.append(schema)
        except Exception:  # RuntimeError / IndexError for unknown names, depending on version
            continue
    return found


def finding_key(*parts: Any) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def check_keys(obj: Any, known: set[str], where: str) -> None:
    """An unknown key is a typo that would silently drop a rule; ``_`` and note keys are free."""
    if not isinstance(obj, dict):
        raise ValueError(f"{where} must be an object")
    extra = [
        k for k in obj if k not in known | {"description", "comment", "note"} and k[:1] not in ("_", "$")
    ]
    if extra:
        raise ValueError(f"{where}: unknown key(s) {', '.join(map(repr, extra))} (typo?)")


def load_rules(path: Path) -> dict[str, Any]:
    data = json.loads(read_text(path))
    check_keys(data, {"name", "file_name", "rules"}, "rules file")
    if data.get("file_name") is not None:
        check_keys(data["file_name"], {"pattern", "severity"}, "file_name")
        if not data["file_name"].get("pattern"):
            raise ValueError("file_name needs a 'pattern'")
    rule_keys = {"name", "ifc_class", "pattern", "severity", "unique", "attribute", "include_subtypes"}
    for rule in data.get("rules", []):
        check_keys(rule, rule_keys, "rule")
        if "ifc_class" not in rule or "pattern" not in rule:
            raise ValueError(f"rule needs 'ifc_class' and 'pattern': {rule}")
        if rule.setdefault("attribute", "Name") not in ATTRIBUTES:
            raise ValueError(f"rule attribute {rule['attribute']!r} must be one of {', '.join(ATTRIBUTES)}")
        if rule.setdefault("severity", "minor") not in SEVERITIES:
            raise ValueError(f"rule severity {rule['severity']!r} must be one of {', '.join(SEVERITIES)}")
        if not known_in(rule["ifc_class"]):
            raise ValueError(f"{rule['ifc_class']!r} is not an IFC class (typo?)")
        rule["_regex"] = re.compile(rule["pattern"])
    if data.get("file_name"):
        if data["file_name"].setdefault("severity", "minor") not in SEVERITIES:
            raise ValueError(
                f"file_name severity {data['file_name']['severity']!r} "
                "must be one of critical, major, minor or info"
            )
        data["file_name"]["_regex"] = re.compile(data["file_name"]["pattern"])
    return data


def matching_rule(entity: ifcopenshell.entity_instance, rules: list[dict[str, Any]]):
    for rule in rules:
        if rule.get("include_subtypes", True):
            try:
                if entity.is_a(rule["ifc_class"]):
                    return rule
            except RuntimeError:  # class not in this model's schema
                continue
        elif entity.is_a() == rule["ifc_class"]:
            return rule
    return None


def ref(e: ifcopenshell.entity_instance, model_name: str) -> dict[str, Any]:
    return {
        "guid": getattr(e, "GlobalId", None),
        "ifc_class": e.is_a(),
        "name": e.Name,
        "model": model_name,
        "step_id": e.id(),
    }


def check(model_path: Path, rules: dict[str, Any]) -> dict[str, Any]:
    model = ifcopenshell.open(str(model_path))
    name = model_path.name
    violations: list[dict[str, Any]] = []
    unmatched: dict[str, int] = defaultdict(int)
    checked = 0
    by_rule_name: dict[int, dict[str, list]] = defaultdict(lambda: defaultdict(list))

    file_rule = rules.get("file_name")
    if file_rule and "_regex" in file_rule and not file_rule["_regex"].fullmatch(model_path.stem):
        violations.append(
            {
                "kind": "file-name",
                "severity": file_rule.get("severity", "minor"),
                "title": f"File name '{model_path.stem}' does not match the naming convention",
                "expected": file_rule.get("description") or file_rule["pattern"],
                "elements": [],
                "key": finding_key("file-name", model_path.name),
            }
        )

    skipped = []
    for rule in rules.get("rules", []):
        try:
            wrapper.schema_by_name(model.schema).declaration_by_name(rule["ifc_class"])
        except Exception:  # not declared in this model's schema
            skipped.append(
                {"check": rule["ifc_class"], "title": "naming", "reason": f"not in {model.schema}"}
            )
            print(
                f"warning: {rule['ifc_class']} does not exist in {model.schema}; rule skipped",
                file=sys.stderr,
            )
    hits: dict[int, int] = defaultdict(int)
    roots = IFC2X3_ROOTS if model.schema == "IFC2X3" else CHECKED_ROOTS
    entities = [e for root in roots for e in model.by_type(root)]
    for e in entities:
        if e.is_a("IfcFeatureElement"):
            continue
        rule = matching_rule(e, rules.get("rules", []))
        if rule is None:
            unmatched[e.is_a()] += 1
            continue
        checked += 1
        hits[id(rule)] += 1
        attr = rule["attribute"]
        value = unicodedata.normalize("NFC", str(getattr(e, attr, None) or "")).strip()
        expected = rule.get("description") or rule["pattern"]
        ident = e.GlobalId if hasattr(e, "GlobalId") else e.id()
        # keys of Name rules stay as they were; other attributes add the attribute name
        key_parts = (rule["ifc_class"], ident) if attr == "Name" else (rule["ifc_class"], attr, ident)
        if not value:
            violations.append(
                {
                    "kind": "missing-name",
                    "severity": rule.get("severity", "minor"),
                    "title": f"{e.is_a()} #{e.id()} has no {attr}",
                    "expected": expected,
                    "elements": [ref(e, name)],
                    "key": finding_key("missing-name", *key_parts),
                }
            )
            continue
        if not rule["_regex"].fullmatch(value):
            label = "name" if attr == "Name" else attr
            violations.append(
                {
                    "kind": "pattern",
                    "severity": rule.get("severity", "minor"),
                    "title": f"{e.is_a()} {label} '{value}' does not match {rule['ifc_class']} rule",
                    "expected": expected,
                    "elements": [ref(e, name)],
                    "key": finding_key("pattern", *key_parts),
                }
            )
        if rule.get("unique"):
            by_rule_name[id(rule)][value].append(e)

    for rule in rules.get("rules", []):
        for value, group in by_rule_name.get(id(rule), {}).items():
            if len(group) > 1:
                violations.append(
                    {
                        "kind": "duplicate-name",
                        "severity": rule.get("severity", "minor"),
                        "title": f"Name '{value}' is used by {len(group)} {rule['ifc_class']} entities",
                        "expected": "unique names",
                        "elements": [ref(e, name) for e in group],
                        # keyed by the shared name, so the issue survives a third copy appearing
                        "key": finding_key("duplicate-name", rule["ifc_class"], value),
                    }
                )

    for rule in rules.get("rules", []):
        if not hits.get(id(rule)):
            print(f"warning: rule for {rule['ifc_class']} matched no entity in {name}", file=sys.stderr)
    if not checked:
        print(f"warning: no name in {name} was checked; check the rules' ifc_class values", file=sys.stderr)
    return {
        "model": name,
        "rules": rules.get("name"),
        "checked": checked,
        "violations": violations,
        "unmatched_classes": dict(sorted(unmatched.items())),
        "skipped": skipped,
    }


def to_issues(result: dict[str, Any]) -> dict[str, Any]:
    issues = [
        {
            "id": f"NM-{i:04d}",
            "title": v["title"],
            "description": f"Expected: {v['expected']}",
            "category": "naming",
            "severity": v["severity"],
            "status": "open",
            "location": None,
            "elements": v["elements"],
            "labels": ["naming", v["kind"]],
            "assigned_to": None,
            "data": {"kind": v["kind"], "rules": result["rules"], "key": v["key"]},
        }
        for i, v in enumerate(result["violations"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [result["model"]],
        "skipped_checks": result["skipped"],
        "issues": issues,
    }


def to_table(result: dict[str, Any], report_unmatched: bool) -> str:
    lines = [
        f"Model: {result['model']}   Rules: {result['rules']}",
        f"Names checked: {result['checked']}   Violations: {len(result['violations'])}",
        "",
    ]
    for v in result["violations"]:
        lines.append(f"[{v['severity']}] {v['title']}")
        lines.append(f"         expected: {v['expected']}")
    if report_unmatched and result["unmatched_classes"]:
        lines.append("")
        lines.append("Classes without a rule (not checked):")
        for cls, n in result["unmatched_classes"].items():
            lines.append(f"  {cls}: {n}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("model", type=Path, help="IFC file to check")
    parser.add_argument("--rules", type=Path, required=True, help="naming rules JSON")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    parser.add_argument("-o", "--output", type=Path, help="write the result to this file")
    parser.add_argument("--report-unmatched", action="store_true", help="list classes no rule covers")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for path in (args.model, args.rules):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        rules = load_rules(args.rules)
        result = check(args.model, rules)
    except (ValueError, re.error, json.JSONDecodeError) as exc:
        print(f"error: invalid rules file: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "table":
        text = to_table(result, args.report_unmatched)
    elif args.format == "json":
        text = json.dumps(result, indent=2, ensure_ascii=False)
    else:
        text = json.dumps(to_issues(result), indent=2, ensure_ascii=False)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(text)
    return 1 if result["violations"] or not result["checked"] else 0


if __name__ == "__main__":
    sys.exit(main())
