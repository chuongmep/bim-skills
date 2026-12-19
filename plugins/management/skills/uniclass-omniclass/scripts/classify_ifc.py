# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""List or apply classification references (Uniclass, OmniClass, ...) in an IFC model.

``list``  reports every element with the classification references it carries
          (directly or inherited from its type).
``apply`` reads a mapping CSV and writes ``IfcClassificationReference`` objects to a
          new file. Mapping columns: ``ifc_class, name_pattern, code, title, system``
          (optional ``edition`` and ``location``, a bSDD or web URI written to
          ``IfcClassificationReference.Location``). ``name_pattern`` is a case-insensitive
          regular expression (blank = any name). The first matching row wins, so put
          specific rows first. ``--dry-run`` reports the hits per mapping row without
          writing.

Mapping checks: codes of a system whose name contains "Uniclass" must look like a
Uniclass code (``Pr_20_93_52``: table prefix, 1-4 pairs of digits), else exit 2. Warnings
(stderr): IFC classes that do not exist in the model's schema, rows that match nothing,
occurrences that keep their own code, two different Uniclass system names (each becomes its
own IfcClassification), and table prefixes that do not suit the IFC class (SL on a wall, EF/Ss/Pr on a space).

``--target`` decides where the reference goes:

* ``auto`` (default): on the element's type when it has one (all occurrences inherit),
  otherwise on the occurrence. For typed elements ``name_pattern`` is matched against the
  type name.
* ``types``: only on types; untyped elements are reported, not classified.
* ``occurrences``: on each occurrence, matching ``name_pattern`` against the occurrence name.

IFC2X3 output stays schema-valid: ``IfcClassification`` gets ``Source`` and ``Edition``
(from ``--source``/``--edition`` or the mapping, default ``unknown``), it is not linked to
the project, and every new relationship reuses the file's ``IfcOwnerHistory`` (one is
created when the file has none).

Examples::

    uv run scripts/classify_ifc.py list model.ifc --format csv > classification.csv
    uv run scripts/classify_ifc.py list model.ifc --unclassified --system Uniclass
    uv run scripts/classify_ifc.py list model.ifc --format issues > classification-issues.json
    uv run scripts/classify_ifc.py apply model.ifc --mapping m.csv --dry-run
    uv run scripts/classify_ifc.py apply model.ifc --mapping assets/example-mapping.csv \\
        --output model-classified.ifc
    uv run scripts/classify_ifc.py apply model.ifc --mapping m.csv --target occurrences \\
        --edition 2024-07 --output out.ifc

Exit codes: 0 success (``list``: every element classified), 1 ``list`` found unclassified
elements, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.api.classification
import ifcopenshell.api.owner
import ifcopenshell.guid
import ifcopenshell.util.classification
import ifcopenshell.util.element

TARGETS = ("auto", "types", "occurrences")
DEFAULT_SOURCES = {"uniclass": "NBS", "omniclass": "CSI/CSC"}
UNICLASS_TABLES = ("Co", "En", "SL", "EF", "Ss", "Pr", "TE", "PM", "Ac", "FI", "Zz", "Ro", "PC", "Ma", "RK")
UNICLASS_CODE = re.compile(rf"(?:{'|'.join(UNICLASS_TABLES)})_\d{{2}}(?:_\d{{2}}){{0,3}}")
SPATIAL_CLASSES = ("IfcSpace", "IfcSpatialZone", "IfcZone", "IfcSite", "IfcBuilding", "IfcBuildingStorey")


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
    return [e for e in elements if not (e.is_a("IfcFeatureElement") or e.is_a("IfcVirtualElement"))]


def reference_info(reference: ifcopenshell.entity_instance) -> dict[str, str]:
    system = ifcopenshell.util.classification.get_classification(reference)
    code = getattr(reference, "Identification", None) or getattr(reference, "ItemReference", None) or ""
    return {"system": getattr(system, "Name", "") or "", "code": code, "title": reference.Name or ""}


def own_references(obj: ifcopenshell.entity_instance, system: str) -> list[ifcopenshell.entity_instance]:
    """References of ``system`` assigned to ``obj`` itself, not inherited from its type."""
    return [
        r
        for r in ifcopenshell.util.classification.get_references(obj, should_inherit=False)
        if r.is_a("IfcClassificationReference") and reference_info(r)["system"] == system
    ]


