"""Edge cases for the programming plugin's scripts (v0.10.1 review): collisions, comments, skipped input."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import load_script

SKILLS = "plugins/programming/skills"
acc = load_script(f"{SKILLS}/autocad-api/scripts/acc_batch.py")
aps = load_script(f"{SKILLS}/aps-api/scripts/aps.py")
compat = load_script(f"{SKILLS}/revit-api/scripts/revit_compat_scan.py")
dyn = load_script(f"{SKILLS}/dynamo/scripts/dyn_inspect.py")
lint = load_script(f"{SKILLS}/pyrevit/scripts/pyrevit_ext_lint.py")
manifest = load_script(f"{SKILLS}/revit-api/scripts/addin_manifest_check.py")


def _out(capsys: pytest.CaptureFixture[str]):
    return json.loads(capsys.readouterr().out)


# ---------------------------------------------------------------- acc_batch


def _batch(tmp_path: Path, *inputs: Path, runner=None, extra: tuple[str, ...] = ()) -> int:
    script = tmp_path / "run.scr"
    script.write_text("_.AUDIT _Y\n", encoding="utf-8")
    argv = [*map(str, inputs), "--script", str(script), "--out", str(tmp_path / "out"), "--no-save-check"]
    return acc.main([*argv, *extra], runner=runner or (lambda cmd, timeout: (0, b"Command:\n")))


def _drawing(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(str(path).encode())
    return path


def test_acc_batch_refuses_drawings_that_would_overwrite_each_other(tmp_path: Path, capsys) -> None:
    a, b = _drawing(tmp_path / "a" / "p.dwg"), _drawing(tmp_path / "b" / "P.DWG")
    calls = []
    assert _batch(tmp_path, a, b, runner=lambda c, t: calls.append(c) or (0, b"")) == 2
    err = capsys.readouterr().err
    assert str(a) in err and str(b) in err
    assert not calls and not (tmp_path / "out").exists()  # nothing ran, nothing written


def test_acc_batch_same_drawing_given_twice_runs_once(tmp_path: Path, capsys) -> None:
    a = _drawing(tmp_path / "a" / "p.dwg")
    assert _batch(tmp_path, a.parent, a, extra=("--format", "json")) == 0
    assert [r["file"] for r in _out(capsys)] == ["p.dwg"]


def test_acc_batch_missing_or_wrong_input_is_not_skipped(tmp_path: Path, capsys) -> None:
    a = _drawing(tmp_path / "a" / "p.dwg")
    assert _batch(tmp_path, a, tmp_path / "gone.dwg") == 2
    assert "gone.dwg" in capsys.readouterr().err
    assert _batch(tmp_path, a, _drawing(tmp_path / "notes.txt")) == 2
    assert "notes.txt" in capsys.readouterr().err
    (tmp_path / "empty").mkdir()
    assert _batch(tmp_path, a, tmp_path / "empty") == 0
    assert "empty" in capsys.readouterr().err


# ---------------------------------------------------------------- revit_compat_scan


def _scan(capsys, path: Path, *extra: str) -> list[dict]:
    compat.main([str(path), "--format", "json", *extra])
    return _out(capsys)


def test_compat_scan_2023_removals(tmp_path: Path, capsys) -> None:
    src = tmp_path / "A.cs"
    src.write_text(
        "var m = wall.GetAnalyticalModel();\n"
        "var f = doc.Create.NewFloor(profile, false);\n"
        "var s = doc.Create.NewSlab(profile, level, line, 0, true);\n"
        "var d = doc.Create.NewFoundationSlab(profile, type, level, true, n);\n"
        "var edge = doc.Create.NewSlabEdge(type, reference);\n"  # still in 2027
        "var stick = e as AnalyticalModelStick;\n"
        "var n = iterator.GetAnalyticalModelData();\n",  # MEPNetworkIterator, still in 2027
        encoding="utf-8",
    )
    hits = {h["line"]: h for h in _scan(capsys, src, "--from", "2021")}
    assert sorted(hits) == [1, 2, 3, 4, 6]
    assert {h["severity"] for h in hits.values()} == {"major"} and {h["year"] for h in hits.values()} == {
        2023
    }
    assert "Floor.Create" in hits[2]["fix"]
    assert _scan(capsys, src, "--from", "2021", "--to", "2022") == []


def test_compat_scan_cloud_region_deprecated_from_2026(tmp_path: Path, capsys) -> None:
    src = tmp_path / "A.cs"
    src.write_text("var r = ModelPathUtils.CloudRegionUS;\n", encoding="utf-8")
    assert [h["severity"] for h in _scan(capsys, src, "--to", "2026")] == ["minor"]
    assert _scan(capsys, src, "--to", "2025") == []


def test_compat_scan_ignores_python_comments_and_docstrings(tmp_path: Path, capsys) -> None:
    src = tmp_path / "a.py"
    src.write_text(
        '"""Uses eid.IntegerValue\nand DisplayUnitType."""\n'
        "x = 1  # eid.IntegerValue\n"
        "def f():\n"
        "    r'''eid.IntegerValue'''\n"
        "    tag = '# not a comment', eid.IntegerValue\n"
        "    sql = '''\n"
        "    ParameterType\n"
        "    '''\n"
        "    return g(\n"
        "        '''ParameterType''')\n",
        encoding="utf-8",
    )
    assert sorted(h["line"] for h in _scan(capsys, src)) == [6, 8, 11]


def test_compat_scan_ignores_csharp_block_comments(tmp_path: Path, capsys) -> None:
    src = tmp_path / "a.cs"
    src.write_text(
        "int a = 1; /* e.Id.IntegerValue */ int b = e.Id.IntegerValue;\n"
        "/* x */ int c = 0; /* e.Id.IntegerValue\n"
        " e.Id.IntegerValue */ int d = e.Id.IntegerValue;\n"
        'var glob = "/*"; var e1 = e.Id.IntegerValue;\n'
        'var v = @"C:\\"; var e2 = e.Id.IntegerValue; // e.Id.IntegerValue\n'
        "var q = '\"'; var e3 = 0; // e.Id.IntegerValue\n",
        encoding="utf-8",
    )
    assert [h["line"] for h in _scan(capsys, src)] == [1, 3, 4, 5]


def test_compat_scan_repeated_line_keeps_distinct_keys(tmp_path: Path, capsys) -> None:
    src = tmp_path / "a.cs"
    src.write_text("F(e.Id.IntegerValue);\nF(e.Id.IntegerValue);\n", encoding="utf-8")
    compat.main([str(src), "--format", "issues"])
    keys = [i["data"]["key"] for i in _out(capsys)["issues"]]
    assert len(set(keys)) == 2


# ---------------------------------------------------------------- addin_manifest_check

ADDIN = """<RevitAddIns><AddIn Type="Application"><Name>M</Name><Assembly>M.dll</Assembly>
<AddInId>3c2b6f9e-1d1a-4c47-9b1e-6a1f0f1b2c3d</AddInId><FullClassName>M.App</FullClassName>
</AddIn></RevitAddIns>"""


def test_manifest_same_file_per_year_keeps_distinct_keys(tmp_path: Path, capsys) -> None:
    for year in ("2025", "2026"):
        folder = tmp_path / "Addins" / year
        folder.mkdir(parents=True)
        (folder / "M.addin").write_text(ADDIN, encoding="utf-8")
    assert manifest.main([str(tmp_path), "--no-assembly-check", "--format", "issues"]) == 1
    keys = [i["data"]["key"] for i in _out(capsys)["issues"]]
    assert len(keys) == len(set(keys)) == 2


def test_manifest_says_which_files_had_no_year(tmp_path: Path, capsys) -> None:
    folder = tmp_path / "Addins" / "2026"
    folder.mkdir(parents=True)
    (folder / "M.addin").write_text(ADDIN, encoding="utf-8")
    (tmp_path / "Loose.addin").write_text(ADDIN, encoding="utf-8")
    manifest.main([str(tmp_path), "--no-assembly-check"])
    assert "Loose.addin" in capsys.readouterr().err


def test_manifest_undecodable_file_exits_2(tmp_path: Path, capsys) -> None:
    (tmp_path / "M.addin").write_bytes(b"\x81\x8d\xff<RevitAddIns/>")
    assert manifest.main([str(tmp_path)]) == 2
    assert "error:" in capsys.readouterr().err


# ---------------------------------------------------------------- dyn_inspect

PY = "PythonNodeModels.PythonNode, PythonNodeModels"


def _graph(path: Path, *nodes: dict, version: str = "3.6.0.1") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    graph = {"Nodes": list(nodes), "View": {"Dynamo": {"Version": version}, "NodeViews": []}}
    path.write_text(json.dumps(graph), encoding="utf-8")
    return path


def _findings(capsys, path: Path, target: int) -> tuple[int, dict[str, dict]]:
    code = dyn.main([str(path), "--target", str(target), "--format", "json"])
    return code, {f["node_id"]: f for f in _out(capsys)[0]["findings"] if f["rule"] == "python-engine"}


def test_dyn_cpython3_is_migrated_in_2027(tmp_path: Path, capsys) -> None:
    path = _graph(
        tmp_path / "g.dyn",
        {"ConcreteType": PY, "Id": "c", "Engine": "CPython3", "Code": "OUT = 1"},
        {"ConcreteType": PY, "Id": "i", "Engine": "IronPython2", "Code": "OUT = 1"},
    )
    code, found = _findings(capsys, path, 2027)
    assert code == 1
    assert found["c"]["severity"] == "major" and "PythonNet3" in found["c"]["message"]
    assert "OUT" in found["c"]["message"]
    assert found["i"]["severity"] == "major" and "CPython3" not in found["i"]["message"]
    code, found = _findings(capsys, path, 2026)
    assert code == 0 and "c" not in found
    _, found = _findings(capsys, path, 2024)  # Dynamo 2.x has no PythonNet3
    assert "CPython3" in found["i"]["message"] and "PythonNet3" not in found["i"]["message"]


def test_dyn_ignores_comments_and_reports_unreadable_code(tmp_path: Path, capsys) -> None:
    path = _graph(
        tmp_path / "g.dyn",
        {
            "ConcreteType": PY,
            "Id": "a",
            "Engine": "PythonNet3",
            "Code": '"""was eid.IntegerValue, C:\\temp"""\nx = 1  # eid.IntegerValue\nOUT = x',
        },
        {
            "ConcreteType": "PythonNodeModels.PythonStringNode, PythonNodeModels",
            "Id": "s",
            "Engine": "PythonNet3",
        },
        version="4.0.2.1",
    )
    assert dyn.main([str(path), "--format", "json"]) == 0
    found = [(f["rule"], f["node_id"]) for f in _out(capsys)[0]["findings"] if f["node_id"]]
    assert found == [("code-not-checked", "s")]


def test_dyn_graphs_with_the_same_name_keep_distinct_keys(tmp_path: Path, capsys) -> None:
    node = {"ConcreteType": PY, "Id": "a", "Engine": "IronPython2", "Code": "x = 1"}
    _graph(tmp_path / "arch" / "g.dyn", node)
    _graph(tmp_path / "mep" / "g.dyn", node)
    dyn.main([str(tmp_path), "--format", "issues"])
    keys = [i["data"]["key"] for i in _out(capsys)["issues"]]
    assert len(keys) == len(set(keys))


def test_dyn_malformed_graph_exits_2(tmp_path: Path, capsys) -> None:
    path = tmp_path / "g.dyn"
    path.write_text('{"Nodes": ["x"], "View": []}', encoding="utf-8")
    assert dyn.main([str(path)]) == 2
    assert "error:" in capsys.readouterr().err


# ---------------------------------------------------------------- pyrevit_ext_lint


def _extension(tmp_path: Path, layout: str) -> Path:
    ext = tmp_path / "X.extension"
    for name in ("A", "B"):
        button = ext / "T.tab" / "P.panel" / f"{name}.pushbutton"
        button.mkdir(parents=True)
        (button / "script.py").write_text("print(1)\n", encoding="utf-8")
        (button / "icon.png").write_bytes(b"x")
    (ext / "T.tab" / "P.panel" / "bundle.yaml").write_text(layout, encoding="utf-8")
    return ext


def _lint(capsys, ext: Path) -> list[tuple[str, str]]:
    lint.main([str(ext), "--format", "json"])
    return [(f["rule"], f["path"]) for f in _out(capsys)]


def test_pyrevit_layout_directives_are_not_names(tmp_path: Path, capsys) -> None:
    ext = _extension(tmp_path, 'layout:\n  - "A[title:Alpha]"\n  - "B[after:Other Panel]"\n')
    assert _lint(capsys, ext) == []
    (ext / "T.tab" / "P.panel" / "bundle.yaml").write_text(
        'layout:\n  - "Gone[title:Alpha]"\n  - B\n', encoding="utf-8"
    )
    assert {r for r, _ in _lint(capsys, ext)} == {"not-in-layout", "layout-unknown"}


def test_pyrevit_layout_that_is_not_a_list_is_reported(tmp_path: Path, capsys) -> None:
    assert _lint(capsys, _extension(tmp_path, "layout: A\n")) == [
        ("bundle-yaml", "T.tab/P.panel/bundle.yaml")
    ]


def test_pyrevit_scans_shared_modules(tmp_path: Path, capsys) -> None:
    ext = _extension(tmp_path, "layout: [A, B]\n")
    (ext / "lib").mkdir()
    (ext / "lib" / "u.py").write_text("x = e.Id.IntegerValue\n", encoding="utf-8")
    (ext / "startup.py").write_text("y = 1  # e.Id.IntegerValue\n", encoding="utf-8")
    (ext / "T.tab" / "P.panel" / "A.pushbutton" / "helper.py").write_text(
        '"""e.Id.IntegerValue"""\nz = e.Id.IntegerValue\n', encoding="utf-8"
    )
    assert sorted(_lint(capsys, ext)) == [
        ("integer-value", "T.tab/P.panel/A.pushbutton/helper.py"),
        ("integer-value", "lib/u.py"),
    ]


# ---------------------------------------------------------------- aps (no network)


@pytest.fixture()
def no_network(monkeypatch: pytest.MonkeyPatch):
    def fail(*args, **kwargs):
        raise AssertionError("network call")

    monkeypatch.setattr(aps, "_send", fail)


def test_aps_bad_urn_and_vars_exit_2(no_network, tmp_path: Path, capsys) -> None:
    assert aps.main(["urn", "a", "--decode"], client=aps.Client(token="t")) == 2
    bad = tmp_path / "v.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    assert aps.main(["graphql", "{x}", "--vars-json", str(bad)], client=aps.Client(token="t")) == 2
    assert capsys.readouterr().err.count("error:") == 2


def test_aps_failed_manifest_without_derivatives_exits_1(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(aps, "_send", lambda request, timeout=120: (200, {}, b'{"status": "failed"}'))
    assert aps.main(["manifest", "dXJu", "--wait"], client=aps.Client(token="t")) == 1
