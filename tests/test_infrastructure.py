"""Tests for the infrastructure plugin's admin scripts (prompt-injection-scan: test_security.py).

All inputs are synthetic and built here.
"""

from __future__ import annotations

import codecs
import filecmp
import json
from pathlib import Path

import pytest
from conftest import load_script

ROOT = Path(__file__).resolve().parents[1]
SKILLS = "plugins/infrastructure/skills"
ADDIN = f"{SKILLS}/software-deployment/scripts/addin_inventory.py"


def test_every_infrastructure_skill_has_output_quality_evals() -> None:
    for skill in sorted((ROOT / SKILLS).iterdir()):
        path = skill / "evals" / "evals.json"
        assert path.is_file(), f"{skill.name} has no evals/evals.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["skill_name"] == skill.name and data["evals"]
        for case in data["evals"]:
            assert set(case) == {"id", "prompt", "expected_output", "files", "assertions"}
            assert case["prompt"].strip() and case["expected_output"].strip() and case["assertions"]


# ---------------------------------------------------------------- addin_inventory


def manifest(path: Path, name: str, addin_id: str, assembly: str, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n<RevitAddIns>\n  <AddIn Type="Application">\n'
        f"    <Name>{name}</Name>\n    <Assembly>{assembly}</Assembly>\n"
        f"    <AddInId>{addin_id}</AddInId>\n    <FullClassName>X.App</FullClassName>\n"
        "    <VendorId>ACME</VendorId>\n  </AddIn>\n</RevitAddIns>\n"
    )
    path.write_bytes(
        xml.encode(encoding) if encoding != "utf-16" else codecs.BOM_UTF16_LE + xml.encode("utf-16-le")
    )
    return path


