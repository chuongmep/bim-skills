# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4"]
# ///
"""List or apply classification references (Uniclass, OmniClass, ...) in an IFC model.

``list``  reports every element with the classification references it carries
          (directly or inherited from its type).
``apply`` reads a mapping CSV and writes ``IfcClassificationReference`` objects to a
          new file. Mapping columns: ``ifc_class, name_pattern, code, title, system``.
          ``name_pattern`` is a case-insensitive regular expression matched against the
          element Name (blank = any name). The first matching row wins, so put specific
          rows above generic ones.

Examples::

    uv run scripts/classify_ifc.py list model.ifc --format csv > classification.csv
    uv run scripts/classify_ifc.py list model.ifc --unclassified
    uv run scripts/classify_ifc.py apply model.ifc --mapping templates/example-mapping.csv \\
        --output model-classified.ifc

Exit codes: 0 success (``list``: every element classified), 1 ``list`` found unclassified
elements, 2 usage or input error.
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

import ifcopenshell
import ifcopenshell.api.classification
import ifcopenshell.util.classification


class InputError(ValueError):
    """Raised for unusable input files."""


def classified_elements(model: ifcopenshell.file) -> list[ifcopenshell.entity_instance]:
    """Physical and spatial elements that normally carry a classification."""
    elements = list(model.by_type("IfcElement"))
    for spatial in ("IfcSpace", "IfcSpatialZone"):
        try:
            elements.extend(model.by_type(spatial))
        except RuntimeError:  # class not in this schema (e.g. IfcSpatialZone in IFC2X3)
            pass
    return [e for e in elements if not e.is_a("IfcFeatureElement")]


def reference_info(reference: ifcopenshell.entity_instance) -> dict[str, str]:
    system = ifcopenshell.util.classification.get_classification(reference)
    code = getattr(reference, "Identification", None) or getattr(reference, "ItemReference", None) or ""
    return {"system": getattr(system, "Name", "") or "", "code": code, "title": reference.Name or ""}


def list_rows(model: ifcopenshell.file) -> list[dict[str, Any]]:
    rows = []
    for element in classified_elements(model):
        refs = [reference_info(r) for r in ifcopenshell.util.classification.get_references(element)]
        rows.append(
            {
                "guid": element.GlobalId,
                "ifc_class": element.is_a(),
                "name": element.Name or "",
                "references": sorted(refs, key=lambda r: (r["system"], r["code"])),
            }
        )
    return rows


def render_list(rows: list[dict[str, Any]], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(rows, indent=2)
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["guid", "ifc_class", "name", "system", "code", "title"])
        for row in rows:
            for ref in row["references"] or [{"system": "", "code": "", "title": ""}]:
                writer.writerow(
                    [row["guid"], row["ifc_class"], row["name"], ref["system"], ref["code"], ref["title"]]
                )
        return buffer.getvalue()
    lines = []
    for row in rows:
        refs = ", ".join(f"{r['system']}:{r['code']}" for r in row["references"]) or "-- unclassified --"
        lines.append(f"{row['ifc_class']:<22} {row['name'][:32]:<32} {refs}")
    done = sum(1 for r in rows if r["references"])
    lines.append(f"\n{done}/{len(rows)} elements classified")
    return "\n".join(lines)


def read_mapping(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        needed = {"ifc_class", "code", "system"}
        missing = needed - set(reader.fieldnames or [])
        if missing:
            raise InputError(f"mapping is missing columns: {', '.join(sorted(missing))}")
        mapping = []
        for row in reader:
            if not (row.get("ifc_class") and row.get("code")):
                continue
            pattern = (row.get("name_pattern") or "").strip()
            mapping.append(
                {
                    "ifc_class": row["ifc_class"].strip(),
                    "regex": re.compile(pattern, re.IGNORECASE) if pattern else None,
                    "code": row["code"].strip(),
                    "title": (row.get("title") or "").strip(),
                    "system": (row.get("system") or "").strip() or "Uniclass 2015",
                }
            )
    if not mapping:
        raise InputError("mapping has no usable rows")
    return mapping


def match(element: ifcopenshell.entity_instance, mapping: list[dict[str, Any]]) -> dict[str, Any] | None:
    for rule in mapping:
        if element.is_a(rule["ifc_class"]) and (
            rule["regex"] is None or rule["regex"].search(element.Name or "")
        ):
            return rule
    return None


def apply_mapping(
    model: ifcopenshell.file, mapping: list[dict[str, Any]], overwrite: bool = False
) -> dict[str, int]:
    """Add classification references in place on ``model``; return counters."""
    systems: dict[str, ifcopenshell.entity_instance] = {
        c.Name: c for c in model.by_type("IfcClassification") if c.Name
    }
    references: dict[tuple[str, str], ifcopenshell.entity_instance] = {}
    stats = {"classified": 0, "skipped_existing": 0, "unmatched": 0}

    for element in classified_elements(model):
        rule = match(element, mapping)
        if rule is None:
            stats["unmatched"] += 1
            continue
        existing = [
            reference_info(r)
            for r in ifcopenshell.util.classification.get_references(element, should_inherit=False)
        ]
        if any(r["system"] == rule["system"] for r in existing) and not overwrite:
            stats["skipped_existing"] += 1
            continue
        system = systems.get(rule["system"])
        if system is None:
            system = ifcopenshell.api.classification.add_classification(model, classification=rule["system"])
            systems[rule["system"]] = system
        key = (rule["system"], rule["code"])
        if key in references:
            ifcopenshell.api.classification.add_reference(
                model, products=[element], reference=references[key]
            )
        else:
            references[key] = ifcopenshell.api.classification.add_reference(
                model,
                products=[element],
                identification=rule["code"],
                name=rule["title"] or None,
                classification=system,
            )
        stats["classified"] += 1
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    lst = sub.add_parser("list", help="report classification references per element")
    lst.add_argument("model", type=Path)
    lst.add_argument("--format", choices=["table", "json", "csv"], default="table")
    lst.add_argument("--unclassified", action="store_true", help="only show elements without a reference")
    app = sub.add_parser("apply", help="apply a mapping CSV and write a new IFC file")
    app.add_argument("model", type=Path)
    app.add_argument("--mapping", type=Path, required=True)
    app.add_argument("--output", type=Path, help="output IFC (required unless --in-place)")
    app.add_argument("--in-place", action="store_true", help="overwrite the input model")
    app.add_argument(
        "--overwrite", action="store_true", help="also classify elements that already have a code"
    )
    args = parser.parse_args(argv)

    try:
        if not args.model.is_file():
            raise InputError(f"model not found: {args.model}")
        model = ifcopenshell.open(str(args.model))
        if args.command == "list":
            rows = list_rows(model)
            if args.unclassified:
                rows = [r for r in rows if not r["references"]]
            print(render_list(rows, args.format))
            return 1 if any(not r["references"] for r in rows) else 0

        if not args.output and not args.in_place:
            raise InputError("give --output (or --in-place to overwrite the input)")
        mapping = read_mapping(args.mapping)
        stats = apply_mapping(model, mapping, overwrite=args.overwrite)
        target = args.model if args.in_place else args.output
        model.write(str(target))
        print(
            f"Wrote {target}: {stats['classified']} classified, "
            f"{stats['skipped_existing']} already classified, {stats['unmatched']} without a matching rule"
        )
        return 0
    except (InputError, OSError, re.error, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
