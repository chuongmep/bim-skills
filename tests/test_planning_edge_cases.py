"""Edge cases of the planning scripts. Every expected value is worked out by hand in a comment.

2027-02-01 is a Monday, 2027-01-29 a Friday.
"""

from __future__ import annotations

import inspect
import json
from datetime import datetime
from pathlib import Path

import pytest
from conftest import load_script

SKILLS = "plugins/planning/skills"
cpm = load_script(f"{SKILLS}/scheduling-fundamentals/scripts/cpm_calc.py")
qsra = load_script(f"{SKILLS}/schedule-risk-analysis/scripts/qsra.py")
check = load_script(f"{SKILLS}/schedule-quality-check/scripts/schedule_check.py")
trend = load_script(f"{SKILLS}/schedule-updating/scripts/update_trend.py")
windows = load_script(f"{SKILLS}/delay-analysis/scripts/windows_analysis.py")
compare = load_script(f"{SKILLS}/scheduling-tools/scripts/schedule_compare.py")

FIELDS = (
    "task_id",
    "proj_id",
    "task_code",
    "task_name",
    "task_type",
    "status_code",
    "remain_drtn_hr_cnt",
    "total_float_hr_cnt",
    "act_start_date",
    "act_end_date",
    "early_start_date",
    "early_end_date",
    "driving_path_flag",
)


def act(code: str, days: float = 0, **kw) -> dict:
    """One activity of an 8 h/day XER; start/end are actual dates, finish the early finish."""
    start, end = kw.get("start", ""), kw.get("end", "")
    return {
        "task_id": code,
        "proj_id": 1,
        "task_code": code,
        "task_name": f"Name {code}",
        "task_type": kw.get("kind", "TT_Task"),
        "status_code": "TK_Complete" if end else "TK_Active" if start else "TK_NotStart",
        "remain_drtn_hr_cnt": 0 if end else days * 8,
        "total_float_hr_cnt": kw.get("tf", 0) * 8,
        "act_start_date": start,
        "act_end_date": end,
        "early_start_date": "",
        "early_end_date": kw.get("finish", ""),
        "driving_path_flag": kw.get("driving", "N"),
    }


def xer(path: Path, acts: list[dict], links: list[tuple] = (), dd: str = "2027-02-01 08:00") -> str:
    """links: (pred, succ, type, lag in days)."""
    lines = ["ERMHDR\t19.12\t2027-02-01", "%T\tPROJECT", "%F\tproj_id\tproj_short_name\tlast_recalc_date"]
    lines += [f"%R\t1\tDEMO\t{dd}", "%T\tTASK", "%F\t" + "\t".join(FIELDS)]
    lines += ["%R\t" + "\t".join(str(a[f]) for f in FIELDS) for a in acts]
    lines += ["%T\tTASKPRED", "%F\ttask_pred_id\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt"]
    lines += [f"%R\t{n}\t{s}\t{p}\tPR_{t}\t{lag * 8}" for n, (p, s, t, lag) in enumerate(links, 1)]
    path.write_text("\n".join([*lines, "%E"]) + "\n", encoding="cp1252")
    return str(path)


def task(uid: int, row: int, name: str, hours: float = 8, extra: str = "", link: str = "") -> str:
    return (
        f"<Task><UID>{uid}</UID><ID>{row}</ID><Name>{name}</Name><Duration>PT{hours}H0M0S</Duration>"
        f"{extra}{link}</Task>"
    )


def link(pred: int, lag: int = 0, fmt: int = 7) -> str:
    return (
        f"<PredecessorLink><PredecessorUID>{pred}</PredecessorUID><Type>1</Type>"
        f"<LinkLag>{lag}</LinkLag><LagFormat>{fmt}</LagFormat></PredecessorLink>"
    )


def msp(path: Path, tasks: list[str], dd: str = "2027-02-01T08:00:00") -> str:
    path.write_text(
        '<Project xmlns="http://schemas.microsoft.com/project"><MinutesPerDay>480</MinutesPerDay>'
        f"<StatusDate>{dd}</StatusDate><Tasks>{''.join(tasks)}</Tasks></Project>",
        encoding="utf-8",
    )
    return str(path)


def run(script, argv: list[str], capsys, code: int = 0) -> dict | list:
    assert script.main([*argv, "--format", "json"]) == code
    return json.loads(capsys.readouterr().out)


def metrics(argv: list[str], capsys, code: int = 1) -> dict:
    return {m["metric"]: m for m in run(check, argv, capsys, code)["metrics"]}


