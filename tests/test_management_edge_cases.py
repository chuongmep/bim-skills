"""Messy-input tests for the management plugin scripts (review v0.10.1)."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.classification
import ifcopenshell.api.root
import pytest
from conftest import load_script

SKILLS = "plugins/management/skills"
naming = load_script(f"{SKILLS}/naming-convention/scripts/iso19650_name.py")
midp = load_script(f"{SKILLS}/midp-tidp/scripts/build_midp.py")
classify = load_script(f"{SKILLS}/uniclass-omniclass/scripts/classify_ifc.py")
eir_check = load_script(f"{SKILLS}/eir-air-oir/scripts/eir_req_check.py")
bep_check = load_script(f"{SKILLS}/bep-builder/scripts/bep_check.py")

ASSETS = Path(__file__).resolve().parents[1] / SKILLS
MAPPING = ASSETS / "uniclass-omniclass/assets/example-mapping.csv"
NAMING_CONFIG = ASSETS / "naming-convention/assets/naming-config.json"


@pytest.mark.parametrize("module", [naming, midp, classify, eir_check, bep_check])
def test_help_survives_a_cp1252_pipe(module, monkeypatch: pytest.MonkeyPatch) -> None:
    pipe = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", pipe)
    with pytest.raises(SystemExit) as stop:
        module.main(["--help"])
    assert stop.value.code == 0


# --- uniclass-omniclass ------------------------------------------------------------------


def _own_code_model(
    path: Path, code: str = "EF_99_99", system: str = "Uniclass 2015", wall: int = 0
) -> ifcopenshell.file:
    """The sample model with a code of its own on one typed wall."""
    model = ifcopenshell.open(str(path))
    entity = ifcopenshell.api.classification.add_classification(model, classification=system)
    ifcopenshell.api.classification.add_reference(
        model,
        products=[model.by_type("IfcWall")[wall]],
        identification=code,
        name="Own",
        classification=entity,
    )
    return model


def _codes(model: ifcopenshell.file, wall: int = 0) -> list[str]:
    guid = model.by_type("IfcWall")[wall].GlobalId
    (row,) = [r for r in classify.list_rows(model) if r["guid"] == guid]
    return [r["code"] for r in row["references"]]


@pytest.mark.parametrize("wall", [0, -1])
def test_overwrite_replaces_codes_on_occurrences(sample_ifc: Path, wall: int) -> None:
    model = _own_code_model(sample_ifc, wall=wall)
    stats = classify.apply_mapping(model, classify.read_mapping(MAPPING), overwrite=True)
    assert _codes(model, wall) == ["EF_25_10_25"]
    assert stats["own_code"] == 0
    assert "EF_99_99" not in {r.Identification for r in model.by_type("IfcClassificationReference")}


def test_overwrite_keeps_other_systems_on_occurrences(sample_ifc: Path) -> None:
    model = _own_code_model(sample_ifc, "21-02 20", "OmniClass")
    classify.apply_mapping(model, classify.read_mapping(MAPPING), overwrite=True)
    assert sorted(_codes(model)) == ["21-02 20", "EF_25_10_25"]


@pytest.mark.parametrize("wall", [0, -1])
def test_own_codes_are_counted_without_overwrite(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], wall: int
) -> None:
    path, out = tmp_path / "own.ifc", tmp_path / "out.ifc"
    _own_code_model(sample_ifc, wall=wall).write(str(path))
    assert classify.main(["apply", str(path), "--mapping", str(MAPPING), "--output", str(out)]) == 0
    captured = capsys.readouterr()
    assert "1 occurrences keep their own code" in captured.err
    classified = classify.apply_mapping(ifcopenshell.open(str(sample_ifc)), classify.read_mapping(MAPPING))[
        "classified"
    ]
    assert f"{classified - 1} elements classified" in captured.out
    assert _codes(ifcopenshell.open(str(out)), wall) == ["EF_99_99"]


def test_list_ignores_virtual_elements(sample_ifc: Path) -> None:
    model = ifcopenshell.open(str(sample_ifc))
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcVirtualElement", name="Boundary")
    assert "Boundary" not in {r["name"] for r in classify.list_rows(model)}


def test_list_system_filter(sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "omni.ifc"
    _own_code_model(sample_ifc, "21-02 20", "OmniClass").write(str(path))
    classify.main(["list", str(path), "--unclassified", "--format", "json"])
    assert "WAL-EXT-200-01" not in capsys.readouterr().out
    args = ["list", str(path), "--unclassified", "--system", "uniclass", "--format", "issues"]
    assert classify.main(args) == 1
    captured = capsys.readouterr()
    assert "Unclassified IfcWall WAL-EXT-200-01" in captured.out
    assert "systems in the model: OmniClass" in captured.err


def test_mapping_reads_semicolons_and_rejects_half_rows(tmp_path: Path) -> None:
    path = tmp_path / "m.csv"
    path.write_text(
        "ifc_class;name_pattern;code;title;system\nIfcWall;;EF_25_10;Walls;Uniclass\n;;;;\n",
        encoding="utf-8",
    )
    assert [r["code"] for r in classify.read_mapping(path)] == ["EF_25_10"]
    path.write_text("ifc_class,code,system\nIfcWall,EF_25_10,U\nIfcSlab,,U\n", encoding="utf-8")
    with pytest.raises(classify.InputError, match="row 3"):
        classify.read_mapping(path)


# --- bep-builder -------------------------------------------------------------------------

BEP = """# BIM Execution Plan (post-appointment)

