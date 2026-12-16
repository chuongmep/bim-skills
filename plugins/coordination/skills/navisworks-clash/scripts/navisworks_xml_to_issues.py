# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Convert a Navisworks Clash Detective XML report to bim-skills issues JSON.

Export the report in Navisworks: Clash Detective > Report tab > Report Format "XML",
tick the contents you need (at least Clash Point, Item Path, Status, Distance) and
Write Report. Then::

    uv run scripts/navisworks_xml_to_issues.py report.xml --output clashes.json
    uv run scripts/navisworks_xml_to_issues.py report.xml --status new active --format table

The parser is deliberately tolerant: Autodesk does not publish the XML schema and the
exact element set depends on the Navisworks version and on the report options. It reads
``exchange > batchtest > clashtests > clashtest > clashresults > clashresult`` (also
results nested inside ``clashgroup``) and looks up each value by tag name, so missing
optional elements simply leave fields empty.

Exit codes: 0 no clashes, 1 clashes converted, 2 usage or input error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

# Navisworks result status -> issues JSON status.
STATUS_MAP = {
    "new": "open",
    "active": "open",
    "reviewed": "in-progress",
    "approved": "closed",
    "resolved": "resolved",
}
# Navisworks test types -> severity used when no penetration distance is available.
TYPE_SEVERITY = {"hard": "major", "hard (conservative)": "major", "clearance": "minor", "duplicates": "major"}
GUID_KEYS = ("ifcguid", "ifc guid", "globalid", "guid", "item guid", "authoring guid")


def _local(tag: str) -> str:
    """Tag name without namespace, lower case."""
    return tag.rsplit("}", 1)[-1].lower()


def _child(el: ET.Element | None, name: str) -> ET.Element | None:
    if el is None:
        return None
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _children(el: ET.Element | None, name: str) -> list[ET.Element]:
    return [] if el is None else [c for c in el if _local(c.tag) == name]


def _text(el: ET.Element | None, name: str) -> str | None:
    c = _child(el, name)
    if c is None or c.text is None:
        return None
    return c.text.strip() or None


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def _attr(el: ET.Element, *names: str) -> str | None:
    lower = {k.lower(): v for k, v in el.attrib.items()}
    for n in names:
        if n in lower:
            return lower[n]
    return None


def _pairs(container: ET.Element | None, item: str) -> dict[str, str]:
    """Read <item><name>..</name><value>..</value></item> lists into a dict."""
    out: dict[str, str] = {}
    for it in _children(container, item):
        name, value = _text(it, "name"), _text(it, "value")
        if name:
            out[name] = value or ""
    return out


def parse_object(obj: ET.Element) -> dict[str, Any]:
    attributes = {}
    for oa in _children(obj, "objectattribute"):
        name, value = _text(oa, "name"), _text(oa, "value")
        if name:
            attributes[name] = value or ""
    tags = _pairs(_child(obj, "smarttags"), "smarttag")
    path = [n.text.strip() for n in _children(_child(obj, "pathlink"), "node") if n.text and n.text.strip()]
    merged = {**attributes, **tags}
    guid = next((v for k, v in merged.items() if k.lower() in GUID_KEYS and v), None)
    name = tags.get("Item Name") or (path[-1] if path else None)
    ifc_class = tags.get("Item Type") or tags.get("IFC Entity") or None
    model = path[1] if len(path) > 1 else (path[0] if path else None)
    return {
        "guid": guid,
        "ifc_class": ifc_class,
        "name": name,
        "model": model,
        "element_id": attributes.get("Element ID") or tags.get("Element ID"),
        "layer": _text(obj, "layer"),
        "path": path,
        "properties": merged,
    }


def _clash_point(result: ET.Element) -> list[float] | None:
    cp = _child(result, "clashpoint")
    pos = _child(cp, "pos3f") if cp is not None else None
    if pos is None:
        return None
    xyz = [_float(_attr(pos, k)) for k in ("x", "y", "z")]
    return None if any(v is None for v in xyz) else [float(v) for v in xyz]  # type: ignore[arg-type]


def _created(result: ET.Element) -> str | None:
    date = _child(_child(result, "createddate"), "date")
    if date is None:
        return None
    try:
        parts = [int(_attr(date, k) or 0) for k in ("year", "month", "day", "hour", "minute", "second")]
        return dt.datetime(*parts).isoformat()  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def iter_results(test: ET.Element):
    """Yield (result element, group name) for plain and grouped clash results."""
    for container in _children(test, "clashresults"):
        for el in container:
            tag = _local(el.tag)
            if tag == "clashresult":
                yield el, None
            elif tag == "clashgroup":
                group = _attr(el, "name")
                for sub in _children(el, "clashresults"):
                    for res in _children(sub, "clashresult"):
                        yield res, group