def list_rows(model: ifcopenshell.file, system: str | None = None) -> list[dict[str, Any]]:
    """Elements with their references; ``system`` keeps only systems whose name contains it."""
    rows = []
    for element in classified_elements(model):
        refs = [reference_info(r) for r in ifcopenshell.util.classification.get_references(element)]
        if system:
            refs = [r for r in refs if system.lower() in r["system"].lower()]
        rows.append(
            {
                "guid": element.GlobalId,
                "ifc_class": element.is_a(),
                "name": element.Name or "",
                "references": sorted(refs, key=lambda r: (r["system"], r["code"])),
            }
        )
    return rows


def issue_key(kind: str, subject: str) -> str:
    """Stable identity of a finding across runs (conventions section 4)."""
    return hashlib.sha1(f"{kind}|{subject}".encode()).hexdigest()[:12]


def to_issues(rows: list[dict[str, Any]], model_name: str, system: str | None = None) -> str:
    issues = []
    for row in rows:
        if row["references"]:
            continue
        issues.append(
            {
                "id": f"CLS-{len(issues) + 1:04d}",
                "title": f"Unclassified {row['ifc_class']} {row['name']}".rstrip(),
                "description": f"no {system or 'classification'} reference on the element or its type",
                "category": "classification",
                "severity": "minor",
                "status": "open",
                "elements": [
                    {
                        "guid": row["guid"],
                        "ifc_class": row["ifc_class"],
                        "name": row["name"],
                        "model": model_name,
                    }
                ],
                "labels": [],
                "assigned_to": None,
                "data": {
                    "key": issue_key("unclassified", row["guid"] + (f"|{system.lower()}" if system else ""))
                },
            }
        )
    envelope = {
        "schema": "bim-skills/issues@1",
        "source": "management/uniclass-omniclass",
        "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "models": [model_name],
        "issues": issues,
    }
    return json.dumps(envelope, indent=2)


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


def read_text_any(path: Path) -> str:
    """UTF-16 with BOM, UTF-8 with or without BOM, then cp1252; NFC-normalised."""
    data = path.read_bytes()
    encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            return unicodedata.normalize("NFC", data.decode(encoding))
        except UnicodeError:
            continue
    raise InputError(f"cannot decode {path.name}: save it as UTF-8 CSV")