## 2. Information management roles

| Role | Name | Contact |
|---|---|---|
| Information manager | A. Person | a.person@example.com |

## 3. Information delivery strategy

### 3.2 Federation strategy

#### Volumes

| Volume / system code | Description |
|---|---|
| ZZ | Whole building |

#### Tools

| System | Version |
|---|---|
| Federation tool | 5 |

## 4. Information standard
## 5. Information production methods
## 6. Information exchange
## 7. Common data environment
## 8. Software
## 10. Risks
## 11. Mobilization
## 12. Handover
## 13. BEP change control

## Appendix A - EIR compliance matrix

### Management

| EIR clause | Requirement | Compliance |
|---|---|---|
| EIR-A01 | Names conform | Yes, no exceptions |

### Technical

| EIR clause | Requirement | Compliance |
|---|---|---|
| EIR-A02 | IDS passes | Yes |
"""


def _bep_titles(tmp_path: Path, text: str, capsys: pytest.CaptureFixture[str]) -> list[str]:
    bep, eir = tmp_path / "bep.md", tmp_path / "eir.csv"
    bep.write_text(text, encoding="utf-8")
    eir.write_text("requirement_id,stage\nEIR-A01,3\nEIR-A02,3\n", encoding="utf-8")
    args = [str(bep), "--eir-csv", str(eir), "--naming-config", str(NAMING_CONFIG), "--format", "issues"]
    code = bep_check.main(args)
    titles = [i["title"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert code == (1 if titles else 0)
    return titles


def test_bep_sections_include_subheadings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _bep_titles(tmp_path, BEP, capsys) == []


PARTIAL = "EIR requirement only partially compliant: EIR-A02"


@pytest.mark.parametrize(
    ("old", "new", "title"),
    [
        ("| Yes |", "| Yes, except IFC not delivered |", PARTIAL),
        ("| Yes |", "| Compliant subject to CDE access |", PARTIAL),
        ("| Information manager | A. Person | a.person@example.com |\n", "", "Roles table names nobody"),
        ("| A. Person |", "| - |", "No named person: Information manager"),
        ("| Role | Name | Contact |", "| Role | Name | Phone |", "Roles table has no contact column"),
        ("## 10. Risks", "## 10. Risks\n\ntbc / TBD", "1 TBC item(s)"),
        ("| ZZ | Whole", "| XXXX | Whole", "Federation code not in the naming convention: XXXX"),
        (
            "| Volume / system code |",
            "| Zone |",
            "Federation code not in the naming convention: Federation tool",
        ),
        ("| ZZ | Whole building |\n", "", "Federation codes not readable"),
    ],
)
def test_bep_gaps_are_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], old: str, new: str, title: str
) -> None:
    assert BEP.count(old) == 1
    assert title in _bep_titles(tmp_path, BEP.replace(old, new), capsys)


@pytest.mark.parametrize("rows", ["", ",3\n"])
def test_bep_eir_csv_without_ids_is_input_error(tmp_path: Path, rows: str) -> None:
    bep, eir = tmp_path / "bep.md", tmp_path / "eir.csv"
    bep.write_text(BEP, encoding="utf-8")
    eir.write_text("requirement_id,stage\n" + rows, encoding="utf-8")
    assert bep_check.main([str(bep), "--eir-csv", str(eir)]) == 2


# --- eir-air-oir -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "+/- 25 mm", "± 25 mm", "±25mm", "0 errors", "95 percent", "95 per cent", "30 minutes",
        "<= 5 warnings", "0", "0,5 mm", "10 m", "5 m of the survey grid", "16 A", "10 no",
        "within 5 working days",
    ],
)  # fmt: skip
def test_measurable_thresholds(value: str) -> None:
    assert eir_check.threshold_is_measurable(value)


@pytest.mark.parametrize(
    "value",
    ["10 no idea", "5 a lot", "5 as agreed", "90 % where possible", "25", "5 and/or more", "100 % (tbc)"],
)
def test_vague_thresholds(value: str) -> None:
    assert not eir_check.threshold_is_measurable(value)


EIR_HEADER = "requirement_id,stage,element_group,spec,threshold,check_method,accepted_by\n"


def test_ids_spec_as_written_in_the_template(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "eir.csv"
    path.write_text(
        EIR_HEADER + 'EIR-L01,3,Walls,"project.ids / spec ""Walls, stage 3""",100 %,IDS validation,IM\n',
        encoding="utf-8",
    )
    assert eir_check.main([str(path)]) == 1
    assert "IDS file not found" in capsys.readouterr().out
    (tmp_path / "project.ids").write_text("<ids/>", encoding="utf-8")
    assert eir_check.main([str(path)]) == 0