# --- finish dates ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dd", "days", "workweek", "expected"),
    [
        # 5 days of work from Monday morning: Mon-Fri, so Friday 5 February
        ("2027-02-01 00:00", 5, 5, "2027-02-05"),
        ("2027-02-01 08:00", 5, 5, "2027-02-05"),
        # Monday is over at 17:00: Tue-Fri + Mon 8
        ("2027-02-01 17:00", 5, 5, "2027-02-08"),
        ("2027-02-01 12:00", 5, 5, "2027-02-08"),  # half of Monday is gone: ends Monday noon
        ("2027-01-29 17:00", 5, 5, "2027-02-05"),  # Friday evening: Mon-Fri
        ("2027-01-30 08:00", 5, 5, "2027-02-05"),  # Saturday: a day off on a 5-day week
        ("2027-01-31 17:00", 5, 5, "2027-02-05"),  # Sunday evening
        ("2027-01-30 08:00", 5, 6, "2027-02-04"),  # 6-day week: Sat, Mon, Tue, Wed, Thu
        ("2027-01-30 08:00", 5, 7, "2027-02-03"),  # 7-day week: Sat-Wed
        ("2027-02-01 08:00", 0.5, 5, "2027-02-01"),
        ("2027-02-01 08:00", 5.5, 5, "2027-02-08"),  # Mon-Fri and Monday morning
        ("2027-02-01 08:00", 0, 5, "2027-02-01"),  # nothing left: the data date
        ("2027-02-01 17:00", 0, 5, "2027-02-01"),
    ],
)
def test_finish_date_depends_on_the_time_of_the_data_date(dd, days, workweek, expected) -> None:
    start = datetime.strptime(dd, "%Y-%m-%d %H:%M")
    for script in (cpm, qsra):
        assert script.add_workdays(start, days, workweek).date().isoformat() == expected


def test_five_day_activity_and_zero_duration_milestone(tmp_path: Path, capsys) -> None:
    # A: Mon 1 - Fri 5 February; the finish milestone takes no time, so the same Friday
    acts = [act("A", 5, finish="2027-02-05 17:00"), act("M", kind="TT_FinMile", finish="2027-02-05 17:00")]
    for dd in ("2027-02-01 08:00", "2027-01-29 17:00"):
        f = xer(tmp_path / "d.xer", acts, [("A", "M", "FS", 0)], dd)
        r = run(cpm, [f], capsys)
        assert r["finish_activity"] == "M" and r["finish_workdays"] == 5
        assert r["finish_date_approx"] == r["tool_finish"] == "2027-02-05"
        hit = run(qsra, [f, "--iterations", "100", "--target", "2027-02-05"], capsys)
        assert hit["deterministic_date"] == "2027-02-05" and hit["probability_of_target_pct"] == 100.0
        miss = run(qsra, [f, "--iterations", "100", "--target", "2027-02-04"], capsys)
        assert miss["probability_of_target_pct"] == 0.0


# --- lags after completed work -------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "lag", "start", "end", "finish"),
    [
        # Finished Friday 17:00, data date Monday 08:00: none of the 20 days has run. 20 + 2
        ("FS", 20, "2027-01-28 08:00", "2027-01-29 17:00", 22),
        # Finished Friday 22: the week 25-29 January has run (5 days). 20 - 5 + 2
        ("FS", 20, "2027-01-21 08:00", "2027-01-22 17:00", 17),
        # The lag ran out before the data date
        ("FS", 3, "2027-01-21 08:00", "2027-01-22 17:00", 2),
        # SS counts from the actual start, Monday 25 at 08:00: 5 days have run. 10 - 5 + 2
        ("SS", 10, "2027-01-25 08:00", "2027-01-26 17:00", 7),
        # FF: the successor cannot finish before 20 days after Friday 29; its 2 days are inside
        ("FF", 20, "2027-01-28 08:00", "2027-01-29 17:00", 20),
        ("FS", -5, "2027-01-28 08:00", "2027-01-29 17:00", 2),  # a lead holds nothing back
    ],
)
def test_remaining_lag_after_a_completed_predecessor(
    tmp_path: Path, capsys, kind, lag, start, end, finish
) -> None:
    f = xer(
        tmp_path / "lag.xer",
        [act("POUR", start=start, end=end), act("STRIKE", 2)],
        [("POUR", "STRIKE", kind, lag)],
    )
    assert run(cpm, [f], capsys)["finish_workdays"] == finish
    assert run(qsra, [f, "--iterations", "100"], capsys)["deterministic_workdays"] == finish


