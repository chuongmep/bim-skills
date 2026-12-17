# /// script
# requires-python = ">=3.10"
# dependencies = ["rhino3dm>=8.17,<10"]
# ///
"""Inspect a Rhino .3dm file without Rhino: units, tolerance, layers, objects, blocks, user text.

Uses rhino3dm (openNURBS), so it runs on any machine. Use it to check a model before
handing it to Revit, IFC or Speckle. Findings: model units missing or custom, objects far
from the origin (X, Y or Z; block instances through their definition), objects on the
default layer, empty leaf layers, and (with ``--require-key``) objects missing user text
such as ``IfcClass``. Unnamed objects and hidden or locked layers are reported for
information only.

Examples::

    uv run scripts/rhino_inspect.py massing.3dm
    uv run scripts/rhino_inspect.py massing.3dm --format json > massing.json
    uv run scripts/rhino_inspect.py facade.3dm --require-key IfcClass --require-key Level

Exit codes: 0 no findings, 1 findings, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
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


def inspect(path: Path, required_keys: list[str]) -> dict:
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
    missing = {key: 0 for key in required_keys}
    examples: dict[str, list[str]] = {key: [] for key in required_keys}
    far = 0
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
        keys = {k for k, _ in attrs.GetUserStrings()}
        user_keys.update(keys)
        for key in required_keys:
            if key not in keys:
                missing[key] += 1
                if len(examples[key]) < 5:
                    examples[key].append(str(getattr(obj, "Id", None) or attrs.ObjectId))
        box = _box(model, geometry)
        if box.IsValid:
            if scale:
                corners = (box.Min.X, box.Min.Y, box.Min.Z, box.Max.X, box.Max.Y, box.Max.Z)
                extent = max(abs(v) for v in corners) * scale
                far += extent > FAR_FROM_ORIGIN_M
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
    if far:
        findings.append(
            {
                "rule": "large-coordinates",
                "detail": f"{far} object(s) more than {FAR_FROM_ORIGIN_M:.0f} m from the origin",
            }
        )
    default_objects = sum(
        n
        for idx, n in per_layer.items()
        if idx < 0 or idx >= len(layers) or layers[idx]["path"] in ("Default", "Layer 01")
    )
    if default_objects:
        findings.append(
            {"rule": "default-layer", "detail": f"{default_objects} object(s) on the default layer"}
        )
    leaf_empty = [
        la["path"]
        for la in layers
        if la["objects"] == 0
        and la["index"] not in block_layers
        and not any(o["path"].startswith(la["path"] + "::") for o in layers)
    ]
    if leaf_empty:
        findings.append({"rule": "empty-layers", "detail": ", ".join(leaf_empty[:10])})
    for key, count in missing.items():
        if count:
            findings.append(
                {
                    "rule": "missing-user-text",
                    "detail": f"{count}/{total} object(s) without '{key}', e.g. {', '.join(examples[key])}",
                }
            )
    return {
        "file": str(path),
        "units": units,
        "absolute_tolerance": model.Settings.ModelAbsoluteTolerance,
        "angle_tolerance_deg": model.Settings.ModelAngleToleranceDegrees,
        "objects": total,
        "unnamed_objects": unnamed,
        "by_type": dict(per_type.most_common()),
        "layers": layers,
        "blocks": [d.Name for d in model.InstanceDefinitions],
        "user_text_keys": dict(user_keys.most_common()),
        "bounding_box": [round(v, 3) for v in bbox] if bbox else None,
        "findings": findings,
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
    print(f"Extents:    {info['bounding_box']}")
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
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.model.is_file() or args.model.suffix.lower() != ".3dm":
        print(f"error: {args.model} is not an existing .3dm file", file=sys.stderr)
        return 2
    try:
        info = inspect(args.model, args.require_key)
    except Exception as exc:  # rhino3dm raises plain RuntimeError/ValueError on bad files
        print(f"error: cannot read {args.model}: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        print(json.dumps(info, indent=2, ensure_ascii=False))
    else:
        print_table(info)
    return 1 if info["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
