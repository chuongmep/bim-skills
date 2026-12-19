# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9"]
# ///
"""Check an embodied carbon factors CSV before using it with carbon_from_ifc.py.

Same columns as ``carbon_from_ifc.py``: ``material,unit,factor[,density][,source][,module][,biogenic]``.
Most wrong carbon totals come from the factor table, not from the arithmetic. Findings:

* ``bad-unit``: unit is not m3, kg, m2 or item;
* ``bad-module``: module is not an EN 15978 label, or mixes D with A-C;
* ``bad-number``: factor, density or biogenic is not a number, or a factor is negative
  outside modules D, D1 and D2 (their credits are normally negative and are allowed);
* ``kg-no-density``: a ``kg`` factor without density (only elements with a weight quantity
  and a single material can use it);
* ``no-source``: the row does not say where the factor comes from;
* ``duplicate-module``: two rows for the same pattern and module;
* ``shadowed-pattern``: an earlier pattern already matches this one (``Concrete*`` above
  ``Concrete C30*``): the first matching pattern wins, so this row is never used;
* D, D1 and D2 rows are allowed: carbon_from_ifc.py reports them apart (``module_d_kgCO2e``)
  and never adds it to the A-C total;
* ``biogenic-sign``: positive biogenic on A1-A3 or negative on C3/C4 (EN 15804+A2 declares
  uptake as negative in A1-A3 and its release as positive at end of life);
* ``unmatched-material`` (with ``--model``): a material name of the model that no pattern
  matches (no factor, so no carbon).

Warnings (exit code unchanged): ``module-gap`` (a pattern lacks a module other patterns
have; D is optional and not compared) and ``unused-pattern`` (with ``--model``: a pattern
no model material matches).

Examples::

    uv run scripts/factors_check.py factors.csv
    uv run scripts/factors_check.py factors.csv --model model.ifc --format json

Exit codes: 0 no findings, 1 findings, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import io
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

UNITS = {"m3", "kg", "m2", "item"}


_STAGE = r"(?:A[0-5](?:\.\d|[AW])?|B[1-8](?:\.\d)?|C[1-4]|[ABC])"
_MODULE_D = r"D[12]?"
MODULE_LABEL = re.compile(rf"{_STAGE}(?:[-+,/&]{_STAGE})*|{_MODULE_D}(?:[-+,/&]{_MODULE_D})*")


def module_label(text: str) -> str:
    """Canonical EN 15978 module label (``a1-a3`` -> ``A1-A3``); ValueError when not one.

    A label that mixes D with A-C is refused: module D is never part of the A-C total.
    """
    label = re.sub(r"\s+", "", text.upper()).replace("\u2013", "-").replace("\u2014", "-")
    label = re.sub(r"^MODULES?", "", label)
    label = re.sub(r"^([ABC])(\d)-(\d)$", r"\1\2-\1\3", label)
    if label in ("", "UNSPECIFIED"):
        return "unspecified"
    if not MODULE_LABEL.fullmatch(label):
        raise ValueError(f"unknown module {text!r} (use A1-A3, A4, B6.1, C3-C4, D, D1 or D2; keep D apart)")
    return label


def is_module_d(label: str) -> bool:
    return label.startswith("D")


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("cp1252")
            except UnicodeDecodeError:
                raise ValueError(f"{path.name}: cannot decode (use UTF-8)") from None
    return unicodedata.normalize("NFC", text)


def as_float(text: str) -> float | None:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def model_materials(path: Path) -> list[str]:
    import ifcopenshell

    try:
        model = ifcopenshell.open(str(path))
    except Exception as exc:  # several error types for unreadable files
        raise ValueError(f"cannot read {path}: {exc}") from None
    return sorted({unicodedata.normalize("NFC", m.Name) for m in model.by_type("IfcMaterial") if m.Name})


def check(rows: list[dict], materials: list[str] | None) -> dict:
    findings: dict[str, list[str]] = defaultdict(list)
    warnings: dict[str, list[str]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    patterns: list[str] = []
    modules: dict[str, set[str]] = defaultdict(set)
    for n, raw in enumerate(rows, start=2):
        row = {k: (v or "").strip() for k, v in raw.items() if k}
        pattern = row.get("material", "").lower()
        label = f"line {n} {row.get('material', '')!r}"
        unit = row.get("unit", "").lower()
        try:
            module = module_label(row.get("module", ""))
        except ValueError as exc:
            findings["bad-module"].append(f"{label}: {exc}")
            module = row["module"]
        if unit not in UNITS:
            findings["bad-unit"].append(f"{label}: {row.get('unit', '')!r}")
        factor = as_float(row.get("factor", ""))
        if factor is None or (factor < 0 and not is_module_d(module)):
            findings["bad-number"].append(f"{label}: factor {row.get('factor', '')!r}")
        for col in ("density", "biogenic"):
            if row.get(col) and as_float(row[col]) is None:
                findings["bad-number"].append(f"{label}: {col} {row[col]!r}")
        if unit == "kg" and not row.get("density"):
            findings["kg-no-density"].append(label)
        if not row.get("source"):
            findings["no-source"].append(label)
        if (pattern, module) in seen:
            findings["duplicate-module"].append(f"{label}: module {module}")
        seen.add((pattern, module))
        bio = as_float(row.get("biogenic", "") or "0") or 0.0
        if (module.upper().startswith("A1") and bio > 0) or (module.upper().startswith("C") and bio < 0):
            findings["biogenic-sign"].append(f"{label}: {bio:g} in {module}")
        if pattern not in patterns:
            earlier = next((p for p in patterns if fnmatch.fnmatch(pattern, p)), None)
            if earlier is not None:
                findings["shadowed-pattern"].append(f"{label}: already matched by {earlier!r}")
            patterns.append(pattern)
        modules[pattern].add(module)
    every = {m for mods in modules.values() for m in mods if m != "unspecified" and not is_module_d(m)}
    if len(every) > 1:
        for pattern, mods in modules.items():
            missing = sorted(every - mods)
            if missing:
                warnings["module-gap"].append(f"{pattern!r}: no {', '.join(missing)}")
    if materials is not None:
        used = set()
        for name in materials:
            hit = next((p for p in patterns if fnmatch.fnmatch(name.lower(), p)), None)
            if hit is None:
                findings["unmatched-material"].append(name)
            else:
                used.add(hit)
        warnings["unused-pattern"].extend(repr(p) for p in patterns if p not in used)
    return {
        "rows": len(rows),
        "patterns": len(patterns),
        "modules": sorted(every),
        "findings": [{"rule": r, "detail": v} for r, v in sorted(findings.items()) if v],
        "warnings": [{"rule": r, "detail": v} for r, v in sorted(warnings.items()) if v],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("factors", type=Path, help="factors CSV")
    parser.add_argument("--model", type=Path, help="IFC model whose material names must all match a pattern")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        for p in (args.factors, args.model):
            if p is not None and not p.is_file():
                raise ValueError(f"{p} not found")
        rows = list(csv.DictReader(io.StringIO(read_text(args.factors))))
        if not rows or not {"material", "unit", "factor"} <= set(rows[0]):
            raise ValueError("factors CSV needs the columns material, unit, factor")
        materials = model_materials(args.model) if args.model else None
        result = check(rows, materials)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"{args.factors}: {result['rows']} rows, {result['patterns']} patterns,"
            f" modules {result['modules']}"
        )
        for f in result["findings"]:
            print(f"  [{f['rule']}] {len(f['detail'])}: {'; '.join(f['detail'][:8])}")
        for w in result["warnings"]:
            print(f"  warning [{w['rule']}] {len(w['detail'])}: {'; '.join(w['detail'][:8])}")
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
