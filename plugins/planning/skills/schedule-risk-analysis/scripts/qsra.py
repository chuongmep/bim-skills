# /// script
# requires-python = ">=3.10"
# ///
"""Run a quantitative schedule risk analysis (Monte Carlo) on a Primavera P6 XER or
Microsoft Project MSPDI XML schedule and report P10/P50/P80/P90 finish dates, the chance of
meeting a target, and how often each activity is critical.

Each iteration samples every open activity's remaining duration from a triangular
distribution, optionally adds risk events (probability x impact on an activity), and runs
a forward and backward pass (the same CPM approximation as cpm_calc.py in
scheduling-fundamentals: working days from the data date, FS/SS/FF/SF with lags, completed
work dropped except for the part of its lags still running, in-progress work starting at the
data date with links into it ignored, no constraints, no holidays). Codes are P6 Activity
IDs; for MSPDI they are Unique IDs (UID), not row numbers, so a CSV stays valid when rows move.
The finish is the latest open-end activity (one with no successor) unless --finish names
a milestone; a finish on the --target date counts as meeting it.

Duration ranges:
  --ranges ranges.csv   columns: code, min, most_likely, max, as working days of remaining
                        duration, or as factors of it when the header says
                        min_factor, ml_factor, max_factor
  --default-range L,M,H factors for activities not in the CSV (default 1,1,1 = no
                        uncertainty; a common starting point is 0.95,1.0,1.25)
Risk events:
  --risks risks.csv     columns: id, code, probability (0-1), min, most_likely, max (days
                        added to the activity's duration when the risk occurs). Rows with
                        one id are one event: it hits all of its activities or none in an
                        iteration (one probability), with an impact sampled per row

Limits: durations are sampled independently (no correlation), which narrows the spread;
add correlation by widening ranges of related work or run a full tool (see SKILL.md).
Results are only as good as the logic: fix open ends and hard constraints first.

Examples::

    uv run scripts/qsra.py update07.xer --default-range 0.95,1,1.25 --iterations 2000
    uv run scripts/qsra.py update07.xer --ranges ranges.csv --risks risks.csv --target 2027-12-31
    uv run scripts/qsra.py project.xml --ranges ranges.csv --format json --seed 7

Exit codes: 0 done, 2 usage or read error (including a logic loop). Standard library only.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import random
import re
import sys
import unicodedata
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

HARD_P6 = {"CS_MSO", "CS_MEO", "CS_MSOB", "CS_MEOB", "CS_MANDSTART", "CS_MANDFIN"}
HARD_MSP = {"2", "3", "5", "7"}
MSP_LINK = {"0": "FF", "1": "FS", "2": "SF", "3": "SS"}
EPS = 1e-6


def num(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"cannot read the number {value!r} (decimal point expected)") from exc


def date(value: str | None) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(value[:19] if "T" in value else value, fmt)
        except ValueError:
            continue
    raise ValueError(f"cannot read the date {value!r} (YYYY-MM-DD HH:MM expected)")


def read_text(path: Path) -> str:
    """UTF-8 (with or without BOM), UTF-16 with BOM, else cp1252; NFC-normalised."""
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16")
    elif raw.startswith(b"\xef\xbb\xbf"):
        text = raw[3:].decode("utf-8")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
    return unicodedata.normalize("NFC", text)


def read_xer(path: Path, project: str | None) -> dict:
    tables: dict[str, list[dict]] = {}
    current, fields = None, []
    for line in read_text(path).splitlines():
        parts = line.split("\t")
        if parts[0] == "%T" and len(parts) > 1:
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
        if (pid and t.get("proj_id") and t.get("proj_id") != pid) or t.get("task_type") in (
            "TT_WBS",
            "TT_LOE",
        ):
            continue
        hpd = cal_hours.get(t.get("clndr_id")) or 8.0
        rem = num(t.get("remain_drtn_hr_cnt"))
        if rem is None:
            rem = num(t.get("target_drtn_hr_cnt")) or 0.0
        acts.append(
            {
                "id": t.get("task_id"),
                "code": t.get("task_code"),
                "name": t.get("task_name"),
                "milestone": t.get("task_type") in ("TT_Mile", "TT_FinMile"),
                "complete": t.get("status_code") == "TK_Complete",
                "started": bool(t.get("act_start_date")) or t.get("status_code") == "TK_Active",
                "days": rem / hpd,
                "hpd": hpd,
                "hard": t.get("cstr_type") in HARD_P6 or t.get("cstr_type2") in HARD_P6,
                "tool_finish": date(t.get("early_end_date")),
                "act_start": date(t.get("act_start_date")),
                "act_end": date(t.get("act_end_date")),
            }
        )
    by_id = {a["id"]: a for a in acts}
    rels = [
        {
            "pred": r.get("pred_task_id"),
            "succ": r.get("task_id"),
            "type": (r.get("pred_type") or "PR_FS")[3:],
            "lag": (num(r.get("lag_hr_cnt")) or 0.0) / by_id[r.get("pred_task_id")]["hpd"],
        }
        for r in tables.get("TASKPRED", [])
        if r.get("task_id") in by_id and r.get("pred_task_id") in by_id
    ]
    dd = date(proj.get("last_recalc_date") or proj.get("next_data_date"))
    return {"format": "XER", "data_date": dd, "activities": acts, "relationships": rels}


def iso_hours(value: str | None) -> float | None:
    if value is None or not value.strip():
        return None
    part = r"(\d+(?:\.\d+)?)"
    m = re.fullmatch(rf"(-?)P(?:{part}D)?(?:T(?:{part}H)?(?:{part}M)?(?:{part}S)?)?", value.strip())
    if not m or not any(m.groups()[1:]):
        raise ValueError(f"cannot read the duration {value!r} (PT8H0M0S expected)")
    days, hours, minutes, seconds = (float(x or 0) for x in m.groups()[1:])
    total = days * 24 + hours + minutes / 60 + seconds / 3600
    return -total if m[1] else total


def read_msp(path: Path, workweek: int = 5) -> dict:
    root = ET.parse(path).getroot()
    if root.tag.rsplit("}", 1)[-1] != "Project":
        raise ValueError("root element is not a Microsoft Project XML Project")
    ns = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""

    def q(tag: str) -> str:
        return f"{{{ns}}}{tag}" if ns else tag

    def text(node, tag):
        el = node.find(q(tag))
        if el is None or el.text is None:
            return None
        return unicodedata.normalize("NFC", el.text)

    hpd = (num(text(root, "MinutesPerDay")) or 480.0) / 60
    acts, rels = [], []
    for t in root.iter(q("Task")):
        if text(t, "Summary") == "1" or text(t, "IsNull") == "1" or text(t, "UID") == "0":
            continue
        if text(t, "Active") == "0":
            continue  # inactive tasks do not schedule
        uid = text(t, "UID")
        pct = num(text(t, "PercentComplete")) or 0.0
        rem = iso_hours(text(t, "RemainingDuration"))
        if rem is None:
            rem = (iso_hours(text(t, "Duration")) or 0.0) * (1 - pct / 100)
        acts.append(
            {
                "id": uid,
                "code": uid,  # Unique ID survives row moves; ID renumbers between updates
                "name": text(t, "Name"),
                "milestone": text(t, "Milestone") == "1",
                "complete": pct >= 100,
                "started": bool(text(t, "ActualStart")),
                "days": rem / hpd,
                "hpd": hpd,
                "hard": text(t, "ConstraintType") in HARD_MSP,
                "tool_finish": date(text(t, "Finish")),
                "total_days": (iso_hours(text(t, "Duration")) or 0.0) / hpd,
                "act_start": date(text(t, "ActualStart")),
                "act_end": date(text(t, "ActualFinish")),
            }
        )
        for link in t.findall(q("PredecessorLink")):
            lag_format = int(num(text(link, "LagFormat")) or 7) % 32  # +32 marks an estimated lag
            raw = num(text(link, "LinkLag")) or 0.0
            lag, lag_share = raw / 600 / hpd, None  # tenths of a minute -> days
            if lag_format in (4, 6, 8, 10, 12):
                lag = raw / 600 / 24 * workweek / 7  # elapsed time -> calendar days -> working days
            elif lag_format in (19, 20):
                lag, lag_share = 0.0, raw / 100  # percent of the predecessor's duration
            rels.append(
                {
                    "pred": text(link, "PredecessorUID"),
                    "succ": uid,
                    "type": MSP_LINK.get(text(link, "Type") or "1", "FS"),
                    "lag": lag,
                    "lag_share": lag_share,
                }
            )
    by_id = {a["id"]: a for a in acts}
    rels = [r for r in rels if r["pred"] in by_id]
    for r in rels:
        share = r.pop("lag_share")
        if share is not None:
            r["lag"] = share * by_id[r["pred"]]["total_days"]
    return {
        "format": "MSPDI",
        "data_date": date(text(root, "StatusDate")),
        "activities": acts,
        "relationships": rels,
    }


def read(path: Path, project: str | None, workweek: int = 5) -> dict:
    return read_xer(path, project) if path.suffix.lower() == ".xer" else read_msp(path, workweek)


def day_used(moment: datetime, workweek: int) -> float:
    """Share of that day's shift already gone: 0 up to 09:00 or on a day off, 1 from 16:00."""
    if moment.weekday() >= workweek:
        return 0.0
    return min(max((moment.hour + moment.minute / 60 - 9) / 7, 0.0), 1.0)


