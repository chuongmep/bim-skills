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

Values: ``true``/``false`` become booleans and plain decimal numbers (``12``, ``-0.5``)
become numbers. Everything else stays text, including codes such as ``007``, ``12E3`` and
``1_000``. Prefix ``str:`` to force text (``--set-property ACME_Asset.Code=str:12``). The
type of each value is printed on stderr.

Only the selected elements change: a property or quantity set that is also used by other
elements is copied for the selected ones first (the number of copies is printed).

Limits: edits data only (attributes, property and quantity values, deletion). It does not
change an element's class (use ``ifcopenshell.api.root.reassign_class`` in Python), its
geometry, placement, container or units, and it does not recompute quantities after an edit.

Exit codes: 0 written (or dry run, or nothing matched, with a warning), 2 bad input
(missing file, unknown IFC class in the selector, invalid selector or value).
"""

from __future__ import annotations

import argparse
import math
import re
import shutil
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.ifcopenshell_wrapper as wrapper
import ifcopenshell.util.element
import ifcopenshell.util.selector

PLAIN_NUMBER = re.compile(r"[+-]?(\d+(\.\d+)?|\.\d+)")
CLASS_TOKEN = re.compile(r"^!?\s*(Ifc[A-Za-z0-9_]+)$")


def unknown_classes(selector: str, schema: str) -> list[str]:
    """Class names in the selector that the schema does not declare (a typo is not a silent 0)."""
    unknown = []
    for part in re.split(r"[,+]", selector):
        match = CLASS_TOKEN.match(part.strip())
        if not match:
            continue
        try:
            wrapper.schema_by_name(schema).declaration_by_name(match.group(1))
        except Exception:  # RuntimeError / IndexError for unknown names, depending on version
            unknown.append(match.group(1))
    return unknown


def parse_value(raw: str):
    """Turn CLI text into a typed value: true/false, int, float, or str.

    Asset codes, room numbers and classification codes often have leading zeros, so
    ``007`` stays the string "007" (not 7), and ``str:...`` always gives text. So do codes
    that Python would read as numbers (``12E3``, ``1_000``, ``nan``).
    """
    if raw.startswith("str:"):
        return raw[4:]
    stripped = raw.strip().lstrip("+-")
    if len(stripped) > 1 and stripped[0] == "0" and stripped[1].isdigit():
        return raw
    lowered = raw.strip().lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if PLAIN_NUMBER.fullmatch(raw.strip()):
        return float(raw) if "." in raw else int(raw)
    return raw


def parse_quantity(raw: str) -> float:
    """Quantities are always numbers; exponents are fine, ``nan`` and ``1_000`` are not."""
    try:
        number = float(raw)
    except ValueError:
        number = math.nan
    if "_" in raw or not math.isfinite(number):
        raise ValueError(f"{raw!r} is not a number (the target is a quantity)")
    return number


def split_assignment(text: str) -> tuple[str, str]:
    if "=" not in text:
        raise argparse.ArgumentTypeError(f"expected KEY=VALUE, got {text!r}")
    key, raw = text.split("=", 1)
    return key.strip(), raw


def own_definition(model, element, definition, selected: set):
    """(set to edit, copies made): a set shared with unselected elements is copied first."""
    users = ifcopenshell.util.element.get_elements_by_pset(definition)
    if users <= selected:
        return definition, 0
    copies = ifcopenshell.api.pset.unshare_pset(model, products=list(users & selected), pset=definition)
    for copy in copies:
        if element in ifcopenshell.util.element.get_elements_by_pset(copy):
            return copy, len(copies)
    raise ValueError(f"cannot separate {definition.Name} of #{element.id()} from the other elements")


def own_quantity(model, qto, name: str) -> None:
    """Copy a quantity that another set also references (edit_qto changes it in place)."""
    quantities = list(qto.Quantities or [])
    for n, quantity in enumerate(quantities):
        if quantity.Name == name and model.get_total_inverses(quantity) > 1:
            quantities[n] = ifcopenshell.util.element.copy(model, quantity)
            qto.Quantities = quantities


def set_property(model, element, pset_name: str, prop: str, raw: str, selected: set) -> int:
    """Set one value and return how many shared sets were copied to do it."""
    copied = 0
    psets = ifcopenshell.util.element.get_psets(element, psets_only=False, should_inherit=False)
    if pset_name in psets:
        definition = model.by_id(psets[pset_name]["id"])
        definition, copied = own_definition(model, element, definition, selected)
    elif pset_name.startswith("Qto_"):
        raise ValueError(f"{pset_name} does not exist on #{element.id()}; see references/create.md")
    else:
        definition = ifcopenshell.api.pset.add_pset(model, product=element, name=pset_name)
    if definition.is_a("IfcElementQuantity"):
        own_quantity(model, definition, prop)
        ifcopenshell.api.pset.edit_qto(model, qto=definition, properties={prop: parse_quantity(raw)})
    else:
        ifcopenshell.api.pset.edit_pset(model, pset=definition, properties={prop: parse_value(raw)})
    return copied


def same_file(a: Path, b: Path) -> bool:
    return a.resolve() == b.resolve() or (a.exists() and b.exists() and a.samefile(b))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog='Example: ifc_bulk_edit.py model.ifc "IfcWall, Pset_WallCommon.FireRating=NULL" '
        '--set-property Pset_WallCommon.FireRating="REI 60" -o fixed.ifc --dry-run. '
        "Exit codes: 0 done, 2 bad input.",
    )
    parser.add_argument(
        "ifc", type=Path, help="path to the .ifc file to edit (never changed without --in-place)"
    )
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
    if args.output and args.in_place:
        print("error: give --output PATH or --in-place, not both", file=sys.stderr)
        return 2
    if args.output and same_file(args.output, args.ifc):
        print("error: --output is the input file; use --in-place (keeps a .bak copy)", file=sys.stderr)
        return 2

    try:
        model = ifcopenshell.open(str(args.ifc))
    except Exception as exc:  # IfcOpenShell raises several error types on broken files
        print(f"error: cannot read {args.ifc}: {exc}", file=sys.stderr)
        return 2
    unknown = unknown_classes(args.selector, model.schema)
    if unknown:
        print(f"error: unknown IFC class {unknown[0]!r} in {model.schema} (typo?)", file=sys.stderr)
        return 2
    try:
        elements = list(ifcopenshell.util.selector.filter_elements(model, args.selector))
    except Exception as exc:
        print(f"error: invalid selector {args.selector!r}: {exc}", file=sys.stderr)
        return 2

    print(f"{len(elements)} element(s) match {args.selector!r}", file=sys.stderr)
    for element in elements:
        print(f"  #{element.id()} {element.is_a()} {element.Name!r}", file=sys.stderr)
    if not elements:
        print(f"warning: no element matches {args.selector!r}; nothing written", file=sys.stderr)
        return 0
    for item in args.set_property:
        key, _, raw = item.partition("=")
        kind = {bool: "boolean", int: "number", float: "number"}.get(type(parse_value(raw)), "text")
        kind = "quantity" if key.strip().startswith("Qto_") else kind
        print(f"  set {key.strip()} = {raw.removeprefix('str:')!r} ({kind})", file=sys.stderr)
    if args.dry_run:
        return 0

    selected = set(elements)
    copied = 0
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
                copied += set_property(model, element, pset_name, prop, raw, selected)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if copied:
        print(
            f"{copied} shared property/quantity set(s) copied, so other elements keep their values",
            file=sys.stderr,
        )
    target = args.ifc if args.in_place else args.output
    if args.in_place:
        shutil.copy2(args.ifc, args.ifc.with_suffix(args.ifc.suffix + ".bak"))
    model.write(str(target))
    print(f"wrote {target}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
