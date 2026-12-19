"""Tests for the planning plugin scripts (schedule quality check and schedule compare)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import load_script

check = load_script("plugins/planning/skills/schedule-quality-check/scripts/schedule_check.py")


def xer(tasks: list[tuple], preds: list[tuple], data_date: str = "2027-02-01 08:00") -> str:
    lines = [
        "ERMHDR\t19.12\t2027-02-01",
        "%T\tPROJECT",
        "%F\tproj_id\tproj_short_name\tlast_recalc_date",
        f"%R\t1\tDEMO\t{data_date}",
        "%T\tTASK",
        "%F\ttask_id\tproj_id\ttask_code\ttask_name\ttask_type\tstatus_code\tremain_drtn_hr_cnt\t"
        "total_float_hr_cnt\tcstr_type\tact_start_date\tact_end_date\tearly_start_date\tearly_end_date",
    ]
    lines += ["%R\t" + "\t".join(map(str, t)) for t in tasks]
    lines += ["%T\tTASKPRED", "%F\ttask_pred_id\ttask_id\tpred_task_id\tpred_type\tlag_hr_cnt"]
    lines += ["%R\t" + "\t".join(map(str, p)) for p in preds]
    return "\n".join(lines + ["%E"]) + "\n"


GOOD_TASKS = [
    (
        1,
        1,
        "M100",
        "Start",
        "TT_Mile",
        "TK_Complete",
        0,
        0,
        "",
        "2027-01-04 08:00",
        "2027-01-04 08:00",
        "",
        "",
    ),
    (
        2,
        1,
        "A100",
        "Excavation",
        "TT_Task",
        "TK_Active",
        40,
        0,
        "",
        "2027-01-05 08:00",
        "",
        "2027-01-05 08:00",
        "2027-02-05 17:00",
    ),
    (
        3,
        1,
        "A200",
        "Foundations",
        "TT_Task",
        "TK_NotStart",
        80,
        0,
        "",
        "",
        "",
        "2027-02-08 08:00",
        "2027-02-19 17:00",
    ),
    (
        4,
        1,
        "M200",
        "Finish",
        "TT_FinMile",
        "TK_NotStart",
        0,
        0,
        "",
        "",
        "",
        "2027-02-19 17:00",
        "2027-02-19 17:00",
    ),
]
GOOD_PREDS = [(1, 2, 1, "PR_FS", 0), (2, 3, 2, "PR_FS", 0), (3, 4, 3, "PR_FS", 0)]


def test_xer_clean(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "good.xer"
    f.write_text(xer(GOOD_TASKS, GOOD_PREDS), encoding="cp1252")
    assert check.main([str(f), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["activities"] == 4 and r["relationships"] == 3 and r["data_date"].startswith("2027-02-01")
    assert all(m["pass"] for m in r["metrics"])


def test_xer_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tasks = [
        *GOOD_TASKS,
        (
            5,
            1,
            "A300",
            "Orphan long task",
            "TT_Task",
            "TK_NotStart",
            400,
            500,
            "CS_MANDSTART",
            "",
            "",
            "2027-01-20 08:00",
            "2027-03-30 17:00",
        ),
        (
            6,
            1,
            "A400",
            "Late",
            "TT_Task",
            "TK_NotStart",
            16,
            -16,
            "",
            "",
            "",
            "2027-02-20 08:00",
            "2027-02-22 17:00",
        ),
        (7, 1, "W1", "Summary", "TT_WBS", "TK_NotStart", 0, 0, "", "", "", "", ""),
    ]
    preds = [*GOOD_PREDS, (4, 6, 3, "PR_SS", -8), (5, 4, 6, "PR_FS", 16)]
    f = tmp_path / "bad.xer"
    f.write_text(xer(tasks, preds), encoding="cp1252")
    assert check.main([str(f), "--format", "json"]) == 1
    r = {m["metric"]: m for m in json.loads(capsys.readouterr().out)["metrics"]}
    assert r["missing-logic"]["count"] == 1 and not r["missing-logic"]["pass"]  # A300 (WBS excluded)
    assert r["leads"]["count"] == 1 and r["lags"]["count"] == 1
    assert r["relationship-types"]["value"] == 80.0 and not r["relationship-types"]["pass"]
    assert r["hard-constraints"]["count"] == 1
    assert r["high-float"]["count"] == 1 and r["negative-float"]["count"] == 1
    assert r["high-duration"]["count"] == 1
    assert r["invalid-dates"]["count"] == 1  # A300 forecast to start before the data date


MSP = """<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project">
  <Name>Demo</Name><StatusDate>2027-02-01T08:00:00</StatusDate>
  <Tasks>
    <Task><UID>0</UID><ID>0</ID><Name>Project summary</Name><Summary>1</Summary></Task>
    <Task><UID>1</UID><ID>1</ID><Name>Start</Name><Milestone>1</Milestone><Duration>PT0H0M0S</Duration></Task>
    <Task><UID>2</UID><ID>2</ID><Name>Design</Name><Duration>PT480H0M0S</Duration><ConstraintType>2</ConstraintType>
      <PredecessorLink><PredecessorUID>1</PredecessorUID><Type>1</Type><LinkLag>0</LinkLag></PredecessorLink></Task>
    <Task><UID>3</UID><ID>3</ID><Name>Build</Name><Duration>PT80H0M0S</Duration>
      <PredecessorLink><PredecessorUID>2</PredecessorUID><Type>3</Type><LinkLag>4800</LinkLag></PredecessorLink></Task>
    <Task><UID>4</UID><ID>4</ID><Name>Finish</Name><Milestone>1</Milestone><Duration>PT0H0M0S</Duration>
      <PredecessorLink><PredecessorUID>3</PredecessorUID><Type>1</Type><LinkLag>0</LinkLag></PredecessorLink></Task>
  </Tasks>
