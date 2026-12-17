# /// script
# requires-python = ">=3.10"
# ///
"""Compare two schedules (Primavera P6 XER or Microsoft Project MSPDI XML) after a
conversion or between two updates.

Reports, for source and target: activity, milestone and relationship counts, relationships
by type, constraints by type, project start and finish, data date; then activities missing
on either side and matched activities whose start, finish or total float differ by more
than --tolerance-days.

Activities are matched by --match:
  code  P6 Activity ID (task_code) / Microsoft Project ID; use when IDs survived the move
  name  activity name; use when IDs were renumbered. Names used more than once on a side
        are not paired: they are warned about and listed as unmatched

Constraints use one vocabulary for both formats (the Microsoft Project names): P6 Start
On and Mandatory Start both count as must-start-on, as a conversion maps them (likewise
Finish On / Mandatory Finish). The P6 secondary constraint (cstr_type2) is counted too.

Examples::

    uv run scripts/schedule_compare.py source.xer converted.xml
    uv run scripts/schedule_compare.py upd06.xer upd07.xer --match code --format json

Exit codes: 0 no differences, 1 differences found, 2 usage or read error. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

# One vocabulary for both formats, so a correct P6 <-> MSPDI conversion compares equal.
P6_CONSTRAINT = {
    "CS_MSO": "must-start-on",
    "CS_MANDSTART": "must-start-on",
    "CS_MEO": "must-finish-on",
    "CS_MANDFIN": "must-finish-on",
    "CS_MSOA": "start-no-earlier-than",
    "CS_MSOB": "start-no-later-than",
    "CS_MEOA": "finish-no-earlier-than",
    "CS_MEOB": "finish-no-later-than",
    "CS_ALAP": "as-late-as-possible",
}
MSP_CONSTRAINT = {
    "1": "as-late-as-possible",
    "2": "must-start-on",
    "3": "must-finish-on",
    "4": "start-no-earlier-than",
    "5": "start-no-later-than",
    "6": "finish-no-earlier-than",
    "7": "finish-no-later-than",
}
MSP_LINK = {"0": "FF", "1": "FS", "2": "SF", "3": "SS"}


def num(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def date(value: str | None) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value[:19] if "T" in value else value, fmt)
        except ValueError:
            continue
    return None


def read_xer(path: Path, project: str | None) -> dict:
    tables: dict[str, list[dict]] = {}
    current, fields = None, []
    with path.open(encoding="cp1252", errors="replace") as fh:
        for line in fh:
            parts = line.rstrip("\r\n").split("\t")
            if parts[0] == "%T":
                current = parts[1]
                tables[current] = []
            elif parts[0] == "%F":
                fields = parts[1:]
            elif parts[0] == "%R" and current:
                tables[current].append(dict(zip(fields, parts[1:], strict=False)))
    if "TASK" not in tables:
        raise ValueError("no TASK table: not a P6 XER export")
    projects = tables.get("PROJECT") or [{}]
    names = ", ".join(p.get("proj_short_name") or "?" for p in projects)
    if project:
        projects = [p for p in projects if p.get("proj_short_name") == project]
        if not projects:
            raise ValueError(f"project {project!r} not in the XER (projects: {names})")
    elif len(projects) > 1:
        raise ValueError(f"the XER holds several projects ({names}); choose one with --project")
    proj = projects[0]
    pid = proj.get("proj_id")
    cal_hours = {c.get("clndr_id"): num(c.get("day_hr_cnt")) for c in tables.get("CALENDAR", [])}
    acts = []
    for t in tables["TASK"]:
        if (pid and t.get("proj_id") and t.get("proj_id") != pid) or t.get("task_type") == "TT_WBS":
            continue
        tf = num(t.get("total_float_hr_cnt"))
        hpd = cal_hours.get(t.get("clndr_id")) or 8.0
        acts.append(
            {
                "id": t.get("task_id"),
                "code": t.get("task_code"),
                "name": t.get("task_name"),
                "milestone": t.get("task_type") in ("TT_Mile", "TT_FinMile"),
                "start": date(
                    t.get("act_start_date") or t.get("early_start_date") or t.get("target_start_date")
                ),
                "finish": date(t.get("act_end_date") or t.get("early_end_date") or t.get("target_end_date")),
                "float_days": tf / hpd if tf is not None else None,
                "constraints": [
                    P6_CONSTRAINT.get(c, c) for c in (t.get("cstr_type"), t.get("cstr_type2")) if c
                ],
            }
        )
    ids = {a["id"] for a in acts}
    rels = [
        (r.get("pred_task_id"), r.get("task_id"), (r.get("pred_type") or "")[3:])
        for r in tables.get("TASKPRED", [])
        if r.get("task_id") in ids and r.get("pred_task_id") in ids
    ]
    dd = date(proj.get("last_recalc_date") or proj.get("next_data_date"))
    return {"format": "XER", "data_date": dd, "activities": acts, "relationships": rels}


def read_msp(path: Path) -> dict:
    root = ET.parse(path).getroot()
    if root.tag.rsplit("}", 1)[-1] != "Project":
        raise ValueError("root element is not a Microsoft Project XML Project")
    ns = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""

    def q(tag: str) -> str:
        return f"{{{ns}}}{tag}" if ns else tag

    def text(node, tag):
        el = node.find(q(tag))
        return el.text if el is not None else None

    mpd = num(text(root, "MinutesPerDay")) or 480.0
    acts, rels = [], []
    for t in root.iter(q("Task")):
        if text(t, "Summary") == "1" or text(t, "IsNull") == "1" or text(t, "UID") == "0":
            continue
        uid = text(t, "UID")
        slack = num(text(t, "TotalSlack"))  # tenths of a minute
        acts.append(
            {
                "id": uid,
                "code": text(t, "ID"),
                "name": text(t, "Name"),
                "milestone": text(t, "Milestone") == "1",
                "start": date(text(t, "ActualStart") or text(t, "Start")),
                "finish": date(text(t, "ActualFinish") or text(t, "Finish")),
                "float_days": slack / 10 / mpd if slack is not None else None,
                "constraints": [c for c in [MSP_CONSTRAINT.get(text(t, "ConstraintType") or "0")] if c],
            }
        )
        for link in t.findall(q("PredecessorLink")):
            rels.append((text(link, "PredecessorUID"), uid, MSP_LINK.get(text(link, "Type") or "1", "FS")))
    ids = {a["id"] for a in acts}
    rels = [r for r in rels if r[0] in ids]
    return {
        "format": "MSPDI",
        "data_date": date(text(root, "StatusDate")),
        "activities": acts,
        "relationships": rels,
    }


def read(path: Path, project: str | None) -> dict:
    return read_xer(path, project) if path.suffix.lower() == ".xer" else read_msp(path)


def summary(s: dict) -> dict:
    acts = s["activities"]
    starts = [a["start"] for a in acts if a["start"]]
    finishes = [a["finish"] for a in acts if a["finish"]]
    iso = lambda d: d.isoformat(sep=" ", timespec="minutes") if d else None  # noqa: E731
    return {
        "format": s["format"],
        "activities": len(acts),
        "milestones": sum(a["milestone"] for a in acts),
        "relationships": len(s["relationships"]),
        "relationship_types": dict(sorted(Counter(r[2] for r in s["relationships"]).items())),
        "constraints": dict(sorted(Counter(c for a in acts for c in a["constraints"]).items())),
        "start": iso(min(starts) if starts else None),
        "finish": iso(max(finishes) if finishes else None),
        "data_date": iso(s["data_date"]),
    }


def compare(a: dict, b: dict, key: str, tol: float) -> dict:
    def index(s: dict) -> tuple[dict, list[str]]:
        counts = Counter(act[key] for act in s["activities"])
        dupes = sorted(str(k) for k, n in counts.items() if n > 1)
        return {act[key]: act for act in s["activities"] if counts[act[key]] == 1}, dupes

    (ia, dupes_a), (ib, dupes_b) = index(a), index(b)
    for side, dupes in (("source", dupes_a), ("target", dupes_b)):
        if dupes:
            print(
                f"warning: {len(dupes)} {key}(s) used more than once in the {side}, not paired: "
                + ", ".join(dupes[:10]),
                file=sys.stderr,
            )
    diffs = []
    for k in ia.keys() & ib.keys():
        x, y = ia[k], ib[k]
        row = {"key": k, "name": x["name"]}
        for field in ("start", "finish"):
            if x[field] and y[field]:
                delta = (y[field] - x[field]).total_seconds() / 86400
                if abs(delta) > tol:
                    row[f"{field}_days"] = round(delta, 2)
            elif bool(x[field]) != bool(y[field]):
                row[f"{field}_days"] = "missing"
        if x["float_days"] is not None and y["float_days"] is not None:
            delta = y["float_days"] - x["float_days"]
            if abs(delta) > tol:
                row["float_days"] = round(delta, 2)
        if len(row) > 2:
            diffs.append(row)
    sa, sb = summary(a), summary(b)
    totals = [
        f
        for f in (
            "activities",
            "milestones",
            "relationships",
            "relationship_types",
            "constraints",
            "start",
            "finish",
            "data_date",
        )
        if sa[f] != sb[f]
    ]
    return {
        "source": sa,
        "target": sb,
        "totals_differ": totals,
        "only_in_source": sorted(str(k) for k in ia.keys() - ib.keys() if str(k) not in dupes_b),
        "only_in_target": sorted(str(k) for k in ib.keys() - ia.keys() if str(k) not in dupes_a),
        "unmatched_duplicates": sorted(set(dupes_a) | set(dupes_b)),
        "differences": sorted(diffs, key=lambda r: str(r["key"])),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path, help="source schedule (.xer or MSPDI .xml)")
    parser.add_argument("target", type=Path, help="target schedule (.xer or MSPDI .xml)")
    parser.add_argument("--match", choices=["code", "name"], default="code", help="how to pair activities")
    parser.add_argument(
        "--tolerance-days", type=float, default=1.0, help="report differences above this (days)"
    )
    parser.add_argument("--project", help="XER project short name when an XER holds several")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    schedules = []
    for path in (args.source, args.target):
        if not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
        try:
            schedules.append(read(path, args.project))
        except (OSError, ET.ParseError, ValueError) as exc:
            print(f"error: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        if not schedules[-1]["activities"]:
            print(f"warning: no activities in {path}", file=sys.stderr)
    result = compare(*schedules, args.match, args.tolerance_days)
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        sa, sb = result["source"], result["target"]
        print(f"{'':<20} {'source':<28} target")
        for field in sa:
            mark = "  *" if field in result["totals_differ"] else ""
            print(f"{field:<20} {sa[field]!s:<28} {sb[field]!s}{mark}")
        for side in ("only_in_source", "only_in_target", "unmatched_duplicates"):
            if result[side]:
                print(f"{side.replace('_', ' ')}: {len(result[side])}: {', '.join(result[side][:20])}")
        print(f"activities differing by more than {args.tolerance_days} day(s): {len(result['differences'])}")
        for row in result["differences"][:50]:
            details = ", ".join(f"{k} {v}" for k, v in row.items() if k not in ("key", "name"))
            print(f"  {row['key']} {row['name']}: {details}")
    found = (
        result["totals_differ"]
        or result["only_in_source"]
        or result["only_in_target"]
        or result["unmatched_duplicates"]
        or result["differences"]
    )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