def dll(path: Path, framework: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ\x00\x00" + framework.encode() + b"\x00padding")
    return path


@pytest.fixture()
def machine(tmp_path: Path) -> Path:
    """A fake C: drive with per-user, ProgramData and Program Files add-in folders."""
    pd = tmp_path / "ProgramData" / "Autodesk" / "Revit" / "Addins"
    pf = tmp_path / "Program Files" / "Autodesk" / "Revit" / "Addins"
    user = tmp_path / "Users" / "ann" / "AppData" / "Roaming" / "Autodesk" / "Revit" / "Addins"
    dll(pd / "2026" / "Tools" / "Tools.dll", ".NETCoreApp,Version=v8.0")
    manifest(
        pd / "2026" / "Tools.addin", "Firm Tools", "11111111-1111-1111-1111-111111111111", "Tools\\Tools.dll"
    )
    # Copied forward to 2027 in the old folder: Revit 2027 never reads it.
    dll(pd / "2027" / "Tools" / "Tools.dll", ".NETCoreApp,Version=v10.0")
    manifest(
        pd / "2027" / "Tools.addin", "Firm Tools", "22222222-2222-2222-2222-222222222222", "Tools\\Tools.dll"
    )
    # Missing DLL, UTF-16 manifest.
    manifest(
        pf / "2027" / "Ghost.addin", "Ghost", "33333333-3333-3333-3333-333333333333", "Ghost.dll", "utf-16"
    )
    # Same AddInId twice for 2026, and a .NET Framework DLL on 2026.
    dll(user / "2026" / "Old.dll", ".NETFramework,Version=v4.8")
    manifest(user / "2026" / "Old.addin", "Old Tools", "11111111-1111-1111-1111-111111111111", "Old.dll")
    # Unreadable manifest.
    (user / "2026" / "Broken.addin").write_text("<RevitAddIns><AddIn>", encoding="utf-8")
    return tmp_path


@pytest.fixture(scope="module")
def inventory():
    return load_script(ADDIN)


def test_addin_inventory_flags(inventory, machine, capsys):
    assert inventory.main(["--root", str(machine), "--format", "json"]) == 1
    rows = json.loads(capsys.readouterr().out)
    flags = {(r["year"], r["scope"], r["name"]): " | ".join(r["flags"]) for r in rows}
    assert "programdata-2027" in flags[("2027", "programdata", "Firm Tools")]
    assert "missing-assembly" in flags[("2027", "programfiles", "Ghost")]
    assert "duplicate-id" in flags[("2026", "programdata", "Firm Tools")]
    assert "duplicate-id" in flags[("2026", "user", "Old Tools")]
    assert "framework" in flags[("2026", "user", "Old Tools")]
    assert any("unreadable" in f for f in flags.values())
    ok = next(r for r in rows if r["year"] == "2026" and r["scope"] == "programdata")
    assert ok["framework"] == "net8.0"


def test_addin_inventory_expect_and_issues(inventory, machine, tmp_path, capsys):
    expect = tmp_path / "standard.json"
    expect.write_text(json.dumps({"2026": ["Firm Tools", "Clash Helper"]}), encoding="utf-8")
    out = tmp_path / "issues.json"
    assert (
        inventory.main(
            ["--root", str(machine), "--expect", str(expect), "--format", "issues", "-o", str(out)]
        )
        == 1
    )
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["schema"] == "bim-skills/issues@1"
    labels = {i["labels"][-1] for i in report["issues"]}
    assert {"missing-standard", "not-standard", "programdata-2027"} <= labels
    keys = [i["data"]["key"] for i in report["issues"]]
    assert len(keys) == len(set(keys))
    # Stable keys across runs.
    assert (
        inventory.main(
            ["--root", str(machine), "--expect", str(expect), "--format", "issues", "-o", str(out)]
        )
        == 1
    )
    again = json.loads(out.read_text(encoding="utf-8"))
    assert keys == [i["data"]["key"] for i in again["issues"]]
    capsys.readouterr()


def test_addin_inventory_clean_and_errors(inventory, tmp_path, capsys):
    good = tmp_path / "Program Files" / "Autodesk" / "Revit" / "Addins" / "2027"
    dll(good / "A.dll", ".NETCoreApp,Version=v10.0")
    manifest(good / "A.addin", "A", "44444444-4444-4444-4444-444444444444", "A.dll")
    assert inventory.main(["--root", str(tmp_path)]) == 0
    assert "0 flagged" in capsys.readouterr().out
    assert inventory.main(["--root", str(tmp_path / "nope")]) == 2
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    assert inventory.main(["--root", str(tmp_path), "--expect", str(bad)]) == 2
    assert "error:" in capsys.readouterr().err
    empty = tmp_path / "empty"
    empty.mkdir()
    assert inventory.main(["--root", str(empty)]) == 0
    assert "warning: no .addin" in capsys.readouterr().err


def test_addin_inventory_copies_are_identical():
    """it-support ships the same script; the skills stay self-contained."""
    other = ROOT / SKILLS / "it-support" / "scripts" / "addin_inventory.py"
    assert filecmp.cmp(ROOT / ADDIN, other, shallow=False)


def bundle_manifest(root: Path, name: str, years: tuple[str, str] | None) -> Path:
    contents = root / "ProgramData" / "Autodesk" / "ApplicationPlugins" / f"{name}.bundle" / "Contents"
    contents.mkdir(parents=True)
    if years is None:
        (contents / "PackageContents.xml").write_text("<ApplicationPackage/>", encoding="utf-8")
    else:
        (contents / "PackageContents.xml").write_text(
            "<ApplicationPackage><Components><RuntimeRequirements "
            f'SeriesMin="R{years[0]}" SeriesMax="R{years[1]}" />'
            "</Components></ApplicationPackage>",
            encoding="utf-8",
        )
    dll(contents / f"{name}.dll", ".NETCoreApp,Version=v8.0")
    manifest(contents / f"{name}.addin", name, "55555555-5555-5555-5555-555555555555", f"{name}.dll")
    return contents


def test_addin_inventory_bundle_reads_package_contents_years(inventory, tmp_path, capsys):
    bundle_manifest(tmp_path, "Firm Tools", ("2025", "2027"))
    expect = tmp_path / "standard.json"
    expect.write_text(json.dumps({"2027": ["Firm Tools"]}), encoding="utf-8")
    code = inventory.main(["--root", str(tmp_path), "--expect", str(expect), "--format", "json"])
    assert code == 1
    rows = json.loads(capsys.readouterr().out)
    firm = next(r for r in rows if r["name"] == "Firm Tools")
    assert firm["year"] == "bundle" and firm["years"] == ["2025", "2026", "2027"]
    assert any(f.startswith("programdata-2027") for f in firm["flags"])
    assert not any(f.startswith("missing-standard") for f in firm["flags"])


def test_addin_inventory_bundle_without_year_is_unknown_not_missing(inventory, tmp_path, capsys):
    bundle_manifest(tmp_path, "Firm Tools", None)
    expect = tmp_path / "standard.json"
    expect.write_text(json.dumps({"2027": ["Firm Tools"]}), encoding="utf-8")
    code = inventory.main(["--root", str(tmp_path), "--expect", str(expect), "--format", "json"])
    assert code == 1
    rows = json.loads(capsys.readouterr().out)
    firm = next(r for r in rows if r["name"] == "Firm Tools")
    assert firm["year"] == "bundle" and firm["years"] == []
    assert any(f.startswith("bundle-year-unknown") for f in firm["flags"])
    assert not any(f.startswith("missing-standard") for f in firm["flags"])


# ---------------------------------------------------------------- sla_report

SLA = f"{SKILLS}/help-desk/scripts/sla_report.py"


@pytest.fixture(scope="module")
def sla():
    return load_script(SLA)


def tickets_csv(tmp_path: Path, rows: list[str], encoding: str = "utf-8-sig") -> Path:
    path = tmp_path / "tickets.csv"
    header = "ID,Priority,Category,Created,First_Response,Resolved,Reopened,CSAT,Summary"
    path.write_text("\n".join([header, *rows]) + "\n", encoding=encoding)
    return path


def test_sla_report_numbers(sla, tmp_path, capsys):
    path = tickets_csv(
        tmp_path,
        [
            "1,P1,Design software,2026-12-01 09:00,2026-12-01 09:10,2026-12-01 12:00,no,5,Licence error",
            "2,P1,Design software,2026-12-02 09:00,2026-12-02 10:00,2026-12-03 09:00,yes,2,Licence error",
            "3,P3,Design software,2026-12-10 09:00,2026-12-10 11:00,,,,Crash",
            "4,P3,Printing,2026-11-01 09:00,2026-11-01 10:00,,,,Plotter",
            "5,P2,CDE access,2026-12-15 09:00,,,,,Partner access",
            "6,P9,Hardware,2026-12-16 09:00,,,,,Mouse",
        ],
    )
    assert sla.main([str(path), "--format", "json", "--as-of", "2026-12-18"]) == 0
    captured = capsys.readouterr()
    r = json.loads(captured.out)
    p1 = r["per_priority"]["P1"]
    assert p1["first_response_within_pct"] == 50.0  # 10 min ok, 60 min > 15 min
    assert p1["resolution_within_pct"] == 50.0  # 3 h ok, 24 h > 8 h
    assert r["reopen_rate_pct"] == 50.0
    assert r["csat_average"] == 3.5
    assert r["backlog_by_age"]["> 30 days"] == 1 and r["backlog_by_age"]["7-30 days"] == 1
    assert r["problem_candidates"] == [{"category": "Design software", "tickets": 3, "days": 30}]
    assert r["unknown_priorities"] == ["P9"]
    assert "no SLA target for priority 'P9'" in captured.err


def test_sla_report_override_table_and_errors(sla, tmp_path, capsys):
    path = tickets_csv(
        tmp_path,
        ["1,P1,Network,2026-12-01T09:00:00Z,2026-12-01T09:40:00Z,2026-12-01T10:00:00Z,0,,VPN"],
        "utf-16",
    )
    assert sla.main([str(path), "--as-of", "2026-12-02", "--sla", "P1=1:8"]) == 0
    assert "100.0%" in capsys.readouterr().out
    bad = tmp_path / "bad.csv"
    bad.write_text("id,priority\n1,P1\n", encoding="utf-8")
    assert sla.main([str(bad)]) == 2
    assert "lacks column" in capsys.readouterr().err
    assert sla.main([str(path), "--sla", "P1"]) == 2
    assert sla.main([str(tmp_path / "none.csv")]) == 2
    capsys.readouterr()


def test_sla_unanswered_tickets_count_as_first_response_breach(sla, tmp_path, capsys):
    path = tickets_csv(
        tmp_path,
        [
            "1,P1,Design software,2026-12-01 09:00,2026-12-01 09:05,,,,Answered fast",
            "2,P1,Design software,2026-12-01 09:00,,,,,Never answered",
            "3,P1,Design software,2026-12-01 09:00,,,,,Never answered",
            "4,P1,Design software,2026-12-01 09:00,,,,,Never answered",
        ],
    )
    assert sla.main([str(path), "--format", "json", "--as-of", "2026-12-03"]) == 0
    p1 = json.loads(capsys.readouterr().out)["per_priority"]["P1"]
    assert p1["eligible"] == 4 and p1["unanswered"] == 3
    assert p1["first_response_within_pct"] == 25.0  # only the answered ticket is within 15 minutes
    assert p1["open_past_target"] == 4
    assert p1["resolution_within_pct"] == 0.0


def test_sla_open_tickets_past_target_count_against_resolution(sla, tmp_path, capsys):
    path = tickets_csv(
        tmp_path,
        [
            "1,P1,Network,2026-12-01 09:00,2026-12-01 09:05,2026-12-01 12:00,,,On time",
            "2,P1,Network,2026-12-01 09:00,2026-12-01 09:05,,,,Still open",
            "3,P1,Network,2026-12-03 20:00,2026-12-03 20:05,,,,Not due yet",
        ],
    )
    assert sla.main([str(path), "--format", "json", "--as-of", "2026-12-03"]) == 0
    p1 = json.loads(capsys.readouterr().out)["per_priority"]["P1"]
    assert p1["eligible"] == 3 and p1["resolved"] == 1
    assert p1["first_response_within_pct"] == 100.0
    assert p1["open_past_target"] == 1  # only ticket 2 is past the 8 h resolution target
    assert p1["resolution_within_pct"] == 50.0


def test_sla_date_only_as_of_includes_that_day(sla, tmp_path, capsys):
    path = tickets_csv(
        tmp_path,
        ["1,P1,Network,2026-12-17 09:00,2026-12-17 09:10,,,5,Same-day ticket"],
    )
    assert sla.main([str(path), "--format", "json", "--as-of", "2026-12-17"]) == 0
    p1 = json.loads(capsys.readouterr().out)["per_priority"]["P1"]
    assert p1["eligible"] == 1 and p1["unanswered"] == 0
    assert p1["first_response_within_pct"] == 100.0


def test_sla_report_reads_semicolon_csv(sla, tmp_path, capsys):
    path = tmp_path / "tickets.csv"
    path.write_text(
        "ID;Priority;Category;Created;First_Response;Resolved;Reopened;CSAT;Summary\n"
        "1;P1;Network;2026-12-01 09:00;2026-12-01 09:10;;;5;VPN\n",
        encoding="utf-8",
    )
    assert sla.main([str(path), "--format", "json", "--as-of", "2026-12-02"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["tickets"] == 1
    assert report["per_priority"]["P1"]["first_response_within_pct"] == 100.0


def test_sla_report_unwritable_output_is_an_error(sla, tmp_path, capsys):
    path = tickets_csv(
        tmp_path,
        ["1,P1,Network,2026-12-01 09:00,2026-12-01 09:10,,,5,VPN"],
    )
    out = tmp_path / "missing-folder" / "report.json"
    assert sla.main([str(path), "--output", str(out)]) == 2
    assert "error: cannot write" in capsys.readouterr().err


# ---------------------------------------------------------------- ai_register_check

AIREG = f"{SKILLS}/ai-security/scripts/ai_register_check.py"


@pytest.fixture(scope="module")
def aireg():
    return load_script(AIREG)


def test_ai_register_asset_is_clean(aireg, capsys):
    asset = ROOT / SKILLS / "ai-security" / "assets" / "ai-tool-register.csv"
    assert aireg.main([str(asset), "--as-of", "2026-12-17"]) == 0
    assert "0 finding" in capsys.readouterr().out


def test_ai_register_flags(aireg, tmp_path, capsys):
    path = tmp_path / "reg.csv"
    path.write_text(
        "tool,owner,data_classes_allowed,trains_on_customer_data,dpa_signed,approval_status,review_date,"
        "agent_permissions,kill_switch,notes\n"
        "Chat A,IT,Internal;Confidential,Unknown,No,Approved,2026-01-01,read,,\n"
        "Agent B,,Restricted,No,Yes,Pilot,2027-06-01,read;write,,\n"
        "Bot C,None,,Unknown,No,Blocked (shadow AI),2026-01-01,send,,\n"
        "Agent D,BIM,Restricted,No,Yes,Approved,2027-06-01,write,Revoke token,"
        "Approved in writing by director 2026-11\n",
        encoding="cp1252",
    )
    out = tmp_path / "issues.json"
    assert aireg.main([str(path), "--as-of", "2026-12-17", "--format", "issues", "-o", str(out)]) == 1
    issues = json.loads(out.read_text(encoding="utf-8"))["issues"]
    got = {(i["data"]["tool"], i["labels"][-1]) for i in issues}
    assert got == {
        ("Chat A", "review-overdue"),
        ("Chat A", "trains-on-confidential"),
        ("Chat A", "no-dpa"),
        ("Agent B", "restricted-unapproved"),
        ("Agent B", "no-owner"),
        ("Agent B", "no-kill-switch"),
        ("Bot C", "review-overdue"),
    }
    assert next(i for i in issues if i["labels"][-1] == "trains-on-confidential")["severity"] == "critical"


def test_ai_register_errors(aireg, tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("tool,owner\nX,Y\n", encoding="utf-8")
    assert aireg.main([str(bad)]) == 2
    assert aireg.main([str(bad), "--as-of", "yesterday"]) == 2
    assert "error:" in capsys.readouterr().err


def test_ai_register_kill_switch_no_or_unknown_counts_as_missing(aireg, tmp_path, capsys):
    path = tmp_path / "reg.csv"
    path.write_text(
        "tool,owner,data_classes_allowed,trains_on_customer_data,dpa_signed,approval_status,"
        "review_date,agent_permissions,kill_switch,notes\n"
        "Agent No,IT,Internal,No,Yes,Approved,2027-06-01,write,No,\n"
        "Agent Unknown,IT,Internal,No,Yes,Approved,2027-06-01,write,unknown,\n"
        "Agent NA,IT,Internal,No,Yes,Approved,2027-06-01,send,n/a,\n"
        "Agent Colon,IT,Internal,No,Yes,Approved,2027-06-01,write,Kill switch: No,\n"
        "Agent OK,IT,Internal,No,Yes,Approved,2027-06-01,write,Disable the enterprise app in Entra ID,\n",
        encoding="utf-8",
    )
    assert aireg.main([str(path), "--as-of", "2026-12-17", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    flagged = {i["data"]["tool"] for i in issues if i["labels"][-1] == "no-kill-switch"}
    assert flagged == {"Agent No", "Agent Unknown", "Agent NA", "Agent Colon"}


def test_ai_register_dpa_na_only_accepted_on_premises(aireg, tmp_path, capsys):
    path = tmp_path / "reg.csv"
    path.write_text(
        "tool,owner,data_classes_allowed,trains_on_customer_data,dpa_signed,data_storage_and_region,"
        "approval_status,review_date,agent_permissions,kill_switch,notes\n"
        "Cloud NA,IT,Confidential,No,N/A,EU tenant,Approved,2027-06-01,read,,\n"
        "Cloud NotApplicable,IT,Confidential,No,not applicable,Vendor cloud,Approved,2027-06-01,read,,\n"
        "OnPrem NA,IT,Confidential,No,n/a,On-premises,Approved,2027-06-01,read,,\n",
        encoding="utf-8",
    )
    assert aireg.main([str(path), "--as-of", "2026-12-17", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    flagged = {i["data"]["tool"] for i in issues if i["labels"][-1] == "no-dpa"}
    assert flagged == {"Cloud NA", "Cloud NotApplicable"}


def test_ai_register_restricted_needs_affirmative_approval(aireg, tmp_path, capsys):
    path = tmp_path / "reg.csv"
    path.write_text(
        "tool,owner,data_classes_allowed,trains_on_customer_data,dpa_signed,approval_status,"
        "review_date,agent_permissions,kill_switch,notes\n"
        "Negated,IT,Restricted,No,Yes,Approved,2027-06-01,read,,Not approved by the director\n"
        "Pending,IT,Restricted,No,Yes,Approved,2027-06-01,read,,Approval pending\n"
        "Required,IT,Restricted,No,Yes,Approved,2027-06-01,read,,Requires approval from the DPO\n"
        "Approved,IT,Restricted,No,Yes,Approved,2027-06-01,read,,Approved in writing by director 2026-11\n",
        encoding="utf-8",
    )
    assert aireg.main([str(path), "--as-of", "2026-12-17", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    flagged = {i["data"]["tool"] for i in issues if i["labels"][-1] == "restricted-unapproved"}
    assert flagged == {"Negated", "Pending", "Required"}


def test_ai_register_unwritable_output_is_an_error(aireg, tmp_path, capsys):
    path = tmp_path / "reg.csv"
    path.write_text(
        "tool,owner,data_classes_allowed,trains_on_customer_data,dpa_signed,approval_status,review_date\n"
        "Chat,IT,Internal,No,Yes,Approved,2027-06-01\n",
        encoding="utf-8",
    )
    out = tmp_path / "missing-folder" / "out.json"
    assert aireg.main([str(path), "--output", str(out)]) == 2
    assert "error: cannot write" in capsys.readouterr().err


# ---------------------------------------------------------------- risk_register_check

RISK = f"{SKILLS}/it-governance/scripts/risk_register_check.py"


@pytest.fixture(scope="module")
def risk():
    return load_script(RISK)


def test_risk_register_asset_is_clean(risk, capsys):
    asset = ROOT / SKILLS / "it-governance" / "assets" / "risk-register.csv"
    assert risk.main([str(asset), "--as-of", "2026-12-17"]) == 0
    capsys.readouterr()


def test_risk_register_flags(risk, tmp_path, capsys):
    path = tmp_path / "risks.csv"
    path.write_text(
        "id,risk,likelihood_1_5,impact_1_5,rating,owner,actions,due_date,status,last_reviewed\n"
        "R-1,Ransomware,3,5,12,IT lead,Restore test,2027-03-31,Open,2026-12-01\n"
        "R-2,Data leak,4,4,16,,,,Open,2026-12-01\n"
        "R-3,Vendor failure,2,3,6,CFO,Exit plan,2026-06-30,Open,2026-05-01\n"
        "R-4,Old server,7,2,14,IT,Replace,2027-01-01,Open,2026-12-01\n"
        "R-5,Closed one,2,2,4,IT,Done,2025-01-01,Closed,2025-01-01\n",
        encoding="utf-8-sig",
    )
    assert risk.main([str(path), "--as-of", "2026-12-17", "--format", "json"]) == 1
    got = {(f["id"], f["check"]) for f in json.loads(capsys.readouterr().out)}
    assert got == {
        ("R-1", "wrong-rating"),
        ("R-2", "high-no-owner"),
        ("R-3", "overdue"),
        ("R-3", "stale"),
        ("R-4", "bad-score"),
    }
    out = tmp_path / "i.json"
    assert risk.main([str(path), "--as-of", "2026-12-17", "--format", "issues", "-o", str(out)]) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["schema"] == "bim-skills/issues@1"
    bad = tmp_path / "bad.csv"
    bad.write_text("id,risk\n", encoding="utf-8")
    assert risk.main([str(bad)]) == 2
    capsys.readouterr()


def test_risk_register_bad_due_date_is_reported(risk, tmp_path, capsys):
    path = tmp_path / "risks.csv"
    path.write_text(
        "id,risk,likelihood_1_5,impact_1_5,rating,owner,actions,due_date,status,last_reviewed\n"
        "R-1,Old server,5,5,25,IT lead,Replace,05/06/2026,Open,2026-12-01\n",
        encoding="utf-8",
    )
    assert risk.main([str(path), "--as-of", "2026-12-17", "--format", "json"]) == 1
    got = {(f["id"], f["check"]) for f in json.loads(capsys.readouterr().out)}
    assert ("R-1", "bad-date") in got
    assert ("R-1", "overdue") not in got


def test_risk_register_unwritable_output_is_an_error(risk, tmp_path, capsys):
    path = tmp_path / "risks.csv"
    path.write_text(
        "id,risk,likelihood_1_5,impact_1_5,rating,owner,actions,due_date,status,last_reviewed\n"
        "R-1,Old server,2,2,4,IT,Monitor,2027-01-01,Open,2026-12-01\n",
        encoding="utf-8",
    )
    out = tmp_path / "missing-folder" / "risks.json"
    assert risk.main([str(path), "--as-of", "2026-12-17", "--output", str(out)]) == 2
    assert "error: cannot write" in capsys.readouterr().err


# ---------------------------------------------------------------- licence_usage_report

LICENCE = f"{SKILLS}/license-management/scripts/licence_usage_report.py"


@pytest.fixture(scope="module")
def licence():
    return load_script(LICENCE)


def test_licence_report_register_and_usage(licence, tmp_path, capsys):
    asset = ROOT / SKILLS / "license-management" / "assets" / "licence-register.csv"
    usage = tmp_path / "seat-usage.csv"
    usage.write_text(
        "Email,Product,Last access\n"
        "ann@example.com,Revit,2026-12-10\n"
        "bob@example.com,Revit,2026-09-01\n"
        "cyd@example.com,AutoCAD,\n",
        encoding="utf-8",
    )
    args = [str(asset), "--usage", str(usage), "--usage-columns", "user=Email,last_used=Last access"]
    assert licence.main([*args, "--as-of", "2026-12-17", "--format", "json"]) == 1
    found = json.loads(capsys.readouterr().out)["findings"]
    checks = {(f["check"], f["line"]) for f in found}
    assert ("reminder-due", "Autodesk AEC Collection") in checks  # 2026-12-31 within 30 days
    assert ("idle", "bob@example.com Revit") in checks
    assert ("idle", "cyd@example.com AutoCAD") in checks
    assert not any(f["line"].startswith("ann@") for f in found)


def test_licence_report_over_assigned_and_notice(licence, tmp_path, capsys):
    reg = tmp_path / "reg.csv"
    reg.write_text(
        "vendor,product,quantity,assigned,term_end,auto_renew,notice_period_days\n"
        "Vendor A,Suite,10,12,2027-02-10,Yes,60\n"
        "Vendor B,Viewer,5,3,2027-12-31,No,30\n",
        encoding="utf-8",
    )
    assert licence.main([str(reg), "--as-of", "2026-12-17"]) == 1
    out = capsys.readouterr().out
    assert "over-assigned" in out and "notice deadline closes 2026-12-12" not in out
    assert "notice deadline passed 2026-12-12" in out
    assert licence.main([str(reg), "--usage", str(reg)]) == 2  # usage file without a user column
    assert licence.main([str(reg), "--usage-columns", "seat=X"]) == 2
    capsys.readouterr()


def test_licence_usage_ambiguous_date_warns_and_mdy_flag_fixes_it(licence, tmp_path, capsys):
    reg = tmp_path / "reg.csv"
    reg.write_text("vendor,product,quantity,term_end\nV,Revit,5,2027-12-31\n", encoding="utf-8")
    usage = tmp_path / "usage.csv"
    usage.write_text("Email,Product,Last access\nann@example.com,Revit,12/01/2026\n", encoding="utf-8")
    args = [str(reg), "--usage", str(usage), "--as-of", "2026-12-17", "--idle-days", "45"]
    # Ambiguous: never guessed, so the seat is not offered for reclaiming; the finding names the option.
    assert licence.main(args) == 1
    out = capsys.readouterr().out
    assert "idle" not in out and "unreadable-date" in out and "ambiguous" in out and "--date-format" in out
    assert licence.main([*args, "--date-format", "mdy"]) == 0
    assert "idle" not in capsys.readouterr().out


def test_licence_usage_auto_detects_us_dates_from_unambiguous_rows(licence, tmp_path, capsys):
    reg = tmp_path / "reg.csv"
    reg.write_text("vendor,product,quantity,term_end\nV,Revit,5,2027-12-31\n", encoding="utf-8")
    usage = tmp_path / "usage.csv"
    usage.write_text(
        "Email,Product,Last access\nann@example.com,Revit,12/01/2026\nbob@example.com,Revit,12/31/2026\n",
        encoding="utf-8",
    )
    args = [str(reg), "--usage", str(usage), "--as-of", "2026-12-17", "--idle-days", "45"]
    assert licence.main(args) == 0
    captured = capsys.readouterr()
    assert "idle" not in captured.out and "ambig" not in captured.err


def test_licence_usage_mixed_date_orders_is_an_input_error(licence, tmp_path, capsys):
    reg = tmp_path / "reg.csv"
    reg.write_text("vendor,product,quantity,term_end\nV,Revit,5,2027-12-31\n", encoding="utf-8")
    usage = tmp_path / "usage.csv"
    usage.write_text(
        "Email,Product,Last access\nann@example.com,Revit,31/12/2026\nbob@example.com,Revit,12/31/2026\n",
        encoding="utf-8",
    )
    assert licence.main([str(reg), "--usage", str(usage), "--as-of", "2026-12-17"]) == 2
    assert "mixed DD/MM and MM/DD" in capsys.readouterr().err


def test_licence_empty_usage_export_is_a_warning_not_an_error(licence, tmp_path, capsys):
    reg = tmp_path / "reg.csv"
    reg.write_text("vendor,product,quantity,term_end\nV,Revit,5,2027-12-31\n", encoding="utf-8")
    usage = tmp_path / "usage.csv"
    usage.write_text("Email,Product,Last access\n", encoding="utf-8")
    assert licence.main([str(reg), "--usage", str(usage), "--as-of", "2026-12-17"]) == 0
    assert "has no rows" in capsys.readouterr().err


def test_licence_unwritable_output_is_an_error(licence, tmp_path, capsys):
    reg = tmp_path / "reg.csv"
    reg.write_text("vendor,product,quantity,term_end\nV,Revit,5,2027-12-31\n", encoding="utf-8")
    out = tmp_path / "missing-folder" / "licences.json"
    assert licence.main([str(reg), "--output", str(out)]) == 2
    assert "error: cannot write" in capsys.readouterr().err


# ---------------------------------------------------------------- cde_access_review

CDE = f"{SKILLS}/cde-administration/scripts/cde_access_review.py"


@pytest.fixture(scope="module")
def cde():
    return load_script(CDE)


def test_cde_access_review(cde, tmp_path, capsys):
    members = tmp_path / "members.csv"
    members.write_text(
        "Name,Email,Company,Permission,Granted_via\n"
        "Ann,ann@firm.example,Firm,Manage,role\n"
        "Bob,bob@partner.example,Partner,Manage,company\n"
        "Cyd,cyd@partner.example,Partner,View + Upload,user\n"
        "Dan,dan@old.example,Old Co,View,company\n",
        encoding="utf-8",
    )
    directory = tmp_path / "directory.csv"
    directory.write_text(
        "email,company,role,end_date\n"
        "ann@firm.example,Firm,Information manager,\n"
        "bob@partner.example,Partner,Lead designer,2027-06-30\n"
        "cyd@partner.example,Partner,Modeller,2026-11-30\n",
        encoding="utf-8",
    )
    args = [str(members), str(directory), "--as-of", "2026-12-17", "--internal-domain", "firm.example"]
    assert cde.main([*args, "--format", "json"]) == 1
    got = {(f["email"], f["check"]) for f in json.loads(capsys.readouterr().out)}
    assert got == {
        ("bob@partner.example", "external-admin"),
        ("cyd@partner.example", "past-end-date"),
        ("cyd@partner.example", "individual-grant"),
        ("dan@old.example", "not-in-directory"),
    }
    assert cde.main([str(members), str(tmp_path / "none.csv")]) == 2
    capsys.readouterr()


def test_cde_unwritable_output_is_an_error(cde, tmp_path, capsys):
    members = tmp_path / "members.csv"
    members.write_text(
        "Name,Email,Company,Permission,Granted_via\nAnn,ann@firm.example,Firm,View,role\n",
        encoding="utf-8",
    )
    directory = tmp_path / "directory.csv"
    directory.write_text(
        "email,company,role,end_date\nann@firm.example,Firm,Information manager,\n",
        encoding="utf-8",
    )
    out = tmp_path / "missing-folder" / "access.json"
    assert cde.main([str(members), str(directory), "--output", str(out)]) == 2
    assert "error: cannot write" in capsys.readouterr().err