def test_remaining_lag_is_reported_and_critical_path_test_still_passes(tmp_path: Path, capsys) -> None:
    f = xer(
        tmp_path / "lag.xer",
        [act("POUR", start="2027-01-28 08:00", end="2027-01-29 17:00"), act("STRIKE", 2)],
        [("POUR", "STRIKE", "FS", 20)],
    )
    r = run(cpm, [f, "--delay", "STRIKE=3"], capsys)
    assert r["remaining_lags"] == [{"pred": "POUR", "succ": "STRIKE", "type": "FS", "days": 20.0}]
    assert r["critical_path_tests"][0]["finish_moved_days"] == 3
    # 22 days from Monday 1 February: 4 weeks end Friday 26, then 1 and 2 March
    assert r["finish_date_approx"] == "2027-03-02"
    assert cpm.main([f]) == 0
    assert "lag still running after completed POUR: STRIKE waits 20 d" in capsys.readouterr().out


def test_lag_without_an_actual_date_is_not_dropped_silently(tmp_path: Path, capsys) -> None:
    pour = {**act("POUR"), "status_code": "TK_Complete"}
    f = xer(tmp_path / "lag.xer", [pour, act("STRIKE", 2)], [("POUR", "STRIKE", "FS", 20)])
    for script, extra in ((cpm, []), (qsra, ["--iterations", "100"])):
        assert script.main([f, *extra]) == 0
        assert "POUR->STRIKE" in capsys.readouterr().err


# --- MSPDI lags and codes ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lag", "fmt", "workweek", "finish"),
    [
        # 28 elapsed days = 28 x 24 x 600 = 403200 tenths of a minute = 4 weeks = 20 working days
        # (28 on a 7-day week). Pour 1 + lag + strike 1
        (403200, 8, 5, 22),
        (403200, 40, 5, 22),  # 40 = 8 + 32, estimated
        (403200, 8, 7, 30),
        (4800, 7, 5, 3),  # 480 min = one working day
        (50, 19, 5, 2.5),  # 50 % of the predecessor's one day
        (50, 51, 5, 2.5),
    ],
)
def test_mspdi_elapsed_and_percent_lags(tmp_path: Path, capsys, lag, fmt, workweek, finish) -> None:
    f = msp(tmp_path / "l.xml", [task(1, 1, "Pour"), task(2, 2, "Strike", link=link(1, lag, fmt))])
    argv = [f, "--workweek", str(workweek)]
    assert run(cpm, argv, capsys)["finish_workdays"] == finish
    assert run(qsra, [*argv, "--iterations", "100"], capsys)["deterministic_workdays"] == finish


def test_mspdi_percent_lag_uses_the_whole_duration_not_the_remaining(tmp_path: Path) -> None:
    half = "<RemainingDuration>PT40H0M0S</RemainingDuration><PercentComplete>50</PercentComplete>"
    f = msp(tmp_path / "l.xml", [task(1, 1, "Pour", 80, half), task(2, 2, "Strike", link=link(1, 50, 19))])
    for script in (cpm, qsra):
        assert script.read_msp(Path(f))["relationships"][0]["lag"] == 5  # 50 % of 80 h
    assert check.read_msp(Path(f))["relationships"][0]["lag_h"] == 40


def test_mspdi_codes_are_unique_ids(tmp_path: Path, capsys) -> None:
    f = msp(tmp_path / "c.xml", [task(41, 1, "Pour", 8), task(7, 2, "Strike", 16, link=link(41))])
    r = run(cpm, [f, "--finish", "41"], capsys)
    assert r["finish_activity"] == "41" and r["finish_workdays"] == 1
    assert cpm.main([f, "--finish", "1"]) == 2  # the row number is not a code
    ranges = tmp_path / "ranges.csv"
    ranges.write_text("code,min,most_likely,max\n7,4,4,4\n", encoding="utf-8")
    r = run(qsra, [f, "--ranges", str(ranges), "--iterations", "100"], capsys)
    assert r["percentiles_workdays"]["P50"] == 5  # 1 + 4


# --- critical path test ----------------------------------------------------------------------


