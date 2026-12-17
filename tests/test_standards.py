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


def test_dotted_revision_suffix_is_not_an_extension(capsys: pytest.CaptureFixture[str]) -> None:
    config = naming.load_config(None)
    assert not naming.validate_name("PRJ1-ABC-ZZ-01-DR-A-0001.P01", config)["valid"]
    assert naming.validate_name("PRJ1-ABC-ZZ-01-DR-A-0001.PDF", config)["valid"]
    assert naming.main(["validate", "PRJ1-ABC-ZZ-01-DR-A-0001.P01"]) == 1
    capsys.readouterr()


def test_register_checks_status_and_revision_pairing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    register = tmp_path / "register.csv"
    register.write_text(
        "container_name,title,status,revision\n"
        "PRJ1-ABC-ZZ-01-DR-A-0001,Plan,S2,P02\n"  # ok
        "PRJ1-ABC-ZZ-01-DR-A-0002,Plan,S0,P01.03\n"  # ok: WIP version
        "PRJ1-ABC-ZZ-01-DR-A-0003,Plan,A2,C01\n"  # ok
        "PRJ1-ABC-ZZ-01-DR-A-0004,Plan,B1,P03\n"  # ok: B keeps P revisions
        "PRJ1-ABC-ZZ-01-DR-A-0005,Plan,A1,P02\n"  # A needs a C revision
        "PRJ1-ABC-ZZ-01-DR-A-0006,Plan,S3,C01\n"  # shared with a contractual revision
        "PRJ1-ABC-ZZ-01-DR-A-0007,Plan,S5,P01\n"  # S5 withdrawn
        "PRJ1-ABC-ZZ-01-DR-A-0008,Plan,S1,X9\n",  # bad revision
        encoding="utf-8",
    )
    args = ["validate", "--register", str(register), "--status-col", "status", "--revision-col", "revision"]
    assert naming.main([*args, "--format", "json"]) == 1
    results = {r["name"][-4:]: r for r in json.loads(capsys.readouterr().out)}
    assert [k for k, r in results.items() if r["valid"]] == ["0001", "0002", "0003", "0004"]
    assert "does not pair" in results["0005"]["errors"][0]
    assert "does not pair" in results["0006"]["errors"][0]
    assert "not an allowed status" in results["0007"]["errors"][0]
    assert "not a valid revision" in results["0008"]["errors"][0]


def test_register_missing_column_is_input_error(tmp_path: Path) -> None:
    register = tmp_path / "register.csv"
    register.write_text("name\nPRJ1-ABC-ZZ-01-DR-A-0001\n", encoding="utf-8")
    assert naming.main(["validate", "--register", str(register)]) == 2


def test_register_single_column_still_validates_its_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    register = tmp_path / "register.csv"
    register.write_text(
        "container_name,status,revision\nPRJ1-ABC-ZZ-01-DR-A-0001,S5,P01\nPRJ1-ABC-ZZ-01-DR-A-0002,S2,X9\n",
        encoding="utf-8",
    )
    # Status-only: S5 is withdrawn and must fail even though no revision column was given.
    assert naming.main(["validate", "--register", str(register), "--status-col", "status"]) == 1
    out = capsys.readouterr().out
    assert "S5" in out and "not an allowed status" in out
    # Revision-only: X9 is not a valid revision code.
    assert naming.main(["validate", "--register", str(register), "--revision-col", "revision"]) == 1
    out = capsys.readouterr().out
    assert "X9" in out and "not a valid revision" in out


def test_register_single_column_accepts_valid_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    register = tmp_path / "register.csv"
    register.write_text(
        "container_name,status,revision\nPRJ1-ABC-ZZ-01-DR-A-0001,S2,P01\n",
        encoding="utf-8",
    )
    assert naming.main(["validate", "--register", str(register), "--status-col", "status"]) == 0
    assert naming.main(["validate", "--register", str(register), "--revision-col", "revision"]) == 0
    capsys.readouterr()


@pytest.mark.parametrize("encoding", ["cp1252", "utf-16", "utf-8-sig"])
def test_name_list_in_windows_encodings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], encoding: str
) -> None:
    names = tmp_path / "names.txt"
    # cp1252-only character (é) in a comment line, then a valid and an invalid name
    names.write_text("# exportée\nPRJ1-ABC-ZZ-01-DR-A-0001\nbad name\n", encoding=encoding)
    assert naming.main(["validate", "--file", str(names)]) == 1
    assert "1/2 names valid" in capsys.readouterr().out
    assert (
        naming.main(
            [
                "next",
                "--existing",
                str(names),
                "--project",
                "PRJ1",
                "--originator",
                "ABC",
                "--volume",
                "ZZ",
                "--level",
                "01",
                "--type",
                "DR",
                "--role",
                "A",
            ]
        )
        == 0
    )
    assert capsys.readouterr().out.strip() == "PRJ1-ABC-ZZ-01-DR-A-0002"


def test_undecodable_name_list_is_input_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    names = tmp_path / "names.txt"
    names.write_bytes(b"PRJ1-ABC-ZZ-01-DR-A-0001\n\x81\x8d\x90\n")  # undefined in cp1252
    assert naming.main(["validate", "--file", str(names)]) == 2
    assert capsys.readouterr().err.startswith("error: cannot decode")


# --- midp-tidp ----------------------------------------------------------------------


def write_tidp(path: Path, rows: list[str]) -> Path:
    header = "container_name,title,task_team,responsible,planned_date,actual_date,predecessor\n"
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_template_is_clean(capsys: pytest.CaptureFixture[str]) -> None:
    template = ROOT / SKILLS / "midp-tidp/assets/tidp-template.csv"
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