def test_eir_row_with_surplus_fields_is_input_error(tmp_path: Path) -> None:
    path = tmp_path / "eir.csv"
    path.write_text(EIR_HEADER + "EIR-A01,3,Walls,rule,<= 0,5 mm,survey,IM\n", encoding="utf-8")
    assert eir_check.main([str(path)]) == 2


# --- midp-tidp ---------------------------------------------------------------------------


def _tidp(tmp_path: Path, planned: str, actual: str) -> Path:
    path = tmp_path / "tidp.csv"
    path.write_text(
        "container_name,title,task_team,planned_date,actual_date\n"
        f"PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,{planned},{actual}\n",
        encoding="utf-8",
    )
    return path


def test_future_actual_date_is_not_delivered(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _tidp(tmp_path, "2098-03-15", "2099-12-01")
    assert midp.main([str(path), "--as-of", "2098-04-01", "--format", "md"]) == 1
    out = capsys.readouterr().out
    assert "Delivered: 0/1 (0 %)" in out and "overdue (not delivered): 1" in out
    assert "actual_date is in the future: PRJ1-ARC-ZZ-01-DR-A-0001" in out
    assert "| Late: " in out and "Delivered late: " not in out


def test_delivery_after_a_past_report_date_is_open_not_wrong(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _tidp(tmp_path, "2024-05-01", "2024-04-20")
    assert midp.main([str(path), "--as-of", "2024-04-01", "--format", "md"]) == 0
    assert "Delivered: 0/1 (0 %)" in capsys.readouterr().out


@pytest.mark.parametrize("rows", ["3,2027-03-31,M3,DR\n", "3,2027-03-31,M3\n3,2027-04-30,DR\n"])
def test_bad_milestones_are_input_errors(tmp_path: Path, rows: str) -> None:
    milestones = tmp_path / "milestones.csv"
    milestones.write_text("stage,date,information_types\n" + rows, encoding="utf-8")
    tidp = _tidp(tmp_path, "2024-05-01", "")
    assert midp.main([str(tidp), "--milestones", str(milestones)]) == 2


# --- naming-convention -------------------------------------------------------------------

NEXT = ["next", "--project", "PRJ1", "--originator", "ABC", "--volume", "ZZ", "--level", "01",
        "--type", "DR", "--role", "A", "--existing"]  # fmt: skip


@pytest.mark.parametrize(
    ("existing", "number", "warns"),
    [
        ("prj1-abc-zz-01-dr-a-0005.pdf", "0006", False),
        ("PRJ1-ABC-ZZ-01-DR-A-0001.zzz\nPRJ1-ABC-ZZ-01-DR-A-0007_rev2.pdf", "0008", True),
        ("exports/PRJ1-ABC-ZZ-01-DR-A-0003.pdf", "0004", True),
        ("PRJ1-ABC-ZZ-01-DR-A-TEMP", "0001", True),
        ("X-PRJ1-ABC-ZZ-01-DR-A-0009", "0001", False),
        ("", "0001", True),
    ],
)
def test_next_counts_messy_existing_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], existing: str, number: str, warns: bool
) -> None:
    path = tmp_path / "names.txt"
    path.write_text(existing + "\n", encoding="utf-8")
    assert naming.main([*NEXT, str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == f"PRJ1-ABC-ZZ-01-DR-A-{number}"
    assert ("warning" in captured.err) is warns


def test_register_row_without_a_name_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "register.csv"
    path.write_text(
        "container_name,status,revision\nPRJ1-ABC-ZZ-01-DR-A-0001,S2,P01\n,S2,P01\n,S2,P01\n,,\n",
        encoding="utf-8",
    )
    args = ["validate", "--register", str(path), "--status-col", "status", "--revision-col", "revision"]
    assert naming.main(args) == 1
    out = capsys.readouterr().out
    assert "name: missing on line 3" in out and "1/3 names valid" in out
    assert naming.main([*args, "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert len({i["data"]["key"] for i in issues}) == 2


def test_2021_edition_warns_on_codes_outside_the_annex_list(capsys: pytest.CaptureFixture[str]) -> None:
    assert naming.main(["--edition", "2021", "validate", "PRJ1-ABC-ZZ-Z1L02-M3-A-0001"]) == 0
    assert "form: M3 not in the 2021 annex list" in capsys.readouterr().err
    assert naming.main(["--edition", "2021", "validate", "PRJ1-ABC-ZZ-Z1L02-M-H-0001"]) == 0
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("reader", [midp.read_tidp, classify.read_mapping])
def test_quoted_cells_with_delimiters_and_doubled_quotes(reader, tmp_path: Path) -> None:
    path = tmp_path / "quoted.csv"
    path.write_text(
        "container_name,task_team,planned_date,title,ifc_class,code,system\n"
        'N1,ARC,2027-01-01,"Plan ""A"", level 1",IfcWall,EF_25_10,Uniclass\n',
        encoding="utf-8",
    )
    assert reader(path)[0]["title"] == 'Plan "A", level 1'
