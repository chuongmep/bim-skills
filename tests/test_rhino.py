"""Tests for the design plugin (.3dm inspection with rhino3dm)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import rhino3dm
from conftest import load_script

tool = load_script("plugins/programming/skills/rhino-api/scripts/rhino_inspect.py")


def build_model(path: Path, *, tagged: bool) -> Path:
    model = rhino3dm.File3dm()
    model.Settings.ModelUnitSystem = rhino3dm.UnitSystem.Millimeters
    walls = rhino3dm.Layer()
    walls.Name = "Walls"
    model.Layers.Add(walls)
    external = rhino3dm.Layer()
    external.Name = "External"
    external.ParentLayerId = model.Layers[0].Id
    model.Layers.Add(external)
    empty = rhino3dm.Layer()
    empty.Name = "Unused"
    model.Layers.Add(empty)

    attrs = rhino3dm.ObjectAttributes()
    attrs.LayerIndex = 1
    attrs.Name = "W1"
    attrs.SetUserString("IfcClass", "IfcWall")
    model.Objects.AddBrep(rhino3dm.Brep.CreateFromBox(rhino3dm.BoundingBox(0, 0, 0, 5000, 200, 3000)), attrs)

    point_attrs = rhino3dm.ObjectAttributes()
    point_attrs.LayerIndex = 1
    if tagged:
        point_attrs.Name = "P1"
        point_attrs.SetUserString("IfcClass", "IfcBuildingElementProxy")
        model.Layers[2].Name = "Kept"
        model.Objects.AddPoint(rhino3dm.Point3d(10, 20, 0), point_attrs)
        other = rhino3dm.ObjectAttributes()
        other.LayerIndex = 2
        other.Name = "P2"
        other.SetUserString("IfcClass", "IfcBuildingElementProxy")
        model.Objects.AddPoint(rhino3dm.Point3d(0, 0, 0), other)
    else:
        model.Objects.AddPoint(rhino3dm.Point3d(20_000_000, 0, 0), point_attrs)  # 20 km away in mm
    assert model.Write(str(path), 8)
    return path


def test_reports_units_layers_and_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    model = build_model(tmp_path / "massing.3dm", tagged=False)
    assert tool.main([str(model), "--require-key", "IfcClass", "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["units"] == "Millimeters"
    assert info["objects"] == 2 and info["unnamed_objects"] == 1
    assert {"Walls", "Walls::External", "Unused"} <= {la["path"] for la in info["layers"]}
    assert info["user_text_keys"] == {"IfcClass": 1}
    rules = {f["rule"] for f in info["findings"]}
    assert {"large-coordinates", "missing-user-text", "empty-layers"} <= rules


def test_clean_model_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    model = build_model(tmp_path / "clean.3dm", tagged=True)
    assert tool.main([str(model), "--require-key", "IfcClass"]) == 0
    assert "Findings (0)" in capsys.readouterr().out


def test_block_definition_geometry_is_not_a_model_object(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = build_model(tmp_path / "blocks.3dm", tagged=True)
    model = rhino3dm.File3dm.Read(str(path))
    # untagged, far-away geometry that lives only inside a block definition
    geometry = [rhino3dm.Point(rhino3dm.Point3d(20_000_000, 0, 0))]
    assert model.InstanceDefinitions.Add("Door", "", "", "", rhino3dm.Point3d(0, 0, 0), geometry, []) >= 0
    assert model.Write(str(path), 8)
    assert tool.main([str(path), "--require-key", "IfcClass", "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["objects"] == 3 and info["blocks"] == ["Door"]
    assert info["bounding_box"][3] == 5000


def test_block_instance_far_from_origin_is_a_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = build_model(tmp_path / "site.3dm", tagged=True)
    model = rhino3dm.File3dm.Read(str(path))
    # a small block defined at the origin, placed 20 km away (model in mm)
    geometry = [rhino3dm.Point(rhino3dm.Point3d(0, 0, 0)), rhino3dm.Point(rhino3dm.Point3d(1000, 1000, 0))]
    index = model.InstanceDefinitions.Add("Tree", "", "", "", rhino3dm.Point3d(0, 0, 0), geometry, [])
    attrs = rhino3dm.ObjectAttributes()
    attrs.LayerIndex = 1
    attrs.Name = "T1"
    model.Objects.AddInstanceObject(index, rhino3dm.Transform.Translation(20_000_000, 0, 0), attrs)
    assert model.Write(str(path), 8)
    assert tool.main([str(path), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert "large-coordinates" in {f["rule"] for f in info["findings"]}
    assert info["bounding_box"][3] == pytest.approx(20_001_000)


def test_rejects_bad_input(tmp_path: Path) -> None:
    assert tool.main([str(tmp_path / "missing.3dm")]) == 2
    broken = tmp_path / "broken.3dm"
    broken.write_text("not a rhino file", encoding="utf-8")
    assert tool.main([str(broken)]) == 2


def _single_point_model(path: Path, units, point: tuple[float, float, float] = (0, 0, 0)) -> Path:
    model = rhino3dm.File3dm()
    model.Settings.ModelUnitSystem = units
    layer = rhino3dm.Layer()
    layer.Name = "Walls"
    model.Layers.Add(layer)
    attrs = rhino3dm.ObjectAttributes()
    attrs.LayerIndex = 0
    attrs.Name = "P"
    model.Objects.AddPoint(rhino3dm.Point3d(*point), attrs)
    assert model.Write(str(path), 8)
    return path


@pytest.mark.parametrize("units", ["Decimeters", "Microns", "Yards", "Miles"])
def test_other_real_units_are_not_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], units: str
) -> None:
    """Regression: only six units were accepted, so Decimeters or Yards were flagged."""
    path = _single_point_model(tmp_path / "m.3dm", getattr(rhino3dm.UnitSystem, units))
    assert tool.main([str(path), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["units"] == units


def test_missing_units_is_a_finding(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = _single_point_model(tmp_path / "m.3dm", getattr(rhino3dm.UnitSystem, "None"))
    assert tool.main([str(path), "--format", "json"]) == 1
    assert "units" in {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}


def test_far_from_origin_in_z_is_a_finding(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Regression: the large-coordinates check ignored Z."""
    path = _single_point_model(tmp_path / "m.3dm", rhino3dm.UnitSystem.Meters, (0, 0, 20_000))
    assert tool.main([str(path), "--format", "json"]) == 1
    assert "large-coordinates" in {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}


