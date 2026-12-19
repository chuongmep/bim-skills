# /// script
# requires-python = ">=3.10"
# ///
"""Mass haul ordinates, balance points and haul from cut and fill areas along an alignment.

Reads a CSV with columns ``station,cut_area,fill_area`` (end areas of the cross sections, as
in a section volume report; extra columns are ignored). Volumes between stations are average
end area x distance. Per interval:

  cut_usable   cut bank volume x --cut-usable (share of cut that is suitable fill)
  fill_bank    fill compacted volume x --fill-factor (bank volume needed per compacted volume)
  ordinate     running sum of cut_usable - fill_bank: the mass haul (Bruckner) curve;
               rising = surplus cut, falling = fill being fed

Reports the balance points (where the ordinate returns to the start value; linear
interpolation between stations), the final ordinate (positive = surplus to spoil, negative =
borrow to import), and for each balanced stretch the volume moved (sum of the rises of the
absolute ordinate, so every peak counts), the haul (area under the curve, volume x distance)
and the average haul distance = haul / volume. A last stretch that does not return to zero is
"unbalanced": its surplus or import is reported, without haul, because the distance to the
tip or borrow pit is not in the data. With --free-haul F each balanced stretch gets an
overhaul estimate volume x max(0, average haul - F): an average-haul approximation, not the
free-haul chord method many contracts define, so check the method in the contract before
using it for payment.

Not modelled: haul across the balance points of the curve (borrow and waste sites, haul
roads), unsuitable material other than --cut-usable, the prismoidal and curvature
corrections of average end area, and stage sequencing.

Examples::

    uv run scripts/mass_haul.py sections.csv
    uv run scripts/mass_haul.py sections.csv --fill-factor 1.15 --cut-usable 0.9 --free-haul 300
    uv run scripts/mass_haul.py sections.csv --output ordinates.csv --format json

Units: stations in the alignment's unit, areas in that unit squared, volumes in that unit
cubed (m, m2, m3 for metric data); haul in volume x distance.

Exit codes: 0 computed, 2 usage or input error (missing columns, stations not increasing).
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import sys
from pathlib import Path


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: cannot decode the CSV")


def read_sections(path: Path) -> list[tuple[float, float, float]]:
    rows = list(csv.DictReader(io.StringIO(read_text(path))))
    if not rows:
        raise ValueError(f"{path}: no rows")
    cols = {c.strip().lower(): c for c in rows[0] if c}
    missing = {"station", "cut_area", "fill_area"} - set(cols)
    if missing:
        raise ValueError(f"{path}: missing column(s) {', '.join(sorted(missing))}")
    out, blank = [], 0
    for n, row in enumerate(rows, start=2):
        cells = [(row[cols[k]] or "").strip() for k in ("station", "cut_area", "fill_area")]
        if not cells[0]:
            raise ValueError(f"{path}: line {n}: no station")
        blank += cells.count("")
        try:
            values = tuple(float(c or 0) for c in cells)
        except ValueError:
            raise ValueError(f"{path}: line {n}: not a number") from None
        if not all(map(math.isfinite, values)):
            raise ValueError(f"{path}: line {n}: not a finite number")
        out.append(values)
    if blank:
        print(f"warning: {blank} blank area cell(s) read as 0", file=sys.stderr)
    for (a, *_), (b, *_) in zip(out, out[1:], strict=False):
        if b <= a:
            raise ValueError(f"{path}: stations must increase ({a} then {b})")
    if any(c < 0 or f < 0 for _, c, f in out):
        raise ValueError(f"{path}: areas must not be negative")
    return out


def mass_haul(
    sections: list[tuple[float, float, float]], fill_factor: float = 1.0, cut_usable: float = 1.0
) -> list[dict]:
    rows = [{"station": sections[0][0], "cut": 0.0, "fill": 0.0, "ordinate": 0.0}]
    total = gross = 0.0
    for (s1, c1, f1), (s2, c2, f2) in zip(sections, sections[1:], strict=False):
        d = s2 - s1
        cut = (c1 + c2) / 2 * d * cut_usable
        fill = (f1 + f2) / 2 * d * fill_factor
        total += cut - fill
        gross += cut + fill
        if abs(total) <= 1e-9 * gross:  # float residue of a balanced line
            total = 0.0
        rows.append({"station": s2, "cut": cut, "fill": fill, "ordinate": total})
    return rows


def stretches(rows: list[dict], free_haul: float | None) -> tuple[list[float], list[dict]]:
    """Balance points and the stretches between them.

    A balanced stretch leaves zero and returns to it: volume moved, haul and average haul. The
    last stretch may end away from zero: it is unbalanced and gets no haul.
    """
    curve = [(rows[0]["station"], rows[0]["ordinate"])]
    for r in rows[1:]:
        (s1, y1), (s2, y2) = curve[-1], (r["station"], r["ordinate"])
        if y1 * y2 < 0:  # the curve crosses zero between the two stations
            curve.append((s1 + (s2 - s1) * y1 / (y1 - y2), 0.0))
        curve.append((s2, y2))
    points: list[float] = []
    out = []
    pts = curve[:1]
    for p in curve[1:]:
        pts.append(p)
        if p[1] != 0 and p is not curve[-1]:
            continue
        if any(y for _, y in pts):  # a part without cut or fill is not a stretch
            out.append(stretch(pts, free_haul))
            if p[1] == 0 and p is not curve[-1]:
                points.append(p[0])
        pts = [p]
    return points, out


def stretch(pts: list[tuple[float, float]], free_haul: float | None) -> dict:
    """One stretch of the curve that starts at zero and stays on one side of it."""
    final = pts[-1][1]
    item = {
        "from": round(pts[0][0], 3),
        "to": round(pts[-1][0], 3),
        "balanced": final == 0,
        "direction": "forward" if any(y > 0 for _, y in pts) else "back",
        "unbalanced_volume": round(final, 3),
        "volume": None,
        "haul": None,
        "average_haul": None,
    }
    if free_haul is not None:
        item["overhaul_estimate"] = None
    if final != 0:
        return item
    pairs = list(zip(pts, pts[1:], strict=False))
    volume = sum(max(0.0, abs(y2) - abs(y1)) for (_, y1), (_, y2) in pairs)
    haul = sum(abs(y1 + y2) / 2 * (x2 - x1) for (x1, y1), (x2, y2) in pairs)
    avg = haul / volume
    item.update(volume=round(volume, 3), haul=round(haul, 3), average_haul=round(avg, 3))
    if free_haul is not None:
        item["overhaul_estimate"] = round(volume * max(0.0, avg - free_haul), 3)
    return item


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sections", type=Path, help="CSV with station,cut_area,fill_area")
    parser.add_argument(
        "--fill-factor", type=float, default=1.0, help="bank volume per compacted fill (e.g. 1.15)"
    )
    parser.add_argument("--cut-usable", type=float, default=1.0, help="share of cut usable as fill (0-1)")
    parser.add_argument("--free-haul", type=float, help="free-haul distance, for the overhaul estimate")
    parser.add_argument("--max-gap", type=float, help="warn where sections are further apart than this")
    parser.add_argument("--output", type=Path, help="CSV of station, cut, fill, ordinate for plotting")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.fill_factor <= 0 or not 0 < args.cut_usable <= 1:
        print("error: --fill-factor must be positive and --cut-usable in (0, 1]", file=sys.stderr)
        return 2
    if args.free_haul is not None and args.free_haul < 0:
        print("error: --free-haul must not be negative", file=sys.stderr)
        return 2
    if not args.sections.is_file():
        print(f"error: {args.sections} not found", file=sys.stderr)
        return 2
    try:
        sections = read_sections(args.sections)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if len(sections) < 2:
        print("error: at least two sections are needed", file=sys.stderr)
        return 2
    if args.max_gap:
        for (a, *_), (b, *_) in zip(sections, sections[1:], strict=False):
            if b - a > args.max_gap:
                print(f"warning: sections {a} and {b} are {b - a:g} apart", file=sys.stderr)
    rows = mass_haul(sections, args.fill_factor, args.cut_usable)
    points, parts = stretches(rows, args.free_haul)
    final = rows[-1]["ordinate"]
    result = {
        "sections": len(sections),
        "fill_factor": args.fill_factor,
        "cut_usable": args.cut_usable,
        "cut_usable_total": round(sum(r["cut"] for r in rows), 3),
        "fill_bank_total": round(sum(r["fill"] for r in rows), 3),
        "final_ordinate": round(final, 3),
        "outcome": "surplus to spoil" if final > 0 else ("import (borrow)" if final < 0 else "balanced"),
        "balance_points": [round(p, 3) for p in points],
        "stretches": parts,
        "method": "average end area; balanced stretches: haul = area under the mass curve, "
        "overhaul = average-haul estimate",
    }
    if args.output:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh, lineterminator="\n")
                w.writerow(["station", "cut_usable", "fill_bank", "ordinate"])
                w.writerows(
                    (r["station"], round(r["cut"], 3), round(r["fill"], 3), round(r["ordinate"], 3))
                    for r in rows
                )
        except OSError as exc:
            print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
            return 2
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"{len(sections)} sections, {sections[0][0]} to {sections[-1][0]}")
        print(f"  cut usable (bank)   {result['cut_usable_total']:>14,.3f}")
        print(f"  fill (bank needed)  {result['fill_bank_total']:>14,.3f}")
        print(f"  final ordinate      {final:>14,.3f}  ({result['outcome']})")
        print(f"  balance points      {', '.join(f'{p:,.3f}' for p in points) or 'none'}")
        for p in parts:
            if not p["balanced"]:
                what = "surplus to spoil" if p["unbalanced_volume"] > 0 else "to import"
                print(
                    f"  {p['from']:>10,.3f} - {p['to']:<10,.3f} unbalanced: "
                    f"{abs(p['unbalanced_volume']):,.1f} {what}, no haul computed"
                )
                continue
            extra = f", overhaul ~{p['overhaul_estimate']:,.1f}" if "overhaul_estimate" in p else ""
            print(
                f"  {p['from']:>10,.3f} - {p['to']:<10,.3f} {p['direction']:<7} volume {p['volume']:,.1f}, "
                f"haul {p['haul']:,.1f}, average {p['average_haul']:,.1f}{extra}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
