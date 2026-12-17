"""Tests for the data plugin scripts, run against the sample model."""

from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.element
import pytest
from conftest import load_script

SKILLS = "plugins/data/skills"
summary = load_script(f"{SKILLS}/ifc/scripts/ifc_summary.py")
query = load_script(f"{SKILLS}/ifc/scripts/ifc_query.py")
bulk_edit = load_script(f"{SKILLS}/ifc/scripts/ifc_bulk_edit.py")
from_spec = load_script(f"{SKILLS}/ifc/scripts/ifc_from_spec.py")
ids_build = load_script(f"{SKILLS}/ids-authoring/scripts/ids_from_spec.py")
bcf_tool = load_script(f"{SKILLS}/bcf-workflow/scripts/bcf_tool.py")
cobie = load_script("plugins/operations/skills/cobie-handover/scripts/cobie_extract.py")
ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- ifc
def test_summary_reports_structure(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert summary.main([str(sample_ifc), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema"] == "IFC4"
    assert data["unit_scale_to_metre"] == 1.0
    assert data["elements_by_class"]["IfcWall"] == 4
    assert data["elements_by_class"]["IfcColumn"] == 3
    building = data["spatial_structure"][0]["children"][0]["children"][0]
    assert {s["name"] for s in building["children"]} == {"Level 1", "Level 2"}


def test_summary_table_and_missing_file(sample_ifc: Path, tmp_path: Path) -> None:
    assert summary.main([str(sample_ifc)]) == 0
    assert summary.main([str(tmp_path / "nope.ifc")]) == 2


def test_query_finds_missing_property(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = query.main(
        [str(sample_ifc), "IfcWall, Pset_WallCommon.FireRating=NULL", "-c", "Name", "--format", "json"]
    )
    assert code == 0
    assert json.loads(capsys.readouterr().out) == [{"Name": "WAL-EXT-200-03"}]


def test_query_group_by_and_count(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    query.main([str(sample_ifc), "IfcElement", "--group-by", "class", "--format", "json"])
    groups = {row["class"]: row["count"] for row in json.loads(capsys.readouterr().out)}
    assert groups["IfcWall"] == 4 and groups["IfcFurniture"] == 1
    query.main([str(sample_ifc), 'IfcElement, location="Level 2"', "--count"])
    assert capsys.readouterr().out.strip() == "1"


def test_query_csv_output(sample_ifc: Path, tmp_path: Path) -> None:
    out = tmp_path / "walls.csv"
    columns = ["-c", "Name", "-c", "type.Name", "-c", "storey.Name"]
    assert query.main([str(sample_ifc), "IfcWall", *columns, "--format", "csv", "-o", str(out)]) == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert len(rows) == 4
    assert {r["type.Name"] for r in rows} == {"WAL-EXT-200"}
    assert {r["storey.Name"] for r in rows} == {"Level 1"}


def test_query_rejects_bad_selector(sample_ifc: Path) -> None:
    assert query.main([str(sample_ifc), "IfcWall, ===="]) == 2


# --------------------------------------------------------------------------- ifc
def test_bulk_edit_sets_property_on_copy(sample_ifc_copy: Path, tmp_path: Path) -> None:
    out = tmp_path / "fixed.ifc"
    args = [
        str(sample_ifc_copy),
        "IfcWall, Pset_WallCommon.FireRating=NULL",
        "--set-property",
        "Pset_WallCommon.FireRating=REI 60",
        "--set-property",
        "ACME_QA.Checked=true",
        "-o",
        str(out),
    ]
    assert bulk_edit.main(args) == 0
    model = ifcopenshell.open(str(out))
    wall = next(w for w in model.by_type("IfcWall") if w.Name == "WAL-EXT-200-03")
    psets = ifcopenshell.util.element.get_psets(wall)
    assert psets["Pset_WallCommon"]["FireRating"] == "REI 60"
    assert psets["ACME_QA"]["Checked"] is True
    # the source file is untouched
    source = ifcopenshell.open(str(sample_ifc_copy))
    untouched = next(w for w in source.by_type("IfcWall") if w.Name == "WAL-EXT-200-03")
    assert "FireRating" not in ifcopenshell.util.element.get_psets(untouched)["Pset_WallCommon"]


def test_bulk_edit_attribute_delete_and_in_place(sample_ifc_copy: Path) -> None:
    assert (
        bulk_edit.main(
            [
                str(sample_ifc_copy),
                "IfcWall, Name=Wall",
                "--set-attribute",
                "Name=WAL-EXT-200-04",
                "--in-place",
            ]
        )
        == 0
    )
    assert sample_ifc_copy.with_suffix(".ifc.bak").is_file()
    assert bulk_edit.main([str(sample_ifc_copy), "IfcFurniture", "--delete", "--in-place"]) == 0
    model = ifcopenshell.open(str(sample_ifc_copy))
    assert sorted(w.Name for w in model.by_type("IfcWall"))[-1] == "WAL-EXT-200-04"
    assert len(model.by_type("IfcFurniture")) == 0  # 0.9 returns a tuple


def test_bulk_edit_guards(sample_ifc_copy: Path) -> None:
    assert bulk_edit.main([str(sample_ifc_copy), "IfcWall", "--delete"]) == 2  # no output given
    assert bulk_edit.main([str(sample_ifc_copy), "IfcWall"]) == 2  # nothing to do
    assert bulk_edit.main([str(sample_ifc_copy), "IfcWall", "--delete", "--dry-run"]) == 0
    assert len(ifcopenshell.open(str(sample_ifc_copy)).by_type("IfcWall")) == 4


# --------------------------------------------------------------------------- ifc
def test_from_spec_builds_valid_model(tmp_path: Path) -> None:
    spec = ROOT / SKILLS / "ifc/assets/building-spec.json"
    out = tmp_path / "spec.ifc"
    assert from_spec.main([str(spec), "-o", str(out)]) == 0
    model = ifcopenshell.open(str(out))
    assert len(model.by_type("IfcWall")) == 5
    assert len(model.by_type("IfcBuildingStorey")) == 2
    level2 = next(s for s in model.by_type("IfcBuildingStorey") if s.Name == "Level 2")
    assert level2.Elevation == pytest.approx(3500.0)  # spec uses mm as the file unit
    wall = model.by_type("IfcWall")[0]
    assert ifcopenshell.util.element.get_type(wall).Name == "WAL-EXT-250"
    assert ifcopenshell.util.element.get_container(wall).Name == "Level 1"
    assert {s.LongName for s in model.by_type("IfcSpace")} == {"Open Office", "Meeting Room"}


def test_from_spec_reports_bad_input(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert from_spec.main([str(bad), "-o", str(tmp_path / "x.ifc")]) == 2


# --------------------------------------------------------------------------- ids-authoring
def test_ids_from_spec_is_valid_and_finds_defects(sample_ifc: Path, tmp_path: Path) -> None:
    from ifctester import ids

    out = tmp_path / "req.ids"
    assert ids_build.main([str(ROOT / SKILLS / "ids-authoring/assets/ids-spec.json"), "-o", str(out)]) == 0
    assert ids_build.main([str(out), "--check"]) == 0
    document = ids.open(str(out), validate=True)
    document.validate(ifcopenshell.open(str(sample_ifc)))
    # ifctester 0.8 does not read `identifier` back (it is written to the XML), so key by name
    assert 'identifier="ARC-001"' in out.read_text(encoding="utf-8")
    results = {spec.name: spec.status for spec in document.specifications}
    assert results["Walls carry fire rating and external flag"] is False  # WAL-EXT-200-03 has no FireRating
    assert results["Wall names follow the type-based convention"] is False  # the wall called "Wall"
    assert results["Spaces have a long name"] is True
    assert results["No building element proxies"] is True


def test_ids_check_rejects_invalid_file(tmp_path: Path) -> None:
    broken = tmp_path / "broken.ids"
    broken.write_text("<ids>not really</ids>", encoding="utf-8")
    assert ids_build.main([str(broken), "--check"]) == 1


# --------------------------------------------------------------------------- bcf-workflow
ISSUES = {
    "schema": "bim-skills/issues@1",
    "source": "test",
    "models": ["arch.ifc", "mep.ifc"],
    "issues": [
        {
            "id": "CL-0001",
            "title": "Beam x Duct",
            "description": "Hard clash",
            "category": "clash",
            "severity": "major",
            "status": "open",
            "location": [5.0, 3.0, 2.75],
            "elements": [{"guid": "0VA39624vBIxhRAWxx_WMZ"}, {"guid": "3rtOgwmaT8iwH0wtJaDv4U"}],
            "labels": ["STR"],
            "assigned_to": "mep@example.com",
        },
        {
            "id": "DQ-0001",
            "title": "Missing fire rating",
            "category": "data",
            "severity": "minor",
            "status": "in-progress",
            "elements": [],
        },
    ],
}


def test_bcf_round_trip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    issues_path, bcf_path, back = tmp_path / "i.json", tmp_path / "i.bcf", tmp_path / "back.json"
    issues_path.write_text(json.dumps(ISSUES), encoding="utf-8")
    assert (
        bcf_tool.main(["from-issues", str(issues_path), "-o", str(bcf_path), "--author", "qa@example.com"])
        == 0
    )
    with zipfile.ZipFile(bcf_path) as zf:
        names = zf.namelist()
        assert "bcf.version" in names
        assert sum(n.endswith("markup.bcf") for n in names) == 2
        assert sum(n.endswith("viewpoint.bcfv") for n in names) == 2
    assert bcf_tool.main(["to-issues", str(bcf_path), "-o", str(back)]) == 0
    restored = {i["id"]: i for i in json.loads(back.read_text(encoding="utf-8"))["issues"]}
    assert set(restored) == {"CL-0001", "DQ-0001"}
    clash = restored["CL-0001"]
    assert clash["status"] == "open" and clash["severity"] == "major" and clash["category"] == "clash"
    assert {e["guid"] for e in clash["elements"]} == {"0VA39624vBIxhRAWxx_WMZ", "3rtOgwmaT8iwH0wtJaDv4U"}
    assert clash["assigned_to"] == "mep@example.com" and clash["labels"] == ["STR"]
    assert restored["DQ-0001"]["status"] == "in-progress"
    assert bcf_tool.main(["list", str(bcf_path)]) == 0
    listing = capsys.readouterr().out
    assert listing.index("Beam x Duct") < listing.index("Missing fire rating")


def test_bcf_topic_guids_are_stable(tmp_path: Path) -> None:
    issues_path = tmp_path / "i.json"
    issues_path.write_text(json.dumps(ISSUES), encoding="utf-8")
    first, second = tmp_path / "1.bcf", tmp_path / "2.bcf"
    bcf_tool.main(["from-issues", str(issues_path), "-o", str(first)])
    bcf_tool.main(["from-issues", str(issues_path), "-o", str(second)])
    assert [t["guid"] for t in bcf_tool.read_topics(first)] == [
        t["guid"] for t in bcf_tool.read_topics(second)
    ]


def test_bcf_duplicate_issue_ids_rejected(tmp_path: Path) -> None:
    issues_path, bcf_path = tmp_path / "i.json", tmp_path / "dup.bcf"
    duplicate = {**ISSUES["issues"][1], "id": "CL-0001"}
    issues_path.write_text(
        json.dumps({**ISSUES, "issues": [ISSUES["issues"][0], duplicate]}), encoding="utf-8"
    )
    assert bcf_tool.main(["from-issues", str(issues_path), "-o", str(bcf_path)]) == 2
    assert not bcf_path.exists()


def test_bcf_issue_without_id_folder_matches_topic_guid(tmp_path: Path) -> None:
    issues_path, bcf_path = tmp_path / "i.json", tmp_path / "noid.bcf"
    issue = {k: v for k, v in ISSUES["issues"][1].items() if k != "id"}
    issues_path.write_text(json.dumps({**ISSUES, "issues": [issue]}), encoding="utf-8")
    assert bcf_tool.main(["from-issues", str(issues_path), "-o", str(bcf_path)]) == 0
    (topic,) = bcf_tool.read_topics(bcf_path)
    with zipfile.ZipFile(bcf_path) as zf:
        folders = {n.split("/")[0] for n in zf.namelist() if "/" in n}
    assert folders == {topic["guid"]}


def test_bcf_rejects_non_zip(tmp_path: Path) -> None:
    fake = tmp_path / "fake.bcf"
    fake.write_text("not a zip", encoding="utf-8")
    assert bcf_tool.main(["list", str(fake)]) == 2


def _bcf_from(tmp_path: Path, name: str, doc: dict, *extra: str) -> list[dict]:
    src, out = tmp_path / f"{name}.json", tmp_path / f"{name}.bcf"
    src.write_text(json.dumps(doc), encoding="utf-8")
    assert bcf_tool.main(["from-issues", str(src), "-o", str(out), *extra]) == 0
    return bcf_tool.read_topics(out)


def test_bcf_guid_follows_key_not_renumbered_id(tmp_path: Path) -> None:
    """Round 2 renumbers CL-0001 to a different clash: it must not reuse round 1's topic."""
    one = {**ISSUES["issues"][0], "data": {"key": "aaa111"}}
    round1 = _bcf_from(tmp_path, "r1", {**ISSUES, "issues": [one]})
    other = {**one, "title": "Column x Pipe", "data": {"key": "bbb222"}}
    round2 = _bcf_from(tmp_path, "r2", {**ISSUES, "issues": [other]})
    assert round1[0]["guid"] != round2[0]["guid"]
    moved = {**one, "id": "CL-0007"}  # same clash, new number: same topic
    round3 = _bcf_from(tmp_path, "r3", {**ISSUES, "issues": [moved]})
    assert round3[0]["guid"] == round1[0]["guid"]
    elsewhere = _bcf_from(tmp_path, "p2", {**ISSUES, "issues": [one]}, "--project", "P002")
    assert elsewhere[0]["guid"] != round1[0]["guid"]


def test_bcf_round_trip_keeps_key_and_location(tmp_path: Path) -> None:
    issue = {**ISSUES["issues"][0], "data": {"key": "abc123def456"}}
    src, bcf_path, back = tmp_path / "i.json", tmp_path / "i.bcf", tmp_path / "b.json"
    src.write_text(json.dumps({**ISSUES, "issues": [issue]}), encoding="utf-8")
    assert bcf_tool.main(["from-issues", str(src), "-o", str(bcf_path)]) == 0
    assert bcf_tool.main(["to-issues", str(bcf_path), "-o", str(back)]) == 0
    (restored,) = json.loads(back.read_text(encoding="utf-8"))["issues"]
    assert restored["data"]["key"] == "abc123def456"
    assert restored["description"] == "Hard clash"
    assert restored["location"] == pytest.approx([5.0, 3.0, 2.75], abs=1e-3)


def test_bcf_rejects_foreign_json(tmp_path: Path) -> None:
    src, out = tmp_path / "x.json", tmp_path / "x.bcf"
    src.write_text(json.dumps({"issues": ISSUES["issues"]}), encoding="utf-8")
    assert bcf_tool.main(["from-issues", str(src), "-o", str(out)]) == 2
    assert not out.exists()


# --------------------------------------------------------------------------- cobie-handover
def test_cobie_extract_xlsx(sample_ifc: Path, tmp_path: Path) -> None:
    from openpyxl import load_workbook

    out = tmp_path / "cobie.xlsx"
    # 1: the sample model has gaps (missing serial numbers, chair without a space).
    assert cobie.main([str(sample_ifc), "-o", str(out), "--created-by", "fm@example.com"]) == 1
    workbook = load_workbook(out)
    assert workbook.sheetnames == [
        "Contact",
        "Facility",
        "Floor",
        "Space",
        "Zone",
        "Type",
        "Component",
        "System",
        "Attribute",
        "Gaps",
    ]
    floors = [row[0] for row in workbook["Floor"].iter_rows(min_row=2, values_only=True)]
    assert floors == ["Level 1", "Level 2"]
    components = {row[0] for row in workbook["Component"].iter_rows(min_row=2, values_only=True)}
    assert components == {"Chair"}  # duct segments are System members, not Components
    assert workbook["Space"]["E2"].value == "Level 1"  # FloorName
    assert workbook["Gaps"].max_row > 1


def test_cobie_extract_csv(sample_ifc: Path, tmp_path: Path) -> None:
    out = tmp_path / "cobie"
    assert (
        cobie.main(
            [str(sample_ifc), "-o", str(out), "--format", "csv", "--component-classes", "IfcFurniture"]
        )
        == 1
    )
    rows = list(csv.DictReader((out / "Component.csv").open(encoding="utf-8")))
    assert [r["Name"] for r in rows] == ["Chair"]
    gaps = list(csv.DictReader((out / "Gaps.csv").open(encoding="utf-8")))
    assert {g["Field"] for g in gaps if g["Name"] == "Chair"} == {"TypeName", "Space", "SerialNumber"}


def _mm_model(area_unit_prefix: str | None) -> ifcopenshell.file:
    """A millimetre model with one storey, one space and one warranted chair."""
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    project = run("root.create_entity", f, ifc_class="IfcProject", name="P")
    units = [run("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix="MILLI")]
    if area_unit_prefix != "none":
        units.append(run("unit.add_si_unit", f, unit_type="AREAUNIT", prefix=area_unit_prefix))
    run("unit.assign_unit", f, units=units)
    building = run("root.create_entity", f, ifc_class="IfcBuilding", name="B")
    storey = run("root.create_entity", f, ifc_class="IfcBuildingStorey", name="L1")
    space = run("root.create_entity", f, ifc_class="IfcSpace", name="S1")
    run("aggregate.assign_object", f, products=[building], relating_object=project)
    run("aggregate.assign_object", f, products=[storey], relating_object=building)
    run("aggregate.assign_object", f, products=[space], relating_object=storey)
    storey.Elevation = 3000.0
    qto = run("pset.add_qto", f, product=storey, name="Qto_BuildingStoreyBaseQuantities")
    run("pset.edit_qto", f, qto=qto, properties={"GrossHeight": 3500.0})
    # No AREAUNIT means the IFC SI default (m2), not the squared millimetre length unit;
    # only an explicit MILLI AREAUNIT makes the value 20_000_000 mm2.
    area = 20_000_000.0 if area_unit_prefix == "MILLI" else 20.0  # 20 m2
    qto = run("pset.add_qto", f, product=space, name="Qto_SpaceBaseQuantities")
    run(
        "pset.edit_qto",
        f,
        qto=qto,
        properties={"FinishCeilingHeight": 2700.0, "GrossFloorArea": area, "NetFloorArea": area},
    )
    chair = run("root.create_entity", f, ifc_class="IfcFurniture", name="Chair")
    pset = run("pset.add_pset", f, product=chair, name="Pset_Warranty")
    run("pset.edit_pset", f, pset=pset, properties={"WarrantyStartDate": "2025-01-01"})
    return f


@pytest.mark.parametrize("area_unit_prefix", [None, "MILLI", "none"])
def test_cobie_converts_lengths_and_areas_to_si(area_unit_prefix: str | None) -> None:
    """None: area unit m2; MILLI: mm2; "none": no area unit, so the IFC SI default m2."""
    sheets = cobie.extract(_mm_model(area_unit_prefix), "fm@example.com", ["IfcFurniture"])
    (floor,) = sheets["Floor"]
    assert floor["Elevation"] == 3.0 and floor["Height"] == 3.5
    (space,) = sheets["Space"]
    assert space["UsableHeight"] == 2.7
    assert space["GrossArea"] == 20.0 and space["NetArea"] == 20.0
    (chair,) = sheets["Component"]
    assert chair["WarrantyStartDate"] == "2025-01-01"
    assert chair["InstallationDate"] == ""  # not the warranty start date


def test_ids_booleans_upper_case_and_measures_numeric(tmp_path: Path) -> None:
    spec = {
        "title": "t",
        "specifications": [
            {
                "name": "s",
                "applicability": [
                    {"entity": "IfcWall"},
                    {"property": "Pset_WallCommon.IsExternal", "datatype": "IfcBoolean", "value": "true"},
                ],
                "requirements": [
                    {"property": "Pset_WallCommon.LoadBearing", "datatype": "IfcBoolean", "value": False},
                    {"property": "P.Power", "datatype": "IfcPowerMeasure", "value": {"min": 10}},
                ],
            }
        ],
    }
    src, out = tmp_path / "s.json", tmp_path / "s.ids"
    src.write_text(json.dumps(spec), encoding="utf-8")
    assert ids_build.main([str(src), "-o", str(out)]) == 0
    xml = out.read_text(encoding="utf-8")
    assert "<simpleValue>TRUE</simpleValue>" in xml and "<simpleValue>FALSE</simpleValue>" in xml
    assert ">true<" not in xml and ">false<" not in xml
    assert 'base="xs:double"' in xml


# --------------------------------------------------------------------------- ifc regressions
def test_bulk_edit_keeps_leading_zeros(sample_ifc_copy: Path, tmp_path: Path) -> None:
    out = tmp_path / "codes.ifc"
    args = [
        str(sample_ifc_copy),
        "IfcWall",
        "--set-property",
        "Pset_WallCommon.Reference=007",
        "--set-property",
        "ACME_Common.Code=0042",
        "--set-property",
        "ACME_Common.Text=str:12",
        "--set-property",
        "ACME_Common.Count=12",
        "-o",
        str(out),
    ]
    assert bulk_edit.main(args) == 0
    model = ifcopenshell.open(str(out))  # keep the file alive: 0.9 entities do not
    wall = model.by_type("IfcWall")[0]
    psets = ifcopenshell.util.element.get_psets(wall)
    assert psets["Pset_WallCommon"]["Reference"] == "007"
    assert psets["ACME_Common"]["Code"] == "0042"
    assert psets["ACME_Common"]["Text"] == "12"
    assert psets["ACME_Common"]["Count"] == 12


def test_scripts_reject_broken_ifc_with_2(tmp_path: Path) -> None:
    broken = tmp_path / "broken.ifc"
    broken.write_text("ISO-10303-21;\nnot really\n", encoding="utf-8")
    assert summary.main([str(broken)]) == 2
    assert bulk_edit.main([str(broken), "IfcWall", "--delete", "--dry-run"]) == 2


def test_query_si_converts_quantities_by_kind(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import ifcopenshell.api

    f = ifcopenshell.file(schema="IFC4")
    run = ifcopenshell.api.run
    run("root.create_entity", f, ifc_class="IfcProject", name="P")
    units = [
        run("unit.add_si_unit", f, unit_type="LENGTHUNIT", prefix="MILLI"),
        run("unit.add_si_unit", f, unit_type="AREAUNIT"),
        run("unit.add_si_unit", f, unit_type="VOLUMEUNIT"),
    ]
    run("unit.assign_unit", f, units=units)
    slab = run("root.create_entity", f, ifc_class="IfcSlab", name="S1")
    qto = run("pset.add_qto", f, product=slab, name="Qto_SlabBaseQuantities")
    run("pset.edit_qto", f, qto=qto, properties={"Width": 250.0, "NetVolume": 7.5})
    path = tmp_path / "mm.ifc"
    f.write(str(path))
    cols = ["-c", "Qto_SlabBaseQuantities.Width", "-c", "Qto_SlabBaseQuantities.NetVolume"]
    assert query.main([str(path), "IfcSlab", *cols, "--si", "--format", "json"]) == 0
    (row,) = json.loads(capsys.readouterr().out)
    assert row["Qto_SlabBaseQuantities.Width"] == pytest.approx(0.25)
    assert row["Qto_SlabBaseQuantities.NetVolume"] == pytest.approx(7.5)  # m3, not 7.5e-9


def test_query_typo_class_is_an_error(sample_ifc: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert query.main([str(sample_ifc), "IfcWal", "--count"]) == 2
    assert "unknown IFC class 'IfcWal'" in capsys.readouterr().err
    # classes after "!" and "+" are checked too; real ones still work
    assert query.main([str(sample_ifc), "IfcElement, ! IfcWal"]) == 2
    assert query.main([str(sample_ifc), "IfcWall + IfcColumn", "--count"]) == 0


def test_summary_counts_type_property_sets(sample_ifc_mm: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert summary.main([str(sample_ifc_mm), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["property_sets"].get("Pset_WallCommon (type)") == 1


def test_summary_sorts_storeys_by_elevation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.root
    import ifcopenshell.api.unit

    model = ifcopenshell.api.project.create_file(version="IFC4")
    project = ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="P")
    ifcopenshell.api.unit.assign_unit(model)
    building = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuilding", name="B")
    ifcopenshell.api.aggregate.assign_object(model, products=[building], relating_object=project)
    for name, elevation in (("Level 2", 3.0), ("Level 1", 0.0)):
        storey = ifcopenshell.api.root.create_entity(model, ifc_class="IfcBuildingStorey", name=name)
        storey.Elevation = elevation
        ifcopenshell.api.aggregate.assign_object(model, products=[storey], relating_object=building)
    path = tmp_path / "storeys.ifc"
    model.write(str(path))
    assert summary.main([str(path), "--format", "json"]) == 0
    tree = json.loads(capsys.readouterr().out)["spatial_structure"][0]["children"][0]["children"]
    assert [s["name"] for s in tree] == ["Level 1", "Level 2"]


def test_bcf_comments_round_trip_and_new_folders(tmp_path: Path) -> None:
    doc = json.loads(json.dumps(ISSUES))
    comment = {"author": "mep@example.com", "date": "2026-12-10T09:00:00Z", "text": "Duct lowered 100 mm"}
    for n, issue in enumerate(doc["issues"]):
        issue.setdefault("data", {})["key"] = f"k{n}"
    doc["issues"][0]["data"]["comments"] = [comment]
    src = tmp_path / "i.json"
    src.write_text(json.dumps(doc), encoding="utf-8")
    bcf_path = tmp_path / "new" / "round2.bcf"  # folder does not exist yet
    assert bcf_tool.main(["from-issues", str(src), "-o", str(bcf_path)]) == 0
    back = tmp_path / "also-new" / "back.json"
    assert bcf_tool.main(["to-issues", str(bcf_path), "-o", str(back)]) == 0
    restored = {i["id"]: i for i in json.loads(back.read_text(encoding="utf-8"))["issues"]}
    assert restored["CL-0001"]["data"]["comments"] == [comment]
    # writing the returned issues again keeps one copy of the comment, with the same GUID
    again = tmp_path / "again.bcf"
    assert bcf_tool.main(["from-issues", str(back), "-o", str(again)]) == 0
    with zipfile.ZipFile(bcf_path) as a, zipfile.ZipFile(again) as b:

        def markup(z: zipfile.ZipFile) -> bytes:
            return next(
                z.read(n) for n in z.namelist() if n.endswith("markup.bcf") and b"Duct lowered" in z.read(n)
            )

        def guid(m: bytes) -> bytes:
            return m.split(b'<Comment Guid="')[1].split(b'"')[0]

        assert markup(a).count(b"<Comment Guid=") == 1 and markup(b).count(b"<Comment Guid=") == 1
        assert guid(markup(a)) == guid(markup(b))


# --------------------------------------------------------------------------- review v0.9.1 fixes
def test_data_scripts_avoid_wrapped_data() -> None:
    """``entity_instance.wrapped_data`` is gone in IfcOpenShell 0.9; ``element.file`` works in both."""
    scripts = sorted((ROOT / SKILLS).glob("*/scripts/*.py"))
    offenders = [p.name for p in scripts if "wrapped_data" in p.read_text(encoding="utf-8")]
    assert offenders == []


def test_summary_reports_storey_elevation_in_metres(sample_ifc_mm: Path, tmp_path: Path, capsys) -> None:
    model = ifcopenshell.open(str(sample_ifc_mm))
    level = model.by_type("IfcBuildingStorey")[0]
    level.Elevation = 3000.0  # file unit is mm
    path = tmp_path / "mm-elev.ifc"
    model.write(str(path))
    assert summary.main([str(path), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)

    def storeys(nodes):
        for node in nodes:
            if node["class"] == "IfcBuildingStorey":
                yield node
            yield from storeys(node.get("children", []))

    (storey,) = [s for s in storeys(data["spatial_structure"]) if s["name"] == level.Name]
    assert storey["elevation_m"] == pytest.approx(3.0)
    assert "elevation" not in storey
    assert summary.main([str(path)]) == 0
    assert "@ 3 m" in capsys.readouterr().out


def write_spec(tmp_path: Path, *facets: dict, applicability=None, version="IFC4") -> Path:
    spec = {
        "title": "lint test",
        "specifications": [
            {
                "name": "S1",
                "ifc_version": [version],
                "applicability": applicability or [{"entity": "IfcWall"}],
                "requirements": list(facets),
            }
        ],
    }
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def test_ids_lint_catches_semantic_errors(tmp_path: Path, capsys) -> None:
    spec = write_spec(
        tmp_path,
        {"property": "Pset_WallCommon.FireRatin", "datatype": "IfcLabel"},
        {"property": "Pset_WallCommon.IsExternal", "datatype": "IfcLabel"},
        {"property": "Pset_WallCommon.LoadBearing"},
        {"property": "Pset_MadeUp.Thing", "datatype": "IfcLabel"},
        applicability=[{"entity": "IfcWal"}],
    )
    assert ids_build.main([str(spec), "--lint", "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["schema"] == "bim-skills/issues@1"
    rules = {i["data"]["rule"] for i in report["issues"]}
    assert {
        "unknown-entity",
        "unknown-property",
        "datatype-mismatch",
        "missing-datatype",
        "reserved-pset",
    } <= rules
    fire = next(i for i in report["issues"] if i["data"]["rule"] == "unknown-property")
    assert "FireRating" in fire["description"]  # did-you-mean suggestion
    assert all(i["data"]["key"] for i in report["issues"])
    # building refuses to write a file that lint rejects
    out = tmp_path / "bad.ids"
    assert ids_build.main([str(spec), "-o", str(out)]) == 1
    assert not out.exists()


def test_ids_lint_passes_the_shipped_example(tmp_path: Path, capsys) -> None:
    spec = ROOT / SKILLS / "ids-authoring/assets/ids-spec.json"
    assert ids_build.main([str(spec), "--lint"]) == 0
    out = tmp_path / "ok.ids"
    assert ids_build.main([str(spec), "-o", str(out)]) == 0
    assert ids_build.main([str(out), "--lint"]) == 0  # an .ids file is linted too


def test_ids_bad_ifc_version_is_one_line(tmp_path: Path, capsys) -> None:
    spec = write_spec(tmp_path, {"attribute": "Name"}, version="IFC4X3")
    assert ids_build.main([str(spec), "-o", str(tmp_path / "x.ids")]) == 2
    err = capsys.readouterr().err.strip()
    assert err.count("\n") == 0 and "IFC4X3_ADD2" in err


def test_bulk_edit_unknown_class_and_no_match(sample_ifc_copy: Path, tmp_path: Path, capsys) -> None:
    out = tmp_path / "x.ifc"
    assert bulk_edit.main([str(sample_ifc_copy), "IfcWal", "--delete", "-o", str(out)]) == 2
    assert "unknown IFC class" in capsys.readouterr().err
    assert bulk_edit.main([str(sample_ifc_copy), "IfcDoor", "--delete", "-o", str(out)]) == 0
    assert "warning: no element matches" in capsys.readouterr().err
    assert not out.exists()


def test_bcf_unknown_status_and_severity_warn(tmp_path: Path, capsys) -> None:
    issue = {**ISSUES["issues"][1], "status": "weird", "severity": "blocker", "category": "oops"}
    path, bcf = tmp_path / "i.json", tmp_path / "w.bcf"
    path.write_text(json.dumps({**ISSUES, "issues": [issue]}), encoding="utf-8")
    assert bcf_tool.main(["from-issues", str(path), "-o", str(bcf)]) == 0
    err = capsys.readouterr().err
    assert "status 'weird'" in err and "severity 'blocker'" in err and "category 'oops'" in err


def test_bcf_validate(tmp_path: Path, capsys) -> None:
    path, bcf = tmp_path / "i.json", tmp_path / "ok.bcf"
    path.write_text(json.dumps(ISSUES), encoding="utf-8")
    assert bcf_tool.main(["from-issues", str(path), "-o", str(bcf)]) == 0
    assert bcf_tool.main(["validate", str(bcf)]) == 0
    ext = tmp_path / "extensions.xsd"
    ext.write_text(
        '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">'
        '<xs:simpleType name="TopicType"><xs:restriction base="xs:string">'
        '<xs:enumeration value="Issue"/></xs:restriction></xs:simpleType>'
        '<xs:simpleType name="TopicStatus"><xs:restriction base="xs:string">'
        '<xs:enumeration value="Open"/></xs:restriction></xs:simpleType>'
        "</xs:schema>",
        encoding="utf-8",
    )
    capsys.readouterr()
    assert bcf_tool.main(["validate", str(bcf), "--extensions", str(ext)]) == 1
    out = capsys.readouterr().out
    assert "TopicType 'Clash'" in out and "TopicStatus 'In Progress'" in out
    broken = tmp_path / "broken.bcf"
    with zipfile.ZipFile(bcf) as src, zipfile.ZipFile(broken, "w") as dst:
        for name in src.namelist():
            data = src.read(name)
            if name.endswith("markup.bcf"):
                data = data.replace(b"<CreationAuthor>", b"<X>").replace(b"</CreationAuthor>", b"</X>")
            if name != "bcf.version":
                dst.writestr(name, data)
    assert bcf_tool.main(["validate", str(broken)]) == 1
    out = capsys.readouterr().out
    assert "bcf.version" in out and "CreationAuthor" in out
