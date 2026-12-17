# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9", "ifctester>=0.8.4,<0.9"]
# ///
"""Build a buildingSMART IDS 1.0 file from a compact JSON specification.

Writing IDS XML by hand is error prone. Describe the requirements in JSON (see
``assets/ids-spec.json``) and let this script produce a schema-valid ``.ids``.

Examples::

    uv run scripts/ids_from_spec.py assets/ids-spec.json -o requirements.ids
    uv run scripts/ids_from_spec.py requirements.ids --check      # XSD check of an existing IDS
    uv run scripts/ids_from_spec.py requirements.ids --lint       # meaning check (JSON spec or .ids)
    uv run scripts/ids_from_spec.py spec.json --lint --format json > lint-issues.json

XSD validity only means the XML is well formed IDS. ``--lint`` checks the meaning against
the IFC schema and the buildingSMART property set templates shipped with IfcOpenShell, for
every ``ifc_version`` of a specification:

* errors: unknown entity or partOf entity, attribute the applicable entity does not have,
  ``Pset_``/``Qto_`` name that is not a standard set (the prefixes are reserved), property not
  in that standard set (with a did-you-mean), ``datatype`` different from the standard one,
  unknown datatype, regex that does not compile;
* warnings: property facet without ``datatype``, PredefinedType not in the entity's enum
  (allowed for USERDEFINED values), ``^``/``$`` or lookarounds in a pattern, applicability
  without an entity facet.

Building runs the lint too and refuses to write the file on lint errors (``--no-lint`` skips
it). The lint does not check custom property sets, classification systems or materials, and
it cannot tell whether the requirement is the right one for the project.

Value syntax (for attribute, property, classification, material, predefined type):

* ``"REI 60"``                          exact value
* ``{"pattern": "REI \\\\d+"}``           XML Schema regular expression
* ``{"enumeration": ["A", "B"]}``       one of a list
* ``{"min": 0.5, "max": 2.0}``          inclusive numeric range (``min_exclusive``/``max_exclusive`` too)
* ``{"length": 3}`` / ``{"min_length": 1, "max_length": 20}``
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from ifctester import ids

IFC_VERSIONS = ("IFC2X3", "IFC4", "IFC4X3_ADD2")  # the IDS 1.0 XSD enumeration

NUMERIC_BASES = {
    "IFCREAL",
    "IFCLENGTHMEASURE",
    "IFCAREAMEASURE",
    "IFCVOLUMEMEASURE",
    "IFCPOSITIVELENGTHMEASURE",
    "IFCRATIOMEASURE",
    "IFCNORMALISEDRATIOMEASURE",
    "IFCTHERMALTRANSMITTANCEMEASURE",
}
# Measures whose values are not a single number.
NON_NUMERIC_MEASURES = {"IFCDESCRIPTIVEMEASURE", "IFCCOMPOUNDPLANEANGLEMEASURE", "IFCCOUNTMEASURE"}


def is_numeric(data_type: str | None) -> bool:
    """IfcReal and every single-number *Measure type (power, mass, angle, flow ...) is a double."""
    upper = (data_type or "").upper()
    return upper in NUMERIC_BASES or (upper.endswith("MEASURE") and upper not in NON_NUMERIC_MEASURES)


def boolean_value(value):
    """IDS booleans are the uppercase strings TRUE / FALSE; lower case fails conformant checkers."""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().upper()
    if isinstance(value, dict) and "enumeration" in value:
        return {**value, "enumeration": [boolean_value(v) for v in value["enumeration"]]}
    return value


def restriction(value, data_type: str | None = None):
    """Convert the compact JSON value syntax into an ifctester value."""
    if value is None or not isinstance(value, dict):
        return value
    base = "string"
    if is_numeric(data_type):
        base = "double"
    elif data_type and data_type.upper() in ("IFCINTEGER", "IFCCOUNTMEASURE"):
        base = "integer"
    options: dict = {}
    if "pattern" in value:
        options["pattern"] = value["pattern"]
    if "enumeration" in value:
        options["enumeration"] = [str(v) for v in value["enumeration"]]
    mapping = {
        "min": "minInclusive",
        "max": "maxInclusive",
        "min_exclusive": "minExclusive",
        "max_exclusive": "maxExclusive",
        "length": "length",
        "min_length": "minLength",
        "max_length": "maxLength",
    }
    for key, facet in mapping.items():
        if key in value:
            options[facet] = value[key]
    if any(k in value for k in ("min", "max", "min_exclusive", "max_exclusive")) and base == "string":
        base = "double"
    if not options:
        raise ValueError(f"unsupported value restriction: {value}")
    return ids.Restriction(options=options, base=base)


def facet(item: dict, *, applicability: bool):
    card = {} if applicability else {"cardinality": item.get("cardinality", "required")}
    instructions = item.get("instructions")
    if "entity" in item:
        return ids.Entity(
            name=item["entity"].upper(),
            predefinedType=restriction(item.get("predefined_type")),
            instructions=instructions,
        )
    if "attribute" in item:
        return ids.Attribute(
            name=item["attribute"], value=restriction(item.get("value")), instructions=instructions, **card
        )
    if "property" in item:
        pset, _, name = item["property"].partition(".")
        if not name:
            raise ValueError(f"property must be 'Pset.Name', got {item['property']!r}")
        data_type = item.get("datatype")
        value = item.get("value")
        if (data_type or "").upper() == "IFCBOOLEAN":
            value = boolean_value(value)
        return ids.Property(
            propertySet=pset,
            baseName=name,
            value=restriction(value, data_type),
            dataType=data_type.upper() if data_type else None,
            instructions=instructions,
            **card,
        )
    if "classification" in item:
        return ids.Classification(
            system=restriction(item["classification"]),
            value=restriction(item.get("value")),
            instructions=instructions,
            **card,
        )
    if "material" in item:
        value = item["material"]
        return ids.Material(value=restriction(value) if value else None, instructions=instructions, **card)
    if "part_of" in item:
        return ids.PartOf(
            name=item["part_of"].upper(), relation=item.get("relation"), instructions=instructions, **card
        )
    raise ValueError(f"unknown facet: {item}")


def build(spec: dict) -> ids.Ids:
    document = ids.Ids(
        title=spec.get("title", "Information requirements"),
        version=spec.get("version"),
        description=spec.get("description"),
        author=spec.get("author"),
        date=spec.get("date"),
        purpose=spec.get("purpose"),
        milestone=spec.get("milestone"),
    )
    for index, spec_item in enumerate(spec.get("specifications", []), start=1):
        versions = [str(v).upper() for v in spec_item.get("ifc_version", ["IFC4"])]
        unknown = [v for v in versions if v not in IFC_VERSIONS]
        if unknown:
            raise ValueError(
                f"ifc_version {', '.join(unknown)} in specification {index}: must be one of "
                + ", ".join(IFC_VERSIONS)
            )
        specification = ids.Specification(
            name=spec_item.get("name", f"Specification {index}"),
            ifcVersion=versions,
            identifier=spec_item.get("identifier"),
            description=spec_item.get("description"),
            instructions=spec_item.get("instructions"),
        )
        # "optional" (default): applicable elements may be absent; "required": at least one
        # must exist; "prohibited": applicable elements must not exist.
        occurs = spec_item.get("occurs", "optional")
        specification.minOccurs, specification.maxOccurs = {
            "required": (1, "unbounded"),
            "optional": (0, "unbounded"),
            "prohibited": (0, 0),
        }[occurs]
        specification.applicability = [facet(f, applicability=True) for f in spec_item["applicability"]]
        specification.requirements = [
            facet(f, applicability=False) for f in spec_item.get("requirements", [])
        ]
        document.specifications.append(specification)
    return document


# --------------------------------------------------------------------------- lint
QUANTITY_DATATYPES = {
    "Q_LENGTH": "IFCLENGTHMEASURE",
    "Q_AREA": "IFCAREAMEASURE",
    "Q_VOLUME": "IFCVOLUMEMEASURE",
    "Q_COUNT": "IFCCOUNTMEASURE",
    "Q_WEIGHT": "IFCMASSMEASURE",
    "Q_TIME": "IFCTIMEMEASURE",
}


def _simple(value) -> str | None:
    """The plain string of a facet value, or None for restrictions and empty values."""
    return value if isinstance(value, str) and value else None


def _patterns(value) -> list[str]:
    if isinstance(value, ids.Restriction):
        pattern = value.options.get("pattern")
        return [pattern] if isinstance(pattern, str) else list(pattern or [])
    return []


class Linter:
    def __init__(self) -> None:
        self.findings: list[dict] = []
        self._templates: dict = {}

    def add(self, level: str, rule: str, spec: str, message: str) -> None:
        if not any(
            f["rule"] == rule and f["spec"] == spec and f["message"] == message for f in self.findings
        ):
            self.findings.append({"level": level, "rule": rule, "spec": spec, "message": message})

    def template(self, version: str):
        if version not in self._templates:
            import ifcopenshell.util.pset

            self._templates[version] = ifcopenshell.util.pset.get_template(version)
        return self._templates[version]

    @staticmethod
    def declaration(version: str, name: str):
        import ifcopenshell.ifcopenshell_wrapper as wrapper

        try:
            return wrapper.schema_by_name(version).declaration_by_name(name)
        except Exception:  # RuntimeError for unknown names
            return None

    def entity(self, version: str, name: str):
        decl = self.declaration(version, name)
        return decl if decl is not None and type(decl).__name__ == "entity" else None

    def lint(self, document: ids.Ids) -> list[dict]:
        for spec in document.specifications:
            versions = [v for v in (spec.ifcVersion or []) if v in IFC_VERSIONS]
            entities = [f for f in spec.applicability if isinstance(f, ids.Entity)]
            if not entities:
                self.add(
                    "warning",
                    "no-entity-applicability",
                    spec.name,
                    "applicability has no entity facet: it applies to every element of the model",
                )
            for version in versions:
                applicable = []
                for f in entities:
                    name = _simple(f.name)
                    if name:
                        decl = self.entity(version, name)
                        if decl is None:
                            self.add(
                                "error", "unknown-entity", spec.name, f"{name} is not an entity in {version}"
                            )
                        else:
                            applicable.append(decl)
                            self.predefined(version, spec.name, decl, f.predefinedType)
                for f in [*spec.applicability, *spec.requirements]:
                    self.facet(version, spec.name, f, applicable, f in spec.requirements)
        return self.findings

    def predefined(self, version, spec, decl, value) -> None:
        value = _simple(value)
        if not value:
            return
        attribute = next((a for a in decl.all_attributes() if a.name() == "PredefinedType"), None)
        if attribute is None:
            self.add("error", "no-predefined-type", spec, f"{decl.name()} has no PredefinedType in {version}")
            return
        enum = attribute.type_of_attribute().declared_type()
        items = {i.upper() for i in enum.enumeration_items()}
        if value.upper() not in items:
            self.add(
                "warning",
                "unknown-predefined-type",
                spec,
                f"{value} is not in {enum.name()} ({version}); fine only as a USERDEFINED ObjectType",
            )

    def facet(self, version, spec, f, applicable, is_requirement) -> None:
        for pattern in _patterns(getattr(f, "value", None)) + _patterns(getattr(f, "name", None)):
            try:
                re.compile(pattern)
            except re.error as exc:
                self.add("error", "invalid-pattern", spec, f"pattern {pattern!r} does not compile: {exc}")
            if pattern.startswith("^") or pattern.endswith("$") or "(?" in pattern:
                self.add(
                    "warning",
                    "pattern-syntax",
                    spec,
                    f"pattern {pattern!r}: XSD regex is anchored and has no ^, $ or lookarounds",
                )
        if isinstance(f, ids.Attribute):
            name = _simple(f.name)
            if (
                name
                and applicable
                and not any(name in {a.name() for a in decl.all_attributes()} for decl in applicable)
            ):
                classes = ", ".join(d.name() for d in applicable)
                self.add(
                    "error", "unknown-attribute", spec, f"{classes} has no attribute {name} in {version}"
                )
        elif isinstance(f, ids.PartOf):
            name = _simple(f.name)
            if name and self.entity(version, name) is None:
                self.add("error", "unknown-entity", spec, f"partOf {name} is not an entity in {version}")
        elif isinstance(f, ids.Property):
            self.property(version, spec, f, is_requirement)

    def property(self, version, spec, f, is_requirement) -> None:
        pset, name = _simple(f.propertySet), _simple(f.baseName)
        datatype = (f.dataType or "").upper() or None
        label = f"{pset or '(pattern)'}.{name or '(pattern)'}"
        if datatype is None and (is_requirement or f.value is not None):
            self.add(
                "warning",
                "missing-datatype",
                spec,
                f"{label} has no datatype: checkers then compare values as text",
            )
        if datatype and self.declaration(version, datatype) is None:
            self.add("error", "unknown-datatype", spec, f"{label}: {f.dataType} is not a type in {version}")
        if not pset or not pset.startswith(("Pset_", "Qto_")):
            return  # custom sets cannot be checked here
        template = self.template(version).get_by_name(pset)
        if template is None and version == "IFC2X3" and pset.startswith("Qto_"):
            self.add(
                "warning",
                "ifc2x3-qto",
                spec,
                f"{pset}: IFC2X3 has no standard Qto_ sets (exporters write BaseQuantities); "
                "the check may find nothing in IFC2X3 models",
            )
            return
        if template is None:
            self.add(
                "error",
                "reserved-pset",
                spec,
                f"{pset} is not a standard set in {version}; Pset_/Qto_ are reserved for buildingSMART "
                "(use a project prefix or CPset_)",
            )
            return
        if not name:
            return
        props = {p.Name: p for p in template.HasPropertyTemplates or ()}
        if name not in props:
            close = difflib.get_close_matches(name, list(props), n=1)
            hint = f"; did you mean {close[0]}?" if close else ""
            self.add("error", "unknown-property", spec, f"{name} is not in {pset} ({version}){hint}")
            return
        prop = props[name]
        expected = QUANTITY_DATATYPES.get(getattr(prop, "TemplateType", None) or "")
        if expected is None:
            expected = (getattr(prop, "PrimaryMeasureType", None) or "").upper() or None
        if datatype and expected and datatype != expected:
            self.add(
                "error",
                "datatype-mismatch",
                spec,
                f"{pset}.{name} is {expected} in {version}, not {datatype}: every element would fail",
            )


def lint_issues(findings: list[dict], source: str) -> dict:
    issues = []
    for n, f in enumerate(findings, start=1):
        key = hashlib.sha1(f"ids-lint:{f['rule']}:{f['spec']}:{f['message']}".encode()).hexdigest()[:12]
        issues.append(
            {
                "id": f"IDS-{n:04d}",
                "title": f"{f['spec']}: {f['rule']}",
                "description": f["message"],
                "category": "data",
                "severity": "major" if f["level"] == "error" else "minor",
                "status": "open",
                "elements": [],
                "labels": ["IDS"],
                "data": {"key": key, "rule": f["rule"], "level": f["level"], "specification": f["spec"]},
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "data/ids-authoring",
        "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "models": [source],
        "issues": issues,
    }


def lint_text(findings: list[dict]) -> str:
    lines = [f"{f['level'].upper():<8} {f['rule']:<24} [{f['spec']}] {f['message']}" for f in findings]
    errors = sum(f["level"] == "error" for f in findings)
    lines.append(f"{errors} error(s), {len(findings) - errors} warning(s)")
    return "\n".join(lines)


def short(exc: Exception) -> str:
    """First line of an exception: xmlschema errors are dozens of lines long."""
    text = str(exc).strip()
    return text.splitlines()[0] if text else type(exc).__name__


def read_text(path: Path) -> str:
    """UTF-8 (with or without BOM), UTF-16 with BOM, else cp1252."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def load_document(path: Path) -> ids.Ids:
    if path.suffix.lower() == ".ids" or path.suffix.lower() == ".xml":
        return ids.open(str(path), validate=True)
    return build(json.loads(read_text(path)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Exit codes: 0 written / valid / no lint errors, 1 invalid IDS or lint errors, "
        "2 bad input (missing file, bad JSON, unknown ifc_version).",
    )
    parser.add_argument("input", type=Path, help="JSON spec, or an .ids file with --check or --lint")
    parser.add_argument("-o", "--output", type=Path, help="output .ids path")
    parser.add_argument("--check", action="store_true", help="only validate an existing .ids against the XSD")
    parser.add_argument("--lint", action="store_true", help="check entities, Psets, properties and datatypes")
    parser.add_argument("--no-lint", action="store_true", help="build without the lint (not recommended)")
    parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="--lint output: text or bim-skills/issues@1 JSON",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.input.is_file():
        print(f"error: {args.input} not found", file=sys.stderr)
        return 2
    if args.check:
        try:
            document = ids.open(str(args.input), validate=True)
        except Exception as exc:
            print(f"invalid IDS: {short(exc)}", file=sys.stderr)
            return 1  # same exit code as ids_validate.py --check-ids in ids-validation
        print(f"valid IDS: {len(document.specifications)} specification(s)")
        return 0
    if args.lint:
        try:
            document = load_document(args.input)
        except (json.JSONDecodeError, ValueError, KeyError) as exc:
            print(f"error: {short(exc)}", file=sys.stderr)
            return 2
        except Exception as exc:  # XSD errors from ids.open
            print(f"invalid IDS: {short(exc)}", file=sys.stderr)
            return 1
        findings = Linter().lint(document)
        if args.format == "json":
            print(json.dumps(lint_issues(findings, args.input.name), indent=2))
        else:
            print(lint_text(findings))
        return 1 if any(f["level"] == "error" for f in findings) else 0
    if not args.output:
        print("error: --output is required when building", file=sys.stderr)
        return 2
    try:
        document = build(json.loads(read_text(args.input)))
    except Exception as exc:
        print(f"error: {short(exc)}", file=sys.stderr)
        return 2
    findings = [] if args.no_lint else Linter().lint(document)
    errors = [f for f in findings if f["level"] == "error"]
    if findings:
        print(lint_text(findings), file=sys.stderr)
    if errors:
        print(
            f"error: lint found {len(errors)} error(s); {args.output} not written (--no-lint to force)",
            file=sys.stderr,
        )
        return 1
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        document.to_xml(str(args.output))
        ids.open(str(args.output), validate=True)  # round-trip through the official XSD
    except Exception as exc:
        print(f"error: {short(exc)}", file=sys.stderr)
        return 2
    lint_note = "lint skipped" if args.no_lint else f"lint: 0 errors, {len(findings)} warning(s)"
    print(
        f"wrote {args.output}: {len(document.specifications)} specification(s), XSD-valid, {lint_note}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
