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


def test_rejects_bad_input(tmp_path: Path) -> None:
    assert tool.main([str(tmp_path / "missing.3dm")]) == 2
    broken = tmp_path / "broken.3dm"
    broken.write_text("not a rhino file", encoding="utf-8")
    assert tool.main([str(broken)]) == 2
