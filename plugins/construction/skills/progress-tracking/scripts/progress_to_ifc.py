# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Write element progress from a CSV into an IFC property set.

The CSV has a ``GlobalId`` column and one column per property, for example
``GlobalId,Status,ActualStart,ActualFinish,UpdatedBy,UpdatedOn``. Every other column is
written as a text property of ``--pset`` (default ``CPset_Progress``; the ``Pset_`` prefix is
reserved for buildingSMART sets). Empty cells are skipped. ``--status-values`` lists the
allowed Status values; anything else is reported.

Findings: unknown-guid (a CSV row whose GlobalId is not in the model), bad-status,
duplicate-guid.

The model is never overwritten: the result goes to ``--output`` (``--dry-run`` writes
nothing).

Examples::

    uv run scripts/progress_to_ifc.py model.ifc progress.csv -o model-progress.ifc
    uv run scripts/progress_to_ifc.py model.ifc progress.csv -o out.ifc \\
        --status-values "Not started,In progress,Installed,Inspected,Accepted"

Exit codes: 0 all rows written, 1 findings (valid rows are still written), 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path


def apply(ifc: Path, table: Path, pset_name: str, allowed: set[str] | None, output: Path | None) -> dict:
    import ifcopenshell
    import ifcopenshell.api.pset
    import ifcopenshell.util.element as ue

    with table.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or "GlobalId" not in rows[0]:
        raise ValueError("progress CSV needs a GlobalId column")
    model = ifcopenshell.open(str(ifc))
    findings, seen, updated = [], set(), 0
    for row in rows:
        gid = (row.get("GlobalId") or "").strip()
        if gid in seen:
            findings.append({"rule": "duplicate-guid", "detail": gid})
            continue
        seen.add(gid)
        try:
            element = model.by_guid(gid)
        except RuntimeError:
            element = None
        if element is None:
            findings.append({"rule": "unknown-guid", "detail": gid})
            continue
        status = (row.get("Status") or "").strip()
        if allowed is not None and status and status not in allowed:
            findings.append({"rule": "bad-status", "detail": f"{gid}: {status!r}"})
            continue
        props = {k: v.strip() for k, v in row.items() if k != "GlobalId" and v and v.strip()}
        if not props:
            continue
        existing = ue.get_pset(element, pset_name)
        pset = (
            model.by_id(existing["id"])
            if existing
            else ifcopenshell.api.pset.add_pset(model, product=element, name=pset_name)
        )
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties=props)
        updated += 1
    if output is not None:
        model.write(str(output))
    return {"rows": len(rows), "updated": updated, "pset": pset_name, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument("csv", type=Path, help="CSV: GlobalId,Status,ActualStart,ActualFinish,...")
    parser.add_argument("-o", "--output", type=Path, help="output .ifc (required unless --dry-run)")
    parser.add_argument("--pset", default="CPset_Progress", help="property set name (default CPset_Progress)")
    parser.add_argument("--status-values", help="comma-separated allowed Status values")
    parser.add_argument("--dry-run", action="store_true", help="check the CSV, write nothing")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for p in (args.ifc, args.csv):
        if not p.is_file():
            print(f"error: {p} not found", file=sys.stderr)
            return 2
    if not args.dry_run and args.output is None:
        print("error: give --output (or --dry-run)", file=sys.stderr)
        return 2
    if args.output is not None and args.output.resolve() == args.ifc.resolve():
        print("error: --output must not overwrite the input model", file=sys.stderr)
        return 2
    if args.pset.startswith("Pset_"):
        print("warning: the Pset_ prefix is reserved for buildingSMART property sets", file=sys.stderr)
    allowed = {s.strip() for s in args.status_values.split(",")} if args.status_values else None
    try:
        result = apply(args.ifc, args.csv, args.pset, allowed, None if args.dry_run else args.output)
    except Exception as exc:  # bad CSV, unreadable IFC
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['updated']} of {result['rows']} row(s) written to {result['pset']}")
        for f in result["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
