# /// script
# requires-python = ">=3.10"
# ///
"""Cut and fill volumes between two TIN surfaces in LandXML (existing and design).

Both surfaces are sampled on a square grid (``--cell``); in each cell where both exist the
height difference times the cell area is added to cut (design below existing) or fill
(design above existing). Smaller cells give more precise results; compare with the
TIN-to-TIN volume of your civil software. Optional factors convert bank volumes:
``--swell`` (loose volume of cut to haul) and ``--fill-factor`` (bank volume needed per
compacted fill volume).

Examples::

    uv run scripts/cut_fill.py existing.xml design.xml --cell 1.0
    uv run scripts/cut_fill.py site.xml site.xml --existing-surface EG --design-surface FG --swell 1.25

Exit codes: 0 computed, 1 the surfaces do not overlap, 2 usage or read error.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class Tin:
    def __init__(self, points: dict[str, tuple[float, float, float]], faces: list[tuple[str, str, str]]):
        self.tris = [(points[a], points[b], points[c]) for a, b, c in faces]
        xs = [p[0] for p in points.values()]
        ys = [p[1] for p in points.values()]
        self.bbox = (min(xs), min(ys), max(xs), max(ys))
        span = max(self.bbox[2] - self.bbox[0], self.bbox[3] - self.bbox[1]) or 1.0
        self.bucket = span / max(1, int(math.sqrt(len(self.tris)) or 1))
        self.index: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, (p, q, r) in enumerate(self.tris):
            x0, x1 = min(p[0], q[0], r[0]), max(p[0], q[0], r[0])
            y0, y1 = min(p[1], q[1], r[1]), max(p[1], q[1], r[1])
            for bx in range(self._b(x0, 0), self._b(x1, 0) + 1):
                for by in range(self._b(y0, 1), self._b(y1, 1) + 1):
                    self.index[(bx, by)].append(i)

    def _b(self, v: float, axis: int) -> int:
        return int((v - self.bbox[axis]) // self.bucket)

    def z(self, x: float, y: float) -> float | None:
        for i in self.index.get((self._b(x, 0), self._b(y, 1)), []):
            (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = self.tris[i]
            det = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
            if det == 0:
                continue
            a = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / det
            b = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / det
            c = 1 - a - b
            if min(a, b, c) >= -1e-9:
                return a * z1 + b * z2 + c * z3
        return None


def load_surface(path: Path, name: str | None) -> tuple[str, Tin]:
    root = ET.parse(path).getroot()
    if local(root.tag) != "LandXML":
        raise ValueError(f"{path}: root element is not LandXML")
    surfaces = [s for s in root.iter() if local(s.tag) == "Surface"]
    if name:
        surfaces = [s for s in surfaces if s.get("name") == name]
    if not surfaces:
        raise ValueError(f"{path}: surface {name or '(any)'} not found")
    s = surfaces[0]
    points, faces = {}, []
    for el in s.iter():
        tag = local(el.tag)
        if tag == "P":
            a, b, c = (float(v) for v in (el.text or "").split()[:3])
            points[el.get("id")] = (b, a, c)  # LandXML order is northing easting elevation
        elif tag == "F" and el.get("i") != "1":
            ids = (el.text or "").split()[:3]
            if len(ids) == 3:
                faces.append(tuple(ids))
    if not faces:
        raise ValueError(f"{path}: surface {s.get('name')} has no faces")
    return s.get("name") or "(unnamed)", Tin(points, faces)


def volumes(eg: Tin, fg: Tin, cell: float) -> dict:
    x0, y0 = max(eg.bbox[0], fg.bbox[0]), max(eg.bbox[1], fg.bbox[1])
    x1, y1 = min(eg.bbox[2], fg.bbox[2]), min(eg.bbox[3], fg.bbox[3])
    cut = fill = area = 0.0
    if x1 <= x0 or y1 <= y0:
        return {"cut": 0.0, "fill": 0.0, "area": 0.0}
    nx, ny = max(1, round((x1 - x0) / cell)), max(1, round((y1 - y0) / cell))
    dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
    for i in range(nx):
        x = x0 + (i + 0.5) * dx
        for j in range(ny):
            y = y0 + (j + 0.5) * dy
            z_eg, z_fg = eg.z(x, y), fg.z(x, y)
            if z_eg is None or z_fg is None:
                continue
            d = (z_fg - z_eg) * dx * dy
            area += dx * dy
            if d > 0:
                fill += d
            else:
                cut -= d
    return {"cut": cut, "fill": fill, "area": area}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("existing", type=Path)
    parser.add_argument("design", type=Path)
    parser.add_argument("--existing-surface", help="surface name in the existing file (default: first)")
    parser.add_argument("--design-surface", help="surface name in the design file (default: first)")
    parser.add_argument("--cell", type=float, default=1.0, help="grid cell size in file units (default 1.0)")
    parser.add_argument("--swell", type=float, default=1.0, help="loose/bank factor for cut (e.g. 1.25)")
    parser.add_argument(
        "--fill-factor", type=float, default=1.0, help="bank volume per compacted fill (e.g. 1.1)"
    )
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if args.cell <= 0:
        print("error: --cell must be positive", file=sys.stderr)
        return 2
    try:
        eg_name, eg = load_surface(args.existing, args.existing_surface)
        fg_name, fg = load_surface(args.design, args.design_surface)
    except (OSError, ET.ParseError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    v = volumes(eg, fg, args.cell)
    result = {
        "existing": eg_name,
        "design": fg_name,
        "cell": args.cell,
        "area": round(v["area"], 3),
        "cut_bank": round(v["cut"], 3),
        "fill_compacted": round(v["fill"], 3),
        "net": round(v["fill"] - v["cut"], 3),
        "cut_loose": round(v["cut"] * args.swell, 3),
        "fill_bank_needed": round(v["fill"] * args.fill_factor, 3),
    }
    result["balance"] = round(result["cut_bank"] - result["fill_bank_needed"], 3)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"{eg_name} -> {fg_name}, cell {args.cell}, compared area {result['area']}")
        print(f"  cut (bank)          {result['cut_bank']:>14,.3f}")
        print(f"  fill (compacted)    {result['fill_compacted']:>14,.3f}")
        print(f"  cut (loose, haul)   {result['cut_loose']:>14,.3f}")
        print(f"  fill (bank needed)  {result['fill_bank_needed']:>14,.3f}")
        print(f"  balance (+ surplus) {result['balance']:>14,.3f}")
    return 0 if v["area"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
