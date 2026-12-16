# /// script
# requires-python = ">=3.10"
# ///
"""Check a CPM schedule from Primavera P6 (XER) or Microsoft Project (MSPDI XML) against
DCMA 14-point style metrics.

Metrics (common thresholds; agree yours in the contract or the schedule specification):

  missing-logic      incomplete activities without a predecessor or successor   <= 5 %
  leads              relationships with a negative lag                          0
  lags               relationships with a positive lag                          <= 5 %
  relationship-types share of finish-to-start relationships                     >= 90 %
  hard-constraints   incomplete activities with hard constraints                <= 5 %
  high-float         incomplete activities with total float > 44 working days    <= 5 %   (XER)
  negative-float     incomplete activities with negative total float            0        (XER)
  high-duration      incomplete activities with remaining duration > 44 days     <= 5 %
  invalid-dates      actual dates after the data date, or forecast dates before it 0      (XER)

Summary tasks, WBS summaries and level-of-effort activities are excluded; milestones are
excluded from the duration and float metrics; a milestone may lack a predecessor
(project start) or a successor (project finish), not both. Durations convert with --hours-per-day.

Examples::

    uv run scripts/schedule_check.py project.xer
    uv run scripts/schedule_check.py project.xml --hours-per-day 8 --format json

Exit codes: 0 all metrics pass, 1 some fail, 2 usage or read error. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

# P6 constraint codes; MS Project ConstraintType numbers
HARD_P6 = {"CS_MSO", "CS_MEO", "CS_MSOB", "CS_MEOB", "CS_MANDSTART", "CS_MANDFIN"}
HARD_MSP = {"2", "3", "5", "7"}  # must start on, must finish on, start no later than, finish no later than
MSP_LINK = {"0": "FF", "1": "FS", "2": "SF", "3": "SS"}
LIMIT_DAYS = 44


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


def read_xer(path: Path) -> dict:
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
    proj = (tables.get("PROJECT") or [{}])[0]
    data_date = date(proj.get("last_recalc_date") or proj.get("next_data_date"))
    acts = []
    for t in tables["TASK"]:
        kind = t.get("task_type", "")
        if kind in ("TT_WBS", "TT_LOE"):
            continue
        acts.append(
            {
                "id": t.get("task_id"),
                "code": t.get("task_code"),
                "name": t.get("task_name"),
                "milestone": kind in ("TT_Mile", "TT_FinMile"),
                "complete": t.get("status_code") == "TK_Complete",
                "remaining_h": num(t.get("remain_drtn_hr_cnt")),
                "float_h": num(t.get("total_float_hr_cnt")),
                "hard": t.get("cstr_type") in HARD_P6 or t.get("cstr_type2") in HARD_P6,
                "act_start": date(t.get("act_start_date")),
                "act_end": date(t.get("act_end_date")),
                "early_start": date(t.get("early_start_date")),
                "early_end": date(t.get("early_end_date")),
            }
        )
    ids = {a["id"] for a in acts}
    rels = [
        {
            "pred": r.get("pred_task_id"),
            "succ": r.get("task_id"),
            "type": (r.get("pred_type") or "")[3:],
            "lag_h": num(r.get("lag_hr_cnt")) or 0.0,
        }
        for r in tables.get("TASKPRED", [])
        if r.get("task_id") in ids and r.get("pred_task_id") in ids
    ]
    return {
        "format": "XER",
        "project": proj.get("proj_short_name"),
        "data_date": data_date,
        "activities": acts,
        "relationships": rels,
        "has_float": True,
    }


def iso_hours(value: str | None) -> float | None:
    m = re.fullmatch(r"PT(\d+(?:\.\d+)?)H(\d+(?:\.\d+)?)M(\d+(?:\.\d+)?)S", value or "")
    return float(m[1]) + float(m[2]) / 60 + float(m[3]) / 3600 if m else None


def read_msp(path: Path) -> dict:
    root = ET.parse(path).getroot()
    ns = {"p": root.tag[1:].split("}")[0]} if root.tag.startswith("{") else {"p": ""}
    q = (lambda tag: f"p:{tag}") if ns["p"] else (lambda tag: tag)

    def text(node, tag):
        el = node.find(q(tag), ns)
        return el.text if el is not None else None

    if (root.tag.rsplit("}", 1)[-1]) != "Project":
        raise ValueError("root element is not a Microsoft Project XML Project")
    acts, rels = [], []
    for t in root.iter(f"{{{ns['p']}}}Task" if ns["p"] else "Task"):
        if text(t, "Summary") == "1" or text(t, "IsNull") == "1" or text(t, "UID") == "0":
            continue
        uid = text(t, "UID")
        remaining = iso_hours(text(t, "RemainingDuration")) or iso_hours(text(t, "Duration"))
        acts.append(
            {
                "id": uid,
                "code": text(t, "ID"),
                "name": text(t, "Name"),
                "milestone": text(t, "Milestone") == "1",
                "complete": (num(text(t, "PercentComplete")) or 0) >= 100,
                "remaining_h": remaining,
                "float_h": None,
                "hard": text(t, "ConstraintType") in HARD_MSP,
                "act_start": None,
                "act_end": None,
                "early_start": None,
                "early_end": None,
            }
        )
        for link in t.findall(q("PredecessorLink"), ns):
            lag = num(text(link, "LinkLag")) or 0.0  # tenths of minutes
            rels.append(
                {
                    "pred": text(link, "PredecessorUID"),
                    "succ": uid,
                    "type": MSP_LINK.get(text(link, "Type") or "1", "FS"),
                    "lag_h": lag / 600,
                }
            )
    ids = {a["id"] for a in acts}
    rels = [r for r in rels if r["pred"] in ids]
    return {
        "format": "MSPDI",
        "project": text(root, "Name") or text(root, "Title"),
        "data_date": date(text(root, "StatusDate")),
        "activities": acts,
        "relationships": rels,
        "has_float": False,
    }


def metric(name, count, base, limit, *, percent=True, at_least=False, examples=()):
    value = round(100 * count / base, 1) if percent and base else (count if not percent else 0.0)
    ok = value >= limit if at_least else value <= limit
    return {
        "metric": name,
        "count": count,
        "of": base,
        "value": value,
        "unit": "%" if percent else "count",
        "threshold": f"{'>=' if at_least else '<='} {limit}",
        "pass": ok,
        "examples": list(examples)[:5],
    }


def evaluate(s: dict, hpd: float) -> list[dict]:
    open_acts = [a for a in s["activities"] if not a["complete"]]
    tasks = [a for a in open_acts if not a["milestone"]]
    preds = {r["succ"] for r in s["relationships"]}
    succs = {r["pred"] for r in s["relationships"]}
    rels = s["relationships"]
    label = lambda a: f"{a['code']} {a['name']}"  # noqa: E731
    out = []
    # a milestone may open (no predecessor) or close (no successor) the network
    no_logic = [
        a
        for a in open_acts
        if (a["id"] not in preds and a["id"] not in succs)
        or (not a["milestone"] and (a["id"] not in preds or a["id"] not in succs))
    ]
    out.append(metric("missing-logic", len(no_logic), len(open_acts), 5, examples=map(label, no_logic)))
    out.append(metric("leads", sum(r["lag_h"] < 0 for r in rels), len(rels), 0, percent=False))
    out.append(metric("lags", sum(r["lag_h"] > 0 for r in rels), len(rels), 5))
    out.append(
        metric("relationship-types", sum(r["type"] == "FS" for r in rels), len(rels), 90, at_least=True)
    )
    hard = [a for a in open_acts if a["hard"]]
    out.append(metric("hard-constraints", len(hard), len(open_acts), 5, examples=map(label, hard)))
    if s["has_float"]:
        hi = [a for a in tasks if (a["float_h"] or 0) > LIMIT_DAYS * hpd]
        neg = [a for a in open_acts if (a["float_h"] or 0) < 0]
        out.append(metric("high-float", len(hi), len(tasks), 5, examples=map(label, hi)))
        out.append(
            metric("negative-float", len(neg), len(open_acts), 0, percent=False, examples=map(label, neg))
        )
    long = [a for a in tasks if (a["remaining_h"] or 0) > LIMIT_DAYS * hpd]
    out.append(metric("high-duration", len(long), len(tasks), 5, examples=map(label, long)))
    dd = s["data_date"]
    if dd and s["format"] == "XER":

        def invalid(a: dict) -> bool:
            if any(d and d > dd for d in (a["act_start"], a["act_end"])):
                return True  # actuals in the future
            if a["complete"]:
                return False
            if not a["act_start"] and a["early_start"] and a["early_start"] < dd:
                return True  # not started but forecast to start in the past
            return bool(a["early_end"] and a["early_end"] < dd)  # forecast to finish in the past

        bad = [a for a in s["activities"] if invalid(a)]
        out.append(
            metric(
                "invalid-dates", len(bad), len(s["activities"]), 0, percent=False, examples=map(label, bad)
            )
        )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("schedule", type=Path, help=".xer (Primavera P6) or .xml (Microsoft Project MSPDI)")
    parser.add_argument("--hours-per-day", type=float, default=8.0)
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if not args.schedule.is_file():
        print(f"error: {args.schedule} not found", file=sys.stderr)
        return 2
    try:
        s = read_xer(args.schedule) if args.schedule.suffix.lower() == ".xer" else read_msp(args.schedule)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"error: cannot read {args.schedule}: {exc}", file=sys.stderr)
        return 2
    results = evaluate(s, args.hours_per_day)
    if args.format == "json":
        print(
            json.dumps(
                {
                    "format": s["format"],
                    "project": s["project"],
                    "data_date": s["data_date"].isoformat() if s["data_date"] else None,
                    "activities": len(s["activities"]),
                    "relationships": len(s["relationships"]),
                    "metrics": results,
                },
                indent=2,
            )
        )
    else:
        print(
            f"{args.schedule} ({s['format']}): {len(s['activities'])} activities, "
            f"{len(s['relationships'])} relationships, data date {s['data_date']}"
        )
        for r in results:
            mark = "PASS" if r["pass"] else "FAIL"
            print(
                f"  {mark}  {r['metric']:<19} {r['value']}{'%' if r['unit'] == '%' else ''} "
                f"({r['count']} of {r['of']}, threshold {r['threshold']})"
            )
            for e in r["examples"] if not r["pass"] else []:
                print(f"          {e}")
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