</Project>"""


def test_msp_xml(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "demo.xml"
    f.write_text(MSP, encoding="utf-8")
    assert check.main([str(f), "--format", "json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["format"] == "MSPDI" and out["activities"] == 4
    r = {m["metric"]: m for m in out["metrics"]}
    assert "high-float" not in r  # no TotalSlack stored
    assert r["invalid-dates"]["pass"]
    assert r["dangling"]["count"] == 1  # Design: only an SS successor, its finish drives nothing
    assert r["missing-logic"]["pass"]
    assert r["lags"]["count"] == 1  # 4800 tenths of minutes = 8 h
    assert r["hard-constraints"]["count"] == 1 and r["high-duration"]["count"] == 1  # 480 h = 60 days


def test_bad_input(tmp_path: Path) -> None:
    assert check.main([str(tmp_path / "none.xer")]) == 2
    bad = tmp_path / "bad.xer"
    bad.write_text("ERMHDR\n%T\tPROJECT\n", encoding="utf-8")
    assert check.main([str(bad)]) == 2
    other = tmp_path / "other.xml"
    other.write_text("<Root/>", encoding="utf-8")
    assert check.main([str(other)]) == 2


def xer_tables(tables: dict[str, tuple[list[str], list[tuple]]]) -> str:
    """Build an XER from {table: (fields, rows)}."""
    lines = ["ERMHDR\t19.12\t2027-02-01"]
    for name, (fields, rows) in tables.items():
        lines += [f"%T\t{name}", "%F\t" + "\t".join(fields)]
        lines += ["%R\t" + "\t".join(map(str, r)) for r in rows]
    return "\n".join(lines + ["%E"]) + "\n"


TASK_F = [
    "task_id",
    "proj_id",
    "clndr_id",
    "task_code",
    "task_name",
    "task_type",
    "status_code",
    "target_drtn_hr_cnt",
    "remain_drtn_hr_cnt",
    "total_float_hr_cnt",
    "act_start_date",
    "act_end_date",
    "early_start_date",
    "early_end_date",
    "target_end_date",
]
PRED_F = ["task_pred_id", "task_id", "pred_task_id", "pred_type", "lag_hr_cnt"]
DD = "2027-03-01 08:00"


def progress_xer(tmp_path: Path, *, projects: int = 1) -> Path:
    tasks = [
        (
            1,
            1,
            1,
            "M1",
            "Start",
            "TT_Mile",
            "TK_Complete",
            0,
            0,
            0,
            "2027-01-04 08:00",
            "2027-01-04 08:00",
            "",
            "",
            "2027-01-04 08:00",
        ),
        # original 400 h on a 10 h/day calendar = 40 days (passes), remaining only 10 h
        (
            2,
            1,
            2,
            "A1",
            "Long but nearly done",
            "TT_Task",
            "TK_Active",
            400,
            10,
            0,
            "2027-01-05 08:00",
            "",
            "2027-03-01 08:00",
            "2027-03-01 18:00",
            "2027-02-20 17:00",
        ),
        # original 480 h on an 8 h/day calendar = 60 days (fails high-duration); remaining 8 h
        (
            3,
            1,
            1,
            "A2",
            "Long task",
            "TT_Task",
            "TK_Active",
            480,
            8,
            0,
            "2027-01-05 08:00",
            "",
            "2027-03-01 08:00",
            "2027-03-01 17:00",
            "2027-03-10 17:00",
        ),
        # started although its FS predecessor A1 is not finished: out of sequence
        (
            4,
            1,
            1,
            "A3",
            "Started early",
            "TT_Task",
            "TK_Active",
            40,
            16,
            0,
            "2027-02-15 08:00",
            "",
            "2027-03-01 08:00",
            "2027-03-02 17:00",
            "2027-03-05 17:00",
        ),
        # only an SS successor: finish drives nothing (dangling)
        (
            5,
            1,
            1,
            "A4",
            "Dangling finish",
            "TT_Task",
            "TK_NotStart",
            40,
            40,
            0,
            "",
            "",
            "2027-03-03 08:00",
            "2027-03-09 17:00",
            "2027-03-09 17:00",
        ),
        (
            6,
            1,
            1,
            "A5",
            "Done late",
            "TT_Task",
            "TK_Complete",
            16,
            0,
            0,
            "2027-01-05 08:00",
            "2027-02-10 17:00",
            "",
            "",
            "2027-02-01 17:00",
        ),
        (
            7,
            1,
            1,
            "M2",
            "Finish",
            "TT_FinMile",
            "TK_NotStart",
            0,
            0,
            0,
            "",
            "",
            "2027-03-10 17:00",
            "2027-03-10 17:00",
            "2027-03-10 17:00",
        ),
    ]
    preds = [
        (1, 2, 1, "PR_FS", 0),
        (2, 3, 1, "PR_FS", 0),
        (3, 4, 2, "PR_FS", 0),
        (4, 5, 4, "PR_FS", 0),
        (5, 7, 5, "PR_SS", 0),
        (6, 6, 1, "PR_FS", 0),
        (7, 7, 6, "PR_FS", 0),
        (8, 7, 3, "PR_FS", 0),
    ]
    proj_rows = [(1, "DEMO", DD)] + [(i, f"P{i}", DD) for i in range(2, projects + 1)]
    if projects > 1:
        tasks.append((99, 2, 1, "X1", "Other project", "TT_Task", "TK_NotStart", 8, 8, 0, "", "", "", "", ""))
    f = tmp_path / "progress.xer"
    f.write_text(
        xer_tables(
            {
                "PROJECT": (["proj_id", "proj_short_name", "last_recalc_date"], proj_rows),
                "CALENDAR": (["clndr_id", "clndr_name", "day_hr_cnt"], [(1, "5d8h", 8), (2, "5d10h", 10)]),
                "TASK": (TASK_F, tasks),
                "TASKPRED": (PRED_F, preds),
            }
        ),
        encoding="cp1252",
    )
    return f


def run_json(argv: list[str], capsys: pytest.CaptureFixture[str]) -> dict:
    check.main([*argv, "--format", "json"])
    return {m["metric"]: m for m in json.loads(capsys.readouterr().out)["metrics"]}


def test_xer_original_duration_calendars_and_progress_metrics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    r = run_json([str(progress_xer(tmp_path))], capsys)
    # DCMA high duration uses the original duration and each activity's calendar
    assert r["high-duration"]["count"] == 1 and r["high-duration"]["examples"] == ["A2 Long task"]
    assert r["out-of-sequence"]["count"] == 1 and "A3" in r["out-of-sequence"]["examples"][0]
    assert r["dangling"]["count"] == 1 and r["dangling"]["examples"] == ["A4 Dangling finish"]


def test_xer_multi_project_needs_a_choice(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = progress_xer(tmp_path, projects=2)
    assert check.main([str(f)]) == 2
    assert "--project" in capsys.readouterr().err
    assert check.main([str(f), "--project", "NOPE"]) == 2
    capsys.readouterr()
    check.main([str(f), "--project", "DEMO", "--format", "json"])
    assert json.loads(capsys.readouterr().out)["activities"] == 7  # X1 of P2 excluded


MSP_PROGRESS = """<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project">
  <Name>Demo</Name><StatusDate>2027-02-01T08:00:00</StatusDate><MinutesPerDay>480</MinutesPerDay>
  <Tasks>
    <Task><UID>1</UID><ID>1</ID><Name>Start</Name><Milestone>1</Milestone><Duration>PT0H0M0S</Duration>
      <PercentComplete>100</PercentComplete><ActualStart>2027-01-04T08:00:00</ActualStart>
      <ActualFinish>2027-01-04T08:00:00</ActualFinish><TotalSlack>0</TotalSlack>
      <Baseline><Number>0</Number><Finish>2027-01-04T08:00:00</Finish></Baseline></Task>
    <Task><UID>2</UID><ID>2</ID><Name>Design</Name><Duration>PT80H0M0S</Duration>
      <Start>2027-01-10T08:00:00</Start><Finish>2027-01-20T17:00:00</Finish>
      <TotalSlack>264000</TotalSlack>
      <Baseline><Number>0</Number><Finish>2027-01-20T17:00:00</Finish></Baseline>
      <PredecessorLink><PredecessorUID>1</PredecessorUID><Type>1</Type><LinkLag>0</LinkLag></PredecessorLink></Task>
    <Task><UID>3</UID><ID>3</ID><Name>Build</Name><Duration>PT80H0M0S</Duration>
      <Start>2027-02-02T08:00:00</Start><Finish>2027-02-12T17:00:00</Finish>
      <TotalSlack>-4800</TotalSlack>
      <PredecessorLink><PredecessorUID>2</PredecessorUID><Type>1</Type><LinkLag>0</LinkLag></PredecessorLink></Task>
    <Task><UID>4</UID><ID>4</ID><Name>Finish</Name><Milestone>1</Milestone><Duration>PT0H0M0S</Duration>
      <Start>2027-02-12T17:00:00</Start><Finish>2027-02-12T17:00:00</Finish>
      <PredecessorLink><PredecessorUID>3</PredecessorUID><Type>1</Type><LinkLag>0</LinkLag></PredecessorLink></Task>
  </Tasks>
