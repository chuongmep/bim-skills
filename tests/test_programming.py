"""Tests for the programming plugin's helper scripts (synthetic inputs only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import load_script

compat = load_script("plugins/programming/skills/revit-api/scripts/revit_compat_scan.py")
manifest = load_script("plugins/programming/skills/revit-api/scripts/addin_manifest_check.py")


# ---------------------------------------------------------------- revit_compat_scan

CS = """using Autodesk.Revit.DB;
public class C {
    void A(Element e) {
        int id = e.Id.IntegerValue;                  // removed in 2026
        var g = BuiltInParameterGroup.PG_DATA;       // removed in 2025
        // e.Id.IntegerValue in a comment is ignored
#if REVIT2024_OR_GREATER
        long ok = e.Id.Value;
#else
        int old = e.Id.IntegerValue;                 // guarded: skipped
#endif
        var r = ModelPathUtils.CloudRegionUS;        // deprecated in 2027
        string url = "http://example.org/DisplayUnitType"; // the URL is code, the comment is not
    }
}
"""


def test_compat_scan_finds_removed_apis_and_skips_guards(tmp_path: Path, capsys) -> None:
    (tmp_path / "C.cs").write_text(CS, encoding="utf-8")
    assert compat.main([str(tmp_path), "--from", "2024", "--to", "2027", "--format", "json"]) == 1
    hits = json.loads(capsys.readouterr().out)
    by_rule = {(h["rule"], h["line"]) for h in hits}
    assert ("element-id-integer-value", 4) in by_rule
    assert ("built-in-parameter-group", 5) in by_rule
    assert ("cloud-region-constant", 12) in by_rule
    assert not [h for h in hits if h["line"] in (6, 8, 10)]  # comment and #if branches
    sev = {h["rule"]: h["severity"] for h in hits}
    assert sev["element-id-integer-value"] == "major"  # removed after --from
    assert sev["cloud-region-constant"] == "minor"  # deprecated only
    assert ("display-unit-type", 13) in by_rule  # inside a string literal: still reported (regex scan)


def test_compat_scan_to_year_filters_and_from_sets_critical(tmp_path: Path, capsys) -> None:
    (tmp_path / "C.cs").write_text(CS, encoding="utf-8")
    assert compat.main([str(tmp_path), "--from", "2026", "--to", "2025", "--format", "json"]) == 2
    capsys.readouterr()
    compat.main([str(tmp_path), "--from", "2023", "--to", "2025", "--format", "json"])
    hits = json.loads(capsys.readouterr().out)
    assert {h["rule"] for h in hits} >= {"built-in-parameter-group"}
    assert "element-id-integer-value" not in {h["rule"] for h in hits}
    compat.main([str(tmp_path), "--from", "2026", "--to", "2027", "--format", "json"])
    sev = {h["rule"]: h["severity"] for h in json.loads(capsys.readouterr().out)}
    assert sev["element-id-integer-value"] == "critical"


def test_compat_scan_python_getattr_fallback_is_not_a_hit(tmp_path: Path, capsys) -> None:
    py = tmp_path / "script.py"
    py.write_bytes(
        "﻿value = getattr(eid, 'Value', None)\n"
        "if value is None:\n"
        "    value = eid.IntegerValue\n"
        "other = el.Id.IntegerValue\n".encode()
    )
    assert compat.main([str(py), "--format", "issues"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema"] == "bim-skills/issues@1"
    assert [i["data"]["line"] for i in doc["issues"]] == [4]
    assert len(doc["issues"][0]["data"]["key"]) == 12


def test_compat_scan_utf16_and_clean_and_bad_input(tmp_path: Path, capsys) -> None:
    (tmp_path / "Ok.cs").write_bytes("long v = e.Id.Value; // Wände\n".encode("utf-16"))
    assert compat.main([str(tmp_path)]) == 0
    assert compat.main([str(tmp_path / "missing")]) == 2
    empty = tmp_path / "empty"
    empty.mkdir()
    assert compat.main([str(empty)]) == 2
    assert "no .cs or .py" in capsys.readouterr().err


# ---------------------------------------------------------------- addin_manifest_check

GOOD = """<?xml version="1.0" encoding="utf-8"?>
<RevitAddIns>
  <AddIn Type="Application">
    <Name>MyAddin</Name>
    <Assembly>MyAddin\\MyAddin.dll</Assembly>
    <AddInId>3c2b6f9e-1d1a-4c47-9b1e-6a1f0f1b2c3d</AddInId>
    <FullClassName>MyAddin.Application</FullClassName>
    <VendorId>ACME</VendorId>
  </AddIn>