def test_out_of_sequence_link_is_ignored_in_both_passes(tmp_path: Path, capsys) -> None:
    # A (10 d) -> B, but B started and has 5 d left. The link is not used, A is still to finish:
    # finish 10, A has no float, B has 5
    f = xer(
        tmp_path / "o.xer",
        [act("A", 10), act("B", 5, start="2027-01-25 08:00")],
        [("A", "B", "FS", 0)],
    )
    r = run(cpm, [f, "--delay", "A=3", "--delay", "B=7"], capsys)
    assert r["finish_workdays"] == 10 and r["finish_activity"] == "A" and r["zero_float"] == ["A"]
    a, b = r["critical_path_tests"]
    assert (a["total_float_days"], a["finish_moved_days"], a["pass"]) == (0, 3, True)
    assert (b["total_float_days"], b["finish_moved_days"], b["pass"]) == (5, 2, True)
    assert run(qsra, [f, "--iterations", "100"], capsys)["deterministic_workdays"] == 10


def test_interim_finish_measures_float_on_its_own_path(tmp_path: Path, capsys) -> None:
    # A 5 -> M1 -> B 10 -> M2, and A -> C 20. Float to M1: A 0, M1 0; B, C and M2 do not lead there
    acts = [act("A", 5), act("M1", kind="TT_FinMile"), act("B", 10), act("C", 20), act("M2")]
    links = [("A", "M1", "FS", 0), ("M1", "B", "FS", 0), ("B", "M2", "FS", 0), ("A", "C", "FS", 0)]
    f = xer(tmp_path / "m.xer", acts, links)
    r = run(cpm, [f, "--finish", "M1", "--delay", "B=3", "--delay", "A=2"], capsys)
    assert r["finish_workdays"] == 5 and r["zero_float"] == ["A", "M1"]
    b, a = r["critical_path_tests"]
    assert not b["leads_to_finish"] and b["total_float_days"] is None and b["finish_moved_days"] == 0
    assert a["total_float_days"] == 0 and a["finish_moved_days"] == 2 and a["pass"]
    assert cpm.main([f, "--finish", "M1", "--delay", "B=3"]) == 0
    assert "no path to the finish" in capsys.readouterr().out


# --- risk events -------------------------------------------------------------------------------


def test_one_risk_on_several_activities_is_one_event(tmp_path: Path, capsys) -> None:
    # A and B run in parallel (5 d each); R1 adds 5 d to both. In every iteration the finish is
    # 5 (no risk) or 10, and the share of 5s is the share without the risk
    f = xer(
        tmp_path / "r.xer", [act("A", 5), act("B", 5), act("M")], [("A", "M", "FS", 0), ("B", "M", "FS", 0)]
    )
    risks = tmp_path / "risks.csv"
    head = "id,code,probability,min,most_likely,max\n"
    risks.write_text(head + "R1,A,0.9,5,5,5\nR1,B,0.9,5,5,5\n", encoding="utf-8")
    r = run(qsra, [f, "--risks", str(risks), "--iterations", "1000"], capsys)
    assert 85 < r["risk_occurrence_pct"]["R1"] < 95
    assert r["deterministic_percentile"] == pytest.approx(100 - r["risk_occurrence_pct"]["R1"], abs=0.11)
    for rows, words in (
        ("R1,A,0.9,5,5,5\nR1,B,0.5,5,5,5\n", "two probabilities"),
        ("R1,A,0.9,5,5,5\nR1,A,0.9,5,5,5\n", "twice"),
    ):
        risks.write_text(head + rows, encoding="utf-8")
        assert qsra.main([f, "--risks", str(risks)]) == 2
        assert words in capsys.readouterr().err


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("code;min;most_likely;max\nA;1;2;3\n", "no 'code' column"),
        ("code,min,most_likely,max\nA,1,2,3\nA,4,5,6\n", "second range"),
        ("code,min,most_likely,max\nA,1,2,3,4\n", "more cells"),
    ],
)
def test_ranges_csv_that_cannot_be_trusted(tmp_path: Path, capsys, text, words) -> None:
    f = xer(tmp_path / "r.xer", [act("A", 5)])
    ranges = tmp_path / "ranges.csv"
    ranges.write_text(text, encoding="utf-8")
    assert qsra.main([f, "--ranges", str(ranges)]) == 2
    assert words in capsys.readouterr().err


# --- BEI ------------------------------------------------------------------------------------------

DONE = {"start": "2027-01-11 08:00", "end": "2027-01-15 17:00"}
DUE = {"finish": "2027-01-22 17:00"}


def bei_of_both(update: str, earlier: str, base: str, capsys) -> tuple[dict, dict]:
    m = metrics([update, "--baseline", base], capsys)
    rows = run(trend, [earlier, update, "--baseline", base], capsys)
    return m, rows[-1]