</Project>"""


def test_msp_reads_total_slack_dates_and_baseline(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "progress.xml"
    f.write_text(MSP_PROGRESS, encoding="utf-8")
    r = run_json([str(f)], capsys)
    # 264000 tenths of a minute = 440 h = 55 days > 44; -4800 = -8 h
    assert r["high-float"]["examples"] == ["2 Design"]
    assert r["negative-float"]["examples"] == ["3 Build"]
    # Design is forecast to finish before the status date without an actual finish
    assert r["invalid-dates"]["examples"] == ["2 Design"]
    assert r["missed-tasks"]["count"] == 1 and r["bei"]["value"] == 0.5
    assert r["bei"]["unit"] == "ratio" and r["bei"]["count"] == 1 and r["bei"]["of"] == 2


def test_msp_lag_formats_and_baseline_duration(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Build lags: -24000 tenths of a minute at LagFormat 8 (elapsed days) = 40 elapsed h
    # = 13.3 working h; Finish lag: 50 at LagFormat 51 (19 + 32) = 50 % of Build's duration.
    text = (
        MSP.replace("<LinkLag>4800</LinkLag>", "<LinkLag>-24000</LinkLag><LagFormat>8</LagFormat>")
        .replace(
            "<PredecessorUID>3</PredecessorUID><Type>1</Type><LinkLag>0</LinkLag>",
            "<PredecessorUID>3</PredecessorUID><Type>1</Type><LinkLag>50</LinkLag><LagFormat>51</LagFormat>",
        )
        .replace(
            "<Name>Design</Name><Duration>PT480H0M0S</Duration>",
            "<Name>Design</Name><Duration>PT480H0M0S</Duration>"
            "<Baseline><Number>0</Number><Duration>PT80H0M0S</Duration></Baseline>",
        )
    )
    f = tmp_path / "lags.xml"
    f.write_text(text, encoding="utf-8")
    s = check.read_msp(f)
    lags = {(r["pred"], r["succ"]): r for r in s["relationships"]}
    assert lags[("2", "3")]["lag_h"] == pytest.approx(-40 * 8 / 24)
    assert lags[("3", "4")]["lag_h"] == pytest.approx(40.0)  # 50 % (estimated format) of 80 h
    r = run_json([str(f)], capsys)
    assert r["leads"]["count"] == 1 and r["lags"]["count"] == 1
    assert r["high-duration"]["count"] == 0  # baseline 80 h, not the current 480 h


def test_cpli_with_contract_finish(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "progress.xml"
    f.write_text(MSP_PROGRESS, encoding="utf-8")
    # data date 1 Feb, forecast finish 12 Feb (11 days); contract 10 Feb -> (11 - 2) / 11
    r = run_json([str(f), "--contract-finish", "2027-02-10"], capsys)
    assert r["cpli"]["value"] == 0.82 and not r["cpli"]["pass"]
    r = run_json([str(f), "--contract-finish", "2027-03-01"], capsys)
    assert r["cpli"]["pass"]
    assert "cpli" not in run_json([str(f)], capsys)
    assert check.main([str(f), "--contract-finish", "1/3/2027"]) == 2


def test_help_and_bad_hours(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        check.main(["--help"])
    assert exc.value.code == 0
    f = tmp_path / "x.xer"
    f.write_text(xer(GOOD_TASKS, GOOD_PREDS), encoding="cp1252")
    assert check.main([str(f), "--hours-per-day", "0"]) == 2


def baseline_xer(tmp_path: Path) -> Path:
    """Baseline of progress_xer: nothing started, early finish = baseline finish."""
    finishes = {
        "M1": "2027-01-04 08:00",
        "A1": "2027-02-20 17:00",
        "A2": "2027-03-10 17:00",
        "A3": "2027-03-05 17:00",
        "A4": "2027-02-25 17:00",  # due before the data date, not started in the update
        "A5": "2027-02-01 17:00",
        "M2": "2027-03-10 17:00",
    }
    tasks = [
        (i, 1, 1, code, code, "TT_Task", "TK_NotStart", 8, 8, 0, "", "", "", end, end)
        for i, (code, end) in enumerate(finishes.items(), 1)
    ]
    f = tmp_path / "baseline.xer"
    f.write_text(
        xer_tables(
            {
                "PROJECT": (
                    ["proj_id", "proj_short_name", "last_recalc_date"],
                    [(1, "DEMO", "2027-01-04 08:00")],
                ),
                "TASK": (TASK_F, tasks),
            }
        ),
        encoding="cp1252",
    )
    return f


def test_xer_without_baseline_skips_bei(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # P6 Planned Finish follows the early finish of not-started work, so it is never "due":
    # BEI and missed tasks from target_end_date would be inflated; skip them and warn.
    check.main([str(progress_xer(tmp_path)), "--format", "json"])
    captured = capsys.readouterr()
    r = {m["metric"]: m for m in json.loads(captured.out)["metrics"]}
    assert "bei" not in r and "missed-tasks" not in r
    assert "--baseline" in captured.err


def test_xer_with_baseline_counts_not_started_due_work(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    r = run_json([str(progress_xer(tmp_path)), "--baseline", str(baseline_xer(tmp_path))], capsys)
    # due by 2027-03-01: M1, A1, A4, A5; done: M1, A5; missed: A1, A4 (not finished), A5 (late)
    assert r["missed-tasks"]["count"] == 3 and r["missed-tasks"]["of"] == 4
    assert "A4 Dangling finish" in r["missed-tasks"]["examples"]
    assert r["bei"]["value"] == 0.5 and r["bei"]["unit"] == "ratio" and not r["bei"]["pass"]
    assert check.main([str(progress_xer(tmp_path)), "--baseline", str(tmp_path / "none.xer")]) == 2


def test_bei_table_shows_a_ratio_not_percent(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "progress.xml"
    f.write_text(MSP_PROGRESS, encoding="utf-8")
    check.main([str(f)])
    line = next(x for x in capsys.readouterr().out.splitlines() if " bei " in x)
    assert "0.5 (" in line and "%" not in line


def test_relationship_metrics_skip_completed_successors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    r = run_json([str(progress_xer(tmp_path))], capsys)
    # 8 relationships, one into the completed A5: DCMA counts the other 7
    assert r["lags"]["of"] == 7 and r["relationship-types"]["of"] == 7
    assert r["out-of-sequence"]["of"] == 8


def test_issues_and_csv_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = progress_xer(tmp_path)
    assert check.main([str(f), "--format", "issues"]) == 1
    first = json.loads(capsys.readouterr().out)
    check.main([str(f), "--format", "issues"])
    second = json.loads(capsys.readouterr().out)
    assert first["schema"] == "bim-skills/issues@1"
    keys = [i["data"]["key"] for i in first["issues"]]
    assert keys == [i["data"]["key"] for i in second["issues"]] and len(set(keys)) == len(keys)
    oos = [i for i in first["issues"] if i["data"]["metric"] == "out-of-sequence"]
    assert len(oos) == 1 and oos[0]["severity"] == "major" and oos[0]["data"]["activity"] == "A1->A3"
    check.main([str(f), "--format", "csv", "--all-examples"])
    rows = capsys.readouterr().out.splitlines()
    assert rows[0].startswith("metric,pass,value") and any(r.startswith("high-duration,False") for r in rows)


def test_all_examples_lifts_the_cap(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tasks = [
        (i, 1, f"X{i}", f"Orphan {i}", "TT_Task", "TK_NotStart", 8, 0, "", "", "", "", "")
        for i in range(10, 18)
    ]
    f = tmp_path / "orphans.xer"
    f.write_text(xer([*GOOD_TASKS, *tasks], GOOD_PREDS), encoding="cp1252")
    assert len(run_json([str(f)], capsys)["missing-logic"]["examples"]) == 5
    assert len(run_json([str(f), "--all-examples"], capsys)["missing-logic"]["examples"]) == 8


def test_text_encodings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = xer(GOOD_TASKS, GOOD_PREDS).replace("Excavation", "Excavaci\u00f3n")
    f16 = tmp_path / "u16.xer"
    f16.write_text(text, encoding="utf-16")
    assert check.main([str(f16), "--format", "json"]) == 0
    capsys.readouterr()
    bad = tmp_path / "bad.xer"
    bad.write_bytes(text.encode("cp1252") + b"\x81\x8d")
    assert check.main([str(bad)]) == 2


def test_help_is_not_truncated(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        check.main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "against DCMA 14-point style metrics" in out and "--baseline" in out


# --- scheduling-tools: schedule_compare ------------------------------------------------

compare = load_script("plugins/planning/skills/scheduling-tools/scripts/schedule_compare.py")


def test_compare_identical_schedules(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "a.xer"
    f.write_text(xer(GOOD_TASKS, GOOD_PREDS), encoding="cp1252")
    assert compare.main([str(f), str(f)]) == 0
    assert "differing by more than 1.0 day(s): 0" in capsys.readouterr().out


def test_compare_finds_conversion_differences(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "source.xer"
    source.write_text(xer(GOOD_TASKS, GOOD_PREDS), encoding="cp1252")
    moved = [list(t) for t in GOOD_TASKS[:3]]
    moved[2][11] = "2027-02-10 08:00"  # Foundations start moved by two days
    moved[2][12] = "2027-02-23 17:00"
    target = tmp_path / "target.xer"
    target.write_text(
        xer([tuple(t) for t in moved], [(1, 2, 1, "PR_FS", 0), (2, 3, 2, "PR_SS", 0)]), encoding="cp1252"
    )
    assert compare.main([str(source), str(target), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["only_in_source"] == ["M200"] and r["only_in_target"] == []
    assert r["source"]["relationship_types"] == {"FS": 3}
    assert r["target"]["relationship_types"] == {"FS": 1, "SS": 1}
    assert {"activities", "milestones", "relationships", "relationship_types", "finish"} <= set(
        r["totals_differ"]
    )
    (row,) = r["differences"]
    assert row["key"] == "A200" and row["start_days"] == 2.0 and row["finish_days"] == 4.0


def test_compare_mspdi_by_name(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "demo.xml"
    f.write_text(MSP_PROGRESS, encoding="utf-8")
    assert compare.main([str(f), str(f), "--match", "name", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["source"]["activities"] == 4 and r["source"]["milestones"] == 2
    assert r["source"]["start"] == "2027-01-04 08:00"


def test_compare_bad_input(tmp_path: Path) -> None:
    good = tmp_path / "a.xer"
    good.write_text(xer(GOOD_TASKS, GOOD_PREDS), encoding="cp1252")
    assert compare.main([str(good), str(tmp_path / "missing.xml")]) == 2
    bad = tmp_path / "bad.xml"
    bad.write_text("<Root/>", encoding="utf-8")
    assert compare.main([str(good), str(bad)]) == 2


def test_compare_constraint_vocabulary_and_secondary(tmp_path: Path) -> None:
    tasks = [list(t) for t in GOOD_TASKS[:3]]
    tasks[1][8] = "CS_MANDSTART"  # P6 Mandatory Start = MS Project Must Start On
    tasks[2][8] = "CS_MSO"
    rows = [(*t, "CS_MEOA" if i == 2 else "") for i, t in enumerate(tasks)]
    text = xer(rows, [(1, 2, 1, "PR_FS", 0)]).replace("early_end_date", "early_end_date\tcstr_type2")
    f = tmp_path / "c.xer"
    f.write_text(text, encoding="cp1252")
    s = compare.summary(compare.read(f, None))
    assert s["constraints"] == {"finish-no-earlier-than": 1, "must-start-on": 2}
    msp = tmp_path / "c.xml"
    msp.write_text(
        MSP.replace("<ConstraintType>2</ConstraintType>", "<ConstraintType>6</ConstraintType>"), "utf-8"
    )
    assert compare.summary(compare.read(msp, None))["constraints"] == {"finish-no-earlier-than": 1}


def test_compare_duplicate_names_are_not_paired(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "dup.xml"
    f.write_text(MSP_PROGRESS.replace("<Name>Build</Name>", "<Name>Design</Name>"), encoding="utf-8")
    assert compare.main([str(f), str(f), "--match", "name", "--format", "json"]) == 1
    captured = capsys.readouterr()
    r = json.loads(captured.out)
    assert r["unmatched_duplicates"] == ["Design"]
    assert r["only_in_source"] == [] and r["only_in_target"] == []
    assert "1 name(s) used more than once in the source" in captured.err


def test_compare_relationship_pairs_with_equal_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # same number and type of links, but one link moved: counts agree, the pair diff does not
    source = tmp_path / "s.xer"
    source.write_text(xer(GOOD_TASKS, GOOD_PREDS), encoding="cp1252")
    target = tmp_path / "t.xer"
    target.write_text(
        xer(GOOD_TASKS, [(1, 2, 1, "PR_FS", 0), (2, 3, 2, "PR_FS", 0), (3, 4, 2, "PR_FS", 0)]), "cp1252"
    )
    assert compare.main([str(source), str(target), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert "relationships" not in r["totals_differ"] and "relationship_types" not in r["totals_differ"]
    assert r["relationships_removed"] == ["A200 -> M200 FS +0d"]
    assert r["relationships_added"] == ["A100 -> M200 FS +0d"]


def test_compare_update_mode_ignores_expected_date_moves(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    upd6 = tmp_path / "upd06.xer"
    upd6.write_text(xer(GOOD_TASKS, GOOD_PREDS), encoding="cp1252")
    moved = [list(t) for t in GOOD_TASKS]
    moved[2][7] = -16  # Foundations: float 0 -> -2 days, finish slips
    moved[2][12] = moved[3][11] = moved[3][12] = "2027-02-23 17:00"
    upd7 = tmp_path / "upd07.xer"
    upd7.write_text(xer([tuple(t) for t in moved], GOOD_PREDS, data_date="2027-03-01 08:00"), "cp1252")
    assert compare.main([str(upd6), str(upd7)]) == 1  # conversion mode: dates differ
    capsys.readouterr()
    assert compare.main([str(upd6), str(upd7), "--mode", "update", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["totals_differ"] == [] and r["finish_movement_days"] == 4.0
    assert [d["key"] for d in r["differences"]] == ["A200", "M200"]
    # logic change in update mode is a difference
    upd8 = tmp_path / "upd08.xer"
    upd8.write_text(xer(GOOD_TASKS, GOOD_PREDS[:2]), "cp1252")
    assert compare.main([str(upd6), str(upd8), "--mode", "update"]) == 1
    out = capsys.readouterr().out
    assert "relationships removed: 1" in out and "{" not in out  # no Python dicts in the table


def test_compare_critical_set_and_calendars(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a = progress_xer(tmp_path)
    text = a.read_text(encoding="cp1252").replace("5d10h\t10", "5d10h\t9")
    text = text.replace(
        "Dangling finish\tTT_Task\tTK_NotStart\t40\t40\t0",
        "Dangling finish\tTT_Task\tTK_NotStart\t40\t40\t80",
    )
    b = tmp_path / "b.xer"
    b.write_text(text, encoding="cp1252")
    compare.main([str(a), str(b), "--format", "json"])
    r = json.loads(capsys.readouterr().out)
    assert "calendars" in r["totals_differ"]
    assert "5d10h (10 h/d)" in r["source"]["calendars"] and "5d10h (9 h/d)" in r["target"]["calendars"]
    assert r["critical_left"] == ["A4"] and r["critical_joined"] == []


# --- scheduling-fundamentals: cpm_calc ------------------------------------------------

cpm = load_script("plugins/planning/skills/scheduling-fundamentals/scripts/cpm_calc.py")


def cpm_xer(tmp_path: Path, preds: list[tuple]) -> Path:
    """A (5 d) -> B (10 d) -> M (finish); C (3 d) off A with float; D linked SS only into M."""
    rows = [
        (1, 1, 1, "A", "Excavate", "TT_Task", "TK_NotStart", 40, 40, 0, "", "", "", "", ""),
        (2, 1, 1, "B", "Foundations", "TT_Task", "TK_NotStart", 80, 80, 0, "", "", "", "", ""),
        (3, 1, 1, "C", "Drainage", "TT_Task", "TK_NotStart", 24, 24, 0, "", "", "", "", ""),
        (4, 1, 1, "D", "Dangling", "TT_Task", "TK_NotStart", 16, 16, 0, "", "", "", "", ""),
        (5, 1, 1, "M", "Finish", "TT_FinMile", "TK_NotStart", 0, 0, 0, "", "", "", "", ""),
        (6, 1, 1, "L", "Supervision", "TT_LOE", "TK_NotStart", 400, 400, 0, "", "", "", "", ""),
    ]
    f = tmp_path / "cpm.xer"
    f.write_text(
        xer_tables(
            {
                "PROJECT": (
                    ["proj_id", "proj_short_name", "last_recalc_date"],
                    [(1, "DEMO", "2027-03-01 08:00")],
                ),
                "CALENDAR": (["clndr_id", "clndr_name", "day_hr_cnt"], [(1, "5d8h", 8)]),
                "TASK": (TASK_F, rows),
                "TASKPRED": (PRED_F, preds),
            }
        ),
        encoding="cp1252",
    )
    return f


CPM_PREDS = [
    (1, 2, 1, "PR_FS", 0),
    (2, 5, 2, "PR_FS", 0),
    (3, 3, 1, "PR_FS", 0),
    (4, 5, 3, "PR_FS", 0),
    (5, 4, 1, "PR_FS", 0),
    (6, 5, 4, "PR_SS", 0),  # D's finish drives nothing
    (7, 6, 1, "PR_SS", 0),  # LOE: dropped
]


def test_cpm_driving_path_and_float(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cpm.main([str(cpm_xer(tmp_path, CPM_PREDS)), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["finish_workdays"] == 15 and r["finish_activity"] == "M"
    assert [p["code"] for p in r["driving_path"]] == ["A", "B", "M"]
    assert r["zero_float"] == ["A", "B", "M"]
    assert r["finish_date_approx"] == "2027-03-19"  # three weeks of work from Mon 1 Mar 08:00


def test_cpm_critical_path_test(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = cpm_xer(tmp_path, CPM_PREDS)
    assert cpm.main([str(f), "--delay", "B=5", "--delay", "C=10", "--format", "json"]) == 0
    tests = {t["activity"]: t for t in json.loads(capsys.readouterr().out)["critical_path_tests"]}
    assert tests["B"]["finish_moved_days"] == 5 and tests["B"]["pass"]
    assert tests["C"]["total_float_days"] == 7 and tests["C"]["finish_moved_days"] == 3
    # D has float 10 by the backward pass, but its duration drives nothing: delaying it
    # never moves the finish; with 20 days the test expects 10 and fails
    assert cpm.main([str(f), "--delay", "D=20"]) == 1
    assert "FAIL" in capsys.readouterr().out


def test_cpm_loop_and_bad_args(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    looped = cpm_xer(tmp_path, [*CPM_PREDS, (8, 1, 2, "PR_FS", 0)])
    assert cpm.main([str(looped)]) == 2
    assert "logic loop" in capsys.readouterr().err
    f = cpm_xer(tmp_path, CPM_PREDS)
    assert cpm.main([str(f), "--delay", "B"]) == 2
    assert cpm.main([str(f), "--delay", "ZZ=3"]) == 2
    assert cpm.main([str(tmp_path / "none.xer")]) == 2


def test_cpm_mspdi(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "p.xml"
    f.write_text(MSP_PROGRESS, encoding="utf-8")
    assert cpm.main([str(f), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["finish_workdays"] == 20 and [p["code"] for p in r["driving_path"]] == ["2", "3", "4"]


# --- schedule-risk-analysis: qsra -------------------------------------------------------

qsra = load_script("plugins/planning/skills/schedule-risk-analysis/scripts/qsra.py")


def run_qsra(argv: list[str], capsys: pytest.CaptureFixture[str]) -> dict:
    assert qsra.main([*argv, "--format", "json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_qsra_without_ranges_is_deterministic(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    r = run_qsra([str(cpm_xer(tmp_path, CPM_PREDS)), "--iterations", "100"], capsys)
    assert r["deterministic_workdays"] == 15 and set(r["percentiles_workdays"].values()) == {15}
    assert r["criticality_index"][0]["pct"] == 100.0


def test_qsra_ranges_merge_bias_and_risks(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = cpm_xer(tmp_path, CPM_PREDS)
    ranges = tmp_path / "ranges.csv"
    ranges.write_text("code,min,most_likely,max\nB,8,10,16\nC,2,3,14\n", encoding="utf-8")
    args = [str(f), "--ranges", str(ranges), "--iterations", "500", "--seed", "3"]
    r = run_qsra(args, capsys)
    p = r["percentiles_workdays"]
    assert p["P10"] <= p["P50"] <= p["P80"] <= p["P90"] and p["P80"] > 15
    assert r["deterministic_percentile"] < 50  # right-skewed ranges: the CPM date is optimistic
    codes = {c["code"]: c["pct"] for c in r["criticality_index"]}
    assert codes["A"] == 100.0 and 0 < codes["C"] < codes["B"]  # merge bias: C sometimes drives
    assert run_qsra(args, capsys)["percentiles_workdays"] == p  # same seed, same answer
    risks = tmp_path / "risks.csv"
    risks.write_text("id,code,probability,min,most_likely,max\nR1,B,1.0,5,5,5\n", encoding="utf-8")
    r2 = run_qsra([*args, "--risks", str(risks), "--target", "2027-03-22"], capsys)
    assert r2["percentiles_workdays"]["P50"] > p["P50"] and r2["risk_occurrence_pct"] == {"R1": 100.0}
    assert r2["probability_of_target_pct"] == 0.0


def test_qsra_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = cpm_xer(tmp_path, CPM_PREDS)
    bad = tmp_path / "bad.csv"
    bad.write_text("code,min,most_likely,max\nB,12,10,16\n", encoding="utf-8")
    assert qsra.main([str(f), "--ranges", str(bad)]) == 2
    assert "min <= most_likely <= max" in capsys.readouterr().err
    assert qsra.main([str(f), "--default-range", "1.2,1,1.1"]) == 2
    assert qsra.main([str(f), "--iterations", "10"]) == 2
    assert qsra.main([str(f), "--target", "31/12/2027"]) == 2


# --- schedule-updating: update_trend / delay-analysis: windows_analysis ------------------

trend = load_script("plugins/planning/skills/schedule-updating/scripts/update_trend.py")
windows = load_script("plugins/planning/skills/delay-analysis/scripts/windows_analysis.py")


def update_files(tmp_path: Path) -> list[Path]:
    """Three monthly updates: Foundations slips 4 days, then 3 more and a link is added."""
    files = []
    for n, (dd, found_end, tf) in enumerate(
        [
            ("2027-02-01 08:00", "2027-02-19 17:00", 0),
            ("2027-03-01 08:00", "2027-02-23 17:00", -32),
            ("2027-04-01 08:00", "2027-02-26 17:00", -56),
        ],
        1,
    ):
        tasks = [list(t) for t in GOOD_TASKS]
        tasks[2][7] = tf
        tasks[2][12] = tasks[3][11] = tasks[3][12] = found_end
        tasks[1][7] = 40  # Excavation has a week of float
        preds = GOOD_PREDS + ([(4, 4, 2, "PR_FS", 0)] if n == 3 else [])
        f = tmp_path / f"UPD0{n}.xer"
        f.write_text(xer([tuple(t) for t in tasks], preds, data_date=dd), encoding="cp1252")
        files.append(f)
    return files


def test_update_trend(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = update_files(tmp_path)
    assert trend.main([str(files[2]), str(files[0]), str(files[1]), "--format", "json"]) == 0
    captured = capsys.readouterr()
    rows = json.loads(captured.out)
    assert "out of data-date order" in captured.err
    assert [r["update"] for r in rows] == ["UPD01.xer", "UPD02.xer", "UPD03.xer"]
    assert [r["slip_prev_days"] for r in rows] == [None, 4.0, 3.0] and rows[2]["slip_total_days"] == 7.0
    assert [r["min_float_days"] for r in rows] == [0.0, -4.0, -7.0]
    assert rows[2]["links_added"] == 1 and rows[1]["links_added"] == 0
    assert trend.main([str(files[0]), "--format", "csv"]) == 2
    assert trend.main([str(files[0]), str(files[1]), "--milestone", "NOPE"]) == 2


def test_windows_analysis(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files = update_files(tmp_path)
    assert windows.main([*map(str, files), "--milestone", "M200", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert [w["delay_days"] for w in r["windows"]] == [4.0, 3.0]
    first = r["windows"][0]
    assert (
        first["critical_slips"][0]["code"] in ("A200", "M200")
        and first["critical_slips"][0]["finish_slip_days"] == 4.0
    )
    assert r["reconciliation"]["reconciles"] and r["reconciliation"]["total_movement_days"] == 7.0
    assert windows.main([*map(str, files)]) == 0
    assert "reconciles" in capsys.readouterr().out
    same = tmp_path / "copy.xer"
    same.write_bytes(files[0].read_bytes())
    assert windows.main([str(files[0]), str(same)]) == 2  # two files with one data date


# --- primavera-p6: xer_summary ----------------------------------------------------------

xsum = load_script("plugins/planning/skills/primavera-p6/scripts/xer_summary.py")


def test_xer_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = xer_tables(
        {
            "PROJECT": (
                ["proj_id", "proj_short_name", "last_recalc_date", "critical_path_type", "scd_end_date"],
                [(1, "DEMO", "2027-02-01 08:00", "CT_DrivPath", "2027-06-30 17:00")],
            ),
            "SCHEDOPTIONS": (
                ["schedoptions_id", "proj_id", "sched_retained_logic", "sched_float_type", "odd_field"],
                [(1, 1, "Y", "FT_Smallest", "x")],
            ),
            "CALENDAR": (
                ["clndr_id", "clndr_name", "clndr_type", "day_hr_cnt", "clndr_data"],
                [
                    (1, "Global 5d", "CA_Base", 8, "(0||Exceptions()((0||0(d|46023)())(0||1(d|46024)())))"),
                    (2, "Night", "CA_Project", 10, ""),
                ],
            ),
            "ACTVTYPE": (
                ["actv_code_type_id", "actv_code_type", "actv_code_type_scope"],
                [(1, "Area", "AS_Global")],
            ),
            "TASK": (
                ["task_id", "proj_id", "clndr_id", "task_code", "task_type", "status_code"],
                [(1, 1, 1, "A1", "TT_Task", "TK_Active"), (2, 1, 1, "M1", "TT_FinMile", "TK_NotStart")],
            ),
            "TASKPRED": (
                ["task_pred_id", "task_id", "pred_task_id", "proj_id", "pred_proj_id"],
                [(1, 2, 1, 1, 1), (2, 1, 99, 1, 7)],
            ),
        }
    )
    f = tmp_path / "in.xer"
    f.write_text(text, encoding="cp1252")
    assert xsum.main([str(f), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["p6_version"] == "19.12" and r["activities"] == 2 and r["external_relationships"] == 1
    opts = r["projects"][0]["options"]
    assert any(v == "CT_DrivPath" for v in opts.values()) and opts["odd_field"] == "x"
    cal = {c["name"]: c for c in r["calendars"]}
    assert cal["Global 5d"]["exception_days_approx"] == 2 and not cal["Night"]["used_by_activities"]
    assert any("global calendar" in w for w in r["warnings"]) and any(
        "global activity code" in w for w in r["warnings"]
    )
    assert xsum.main([str(f)]) == 0
    assert "Out-of-sequence: retained logic" in capsys.readouterr().out
    assert xsum.main([str(tmp_path / "none.xer")]) == 2
    bad = tmp_path / "bad.xer"
    bad.write_text("hello", encoding="utf-8")
    assert xsum.main([str(bad)]) == 2


# --- P0/P1 review fixes: finish endpoints, target, milestones, inactive tasks, BEI, calendars


def test_cpm_critical_path_test_uses_parallel_open_end(tmp_path: Path, capsys) -> None:
    # D has no successor now: it is an open end parallel to the M finish milestone. Delaying
    # it past 15 days must move the project finish; the old fixed deterministic end at M
    # reported no movement and failed a valid critical path test.
    preds = [p for p in CPM_PREDS if p[0] != 6]
    f = cpm_xer(tmp_path, preds)
    assert cpm.main([str(f), "--delay", "D=20", "--format", "json"]) == 0
    tests = {t["activity"]: t for t in json.loads(capsys.readouterr().out)["critical_path_tests"]}
    assert tests["D"]["total_float_days"] == 8.0
    assert tests["D"]["finish_moved_days"] == 12.0 and tests["D"]["pass"]


def test_cpm_reports_dangling_ss_ff_links(tmp_path: Path, capsys) -> None:
    f = cpm_xer(tmp_path, CPM_PREDS)
    assert cpm.main([str(f), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert "D" in r["dangling_finishes"]  # D has only an SS successor
    assert r["dangling"] == ["D"]
    assert r["dangling_starts"] == []


def test_qsra_target_same_day_counts_and_rejects_missing_data_date(tmp_path: Path, capsys) -> None:
    f = cpm_xer(tmp_path, CPM_PREDS)
    r = run_qsra([str(f), "--target", "2027-03-19", "--iterations", "100"], capsys)
    # 15 working days from Mon 2027-03-01 08:00 end on Fri 2027-03-19. A finish on the
    # target date counts as meeting it, even though the target parses as midnight.
    assert r["deterministic_date"] == "2027-03-19"
    assert r["probability_of_target_pct"] == 100.0

    no_dd = tmp_path / "no-dd.xer"
    no_dd.write_text(xer(GOOD_TASKS, GOOD_PREDS, data_date=""), encoding="cp1252")
    assert qsra.main([str(no_dd), "--target", "2027-03-22"]) == 2
    assert "data date" in capsys.readouterr().err


def test_qsra_finish_uses_parallel_open_end(tmp_path: Path, capsys) -> None:
    # D has no successor: with a long range it can become the longest open end. The old
    # fixed deterministic M endpoint kept P80 at 15 days.
    preds = [p for p in CPM_PREDS if p[0] != 6]
    f = cpm_xer(tmp_path, preds)
    ranges = tmp_path / "ranges.csv"
    ranges.write_text("code,min,most_likely,max\nD,2,2,30\n", encoding="utf-8")
    r = run_qsra([str(f), "--ranges", str(ranges), "--iterations", "500", "--seed", "3"], capsys)
    assert r["deterministic_workdays"] == 15 and r["finish_activity"] == "M"
    assert r["percentiles_workdays"]["P80"] > 15


def test_update_trend_missing_milestone_does_not_rebase_total_slip(tmp_path: Path, capsys) -> None:
    no_milestone = [t for t in GOOD_TASKS if t[2] != "M200"]
    first = tmp_path / "u1.xer"
    first.write_text(xer(no_milestone, GOOD_PREDS, data_date="2027-02-01 08:00"), encoding="cp1252")
    second = tmp_path / "u2.xer"
    second.write_text(xer(GOOD_TASKS, GOOD_PREDS, data_date="2027-03-01 08:00"), encoding="cp1252")
    assert trend.main([str(first), str(second), "--milestone", "M200", "--format", "json"]) == 0
    captured = capsys.readouterr()
    assert "missing" in captured.err and "u1.xer" in captured.err
    rows = json.loads(captured.out)
    assert rows[0]["forecast_finish"] is None and rows[0]["slip_total_days"] is None
    assert rows[1]["slip_prev_days"] is None and rows[1]["slip_total_days"] is None


def test_schedule_check_issues_reports_bei_failure(tmp_path: Path, capsys) -> None:
    f = progress_xer(tmp_path)
    base = baseline_xer(tmp_path)
    assert check.main([str(f), "--baseline", str(base), "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    bei = [i for i in doc["issues"] if i["data"]["metric"] == "bei"]
    assert len(bei) == 1 and bei[0]["severity"] == "major"
    assert "0.5" in bei[0]["title"]
    assert len({i["data"]["key"] for i in doc["issues"]}) == len(doc["issues"])


def test_msp_inactive_tasks_are_ignored(tmp_path: Path, capsys) -> None:
    inactive = (
        "<Task><UID>9</UID><ID>9</ID><Name>Old cancelled work</Name><Active>0</Active>"
        "<Duration>PT400H0M0S</Duration><Start>2020-01-01T08:00:00</Start>"
        "<Finish>2020-03-01T17:00:00</Finish><TotalSlack>0</TotalSlack></Task>"
    )
    f = tmp_path / "inactive.xml"
    f.write_text(MSP.replace("</Tasks>", inactive + "</Tasks>"), encoding="utf-8")
    assert check.main([str(f), "--format", "json"]) == 1
    doc = json.loads(capsys.readouterr().out)
    r = {m["metric"]: m for m in doc["metrics"]}
    assert doc["activities"] == 4
    assert "Old cancelled work" not in r["invalid-dates"]["examples"]
    assert r["high-duration"]["count"] == 1  # Design only; the inactive 400 h task is excluded
    assert compare.main([str(f), str(f), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["source"]["activities"] == 4


def test_compare_xer_mspdi_calendars_match(tmp_path: Path, capsys) -> None:
    xer_file = tmp_path / "cal.xer"
    xer_file.write_text(
        xer_tables(
            {
                "PROJECT": (
                    ["proj_id", "proj_short_name", "last_recalc_date"],
                    [(1, "DEMO", "2027-02-01 08:00")],
                ),
                "CALENDAR": (["clndr_id", "clndr_name", "day_hr_cnt"], [(1, "Standard", 8)]),
                "TASK": (
                    TASK_F,
                    [
                        (
                            1,
                            1,
                            1,
                            "A1",
                            "Task",
                            "TT_Task",
                            "TK_NotStart",
                            8,
                            8,
                            0,
                            "",
                            "",
                            "2027-02-01 08:00",
                            "2027-02-02 17:00",
                            "2027-02-02 17:00",
                        )
                    ],
                ),
                "TASKPRED": (PRED_F, []),
            }
        ),
        encoding="cp1252",
    )
    msp = """<?xml version="1.0" encoding="UTF-8"?>