</RevitAddIns>
"""


def _addin_folder(root: Path, year: int) -> Path:
    folder = root / "Addins" / str(year)
    (folder / "MyAddin").mkdir(parents=True)
    (folder / "MyAddin" / "MyAddin.dll").write_bytes(b"MZ")
    return folder


def test_manifest_good_passes(tmp_path: Path, capsys) -> None:
    folder = _addin_folder(tmp_path, 2026)
    (folder / "MyAddin.addin").write_text(GOOD, encoding="utf-8")
    assert manifest.main([str(folder)]) == 0
    assert "0 finding" in capsys.readouterr().out


def test_manifest_finds_bad_guid_missing_parts_and_duplicates(tmp_path: Path, capsys) -> None:
    folder = _addin_folder(tmp_path, 2026)
    (folder / "A.addin").write_text(GOOD, encoding="utf-8")
    (folder / "B.addin").write_text(GOOD.replace("MyAddin.Application", "Other.App"), encoding="utf-8")
    bad = (
        GOOD.replace("3c2b6f9e-1d1a-4c47-9b1e-6a1f0f1b2c3d", "not-a-guid")
        .replace("<VendorId>ACME</VendorId>", "")
        .replace("MyAddin\\MyAddin.dll", "Missing.dll")
    )
    (folder / "C.addin").write_text(bad, encoding="utf-8")
    (folder / "D.addin").write_text("<RevitAddIns><AddIn", encoding="utf-8")
    assert manifest.main([str(folder), "--format", "json"]) == 1
    rules = {(Path(f["file"]).name, f["rule"]) for f in json.loads(capsys.readouterr().out)}
    assert ("B.addin", "duplicate-id") in rules
    assert {
        ("C.addin", "addin-id"),
        ("C.addin", "vendor"),
        ("C.addin", "assembly"),
        ("D.addin", "xml"),
    } <= rules


def test_manifest_programdata_for_2027_is_critical(tmp_path: Path, capsys) -> None:
    folder = tmp_path / "ProgramData" / "Autodesk" / "Revit" / "Addins" / "2027"
    folder.mkdir(parents=True)
    (folder / "MyAddin.addin").write_text(GOOD, encoding="utf-8")
    assert manifest.main([str(folder), "--no-assembly-check", "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert [i["data"]["rule"] for i in issues] == ["folder"]
    assert issues[0]["severity"] == "critical" and "Program Files" in issues[0]["description"]


def test_manifest_bad_input(tmp_path: Path, capsys) -> None:
    assert manifest.main([str(tmp_path / "nope")]) == 2
    assert manifest.main([str(tmp_path)]) == 2
    assert "no .addin" in capsys.readouterr().err


@pytest.mark.parametrize("year", [2025, 2027])
def test_manifest_year_override(tmp_path: Path, year: int, capsys) -> None:
    (tmp_path / "MyAddin.addin").write_text(GOOD, encoding="utf-8")
    assert manifest.main([str(tmp_path), "--year", str(year), "--no-assembly-check"]) == 0


# ---------------------------------------------------------------- acc_batch

acc = load_script("plugins/programming/skills/autocad-api/scripts/acc_batch.py")


def _dwgs(tmp_path: Path, *names: str) -> Path:
    folder = tmp_path / "in"
    folder.mkdir()
    for name in names:
        (folder / name).write_bytes(b"AC1032 fake drawing")
    return folder


def _script(tmp_path: Path, text: str = '_.NETLOAD "x.dll"\nMYCMD\n_.QSAVE\n') -> Path:
    scr = tmp_path / "run.scr"
    scr.write_text(text, encoding="utf-8")
    return scr


def test_acc_batch_reads_utf16_log_and_checks_save(tmp_path: Path, capsys) -> None:
    folder = _dwgs(tmp_path, "good.dwg", "bad.dwg", "unsaved.dwg")
    calls = []

    def fake(cmd: list[str], timeout: float):
        calls.append(cmd)
        dwg = Path(cmd[cmd.index("/i") + 1])
        if dwg.name == "bad.dwg":
            return 0, 'Command: MYCMD\r\nUnknown command "MYCMD".\r\n'.encode("utf-16-le")
        if dwg.name == "good.dwg":
            import os
            import time

            os.utime(dwg, ns=(time.time_ns(), dwg.stat().st_mtime_ns + 10_000_000_000))
        return 0, "Command: _.QSAVE\r\n".encode("utf-16-le")

    out = tmp_path / "out"
    code = acc.main(
        [
            str(folder),
            "--script",
            str(_script(tmp_path)),
            "--out",
            str(out),
            "--product",
            "C3D",
            "--format",
            "json",
        ],
        runner=fake,
    )
    assert code == 1
    status = {r["file"]: r["status"] for r in json.loads(capsys.readouterr().out)}
    assert status == {"bad.dwg": "error", "good.dwg": "ok", "unsaved.dwg": "not-saved"}
    assert all(c[c.index("/product") + 1] == "C3D" for c in calls)
    assert all(Path(c[c.index("/i") + 1]).parent == out for c in calls)  # never the source
    assert "Unknown command" in (out / "logs" / "bad.log").read_text(encoding="utf-8")


def test_acc_batch_timeout_and_no_save_check(tmp_path: Path, capsys) -> None:
    folder = _dwgs(tmp_path, "a.dwg")
    scr = _script(tmp_path, "_.AUDIT _Y\n")
    assert (
        acc.main(
            [str(folder), "--script", str(scr), "--out", str(tmp_path / "o"), "--no-save-check"],
            runner=lambda c, t: (0, b"Command: _.AUDIT\nTotal errors found 0 fixed 0\n"),
        )
        == 0
    )
    capsys.readouterr()
    assert (
        acc.main(
            [str(folder), "--script", str(scr), "--out", str(tmp_path / "o2"), "--no-save-check"],
            runner=lambda c, t: (0, b"Command: _.AUDIT\nError: eLockViolation\n"),
        )
        == 1
    )
    capsys.readouterr()
    assert (
        acc.main(
            [
                str(folder),
                "--script",
                str(scr),
                "--out",
                str(tmp_path / "o3"),
                "--no-save-check",
                "--format",
                "json",
            ],
            runner=lambda c, t: (None, b""),
        )
        == 1
    )
    assert json.loads(capsys.readouterr().out)[0]["status"] == "timeout"


def test_acc_batch_usage_errors(tmp_path: Path, capsys) -> None:
    folder = _dwgs(tmp_path, "a.dwg")
    assert acc.main([str(folder), "--script", str(tmp_path / "none.scr"), "--out", str(tmp_path / "o")]) == 2
    empty = tmp_path / "empty"
    empty.mkdir()
    assert acc.main([str(empty), "--script", str(_script(tmp_path)), "--out", str(tmp_path / "o")]) == 2
    assert (
        acc.main(
            [
                str(folder),
                "--script",
                str(_script(tmp_path)),
                "--out",
                str(tmp_path / "o"),
                "--accoreconsole",
                str(tmp_path / "missing.exe"),
            ]
        )
        == 2
    )
    err = capsys.readouterr().err
    assert "no .dwg" in err and "accoreconsole.exe not found" in err


def test_acc_batch_warns_on_script_without_final_newline(tmp_path: Path, capsys) -> None:
    folder = _dwgs(tmp_path, "a.dwg")
    scr = _script(tmp_path, "_.QSAVE")
    acc.main([str(folder), "--script", str(scr), "--out", str(tmp_path / "o")], runner=lambda c, t: (0, b""))
    assert "newline" in capsys.readouterr().err


# ---------------------------------------------------------------- rhino_inspect (review fixes)

rhino_tool = load_script("plugins/programming/skills/rhino-api/scripts/rhino_inspect.py")


def _rhino_model(path: Path) -> tuple[Path, list[str]]:
    import rhino3dm

    model = rhino3dm.File3dm()
    model.Settings.ModelUnitSystem = rhino3dm.UnitSystem.Millimeters
    walls = rhino3dm.Layer()
    walls.Name = "Walls"
    model.Layers.Add(walls)
    ids = []
    for n, x in enumerate((0, 20_000_000, 30_000_000)):  # one near, two 20 and 30 km away
        attrs = rhino3dm.ObjectAttributes()
        attrs.LayerIndex = 0
        attrs.Name = f"W{n}"
        box = rhino3dm.Brep.CreateFromBox(rhino3dm.BoundingBox(x, 0, 0, x + 5000, 200, 3000))
        ids.append(str(model.Objects.AddBrep(box, attrs)))
    # an open surface on the solids layer
    attrs = rhino3dm.ObjectAttributes()
    attrs.LayerIndex = 0
    attrs.Name = "Skin"
    attrs.SetUserString("IfcClass", "IfcWall")
    plane = rhino3dm.PlaneSurface(
        rhino3dm.Plane.WorldXY, rhino3dm.Interval(0, 1000), rhino3dm.Interval(0, 1000)
    )
    ids.append(str(model.Objects.AddBrep(rhino3dm.Brep.CreateFromSurface(plane), attrs)))
    assert model.Write(str(path), 8)
    return path, ids


def test_rhino_findings_list_every_id_and_si_extents(tmp_path: Path, capsys) -> None:
    path, ids = _rhino_model(tmp_path / "m.3dm")
    assert rhino_tool.main([str(path), "--require-key", "IfcClass", "--format", "json"]) == 1
    info = json.loads(capsys.readouterr().out)
    far = next(f for f in info["findings"] if f["rule"] == "large-coordinates")
    assert sorted(far["ids"]) == sorted(ids[1:3]) and far["count"] == 2
    missing = next(f for f in info["findings"] if f["rule"] == "missing-user-text")
    assert sorted(missing["ids"]) == sorted(ids[:3])
    assert info["bounding_box_m"][3] == pytest.approx(30_005.0)  # metres, model is in mm
    assert info["absolute_tolerance_m"] == pytest.approx(info["absolute_tolerance"] * 0.001)


def test_rhino_geometry_check_and_tolerance(tmp_path: Path, capsys) -> None:
    path, ids = _rhino_model(tmp_path / "m.3dm")
    assert rhino_tool.main([str(path), "--check-geometry", "--solid-layer", "Walls", "--format", "json"]) == 1
    rules = {f["rule"]: f for f in json.loads(capsys.readouterr().out)["findings"]}
    assert rules["open-solid"]["ids"] == [ids[3]]
    assert "invalid-geometry" not in rules
    rhino_tool.main([str(path), "--max-tolerance-mm", "0.0001", "--format", "json"])
    assert "tolerance" in {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    rhino_tool.main([str(path), "--check-geometry", "--solid-layer", "Nope"])
    assert "matches no layer" in capsys.readouterr().err


def test_rhino_issues_output_has_stable_keys(tmp_path: Path, capsys) -> None:
    path, ids = _rhino_model(tmp_path / "m.3dm")
    rhino_tool.main([str(path), "--require-key", "IfcClass", "--format", "issues"])
    first = json.loads(capsys.readouterr().out)
    rhino_tool.main([str(path), "--require-key", "IfcClass", "--format", "issues"])
    second = json.loads(capsys.readouterr().out)
    assert first["schema"] == "bim-skills/issues@1"
    keys = [i["data"]["key"] for i in first["issues"]]
    assert keys == [i["data"]["key"] for i in second["issues"]] and len(set(keys)) == len(keys)
    far = [i for i in first["issues"] if i["data"]["rule"] == "large-coordinates"]
    assert {i["elements"][0]["guid"] for i in far} == set(ids[1:3])
    assert far[0]["location"][0] > 19_000  # centre in metres
    assert {i["category"] for i in first["issues"]} <= {"geometry", "data", "naming", "model-health"}


# ---------------------------------------------------------------- dyn_inspect

dyn = load_script("plugins/programming/skills/dynamo/scripts/dyn_inspect.py")


def _graph(nodes: list[dict], version: str = "3.3.0.6316", **extra) -> dict:
    views = [
        {"Id": n["Id"], "Name": n.pop("_name", "Node"), "IsSetAsInput": n.pop("_input", False)} for n in nodes
    ]
    graph = {
        "Uuid": "g",
        "IsCustomNode": False,
        "Name": "graph",
        "Nodes": nodes,
        "NodeLibraryDependencies": [
            {"Name": "Clockwork", "Version": "2.6.0", "ReferenceType": "Package", "Nodes": []}
        ],
        "Bindings": [],
        "View": {"Dynamo": {"Version": version}, "NodeViews": views},
    }
    graph.update(extra)
    return graph


PY = "PythonNodeModels.PythonNode, PythonNodeModels"


def test_dyn_inspect_flags_engines_integer_value_and_paths(tmp_path: Path, capsys) -> None:
    nodes = [
        {"ConcreteType": PY, "Id": "a", "Engine": "IronPython2", "Code": "x = 1", "_name": "Old python"},
        {
            "ConcreteType": PY,
            "Id": "b",
            "Engine": "CPython3",
            "_name": "Ids",
            "Code": "ids = [e.Id.IntegerValue for e in els]\npath = 'C:\\\\temp\\\\out.xlsx'",
        },
        {
            "ConcreteType": PY,
            "Id": "c",
            "Engine": "PythonNet3",
            "_name": "Safe",
            "Code": "v = getattr(eid, 'Value', None)\nif v is None:\n    v = eid.IntegerValue",
        },
        {
            "ConcreteType": "CoreNodeModels.Input.StringInput, CoreNodeModels",
            "Id": "d",
            "InputValue": "\\\\\\\\server\\\\share\\\\doors.csv",
            "_name": "File",
            "_input": True,
        },
    ]
    path = tmp_path / "doors.dyn"
    path.write_text(json.dumps(_graph(nodes)), encoding="utf-8")
    assert dyn.main([str(path), "--target", "2027", "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)[0]
    assert [n["engine"] for n in report["python_nodes"]] == ["IronPython2", "CPython3", "PythonNet3"]
    found = {(f["rule"], f["node_id"], f["severity"]) for f in report["findings"]}
    assert ("python-engine", "a", "major") in found
    assert ("python-engine", "b", "major") in found  # Dynamo 4 moves it to PythonNet3
    assert ("integer-value", "b", "major") in found
    assert not [f for f in report["findings"] if f["node_id"] == "c"]  # guarded and PythonNet3
    assert ("hard-coded-path", "b", "minor") in found and ("hard-coded-path", "d", "minor") in found
    assert ("package", "", "minor") in found  # saved in 3.x, target Dynamo 4
    assert report["inputs"] == ["File"]


def test_dyn_inspect_ready_graph_exits_0_and_issues_keys(tmp_path: Path, capsys) -> None:
    nodes = [{"ConcreteType": PY, "Id": "a", "Engine": "PythonNet3", "Code": "OUT = IN[0]", "_input": True}]
    path = tmp_path / "ok.dyn"
    path.write_text(json.dumps(_graph(nodes, version="4.0.2.1")), encoding="utf-8")
    assert dyn.main([str(tmp_path), "--format", "issues"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["schema"] == "bim-skills/issues@1"
    assert all(len(i["data"]["key"]) == 12 for i in doc["issues"])
    assert {i["severity"] for i in doc["issues"]} <= {"info"}


def test_dyn_inspect_older_target_and_legacy_and_bad_input(tmp_path: Path, capsys) -> None:
    nodes = [{"ConcreteType": PY, "Id": "a", "Engine": "PythonNet3", "Code": "x"}]
    path = tmp_path / "new.dyn"
    path.write_text(json.dumps(_graph(nodes, version="4.0.2.1")), encoding="utf-8")
    assert dyn.main([str(path), "--target", "2024", "--format", "json"]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)[0]["findings"]}
    assert {"python-engine", "newer-dynamo"} <= rules
    legacy = tmp_path / "old.dyn"
    legacy.write_text('<Workspace Version="1.3.4.6666"></Workspace>', encoding="utf-8")
    assert dyn.main([str(legacy)]) == 1
    bad = tmp_path / "bad.dyn"
    bad.write_text("{not json", encoding="utf-8")
    assert dyn.main([str(bad)]) == 2
    assert dyn.main([str(tmp_path / "missing.dyn")]) == 2


# ---------------------------------------------------------------- pyrevit_ext_lint

lint = load_script("plugins/programming/skills/pyrevit/scripts/pyrevit_ext_lint.py")


def _extension(tmp_path: Path) -> Path:
    ext = tmp_path / "MyExt.extension"
    panel = ext / "MyTab.tab" / "Tools.panel"
    good = panel / "Renumber.pushbutton"
    good.mkdir(parents=True)
    (good / "script.py").write_text(
        "v = getattr(eid, 'Value', None)\nif v is None:\n    v = eid.IntegerValue\n", encoding="utf-8"
    )
    (good / "icon.png").write_bytes(b"\x89PNG")
    (panel / "bundle.yaml").write_text("layout:\n  - Renumber\n", encoding="utf-8")
    return ext


def test_pyrevit_lint_clean_extension(tmp_path: Path) -> None:
    assert lint.main([str(_extension(tmp_path))]) == 0


def test_pyrevit_lint_findings(tmp_path: Path, capsys) -> None:
    ext = _extension(tmp_path)
    panel = ext / "MyTab.tab" / "Tools.panel"
    bad = panel / "Export.pushbutton"
    bad.mkdir()
    (bad / "script.py").write_text("#! python3\nids = [e.Id.IntegerValue for e in els]\n", encoding="utf-8")
    (bad / "bundle.yaml").write_text("engine:\n  clean: true\n", encoding="utf-8")
    empty = panel / "Empty.pushbutton"
    empty.mkdir()
    (empty / "bundle.yaml").write_text("title: [unclosed\n", encoding="utf-8")
    (panel / "bundle.yaml").write_text("layout:\n  - Renumber\n  - Gone\n  - '>>>>>'\n", encoding="utf-8")
    assert lint.main([str(ext), "--format", "json"]) == 1
    found = {(f["rule"], f["path"].split("/")[-1]) for f in json.loads(capsys.readouterr().out)}
    assert {
        ("integer-value", "script.py"),
        ("engine-conflict", "script.py"),
        ("no-icon", "Export.pushbutton"),
        ("no-script", "Empty.pushbutton"),
        ("bundle-yaml", "bundle.yaml"),
        ("not-in-layout", "Export.pushbutton"),
        ("layout-unknown", "Tools.panel"),
    } <= found
    assert not [f for f in found if f[1] == "Renumber.pushbutton"]


def test_pyrevit_lint_bad_input(tmp_path: Path) -> None:
    assert lint.main([str(tmp_path / "missing")]) == 2
    assert lint.main([str(tmp_path)]) == 2  # no bundles