def test_new_finished_work_does_not_hide_late_baseline_work(tmp_path: Path, capsys) -> None:
    base = xer(tmp_path / "bl.xer", [act("A", 5, **DUE), act("B", 5, **DUE)], dd="2027-01-04 08:00")
    late = {"finish": "2027-02-05 17:00"}
    acts = [act("A", 5, **late), act("B", 5, **late), act("N1", **DONE), act("N2", **DONE)]
    m, row = bei_of_both(xer(tmp_path / "u.xer", acts), base, base, capsys)
    # due: A, B; baseline work done: none -> 0 / 2
    assert m["bei"]["value"] == 0 and (m["bei"]["count"], m["bei"]["of"]) == (0, 2) and not m["bei"]["pass"]
    assert m["missed-tasks"]["value"] == 100.0
    assert row["bei"] == 0 and row["baseline_missing"] == 0


def test_deleted_baseline_work_stays_due(tmp_path: Path, capsys) -> None:
    base = xer(tmp_path / "bl.xer", [act(c, 5, **DUE) for c in "ABCD"], dd="2027-01-04 08:00")
    update = xer(tmp_path / "u.xer", [act("A", **DONE), act("E", 5, finish="2027-02-05 17:00")])
    m, row = bei_of_both(update, base, base, capsys)
    # due: A, B, C, D; done: A -> 1 / 4; B, C, D missed
    assert m["bei"]["value"] == 0.25 and m["bei"]["of"] == 4
    assert m["missed-tasks"]["count"] == 3 and m["missed-tasks"]["examples"] == [
        "B Name B",
        "C Name C",
        "D Name D",
    ]
    assert row["bei"] == 0.25 and row["baseline_missing"] == 3
    check.main([update, "--baseline", base])
    assert "3 baseline activities are missing" in capsys.readouterr().err


def test_baseline_of_another_project_is_an_error(tmp_path: Path, capsys) -> None:
    base = xer(tmp_path / "bl.xer", [act("X", 5, **DUE)], dd="2027-01-04 08:00")
    update = xer(tmp_path / "u.xer", [act("A", **DONE)])
    later = xer(tmp_path / "u2.xer", [act("A", **DONE)], dd="2027-03-01 08:00")
    assert check.main([update, "--baseline", base]) == 2
    assert trend.main([update, later, "--baseline", base]) == 2
    assert "no activity ID" in capsys.readouterr().err


def dates(start: str, finish: str) -> str:
    return f"<Start>{start}T08:00:00</Start><Finish>{finish}T17:00:00</Finish>"


def inserted_row(tmp_path: Path) -> tuple[str, str]:
    """A slips 28 days, B stays, and a new task is inserted as row 1."""
    a0, b = dates("2027-01-04", "2027-01-08"), dates("2027-03-08", "2027-03-12")
    old = msp(tmp_path / "old.xml", [task(1, 1, "A", 40, a0), task(2, 2, "B", 40, b)], "2027-01-04T08:00:00")
    a1, new = dates("2027-02-01", "2027-02-05"), dates("2027-02-08", "2027-02-12")
    rows = [task(3, 1, "New", 40, new), task(1, 2, "A", 40, a1), task(2, 3, "B", 40, b)]
    return old, msp(tmp_path / "new.xml", rows)


def test_mspdi_baseline_is_matched_by_unique_id(tmp_path: Path, capsys) -> None:
    old, new = inserted_row(tmp_path)
    m = metrics([new, "--baseline", old], capsys)
    # only A (baseline finish 8 January) is due; it is shown with its row number in the update, 2
    assert m["missed-tasks"]["examples"] == ["2 A"] and m["missed-tasks"]["of"] == 1


def test_compare_two_mspdi_files_by_unique_id(tmp_path: Path, capsys) -> None:
    old, new = inserted_row(tmp_path)
    r = run(compare, [old, new], capsys, code=1)
    assert r["matched_by"] == "unique id" and r["only_in_target"] == ["3"]
    (row,) = r["differences"]
    assert row == {"key": "1", "name": "A", "start_days": 28.0, "finish_days": 28.0}


# --- key dates ---------------------------------------------------------------------------------------


