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
  high-float         incomplete activities with total float > 44 working days    <= 5 %
  negative-float     incomplete activities with negative total float            0
  high-duration      incomplete activities with original duration > 44 days     <= 5 %
  invalid-dates      actual dates after the data date, or forecast dates before it 0
  missed-tasks       activities planned to finish by the data date and not finished on time <= 5 %
  bei                baseline execution index: completed / planned to complete   >= 0.95
  dangling           activities whose start is not driven (no FS/SS predecessor) or
                     whose finish drives nothing (no FS/FF successor)            <= 5 %
  out-of-sequence    started activities whose FS predecessor has not finished or
                     whose SS predecessor has not started                       0
  cpli               only with --contract-finish: (critical path length + total float)
                     / critical path length, in calendar days from the data date  >= 0.95

Summary tasks, WBS summaries and level-of-effort activities are excluded; milestones are
excluded from the duration, float and dangling metrics; a milestone may lack a predecessor
(project start) or a successor (project finish), not both.

Float and duration thresholds use each activity's own calendar hours per day (XER
CALENDAR.day_hr_cnt; MSPDI MinutesPerDay); --hours-per-day overrides them. Float, dates and
durations are read from both formats (MSPDI TotalSlack and LinkLag are in tenths of a
minute; LinkLag follows LagFormat: elapsed lags are converted to working hours at the
calendar's hours per day, percent lags to that share of the predecessor's duration).
High duration uses the MSPDI Baseline 0 duration when present, else Duration (current
planned). Missed tasks and BEI use the XER Planned Finish (target_end_date) or the MSPDI
Baseline 0 finish; P6 does not export the baseline in the project's own XER, so the
planned dates must reflect the baseline for that metric to mean anything.

Examples::

    uv run scripts/schedule_check.py project.xer
    uv run scripts/schedule_check.py multi.xer --project DEMO
    uv run scripts/schedule_check.py project.xml --format json
    uv run scripts/schedule_check.py project.xer --contract-finish 2027-12-31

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
# MSPDI LagFormat: elapsed units (em, eh, ed, ew, emo) and percent (%, e%); estimated
# formats ("?") are the same codes + 32.
MSP_ELAPSED = {4, 6, 8, 10, 12}
MSP_PERCENT = {19, 20}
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


