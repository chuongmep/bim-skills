# /// script
# requires-python = ">=3.10"
# dependencies = ["ezdxf>=1.3"]
# ///
"""Audit a DXF drawing against common CAD standards (convert DWG to DXF first).

Reports version, units, extents, layers, blocks, xrefs and entity counts, and flags:
  units-unset        $INSUNITS is 0 (unitless)
  objects-on-layer-0 model-space objects drawn on layer 0
  layer-name         layer names that do not match --layer-pattern
  unused-layers      layers with no objects anywhere (purge candidates)
  unused-blocks      block definitions never inserted (purge candidates)
  missing-xref       xref files that cannot be found next to the drawing
  proxy-objects      proxy entities from vertical products or plug-ins
  far-from-origin    geometry more than 10 km from 0,0; for a unitless drawing, raw
                     coordinates above 10 000 000 (10 km even if the unit were mm)
  bylayer-overrides  model-space objects whose colour (index or true colour), linetype or
                     lineweight is not ByLayer (SETBYLAYER fixes them)
  regapps            more registered applications than --max-regapps (default 100):
                     bloat from copied content; -PURGE > Regapps
  scale-list         more annotation scales than --max-scales (default 50): bloat;
                     -SCALELISTEDIT > Reset
  zero-length        LINE entities whose start and end coincide
  audit-errors       structural errors found by the ezdxf auditor

Extents are reported in drawing units (extents) and in metres (extents_m, null when the
drawing is unitless or the unit has no known size).

Examples::

    uv run scripts/dxf_audit.py plan.dxf
    uv run scripts/dxf_audit.py plan.dxf --layer-pattern "^[A-Z]-[A-Z]{4}(-[A-Z0-9]{4})*$" --format json
    uv run scripts/dxf_audit.py plan.dxf --format issues > plan-issues.json

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

FAR_M = 10_000.0
FAR_UNITLESS = FAR_M / 0.001  # raw value that is 10 km even in millimetres
SEVERITY = {
    "units-unset": "major",
    "far-from-origin": "major",
    "missing-xref": "major",
    "audit-errors": "major",
    "proxy-objects": "minor",
    "objects-on-layer-0": "minor",
    "layer-name": "minor",
    "bylayer-overrides": "minor",
    "regapps": "minor",
    "scale-list": "minor",
    "zero-length": "minor",
    "unused-layers": "info",
    "unused-blocks": "info",
}
# $INSUNITS code -> metres per drawing unit
METRES = {
    1: 0.0254,
    2: 0.3048,
    3: 1609.344,
    4: 0.001,
    5: 0.01,
    6: 1.0,
    7: 1000.0,
    8: 0.0254e-6,
    9: 0.0254e-3,
    10: 0.9144,
    11: 1e-10,
    12: 1e-9,
    13: 1e-6,
    14: 0.1,
    15: 10.0,
    16: 100.0,
    17: 1e9,
    # 18-20 (astronomical units, light years, parsecs) are left out: never a drawing unit,
    # so far-from-origin is skipped with a warning
    21: 1200 / 3937,  # US survey foot
    22: 100 / 3937,  # US survey inch
    23: 3600 / 3937,  # US survey yard
    24: 6_336_000 / 3937,  # US survey mile
}
UNIT_NAMES = {
    0: "unitless",
    1: "inches",
    2: "feet",
    3: "miles",
    4: "millimetres",
    5: "centimetres",
    6: "metres",
    7: "kilometres",
    8: "microinches",
    9: "mils",
    10: "yards",
    11: "angstroms",
    12: "nanometres",
    13: "microns",
    14: "decimetres",
    15: "decametres",
    16: "hectometres",
    17: "gigametres",
    18: "astronomical units",
    19: "light years",
    20: "parsecs",
    21: "US survey feet",
    22: "US survey inches",
    23: "US survey yards",
    24: "US survey miles",
}
SYSTEM_LAYERS = {"0", "defpoints"}  # casefolded; DXF layer names ignore case


def audit(
    path: Path, layer_pattern: re.Pattern[str] | None, max_regapps: int = 100, max_scales: int = 50
) -> dict:
    import ezdxf
    from ezdxf import bbox
    from ezdxf.dynblkhelper import get_dynamic_block_definition

    doc = ezdxf.readfile(str(path))
    auditor = doc.audit()
    msp = doc.modelspace()
    units = doc.header.get("$INSUNITS", 0)

    used_layers: Counter[str] = Counter()  # keyed by casefolded name: DXF layer names ignore case
    inserted: set[str] = set()  # casefolded block names
    proxies = 0
    by_type: Counter[str] = Counter()

    def scan(entity) -> None:
        used_layers[entity.dxf.layer.casefold()] += 1
        if entity.dxftype() == "INSERT":
            inserted.add(entity.dxf.name.casefold())
            try:  # *U anonymous blocks of a dynamic block: the dynamic block itself is in use
                dynamic = get_dynamic_block_definition(entity, doc)
            except Exception:  # malformed XDATA; the plain block name is still recorded
                dynamic = None
            if dynamic is not None:
                inserted.add(dynamic.name.casefold())

    for layout in doc.layouts:
        for e in layout:
            scan(e)
            if e.dxftype() == "ACAD_PROXY_ENTITY":
                proxies += 1
            if layout.is_modelspace:
                by_type[e.dxftype()] += 1
    user_blocks = [b for b in doc.blocks if not b.name.startswith("*") and not b.block.is_xref]
    # every block definition, anonymous ones (*U, *D, *X...) included: nested inserts and layers
    # used inside blocks count as used; model and paper space were scanned above
    for block in doc.blocks:
        if block.block_record.is_any_layout or block.block.is_xref:
            continue
        for e in block:
            scan(e)
    xrefs = [
        {"name": b.name, "path": b.block.dxf.get("xref_path", ""), "overlay": b.block.is_xref_overlay}
        for b in doc.blocks
        if b.block.is_xref
    ]
    layers = [
        {
            "name": la.dxf.name,
            "objects": used_layers.get(la.dxf.name.casefold(), 0),
            "on": la.is_on(),
            "frozen": la.is_frozen(),
            "locked": la.is_locked(),
        }
        for la in doc.layers
    ]
    extents = bbox.extents(msp, fast=True)
    ext = [list(extents.extmin), list(extents.extmax)] if extents.has_data else None

    findings: list[dict] = []

    def add(rule: str, detail: str) -> None:
        findings.append({"rule": rule, "detail": detail})

    if units == 0:
        add("units-unset", "set INSUNITS (UNITS command) to the drawing unit")
    on_zero = sum(1 for e in msp if e.dxf.layer.casefold() == "0")
    if on_zero:
        add("objects-on-layer-0", f"{on_zero} model-space object(s) on layer 0")
    if layer_pattern:
        rx = layer_pattern
        bad = [
            la["name"]
            for la in layers
            if la["name"].casefold() not in SYSTEM_LAYERS
            and not rx.search(la["name"])
            and "|" not in la["name"]
        ]
        if bad:
            add("layer-name", f"{len(bad)} layer(s) break the standard: {', '.join(bad[:10])}")
    unused = [
        la["name"]
        for la in layers
        if la["objects"] == 0 and la["name"].casefold() not in SYSTEM_LAYERS and "|" not in la["name"]
    ]
    if unused:
        add("unused-layers", f"{len(unused)}: {', '.join(unused[:10])}")
    unused_blocks = [
        b.name for b in user_blocks if b.name.casefold() not in inserted and not b.name.startswith("_")
    ]
    if unused_blocks:
        add("unused-blocks", f"{len(unused_blocks)}: {', '.join(unused_blocks[:10])}")
    for x in xrefs:
        raw = x["path"]
        candidates: list[Path] = []
        if raw:
            # DXF xref paths are Windows paths in most drawings; normalise separators so a
            # relative path such as ..\xrefs\arch.dwg resolves on macOS and Linux too.
            normalized = raw.replace("\\", "/")
            candidate = Path(normalized)
            if not candidate.is_absolute() and not re.match(r"^[A-Za-z]:/", normalized):
                candidates.append(path.parent / candidate)
            candidates.append(candidate)
        if not candidates or not any(c.exists() for c in candidates):
            add("missing-xref", f"{x['name']} -> {raw or '(no path)'}")
    if proxies:
        add("proxy-objects", f"{proxies} proxy entit(y/ies); explode or export to plain AutoCAD")
    if ext and units in METRES:
        reach = max(abs(v) for v in ext[0][:2] + ext[1][:2]) * METRES[units]
        if reach > FAR_M:
            add("far-from-origin", f"extents reach {reach / 1000:.1f} km from 0,0")
    elif ext and not units:
        raw = max(abs(v) for v in ext[0][:2] + ext[1][:2])
        if raw > FAR_UNITLESS:
            add(
                "far-from-origin",
                f"unitless, raw extent {raw:,.0f}: more than 10 km from 0,0 even if the unit is mm",
            )
    elif ext and units:
        print(
            f"warning: INSUNITS code {units} has no known size; far-from-origin not checked", file=sys.stderr
        )
    overrides = sum(
        1
        for e in msp
        if e.dxf.get("color", 256) != 256
        or e.dxf.hasattr("true_color")
        or e.dxf.get("linetype", "BYLAYER").upper() != "BYLAYER"
        or e.dxf.get("lineweight", -1) != -1
    )
    if overrides:
        add("bylayer-overrides", f"{overrides} model-space object(s) not ByLayer (run SETBYLAYER)")
    regapps = len(doc.appids)
    if regapps > max_regapps:
        add("regapps", f"{regapps} registered applications > {max_regapps} (-PURGE > Regapps)")
    scale_list = doc.rootdict.get("ACAD_SCALELIST")
    scales = len(scale_list) if scale_list is not None else 0
    if scales > max_scales:
        add("scale-list", f"{scales} annotation scales > {max_scales} (-SCALELISTEDIT > Reset)")
    zero = sum(1 for e in msp.query("LINE") if (e.dxf.end - e.dxf.start).magnitude < 1e-9)
    if zero:
        add("zero-length", f"{zero} zero-length line(s)")
    if auditor.has_errors:
        add("audit-errors", f"{len(auditor.errors)} error(s) found by the auditor")

    return {
        "file": str(path),
        "version": doc.dxfversion,
        "units": UNIT_NAMES.get(units, f"code {units}"),
        "extents": ext,
        "extents_m": [[v * METRES[units] for v in p] for p in ext] if ext and units in METRES else None,
        "regapps": regapps,
        "scales": scales,
        "entities": dict(by_type.most_common()),
        "layers": layers,
        "blocks": len(user_blocks),
        "xrefs": xrefs,
        "layouts": [lay.name for lay in doc.layouts if not lay.is_modelspace],
        "findings": findings,
    }


def key(*parts: object) -> str:
    """Stable identity of a finding across runs (conventions: issues data.key)."""
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def to_issues(info: dict) -> dict:
    name = Path(info["file"]).name
    issues = [
        {
            "id": f"DXF-{n:04d}",
            "title": f"{f['rule']}: {f['detail']}"[:120],
            "description": f["detail"],
            "category": "naming"
            if f["rule"] == "layer-name"
            else "geometry"
            if f["rule"] in ("far-from-origin", "zero-length")
            else "model-health",
            "severity": SEVERITY.get(f["rule"], "minor"),
            "status": "open",
            "location": None,
            "elements": [],
            "labels": ["cad", "dxf"],
            "assigned_to": None,
            "data": {"rule": f["rule"], "key": key("dxf_audit", name, f["rule"])},
        }
        for n, f in enumerate(info["findings"], start=1)
    ]
    return {
        "schema": "bim-skills/issues@1",
        "source": "modeling/autocad",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [name],
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("drawing", type=Path, help=".dxf file")
    parser.add_argument("--layer-pattern", help="regular expression every layer name must match")
    parser.add_argument("--max-regapps", type=int, default=100, help="regapps finding above this (100)")
    parser.add_argument("--max-scales", type=int, default=50, help="scale-list finding above this (50)")
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        pattern = re.compile(args.layer_pattern) if args.layer_pattern else None
    except re.error as exc:
        print(f"error: invalid --layer-pattern: {exc}", file=sys.stderr)
        return 2
    if not args.drawing.is_file() or args.drawing.suffix.lower() != ".dxf":
        print(
            f"error: {args.drawing} is not an existing .dxf file (convert DWG with ODA File Converter)",
            file=sys.stderr,
        )
        return 2
    try:
        info = audit(args.drawing, pattern, args.max_regapps, args.max_scales)
    except Exception as exc:  # ezdxf.DXFStructureError, IOError
        print(f"error: cannot read {args.drawing}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(info, indent=2))
    elif args.format == "issues":
        print(json.dumps(to_issues(info), indent=2, ensure_ascii=False))
    else:
        print(f"{info['file']}: {info['version']}, {info['units']}, extents {info['extents']}")
        print("Entities: " + ", ".join(f"{k} {v}" for k, v in info["entities"].items()))
        print(
            f"Layers {len(info['layers'])}, blocks {info['blocks']}, xrefs {len(info['xrefs'])}, "
            f"layouts {', '.join(info['layouts']) or '-'}"
        )
        for f in info["findings"]:
            print(f"  [{f['rule']}] {f['detail']}")
        print(f"{len(info['findings'])} finding(s)")
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