<Project xmlns="http://schemas.microsoft.com/project">
  <Name>Demo</Name><StatusDate>2027-02-01T08:00:00</StatusDate>
  <MinutesPerDay>480</MinutesPerDay><CalendarUID>1</CalendarUID>
  <Calendars><Calendar><UID>1</UID><Name>Standard</Name><IsBaseCalendar>1</IsBaseCalendar></Calendar></Calendars>
  <Tasks><Task><UID>1</UID><ID>1</ID><Name>Task</Name>
    <Start>2027-02-01T08:00:00</Start><Finish>2027-02-02T17:00:00</Finish>
    <Duration>PT8H0M0S</Duration><TotalSlack>0</TotalSlack><CalendarUID>1</CalendarUID></Task></Tasks>
</Project>"""
    msp_file = tmp_path / "cal.xml"
    msp_file.write_text(msp, encoding="utf-8")
    assert compare.main([str(xer_file), str(msp_file), "--match", "name", "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["source"]["calendars"] == r["target"]["calendars"] == ["Standard (8 h/d)"]
    assert "calendars" not in r["totals_differ"]


def test_primavera_p6_tracks_version_26() -> None:
    text = (
        Path(__file__).resolve().parents[1] / "plugins" / "planning" / "skills" / "primavera-p6" / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "Version 26" in text and "Version 25" not in text


def test_schedule_updating_does_not_use_cross_skill_relative_path() -> None:
    text = (
        Path(__file__).resolve().parents[1]
        / "plugins"
        / "planning"
        / "skills"
        / "schedule-updating"
        / "SKILL.md"
    ).read_text(encoding="utf-8")
    assert "../scheduling-tools" not in text
    assert "scheduling-tools" in text


def test_every_planning_skill_has_quality_evals() -> None:
    skills = Path(__file__).resolve().parents[1] / "plugins" / "planning" / "skills"
    for skill in sorted(skills.iterdir()):
        if not (skill / "SKILL.md").is_file():
            continue
        path = skill / "evals" / "evals.json"
        assert path.is_file(), f"{skill.name} has no quality evals"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["skill_name"] == skill.name and len(data["evals"]) >= 2


def test_copied_readers_agree(tmp_path: Path) -> None:
    """The XER/MSPDI readers are copied into each skill (self-contained); keep them in step."""
    xer_file = progress_xer(tmp_path)
    msp_file = tmp_path / "p.xml"
    msp_file.write_text(MSP_PROGRESS, encoding="utf-8")
    for f in (xer_file, msp_file):
        a = check.read(f, None, None)
        b = compare.read(f, None)
        c = trend.read(f, None)
        d = windows.read(f, None)
        assert len(a["activities"]) == len(b["activities"]) == len(c["activities"]) == len(d["activities"])
        assert len(a["relationships"]) == len(b["relationships"]) == len(c["relationships"])
        assert a["data_date"] == b["data_date"] == c["data_date"]
        e = cpm.read(f, None)
        assert len(e["relationships"]) == len(a["relationships"])
        assert cpm.read_xer.__code__.co_code == qsra.read_xer.__code__.co_code
