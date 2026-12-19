# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Measure how complete the information in an IFC model is against a requirements file.

Requirements file (JSON, see assets/requirements.json)::

    {
      "name": "LOIN - Stage 4 Technical design",
      "requirements": [
        {
          "ifc_class": "IfcWall",
          "attributes": ["Name"],
          "properties": [
            {"pset": "Pset_WallCommon", "name": "IsExternal"},
            {"pset": "Pset_WallCommon", "name": "FireRating", "allowed": ["REI 60", "REI 90", "REI 120"]},
            {"pset": "Qto_WallBaseQuantities", "name": "NetVolume", "min": 0.01},
            {"pset": "Pset_Custom", "name": "Code", "pattern": "^[A-Z]{2}\\\\d{3}$"}
          ]
        }
      ]
    }

Properties are read with type inheritance: a value on the element's type counts. Give a
property ``"level": "occurrence"`` to count only values on the element itself, or
``"level": "type"`` to count only values on its type.

``"classification": {"system": "Uniclass", "pattern": "^Pr_"}`` on a requirement checks
that each element has a classification reference (IfcRelAssociatesClassification, on the
element or its type) from a system whose name contains ``system`` (case-insensitive;
omit for any system), whose code matches ``pattern`` (optional). Its field is
``classification[<system>]``.
A value is missing when the property set or property is absent, or the value is
empty/None. ``allowed`` and ``pattern`` additionally check the value; ``min``/``max``
check numbers. Quantities (IfcQuantityLength/Area/Volume/Weight) are converted to SI
(m, m2, m3, kg) with the file's own unit for that kind before the range check; property
values are compared as stored.

A class name that exists in no IFC schema (a typo such as ``IfcWal``) and an unknown key in
the requirements file are input errors (exit 2). A class from another
schema, or with no elements, is reported on stderr. When nothing at all was checked the run
fails: a QA gate must not pass on zero checks. ``--min-percent`` compares the unrounded value.

Usage::

    uv run scripts/check_completeness.py model.ifc --requirements assets/requirements.json
    uv run scripts/check_completeness.py model.ifc --requirements req.json --format issues -o gaps.json
    uv run scripts/check_completeness.py model.ifc --requirements req.json --min-percent 95

Exit codes: 0 every requirement met (or overall % >= --min-percent), 1 gaps found or nothing
checked, 2 usage error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.ifcopenshell_wrapper as wrapper
import ifcopenshell.util.element as uel
import ifcopenshell.util.unit as uu

LEVELS = ("any", "occurrence", "type")

SOURCE = "coordination/parameter-completeness"
SCHEMAS = ("IFC2X3", "IFC4", "IFC4X3")
QUANTITY_UNITS = {
    "IfcQuantityLength": "LENGTHUNIT",
    "IfcQuantityArea": "AREAUNIT",
    "IfcQuantityVolume": "VOLUMEUNIT",
    "IfcQuantityWeight": "MASSUNIT",
}


class RequirementsError(ValueError):
    """Bad requirements file: exit 2."""


def finding_key(*parts: Any) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def read_text(path: Path) -> str:
    """UTF-8 (with or without BOM), UTF-16 with BOM, else cp1252; NFC-normalised."""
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
                raise RequirementsError(f"{path}: cannot decode as UTF-8, UTF-16 or cp1252") from exc
    return unicodedata.normalize("NFC", text)


def check_keys(obj: Any, known: set[str], where: str) -> None:
    """An unknown key is a typo that would silently drop a rule; ``_`` and note keys are free."""
    if not isinstance(obj, dict):
        raise RequirementsError(f"{where} must be an object")
    extra = [
        k for k in obj if k not in known | {"description", "comment", "note"} and k[:1] not in ("_", "$")
    ]
    if extra:
        raise RequirementsError(f"{where}: unknown key(s) {', '.join(map(repr, extra))} (typo?)")


def percent(passed: int, total: int) -> float | None:
    """One decimal, but 100.0 only when nothing is missing (2499 of 2500 is 99.9)."""
    if not total:
        return None
    value = round(100 * passed / total, 1)
    return 99.9 if value == 100 and passed < total else value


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


def unit_to_si(unit) -> float:
    """SI factor (m, m2, m3, kg) of one IFC named unit.

    ifcopenshell.util.unit.calculate_unit_scale applies an SI prefix once and measures mass
    from grams. Here the prefix applies to the metre before the exponent (MILLI SQUARE_METRE
    is mm2, 1e-6 m2) and mass is in kilograms.
    """

    scale = 1.0
    while unit is not None and unit.is_a("IfcConversionBasedUnit"):
        factor = unit.ConversionFactor
        scale *= factor.ValueComponent.wrappedValue
        unit = factor.UnitComponent
    if unit is not None and unit.is_a("IfcSIUnit"):
        power = {"SQUARE_METRE": 2, "CUBIC_METRE": 3}.get(unit.Name, 1)
        scale *= uu.get_prefix_multiplier(unit.Prefix) ** power
        if unit.Name == "GRAM":
            scale /= 1000.0
    return scale