# ---------------------------------------------------------------- design/area-calculation

area = load_script("plugins/design/skills/area-calculation/scripts/area_check.py")


def build_space_model(
    path: Path,
    spaces: list[dict],
    schema: str = "IFC4",
    qto_name: str = "Qto_SpaceBaseQuantities",
    elevations: dict[str, float] | None = None,
) -> Path:
    """Millimetre lengths with square-metre areas: a wrong (length scale squared) unit
    conversion would be off by a factor of a million."""
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.file(schema=schema)
    new = ifcopenshell.guid.new
    mm = model.createIfcSIUnit(None, "LENGTHUNIT", "MILLI", "METRE")
    m2 = model.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
    project = model.createIfcProject(new(), Name="P", UnitsInContext=model.createIfcUnitAssignment([mm, m2]))
    storeys: dict[str, object] = {}
    by_name: dict[str, object] = {}
    for spec in spaces:
        storey_name = spec.get("storey")
        space = model.createIfcSpace(new(), Name=spec["name"], ObjectType=spec.get("type"))
        if spec.get("predefined"):
            space.PredefinedType = spec["predefined"]
        by_name[spec["name"]] = space
        if spec.get("parent"):
            model.createIfcRelAggregates(
                new(), RelatingObject=by_name[spec["parent"]], RelatedObjects=[space]
            )
        elif storey_name:
            if storey_name not in storeys:
                storeys[storey_name] = model.createIfcBuildingStorey(
                    new(), Name=storey_name, Elevation=(elevations or {}).get(storey_name)
                )
                model.createIfcRelAggregates(
                    new(), RelatingObject=project, RelatedObjects=[storeys[storey_name]]
                )
            model.createIfcRelAggregates(new(), RelatingObject=storeys[storey_name], RelatedObjects=[space])
        unit = None
        if spec.get("sqft"):  # quantity carries its own unit: square foot, not the project's m2
            sqm = model.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
            factor = model.createIfcMeasureWithUnit(model.createIfcAreaMeasure(0.09290304), sqm)
            dims = model.createIfcDimensionalExponents(2, 0, 0, 0, 0, 0, 0)
            unit = model.createIfcConversionBasedUnit(dims, "AREAUNIT", "square foot", factor)
        quantities = [
            model.createIfcQuantityArea(name, None, unit, value)
            for name, value in (("NetFloorArea", spec.get("net")), ("GrossFloorArea", spec.get("gross")))
            if value is not None
        ]
        if quantities:
            qto = model.createIfcElementQuantity(new(), Name=qto_name, Quantities=quantities)
            model.createIfcRelDefinesByProperties(
                new(), RelatedObjects=[space], RelatingPropertyDefinition=qto
            )
    model.write(str(path))
    return path