def test_midp_dependency_and_production_checks(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "tidp.csv"
    path.write_text(
        "container_name,title,task_team,stage,production_start,planned_date,predecessor\n"
        "PRJ1-ARC-ZZ-01-DR-A-0001,Plan | GA,ARC,3,2027-05-10,2027-05-01,\n"  # starts after delivery
        "PRJ1-ARC-ZZ-01-DR-A-0002,Section,ARC,3,,2027-04-01,PRJ1-ARC-ZZ-01-DR-A-0001\n"  # pred later
        "PRJ1-ARC-ZZ-01-DR-A-0003,Loop A,ARC,3,,2027-06-01,PRJ1-ARC-ZZ-01-DR-A-0004\n"
        "PRJ1-ARC-ZZ-01-DR-A-0004,Loop B,ARC,,,2027-06-01,PRJ1-ARC-ZZ-01-DR-A-0003\n",  # no stage
        encoding="utf-8",
    )
    assert midp.main([str(path), "--as-of", "2027-01-01", "--format", "json"]) == 1
    titles = [i["title"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert "Production starts after delivery: PRJ1-ARC-ZZ-01-DR-A-0001" in titles
    assert "Predecessor planned after successor: PRJ1-ARC-ZZ-01-DR-A-0002" in titles
    assert sum(t.startswith("Dependency cycle") for t in titles) == 1
    assert "No milestone: PRJ1-ARC-ZZ-01-DR-A-0004" in titles

    report = tmp_path / "midp.md"
    midp.main([str(path), "--as-of", "2027-01-01", "--format", "md", "--output", str(report)])
    assert "Plan \\| GA" in report.read_text(encoding="utf-8")


def test_midp_output_in_input_folder_is_skipped(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "tidps"
    folder.mkdir()
    write_tidp(folder / "a.csv", ["PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,Ann,2027-05-01,,"])
    out = folder / "midp.csv"
    assert midp.main([str(folder), "--as-of", "2027-04-01", "--output", str(out)]) == 0
    assert midp.main([str(folder), "--as-of", "2027-04-01", "--format", "json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["issues"] == []
    assert "skipping midp.csv" in captured.err


def test_midp_unwritable_output_is_input_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tidp = write_tidp(tmp_path / "a.csv", ["PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,Ann,2027-05-01,,"])
    out = tmp_path / "missing-folder" / "midp.csv"
    assert midp.main([str(tidp), "--as-of", "2027-04-01", "--output", str(out)]) == 2
    assert capsys.readouterr().err.startswith("error: cannot write")


def test_midp_issue_keys_are_stable(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tidp = write_tidp(
        tmp_path / "a.csv",
        ["PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,Ann,2027-01-10,,", "bad name,Elevation,ARC,Ann,2027-03-01,,"],
    )
    keys = []
    for as_of in ("2027-02-01", "2027-02-15"):  # day counts in the description change
        assert midp.main([str(tidp), "--as-of", as_of, "--format", "json"]) == 1
        keys.append([i["data"]["key"] for i in json.loads(capsys.readouterr().out)["issues"]])
    assert keys[0] == keys[1]
    assert len(set(keys[0])) == len(keys[0]) and all(len(k) == 12 for k in keys[0])


def test_midp_milestones(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tidp = tmp_path / "tidp.csv"
    tidp.write_text(
        "container_name,title,task_team,stage,information_type,planned_date\n"
        "PRJ1-ARC-ZZ-01-M3-A-0001,Model,ARC | Lead,3,M3,2027-03-01\n"
        "PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,3,DR,2027-04-15\n"  # after milestone 3
        "PRJ1-ARC-ZZ-01-DR-A-0002,Plan,ARC,9,DR,2027-04-15\n",  # unknown stage
        encoding="utf-8",
    )
    milestones = tmp_path / "milestones.csv"
    milestones.write_text(
        "stage,date,information_types\n3,2027-03-31,M3;DR;SP\n4,2027-09-30,M3\n", encoding="utf-8"
    )
    args = [str(tidp), "--milestones", str(milestones), "--as-of", "2027-01-01", "--format", "json"]
    assert midp.main(args) == 1
    titles = [i["title"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert "Planned after milestone 3: PRJ1-ARC-ZZ-01-DR-A-0001" in titles
    assert "Milestone 3 lacks SP" in titles
    assert "Empty milestone: 4" in titles
    assert "Unknown milestone 9: PRJ1-ARC-ZZ-01-DR-A-0002" in titles

    report = tmp_path / "midp.md"
    midp.main([str(tidp), "--as-of", "2027-01-01", "--format", "md", "--output", str(report)])
    assert "| ARC \\| Lead | 1 |" in report.read_text(encoding="utf-8")

    bad = tmp_path / "bad.csv"
    bad.write_text("stage,date\n3,31/03/2027\n", encoding="utf-8")
    assert midp.main([str(tidp), "--milestones", str(bad)]) == 2


# --- uniclass-omniclass -------------------------------------------------------------


MAPPING = ROOT / SKILLS / "uniclass-omniclass/assets/example-mapping.csv"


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

    external = [{"system": "Uniclass 2015", "code": "EF_25_10_25", "title": "External walls"}]
    assert by_name["WAL-EXT-200-01"][0] == external
    # default target "auto": the code sits on the type WAL-EXT-200 and every occurrence inherits it
    assert by_name["Wall"][0] == external
    (wall_type,) = model.by_type("IfcWallType")
    assert [
        r.Identification for r in classify.ifcopenshell.util.classification.get_references(wall_type)
    ] == ["EF_25_10_25"]
    assert not classify.ifcopenshell.util.classification.get_references(
        model.by_type("IfcWall")[0], should_inherit=False
    )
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


def test_apply_occurrences_matches_occurrence_names(sample_ifc: Path) -> None:
    model = ifcopenshell.open(str(sample_ifc))
    stats = classify.apply_mapping(model, classify.read_mapping(MAPPING), target="occurrences")
    assert stats["types"] == 0
    rows = {r["name"]: r for r in classify.list_rows(model)}
    assert rows["WAL-EXT-200-01"]["references"][0]["code"] == "EF_25_10_25"
    assert rows["Wall"]["references"][0]["code"] == "EF_25_10"  # generic rule, name has no EXT
    assert not classify.ifcopenshell.util.classification.get_references(model.by_type("IfcWallType")[0])


def test_apply_types_only_skips_untyped(sample_ifc: Path) -> None:
    model = ifcopenshell.open(str(sample_ifc))
    stats = classify.apply_mapping(model, classify.read_mapping(MAPPING), target="types")
    assert stats["types"] == 1 and stats["classified"] == 4  # the four walls via their type
    assert stats["untyped"] > 0  # slab, columns, beam, duct have no type
    rows = {r["name"]: r for r in classify.list_rows(model)}
    assert rows["SLB-200-L2"]["references"] == []


def _ifc2x3_with_types(path: Path) -> Path:
    """A schema-valid IFC2X3 file: owner history, project, storey, a typed wall and an untyped slab."""
    import ifcopenshell.guid

    model = ifcopenshell.file(schema="IFC2X3")
    new = ifcopenshell.guid.new
    person = model.createIfcPerson(FamilyName="Tester")
    org = model.createIfcOrganization(Name="Org")
    user = model.createIfcPersonAndOrganization(person, org)
    app = model.createIfcApplication(org, "1", "Test", "test")
    history = model.createIfcOwnerHistory(user, app, None, "ADDED", None, None, None, 0)
    metre = model.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    origin = model.createIfcAxis2Placement3D(model.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None)
    context = model.createIfcGeometricRepresentationContext(None, "Model", 3, 1.0e-5, origin, None)
    project = model.createIfcProject(
        new(),
        history,
        "P",
        RepresentationContexts=[context],
        UnitsInContext=model.createIfcUnitAssignment([metre]),
    )
    storey = model.createIfcBuildingStorey(new(), history, "Level 1", CompositionType="ELEMENT")
    model.createIfcRelAggregates(new(), history, RelatingObject=project, RelatedObjects=[storey])
    wall_type = model.createIfcWallType(new(), history, "WAL-EXT-200", PredefinedType="STANDARD")
    walls = [model.createIfcWallStandardCase(new(), history, f"W-{i}") for i in range(2)]
    slab = model.createIfcSlab(new(), history, "SLB-01")
    model.createIfcRelDefinesByType(new(), history, RelatedObjects=walls, RelatingType=wall_type)
    model.createIfcRelContainedInSpatialStructure(
        new(), history, RelatedElements=[*walls, slab], RelatingStructure=storey
    )
    model.write(str(path))
    return path


def _validation_errors(path: Path) -> list[str]:
    import ifcopenshell.validate

    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(str(path), logger)
    return [
        f"{s.get('attribute')}: {s.get('message')}" for s in logger.statements if s.get("level") != "info"
    ]


def test_apply_writes_valid_ifc2x3(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = _ifc2x3_with_types(tmp_path / "in2x3.ifc")
    assert _validation_errors(source) == []
    out = tmp_path / "out2x3.ifc"
    args = ["apply", str(source), "--mapping", str(MAPPING), "--output", str(out), "--edition", "2024-07"]
    assert classify.main(args) == 0
    assert "3 elements classified (1 types written)" in capsys.readouterr().out
    assert _validation_errors(out) == []

    model = ifcopenshell.open(str(out))
    (system,) = model.by_type("IfcClassification")
    assert (system.Source, system.Edition, system.Name) == ("NBS", "2024-07", "Uniclass 2015")
    rels = model.by_type("IfcRelAssociatesClassification")
    assert rels and all(r.RelatingClassification.is_a("IfcClassificationReference") for r in rels)
    assert all(r.OwnerHistory == model.by_type("IfcOwnerHistory")[0] for r in rels)
    assert len(model.by_type("IfcOwnerHistory")) == 1  # reused, not duplicated
    rows = {r["name"]: r["references"] for r in classify.list_rows(model)}
    assert (
        rows["W-0"]
        == rows["W-1"]
        == [{"system": "Uniclass 2015", "code": "EF_25_10_25", "title": "External walls"}]
    )
    assert rows["SLB-01"][0]["code"] == "EF_30_20"


def test_apply_ifc2x3_without_owner_history_creates_one(tmp_path: Path, ifc2x3_model: Path) -> None:
    model = ifcopenshell.open(str(ifc2x3_model))
    classify.apply_mapping(model, classify.read_mapping(MAPPING))
    (rel,) = model.by_type("IfcRelAssociatesClassification")
    assert rel.OwnerHistory is not None and rel.OwnerHistory.is_a("IfcOwnerHistory")
    (system,) = model.by_type("IfcClassification")
    assert system.Source == "NBS" and system.Edition == "unknown"


def test_apply_missing_mapping_is_input_error(sample_ifc: Path, tmp_path: Path) -> None:
    out = tmp_path / "x.ifc"
    args = ["apply", str(sample_ifc), "--mapping", str(tmp_path / "none.csv"), "--output", str(out)]
    assert classify.main(args) == 2


# --- freshness of legal and standards references ------------------------------------


def test_legal_references_carry_a_recent_last_verified_date() -> None:
    """Files that state laws or national-annex codes say when they were last checked.

    A date older than six months only warns: the facts may still hold, but need a re-check.
    """
    import re
    import warnings
    from datetime import date

    required = [
        "iso-19650/references/process-and-cde.md",
        "iso-19650/references/parts-overview.md",
        "uniclass-omniclass/references/tables.md",
        "naming-convention/references/uk-na-fields.md",
    ]
    today = date.today()
    for relative in required:
        text = (ROOT / SKILLS / relative).read_text(encoding="utf-8")
        found = re.search(r"[Ll]ast verified:\s*(\d{4})-(\d{2})", text)
        assert found, f"{relative} has no 'Last verified: YYYY-MM' line"
        year, month = int(found.group(1)), int(found.group(2))
        if (today.year - year) * 12 + today.month - month > 6:
            warnings.warn(f"{relative}: last verified {year}-{month:02d}, re-check it", stacklevel=1)


# --- naming-convention: UK NA editions (review v0.9.1) -------------------------------


def test_default_config_is_pre_2021_and_rejects_long_spatial_code() -> None:
    config = naming.load_config(None)
    assert config.get("edition") == "pre-2021"
    assert not naming.validate_name("PRJ1-ABC-ZZ-Z1L02-M3-A-0001", config)["valid"]


def test_2021_edition_accepts_project_defined_lengths(capsys: pytest.CaptureFixture[str]) -> None:
    config = naming.load_config(None, edition="2021")
    assert config["edition"] == "2021"
    assert [f["name"] for f in config["fields"]] == [
        "project", "originator", "functional", "spatial", "form", "discipline", "number",
    ]  # fmt: skip
    for name in ("PRJ1-ABC-ZZ-Z1L02-M3-A-0001", "P-AB-SYS01-Z1L02-M-A-01"):
        result = naming.validate_name(name, config)
        assert result["valid"], result["errors"]
    assert naming.main(["--edition", "2021", "validate", "PRJ1-ABC-ZZ-Z1L02-M3-A-0001"]) == 0
    capsys.readouterr()


def test_2021_edition_still_rejects_lower_case_and_wrong_field_count() -> None:
    config = naming.load_config(None, edition="2021")
    assert not naming.validate_name("prj1-ABC-ZZ-01-M3-A-0001", config)["valid"]
    assert not naming.validate_name("PRJ1-ABC-ZZ-01-M3-0001", config)["valid"]


def test_next_accepts_2021_and_pre_2021_field_names(capsys: pytest.CaptureFixture[str]) -> None:
    base = ["--project", "PRJ1", "--originator", "ABC"]
    new = ["--functional", "ZZ", "--spatial", "Z1L02", "--form", "M3", "--discipline", "A"]
    assert naming.main(["--edition", "2021", "next", *base, *new]) == 0
    assert capsys.readouterr().out.strip() == "PRJ1-ABC-ZZ-Z1L02-M3-A-0001"
    old = ["--volume", "ZZ", "--level", "01", "--type", "DR", "--role", "A"]
    assert naming.main(["--edition", "2021", "next", *base, *old]) == 0
    assert capsys.readouterr().out.strip() == "PRJ1-ABC-ZZ-01-DR-A-0001"
    assert (
        naming.main(
            ["next", *base, "--functional", "ZZ", "--spatial", "01", "--form", "DR", "--discipline", "A"]
        )
        == 0
    )
    assert capsys.readouterr().out.strip() == "PRJ1-ABC-ZZ-01-DR-A-0001"


def test_edition_and_config_are_exclusive(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"fields": [{"name": "a", "pattern": "^A$"}]}), encoding="utf-8")
    assert naming.main(["--edition", "2021", "--config", str(cfg), "validate", "A"]) == 2
    assert "error:" in capsys.readouterr().err


def test_register_flags_duplicate_container_names(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    register = tmp_path / "register.csv"
    register.write_text(
        "container_name,status,revision\n"
        "PRJ1-ABC-ZZ-01-DR-A-0006,A1,C02\n"
        "PRJ1-ABC-ZZ-01-DR-A-0006,S2,P02\n"
        "PRJ1-ABC-ZZ-01-DR-A-0007,S2,P01\n",
        encoding="utf-8",
    )
    args = ["validate", "--register", str(register), "--status-col", "status", "--revision-col", "revision"]
    assert naming.main([*args, "--format", "json"]) == 1
    results = json.loads(capsys.readouterr().out)
    assert any("duplicate" in e for e in results[1]["errors"]), results[1]
    assert results[2]["valid"]
    # a revision history lists one container on several rows, one per revision
    assert naming.main([*args, "--allow-history"]) == 0
    capsys.readouterr()


def test_file_list_duplicates_ignore_renditions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    names = tmp_path / "names.txt"
    names.write_text(
        "PRJ1-ABC-ZZ-01-DR-A-0001.pdf\nPRJ1-ABC-ZZ-01-DR-A-0001.dwg\nPRJ1-ABC-ZZ-01-DR-A-0002.pdf\n"
        "PRJ1-ABC-ZZ-01-DR-A-0002.pdf\n",
        encoding="utf-8",
    )
    assert naming.main(["validate", "--file", str(names), "--format", "json"]) == 1
    results = json.loads(capsys.readouterr().out)
    assert [r["valid"] for r in results] == [True, True, True, False]


def test_unknown_extension_has_a_clear_message() -> None:
    config = naming.load_config(None)
    errors = naming.validate_name("PRJ1-ABC-ZZ-01-DR-A-0001.dwfx", config)["errors"]
    assert errors == ["unknown extension '.dwfx' (add it to 'extensions' in the config)"]
    errors = naming.validate_name("PRJ1-ABC-ZZ-01-DR-A-0001.P01", config)["errors"]
    assert len(errors) == 1 and "revision" in errors[0]


def test_lower_case_name_gets_one_hint() -> None:
    errors = naming.validate_name("prj1-abc-zz-01-dr-a-0001", naming.load_config(None))["errors"]
    assert len(errors) == 1 and "upper case" in errors[0] and "project" in errors[0]


def test_issues_format_has_stable_keys(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    names = tmp_path / "names.txt"
    names.write_text("PRJ1-ABC-ZZ-01-DR-A-0001\nPRJ1-ABC-ZZ-01-XX-A-0002\n", encoding="utf-8")
    assert naming.main(["validate", "--file", str(names), "--format", "issues"]) == 1
    first = json.loads(capsys.readouterr().out)
    assert first["schema"] == "bim-skills/issues@1"
    assert first["source"] == "management/naming-convention"
    (issue,) = first["issues"]
    assert issue["category"] == "naming" and issue["data"]["name"] == "PRJ1-ABC-ZZ-01-XX-A-0002"
    assert naming.main(["validate", "--file", str(names), "--format", "issues"]) == 1
    assert json.loads(capsys.readouterr().out)["issues"][0]["data"]["key"] == issue["data"]["key"]


def test_next_warns_when_number_outgrows_width(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    existing = tmp_path / "existing.txt"
    existing.write_text("PRJ1-ABC-ZZ-01-DR-A-9999\n", encoding="utf-8")
    args = ["next", "--project", "PRJ1", "--originator", "ABC", "--volume", "ZZ", "--level", "01"]
    assert naming.main([*args, "--type", "DR", "--role", "A", "--existing", str(existing)]) == 0
    out = capsys.readouterr()
    assert out.out.strip() == "PRJ1-ABC-ZZ-01-DR-A-10000"
    assert "warning" in out.err and "width" in out.err


# --- midp-tidp: review v0.9.1 ---------------------------------------------------------

MIDP_HEADER = "container_name,title,task_team,planned_date,information_type,suitability\n"


def test_midp_reads_cp1252_and_utf16(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for encoding in ("cp1252", "utf-16"):
        path = tmp_path / f"{encoding}.csv"
        path.write_text(
            MIDP_HEADER + "PRJ1-ARC-ZZ-01-DR-A-0001,Façade plan,ARC,2027-05-01,DR,S4\n", encoding=encoding
        )
        assert midp.main([str(path), "--as-of", "2027-04-01", "--format", "md"]) == 0
        assert "Façade plan" in capsys.readouterr().out


def test_midp_undecodable_file_names_the_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "broken.csv"
    path.write_bytes(MIDP_HEADER.encode() + b"PRJ1-ARC-ZZ-01-DR-A-0001,\x81\x8d,ARC,2027-05-01,DR,S4\n")
    assert midp.main([str(path)]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:") and "broken.csv" in err


def test_midp_reads_semicolon_csv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "excel-eu.csv"
    path.write_text(
        MIDP_HEADER.replace(",", ";") + "PRJ1-ARC-ZZ-01-DR-A-0001;Plan;ARC;2027-05-01;DR;S4\n",
        encoding="utf-8",
    )
    assert midp.main([str(path), "--as-of", "2027-04-01", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["issues"] == []


def test_midp_checks_suitability_and_type_in_name(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "tidp.csv"
    path.write_text(
        MIDP_HEADER
        + "PRJ1-ARC-ZZ-01-DR-A-0001,Plan,ARC,2027-05-01,DR,S5\n"  # withdrawn code
        + "PRJ1-ARC-ZZ-01-M3-A-0002,Model,ARC,2027-05-01,DR,S4\n"  # type in name is M3
        + "PRJ1-ARC-ZZ-01-DR-A-0003,Plan,ARC,2027-05-01,DR,A2\n",  # fine
        encoding="utf-8",
    )
    assert midp.main([str(path), "--as-of", "2027-04-01", "--format", "json"]) == 1
    titles = [i["title"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert titles == [
        "Unknown suitability S5: PRJ1-ARC-ZZ-01-DR-A-0001",
        "Type mismatch: PRJ1-ARC-ZZ-01-M3-A-0002",
    ]
    args = [
        str(path),
        "--as-of",
        "2027-04-01",
        "--format",
        "json",
        "--status-codes",
        "S5,S4,A2",
        "--type-field",
        "0",
    ]
    assert midp.main(args) == 0
    capsys.readouterr()


def test_midp_lateness_severity_tiers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "tidp.csv"
    path.write_text(
        "container_name,title,task_team,stage,planned_date\n"
        "PRJ1-ARC-ZZ-01-DR-A-0001,A,ARC,4,2027-03-28\n"  # 4 days late -> minor
        "PRJ1-ARC-ZZ-01-DR-A-0002,B,ARC,4,2027-03-01\n"  # 31 days late -> major
        "PRJ1-ARC-ZZ-01-DR-A-0003,C,ARC,3,2027-03-01\n",  # milestone 3 passed -> critical
        encoding="utf-8",
    )
    milestones = tmp_path / "m.csv"
    milestones.write_text("stage,date\n3,2027-03-15\n4,2027-06-30\n", encoding="utf-8")
    assert (
        midp.main([str(path), "--milestones", str(milestones), "--as-of", "2027-04-01", "--format", "json"])
        == 1
    )
    late = {
        i["data"]["container_name"][-4:]: i["severity"]
        for i in json.loads(capsys.readouterr().out)["issues"]
        if i["title"].startswith("Late")
    }
    assert late == {"0001": "minor", "0002": "major", "0003": "critical"}


def test_midp_forecast_and_kpis(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "tidp.csv"
    path.write_text(
        "container_name,title,task_team,planned_date,forecast_date,actual_date\n"
        "PRJ1-ARC-ZZ-01-DR-A-0001,A,ARC,2027-03-01,,2027-03-01\n"  # on time
        "PRJ1-ARC-ZZ-01-DR-A-0002,B,ARC,2027-03-01,,2027-03-05\n"  # delivered late
        "PRJ1-STR-ZZ-01-DR-S-0001,C,STR,2027-05-01,2027-05-20,\n"  # forecast slips
        "PRJ1-STR-ZZ-01-DR-S-0002,D,STR,2027-05-01,,\n",
        encoding="utf-8",
    )
    assert midp.main([str(path), "--as-of", "2027-04-01", "--format", "json"]) == 1
    titles = [i["title"] for i in json.loads(capsys.readouterr().out)["issues"]]
    assert "Forecast after plan: PRJ1-STR-ZZ-01-DR-S-0001" in titles
    assert midp.main([str(path), "--as-of", "2027-04-01", "--format", "md"]) == 1
    out = capsys.readouterr().out
    assert "Delivered: 2/4 (50 %)" in out and "on time: 1/2 (50 %)" in out
    assert "delivered late: 1; overdue (not delivered): 0" in out
    assert "| ARC | 2 | 2 | 1 | 1 | 0 |" in out


def test_midp_kpis_count_delivered_late_and_overdue(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "tidp.csv"
    path.write_text(
        "container_name,title,task_team,planned_date,actual_date\n"
        "PRJ1-ARC-ZZ-01-DR-A-0001,A,ARC,2027-03-01,2027-03-01\n"  # on time
        "PRJ1-ARC-ZZ-01-DR-A-0002,B,ARC,2027-03-01,2027-03-05\n"  # delivered late
        "PRJ1-ARC-ZZ-01-DR-A-0003,C,ARC,2027-03-01,\n",  # overdue, not delivered
        encoding="utf-8",
    )
    assert midp.main([str(path), "--as-of", "2027-04-01", "--format", "md"]) == 1
    out = capsys.readouterr().out
    assert "Delivered: 2/3 (67 %); on time: 1/2 (50 %); delivered late: 1; overdue (not delivered): 1" in out
    assert "| ARC | 3 | 2 | 1 | 1 | 1 |" in out


# --- uniclass-omniclass: review v0.9.1 -------------------------------------------------


def test_apply_warns_on_unknown_ifc_class(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mapping = _write_mapping(
        tmp_path / "m.csv", ["IfcWal,,EF_25_10,Walls,Uniclass 2015", "IfcSlab,,EF_30_20,Floors,Uniclass 2015"]
    )
    out = tmp_path / "o.ifc"
    assert classify.main(["apply", str(sample_ifc), "--mapping", str(mapping), "--output", str(out)]) == 0
    err = capsys.readouterr().err
    assert "unknown IFC class 'IfcWal'" in err
    assert "matched no element" in err


def test_apply_rejects_malformed_uniclass_codes(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mapping = _write_mapping(
        tmp_path / "m.csv", ["IfcSlab,,ef_30_20,Floors,Uniclass", "IfcWall,,X-100,Walls,Company"]
    )
    out = tmp_path / "o.ifc"
    assert classify.main(["apply", str(sample_ifc), "--mapping", str(mapping), "--output", str(out)]) == 2
    err = capsys.readouterr().err
    assert "ef_30_20" in err and "X-100" not in err
    assert not out.exists()


def test_apply_warns_on_two_uniclass_system_names(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mapping = _write_mapping(
        tmp_path / "m.csv", ["IfcSlab,,EF_30_20,Floors,Uniclass", "IfcWall,,EF_25_10,Walls,Uniclass 2015"]
    )
    out = tmp_path / "o.ifc"
    assert classify.main(["apply", str(sample_ifc), "--mapping", str(mapping), "--output", str(out)]) == 0
    assert "Uniclass systems" in capsys.readouterr().err


def test_apply_warns_on_table_and_class_mismatch(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mapping = _write_mapping(tmp_path / "m.csv", ["IfcWall,,SL_20_15,Rooms,Uniclass 2015"])
    out = tmp_path / "o.ifc"
    assert classify.main(["apply", str(sample_ifc), "--mapping", str(mapping), "--output", str(out)]) == 0
    assert "SL code on IfcWall" in capsys.readouterr().err


def test_apply_dry_run_reports_hits_per_row(
    sample_ifc: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "o.ifc"
    assert classify.main(["apply", str(sample_ifc), "--mapping", str(MAPPING), "--dry-run"]) == 0
    captured = capsys.readouterr()
    assert not out.exists()
    assert "row 2" in captured.out and "EF_25_10_25" in captured.out
    assert "dry run" in captured.err


def test_apply_writes_location_column(sample_ifc: Path, tmp_path: Path) -> None:
    path = tmp_path / "m.csv"
    path.write_text(
        "ifc_class,name_pattern,code,title,system,location\n"
        "IfcSlab,,EF_30_20,Floors,Uniclass 2015,https://identifier.buildingsmart.org/uri/nbs/uniclass2015/1/class/EF_30_20\n",
        encoding="utf-8",
    )
    model = ifcopenshell.open(str(sample_ifc))
    classify.apply_mapping(model, classify.read_mapping(path))
    (ref,) = model.by_type("IfcClassificationReference")
    assert ref.Location.endswith("/EF_30_20")


def test_list_issues_format(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert classify.main(["list", str(sample_ifc), "--format", "issues"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["schema"] == "bim-skills/issues@1"
    issue = report["issues"][0]
    assert issue["category"] == "classification" and len(issue["data"]["key"]) == 12
    assert issue["elements"][0]["guid"]


# --- eir-air-oir: eir_req_check.py -------------------------------------------------------

eir_check = load_script(f"{SKILLS}/eir-air-oir/scripts/eir_req_check.py")
EIR_HEADER = "requirement_id,stage,element_group,spec,threshold,check_method,accepted_by\n"


def test_eir_check_clean_csv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "project.ids").write_text("<ids/>", encoding="utf-8")
    path = tmp_path / "eir.csv"
    path.write_text(
        EIR_HEADER
        + "EIR-A01,3,All containers,naming-config.json,100 %,naming check,Client IM\n"
        + "EIR-A02,3,Walls,project.ids,100 %,IDS validation,Client IM\n"
        + "EIR-A03,3,All models,clash matrix,<= 25 mm,clash detection,Lead IM\n",
        encoding="utf-8",
    )
    assert eir_check.main([str(path)]) == 0
    assert "3 requirement(s), 0 issue(s)" in capsys.readouterr().out


def test_eir_check_finds_unmeasurable_rows(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "eir.csv"
    path.write_text(
        EIR_HEADER
        + "EIR-A01,3,Walls,missing.ids,100 %,IDS validation,Client IM\n"  # IDS file absent
        + "EIR-A01,3,Doors,,minimal clashes,clash detection,\n"  # duplicate, vague, no acceptor
        + "REQ 4,,Model,,95 %,eyeballing,Client IM\n",  # bad ID, no stage, unknown method
        encoding="utf-8",
    )
    assert eir_check.main([str(path), "--format", "issues"]) == 1
    report = json.loads(capsys.readouterr().out)
    titles = {i["title"] for i in report["issues"]}
    for expected in (
        "IDS file not found: EIR-A01",
        "Duplicate requirement_id: EIR-A01",
        "Threshold not measurable: EIR-A01",
        "Missing accepted_by: EIR-A01",
        "Unexpected ID format: REQ 4",
        "Missing stage: REQ 4",
        "Unknown check method: REQ 4",
    ):
        assert expected in titles, titles
    assert all(len(i["data"]["key"]) == 12 for i in report["issues"])


def test_eir_check_input_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("requirement_id,stage\nEIR-A01,3\n", encoding="utf-8")
    assert eir_check.main([str(bad)]) == 2
    assert eir_check.main([str(tmp_path / "none.csv")]) == 2
    assert "error:" in capsys.readouterr().err


def test_eir_check_accepts_template_thresholds_and_units(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "project.ids").write_text("<ids/>", encoding="utf-8")
    (tmp_path / "energy.ids").write_text("<ids/>", encoding="utf-8")
    path = tmp_path / "eir.csv"
    path.write_text(
        EIR_HEADER
        + "EIR-A01,3,All containers,naming-config.json,100 %,naming check,Client IM\n"
        + "EIR-A02,3,All models,project.ids,"
        + "100 % of applicable specifications pass,IDS validation,Client IM\n"
        + "EIR-A03,3,All models,clash matrix,0 open critical clashes,clash detection,Lead IM\n"
        + "EIR-A04,3,Walls,project.ids,≤ 25 mm,IDS validation,Client IM\n"
        + "EIR-A05,3,Energy,energy.ids,<= 15 kWh/m2/yr,IDS validation,Client IM\n"
        + "EIR-A06,3,Access,review,>= 2 hours,manual review,Client IM\n"
        + "EIR-A07,3,Access,review,within 5 working days,manual review,Client IM\n"
        + "EIR-A08,3,Access,review,0,manual review,Client IM\n",
        encoding="utf-8",
    )
    assert eir_check.main([str(path)]) == 0
    assert "8 requirement(s), 0 issue(s)" in capsys.readouterr().out


def test_eir_check_rejects_number_without_a_unit(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "eir.csv"
    path.write_text(
        EIR_HEADER + "EIR-A01,3,Walls,review.csv,5 approximately,manual review,Client IM\n",
        encoding="utf-8",
    )
    assert eir_check.main([str(path), "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert "Threshold not measurable: EIR-A01" in titles


def test_eir_check_flags_missing_element_group_and_spec(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "eir.csv"
    path.write_text(
        EIR_HEADER + "EIR-A01,3,,,100 %,naming check,Client IM\n",
        encoding="utf-8",
    )
    assert eir_check.main([str(path), "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert "Missing element_group: EIR-A01" in titles
    assert "Missing spec: EIR-A01" in titles


# --- bep-builder: bep_check.py -----------------------------------------------------------

bep_check = load_script(f"{SKILLS}/bep-builder/scripts/bep_check.py")
NAMING_CONFIG = ROOT / SKILLS / "naming-convention/assets/naming-config.json"

GOOD_POST_BEP = """# BIM Execution Plan (post-appointment)

## 2. Information management roles and contacts

| Role | Name | Organisation | Authority | Contact |
|---|---|---|---|---|
| Delivery team information manager | A. Person | Org | Authorization | a.person@example.com |

## 3. Information delivery strategy

### 3.2 Federation strategy and information container breakdown

| Volume / system code | Description | Model container | Owner task team |
|---|---|---|---|
| ZZ | Whole building | PRJ1-ABC-ZZ-ZZ-M3-A-0001 | ARC |

## 4. Information standard

| Topic | Rule |
|---|---|
| Naming | PRJ1-ABC-ZZ-ZZ-M3-A-0001 |

## 5. Information production methods and procedures

## 6. Information exchange

## 7. Common data environment

## 8. Software, hardware and IT

## 10. Risks

## 11. Mobilization and production tests

## 12. Handover and asset information

## 13. BEP change control

## Appendix A - EIR compliance matrix

| EIR clause | Requirement (summary) | BEP section | Compliance | Comment |
|---|---|---|---|---|
| EIR-A01 | Names conform | 4 | Yes | |
| EIR-A02 | IDS passes | 5.2 | Yes | |
"""


def _eir_csv(path: Path) -> Path:
    path.write_text(
        EIR_HEADER + "EIR-A01,3,All,n.json,100 %,naming,IM\nEIR-A02,3,All,p.ids,100 %,ids,IM\n",
        encoding="utf-8",
    )
    return path


def test_bep_check_clean_post_bep(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bep = tmp_path / "bep.md"
    bep.write_text(GOOD_POST_BEP, encoding="utf-8")
    args = [str(bep), "--eir-csv", str(_eir_csv(tmp_path / "eir.csv")), "--naming-config", str(NAMING_CONFIG)]
    assert bep_check.main(args) == 0
    assert "post-appointment BEP bep.md: 0 gap(s)" in capsys.readouterr().out


def test_bep_check_finds_gaps(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = (
        GOOD_POST_BEP.replace("A. Person", "TBC")
        .replace("a.person@example.com", "{{email}}")
        .replace("| ZZ |", "| VOL1 |")
        .replace("| EIR-A02 |", "| EIR-A20 |")
    )
    bep = tmp_path / "bep.md"
    bep.write_text(text, encoding="utf-8")
    args = [str(bep), "--eir-csv", str(_eir_csv(tmp_path / "eir.csv")), "--naming-config", str(NAMING_CONFIG)]
    assert bep_check.main([*args, "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    for expected in (
        "Unfilled placeholder {{email}}",
        "1 TBC item(s)",
        "No named person: Delivery team information manager",
        "No e-mail contact: Delivery team information manager",
        "EIR requirement not answered: EIR-A02",
        "Federation code not in the naming convention: VOL1",
    ):
        assert expected in titles, titles


def test_bep_check_pre_template_and_type_detection(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    template = ROOT / SKILLS / "bep-builder/assets/bep-pre-appointment.md"
    assert bep_check.main([str(template)]) == 1  # the template is all placeholders
    assert "pre-appointment BEP" in capsys.readouterr().out
    untitled = tmp_path / "x.md"
    untitled.write_text("# Plan\n", encoding="utf-8")
    assert bep_check.main([str(untitled)]) == 2
    # An empty pre-appointment BEP is not a clean BEP.
    assert bep_check.main([str(untitled), "--type", "pre", "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert "Missing section: information management roles" in titles
    assert "Missing section: information delivery strategy" in titles


def _write_bep(tmp_path: Path, text: str) -> Path:
    bep = tmp_path / "bep.md"
    bep.write_text(text, encoding="utf-8")
    return bep


def test_bep_check_compliance_no_and_partial_fail(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = GOOD_POST_BEP.replace(
        "| EIR-A01 | Names conform | 4 | Yes | |",
        "| EIR-A01 | Names conform | 4 | No | not met in this BEP |",
    ).replace(
        "| EIR-A02 | IDS passes | 5.2 | Yes | |",
        "| EIR-A02 | IDS passes | 5.2 | Partial | IDS still draft |",
    )
    bep = _write_bep(tmp_path, text)
    args = [str(bep), "--eir-csv", str(_eir_csv(tmp_path / "eir.csv"))]
    assert bep_check.main([*args, "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert "EIR requirement not compliant: EIR-A01" in titles
    assert "EIR requirement only partially compliant: EIR-A02" in titles


def test_bep_check_compliance_missing_value_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = GOOD_POST_BEP.replace(
        "| EIR-A01 | Names conform | 4 | Yes | |", "| EIR-A01 | Names conform | 4 |  | |"
    ).replace("| EIR-A02 | IDS passes | 5.2 | Yes | |", "| EIR-A02 | IDS passes | 5.2 | TBD | |")
    bep = _write_bep(tmp_path, text)
    args = [str(bep), "--eir-csv", str(_eir_csv(tmp_path / "eir.csv"))]
    assert bep_check.main([*args, "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert "EIR compliance not stated: EIR-A01" in titles
    assert "EIR compliance not stated: EIR-A02" in titles


def test_bep_check_requires_appendix_a_with_eir_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = GOOD_POST_BEP.split("## Appendix A")[0].rstrip() + "\n"
    bep = _write_bep(tmp_path, text)
    args = [str(bep), "--eir-csv", str(_eir_csv(tmp_path / "eir.csv"))]
    assert bep_check.main([*args, "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert "No EIR compliance matrix (Appendix A)" in titles
    assert not any(t.startswith("EIR requirement") for t in titles)


def test_bep_check_requires_mobilization_and_change_control(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = GOOD_POST_BEP.replace("## 11. Mobilization and production tests", "## 11. Other checks").replace(
        "## 13. BEP change control", "## 13. Other changes"
    )
    bep = _write_bep(tmp_path, text)
    assert bep_check.main([str(bep), "--format", "issues"]) == 1
    titles = {i["title"] for i in json.loads(capsys.readouterr().out)["issues"]}
    assert "Missing section: mobilization and production tests" in titles
    assert "Missing section: BEP change control" in titles
