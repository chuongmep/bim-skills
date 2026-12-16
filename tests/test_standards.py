"""Tests for the management plugin scripts."""

from __future__ import annotations

import json
from pathlib import Path

import ifcopenshell
import pytest
from conftest import load_script

SKILLS = "plugins/management/skills"
naming = load_script(f"{SKILLS}/naming-convention/scripts/iso19650_name.py")
midp = load_script(f"{SKILLS}/midp-tidp/scripts/build_midp.py")
classify = load_script(f"{SKILLS}/uniclass-omniclass/scripts/classify_ifc.py")

ROOT = Path(__file__).resolve().parents[1]


# --- naming-convention -------------------------------------------------------------


def test_valid_name_passes(capsys: pytest.CaptureFixture[str]) -> None:
    assert naming.main(["validate", "PRJ1-ABC-ZZ-01-DR-A-0001"]) == 0
    assert "1/1 names valid" in capsys.readouterr().out


def test_extension_is_ignored() -> None:
    config = naming.load_config(None)
    assert naming.validate_name("PRJ1-ABC-ZZ-01-M3-S-000123.ifc", config)["valid"]


@pytest.mark.parametrize(
    ("name", "fragment"),
    [
        ("PRJ1-ABC-ZZ-01-XX-A-0001", "type"),  # unknown type code
        ("PRJ1-ABC-ZZ-01-DR-Q1-0001", "role"),  # unknown role code
        ("PRJ1-ABC-ZZ-01-DR-A-01", "number"),  # number too short
        ("PRJ1-ABC-ZZ-DR-A-0001", "expected"),  # missing a field
        ("prj1-ABC-ZZ-01-DR-A-0001", "project"),  # lower case
    ],
)
def test_invalid_names(name: str, fragment: str) -> None:
    result = naming.validate_name(name, naming.load_config(None))
    assert not result["valid"]
    assert any(fragment in e for e in result["errors"]), result["errors"]


def test_validate_exit_code_and_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    register = tmp_path / "register.txt"
    register.write_text("PRJ1-ABC-ZZ-01-DR-A-0001\nbad-name\n", encoding="utf-8")
    assert naming.main(["validate", "--file", str(register), "--format", "json"]) == 1
    results = json.loads(capsys.readouterr().out)
    assert [r["valid"] for r in results] == [True, False]


