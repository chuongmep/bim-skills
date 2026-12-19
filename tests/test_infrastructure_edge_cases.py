"""Messy-data tests for the infrastructure scripts: nothing unreadable may pass as clean."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from conftest import load_script

ROOT = Path(__file__).resolve().parents[1]
SKILLS = "plugins/infrastructure/skills"
SCRIPTS = {
    "air": "ai-security/scripts/ai_register_check.py",
    "cde": "cde-administration/scripts/cde_access_review.py",
    "risk": "it-governance/scripts/risk_register_check.py",
    "licence": "license-management/scripts/licence_usage_report.py",
    "sla": "help-desk/scripts/sla_report.py",
}
AS_OF = ["--as-of", "2026-12-19"]


@pytest.fixture(scope="module")
def mod():
    return {name: load_script(f"{SKILLS}/{path}") for name, path in SCRIPTS.items()}


def write(tmp_path: Path, name: str, text: str, encoding: str = "utf-8") -> str:
    path = tmp_path / name
    path.write_text(text, encoding=encoding)
    return str(path)


def run(module, capsys, *args: str):
    """Exit code, parsed JSON (None when nothing was printed) and stderr."""
    code = module.main([*args, "--format", "json"])
    captured = capsys.readouterr()
    return code, json.loads(captured.out) if captured.out.strip() else None, captured.err


# ---------------------------------------------------------------- shared date block


def test_date_block_is_identical_in_every_csv_script():
    blocks = set()
    for path in SCRIPTS.values():
        text = (ROOT / SKILLS / path).read_text(encoding="utf-8")
        start = text.index("# --- shared CSV and date helpers")
        blocks.add(text[start : text.index("# --- end of shared helpers")])
    assert len(blocks) == 1


@pytest.mark.parametrize(
    ("value", "order", "expected"),
    [
        ("2026-12-18", None, "2026-12-18"),
        ("2026-12-18T09:30:00Z", None, "2026-12-18"),
        ("2026/12/8", None, "2026-12-08"),
        ("20261218", None, "2026-12-18"),
        ("12/5/2026 10:11 AM", "mdy", "2026-12-05"),
        ("12/18/26", "mdy", "2026-12-18"),
        ("31.12.2026", "dmy", "2026-12-31"),
        ("05/05/2026", None, "2026-05-05"),
        ("18 Dec 2026", None, "2026-12-18"),
        ("Fri, December 18, 2026", None, "2026-12-18"),
        ("", None, None),
        ("n/a", None, None),
    ],
)
def test_date_block_reads_common_forms(mod, value, order, expected):
    got = mod["licence"].parse_moment(value, order)
    assert (got.date().isoformat() if got else None) == expected


@pytest.mark.parametrize(
    ("value", "order"),
    [
        ("Jan 2027", None),
        ("TBD", None),
        ("31/02/2026", "dmy"),
        ("12/18/2026", "dmy"),
        ("05/06/2026", None),
        ("2026-12-18 or later", None),
        ("2026-12-18 25:00", None),
    ],
)
def test_date_block_refuses_what_it_cannot_read(mod, value, order):
    with pytest.raises(ValueError):
        mod["licence"].parse_moment(value, order)


def test_twelve_hour_clock(mod):
    parse = mod["sla"].parse_moment
    assert parse("12/18/2026 12:05 AM", "mdy").hour == 0
    assert parse("12/18/2026 12:05 PM", "mdy").hour == 12
    assert parse("12/18/2026 1:05 pm", "mdy").hour == 13


# ---------------------------------------------------------------- ai_register_check

AIR_HEADER = (
    "tool,owner,data_classes_allowed,trains_on_customer_data,dpa_signed,approval_status,"
    "review_date,agent_permissions,kill_switch,notes\n"
)


def air(mod, tmp_path, capsys, rows: str, *args: str):
    path = write(tmp_path, "reg.csv", AIR_HEADER + rows)
    code, found, err = run(mod["air"], capsys, path, *AS_OF, *args)
    return code, {(f["tool"], f["check"]) for f in found or []}, err


@pytest.mark.parametrize(
    "label", ["Public; Internal; Confidential (client)", "All classes", "Client confidential"]
)
def test_ai_data_class_spelled_differently_is_still_confidential(mod, tmp_path, capsys, label):
    code, got, _ = air(mod, tmp_path, capsys, f"T,IT,{label},Yes,No,Approved,2027-06-01,read,,\n")
    assert code == 1
    assert {("T", "trains-on-confidential"), ("T", "no-dpa")} <= got


@pytest.mark.parametrize("label", ["Secret", "All except Restricted", "Not confidential", ""])
def test_ai_unknown_data_class_is_a_finding(mod, tmp_path, capsys, label):
    code, got, _ = air(mod, tmp_path, capsys, f"T,IT,{label},No,Yes,Approved,2027-06-01,read,,\n")
    assert (code, got) == (1, {("T", "unknown-class")})


@pytest.mark.parametrize(
    "note",
    ["Approval denied by DPO", "DPO refused approval", "Approval withdrawn 2026-10", "Declined to approve"],
)
def test_ai_denied_approval_is_not_approval(mod, tmp_path, capsys, note):
    _, got, _ = air(mod, tmp_path, capsys, f"T,IT,Restricted,No,Yes,Approved,2027-06-01,read,,{note}\n")
    assert got == {("T", "restricted-unapproved")}


@pytest.mark.parametrize(
    ("value", "flagged"),
    [
        ("No", False),
        ("No (per contract)", False),
        ("No training on customer data", False),
        ("No opt-out: trains by default", True),
        ("No; unless feedback is sent", True),
        ("Not sure", True),
    ],
)
def test_ai_trains_accepts_only_a_plain_no(mod, tmp_path, capsys, value, flagged):
    _, got, _ = air(mod, tmp_path, capsys, f"T,IT,Confidential,{value},Yes,Approved,2027-06-01,read,,\n")
    assert (("T", "trains-on-confidential") in got) is flagged


@pytest.mark.parametrize("perms", ["full control", "edit;post", "Admin", "modify", "execute"])
def test_ai_every_write_like_permission_needs_a_kill_switch(mod, tmp_path, capsys, perms):
    _, got, _ = air(mod, tmp_path, capsys, f"T,IT,Internal,No,Yes,Approved,2027-06-01,{perms},,\n")
    assert got == {("T", "no-kill-switch")}


def test_ai_status_owner_permission_and_dates(mod, tmp_path, capsys):
    code, got, _ = air(
        mod,
        tmp_path,
        capsys,
        "A,,Internal,No,Yes,In use,2027-06-01,read,,\n"
        "B,TBD,Internal,No,Yes,Approved,2027-06-01,read,,\n"
        "C,,Internal,No,Yes,Requested,2027-06-01,read,,\n"
        "D,IT,Internal,No,Yes,Approved,31/10/2026,read,,\n"
        "E,IT,Internal,No,Yes,Approved,next spring,read,,\n"
        "F,IT,Internal,No,Yes,Approved,2027-06-01,wibble,,\n",
    )
    assert code == 1
    assert got == {
        ("A", "no-owner"),
        ("B", "no-owner"),
        ("D", "review-overdue"),
        ("E", "bad-date"),
        ("F", "unknown-permission"),
    }


# ---------------------------------------------------------------- cde_access_review


def cde(mod, tmp_path, capsys, members: str, directory: str, *args: str):
    m = write(tmp_path, "m.csv", "name,email,company,permission,granted_via\n" + members)
    d = write(tmp_path, "d.csv", "email,company,role,end_date\n" + directory)
    code, found, err = run(mod["cde"], capsys, m, d, *AS_OF, "--internal-domain", "firm.example", *args)
    return code, {(f["email"], f["check"]) for f in found or []}, err


@pytest.mark.parametrize(
    ("end", "check"),
    [
        ("31/10/2026", "past-end-date"),
        ("10/31/2026", "past-end-date"),
        ("31 Oct 2026", "past-end-date"),
        ("05/06/2026", "bad-date"),
        ("end of job", "bad-date"),
    ],
)
def test_cde_end_date_is_never_ignored(mod, tmp_path, capsys, end, check):
    code, got, _ = cde(mod, tmp_path, capsys, "X,x@p.example,P,View,role\n", f"x@p.example,P,M,{end}\n")
    assert (code, got) == (1, {("x@p.example", check)})


def test_cde_date_format_option_and_mixed_orders(mod, tmp_path, capsys):
    members = "X,x@p.example,P,View,role\nY,y@p.example,P,View,role\n"
    ends = "x@p.example,P,M,05/01/2027\ny@p.example,P,M,06/01/2026\n"
    assert cde(mod, tmp_path, capsys, members, ends, "--date-format", "mdy")[1] == {
        ("y@p.example", "past-end-date")
    }
    mixed = "x@p.example,P,M,31/10/2026\ny@p.example,P,M,10/31/2026\n"
    code, _, err = cde(mod, tmp_path, capsys, members, mixed)
    assert code == 2 and "mixed DD/MM and MM/DD" in err


@pytest.mark.parametrize(
    "permission", ["Folder Admins", "Control", "Project Administrators", "Managing", "Owners"]
)
def test_cde_admin_rights_in_other_words(mod, tmp_path, capsys, permission):
    _, got, _ = cde(mod, tmp_path, capsys, f"X,x@p.example,P,{permission},role\n", "x@p.example,P,M,\n")
    assert got == {("x@p.example", "external-admin")}


def test_cde_rows_that_cannot_be_checked_are_findings(mod, tmp_path, capsys):
    code, got, _ = cde(
        mod,
        tmp_path,
        capsys,
        "No Mail,,P,View,role\nX,x@p.example,P,View,role\nZ,z@p.example,P,View,by magic\n",
        "x@p.example,P,M,2026-01-01\nx@p.example,P,M,2027-06-30\nz@p.example,P,M,\n",
    )
    assert code == 1
    assert got == {
        ("(no email)", "no-email"),
        ("x@p.example", "duplicate-entry"),
        ("z@p.example", "unknown-grant"),
    }


# ---------------------------------------------------------------- risk_register_check

RISK_HEADER = "id,risk,likelihood_1_5,impact_1_5,rating,owner,actions,due_date,status,last_reviewed\n"


def risk(mod, tmp_path, capsys, rows: str):
    path = write(tmp_path, "r.csv", RISK_HEADER + rows)
    code, found, err = run(mod["risk"], capsys, path, *AS_OF)
    return code, {(f["id"], f["check"]) for f in found or []}, err


def test_risk_placeholders_do_not_count_as_owner_or_action(mod, tmp_path, capsys):
    for value in ("TBD", "tbc", "none", "n/a", "-", "Unknown"):
        _, got, _ = risk(mod, tmp_path, capsys, f"R,x,5,5,25,{value},Plan,2027-03-01,Open,2026-12-01\n")
        assert got == {("R", "high-no-owner")}, value
        _, got, _ = risk(mod, tmp_path, capsys, f"R,x,5,5,25,IT,{value},2027-03-01,Open,2026-12-01\n")
        assert got == {("R", "high-no-owner")}, value


def test_risk_dates_future_unreadable_and_duplicate_id(mod, tmp_path, capsys):
    code, got, _ = risk(
        mod,
        tmp_path,
        capsys,
        "A,x,1,2,2,IT,Plan,2027-03-01,Open,2027-12-01\n"
        "B,x,1,2,2,IT,Plan,31/10/2026,Open,2026-12-01\n"
        "C,x,1,2,2,IT,Plan,2027-03-01,Open,last month\n"
        "D,x,9,2,2,IT,Plan,2026-01-01,Open,2026-12-01\n"
        "E,x,1,2,2,IT,Plan,2027-03-01,Open,2026-12-01\n"
        "E,y,1,2,2,IT,Plan,2027-03-01,Open,2026-12-01\n",
    )
    assert code == 1
    assert got == {
        ("A", "bad-date"),
        ("B", "overdue"),
        ("C", "bad-date"),
        ("D", "bad-score"),
        ("D", "overdue"),
        ("E", "duplicate-id"),
    }


# ---------------------------------------------------------------- licence_usage_report

REG_HEADER = "vendor,product,quantity,assigned,term_end,auto_renew,notice_period_days\n"


def licence(mod, tmp_path, capsys, register: str, usage: str | None = None, *args: str):
    argv = [write(tmp_path, "reg.csv", REG_HEADER + register), *AS_OF]
    if usage is not None:
        argv += ["--usage", write(tmp_path, "use.csv", "email,product,last access\n" + usage)]
    code, report, err = run(mod["licence"], capsys, *argv, *args)
    return code, {(f["line"], f["check"]) for f in (report or {}).get("findings", [])}, err


GOOD_LINE = "V,P,5,3,2027-12-31,No,30\n"


@pytest.mark.parametrize("last", ["12/5/2026 10:11 AM", "12/18/26", "18 Dec 2026", "12/5/2026"])
def test_licence_active_user_is_not_idle(mod, tmp_path, capsys, last):
    assert licence(mod, tmp_path, capsys, GOOD_LINE, f"a@x,Revit,{last}\n", "--date-format", "mdy")[:2] == (
        0,
        set(),
    )


def test_licence_unreadable_last_use_is_not_idle(mod, tmp_path, capsys):
    code, got, _ = licence(
        mod,
        tmp_path,
        capsys,
        GOOD_LINE,
        "a@x,Revit,a while ago\nb@x,Revit,Never\nc@x,Revit,\n",
    )
    assert code == 1
    assert got == {
        ("a@x Revit", "unreadable-date"),
        ("b@x Revit", "idle"),
        ("c@x Revit", "idle"),
    }


def test_licence_latest_row_of_a_user_decides(mod, tmp_path, capsys):
    usage = "a@x,Revit,2026-01-01\nA@x,Revit,2026-12-10\nb@x,Revit,2026-01-01\nb@x,Revit,2026-02-01\n"
    assert licence(mod, tmp_path, capsys, GOOD_LINE, usage)[1] == {("b@x Revit", "idle")}


def test_licence_register_values_that_cannot_be_read(mod, tmp_path, capsys):
    code, got, _ = licence(
        mod,
        tmp_path,
        capsys,
        "V,Units,10 seats,12,2027-01-31,Yes,60 days\n"
        "V,Month,5,3,Jan 2027,Yes,30\n"
        "V,Past,5,3,2026-11-01,Yes,30\n"
        "V,Words,a few,3,2027-12-31,No,30\n"
        "V,Notice,5,3,2027-12-31,Yes,two months\n"
        "V,Renew,5,3,2027-12-31,maybe,30\n"
        'V,Comma,"1,200",1100,2027-12-31,No,30\n'
        'V,Decimal,"12,5",11,2027-12-31,No,30\n'
        "V,Perpetual,5,3,n/a,No,\n",
    )
    assert code == 1
    assert got == {
        ("V Units", "over-assigned"),
        ("V Units", "notice-closing"),
        ("V Month", "unreadable-date"),
        ("V Past", "term-passed"),
        ("V Words", "unreadable-value"),
        ("V Notice", "unreadable-value"),
        ("V Renew", "unreadable-value"),
        ("V Decimal", "unreadable-value"),
    }


# ---------------------------------------------------------------- sla_report

SLA_HEADER = "id,priority,category,created,first_response,resolved,reopened,csat\n"


def sla(mod, tmp_path, capsys, rows: str, *args: str):
    path = write(tmp_path, "t.csv", SLA_HEADER + rows)
    return run(mod["sla"], capsys, path, *args)


def test_sla_infers_month_first_from_the_whole_file(mod, tmp_path, capsys):
    rows = (
        "1,P2,Net,12/05/2026 09:00,12/05/2026 09:30,12/06/2026 10:00,,\n"
        "2,P2,Net,12/18/2026 09:00,12/18/2026 09:30,12/18/2026 10:00,,\n"
    )
    code, r, _ = sla(mod, tmp_path, capsys, rows, *AS_OF)
    assert code == 0 and r["tickets"] == 2
    assert r["per_priority"]["P2"]["median_resolution_h"] == 13.0


def test_sla_ambiguous_dates_stop_until_the_order_is_given(mod, tmp_path, capsys):
    rows = "1,P2,Net,12/05/2026 09:00,12/05/2026 09:30,12/06/2026 10:00,,\n"
    code, r, err = sla(mod, tmp_path, capsys, rows, *AS_OF)
    assert code == 2 and r is None and "--date-format" in err
    code, r, _ = sla(mod, tmp_path, capsys, rows, *AS_OF, "--date-format", "mdy")
    assert code == 0 and r["per_priority"]["P2"]["median_resolution_h"] == 25.0


def test_sla_uncountable_rows_and_values_give_exit_1(mod, tmp_path, capsys):
    rows = (
        "1,P1,Net,2026-12-01 09:00,2026-12-01 08:00,2026-12-01 12:00,,5\n"
        "2,P1,Net,2026-12-01 09:00,2026-12-01 09:05,2026-12-01 12:00,no,9\n"
        "3,P1,Net,2026-12-01 09:00,2026-12-01 09:05,2026-12-01 12:00,perhaps,0\n"
        "4,P1,Net,soon,,,,\n"
        "5,P1,Net,2026-12-01 09:00,2026-12-01 09:05,2026-12-01 12:00,no,4\n"
        "5,P1,Net,2026-12-01 09:00,2026-12-01 09:05,2026-12-01 12:00,no,4\n"
    )
    code, r, err = sla(mod, tmp_path, capsys, rows, *AS_OF)
    assert code == 1
    assert r["tickets"] == 3 and len(r["skipped_rows"]) == 3
    assert r["csat_average"] == 4.0 and r["csat_responses"] == 1
    assert len(r["ignored_values"]) == 3
    assert "before created" in err and "duplicate id" in err


def test_sla_ticket_still_inside_its_target_is_not_a_breach(mod, tmp_path, capsys):
    rows = "1,P1,Net,2026-12-19 09:00,,,,\n2,P1,Net,2026-12-19 08:00,2026-12-19 08:05,,,\n"
    _, r, _ = sla(mod, tmp_path, capsys, rows, "--as-of", "2026-12-19 09:09")
    assert r["per_priority"]["P1"]["first_response_within_pct"] == 100.0
    _, r, _ = sla(mod, tmp_path, capsys, rows, "--as-of", "2026-12-19 09:20")
    assert r["per_priority"]["P1"]["first_response_within_pct"] == 50.0


def test_sla_times_without_zone_use_tz(mod, tmp_path, capsys):
    here = timezone(timedelta(hours=8))
    created = (datetime.now(here) - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
    rows = f"1,P1,Net,{created},,,,\n"
    code, r, _ = sla(mod, tmp_path, capsys, rows, "--tz", "+08:00")
    assert code == 0 and r["per_priority"]["P1"]["unanswered"] == 1
    # Without --tz the machine's own zone applies, not UTC.
    local = (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
    _, r, _ = sla(mod, tmp_path, capsys, f"1,P1,Net,{local},,,,\n")
    assert r["per_priority"]["P1"]["unanswered"] == 1
    # Zoned and plain times in one row are compared as moments.
    rows = "1,P1,Net,2026-12-01T01:00:00Z,2026-12-01 09:10,2026-12-01 10:00,,\n"
    _, r, _ = sla(mod, tmp_path, capsys, rows, *AS_OF, "--tz", "+08:00")
    assert r["per_priority"]["P1"]["median_resolution_h"] == 1.0
    assert sla(mod, tmp_path, capsys, rows, "--tz", "Mars/Base")[0] == 2


def test_sla_future_tickets_are_named(mod, tmp_path, capsys):
    _, _, err = sla(mod, tmp_path, capsys, "1,P1,Net,2027-01-01 09:00,,,,\n", *AS_OF)
    assert "after the report time" in err


# ---------------------------------------------------------------- all CSV scripts


def test_row_with_more_cells_than_the_header_is_bad_input(mod, tmp_path, capsys):
    cases = {
        "air": (AIR_HEADER + "T,IT,Public,No,Yes,Approved,2027-06-01,read,,a,b\n", []),
        "risk": (RISK_HEADER + "R,x,1,1,1,IT,a, b,2027-01-01,Open,2026-12-01\n", []),
        "licence": (REG_HEADER + "V,P,5,3,2027-12-31,No,30,extra\n", []),
        "sla": (SLA_HEADER + "1,P1,Net,2026-12-01,,,,,extra\n", []),
        "cde": ("email,permission\nx@p.example,View,extra\n", ["d"]),
    }
    for name, (text, more) in cases.items():
        path = write(tmp_path, f"{name}.csv", text)
        extra = [write(tmp_path, "dir.csv", "email,end_date\n")] if more else []
        assert mod[name].main([path, *extra]) == 2, name
        assert "more cells than the header" in capsys.readouterr().err, name


# ---------------------------------------------------------------- addin_inventory


def addin(folder: Path, name: str, addin_id: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.dll").write_bytes(b"MZ.NETCoreApp,Version=v8.0")
    (folder / f"{name}.addin").write_text(
        f'<RevitAddIns><AddIn Type="Application"><Name>{name}</Name><Assembly>{name}.dll</Assembly>'
        f"<AddInId>{addin_id}</AddInId></AddIn></RevitAddIns>",
        encoding="utf-8",
    )


def test_bundle_advice_and_duplicate_ids_across_bundle_years(tmp_path, capsys):
    inventory = load_script(f"{SKILLS}/it-support/scripts/addin_inventory.py")
    guid = "55555555-5555-5555-5555-555555555555"
    contents = tmp_path / "ProgramData/Autodesk/ApplicationPlugins/Firm.bundle/Contents"
    addin(contents, "Firm", guid)
    (contents / "PackageContents.xml").write_text(
        '<P><RuntimeRequirements SeriesMin="R2025" SeriesMax="R2027"/></P>', encoding="utf-8"
    )
    addin(tmp_path / "Program Files/Autodesk/Revit/Addins/2027", "Copy", guid)
    addin(tmp_path / "ProgramData/Autodesk/Revit/Addins/2027", "Loose", "6" * 8)
    assert inventory.main(["--root", str(tmp_path), "--format", "json"]) == 1
    flags = {r["name"]: r["flags"] for r in json.loads(capsys.readouterr().out)}
    advice = next(f for f in flags["Firm"] if f.startswith("programdata-2027"))
    assert "%ProgramFiles%\\Autodesk\\ApplicationPlugins" in advice and "Revit\\Addins" not in advice
    assert "Revit\\Addins\\2027" in next(f for f in flags["Loose"] if f.startswith("programdata-2027"))
    for name in ("Firm", "Copy"):
        assert sum(f.startswith("duplicate-id") for f in flags[name]) == 1


# ---------------------------------------------------------------- build-addin.yml


def test_github_template_restores_the_configuration_it_builds():
    text = (ROOT / SKILLS / "devops-ci-cd/assets/build-addin.yml").read_text(encoding="utf-8")
    assert "dotnet restore -p:Configuration=${{ matrix.configuration }}" in text