def key_date_update(path: Path, dd: str, slip: bool, flag: str = "N") -> str:
    """A -> KD1 (float 10 d); B -> END carries the project's critical path and does not move."""
    kd = "2027-03-15 17:00" if slip else "2027-03-05 17:00"
    end = "2027-06-30 17:00"
    acts = [
        act("A", 20, tf=10, finish=kd),
        act("KD1", tf=10, finish=kd, kind="TT_FinMile"),
        act("B", 80, finish=end, driving=flag),
        act("END", finish=end, kind="TT_FinMile", driving=flag),
    ]
    return xer(path, acts, [("A", "KD1", "FS", 0), ("KD1", "END", "FS", 0), ("B", "END", "FS", 0)], dd)


@pytest.mark.parametrize("flag", ["N", "Y"])
def test_windows_follow_the_path_to_the_key_date(tmp_path: Path, capsys, flag: str) -> None:
    files = [
        key_date_update(tmp_path / "w1.xer", "2027-02-01 08:00", False, flag),
        key_date_update(tmp_path / "w2.xer", "2027-03-01 08:00", True, flag),
    ]
    (w,) = run(windows, [*files, "--milestone", "KD1"], capsys)["windows"]
    assert w["delay_days"] == 10  # 5 to 15 March
    assert {s["code"]: s["finish_slip_days"] for s in w["critical_slips"]} == {"A": 10.0, "KD1": 10.0}
    # the project finish still shows the project's path
    (w,) = run(windows, [*files, "--milestone", "END"], capsys)["windows"]
    assert {s["code"] for s in w["critical_slips"]} == {"B", "END"} and w["delay_days"] == 0


def test_key_date_without_predecessors_warns(tmp_path: Path, capsys) -> None:
    acts = [act("A", 20, finish="2027-03-05 17:00"), act("KD1", finish="2027-03-05 17:00")]
    files = [xer(tmp_path / f"w{n}.xer", acts, dd=f"2027-0{n}-01 08:00") for n in (2, 3)]
    assert windows.main([*files, "--milestone", "KD1"]) == 0
    assert "has no predecessors in w2.xer" in capsys.readouterr().err


# --- unreadable values ----------------------------------------------------------------------------------


def test_unreadable_dates_numbers_and_durations_are_errors(tmp_path: Path, capsys) -> None:
    good = xer(tmp_path / "good.xer", [act("A", 5, finish="2027-02-05 17:00")], dd="2027-01-04 08:00")
    text = Path(good).read_text(encoding="cp1252").replace("2027-01-04 08:00", "2027-02-01 08:00")
    one = ((cpm, []), (qsra, []), (check, []), (windows, [good]), (trend, [good]), (compare, [good]))
    for old, new in (("2027-02-05 17:00", "05/02/2027"), ("\t40\t", "\t40,5\t"), ("\t40\t", "\tforty\t")):
        bad = tmp_path / "bad.xer"
        bad.write_text(text.replace(old, new), encoding="cp1252")
        for script, other in one:
            if script in (windows, trend, compare) and old != "2027-02-05 17:00":
                continue  # they do not read the remaining duration
            assert script.main([str(bad), *other]) == 2, (script.__name__, new)
            assert "cannot read the" in capsys.readouterr().err
    f = Path(msp(tmp_path / "d.xml", [task(1, 1, "A")]))
    f.write_text(f.read_text(encoding="utf-8").replace("PT8H0M0S", "8 days"), encoding="utf-8")
    for script in (cpm, qsra, check):
        assert script.main([str(f)]) == 2
        assert "cannot read the duration" in capsys.readouterr().err


def test_short_iso_durations() -> None:
    for script in (cpm, qsra, check):
        assert [script.iso_hours(v) for v in ("PT8H", "PT8H30M0S", "-PT1H0M0S", "P1DT2H", "", None)] == [
            8,
            8.5,
            -1,
            26,
            None,
            None,
        ]


def test_copied_helpers_are_identical() -> None:
    def source(script, name: str) -> str:
        return inspect.getsource(getattr(script, name))

    for name in (
        "read_xer",
        "read_msp",
        "read",
        "hold_for_lags",
        "day_used",
        "workdays_between",
        "network",
        "end_candidates",
        "leading_to",
        "cpm",
        "driving_path",
        "add_workdays",
    ):
        assert source(cpm, name) == source(qsra, name), name
    for name in ("read_xer", "read_msp", "load_all", "completion", "leading_to", "critical_codes"):
        assert source(trend, name) == source(windows, name), name
    for script in (qsra, check, trend, windows, compare):
        assert source(script, "num") == source(cpm, "num") and source(script, "date") == source(cpm, "date")