def project_unit_scale(model, unit_type: str) -> float:
    """SI factor of the project's unit of one type (1.0 when the type is not assigned)."""

    unit = uu.get_project_unit(model, unit_type)
    return unit_to_si(unit) if unit is not None else 1.0


def si_factors(model) -> dict[str, float]:
    return {u: project_unit_scale(model, u) for u in QUANTITY_UNITS.values()}


def quantity_factor(element, qset: str, name: str, factors: dict[str, float]) -> float:
    """SI factor of a quantity (instance first, then type); 1.0 for properties."""
    for owner in (element, uel.get_type(element)):
        if owner is None:
            continue
        found = uel.get_psets(owner, qtos_only=True, should_inherit=False).get(qset)
        if not found or "id" not in found:
            continue
        for q in element.file.by_id(found["id"]).Quantities or []:
            if q.Name == name:
                unit_type = QUANTITY_UNITS.get(q.is_a())
                if getattr(q, "Unit", None) is not None:
                    return unit_to_si(q.Unit)
                return factors[unit_type] if unit_type else 1.0
    return 1.0


def is_empty(value: Any) -> bool:
    if isinstance(value, (list, tuple)):  # enumerated / list values
        return all(is_empty(v) for v in value)
    return value is None or (isinstance(value, str) and not value.strip())


def check_value(value: Any, spec: dict[str, Any], factor: float = 1.0) -> str | None:
    """Return a problem description, or None when the value satisfies the spec.

    Enumerated and list properties come back as lists (``['NEW']``): each item is checked.
    ``factor`` converts a numeric value to SI before the ``min``/``max`` check.
    """
    if is_empty(value):
        return "missing"
    items = [v for v in value if not is_empty(v)] if isinstance(value, (list, tuple)) else [value]
    for item in items:
        if "min" in spec or "max" in spec:
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                return f"value {item!r} is not a number"
            si = item * factor
            if "min" in spec and si < spec["min"]:
                return f"value {si:g} below min {spec['min']}"
            if "max" in spec and si > spec["max"]:
                return f"value {si:g} above max {spec['max']}"
        if "allowed" in spec and item not in spec["allowed"] and str(item) not in map(str, spec["allowed"]):
            return f"value {item!r} not in allowed list"
        if "pattern" in spec and not re.fullmatch(spec["pattern"], str(item)):
            return f"value {item!r} does not match {spec['pattern']}"
    return None


def classification_codes(element) -> list[tuple[str, str]]:
    """(system name, code) of every classification reference on the element or its type."""
    found = []
    for owner in (element, uel.get_type(element)):
        if owner is None:
            continue
        for rel in getattr(owner, "HasAssociations", None) or []:
            if not rel.is_a("IfcRelAssociatesClassification"):
                continue
            ref = rel.RelatingClassification
            code = getattr(ref, "Identification", None) or getattr(ref, "ItemReference", None) or ""
            source = ref
            while source is not None and source.is_a("IfcClassificationReference"):
                source = getattr(source, "ReferencedSource", None)
            system = getattr(source, "Name", None) or "" if source is not None else ""
            if ref.is_a("IfcClassification"):
                system, code = ref.Name or "", ""
            found.append((str(system), str(code)))
    return found


def check_classification(element, spec: dict[str, Any]) -> str | None:
    """None when a matching reference exists, else the problem."""
    system = str(spec.get("system") or "")
    refs = [(s, c) for s, c in classification_codes(element) if system.lower() in s.lower()]
    if not refs:
        return f"no {system or 'classification'} reference"
    pattern = spec.get("pattern")
    if pattern and not any(re.search(pattern, c) for _, c in refs):
        return f"code {', '.join(c or '(none)' for _, c in refs)} does not match {pattern}"
    return None


def property_value(element, spec: dict[str, Any]):
    level = spec.get("level", "any")
    if level not in LEVELS:
        raise RequirementsError(f"property level {level!r} must be one of {', '.join(LEVELS)}")
    if level == "any":
        return uel.get_pset(element, spec["pset"], spec["name"])
    owner = element if level == "occurrence" else uel.get_type(element)
    if owner is None:
        return None
    pset = uel.get_psets(owner, should_inherit=False).get(spec["pset"]) or {}
    return pset.get(spec["name"])