def workdays_between(start: datetime, end: datetime, workweek: int) -> float:
    if start > end:
        return -workdays_between(end, start, workweek)
    count = sum(
        (start + timedelta(days=n)).weekday() < workweek for n in range((end.date() - start.date()).days)
    )
    return count + day_used(end, workweek) - day_used(start, workweek)


def hold_for_lags(s: dict, acts: dict, workweek: int) -> None:
    """Hold open activities back by the lag still running after a completed predecessor.

    The lag counts from the actual finish (FS, FF) or actual start (SS, SF). Sets floor_start
    and floor_finish (working days after the data date) on the activities, and lists the lags
    in s["remaining_lags"]; those without an actual date or data date go to s["unknown_lags"].
    """
    every = {a["id"]: a for a in s["activities"]}
    for a in acts.values():
        a["floor_start"], a["floor_finish"] = 0.0, 0.0
    s["remaining_lags"], s["unknown_lags"] = [], []
    for r in s["relationships"]:
        succ = acts.get(r["succ"])
        if r["pred"] in acts or succ is None or succ["started"] or r["lag"] <= EPS:
            continue
        pred = every[r["pred"]]
        actual = pred["act_start"] if r["type"] in ("SS", "SF") else pred["act_end"]
        if not actual or not s["data_date"]:
            s["unknown_lags"].append(f"{pred['code']}->{succ['code']}")
            continue
        left = r["lag"] - workdays_between(actual, s["data_date"], workweek)
        if left > EPS:
            side = "floor_finish" if r["type"] in ("FF", "SF") else "floor_start"
            succ[side] = max(succ[side], left)
            s["remaining_lags"].append(
                {"pred": pred["code"], "succ": succ["code"], "type": r["type"], "days": round(left, 2)}
            )


