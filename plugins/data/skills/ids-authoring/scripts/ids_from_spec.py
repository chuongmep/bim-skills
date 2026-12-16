# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9", "ifctester>=0.8.4,<0.9"]
# ///
"""Build a buildingSMART IDS 1.0 file from a compact JSON specification.

Writing IDS XML by hand is error prone. Describe the requirements in JSON (see
``templates/ids-spec.json``) and let this script produce a schema-valid ``.ids``.

Examples::

    uv run scripts/ids_from_spec.py templates/ids-spec.json -o requirements.ids
    uv run scripts/ids_from_spec.py requirements.ids --check      # validate an existing IDS

Value syntax (for attribute, property, classification, material, predefined type):

* ``"REI 60"``                          exact value
* ``{"pattern": "REI \\\\d+"}``           XML Schema regular expression
* ``{"enumeration": ["A", "B"]}``       one of a list
* ``{"min": 0.5, "max": 2.0}``          inclusive numeric range (``min_exclusive``/``max_exclusive`` too)
* ``{"length": 3}`` / ``{"min_length": 1, "max_length": 20}``
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ifctester import ids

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
        specification = ids.Specification(
            name=spec_item.get("name", f"Specification {index}"),
            ifcVersion=[v.upper() for v in spec_item.get("ifc_version", ["IFC4"])],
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path, help="JSON spec, or an .ids file with --check")
    parser.add_argument("-o", "--output", type=Path, help="output .ids path")
    parser.add_argument("--check", action="store_true", help="only validate an existing .ids against the XSD")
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
            print(f"invalid IDS: {exc}", file=sys.stderr)
            return 1  # same exit code as ids_validate.py --check-ids in ids-validation
        print(f"valid IDS: {len(document.specifications)} specification(s)")
        return 0
    if not args.output:
        print("error: --output is required when building", file=sys.stderr)
        return 2
    try:
        document = build(json.loads(args.input.read_text(encoding="utf-8")))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        document.to_xml(str(args.output))
        ids.open(str(args.output), validate=True)  # round-trip through the official XSD
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {args.output}: {len(document.specifications)} specification(s), XSD-valid", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
