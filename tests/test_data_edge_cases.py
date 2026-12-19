"""Messy-input tests for the data plugin (v0.10.1 review): wrong results must not look clean."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.type
import ifcopenshell.api.unit
import ifcopenshell.util.element as eu
import pytest
from conftest import ROOT, load_script

SKILLS = "plugins/data/skills"
bulk_edit = load_script(f"{SKILLS}/ifc/scripts/ifc_bulk_edit.py")
query = load_script(f"{SKILLS}/ifc/scripts/ifc_query.py")
from_spec = load_script(f"{SKILLS}/ifc/scripts/ifc_from_spec.py")
ids_build = load_script(f"{SKILLS}/ids-authoring/scripts/ids_from_spec.py")
bcf_tool = load_script(f"{SKILLS}/bcf-workflow/scripts/bcf_tool.py")
to_sqlite = load_script(f"{SKILLS}/sqlite-bim/scripts/ifc_to_sqlite.py")
charts = load_script(f"{SKILLS}/bim-data-analysis/scripts/bim_charts.py")
excel_diff = load_script(f"{SKILLS}/schedule-excel-roundtrip/scripts/excel_diff.py")


def walls_model(schema: str = "IFC4", count: int = 3):
    """Millimetre model with walls W1..Wn."""
    model = ifcopenshell.file(schema=schema)
    if schema == "IFC2X3":  # the API needs an owner there, as every real export has
        person, organisation = model.createIfcPerson(FamilyName="A"), model.createIfcOrganization(Name="O")
        model.createIfcPersonAndOrganization(person, organisation)
        model.createIfcApplication(organisation, "1", "Test", "test")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="P")
    mm = ifcopenshell.api.unit.add_si_unit(model, unit_type="LENGTHUNIT", prefix="MILLI")
    ifcopenshell.api.unit.assign_unit(model, units=[mm])
    walls = [
        ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall", name=f"W{n}")
        for n in range(1, count + 1)
    ]
    return model, walls


def save(model, path: Path) -> Path:
    model.write(str(path))
    return path


def values(path: Path, ifc_class: str, pset: str, name: str) -> dict:
    model = ifcopenshell.open(str(path))
    return {e.Name: eu.get_pset(e, pset, name) for e in model.by_type(ifc_class)}


# --- ifc: bulk edit ---------------------------------------------------------------------------
@pytest.mark.parametrize("schema", ["IFC2X3", "IFC4", "IFC4X3_ADD2"])
def test_bulk_edit_shared_pset_changes_only_the_selection(schema: str, tmp_path: Path, capsys) -> None:
    model, walls = walls_model(schema)
    pset = ifcopenshell.api.pset.add_pset(model, product=walls[0], name="ACME_Shared")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Zone": "A", "Keep": "x"})
    ifcopenshell.api.pset.assign_pset(model, products=walls[1:], pset=pset)
    src, out = save(model, tmp_path / "in.ifc"), tmp_path / "out.ifc"
    selector = 'IfcWall, Name="W1" + IfcWall, Name="W2"'
    assert bulk_edit.main([str(src), selector, "--set-property", "ACME_Shared.Zone=B", "-o", str(out)]) == 0
    assert values(out, "IfcWall", "ACME_Shared", "Zone") == {"W1": "B", "W2": "B", "W3": "A"}
    assert set(values(out, "IfcWall", "ACME_Shared", "Keep").values()) == {"x"}
    assert "2 shared property/quantity set(s) copied" in capsys.readouterr().err


def test_bulk_edit_whole_selection_keeps_the_shared_pset(tmp_path: Path, capsys) -> None:
    model, walls = walls_model()
    pset = ifcopenshell.api.pset.add_pset(model, product=walls[0], name="ACME_Shared")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Zone": "A"})
    ifcopenshell.api.pset.assign_pset(model, products=walls[1:], pset=pset)
    src, out = save(model, tmp_path / "in.ifc"), tmp_path / "out.ifc"
    assert bulk_edit.main([str(src), "IfcWall", "--set-property", "ACME_Shared.Zone=B", "-o", str(out)]) == 0
    assert set(values(out, "IfcWall", "ACME_Shared", "Zone").values()) == {"B"}
    assert len(ifcopenshell.open(str(out)).by_type("IfcPropertySet")) == 1
    assert "copied" not in capsys.readouterr().err


def test_bulk_edit_pset_shared_by_types(tmp_path: Path) -> None:
    model, _ = walls_model()
    types = [
        ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name=f"T{n}") for n in (1, 2)
    ]
    pset = ifcopenshell.api.pset.add_pset(model, product=types[0], name="ACME_T")
    ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"Zone": "A"})
    ifcopenshell.api.pset.assign_pset(model, products=[types[1]], pset=pset)
    src, out = save(model, tmp_path / "in.ifc"), tmp_path / "out.ifc"
    args = [str(src), 'IfcWallType, Name="T1"', "--set-property", "ACME_T.Zone=B", "-o", str(out)]
    assert bulk_edit.main(args) == 0
    assert values(out, "IfcWallType", "ACME_T", "Zone") == {"T1": "B", "T2": "A"}


@pytest.mark.parametrize("share", ["set", "quantity"])
def test_bulk_edit_shared_quantities(share: str, tmp_path: Path) -> None:
    model, walls = walls_model(count=2)
    qto = ifcopenshell.api.pset.add_qto(model, product=walls[0], name="Qto_WallBaseQuantities")
    ifcopenshell.api.pset.edit_qto(model, qto=qto, properties={"Length": 1000.0})
    if share == "set":
        ifcopenshell.api.pset.assign_pset(model, products=[walls[1]], pset=qto)
    else:  # two sets that point to the same IfcQuantityLength
        other = ifcopenshell.api.pset.add_qto(model, product=walls[1], name="Qto_WallBaseQuantities")
        other.Quantities = qto.Quantities
    src, out = save(model, tmp_path / "in.ifc"), tmp_path / "out.ifc"
    assignment = "Qto_WallBaseQuantities.Length=2000"
    assert bulk_edit.main([str(src), 'IfcWall, Name="W1"', "--set-property", assignment, "-o", str(out)]) == 0
    assert values(out, "IfcWall", "Qto_WallBaseQuantities", "Length") == {"W1": 2000.0, "W2": 1000.0}


def test_bulk_edit_refuses_to_overwrite_its_input(sample_ifc_copy: Path, capsys) -> None:
    before = sample_ifc_copy.read_bytes()
    same = sample_ifc_copy.parent / "." / sample_ifc_copy.name
    assert bulk_edit.main([str(sample_ifc_copy), "IfcWall", "--delete", "-o", str(same)]) == 2
    assert "--in-place" in capsys.readouterr().err
    other = str(sample_ifc_copy.parent / "other.ifc")
    assert bulk_edit.main([str(sample_ifc_copy), "IfcWall", "--delete", "--in-place", "-o", other]) == 2
    assert query.main([str(sample_ifc_copy), "IfcWall", "-o", str(same)]) == 2
    assert to_sqlite.main([str(sample_ifc_copy), "-o", str(same), "--overwrite"]) == 2
    assert sample_ifc_copy.read_bytes() == before


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1E5", "1E5"),
        ("12E3", "12E3"),
        ("1_000", "1_000"),
        ("nan", "nan"),
        ("inf", "inf"),
        ("007", "007"),
        ("12", 12),
        ("-3", -3),
        ("0.5", 0.5),
        (".5", 0.5),
        ("0", 0),
        ("true", True),
        ("str:12", "12"),
    ],
)
def test_bulk_edit_value_types(raw: str, expected) -> None:
    result = bulk_edit.parse_value(raw)
    assert result == expected and type(result) is type(expected)


def test_bulk_edit_prints_the_value_type_and_checks_quantities(tmp_path: Path, capsys) -> None:
    model, walls = walls_model(count=1)
    qto = ifcopenshell.api.pset.add_qto(model, product=walls[0], name="Qto_WallBaseQuantities")
    ifcopenshell.api.pset.edit_qto(model, qto=qto, properties={"Length": 1000.0})
    src, out = save(model, tmp_path / "in.ifc"), str(tmp_path / "out.ifc")
    args = [str(src), "IfcWall", "-o", out, "--set-property"]
    assert bulk_edit.main([*args, "ACME_X.Code=1E5"]) == 0
    assert "'1E5' (text)" in capsys.readouterr().err
    assert values(Path(out), "IfcWall", "ACME_X", "Code") == {"W1": "1E5"}
    assert bulk_edit.main([*args, "Qto_WallBaseQuantities.Length=1e3"]) == 0
    for bad in ("nan", "1_000", "two"):
        assert bulk_edit.main([*args, f"Qto_WallBaseQuantities.Length={bad}"]) == 2


# --- ifc / sqlite-bim: values with their own unit ---------------------------------------------
@pytest.fixture()
def own_units_ifc(tmp_path: Path) -> Path:
    model, (wall,) = walls_model(count=1)
    metre = model.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    derived = model.createIfcDerivedUnit([model.createIfcDerivedUnitElement(metre, 1)], "LINEARFORCEUNIT")
    qto = ifcopenshell.api.pset.add_qto(model, product=wall, name="ACME_Q")
    qto.Quantities = [
        model.createIfcQuantityLength("Len", None, metre, 2.5),
        model.createIfcQuantityLength("LenProject", None, None, 2500.0),
    ]
    pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="ACME_P")

    def length(name: str, value: float, unit=None):
        measure = model.create_entity("IfcLengthMeasure", value)
        return model.createIfcPropertySingleValue(name, None, measure, unit)

    pset.HasProperties = [
        length("Gap", 2.5, metre),
        length("GapProject", 2500.0),
        length("Odd", 9.0, derived),
        length("Zero", 0.0, metre),
    ]
    return save(model, tmp_path / "own-units.ifc")


def test_query_si_uses_the_quantity_unit(own_units_ifc: Path, capsys) -> None:
    columns = ["-c", "ACME_Q.Len", "-c", "ACME_Q.LenProject"]
    assert query.main([str(own_units_ifc), "IfcWall", *columns, "--si", "--format", "json"]) == 0
    (row,) = json.loads(capsys.readouterr().out)
    assert row == {"ACME_Q.Len": pytest.approx(2.5), "ACME_Q.LenProject": pytest.approx(2.5)}


def test_sqlite_num_si_uses_the_property_unit(own_units_ifc: Path, tmp_path: Path) -> None:
    db = tmp_path / "u.sqlite"
    assert to_sqlite.main([str(own_units_ifc), "-o", str(db)]) == 0
    con = sqlite3.connect(db)
    rows = dict(con.execute("SELECT name, num_si FROM properties"))
    con.close()
    assert rows["Gap"] == pytest.approx(2.5) and rows["GapProject"] == pytest.approx(2.5)
    assert rows["Odd"] is None  # not a length unit: no SI value instead of a wrong one
    assert rows["Zero"] == 0.0


def test_sqlite_overwrite_keeps_the_old_database_on_failure(sample_ifc: Path, tmp_path: Path) -> None:
    db, broken = tmp_path / "own.db", tmp_path / "broken.ifc"
    broken.write_text("ISO-10303-21;\nnot really\n", encoding="utf-8")
    assert to_sqlite.main([str(sample_ifc), "-o", str(db)]) == 0
    before = db.read_bytes()
    assert to_sqlite.main([str(sample_ifc), str(broken), "-o", str(db), "--overwrite"]) == 2
    assert db.read_bytes() == before
    assert to_sqlite.main([str(sample_ifc), "-o", str(db), "--overwrite"]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["broken.ifc", "own.db"]  # no leftovers


# --- ifc: model from a JSON spec --------------------------------------------------------------
@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ({}, "no storeys"),
        ({"storys": []}, "did you mean 'storeys'"),
        ({"storeys": [{"name": "L1", "doors": [{}]}]}, "unknown key 'doors'"),
        (
            {"storeys": [{"name": "L1", "walls": [{"start": [0, 0], "end": [1, 0], "thicknes": 1}]}]},
            "thickness",
        ),
        ({"storeys": [{"name": "L1", "walls": [{"start": [0, 0]}]}]}, "'end'"),
        ({"storeys": ["L1"]}, "expected an object"),
        ([], "expected an object"),
    ],
)
def test_from_spec_rejects_what_it_would_ignore(spec, message: str, tmp_path: Path, capsys) -> None:
    path, out = tmp_path / "s.json", tmp_path / "s.ifc"
    path.write_text(json.dumps(spec), encoding="utf-8")
    assert from_spec.main([str(path), "-o", str(out)]) == 2
    assert message in capsys.readouterr().err
    assert not out.exists()


# --- ids-authoring ----------------------------------------------------------------------------
def ids_spec(tmp_path: Path, applicability: list, requirements: list, version: str = "IFC4", **extra) -> Path:
    specification = {"name": "S", "ifc_version": [version], "applicability": applicability}
    specification |= {"requirements": requirements, **extra}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps({"title": "t", "specifications": [specification]}), encoding="utf-8")
    return path


WALL = {"entity": "IfcWall"}
NAME = {"attribute": "Name"}


@pytest.mark.parametrize(
    ("applicability", "requirements", "extra", "message"),
    [
        ([{**WALL, "predefinedType": "SOLIDWALL"}], [NAME], {}, "'predefined_type'"),
        ([WALL], [{**NAME, "values": "A"}], {}, "'value'"),
        ([WALL], [{**NAME, "value": {"patern": "A", "length": 1}}], {}, "'pattern'"),
        ([WALL], [{"property": "P.X", "dataType": "IfcLabel"}], {}, "'datatype'"),
        ([WALL], [{"atribute": "Name"}], {}, "'attribute'"),
        ([WALL], [{"entity": "IfcWall", "attribute": "Name"}], {}, "unknown key 'attribute'"),
        ([WALL], [NAME], {"requirement": []}, "'requirements'"),
        ([WALL], [NAME], {"occurs": "requird"}, "occurs"),
        ([{**WALL, "cardinality": "prohibited"}], [NAME], {}, "cardinality"),
        ([], [NAME], {}, "no applicability"),
    ],
)
def test_ids_unknown_keys_are_rejected(
    applicability, requirements, extra, message: str, tmp_path: Path, capsys
) -> None:
    spec, out = ids_spec(tmp_path, applicability, requirements, **extra), tmp_path / "s.ids"
    assert ids_build.main([str(spec), "-o", str(out)]) == 2
    assert message in capsys.readouterr().err
    assert not out.exists()
    assert ids_build.main([str(spec), "--lint"]) == 2


def test_ids_comment_keys_are_allowed(tmp_path: Path) -> None:
    spec = ids_spec(tmp_path, [WALL], [{**NAME, "_comment": "why"}])
    assert ids_build.main([str(spec), "-o", str(tmp_path / "s.ids")]) == 0


def lint_rules(path: Path, capsys) -> set[str]:
    capsys.readouterr()
    ids_build.main([str(path), "--lint", "--format", "json"])
    return {i["data"]["rule"] for i in json.loads(capsys.readouterr().out)["issues"]}


FIRE = {"property": "Pset_WallCommon.FireRating", "datatype": "IfcLabel"}


@pytest.mark.parametrize("version", ["IFC2X3", "IFC4", "IFC4X3_ADD2"])
@pytest.mark.parametrize(
    ("applicability", "requirement", "flagged"),
    [
        ({"entity": "IfcDoor"}, FIRE, True),
        ({"entity": "IfcWall"}, FIRE, False),
        ({"entity": "IfcWallStandardCase"}, FIRE, False),
        ({"entity": "IfcWallType"}, FIRE, False),
        ({"entity": "IfcBuildingElement"}, FIRE, False),  # a wall is one of them
        ({"entity": "IfcDoor"}, {"property": "Pset_DoorCommon.FireRating", "datatype": "IfcLabel"}, False),
        ({"entity": "IfcDoor"}, {"property": "ACME_Wall.X", "datatype": "IfcLabel"}, False),
        (
            {"entity": "IfcSpace"},
            {"property": "Pset_SpaceCommon.IsExternal", "datatype": "IfcBoolean"},
            False,
        ),
    ],
)
def test_ids_lint_pset_applicability(version, applicability, requirement, flagged, tmp_path, capsys) -> None:
    rules = lint_rules(ids_spec(tmp_path, [applicability], [requirement], version), capsys)
    assert ("pset-not-applicable" in rules) is flagged


def test_ids_lint_pset_for_another_predefined_type(tmp_path: Path, capsys) -> None:
    prop = {"property": "Pset_BoilerTypeSteam.MaximumOutletPressure", "datatype": "IfcLabel"}
    water = {"entity": "IfcBoiler", "predefined_type": "WATER"}
    steam = {"entity": "IfcBoiler", "predefined_type": "STEAM"}
    assert "pset-not-applicable" in lint_rules(ids_spec(tmp_path, [water], [prop]), capsys)
    assert "pset-not-applicable" not in lint_rules(ids_spec(tmp_path, [steam], [prop]), capsys)
    assert "pset-not-applicable" not in lint_rules(
        ids_spec(tmp_path, [{"entity": "IfcBoiler"}], [prop]), capsys
    )


@pytest.mark.parametrize("pattern", [r"\p{L}{2}\d+", r"\i\c*", "(REI|EI) [0-9]+", "[a-z-[aeiou]]+", r"a\.b"])
def test_ids_accepts_xsd_regex(pattern: str, tmp_path: Path, capsys) -> None:
    spec = ids_spec(tmp_path, [WALL], [{**NAME, "value": {"pattern": pattern}}])
    assert "invalid-pattern" not in lint_rules(spec, capsys)
    assert ids_build.main([str(spec), "-o", str(tmp_path / "p.ids")]) == 0


@pytest.mark.parametrize("pattern", [r"\bEI.*", "EI.*?", "a+?", "(?=a)b", "(?:a)", "[", "(a", r"(a)\1"])
def test_ids_rejects_non_xsd_regex(pattern: str, tmp_path: Path, capsys) -> None:
    spec = ids_spec(tmp_path, [WALL], [{**NAME, "value": {"pattern": pattern}}])
    assert "invalid-pattern" in lint_rules(spec, capsys)
    assert ids_build.main([str(spec), "-o", str(tmp_path / "p.ids")]) == 1


@pytest.mark.parametrize("value", [False, "false", "FALSE", "0", 0])
def test_ids_boolean_matches_real_ifc_booleans(value, tmp_path: Path) -> None:
    """The lowercase value must select .F. walls and only those, through a written .ids file."""
    from ifctester import ids

    model, walls = walls_model(count=3)
    for wall, flag in zip(walls[:2], (True, False), strict=True):
        pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="Pset_WallCommon")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties={"IsExternal": flag})
    external = {"property": "Pset_WallCommon.IsExternal", "datatype": "IfcBoolean", "value": value}
    out = tmp_path / "b.ids"
    assert ids_build.main([str(ids_spec(tmp_path, [WALL, external], [external])), "-o", str(out)]) == 0
    xml = out.read_text(encoding="utf-8")
    assert "<simpleValue>false</simpleValue>" in xml and "FALSE" not in xml
    document = ids.open(str(out), validate=True)
    document.validate(model)
    (specification,) = document.specifications
    assert {w.Name for w in specification.applicable_entities} == {"W2"}
    assert specification.status is True


def test_ids_boolean_attribute_is_lowercase(tmp_path: Path) -> None:
    out = tmp_path / "a.ids"
    spec = ids_spec(tmp_path, [{"entity": "IfcTask"}], [{"attribute": "IsMilestone", "value": True}])
    assert ids_build.main([str(spec), "-o", str(out)]) == 0
    assert "<simpleValue>true</simpleValue>" in out.read_text(encoding="utf-8")


def test_ids_bad_booleans(tmp_path: Path, capsys) -> None:
    prop = {"property": "Pset_WallCommon.IsExternal", "datatype": "IfcBoolean", "value": "yes"}
    out = tmp_path / "b.ids"
    assert ids_build.main([str(ids_spec(tmp_path, [WALL], [prop])), "-o", str(out)]) == 2
    assert "not a boolean" in capsys.readouterr().err
    assert ids_build.main([str(ids_spec(tmp_path, [WALL], [{**prop, "value": True}])), "-o", str(out)]) == 0
    xml = out.read_text(encoding="utf-8").replace("<simpleValue>true<", "<simpleValue>TRUE<")
    out.write_text(xml, encoding="utf-8")  # someone else's IDS
    assert "boolean-value" in lint_rules(out, capsys)


# --- bcf-workflow -----------------------------------------------------------------------------
@pytest.mark.parametrize("description", ["Wall clash", "", "Two\nlines"])
@pytest.mark.parametrize("key", ["k 1 with space", "abc123", "a: b"])
def test_bcf_round_trip_keeps_any_key(key: str, description: str, tmp_path: Path) -> None:
    issue = {"id": "A1", "title": "T", "description": description, "data": {"key": key}}
    src, bcf, back = tmp_path / "i.json", tmp_path / "i.bcf", tmp_path / "o.json"
    src.write_text(json.dumps({"schema": "bim-skills/issues@1", "issues": [issue]}), encoding="utf-8")
    assert bcf_tool.main(["from-issues", str(src), "-o", str(bcf)]) == 0
    assert bcf_tool.main(["to-issues", str(bcf), "-o", str(back)]) == 0
    (got,) = json.loads(back.read_text(encoding="utf-8"))["issues"]
    assert got["data"]["key"] == key
    assert got["description"].strip() == description


def test_bcf_free_text_is_not_a_key() -> None:
    assert bcf_tool.KEY_LINE.search("Door key: missing in room 3") is None


# --- bim-data-analysis ------------------------------------------------------------------------
def test_completeness_warns_about_names_not_in_the_model(sample_ifc: Path, tmp_path: Path, capsys) -> None:
    db = tmp_path / "s.sqlite"
    assert to_sqlite.main([str(sample_ifc), "-o", str(db)]) == 0
    base = [str(db), "completeness", "--format", "json"]
    capsys.readouterr()
    args = ["--property", "Pset_WallCommon.FireRatng", "--class", "IfcWall"]
    assert charts.main([*base, *args]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)[0]["pct"] == 0.0  # the row stays: the data may really be missing
    assert "did you mean Pset_WallCommon.FireRating?" in captured.err
    args = ["--property", "Pset_WallCommon.FireRating", "--class", "IfcWall"]
    assert charts.main([*base, *args]) == 0
    assert "warning" not in capsys.readouterr().err
    assert charts.main([*base, *args, "--class", "IfcDor"]) == 0
    assert "class IfcDor is on no element" in capsys.readouterr().err
    assert charts.main([*base, "--class", "IfcBuildingStorey"]) == 2
    assert "--all-classes" in capsys.readouterr().err


# --- schedule-excel-roundtrip -----------------------------------------------------------------
def book(path: Path, sheets: dict[str, list[list]]) -> Path:
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        for row in rows:
            ws.append(row)
    wb.save(path)
    return path


def excel(tmp_path: Path, capsys, old: dict, new: dict) -> tuple[int, dict]:
    a, b = book(tmp_path / "a.xlsx", old), book(tmp_path / "b.xlsx", new)
    code = excel_diff.main([str(a), str(b), "--format", "json"])
    assert excel_diff.main([str(a), str(b), "--format", "csv"]) == code
    return code, json.loads(capsys.readouterr().out.split("\nsheet,")[0])


def test_excel_diff_reports_repeated_headers(tmp_path: Path, capsys) -> None:
    header = ["UniqueId", "Mark", "Mark", "Level"]
    old = {"Doors": [header, ["u1", "a", "b", "L1"]]}
    code, out = excel(tmp_path, capsys, old, {"Doors": [header, ["u1", "CHANGED", "b", "L2"]]})
    assert code == 1
    assert any(p["parameter"] == "Mark" and "2 columns" in p["problem"] for p in out["problems"])
    assert [c["parameter"] for c in out["changes"]] == ["Level"]


def test_excel_diff_reports_renamed_sheets(tmp_path: Path, capsys) -> None:
    doors = [["UniqueId", "Mark"], ["d1", "D"]]
    old = {"Walls": [["UniqueId", "Mark"], ["w1", "a"]], "Doors": doors}
    new = {"Walls v2": [["UniqueId", "Mark"], ["w1", "b"]], "Doors": doors, "Notes": [["Remark"], ["hi"]]}
    code, out = excel(tmp_path, capsys, old, new)
    assert code == 1 and out["changes"] == []
    assert {(p["sheet"], p["problem"].split(" (")[0]) for p in out["problems"]} == {
        ("Walls", "sheet missing"),
        ("Walls v2", "sheet not in export"),
    }


def test_excel_diff_reports_edits_under_an_empty_header(tmp_path: Path, capsys) -> None:
    old = {"Doors": [["UniqueId", "Mark", None], ["u1", "a", "note"]]}
    code, out = excel(tmp_path, capsys, old, {"Doors": [["UniqueId", "Mark", None], ["u1", "a", "new"]]})
    assert code == 1 and "no header" in out["problems"][0]["problem"]
    code, out = excel(tmp_path, capsys, old, old)
    assert code == 0 and out["problems"] == []


# --- databricks-bim: code in the docs ----------------------------------------------------------
def test_parse_task_sketch_matches_sqlite_bim(sample_ifc: Path, tmp_path: Path) -> None:
    """parse() of the sketch, without Spark: same elements, same schema fields, revision rule."""
    import re

    text = (ROOT / SKILLS / "databricks-bim/references/parse-task.md").read_text(encoding="utf-8")
    code = re.search(r"```python\n(.*?)```", text, re.S).group(1).split("args = argparse")[0]
    code = "\n".join(line for line in code.splitlines() if "spark" not in line.lower() or "#" == line[:1])
    scope: dict = {}
    exec(compile(code, "parse-task.md", "exec"), scope)  # the repository's own documentation
    model = ifcopenshell.open(str(sample_ifc))
    wall = model.by_type("IfcWall")[0]
    opening = ifcopenshell.api.root.create_entity(model, ifc_class="IfcOpeningElement", name="O")
    pset = ifcopenshell.api.pset.add_pset(model, product=wall, name="ACME_X")
    pset.HasProperties = [model.createIfcPropertySingleValue("Empty", None, None, None)]
    qto = ifcopenshell.api.pset.add_qto(model, product=wall, name="Qto_WallBaseQuantities")
    ifcopenshell.api.pset.edit_qto(model, qto=qto, properties={"Length": 5.0})
    path, db = save(model, tmp_path / "m.ifc"), tmp_path / "m.sqlite"
    elements, quantities = scope["parse"](path, "P001", "C03", "2026-12-16")
    assert to_sqlite.main([str(path), "-o", str(db)]) == 0
    con = sqlite3.connect(db)
    guids = {g for (g,) in con.execute("SELECT guid FROM elements")}
    con.close()
    assert {e["guid"] for e in elements} == guids and opening.GlobalId not in guids
    names = re.compile(r"(\w+) (?:STRING|DOUBLE|MAP)")
    assert list(elements[0]) == names.findall(scope["ELEMENTS"])
    assert list(quantities[0]) == names.findall(scope["QUANTITIES"])
    assert next(e for e in elements if e["guid"] == wall.GlobalId)["props"]["ACME_X.Empty"] is None
    assert scope["DELIVERY"].fullmatch("2026-12-16_C03").groups() == ("2026-12-16", "C03")
    assert scope["DELIVERY"].fullmatch("2026-12-16") is None


def test_completeness_sql_keeps_zero_percent_rows() -> None:
    """The CTEs of gold.completeness on SQLite (GROUP BY ALL spelled out)."""
    import re

    text = (ROOT / SKILLS / "databricks-bim/SKILL.md").read_text(encoding="utf-8")
    sql = re.search(r"VIEW gold\.completeness AS\n(.*?);", text, re.S).group(1)
    keys = "project, model, revision, export_date, ifc_class"
    first, second = sql.split("GROUP BY ALL", 1)
    sql = first + f"GROUP BY {keys}" + second.replace("GROUP BY ALL", f"GROUP BY {keys}, pset, name")
    sql = sql.replace("silver.", "silver_")
    con = sqlite3.connect(":memory:")
    columns = "project, model, revision, export_date, guid, ifc_class"
    con.execute(f"CREATE TABLE silver_elements ({columns})")
    con.execute(f"CREATE TABLE silver_properties ({columns}, pset, name, value)")
    for guid, fire, external in (("d1", "", "True"), ("d2", None, None)):
        row = ("P", "m", "C03", "2026-12-16", guid, "IfcDoor")
        con.execute("INSERT INTO silver_elements VALUES (?,?,?,?,?,?)", row)
        for name, value in (("FireRating", fire), ("IsExternal", external)):
            data = (*row, "Pset_DoorCommon", name, value)
            con.execute("INSERT INTO silver_properties VALUES (?,?,?,?,?,?,?,?,?)", data)
    cursor = con.execute(sql)
    names = [c[0] for c in cursor.description]
    rows = {r["property"]: r["pct"] for r in (dict(zip(names, row, strict=True)) for row in cursor)}
    assert rows == {"FireRating": 0.0, "IsExternal": 50.0}
