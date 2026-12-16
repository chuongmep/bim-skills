# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4"]
# ///
"""Measure how complete the information in an IFC model is against a requirements file.

Requirements file (JSON, see templates/requirements.json)::

    {
      "name": "LOIN - Stage 4 Technical design",
      "requirements": [
        {
          "ifc_class": "IfcWall",
          "attributes": ["Name"],
          "properties": [
            {"pset": "Pset_WallCommon", "name": "IsExternal"},
            {"pset": "Pset_WallCommon", "name": "FireRating", "allowed": ["REI 60", "REI 90", "REI 120"]},
            {"pset": "Qto_WallBaseQuantities", "name": "NetVolume"},
            {"pset": "Pset_Custom", "name": "Code", "pattern": "^[A-Z]{2}\\\\d{3}$"}
          ]
        }
      ]
    }

Properties are read with type inheritance: a value on the element's type counts.
A value is missing when the property set or property is absent, or the value is
empty/None. ``allowed`` and ``pattern`` additionally check the value.

Usage::

    uv run scripts/check_completeness.py model.ifc --requirements templates/requirements.json
    uv run scripts/check_completeness.py model.ifc --requirements req.json --format issues -o gaps.json
    uv run scripts/check_completeness.py model.ifc --requirements req.json --min-percent 95

Exit codes: 0 every requirement met (or overall % >= --min-percent), 1 gaps found, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.util.element as uel

SOURCE = "coordination/parameter-completeness"


def is_empty(value: Any) -> bool:
    if isinstance(value, (list, tuple)):  # enumerated / list values
        return all(is_empty(v) for v in value)
    return value is None or (isinstance(value, str) and not value.strip())


def check_value(value: Any, spec: dict[str, Any]) -> str | None:
    """Return a problem description, or None when the value satisfies the spec.

    Enumerated and list properties come back as lists (``['NEW']``): each item is checked.
    """
    if is_empty(value):
        return "missing"
    items = [v for v in value if not is_empty(v)] if isinstance(value, (list, tuple)) else [value]
    for item in items:
        if "allowed" in spec and item not in spec["allowed"] and str(item) not in map(str, spec["allowed"]):
            return f"value {item!r} not in allowed list"
        if "pattern" in spec and not re.fullmatch(spec["pattern"], str(item)):
            return f"value {item!r} does not match {spec['pattern']}"
    return None


def evaluate(model_path: Path, requirements: dict[str, Any]) -> dict[str, Any]:
    model = ifcopenshell.open(str(model_path))
    name = model_path.name
    classes = []
    gaps = []
    total_checks = total_pass = 0

    for req in requirements.get("requirements", []):
        cls = req["ifc_class"]
        try:
            elements = model.by_type(cls)
        except RuntimeError:
            elements = []  # class not in this schema
        attrs = req.get("attributes", [])
        props = req.get("properties", [])
        per_field = {a: 0 for a in attrs}
        per_field.update({f"{p['pset']}.{p['name']}": 0 for p in props})
        n_checks = n_pass = 0

        for e in elements:
            problems = []
            for attr in attrs:
                problem = check_value(getattr(e, attr, None), {})
                n_checks += 1
                if problem:
                    problems.append(f"{attr}: {problem}")
                else:
                    n_pass += 1
                    per_field[attr] += 1
            for p in props:
                key = f"{p['pset']}.{p['name']}"
                value = uel.get_pset(e, p["pset"], p["name"])
                problem = check_value(value, p)
                n_checks += 1
                if problem:
                    problems.append(f"{key}: {problem}")
                else:
                    n_pass += 1
                    per_field[key] += 1
            if problems:
                gaps.append(
                    {
                        "element": {
                            "guid": e.GlobalId,
                            "ifc_class": e.is_a(),
                            "name": e.Name,
                            "model": name,
                            "step_id": e.id(),
                        },
                        "requirement": cls,
                        "problems": problems,
                    }
                )

        total_checks += n_checks
        total_pass += n_pass
        classes.append(
            {
                "ifc_class": cls,
                "elements": len(elements),
                "checks": n_checks,
                "passed": n_pass,
                "percent": round(100 * n_pass / n_checks, 1) if n_checks else None,
                "fields": {
                    k: round(100 * v / len(elements), 1) if elements else None for k, v in per_field.items()
                },
            }
        )

    return {
        "model": name,
        "requirements": requirements.get("name"),
        "overall_percent": round(100 * total_pass / total_checks, 1) if total_checks else None,
        "checks": total_checks,
        "passed": total_pass,
        "classes": classes,
        "gaps": gaps,
    }


def to_issues(result: dict[str, Any], severity: str) -> dict[str, Any]:
    issues = [
        {
            "id": f"PC-{i:04d}",
            "title": f"{g['element']['ifc_class']} '{g['element']['name']}' is missing information",
            "description": "; ".join(g["problems"]),
            "category": "data",
            "severity": severity,
            "status": "open",
            "location": None,
            "elements": [g["element"]],
            "labels": ["completeness", g["requirement"]],
            "assigned_to": None,
            "data": {"problems": g["problems"], "requirements": result["requirements"]},
        }
        for i, g in enumerate(result["gaps"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [result["model"]],
        "issues": issues,
    }


def to_table(result: dict[str, Any], gap_limit: int = 20) -> str:
    lines = [
        f"Model: {result['model']}   Requirements: {result['requirements']}",
        f"Overall completeness: {result['overall_percent']}%  ({result['passed']}/{result['checks']} checks)",
        "",
        f"{'Class':<24} {'Elements':>8} {'Checks':>7} {'Passed':>7} {'%':>6}",
        "-" * 56,
    ]
    for c in result["classes"]:
        pct = "-" if c["percent"] is None else f"{c['percent']:.1f}"
        lines.append(f"{c['ifc_class']:<24} {c['elements']:>8} {c['checks']:>7} {c['passed']:>7} {pct:>6}")
        for field, value in c["fields"].items():
            if value is not None and value < 100:
                lines.append(f"    {field}: {value:.1f}% filled")
    if result["gaps"]:
        lines += ["", "Gaps:"]
        for g in result["gaps"][:gap_limit]:
            e = g["element"]
            lines.append(f"  {e['ifc_class']} '{e['name']}' {e['guid']}: {'; '.join(g['problems'])}")
        if len(result["gaps"]) > gap_limit:
            lines.append(f"  ... and {len(result['gaps']) - gap_limit} more")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("model", type=Path, help="IFC file to check")
    parser.add_argument("--requirements", type=Path, required=True, help="requirements JSON")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    parser.add_argument("-o", "--output", type=Path, help="write the result to this file")
    parser.add_argument("--severity", default="major", choices=["critical", "major", "minor", "info"])
    parser.add_argument(
        "--min-percent", type=float, help="exit 0 when overall completeness reaches this threshold"
    )
    args = parser.parse_args(argv)

    for path in (args.model, args.requirements):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        requirements = json.loads(args.requirements.read_text(encoding="utf-8"))
        result = evaluate(args.model, requirements)
    except (KeyError, json.JSONDecodeError, re.error) as exc:
        print(f"error: invalid requirements file: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.format == "table":
        text = to_table(result)
    elif args.format == "json":
        text = json.dumps(result, indent=2, ensure_ascii=False)
    else:
        text = json.dumps(to_issues(result, args.severity), indent=2, ensure_ascii=False)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {args.output}", file=sys.stderr)
    else:
        print(text)

    if args.min_percent is not None:
        return 0 if (result["overall_percent"] or 0) >= args.min_percent else 1
    return 1 if result["gaps"] else 0


if __name__ == "__main__":
    sys.exit(main())