def read_mapping(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise InputError(f"mapping not found: {path}")
    text = read_text_any(path)
    try:
        # Only the delimiter: a header without quotes makes the sniffed dialect misread "" in the rows.
        delimiter = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    reader.fieldnames = [(h or "").strip() for h in reader.fieldnames or []]
    needed = {"ifc_class", "code", "system"}
    missing = needed - set(reader.fieldnames)
    if missing:
        raise InputError(f"mapping is missing columns: {', '.join(sorted(missing))}")
    mapping = []
    bad_codes = []
    for line_no, row in enumerate(reader, start=2):
        if any(row.pop(None, None) or []):
            raise InputError(f"mapping row {line_no}: more fields than the header (an unquoted delimiter?)")
        if not any((v or "").strip() for v in row.values()):
            continue
        if not ((row.get("ifc_class") or "").strip() and (row.get("code") or "").strip()):
            raise InputError(f"mapping row {line_no}: needs both ifc_class and code")
        pattern = (row.get("name_pattern") or "").strip()
        rule = {
            "row": line_no,
            "ifc_class": row["ifc_class"].strip(),
            "regex": re.compile(pattern, re.IGNORECASE) if pattern else None,
            "code": row["code"].strip(),
            "title": (row.get("title") or "").strip(),
            "system": (row.get("system") or "").strip() or "Uniclass 2015",
            "edition": (row.get("edition") or "").strip(),
            "location": (row.get("location") or "").strip(),
            "hits": 0,
        }
        if "uniclass" in rule["system"].lower() and not UNICLASS_CODE.fullmatch(rule["code"]):
            bad_codes.append(f"row {line_no}: '{rule['code']}'")
        mapping.append(rule)
    if bad_codes:
        raise InputError(
            "not Uniclass codes (expected e.g. Pr_20_93_52, prefix case as published): "
            + ", ".join(bad_codes)
        )
    if not mapping:
        raise InputError("mapping has no usable rows")
    return mapping


def mapping_warnings(model: ifcopenshell.file, mapping: list[dict[str, Any]]) -> list[str]:
    """Problems in the mapping that do not stop the run: unknown classes, system names, tables."""
    warnings = []
    for rule in mapping:
        try:
            model.by_type(rule["ifc_class"])
        except RuntimeError:
            warnings.append(f"row {rule['row']}: unknown IFC class '{rule['ifc_class']}' in {model.schema}")
            continue
        table = rule["code"].split("_", 1)[0] if "uniclass" in rule["system"].lower() else ""
        spatial = rule["ifc_class"] in SPATIAL_CLASSES or rule["ifc_class"].startswith("IfcSpace")
        if table == "SL" and not spatial:
            warnings.append(f"row {rule['row']}: SL code on {rule['ifc_class']} (SL classifies spaces)")
        elif table in ("EF", "Ss", "Pr") and rule["ifc_class"] in ("IfcSpace", "IfcSpatialZone"):
            warnings.append(f"row {rule['row']}: {table} code on {rule['ifc_class']} (use SL for spaces)")
    names = {r["system"] for r in mapping} | {c.Name for c in model.by_type("IfcClassification") if c.Name}
    uniclass = sorted(n for n in names if "uniclass" in n.lower())
    if len(uniclass) > 1:
        warnings.append(
            f"{len(uniclass)} Uniclass systems ({', '.join(uniclass)}): each becomes its own "
            "IfcClassification; use one name per project"
        )
    return warnings


def match(
    element: ifcopenshell.entity_instance, mapping: list[dict[str, Any]], name: str | None = None
) -> dict[str, Any] | None:
    """First rule whose class fits ``element`` (or its type) and whose pattern fits ``name``."""
    element_type = ifcopenshell.util.element.get_type(element)
    name = (element.Name or "") if name is None else name
    for rule in mapping:
        try:
            fits = element.is_a(rule["ifc_class"]) or (
                element_type is not None and element_type.is_a(rule["ifc_class"])
            )
        except RuntimeError:  # class not in this schema
            fits = False
        if fits and (rule["regex"] is None or rule["regex"].search(name)):
            rule["hits"] = rule.get("hits", 0) + 1
            return rule
    return None


def owner_history(model: ifcopenshell.file) -> ifcopenshell.entity_instance | None:
    """Reuse the file's owner history; IFC2X3 requires one, so create it there if missing."""
    existing = model.by_type("IfcOwnerHistory")
    if existing:
        return existing[0]
    if model.schema != "IFC2X3":
        return ifcopenshell.api.owner.create_owner_history(model)  # None unless a user is configured
    user = next(iter(model.by_type("IfcPersonAndOrganization")), None)
    if user is None:
        person = model.create_entity("IfcPerson", FamilyName="Unknown")
        user = model.create_entity(
            "IfcPersonAndOrganization",
            ThePerson=person,
            TheOrganization=model.create_entity("IfcOrganization", Name="Unknown"),
        )
    organization = user.TheOrganization
    application = model.create_entity(
        "IfcApplication",
        ApplicationDeveloper=organization,
        Version="1.0",
        ApplicationFullName="bim-skills classify_ifc",
        ApplicationIdentifier="classify_ifc",
    )
    return model.create_entity(
        "IfcOwnerHistory",
        OwningUser=user,
        OwningApplication=application,
        ChangeAction="ADDED",
        CreationDate=int(time.time()),
    )


def add_system(
    model: ifcopenshell.file, name: str, edition: str = "", source: str = ""
) -> ifcopenshell.entity_instance:
    """Create an ``IfcClassification`` that is valid in IFC2X3 (Source/Edition required) and IFC4."""
    if not source:
        source = next((v for k, v in DEFAULT_SOURCES.items() if k in name.lower()), "")
    if model.schema == "IFC2X3":
        # IFC2X3 cannot associate an IfcClassification with the project
        # (RelatingClassification only takes a reference or notation), so no link is made.
        return model.create_entity(
            "IfcClassification", Source=source or "unknown", Edition=edition or "unknown", Name=name
        )
    system = ifcopenshell.api.classification.add_classification(model, classification=name)
    if source:
        system.Source = source
    if edition:
        system.Edition = edition
    return system


def _assign(model: ifcopenshell.file, reference: ifcopenshell.entity_instance, obj) -> None:
    """Associate ``reference`` with ``obj``, reusing the reference's existing relationship.

    ``classification.add_reference`` is not used here: it looks references up by code alone,
    so the same code in two systems would collapse into one reference.
    """
    rel = next((r for r in model.get_inverse(reference) if r.is_a("IfcRelAssociatesClassification")), None)
    if rel is None:
        model.create_entity(
            "IfcRelAssociatesClassification",
            GlobalId=ifcopenshell.guid.new(),
            OwnerHistory=owner_history(model),
            RelatedObjects=[obj],
            RelatingClassification=reference,
        )
    elif obj not in rel.RelatedObjects:
        rel.RelatedObjects = [*rel.RelatedObjects, obj]


def target_of(
    element: ifcopenshell.entity_instance, target: str
) -> tuple[ifcopenshell.entity_instance | None, str]:
    """Return (object to classify, name to match) for ``element`` under ``target``."""
    element_type = ifcopenshell.util.element.get_type(element)
    if target == "occurrences" or (target == "auto" and element_type is None):
        return element, element.Name or ""
    if element_type is None:
        return None, ""
    return element_type, element_type.Name or ""


def apply_mapping(
    model: ifcopenshell.file,
    mapping: list[dict[str, Any]],
    overwrite: bool = False,
    target: str = "auto",
    edition: str = "",
    source: str = "",
) -> dict[str, int]:
    """Add classification references in place on ``model``; return counters per element.

    With ``overwrite`` the target's existing references in the rule's system are replaced, and
    removed from the occurrences when the target is their type (a code on an occurrence
    overrides the one on its type). ``classified`` counts elements that now carry the code
    (directly or through their type), ``own_code`` occurrences that keep another code of their
    own although their type was classified, ``types`` the type objects written, ``untyped``
    the elements skipped by ``target="types"``.
    """
    if target not in TARGETS:
        raise InputError(f"unknown target {target!r}; use one of {', '.join(TARGETS)}")
    systems: dict[str, ifcopenshell.entity_instance] = {
        c.Name: c for c in model.by_type("IfcClassification") if c.Name
    }
    # References are keyed by (system, code): equal codes in different systems stay separate.
    references: dict[tuple[str, str], ifcopenshell.entity_instance] = {}
    for reference in model.by_type("IfcClassificationReference"):
        info = reference_info(reference)
        references.setdefault((info["system"], info["code"]), reference)
    stats = {"classified": 0, "skipped_existing": 0, "unmatched": 0, "untyped": 0, "types": 0, "own_code": 0}
    done: dict[tuple[int, str], str] = {}  # (object id, system) -> outcome in this run

    def detach(old: ifcopenshell.entity_instance, obj: ifcopenshell.entity_instance) -> None:
        nonlocal references
        if set(ifcopenshell.util.element.get_referenced_elements(old)) <= {obj}:
            # remove_reference deletes a reference it orphans; forget it while it is still valid
            references = {k: v for k, v in references.items() if v != old}
        ifcopenshell.api.classification.remove_reference(model, reference=old, products=[obj])

    def count_inherited(
        element: ifcopenshell.entity_instance, obj: ifcopenshell.entity_instance, rule: dict[str, Any]
    ) -> None:
        """Count ``element`` under the classified ``obj``, its type or itself."""
        own = [] if element == obj else own_references(element, rule["system"])
        if overwrite:
            for old in own:
                detach(old, element)
        elif any(reference_info(r)["code"] != rule["code"] for r in own):
            stats["own_code"] += 1
            return
        stats["classified"] += 1

    for element in classified_elements(model):
        obj, name = target_of(element, target)
        if obj is None:
            stats["untyped"] += 1
            continue
        rule = match(element, mapping, name)
        if rule is None:
            stats["unmatched"] += 1
            continue
        seen = done.get((obj.id(), rule["system"]))
        if seen is not None:  # a type already handled for an earlier occurrence
            if seen == "classified":
                count_inherited(element, obj, rule)
            else:
                stats[seen] += 1
            continue
        key = (rule["system"], rule["code"])
        same_system = own_references(obj, rule["system"])
        if same_system and not overwrite:
            stats["skipped_existing"] += 1
            done[(obj.id(), rule["system"])] = "skipped_existing"
            continue
        for old in same_system:
            if references.get(key) == old:
                continue  # already carries the target reference
            detach(old, obj)
        system = systems.get(rule["system"])
        if system is None:
            system = add_system(model, rule["system"], rule.get("edition") or edition, source)
            systems[rule["system"]] = system
        reference = references.get(key)
        if reference is None:
            code_attr = "ItemReference" if model.schema == "IFC2X3" else "Identification"
            reference = model.create_entity(
                "IfcClassificationReference",
                Name=rule["title"] or None,
                ReferencedSource=system,
                Location=rule.get("location") or None,
                **{code_attr: rule["code"]},
            )
            references[key] = reference
        _assign(model, reference, obj)
        if obj.is_a("IfcTypeObject"):
            stats["types"] += 1
        done[(obj.id(), rule["system"])] = "classified"
        count_inherited(element, obj, rule)
    return stats


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    lst = sub.add_parser("list", help="report classification references per element")
    lst.add_argument("model", type=Path)
    lst.add_argument(
        "--format",
        choices=["table", "json", "csv", "issues"],
        default="table",
        help="issues = bim-skills issues@1 JSON, one issue per unclassified element",
    )
    lst.add_argument(
        "--system", help="only count references of systems whose name contains this, e.g. Uniclass"
    )
    lst.add_argument("--unclassified", action="store_true", help="only show elements without a reference")
    app = sub.add_parser("apply", help="apply a mapping CSV and write a new IFC file")
    app.add_argument("model", type=Path)
    app.add_argument("--mapping", type=Path, required=True)
    app.add_argument("--output", type=Path, help="output IFC (required unless --in-place)")
    app.add_argument("--in-place", action="store_true", help="overwrite the input model")
    app.add_argument("--dry-run", action="store_true", help="report hits per mapping row; write nothing")
    app.add_argument(
        "--overwrite",
        action="store_true",
        help="replace existing codes of the same system, also those on occurrences of a classified type",
    )
    app.add_argument(
        "--target",
        choices=TARGETS,
        default="auto",
        help="auto: the type when the element has one, else the occurrence (default)",
    )
    app.add_argument("--edition", default="", help="classification edition, e.g. 2024-07")
    app.add_argument(
        "--source", default="", help="classification publisher (default: NBS, CSI/CSC or unknown)"
    )
    args = parser.parse_args(argv)

    try:
        if not args.model.is_file():
            raise InputError(f"model not found: {args.model}")
        model = ifcopenshell.open(str(args.model))
        if args.command == "list":
            rows = list_rows(model, args.system)
            if args.system and not any(r["references"] for r in rows):
                names = sorted({c.Name for c in model.by_type("IfcClassification") if c.Name})
                print(
                    f"warning: no reference to a system named like '{args.system}' "
                    f"(systems in the model: {', '.join(names) or 'none'})",
                    file=sys.stderr,
                )
            if not rows:
                print("warning: the model has no elements or spaces to classify", file=sys.stderr)
            if args.unclassified:
                rows = [r for r in rows if not r["references"]]
            if args.format == "issues":
                print(to_issues(rows, args.model.name, args.system))
            else:
                print(render_list(rows, args.format))
            return 1 if any(not r["references"] for r in rows) else 0

        if not args.output and not args.in_place and not args.dry_run:
            raise InputError("give --output (or --in-place to overwrite the input, or --dry-run)")
        mapping = read_mapping(args.mapping)
        for warning in mapping_warnings(model, mapping):
            print(f"warning: {warning}", file=sys.stderr)
        stats = apply_mapping(
            model,
            mapping,
            overwrite=args.overwrite,
            target=args.target,
            edition=args.edition,
            source=args.source,
        )
        for rule in mapping:
            if not rule["hits"]:
                print(
                    f"warning: mapping row {rule['row']} ({rule['ifc_class']} {rule['code']}) "
                    "matched no element",
                    file=sys.stderr,
                )
        if stats["own_code"]:
            print(
                f"warning: {stats['own_code']} occurrences keep their own code, which overrides the one "
                "on their type (--overwrite replaces it)",
                file=sys.stderr,
            )
        if args.dry_run:
            print("Row | IFC class | Pattern | Code | Hits")
            for rule in mapping:
                pattern = rule["regex"].pattern if rule["regex"] else "*"
                print(
                    f"row {rule['row']} | {rule['ifc_class']} | {pattern} | {rule['code']} | {rule['hits']}"
                )
            print(
                f"dry run: {stats['classified']} elements would be classified, "
                f"{stats['skipped_existing']} already classified, "
                f"{stats['unmatched']} without a matching rule",
                file=sys.stderr,
            )
            return 0
        target = args.model if args.in_place else args.output
        model.write(str(target))
        untyped = f", {stats['untyped']} without a type" if stats["untyped"] else ""
        print(
            f"Wrote {target}: {stats['classified']} elements classified ({stats['types']} types written), "
            f"{stats['skipped_existing']} already classified, {stats['unmatched']} without a matching rule"
            f"{untyped}"
        )
        if not (stats["classified"] or stats["skipped_existing"] or stats["own_code"]):
            print("warning: no element matched the mapping", file=sys.stderr)
        return 0
    except (InputError, OSError, re.error, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