def network(s: dict, workweek: int = 5) -> tuple[dict, list[dict], list[str]]:
    """Open activities, the links between them and a topological order (ValueError on a loop)."""
    acts = {a["id"]: a for a in s["activities"] if not a["complete"]}
    hold_for_lags(s, acts, workweek)
    rels = [r for r in s["relationships"] if r["pred"] in acts and r["succ"] in acts]
    indeg = {i: 0 for i in acts}
    out: dict[str, list[dict]] = {i: [] for i in acts}
    for r in rels:
        indeg[r["succ"]] += 1
        out[r["pred"]].append(r)
    queue = deque(sorted(i for i, n in indeg.items() if n == 0))
    order = []
    while queue:
        i = queue.popleft()
        order.append(i)
        for r in out[i]:
            indeg[r["succ"]] -= 1
            if indeg[r["succ"]] == 0:
                queue.append(r["succ"])
    if len(order) != len(acts):
        loop = sorted(acts[i]["code"] or i for i, n in indeg.items() if n > 0)[:10]
        raise ValueError("logic loop through " + ", ".join(map(str, loop)))
    return acts, rels, order


def end_candidates(acts: dict, rels: list[dict]) -> list[str]:
    """Open activities with no successor: the project's finish candidates.

    A dangling activity that has only an SS/FF successor is not an open end; its finish
    does not drive the project. With several open ends the latest of them is the finish.
    An unfinished activity whose FS/FF links all go to started work (out of sequence) is an
    open end too: those links are not used, and its own finish still has to happen.
    """
    has_successor = {r["pred"] for r in rels}
    by_finish = [r for r in rels if r["type"] in ("FS", "FF")]
    used = {r["pred"] for r in by_finish if not acts[r["succ"]]["started"]}
    ignored = {r["pred"] for r in by_finish} - used
    ends = [i for i in acts if i not in has_successor or i in ignored]
    return ends or list(acts)