def test_area_totals_per_storey_in_square_metres(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_space_model(
        tmp_path / "spaces.ifc",
        [
            {"name": "101", "storey": "L1", "type": "Office", "net": 20.0, "gross": 22.0},
            {"name": "102", "storey": "L1", "type": "Office", "net": 30.0, "gross": 33.0},
            {"name": "201", "storey": "L2", "type": "Core", "net": 10.5, "gross": 12.0},
        ],
    )
    assert area.main([str(path), "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["total_m2"] == pytest.approx(60.5)
    assert {r["storey"]: r["area_m2"] for r in info["groups"]} == {"L1": 50.0, "L2": 10.5}
    assert (
        area.main([str(path), "--quantity", "GrossFloorArea", "--group-by", "type", "--format", "json"]) == 0
    )
    info = json.loads(capsys.readouterr().out)
    assert {r["type"]: r["area_m2"] for r in info["groups"]} == {"Office": 55.0, "Core": 12.0}


def test_area_findings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_space_model(
        tmp_path / "bad.ifc",
        [
            {"name": "101", "storey": "L1", "net": 25.0, "gross": 20.0},  # net > gross
            {"name": "102", "storey": "L1"},  # no quantities
            {"name": "X", "net": 5.0},  # no storey
        ],
    )
    assert area.main([str(path), "--expect-total", "100", "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules == {"net-exceeds-gross", "missing-quantity", "no-storey", "total-mismatch"}


def test_area_no_spaces_is_a_finding_and_bad_input_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = build_space_model(tmp_path / "empty.ifc", [])
    assert area.main([str(empty)]) == 1
    assert "no-spaces" in capsys.readouterr().err
    assert area.main([str(tmp_path / "missing.ifc")]) == 2
    broken = tmp_path / "broken.ifc"
    broken.write_text("not an ifc", encoding="utf-8")
    assert area.main([str(broken)]) == 2
    assert area.main([str(empty), "--type-from", "pset:NoDot"]) == 2


def test_area_ifc2x3_base_quantities(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_space_model(
        tmp_path / "x3.ifc",
        [{"name": "1", "storey": "L1", "net": 7.0}],
        schema="IFC2X3",
        qto_name="BaseQuantities",
    )
    assert area.main([str(path), "--format", "csv"]) == 0
    assert "L1,1,7.0" in capsys.readouterr().out


def test_area_nested_sub_space_is_counted_once(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_space_model(
        tmp_path / "nested.ifc",
        [
            {"name": "101", "storey": "L1", "net": 20.0},
            {"name": "102", "storey": "L1", "net": 20.0},
            {"name": "103", "storey": "L1", "net": 20.0},
            {"name": "103a", "parent": "103", "net": 5.0},  # sub-space inside 103
        ],
    )
    assert area.main([str(path), "--format", "json"]) == 0
    captured = capsys.readouterr()
    info = json.loads(captured.out)
    assert info["total_m2"] == pytest.approx(60.0)
    assert info["nested"] == ["103a"]
    assert {r["storey"]: r["area_m2"] for r in info["groups"]} == {"L1": 60.0}
    assert "nested sub-space" in captured.err


def test_area_gfa_and_room_spaces_are_not_mixed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_space_model(
        tmp_path / "mixed.ifc",
        [
            {"name": "GFA-L1", "storey": "L1", "predefined": "GFA", "gross": 70.0},
            {"name": "101", "storey": "L1", "predefined": "SPACE", "net": 30.0, "gross": 32.0},
            {"name": "102", "storey": "L1", "predefined": "INTERNAL", "net": 25.0, "gross": 27.0},
        ],
    )
    assert area.main([str(path), "--quantity", "GrossFloorArea", "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert info["total_m2"] == pytest.approx(59.0)
    assert {f["rule"] for f in info["findings"]} == {"mixed-space-types"}
    args = [str(path), "--quantity", "GrossFloorArea", "--predefined-type", "GFA", "--format", "json"]
    assert area.main(args) == 0
    assert json.loads(capsys.readouterr().out)["total_m2"] == pytest.approx(70.0)
    assert area.main([*args[:3], "--predefined-type", "PARKING", "--format", "json"]) == 1
    assert "no-matching-spaces" in {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}


def test_area_quantity_own_unit_wins_over_project_unit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Regression: IfcQuantityArea.Unit was ignored and the project AREAUNIT applied instead."""
    path = build_space_model(
        tmp_path / "sqft.ifc",
        [
            {"name": "101", "storey": "L1", "net": 100.0, "sqft": True},  # 100 ft2 = 9.290304 m2
            {"name": "102", "storey": "L1", "net": 10.0},
        ],
    )
    assert area.main([str(path), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["total_m2"] == pytest.approx(19.290, abs=1e-3)


def test_area_storeys_sorted_by_elevation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_space_model(
        tmp_path / "order.ifc",
        [
            {"name": "1", "storey": "Level 10", "net": 1.0},
            {"name": "2", "storey": "Level 2", "net": 1.0},
            {"name": "3", "storey": "Basement", "net": 1.0},
        ],
        elevations={"Basement": -3000.0, "Level 2": 3000.0, "Level 10": 27000.0},
    )
    assert area.main([str(path), "--format", "json"]) == 0
    rows = json.loads(capsys.readouterr().out)["groups"]
    assert [r["storey"] for r in rows] == ["Basement", "Level 2", "Level 10"]


def test_area_issues_format_has_stable_keys(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_space_model(
        tmp_path / "issues.ifc",
        [{"name": "101", "storey": "L1", "net": 25.0, "gross": 20.0}, {"name": "102", "storey": "L1"}],
    )
    assert area.main([str(path), "--format", "issues"]) == 1
    first = json.loads(capsys.readouterr().out)
    assert first["schema"] == "bim-skills/issues@1"
    assert first["source"] == "design/area-calculation"
    rules = {i["data"]["rule"] for i in first["issues"]}
    assert rules == {"net-exceeds-gross", "missing-quantity"}
    assert all(i["elements"] and i["elements"][0]["ifc_class"] == "IfcSpace" for i in first["issues"])
    assert area.main([str(path), "--format", "issues"]) == 1
    second = json.loads(capsys.readouterr().out)
    assert [i["data"]["key"] for i in first["issues"]] == [i["data"]["key"] for i in second["issues"]]


def test_area_from_geometry_measures_the_sample_model(
    sample_ifc: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The sample model's space has a 9.6 x 5.6 m box and no quantities."""
    assert area.main([str(sample_ifc), "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["total_m2"] == 0
    assert area.main([str(sample_ifc), "--from-geometry", "--format", "json"]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["total_m2"] == pytest.approx(53.76, abs=0.01)
    assert info["sources"] == {"quantity": 0, "geometry": 1}


def test_area_compare_with_previous_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = build_space_model(tmp_path / "a.ifc", [{"name": "1", "storey": "L1", "net": 100.0}])
    after = build_space_model(tmp_path / "b.ifc", [{"name": "1", "storey": "L1", "net": 104.0}])
    assert area.main([str(before), "--format", "json"]) == 0
    previous = tmp_path / "previous.json"
    previous.write_text(capsys.readouterr().out, encoding="utf-8")
    assert area.main([str(before), "--compare", str(previous), "--format", "json"]) == 0
    capsys.readouterr()
    assert area.main([str(after), "--compare", str(previous), "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    assert {f["rule"] for f in info["findings"]} == {"changed-since-previous"}
    assert info["changes"][0]["diff_m2"] == pytest.approx(4.0)
    # 4 m2 on 100 m2 is inside 5 m2 absolute + 0.5 %
    args = [str(after), "--compare", str(previous), "--compare-abs", "5", "--format", "json"]
    assert area.main(args) == 0
    capsys.readouterr()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert area.main([str(after), "--compare", str(bad)]) == 2


def test_area_help_lists_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        area.main(["--help"])
    out = capsys.readouterr().out
    assert "Exit codes" in out and "--from-geometry" in out


def test_area_logic_errors_are_not_reported_as_unreadable_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: a bare except turned every bug into 'cannot read' and exit 2."""
    path = build_space_model(tmp_path / "ok.ifc", [{"name": "1", "storey": "L1", "net": 1.0}])

    def boom(*_args, **_kwargs):
        raise ZeroDivisionError("bug")

    monkeypatch.setattr(area, "_quantities", boom)
    with pytest.raises(ZeroDivisionError):
        area.main([str(path)])
