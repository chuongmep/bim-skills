# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4"]
# ///
"""One-line summary of what the script does (shown by --help).

Examples::

    uv run scripts/my_script.py model.ifc
    uv run scripts/my_script.py model.ifc --format json > result.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def run(path: Path) -> dict:
    import ifcopenshell  # import inside so --help works even before dependencies install

    model = ifcopenshell.open(str(path))
    return {"schema": model.schema, "elements": len(model.by_type("IfcElement"))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path, help="path to the .ifc file")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2  # usage / input error
    result = run(args.ifc)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        for key, value in result.items():
            print(f"{key:<12} {value}")
    return 0  # 0 = ok / no findings, 1 = check ran and found issues


if __name__ == "__main__":
    sys.exit(main())
