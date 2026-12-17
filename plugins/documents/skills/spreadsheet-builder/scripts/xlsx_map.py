# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1"]
# ///
"""Map the structure of an Excel workbook (.xlsx/.xlsm) for a README sheet or a handover note.

For each sheet: visibility (visible, hidden, very hidden), used range, formula and value
cell counts, Excel Tables, data validation rules, merged ranges, sheet protection, print
area and frozen panes. Then the defined names with what they point to.

The used range is what the file stores; a cell that was formatted and later cleared can
make it larger than the data.

Examples::

    uv run scripts/xlsx_map.py workbook.xlsx                 # Markdown
    uv run scripts/xlsx_map.py workbook.xlsx --format json

Exit codes: 0 success, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def workbook_map(path: Path) -> dict:
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=False)
    sheets = []
    for ws in wb.worksheets:
        formulas = values = 0
        for row in ws.iter_rows():
            for cell in row:
                v = getattr(cell.value, "text", cell.value)
                if isinstance(v, str) and v.startswith("="):
                    formulas += 1
                elif v is not None:
                    values += 1
        sheets.append(
            {
                "sheet": ws.title,
                "state": ws.sheet_state,
                "used_range": ws.dimensions,
                "formulas": formulas,
                "values": values,
                "tables": [f"{t.displayName} ({t.ref})" for t in ws.tables.values()],
                "validations": [
                    f"{dv.sqref}: {dv.type or 'any'}" for dv in ws.data_validations.dataValidation
                ],
                "merged": [str(r) for r in ws.merged_cells.ranges],
                "protected": bool(ws.protection.sheet),
                "print_area": ws.print_area or "",
                "freeze_panes": ws.freeze_panes or "",
            }
        )
    names = [{"name": k, "refers_to": v.attr_text} for k, v in wb.defined_names.items()]
    for ws in wb.worksheets:
        names += [{"name": f"{ws.title}!{k}", "refers_to": v.attr_text} for k, v in ws.defined_names.items()]
    return {"file": str(path), "sheets": sheets, "names": names}


def markdown(info: dict) -> str:
    lines = [
        f"# Sheet map: {Path(info['file']).name}",
        "",
        "| Sheet | Visibility | Used range | Formulas | Values | Tables | Validation | Protected "
        "| Print area | Frozen |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in info["sheets"]:
        lines.append(
            f"| {s['sheet']} | {s['state']} | {s['used_range']} | {s['formulas']} | {s['values']} | "
            f"{', '.join(s['tables']) or '-'} | {len(s['validations']) or '-'} | "
            f"{'yes' if s['protected'] else 'no'} | {s['print_area'] or '-'} | {s['freeze_panes'] or '-'} |"
        )
    merged = [(s["sheet"], s["merged"]) for s in info["sheets"] if s["merged"]]
    if merged:
        lines += ["", "Merged ranges: " + "; ".join(f"{n}: {', '.join(m[:10])}" for n, m in merged)]
    lines += ["", "| Defined name | Refers to |", "|---|---|"]
    lines += [f"| {n['name']} | `{n['refers_to']}` |" for n in info["names"]] or ["| - | - |"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.workbook.is_file() or args.workbook.suffix.lower() not in (".xlsx", ".xlsm"):
        print(f"error: {args.workbook} is not an existing .xlsx/.xlsm file", file=sys.stderr)
        return 2
    try:
        info = workbook_map(args.workbook)
    except Exception as exc:  # zip, XML or openpyxl errors
        print(f"error: cannot read {args.workbook}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(info, indent=2, ensure_ascii=False) if args.format == "json" else markdown(info))
    return 0


if __name__ == "__main__":
    sys.exit(main())
