# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Check element, type, storey and file names in an IFC model against a rules file.

Rules file (JSON, see templates/naming-rules.json)::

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
Entities with no matching rule are not checked; use ``--report-unmatched`` to list them.

Usage::

    uv run scripts/check_names.py model.ifc --rules templates/naming-rules.json
    uv run scripts/check_names.py model.ifc --rules rules.json --format issues -o naming-issues.json

Exit codes: 0 all names comply, 1 violations found, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell

SOURCE = "coordination/naming-convention-check"
CHECKED_ROOTS = ("IfcElement", "IfcTypeObject", "IfcSpatialElement")
# IfcSpatialElement is IFC4+; IFC2X3 only has IfcSpatialStructureElement.
IFC2X3_ROOTS = ("IfcElement", "IfcTypeObject", "IfcSpatialStructureElement")


def load_rules(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    for rule in data.get("rules", []):
        if "ifc_class" not in rule or "pattern" not in rule:
            raise ValueError(f"rule needs 'ifc_class' and 'pattern': {rule}")
        rule["_regex"] = re.compile(rule["pattern"])
    if data.get("file_name", {}).get("pattern"):
        data["file_name"]["_regex"] = re.compile(data["file_name"]["pattern"])
    return data


def matching_rule(entity: ifcopenshell.entity_instance, rules: list[dict[str, Any]]):
    for rule in rules:
        if rule.get("include_subtypes", True):
            if entity.is_a(rule["ifc_class"]):
                return rule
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
            }
        )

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
        value = (e.Name or "").strip()
        expected = rule.get("description") or rule["pattern"]
        if not value:
            violations.append(
                {
                    "kind": "missing-name",
                    "severity": rule.get("severity", "minor"),
                    "title": f"{e.is_a()} #{e.id()} has no Name",
                    "expected": expected,
                    "elements": [ref(e, name)],
                }
            )
            continue
        if not rule["_regex"].fullmatch(value):
            violations.append(
                {
                    "kind": "pattern",
                    "severity": rule.get("severity", "minor"),
                    "title": f"{e.is_a()} name '{value}' does not match {rule['ifc_class']} rule",
                    "expected": expected,
                    "elements": [ref(e, name)],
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
                    }
                )

    return {
        "model": name,
        "rules": rules.get("name"),
        "checked": checked,
        "violations": violations,
        "unmatched_classes": dict(sorted(unmatched.items())),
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
            "data": {"kind": v["kind"], "rules": result["rules"]},
        }
        for i, v in enumerate(result["violations"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [result["model"]],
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
    return 1 if result["violations"] else 0


if __name__ == "__main__":
    sys.exit(main())