def leading_to(acts: dict, rels: list[dict], end: str) -> set[str]:
    """The activity and every open activity with a path of used links to it."""
    preds: dict[str, list[str]] = {}
    for r in rels:
        if not acts[r["succ"]]["started"]:
            preds.setdefault(r["succ"], []).append(r["pred"])
    seen, stack = set(), [end]
    while stack:
        i = stack.pop()
        if i not in seen:
            seen.add(i)
            stack.extend(preds.get(i, []))
    return seen


def cpm(
    acts: dict,
    rels: list[dict],
    order: list[str],
    dur: dict,
    finish_id: str | None = None,
    scope: set[str] | None = None,
) -> dict:
    """Forward and backward pass; returns ES, EF, LS, LF, TF and the driving predecessors.

    Links into started work are used in neither pass. With scope (the activities leading to
    an interim finish) the backward pass stays inside it; other activities get TF None.
    """
    rels = [r for r in rels if not acts[r["succ"]]["started"]]
    preds: dict[str, list[dict]] = {i: [] for i in acts}
    succs: dict[str, list[dict]] = {i: [] for i in acts}
    for r in rels:
        preds[r["succ"]].append(r)
        succs[r["pred"]].append(r)
    es, ef = {}, {}
    for i in order:
        d = dur[i]
        start = 0.0
        if not acts[i]["started"]:  # started work begins at the data date
            start = max(start, acts[i]["floor_start"], acts[i]["floor_finish"] - d)
            for r in preds[i]:
                p = r["pred"]
                start = max(
                    start,
                    {
                        "FS": ef[p] + r["lag"],
                        "SS": es[p] + r["lag"],
                        "FF": ef[p] + r["lag"] - d,
                        "SF": es[p] + r["lag"] - d,
                    }.get(r["type"], ef[p] + r["lag"]),
                )
        es[i], ef[i] = start, start + d
    finish = ef[finish_id] if finish_id else max(ef.values(), default=0.0)
    lf, ls = {}, {}
    for i in reversed(order):
        if scope is not None and i not in scope:
            continue
        d = dur[i]
        late = finish
        for r in succs[i]:
            j = r["succ"]
            if j not in ls:
                continue
            late = min(
                late,
                {
                    "FS": ls[j] - r["lag"],
                    "SS": ls[j] - r["lag"] + d,
                    "FF": lf[j] - r["lag"],
                    "SF": lf[j] - r["lag"] + d,
                }.get(r["type"], ls[j] - r["lag"]),
            )
        lf[i], ls[i] = late, late - d
    tf = {i: ls[i] - es[i] if i in ls else None for i in acts}
    driving = {}
    for i in acts:
        driving[i] = [
            r["pred"]
            for r in preds[i]
            if abs(
                {
                    "FS": ef[r["pred"]] + r["lag"],
                    "SS": es[r["pred"]] + r["lag"],
                    "FF": ef[r["pred"]] + r["lag"] - dur[i],
                    "SF": es[r["pred"]] + r["lag"] - dur[i],
                }.get(r["type"], 0.0)
                - es[i]
            )
            < EPS
            and es[i] > EPS
        ]
    return {"es": es, "ef": ef, "ls": ls, "lf": lf, "tf": tf, "finish": finish, "driving": driving}


