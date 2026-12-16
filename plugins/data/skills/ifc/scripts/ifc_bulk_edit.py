# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Bulk-edit IFC elements selected with a selector query.

Every operation writes a new file (``--output``) unless ``--in-place`` is given.
Run with ``--dry-run`` first to see which elements would change.

Examples::

    # set a property (creates the property set if missing)
    uv run scripts/ifc_bulk_edit.py model.ifc "IfcWall, Pset_WallCommon.FireRating=NULL" \\
        --set-property Pset_WallCommon.FireRating="REI 60" -o fixed.ifc

    # set an attribute
    uv run scripts/ifc_bulk_edit.py model.ifc "IfcWall, Name=Wall" \\
        --set-attribute Name=WAL-EXT-200-04 -o fixed.ifc

    # delete elements (and their relationships) safely
    uv run scripts/ifc_bulk_edit.py model.ifc "IfcFurniture" --delete -o no-furniture.ifc

Values: ``true``/``false`` become booleans and plain numbers become numbers, but codes
with a leading zero (``007``, ``0042``) stay text. Prefix ``str:`` to force text
(``--set-property ACME_Asset.Code=str:12``).
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.util.element
import ifcopenshell.util.selector


def parse_value(raw: str):
    """Turn CLI text into a typed value: true/false, int, float, or str.

    Asset codes, room numbers and classification codes often have leading zeros, so
    ``007`` stays the string "007" (not 7), and ``str:...`` always gives text.
    """
    if raw.startswith("str:"):
        return raw[4:]
    stripped = raw.strip().lstrip("+-")
    if len(stripped) > 1 and stripped[0] == "0" and stripped[1].isdigit():
        return raw
    lowered = raw.strip().lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    for cast in (int, float):
        try:
            return cast(raw)
        except ValueError:
            pass
    return raw


def split_assignment(text: str) -> tuple[str, str]:
    if "=" not in text:
        raise argparse.ArgumentTypeError(f"expected KEY=VALUE, got {text!r}")
    key, raw = text.split("=", 1)
    return key.strip(), raw


def set_property(model, element, pset_name: str, prop: str, raw: str) -> None:
    psets = ifcopenshell.util.element.get_psets(element, psets_only=False, should_inherit=False)
    if pset_name in psets:
        definition = model.by_id(psets[pset_name]["id"])
    elif pset_name.startswith("Qto_"):
        raise ValueError(f"{pset_name} does not exist on #{element.id()}; see references/create.md")
    else:
        definition = ifcopenshell.api.pset.add_pset(model, product=element, name=pset_name)
    if definition.is_a("IfcElementQuantity"):
        ifcopenshell.api.pset.edit_qto(model, qto=definition, properties={prop: float(raw)})
    else:
        ifcopenshell.api.pset.edit_pset(model, pset=definition, properties={prop: parse_value(raw)})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("selector", help="selector query choosing the elements to edit")
    parser.add_argument("--set-property", action="append", default=[], metavar="PSET.PROP=VALUE")
    parser.add_argument("--set-attribute", action="append", default=[], metavar="ATTR=VALUE")
    parser.add_argument("--delete", action="store_true", help="remove the selected elements")
    parser.add_argument("-o", "--output", type=Path, help="output .ifc (required unless --in-place)")
    parser.add_argument("--in-place", action="store_true", help="overwrite the input (a .bak copy is kept)")
    parser.add_argument("--dry-run", action="store_true", help="list affected elements, write nothing")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    if not (args.set_property or args.set_attribute or args.delete):
        print("error: nothing to do (use --set-property, --set-attribute or --delete)", file=sys.stderr)
        return 2
    if not args.dry_run and not args.output and not args.in_place:
        print("error: give --output PATH or --in-place", file=sys.stderr)
        return 2

    try:
        model = ifcopenshell.open(str(args.ifc))
    except Exception as exc:  # IfcOpenShell raises several error types on broken files
        print(f"error: cannot read {args.ifc}: {exc}", file=sys.stderr)
        return 2
    try:
        elements = list(ifcopenshell.util.selector.filter_elements(model, args.selector))
    except Exception as exc:
        print(f"error: invalid selector {args.selector!r}: {exc}", file=sys.stderr)
        return 2

    print(f"{len(elements)} element(s) match {args.selector!r}", file=sys.stderr)
    for element in elements:
        print(f"  #{element.id()} {element.is_a()} {element.Name!r}", file=sys.stderr)
    if args.dry_run or not elements:
        return 0

    try:
        for element in elements:
            if args.delete:
                ifcopenshell.api.root.remove_product(model, product=element)
                continue
            for item in args.set_attribute:
                key, raw = split_assignment(item)
                setattr(element, key, parse_value(raw) if key not in ("Name", "Description", "Tag") else raw)
            for item in args.set_property:
                key, raw = split_assignment(item)
                if "." not in key:
                    raise ValueError(f"--set-property needs PSET.PROP=VALUE, got {item!r}")
                pset_name, prop = key.split(".", 1)
                set_property(model, element, pset_name, prop, raw)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    target = args.ifc if args.in_place else args.output
    if args.in_place:
        shutil.copy2(args.ifc, args.ifc.with_suffix(args.ifc.suffix + ".bak"))
    model.write(str(target))
    print(f"wrote {target}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