def read_xer(path: Path, project: str | None = None, default_hpd: float = 8.0) -> dict:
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
    if project:
        chosen = [p for p in projects if p.get("proj_short_name") == project]
        if not chosen:
            names = ", ".join(p.get("proj_short_name") or "?" for p in projects)
            raise ValueError(f"project {project!r} not in the XER (projects: {names})")
        proj = chosen[0]
    elif len(projects) > 1:
        names = ", ".join(p.get("proj_short_name") or "?" for p in projects)
        raise ValueError(f"the XER holds {len(projects)} projects ({names}); choose one with --project")
    else:
        proj = projects[0]
    pid = proj.get("proj_id")
    data_date = date(proj.get("last_recalc_date") or proj.get("next_data_date"))
    cal_hours = {c.get("clndr_id"): num(c.get("day_hr_cnt")) for c in tables.get("CALENDAR", [])}
    acts = []
    for t in tables["TASK"]:
        if pid and t.get("proj_id") and t.get("proj_id") != pid:
            continue
        kind = t.get("task_type", "")
        if kind in ("TT_WBS", "TT_LOE"):
            continue
        remaining = num(t.get("remain_drtn_hr_cnt"))
        acts.append(
            {
                "id": t.get("task_id"),
                "code": t.get("task_code"),
                "name": t.get("task_name"),
                "milestone": kind in ("TT_Mile", "TT_FinMile"),
                "complete": t.get("status_code") == "TK_Complete",
                "duration_h": num(t.get("target_drtn_hr_cnt")) if t.get("target_drtn_hr_cnt") else remaining,
                "float_h": num(t.get("total_float_hr_cnt")),
                "hpd": cal_hours.get(t.get("clndr_id")) or default_hpd,
                "hard": t.get("cstr_type") in HARD_P6 or t.get("cstr_type2") in HARD_P6,
                "act_start": date(t.get("act_start_date")),
                "act_end": date(t.get("act_end_date")),
                "early_start": date(t.get("early_start_date")),
                "early_end": date(t.get("early_end_date")),
                "planned_end": date(t.get("target_end_date")),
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
        "has_float": any(a["float_h"] is not None for a in acts),
    }


def iso_hours(value: str | None) -> float | None:
    m = re.fullmatch(r"-?PT(\d+(?:\.\d+)?)H(\d+(?:\.\d+)?)M(\d+(?:\.\d+)?)S", value or "")
    if not m:
        return None
    hours = float(m[1]) + float(m[2]) / 60 + float(m[3]) / 3600
    return -hours if (value or "").startswith("-") else hours


def read_msp(path: Path, default_hpd: float | None = None) -> dict:
    root = ET.parse(path).getroot()
    if (root.tag.rsplit("}", 1)[-1]) != "Project":
        raise ValueError("root element is not a Microsoft Project XML Project")
    ns = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""

    def q(tag: str) -> str:
        return f"{{{ns}}}{tag}" if ns else tag

    def text(node, tag):
        el = node.find(q(tag))
        return el.text if el is not None else None

    minutes_per_day = num(text(root, "MinutesPerDay"))
    hpd = default_hpd or (minutes_per_day / 60 if minutes_per_day else 8.0)
    acts, rels = [], []
    for t in root.iter(q("Task")):
        if text(t, "Summary") == "1" or text(t, "IsNull") == "1" or text(t, "UID") == "0":
            continue
        uid = text(t, "UID")
        slack = num(text(t, "TotalSlack"))  # tenths of a minute
        baseline_end = baseline_dur = None
        for b in t.findall(q("Baseline")):
            if text(b, "Number") in (None, "0"):
                baseline_end = date(text(b, "Finish"))
                baseline_dur = iso_hours(text(b, "Duration"))
        acts.append(
            {
                "id": uid,
                "code": text(t, "ID"),
                "name": text(t, "Name"),
                "milestone": text(t, "Milestone") == "1",
                "complete": (num(text(t, "PercentComplete")) or 0) >= 100,
                "duration_h": baseline_dur if baseline_dur is not None else iso_hours(text(t, "Duration")),
                "current_h": iso_hours(text(t, "Duration")),
                "float_h": slack / 600 if slack is not None else None,
                "hpd": hpd,
                "hard": text(t, "ConstraintType") in HARD_MSP,
                "act_start": date(text(t, "ActualStart")),
                "act_end": date(text(t, "ActualFinish")),
                "early_start": date(text(t, "Start")),
                "early_end": date(text(t, "Finish")),
                "planned_end": baseline_end,
            }
        )
        for link in t.findall(q("PredecessorLink")):
            lag = num(text(link, "LinkLag")) or 0.0  # tenths of minutes, or tenths of a percent
            lag_format = int(num(text(link, "LagFormat")) or 7)
            if lag_format >= 35:
                lag_format -= 32  # estimated
            rel = {
                "pred": text(link, "PredecessorUID"),
                "succ": uid,
                "type": MSP_LINK.get(text(link, "Type") or "1", "FS"),
                "lag_h": lag / 600,
            }
            if lag_format in MSP_PERCENT:
                rel["lag_pct"] = lag / 10
            elif lag_format in MSP_ELAPSED:
                rel["lag_h"] = lag / 600 * hpd / 24  # elapsed hours -> working hours
            rels.append(rel)
    ids = {a["id"] for a in acts}
    rels = [r for r in rels if r["pred"] in ids]
    current = {a["id"]: a.pop("current_h") for a in acts}
    for r in rels:
        if "lag_pct" in r:  # share of the predecessor's (current) duration
            pct = r.pop("lag_pct")
            r["lag_h"] = pct / 100 * (current.get(r["pred"]) or 0.0)
            r["lag_sign"] = (pct > 0) - (pct < 0)  # still a lag or lead on a zero-length predecessor
    return {
        "format": "MSPDI",
        "project": text(root, "Name") or text(root, "Title"),
        "data_date": date(text(root, "StatusDate")),
        "activities": acts,
        "relationships": rels,
        "has_float": any(a["float_h"] is not None for a in acts),
    }


def metric(name, count, base, limit, *, percent=True, at_least=False, examples=(), value=None):
    if value is None:
        value = round(100 * count / base, 1) if percent and base else (count if not percent else 0.0)
    ok = value >= limit if at_least else value <= limit
    return {
        "metric": name,
        "count": count,
        "of": base,
        "value": value,
        "unit": "%" if percent else ("ratio" if name == "bei" else "count"),
        "threshold": f"{'>=' if at_least else '<='} {limit}",
        "pass": ok,
        "examples": list(examples)[:5],
    }


def evaluate(
    s: dict, hpd_override: float | None = None, contract_finish: datetime | None = None
) -> list[dict]:
    acts = s["activities"]
    by_id = {a["id"]: a for a in acts}
    open_acts = [a for a in acts if not a["complete"]]
    tasks = [a for a in open_acts if not a["milestone"]]
    rels = s["relationships"]
    preds = {r["succ"] for r in rels}
    succs = {r["pred"] for r in rels}
    label = lambda a: f"{a['code']} {a['name']}"  # noqa: E731
    day = lambda a: hpd_override or a["hpd"] or 8.0  # noqa: E731
    out = []
    # a milestone may open (no predecessor) or close (no successor) the network
    no_logic = [
        a
        for a in open_acts
        if (a["id"] not in preds and a["id"] not in succs)
        or (not a["milestone"] and (a["id"] not in preds or a["id"] not in succs))
    ]
    out.append(metric("missing-logic", len(no_logic), len(open_acts), 5, examples=map(label, no_logic)))
    sign = lambda r: r.get("lag_sign", (r["lag_h"] > 0) - (r["lag_h"] < 0))  # noqa: E731
    out.append(metric("leads", sum(sign(r) < 0 for r in rels), len(rels), 0, percent=False))
    out.append(metric("lags", sum(sign(r) > 0 for r in rels), len(rels), 5))
    out.append(
        metric("relationship-types", sum(r["type"] == "FS" for r in rels), len(rels), 90, at_least=True)
    )
    hard = [a for a in open_acts if a["hard"]]
    out.append(metric("hard-constraints", len(hard), len(open_acts), 5, examples=map(label, hard)))
    if s["has_float"]:
        hi = [a for a in tasks if (a["float_h"] or 0) > LIMIT_DAYS * day(a)]
        neg = [a for a in open_acts if (a["float_h"] or 0) < 0]
        out.append(metric("high-float", len(hi), len(tasks), 5, examples=map(label, hi)))
        out.append(
            metric("negative-float", len(neg), len(open_acts), 0, percent=False, examples=map(label, neg))
        )
    long = [a for a in tasks if (a["duration_h"] or 0) > LIMIT_DAYS * day(a)]
    out.append(metric("high-duration", len(long), len(tasks), 5, examples=map(label, long)))
    dd = s["data_date"]
    if dd:

        def invalid(a: dict) -> bool:
            if any(d and d > dd for d in (a["act_start"], a["act_end"])):
                return True  # actuals in the future
            if a["complete"]:
                return False
            if not a["act_start"] and a["early_start"] and a["early_start"] < dd:
                return True  # not started but forecast to start in the past
            return bool(a["early_end"] and a["early_end"] < dd)  # forecast to finish in the past

        bad = [a for a in acts if invalid(a)]
        out.append(metric("invalid-dates", len(bad), len(acts), 0, percent=False, examples=map(label, bad)))
        due = [a for a in acts if a["planned_end"] and a["planned_end"] <= dd]
        if due:
            missed = [a for a in due if not a["act_end"] or a["act_end"] > a["planned_end"]]
            done = [a for a in acts if a["complete"] or a["act_end"]]
            out.append(metric("missed-tasks", len(missed), len(due), 5, examples=map(label, missed)))
            bei = round(len(done) / len(due), 2)
            out.append(metric("bei", len(done), len(due), 0.95, at_least=True, value=bei))
        else:
            print(
                "warning: no planned or baseline finish on or before the data date; "
                "missed-tasks and BEI skipped (export the baseline or planned dates)",
                file=sys.stderr,
            )
    # dangling: start not driven by FS/SS, or finish not driving through FS/FF
    in_types: dict[str, set[str]] = {}
    out_types: dict[str, set[str]] = {}
    for r in rels:
        in_types.setdefault(r["succ"], set()).add(r["type"])
        out_types.setdefault(r["pred"], set()).add(r["type"])
    dangling = [
        a
        for a in tasks
        if (a["id"] in in_types and not in_types[a["id"]] & {"FS", "SS"} and not a["act_start"])
        or (a["id"] in out_types and not out_types[a["id"]] & {"FS", "FF"})
    ]
    out.append(metric("dangling", len(dangling), len(tasks), 5, examples=map(label, dangling)))

    def out_of_seq(r: dict) -> bool:
        pred, succ = by_id[r["pred"]], by_id[r["succ"]]
        if not succ["act_start"]:
            return False
        if r["type"] == "FS":
            return not (pred["complete"] or pred["act_end"])
        if r["type"] == "SS":
            return not pred["act_start"]
        return False

    oos = [r for r in rels if r["succ"] in by_id and r["pred"] in by_id and out_of_seq(r)]
    out.append(
        metric(
            "out-of-sequence",
            len(oos),
            len(rels),
            0,
            percent=False,
            examples=(f"{label(by_id[r['pred']])} -> {label(by_id[r['succ']])} ({r['type']})" for r in oos),
        )
    )
    if contract_finish:
        out.extend(cpli(s, contract_finish))
    return out


def cpli(s: dict, contract_finish: datetime) -> list[dict]:
    """Critical path length index in calendar days from the data date to the forecast finish."""
    finishes = [a["early_end"] for a in s["activities"] if a["early_end"]]
    dd = s["data_date"]
    if not finishes or not dd:
        print("warning: no data date or forecast finish dates; cpli skipped", file=sys.stderr)
        return []
    finish = max(finishes)
    length = (finish.date() - dd.date()).days
    if length <= 0:
        print("warning: forecast finish is not after the data date; cpli skipped", file=sys.stderr)
        return []
    float_days = (contract_finish.date() - finish.date()).days
    value = round((length + float_days) / length, 2)
    result = metric("cpli", 0, 0, 0.95, at_least=True, value=value)
    result.update(count=float_days, of=length, unit="ratio")
    result["examples"] = [f"forecast finish {finish:%Y-%m-%d}, contract finish {contract_finish:%Y-%m-%d}"]
    return [result]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("schedule", type=Path, help=".xer (Primavera P6) or .xml (Microsoft Project MSPDI)")
    parser.add_argument(
        "--hours-per-day",
        type=float,
        default=None,
        help="override the calendar hours per day (default: each activity's calendar, else 8)",
    )
    parser.add_argument("--project", help="XER project short name (required when the XER holds several)")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    parser.add_argument(
        "--contract-finish", help="contract completion date YYYY-MM-DD: adds the CPLI metric (calendar days)"
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.schedule.is_file():
        print(f"error: {args.schedule} not found", file=sys.stderr)
        return 2
    if args.hours_per_day is not None and args.hours_per_day <= 0:
        print("error: --hours-per-day must be positive", file=sys.stderr)
        return 2
    contract_finish = None
    if args.contract_finish:
        try:
            contract_finish = datetime.strptime(args.contract_finish, "%Y-%m-%d")
        except ValueError:
            print("error: --contract-finish must be YYYY-MM-DD", file=sys.stderr)
            return 2
    try:
        if args.schedule.suffix.lower() == ".xer":
            s = read_xer(args.schedule, args.project, args.hours_per_day or 8.0)
        else:
            s = read_msp(args.schedule, args.hours_per_day)
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"error: cannot read {args.schedule}: {exc}", file=sys.stderr)
        return 2
    if not s["activities"]:
        print(f"warning: no activities to check in {args.schedule}", file=sys.stderr)
    if not s["has_float"]:
        print("warning: no total float stored; high-float and negative-float skipped", file=sys.stderr)
    if not s["data_date"]:
        print("warning: no data date / status date; date metrics skipped", file=sys.stderr)
    results = evaluate(s, args.hours_per_day, contract_finish)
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