def driving_path(res: dict, end: str) -> list[str]:
    seen, stack = set(), [end]
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        stack.extend(res["driving"][i])
    return sorted(seen, key=lambda i: (res["es"][i], res["ef"][i]))


def add_workdays(start: datetime, days: float, workweek: int) -> datetime:
    """The day on which the work ends. A data date early in a working day leaves that day
    to work in: one day of work from Monday 08:00 ends on Monday, from 17:00 on Tuesday."""
    if days <= EPS:
        return start
    whole = math.ceil(days + day_used(start, workweek) - EPS)
    if start.weekday() < workweek:
        whole -= 1  # the data date itself is the first day
    current = start
    while whole > 0:
        current += timedelta(days=1)
        if current.weekday() < workweek:
            whole -= 1
    return current


def read_csv(path: Path) -> list[dict]:
    rows = []
    reader = csv.DictReader(io.StringIO(read_text(path)))
    if "code" not in [(f or "").strip().lower() for f in reader.fieldnames or []]:
        raise ValueError(f"{path}: no 'code' column (comma-separated with a header expected)")
    for r in reader:
        if None in r:
            raise ValueError(f"{path} line {reader.line_num}: more cells than the header")
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        if any(row.values()):
            rows.append({**row, "line": reader.line_num})
    return rows