def test_next_name_continues_sequence(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    existing = tmp_path / "existing.txt"
    existing.write_text(
        "PRJ1-ABC-ZZ-01-DR-A-0001.pdf\nPRJ1-ABC-ZZ-01-DR-A-0007\nPRJ1-ABC-ZZ-02-DR-A-0099\n", encoding="utf-8"
    )
    args = ["next", "--project", "PRJ1", "--originator", "ABC", "--volume", "ZZ", "--level", "01"]
    args += ["--type", "DR", "--role", "A", "--existing", str(existing)]
    assert naming.main(args) == 0
    assert capsys.readouterr().out.strip() == "PRJ1-ABC-ZZ-01-DR-A-0008"


def test_next_name_rejects_bad_codes(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["next", "--project", "PRJ1", "--originator", "ABC", "--volume", "ZZ", "--level", "01"]
    args += ["--type", "QQ", "--role", "A"]
    assert naming.main(args) == 2


def test_custom_config(tmp_path: Path) -> None:
    config_path = tmp_path / "cfg.json"
    config_path.write_text(
        json.dumps(
            {
                "delimiter": "_",
                "fields": [{"name": "a", "pattern": "^[A-Z]{3}$"}, {"name": "n", "pattern": "^[0-9]{3}$"}],
            }
        ),
        encoding="utf-8",
    )
    assert naming.main(["--config", str(config_path), "validate", "ABC_001"]) == 0
    assert naming.main(["--config", str(config_path), "validate", "ABC-001"]) == 1


# --- midp-tidp ----------------------------------------------------------------------


def write_tidp(path: Path, rows: list[str]) -> Path:
    header = "container_name,title,task_team,responsible,planned_date,actual_date,predecessor\n"
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_template_is_clean(capsys: pytest.CaptureFixture[str]) -> None:
    template = ROOT / SKILLS / "midp-tidp/templates/tidp-template.csv"
    assert midp.main([str(template), "--as-of", "2027-01-01", "--format", "csv"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("container_name,title,task_team,planned_date")
    assert "PRJ1-ARC-ZZ-01-DR-A-0101" in out


def test_midp_detects_all_issue_kinds(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    arc = write_tidp(
        tmp_path / "arc.csv",
        [
            "PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,Ann,2027-01-10,,",  # late (as-of 2027-02-01)
            "PRJ1-ARC-ZZ-01-DR-A-0002,Section,ARC,Ann,2027-01-10,2027-01-15,",  # delivered late
            "bad name,Elevation,ARC,Ann,2027-03-01,,",  # invalid name
        ],
    )
    struct = write_tidp(
        tmp_path / "str.csv",
        [
            "PRJ1-ARC-ZZ-01-DR-A-0001,Plan again,STR,Bob,2027-03-01,,",  # duplicate
            # bad date + unknown predecessor
            "PRJ1-STR-ZZ-01-M3-S-0001,Model,STR,Bob,13/03/2027,,PRJ1-XXX-ZZ-01-M3-S-9999",
            "PRJ1-STR-ZZ-01-M3-S-0002,,STR,Bob,2027-03-01,,",  # missing title
        ],
    )
    code = midp.main([str(arc), str(struct), "--as-of", "2027-02-01", "--format", "json"])
    assert code == 1
    report = json.loads(capsys.readouterr().out)
    assert report["schema"] == "bim-skills/issues@1"
    titles = " | ".join(i["title"] for i in report["issues"])
    for expected in (
        "Late: PRJ1-ARC-ZZ-01-DR-A-0001",
        "Delivered late: PRJ1-ARC-ZZ-01-DR-A-0002",
        "Invalid container name bad name",
        "Duplicate container PRJ1-ARC-ZZ-01-DR-A-0001",
        "Invalid planned_date '13/03/2027'",
        "Unknown predecessor PRJ1-XXX-ZZ-01-M3-S-9999",
        "Missing title",
    ):
        assert expected in titles
    assert len({i["id"] for i in report["issues"]}) == len(report["issues"])


def test_midp_folder_input_and_markdown(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "tidps"
    folder.mkdir()
    write_tidp(folder / "a.csv", ["PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,Ann,2027-05-01,,"])
    write_tidp(
        folder / "b.csv", ["PRJ1-STR-ZZ-01-DR-S-0001,Plan,STR,Bob,2027-05-02,,PRJ1-ARC-ZZ-01-DR-A-0001"]
    )
    out_file = tmp_path / "midp.md"
    assert midp.main([str(folder), "--as-of", "2027-04-01", "--format", "md", "--output", str(out_file)]) == 0
    text = out_file.read_text(encoding="utf-8")
    assert "2 deliverables from 2 TIDP(s), 0 issue(s)" in text


def test_midp_missing_required_column(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("container_name,title\nX,Y\n", encoding="utf-8")
    assert midp.main([str(bad)]) == 2


def test_midp_row_with_extra_fields_is_input_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = write_tidp(tmp_path / "extra.csv", ["PRJ1-ARC-ZZ-01-DR-A-0001,Plan, North,ARC,Ann,2027-05-01,,,"])
    assert midp.main([str(bad), "--as-of", "2027-04-01"]) == 2
    assert "extra.csv line 2" in capsys.readouterr().err


# --- uniclass-omniclass -------------------------------------------------------------


MAPPING = ROOT / SKILLS / "uniclass-omniclass/templates/example-mapping.csv"


def test_list_reports_unclassified(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert classify.main(["list", str(sample_ifc), "--format", "json"]) == 1
    rows = json.loads(capsys.readouterr().out)
    assert rows and all(not r["references"] for r in rows)


def test_apply_mapping_writes_references(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "classified.ifc"
    assert classify.main(["apply", str(sample_ifc), "--mapping", str(MAPPING), "--output", str(out)]) == 0
    capsys.readouterr()

    model = ifcopenshell.open(str(out))
    rows = {r["guid"]: r for r in classify.list_rows(model)}
    by_name = {}
    for element in model.by_type("IfcElement"):
        by_name.setdefault(element.Name, []).append(rows[element.GlobalId]["references"])

    assert by_name["WAL-EXT-200-01"][0] == [
        {"system": "Uniclass 2015", "code": "EF_25_10_25", "title": "External walls"}
    ]
    assert by_name["Wall"][0][0]["code"] == "EF_25_10"  # generic rule, name does not contain EXT
    assert by_name["SLB-200-L2"][0][0]["code"] == "EF_30_20"
    assert by_name["Chair"][0] == []  # no rule for furniture
    assert len(model.by_type("IfcClassification")) == 1
    # references are shared, not duplicated per element
    codes = [r.Identification for r in model.by_type("IfcClassificationReference")]
    assert len(codes) == len(set(codes))


def test_apply_skips_existing_unless_overwrite(sample_ifc: Path, tmp_path: Path) -> None:
    first = tmp_path / "first.ifc"
    second = tmp_path / "second.ifc"
    classify.main(["apply", str(sample_ifc), "--mapping", str(MAPPING), "--output", str(first)])
    model = ifcopenshell.open(str(first))
    stats = classify.apply_mapping(model, classify.read_mapping(MAPPING))
    assert stats["classified"] == 0 and stats["skipped_existing"] > 0
    model.write(str(second))


def test_apply_requires_output(sample_ifc: Path) -> None:
    assert classify.main(["apply", str(sample_ifc), "--mapping", str(MAPPING)]) == 2


def _write_mapping(path: Path, rows: list[str]) -> Path:
    path.write_text("ifc_class,name_pattern,code,title,system\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_apply_overwrite_replaces_code_in_same_system(sample_ifc: Path, tmp_path: Path) -> None:
    model = ifcopenshell.open(str(sample_ifc))
    classify.apply_mapping(model, classify.read_mapping(MAPPING))
    new_mapping = _write_mapping(tmp_path / "new.csv", ["IfcWall,,EF_99_99,Other walls,Uniclass 2015"])
    stats = classify.apply_mapping(model, classify.read_mapping(new_mapping), overwrite=True)
    assert stats["classified"] == len(model.by_type("IfcWall"))
    rows = {r["guid"]: r for r in classify.list_rows(model)}
    for wall in model.by_type("IfcWall"):
        assert rows[wall.GlobalId]["references"] == [
            {"system": "Uniclass 2015", "code": "EF_99_99", "title": "Other walls"}
        ]
    # the slab keeps its code; the old wall references are gone with their last element
    assert "EF_30_20" in {r.Identification for r in model.by_type("IfcClassificationReference")}
    assert not {"EF_25_10", "EF_25_10_25"} & {
        r.Identification for r in model.by_type("IfcClassificationReference")
    }


def test_apply_same_code_in_two_systems_stays_separate(sample_ifc: Path, tmp_path: Path) -> None:
    mapping = _write_mapping(
        tmp_path / "m.csv", ["IfcWall,,X-100,Walls,SystemA", "IfcSlab,,X-100,Slabs,SystemB"]
    )
    model = ifcopenshell.open(str(sample_ifc))
    classify.apply_mapping(model, classify.read_mapping(mapping))
    rows = {r["guid"]: r for r in classify.list_rows(model)}
    wall, slab = model.by_type("IfcWall")[0], model.by_type("IfcSlab")[0]
    assert rows[wall.GlobalId]["references"] == [{"system": "SystemA", "code": "X-100", "title": "Walls"}]
    assert rows[slab.GlobalId]["references"] == [{"system": "SystemB", "code": "X-100", "title": "Slabs"}]
    # a second system on top of the first keeps both
    other = _write_mapping(tmp_path / "o.csv", ["IfcWall,,X-100,Walls B,SystemB"])
    classify.apply_mapping(model, classify.read_mapping(other))
    (wall_row,) = [r for r in classify.list_rows(model) if r["guid"] == wall.GlobalId]
    systems = {ref["system"] for ref in wall_row["references"]}
    assert systems == {"SystemA", "SystemB"}
