"""Tests for the planning plugin script (schedule quality check on XER and MSPDI XML)."""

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
    assert "high-float" not in r and "invalid-dates" not in r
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