def triple(row: dict, keys: tuple[str, str, str], where: str) -> tuple[float, float, float]:
    try:
        lo, ml, hi = (float(row[k]) for k in keys)
    except (KeyError, ValueError) as exc:
        raise ValueError(f"{where}: needs numeric {', '.join(keys)}") from exc
    if not lo <= ml <= hi or lo < 0:
        raise ValueError(f"{where}: need 0 <= min <= most_likely <= max")
    return lo, ml, hi


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    return ordered[f] + (ordered[c] - ordered[f]) * (k - f)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description=" ".join(__doc__.split("\n\n")[0].split()),
        epilog="Approximates the native scheduler; durations are sampled without correlation.",
    )
    parser.add_argument("schedule", type=Path, help=".xer (Primavera P6) or .xml (Microsoft Project MSPDI)")
    parser.add_argument("--ranges", type=Path, help="CSV of three-point durations per activity code")
    parser.add_argument(
        "--default-range", default="1,1,1", help="min,most_likely,max factors for other activities"
    )
    parser.add_argument(
        "--risks", type=Path, help="CSV of risk events: id, code, probability, min, most_likely, max"
    )
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=1, help="random seed, so a run can be repeated")
    parser.add_argument("--target", help="target finish date YYYY-MM-DD: report the chance of meeting it")
    parser.add_argument(
        "--finish",
        metavar="CODE",
        help="activity ID (MSPDI: Unique ID) of the finish milestone (default: latest open-end finish)",
    )
    parser.add_argument("--workweek", type=int, choices=[5, 6, 7], default=5, help="days per week for dates")
    parser.add_argument("--top", type=int, default=15, help="activities to list by criticality index")
    parser.add_argument("--project", help="XER project short name when an XER holds several")
    parser.add_argument("--format", choices=["table", "json"], default="table")
    args = parser.parse_args(argv)
    if args.iterations < 100:
        print("error: --iterations must be at least 100", file=sys.stderr)
        return 2
    try:
        default = tuple(float(x) for x in args.default_range.split(","))
        if len(default) != 3 or not 0 <= default[0] <= default[1] <= default[2]:
            raise ValueError
    except ValueError:
        print("error: --default-range must be three factors min,most_likely,max in order", file=sys.stderr)
        return 2
    target = None
    if args.target:
        try:
            target = datetime.strptime(args.target, "%Y-%m-%d")
        except ValueError:
            print("error: --target must be YYYY-MM-DD", file=sys.stderr)
            return 2
    for path in (args.schedule, args.ranges, args.risks):
        if path is not None and not path.is_file():
            print(f"error: {path} not found", file=sys.stderr)
            return 2
    try:
        s = read(args.schedule, args.project, args.workweek)
        if target and not s["data_date"]:
            raise ValueError("--target needs a data date / status date in the schedule")
        acts, rels, order = network(s, args.workweek)
        if not acts:
            raise ValueError("no open activities to schedule")
        by_code = {a["code"]: i for i, a in acts.items()}
        dur = {i: a["days"] for i, a in acts.items()}
        ranges = {i: (dur[i] * default[0], dur[i] * default[1], dur[i] * default[2]) for i in acts}
        unknown, ranged = [], set()
        if args.ranges:
            for row in read_csv(args.ranges):
                n, code = row["line"], row["code"]
                if code in ranged:
                    raise ValueError(f"{args.ranges} line {n}: second range for {code!r}")
                ranged.add(code)
                if code not in by_code:
                    unknown.append(code)
                    continue
                i = by_code[code]
                if "min_factor" in row:
                    f = triple(row, ("min_factor", "ml_factor", "max_factor"), f"{args.ranges} line {n}")
                    ranges[i] = (dur[i] * f[0], dur[i] * f[1], dur[i] * f[2])
                else:
                    ranges[i] = triple(row, ("min", "most_likely", "max"), f"{args.ranges} line {n}")
        risks: dict[str, dict] = {}  # one event per id, with one impact per activity
        if args.risks:
            for row in read_csv(args.risks):
                n, code = row["line"], row["code"]
                try:
                    prob = float(row.get("probability", ""))
                except ValueError as exc:
                    raise ValueError(f"{args.risks} line {n}: probability must be a number") from exc
                if not 0 <= prob <= 1:
                    raise ValueError(f"{args.risks} line {n}: probability must be between 0 and 1")
                impact = triple(row, ("min", "most_likely", "max"), f"{args.risks} line {n}")
                rid = row.get("id") or f"line {n}"
                risk = risks.setdefault(rid, {"prob": prob, "codes": set(), "impacts": []})
                if risk["prob"] != prob:
                    raise ValueError(f"{args.risks} line {n}: risk {rid!r} has two probabilities")
                if code in risk["codes"]:
                    raise ValueError(f"{args.risks} line {n}: risk {rid!r} lists {code!r} twice")
                risk["codes"].add(code)
                if code in by_code:
                    risk["impacts"].append((by_code[code], impact))
                else:
                    unknown.append(code)
            risks = {rid: risk for rid, risk in risks.items() if risk["impacts"]}
    except (OSError, ET.ParseError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if unknown:
        print(
            f"warning: {len(unknown)} code(s) not open in the schedule, ignored: {', '.join(unknown[:10])}",
            file=sys.stderr,
        )
    if default == (1.0, 1.0, 1.0) and not args.ranges and not risks:
        print(
            "warning: no ranges and no risks: every iteration equals the deterministic schedule",
            file=sys.stderr,
        )
    hard = sum(a["hard"] for a in acts.values())
    if hard:
        print(f"warning: {hard} hard constraint(s) ignored; constrained dates hide risk", file=sys.stderr)
    if s["unknown_lags"]:
        print(
            f"warning: {len(s['unknown_lags'])} lag(s) after completed activities ignored, no actual date "
            f"or data date to measure them from: {', '.join(s['unknown_lags'][:10])}",
            file=sys.stderr,
        )
    finish_id = by_code.get(args.finish) if args.finish else None
    if args.finish and finish_id is None:
        print(f"error: --finish {args.finish!r} is not an open activity", file=sys.stderr)
        return 2
    ends = end_candidates(acts, rels)
    base = cpm(acts, rels, order, dur, finish_id)
    if finish_id:
        end = finish_id
    else:
        end = max(ends, key=lambda i: (base["ef"][i], acts[i]["milestone"]))
        base = cpm(acts, rels, order, dur, end)
    rng = random.Random(args.seed)
    finishes, critical = [], dict.fromkeys(acts, 0)
    risk_hits = dict.fromkeys(risks, 0)
    for _ in range(args.iterations):
        sample = {i: (rng.triangular(lo, hi, ml) if hi > lo else ml) for i, (lo, ml, hi) in ranges.items()}
        for rid, risk in risks.items():
            if rng.random() < risk["prob"]:
                risk_hits[rid] += 1
                for i, (lo, ml, hi) in risk["impacts"]:
                    sample[i] += rng.triangular(lo, hi, ml) if hi > lo else ml
        res = cpm(acts, rels, order, sample, finish_id)
        if finish_id:
            iter_end = finish_id
        else:
            iter_end = max(ends, key=lambda i: (res["ef"][i], acts[i]["milestone"]))
            res = cpm(acts, rels, order, sample, iter_end)
        finishes.append(res["finish"])
        for i in driving_path(res, iter_end):
            critical[i] += 1
    dd = s["data_date"]
    to_date = lambda d: add_workdays(dd, d, args.workweek).date().isoformat() if dd else None  # noqa: E731
    exact = {f"P{p}": percentile(finishes, p) for p in (10, 50, 80, 90)}
    pct = {k: round(v, 1) for k, v in exact.items()}
    result = {
        "format": s["format"],
        "data_date": dd.isoformat() if dd else None,
        "iterations": args.iterations,
        "seed": args.seed,
        "finish_activity": acts[end]["code"],
        "deterministic_workdays": round(base["ef"][end], 1),
        "deterministic_date": to_date(base["ef"][end]),
        "deterministic_percentile": round(
            100 * sum(f <= base["ef"][end] + 1e-9 for f in finishes) / len(finishes), 1
        ),
        "percentiles_workdays": pct,
        "percentile_dates": {k: to_date(v) for k, v in exact.items()},
        "mean_workdays": round(sum(finishes) / len(finishes), 1),
        "criticality_index": [
            {"code": acts[i]["code"], "name": acts[i]["name"], "pct": round(100 * n / args.iterations, 1)}
            for i, n in sorted(critical.items(), key=lambda kv: (-kv[1], str(acts[kv[0]]["code"])))[
                : args.top
            ]
            if n
        ],
        "remaining_lags": s["remaining_lags"],
        "risk_occurrence_pct": {k: round(100 * v / args.iterations, 1) for k, v in risk_hits.items()},
    }
    if target and dd:
        # Compare calendar dates: a finish on the target date counts as meeting it, whatever
        # the time of day of the data date.
        hits = sum(add_workdays(dd, f, args.workweek).date() <= target.date() for f in finishes)
        result["target"] = args.target
        result["probability_of_target_pct"] = round(100 * hits / len(finishes), 1)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(
            f"{args.schedule} ({s['format']}): {len(acts)} open activities, "
            f"{args.iterations} iterations, seed {args.seed}"
        )
        print(
            f"deterministic finish of {result['finish_activity']}: "
            f"{result['deterministic_workdays']} working days (~{result['deterministic_date']}), "
            f"reached in {result['deterministic_percentile']} % of iterations"
        )
        for k, v in pct.items():
            print(f"  {k}: {v:g} working days (~{result['percentile_dates'][k]})")
        if "probability_of_target_pct" in result:
            print(f"chance of finishing by {args.target}: {result['probability_of_target_pct']} %")
        print("criticality index (share of iterations on the driving path):")
        for c in result["criticality_index"]:
            print(f"  {c['pct']:5.1f} %  {c['code']} {c['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