def evaluate(model_path: Path, requirements: dict[str, Any]) -> dict[str, Any]:
    model = ifcopenshell.open(str(model_path))
    name = model_path.name
    factors = si_factors(model)
    classes = []
    gaps = []
    total_checks = total_pass = 0

    skipped = []
    check_keys(requirements, {"name", "requirements"}, "requirements file")
    for req in requirements.get("requirements", []):
        check_keys(req, {"name", "ifc_class", "attributes", "properties", "classification"}, "requirement")
        for p in req.get("properties", []):
            check_keys(p, {"pset", "name", "level", "allowed", "pattern", "min", "max"}, "property")
        cls = req["ifc_class"]
        schemas = known_in(cls)
        if not schemas:
            raise RequirementsError(f"{cls!r} is not an IFC class (typo?)")
        try:
            elements = model.by_type(cls)
        except RuntimeError:
            elements = []
            skipped.append({"check": cls, "title": "completeness", "reason": f"not in {model.schema}"})
            print(
                f"warning: {cls} does not exist in {model.schema} (only {', '.join(schemas)}); skipped",
                file=sys.stderr,
            )
        else:
            if not elements:
                skipped.append({"check": cls, "title": "completeness", "reason": "no elements in the model"})
                print(f"warning: no {cls} elements in {name}; nothing checked for it", file=sys.stderr)
        attrs = req.get("attributes", [])
        props = req.get("properties", [])
        # Catch attribute typos instead of silently scoring every element 0% for them.
        try:
            declaration = wrapper.schema_by_name(model.schema).declaration_by_name(cls)
            available = {a.name() for a in declaration.all_attributes()}
        except Exception:
            available = None
        if available is not None:
            unknown = [a for a in attrs if a not in available]
            if unknown:
                raise RequirementsError(f"{cls} has no attribute(s) {', '.join(unknown)} (typo?)")
        classification = req.get("classification")
        if classification is not None and not isinstance(classification, dict):
            raise RequirementsError("'classification' must be an object with 'system' and/or 'pattern'")
        class_field = f"classification[{(classification or {}).get('system') or 'any'}]"
        for p in props:
            if p.get("level", "any") not in LEVELS:
                raise RequirementsError(
                    f"property level {p.get('level')!r} must be one of {', '.join(LEVELS)}"
                )
        per_field = {a: 0 for a in attrs}
        prop_fields = []
        for p in props:
            field = base = f"{p['pset']}.{p['name']}"
            n = 1
            while field in per_field:  # one property with two rules, e.g. per level
                n += 1
                field = f"{base} (rule {n})"
            per_field[field] = 0
            prop_fields.append(field)
        if classification is not None:
            per_field[class_field] = 0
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
            for p, key in zip(props, prop_fields, strict=True):
                value = property_value(e, p)
                factor = (
                    quantity_factor(e, p["pset"], p["name"], factors)
                    if ("min" in p or "max" in p) and isinstance(value, (int, float))
                    else 1.0
                )
                problem = check_value(value, p, factor)
                n_checks += 1
                if problem:
                    problems.append(f"{key}: {problem}")
                else:
                    n_pass += 1
                    per_field[key] += 1
            if classification is not None:
                problem = check_classification(e, classification)
                n_checks += 1
                if problem:
                    problems.append(f"{class_field}: {problem}")
                else:
                    n_pass += 1
                    per_field[class_field] += 1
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
                "percent": percent(n_pass, n_checks),
                "fields": {k: percent(v, len(elements)) for k, v in per_field.items()},
            }
        )

    return {
        "model": name,
        "requirements": requirements.get("name"),
        "overall_percent": percent(total_pass, total_checks),
        "checks": total_checks,
        "passed": total_pass,
        "classes": classes,
        "gaps": gaps,
        "skipped": skipped,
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
            "data": {
                "problems": g["problems"],
                "requirements": result["requirements"],
                # requirement class + element: the issue stays the same while its problems change
                "key": finding_key(
                    "completeness", g["requirement"], g["element"]["guid"] or g["element"]["step_id"]
                ),
            },
        }
        for i, g in enumerate(result["gaps"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": SOURCE,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [result["model"]],
        "skipped_checks": result["skipped"],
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
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for path in (args.model, args.requirements):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        requirements = json.loads(read_text(args.requirements))
        result = evaluate(args.model, requirements)
    except (KeyError, TypeError, json.JSONDecodeError, re.error, RequirementsError) as exc:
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

    if result["checks"] == 0:
        print("warning: no element matched any requirement; nothing was checked", file=sys.stderr)
        return 1
    if args.min_percent is not None:
        # The unrounded value: 2499 of 2500 is not 100 %.
        return 0 if 100 * result["passed"] / result["checks"] >= args.min_percent else 1
    return 1 if result["gaps"] else 0


if __name__ == "__main__":
    sys.exit(main())