def parse_report(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise ValueError(f"cannot parse {path}: {exc}") from exc
    if _local(root.tag) != "exchange":
        raise ValueError(f"{path}: root element is <{_local(root.tag)}>, expected <exchange>")
    units = _attr(root, "units") or "m"
    meta = {"file": _attr(root, "filename"), "units": units}
    rows: list[dict[str, Any]] = []
    for batch in root.iter():
        if _local(batch.tag) != "clashtest":
            continue
        test_name = _attr(batch, "name") or "clash test"
        test_type = (_attr(batch, "test_type") or "").lower()
        tolerance = _float(_attr(batch, "tolerance"))
        for res, group in iter_results(batch):
            status_raw = (_attr(res, "status") or _text(res, "resultstatus") or "new").lower()
            rows.append(
                {
                    "test": test_name,
                    "test_type": test_type,
                    "tolerance": tolerance,
                    "name": _attr(res, "name"),
                    "guid": _attr(res, "guid"),
                    "status": status_raw,
                    "distance": _float(_attr(res, "distance")),
                    "description": _text(res, "description"),
                    "grid": _text(res, "gridlocation"),
                    "assigned_to": _text(res, "assignedto"),
                    "approved_by": _text(res, "approvedby"),
                    "image": _attr(res, "href"),
                    "created": _created(res),
                    "group": group,
                    "point": _clash_point(res),
                    "objects": [
                        parse_object(o) for o in _children(_child(res, "clashobjects"), "clashobject")
                    ],
                }
            )
    return meta, rows


def to_issues(meta: dict[str, Any], rows: list[dict[str, Any]], source_name: str) -> dict[str, Any]:
    scale = {"m": 1.0, "mm": 0.001, "cm": 0.01, "ft": 0.3048, "in": 0.0254}.get(
        str(meta["units"]).lower(), 1.0
    )
    issues = []
    for n, r in enumerate(rows, 1):
        dist = r["distance"]
        if r["test_type"].startswith("hard") and dist is not None:
            depth = abs(dist) * scale
            severity = "critical" if depth >= 0.1 else "major" if depth >= 0.025 else "minor"
        else:
            severity = TYPE_SEVERITY.get(r["test_type"], "major")
        objects = r["objects"]
        names = [f"{o['ifc_class'] or 'Item'} {o['name'] or o['element_id'] or '?'}" for o in objects]
        point = [round(v * scale, 4) for v in r["point"]] if r["point"] else None
        issues.append(
            {
                "id": f"NW-{n:04d}",
                "title": f"{r['test']}: {r['name'] or 'Clash'} - "
                + (" x ".join(names) if names else "no objects"),
                "description": " | ".join(
                    x
                    for x in (
                        r["description"],
                        f"distance {dist * scale:.3f} m" if dist is not None else None,
                        f"grid {r['grid']}" if r["grid"] else None,
                        f"group {r['group']}" if r["group"] else None,
                    )
                    if x
                ),
                "category": "clash",
                "severity": severity,
                "status": STATUS_MAP.get(r["status"], "open"),
                "location": point,
                "elements": [
                    {
                        "guid": o["guid"],
                        "ifc_class": o["ifc_class"],
                        "name": o["name"],
                        "model": o["model"],
                        "element_id": o["element_id"],
                    }
                    for o in objects
                ],
                "labels": [r["test"]] + ([r["group"]] if r["group"] else []),
                "assigned_to": r["assigned_to"],
                "data": {
                    "test": r["test"],
                    "mode": r["test_type"],
                    "navisworks_status": r["status"],
                    "navisworks_guid": r["guid"],
                    "distance": dist * scale if dist is not None else None,
                    "grid": r["grid"],
                    "group": r["group"],
                    "image": r["image"],
                    "created": r["created"],
                    "key": r["guid"] or f"{r['test']}/{r['name']}",
                },
            }
        )
    return {
        "schema": "bim-skills/issues@1",
        "source": "coordination/navisworks-clash",
        "generated": dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "models": [meta["file"] or source_name],
        "issues": issues,
    }


def to_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No clash results in the report."
    counts: dict[tuple[str, str], int] = {}
    for r in rows:
        counts[(r["test"], r["status"])] = counts.get((r["test"], r["status"]), 0) + 1
    tests = sorted({t for t, _ in counts})
    statuses = ["new", "active", "reviewed", "approved", "resolved"]
    statuses += sorted({s for _, s in counts} - set(statuses))
    head = ["test", *statuses, "total"]
    lines = []
    for t in tests:
        vals = [counts.get((t, s), 0) for s in statuses]
        lines.append([t, *map(str, vals), str(sum(vals))])
    widths = [max(len(x) for x in col) for col in zip(head, *lines, strict=False)]
    fmt = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=False))  # noqa: E731
    return "\n".join([fmt(head), fmt(["-" * w for w in widths]), *map(fmt, lines)])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Convert a Navisworks Clash Detective XML report to issues JSON.")
    p.add_argument("report", type=Path, help="XML report exported from Clash Detective")
    p.add_argument(
        "--status", nargs="*", help="keep only these Navisworks statuses (new active reviewed ...)"
    )
    p.add_argument("--test", nargs="*", help="keep only these clash test names")
    p.add_argument("--format", choices=("issues", "table"), default="issues")
    p.add_argument("--output", type=Path, help="write to this file instead of stdout")
    args = p.parse_args(argv)

    if not args.report.is_file():
        print(f"error: report not found: {args.report}", file=sys.stderr)
        return 2
    try:
        meta, rows = parse_report(args.report)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.status:
        keep = {s.lower() for s in args.status}
        rows = [r for r in rows if r["status"] in keep]
    if args.test:
        rows = [r for r in rows if r["test"] in set(args.test)]

    text = (
        to_table(rows)
        if args.format == "table"
        else json.dumps(to_issues(meta, rows, args.report.name), indent=2)
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"wrote {len(rows)} clash result(s) to {args.output}", file=sys.stderr)
    else:
        print(text)
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
