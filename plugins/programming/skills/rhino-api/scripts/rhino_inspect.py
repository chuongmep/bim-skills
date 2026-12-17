# /// script
# requires-python = ">=3.10"
# dependencies = ["rhino3dm>=8.17,<10"]
# ///
"""Inspect a Rhino .3dm file without Rhino: units, tolerance, layers, objects, blocks, user text.

Uses rhino3dm (openNURBS), so it runs on any machine. Use it to check a model before
handing it to Revit, IFC or Speckle. Findings: model units missing or custom, objects far
from the origin (X, Y or Z; block instances through their definition), objects on the
default layer, empty leaf layers, and (with ``--require-key``) objects missing user text
such as ``IfcClass``. Optional checks: ``--check-geometry`` (invalid breps, extrusions and
meshes; with ``--solid-layer`` also open ones on layers that must hold closed solids) and
``--max-tolerance-mm`` (absolute tolerance coarser than that). Unnamed objects and hidden
or locked layers are reported for information only.

Every object-level finding lists the ids of all objects it concerns. Extents are given in
model units and in metres (``bounding_box_m``). ``--format issues`` writes
``bim-skills/issues@1`` JSON, one issue per object (``data.key`` = sha1 of rule and object
id) or per model-level finding, for ``bcf-workflow`` and ``qaqc-report``.

Examples::

    uv run scripts/rhino_inspect.py massing.3dm
    uv run scripts/rhino_inspect.py massing.3dm --format json > massing.json
    uv run scripts/rhino_inspect.py facade.3dm --require-key IfcClass --require-key Level
    uv run scripts/rhino_inspect.py facade.3dm --check-geometry --solid-layer "Walls" --format issues

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# Coordinates further than this from the origin (in metres) lose precision in many tools.
FAR_FROM_ORIGIN_M = 10_000.0
# Real-world units (rhino3dm.UnitSystem names). None, Unset and CustomUnits are findings.
METRES_PER_UNIT = {
    "Angstroms": 1e-10,
    "Nanometers": 1e-9,
    "Microns": 1e-6,
    "Millimeters": 0.001,
    "Centimeters": 0.01,
    "Decimeters": 0.1,
    "Meters": 1.0,
    "Dekameters": 10.0,
    "Hectometers": 100.0,
    "Kilometers": 1000.0,
    "Megameters": 1e6,
    "Gigameters": 1e9,
    "Microinches": 0.0254e-6,
    "Mils": 0.0254e-3,
    "Inches": 0.0254,
    "Feet": 0.3048,
    "Yards": 0.9144,
    "Miles": 1609.344,
    "NauticalMiles": 1852.0,
    "PrinterPoints": 0.0254 / 72,
    "PrinterPicas": 0.0254 / 6,
}


def _box(model, geometry, depth: int = 0):
    """World bounding box of one geometry; block instances get their definition's box
    moved by the instance transform (rhino3dm gives instances no box of their own)."""
    import rhino3dm

    box = geometry.GetBoundingBox(True)
    if box.IsValid or depth > 8 or type(geometry).__name__ != "InstanceReferenceGeometry":
        return box
    idef = model.InstanceDefinitions.FindId(geometry.ParentIdefId)
    if idef is None:
        return box
    union = None
    for object_id in idef.GetObjectIds():
        member = model.Objects.FindId(object_id)
        if member is None:
            continue
        inner = _box(model, member.Geometry, depth + 1)
        if inner.IsValid:
            union = inner if union is None else rhino3dm.BoundingBox.Union(union, inner)
    if union is None:
        return box
    union.Transform(geometry.Xform)
    return union


def _geometry_problem(geometry, must_be_solid: bool) -> str | None:
    """'invalid', 'open' or None for breps, extrusions and meshes; other types are skipped."""
    kind = type(geometry).__name__
    if kind not in ("Brep", "Extrusion", "Mesh"):
        return None
    if not geometry.IsValid:
        return "invalid"
    if must_be_solid:
        closed = geometry.IsClosed if kind == "Mesh" else geometry.IsSolid
        if not closed:
            return "open"
    return None


def inspect(
    path: Path,
    required_keys: list[str],
    check_geometry: bool = False,
    solid_layers: list[str] | None = None,
    max_tolerance_mm: float | None = None,
) -> dict:
    import rhino3dm

    model = rhino3dm.File3dm.Read(str(path))
    if model is None:
        raise ValueError("not a readable .3dm file")
    units = str(model.Settings.ModelUnitSystem).split(".")[-1]
    scale = METRES_PER_UNIT.get(units)

    layers = [
        {"index": layer.Index, "path": layer.FullPath, "visible": layer.IsVisible, "locked": layer.IsLocked}
        for layer in model.Layers
    ]
    per_layer: Counter[int] = Counter()
    per_type: Counter[str] = Counter()
    user_keys: Counter[str] = Counter()
    unnamed = 0
    missing: dict[str, list[str]] = {key: [] for key in required_keys}
    far: list[str] = []
    on_default: list[str] = []
    invalid: list[str] = []
    open_solids: list[str] = []
    objects: dict[str, dict] = {}  # id -> name, layer, centre in metres (for issues output)
    default_paths = ("Default", "Layer 01")
    solid_prefixes = [p.strip() for p in (solid_layers or []) if p.strip()]
    bbox = None
    block_layers: set[int] = set()  # layers used only by block definition geometry
    for obj in model.Objects:
        attrs = obj.Attributes
        geometry = obj.Geometry
        if attrs.Mode == rhino3dm.ObjectMode.InstanceDefinitionObject:
            # geometry inside a block definition, not a model object: its instances count instead
            block_layers.add(attrs.LayerIndex)
            continue
        per_layer[attrs.LayerIndex] += 1
        per_type[type(geometry).__name__] += 1
        if not attrs.Name:
            unnamed += 1
        object_id = str(attrs.ObjectId)
        layer_index = attrs.LayerIndex
        layer_path = layers[layer_index]["path"] if 0 <= layer_index < len(layers) else ""
        keys = {k for k, _ in attrs.GetUserStrings()}
        user_keys.update(keys)
        for key in required_keys:
            if key not in keys:
                missing[key].append(object_id)
        if layer_index < 0 or layer_index >= len(layers) or layer_path in default_paths:
            on_default.append(object_id)
        if check_geometry:
            must_be_solid = any(
                layer_path == pre or layer_path.startswith(pre + "::") for pre in solid_prefixes
            )
            problem = _geometry_problem(geometry, must_be_solid)
            if problem == "invalid":
                invalid.append(object_id)
            elif problem == "open":
                open_solids.append(object_id)
        box = _box(model, geometry)
        centre = None
        if box.IsValid:
            if scale:
                corners = (box.Min.X, box.Min.Y, box.Min.Z, box.Max.X, box.Max.Y, box.Max.Z)
                extent = max(abs(v) for v in corners) * scale
                if extent > FAR_FROM_ORIGIN_M:
                    far.append(object_id)
                centre = [
                    round((a + b) / 2 * scale, 3) for a, b in zip(corners[:3], corners[3:], strict=True)
                ]
            if bbox is None:
                bbox = [box.Min.X, box.Min.Y, box.Min.Z, box.Max.X, box.Max.Y, box.Max.Z]
            else:
                bbox = [
                    min(bbox[0], box.Min.X),
                    min(bbox[1], box.Min.Y),
                    min(bbox[2], box.Min.Z),
                    max(bbox[3], box.Max.X),
                    max(bbox[4], box.Max.Y),
                    max(bbox[5], box.Max.Z),
                ]
        objects[object_id] = {
            "name": attrs.Name or "",
            "layer": layer_path,
            "centre_m": centre,
            "type": type(geometry).__name__,
        }
    for layer in layers:
        layer["objects"] = per_layer.get(layer["index"], 0)

    total = sum(per_type.values())
    findings = []
    if scale is None:
        findings.append(
            {
                "rule": "units",
                "detail": f"model units are {units}; set real-world model units (e.g. Millimeters)",
            }
        )
    tolerance = model.Settings.ModelAbsoluteTolerance
    tolerance_m = tolerance * scale if scale else None
    if max_tolerance_mm is not None and tolerance_m is not None and tolerance_m * 1000 > max_tolerance_mm:
        findings.append(
            {
                "rule": "tolerance",
                "detail": f"absolute tolerance {tolerance} {units} = {tolerance_m * 1000:g} mm, "
                f"coarser than {max_tolerance_mm:g} mm",
            }
        )

    def object_finding(rule: str, ids: list[str], text: str) -> None:
        if ids:
            shown = ", ".join(ids[:5]) + (" ..." if len(ids) > 5 else "")
            findings.append({"rule": rule, "detail": f"{text}, e.g. {shown}", "count": len(ids), "ids": ids})

    object_finding(
        "large-coordinates", far, f"{len(far)} object(s) more than {FAR_FROM_ORIGIN_M:.0f} m from the origin"
    )
    object_finding("default-layer", on_default, f"{len(on_default)} object(s) on the default layer")
    leaf_empty = [
        la["path"]
        for la in layers
        if la["objects"] == 0
        and la["index"] not in block_layers
        and not any(o["path"].startswith(la["path"] + "::") for o in layers)
    ]
    if leaf_empty:
        findings.append({"rule": "empty-layers", "detail": ", ".join(leaf_empty[:10]), "layers": leaf_empty})
    for key, ids in missing.items():
        object_finding("missing-user-text", ids, f"{len(ids)}/{total} object(s) without '{key}'")
        if ids:
            findings[-1]["key"] = key
    object_finding("invalid-geometry", invalid, f"{len(invalid)} invalid brep, extrusion or mesh object(s)")
    object_finding("open-solid", open_solids, f"{len(open_solids)} open object(s) on layers that need solids")
    bbox_m = [round(v * scale, 6) for v in bbox] if bbox and scale else None
    return {
        "file": str(path),
        "units": units,
        "absolute_tolerance": tolerance,
        "absolute_tolerance_m": tolerance_m,
        "angle_tolerance_deg": model.Settings.ModelAngleToleranceDegrees,
        "objects": total,
        "unnamed_objects": unnamed,
        "by_type": dict(per_type.most_common()),
        "layers": layers,
        "blocks": [d.Name for d in model.InstanceDefinitions],
        "user_text_keys": dict(user_keys.most_common()),
        "bounding_box": [round(v, 3) for v in bbox] if bbox else None,
        "bounding_box_m": bbox_m,
        "findings": findings,
        "_objects": objects,
    }


SEVERITY = {
    "units": ("model-health", "major"),
    "tolerance": ("model-health", "minor"),
    "large-coordinates": ("geometry", "major"),
    "default-layer": ("naming", "minor"),
    "empty-layers": ("model-health", "info"),
    "missing-user-text": ("data", "major"),
    "invalid-geometry": ("geometry", "critical"),
    "open-solid": ("geometry", "major"),
}


def to_issues(info: dict) -> dict:
    model = Path(info["file"]).name
    objects = info["_objects"]
    issues = []

    def add(
        rule: str, title: str, description: str, key_parts: list[str], object_id: str | None = None
    ) -> None:
        category, severity = SEVERITY[rule]
        obj = objects.get(object_id or "", {})
        issues.append(
            {
                "id": f"RH-{len(issues) + 1:04d}",
                "title": title,
                "description": description,
                "category": category,
                "severity": severity,
                "status": "open",
                "location": obj.get("centre_m"),
                "elements": [{"guid": object_id, "ifc_class": None, "name": obj.get("name"), "model": model}]
                if object_id
                else [],
                "labels": ["rhino", rule],
                "assigned_to": None,
                "data": {
                    "key": hashlib.sha1("|".join(["rhino", rule, *key_parts]).encode()).hexdigest()[:12],
                    "rule": rule,
                    "layer": obj.get("layer"),
                },
            }
        )

    for f in info["findings"]:
        rule = f["rule"]
        if "ids" in f:
            suffix = f" '{f['key']}'" if "key" in f else ""
            for object_id in f["ids"]:
                obj = objects.get(object_id, {})
                label = obj.get("name") or object_id
                add(
                    rule,
                    f"{rule}{suffix}: {obj.get('type', 'object')} {label}",
                    f["detail"],
                    [object_id, f.get("key", "")],
                    object_id,
                )
        else:
            add(rule, f"{rule}: {model}", f["detail"], [model])
    return {
        "schema": "bim-skills/issues@1",
        "source": "programming/rhino-api/rhino_inspect",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "models": [info["file"]],
        "issues": issues,
    }


def print_table(info: dict) -> None:
    print(f"File:       {info['file']}")
    print(
        f"Units:      {info['units']}  tolerance {info['absolute_tolerance']}  "
        f"angle {info['angle_tolerance_deg']} deg"
    )
    print(
        f"Objects:    {info['objects']} ({info['unnamed_objects']} unnamed)  "
        + ", ".join(f"{k} {v}" for k, v in info["by_type"].items())
    )
    print(f"Extents:    {info['bounding_box']} {info['units']}  ({info['bounding_box_m']} m)")
    print(f"Blocks:     {len(info['blocks'])} {', '.join(info['blocks'][:10])}")
    print("User text:  " + (", ".join(f"{k} ({v})" for k, v in info["user_text_keys"].items()) or "-"))
    print("Layers:")
    for layer in info["layers"]:
        flags = ("" if layer["visible"] else " hidden") + (" locked" if layer["locked"] else "")
        print(f"  {layer['objects']:>6}  {layer['path']}{flags}")
    print(f"Findings ({len(info['findings'])}):")
    for f in info["findings"]:
        print(f"  [{f['rule']}] {f['detail']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("model", type=Path, help=".3dm file")
    parser.add_argument(
        "--require-key",
        action="append",
        default=[],
        metavar="KEY",
        help="user text key every object must have (repeatable)",
    )
    parser.add_argument(
        "--check-geometry", action="store_true", help="flag invalid breps, extrusions and meshes"
    )
    parser.add_argument(
        "--solid-layer",
        action="append",
        default=[],
        metavar="PATH",
        help="with --check-geometry: objects on this layer (full path, sub-layers included) must be closed",
    )
    parser.add_argument(
        "--max-tolerance-mm", type=float, help="flag an absolute tolerance coarser than this (e.g. 0.1)"
    )
    parser.add_argument("--format", choices=["table", "json", "issues"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.model.is_file() or args.model.suffix.lower() != ".3dm":
        print(f"error: {args.model} is not an existing .3dm file", file=sys.stderr)
        return 2
    try:
        info = inspect(
            args.model, args.require_key, args.check_geometry, args.solid_layer, args.max_tolerance_mm
        )
    except Exception as exc:  # rhino3dm raises plain RuntimeError/ValueError on bad files
        print(f"error: cannot read {args.model}: {exc}", file=sys.stderr)
        return 2
    if args.solid_layer and not args.check_geometry:
        print("warning: --solid-layer has no effect without --check-geometry", file=sys.stderr)
    paths = [la["path"] for la in info["layers"]]
    for prefix in args.solid_layer:
        if not any(p == prefix or p.startswith(prefix + "::") for p in paths):
            print(f"warning: --solid-layer {prefix!r} matches no layer", file=sys.stderr)
    if args.format == "issues":
        print(json.dumps(to_issues(info), indent=2, ensure_ascii=False))
    elif args.format == "json":
        print(json.dumps({k: v for k, v in info.items() if k != "_objects"}, indent=2, ensure_ascii=False))
    else:
        print_table(info)
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
