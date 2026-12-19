"""Edge cases for the clash and IDS skills: messy input must never read as a clean result."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import PLUGINS, load_script

SKILLS = "plugins/coordination/skills"
MATRIX = PLUGINS / "coordination/skills/clash-matrix/assets/clash-matrix.json"
IDS = PLUGINS / "coordination/skills/ids-validation/assets/sample-requirements.ids"
NW_SAMPLE = PLUGINS / "coordination/skills/navisworks-clash/assets/sample-clash-report.xml"


@pytest.fixture(scope="module")
def clash():
    return load_script(f"{SKILLS}/clash-detection/scripts/ifc_clash.py")


@pytest.fixture(scope="module")
def federation():
    return load_script(f"{SKILLS}/clash-detection/scripts/federation_check.py")


@pytest.fixture(scope="module")
def triage():
    return load_script(f"{SKILLS}/clash-triage/scripts/triage_clashes.py")


@pytest.fixture(scope="module")
def nw():
    return load_script(f"{SKILLS}/navisworks-clash/scripts/navisworks_xml_to_issues.py")


@pytest.fixture(scope="module")
def ids_validate():
    return load_script(f"{SKILLS}/ids-validation/scripts/ids_validate.py")


class Model:
    """A small model in metres: boxes, storeys, grids and property sets."""

    def __init__(self, schema: str = "IFC4"):
        import ifcopenshell
        import ifcopenshell.guid

        self.f = f = ifcopenshell.file(schema=schema)
        self.guid = ifcopenshell.guid.new
        metre = f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
        self.ctx = f.createIfcGeometricRepresentationContext(
            None, "Model", 3, 1e-5, f.createIfcAxis2Placement3D(self.point(0, 0, 0))
        )
        self.project = f.createIfcProject(
            self.guid(),
            Name="P",
            RepresentationContexts=[self.ctx],
            UnitsInContext=f.createIfcUnitAssignment([metre]),
        )

    def point(self, *xyz):
        return self.f.createIfcCartesianPoint([float(v) for v in xyz])

    def place(self, *xyz):
        return self.f.createIfcLocalPlacement(None, self.f.createIfcAxis2Placement3D(self.point(*xyz)))

    def box(self, cls: str, name: str, at, size, guid: str | None = None):
        f = self.f
        profile = f.createIfcRectangleProfileDef(
            "AREA",
            None,
            f.createIfcAxis2Placement2D(self.point(size[0] / 2, size[1] / 2)),
            float(size[0]),
            float(size[1]),
        )
        solid = f.createIfcExtrudedAreaSolid(
            profile,
            f.createIfcAxis2Placement3D(self.point(0, 0, 0)),
            f.createIfcDirection([0.0, 0.0, 1.0]),
            float(size[2]),
        )
        shape = f.createIfcShapeRepresentation(self.ctx, "Body", "SweptSolid", [solid])
        return self.add(cls, name, shape, at, guid)

    def axis_only(self, cls: str, name: str):
        line = self.f.createIfcPolyline([self.point(0, 0, 0), self.point(1, 0, 0)])
        shape = self.f.createIfcShapeRepresentation(self.ctx, "Axis", "Curve3D", [line])
        return self.add(cls, name, shape, (0, 0, 0))

    def add(self, cls, name, shape, at, guid=None):
        return self.f.create_entity(
            cls,
            GlobalId=guid or self.guid(),
            Name=name,
            ObjectPlacement=self.place(*at),
            Representation=self.f.createIfcProductDefinitionShape(None, None, [shape]),
        )

    def storey(self, name: str, z: float):
        return self.f.createIfcBuildingStorey(
            self.guid(), Name=name, ObjectPlacement=self.place(0, 0, z), Elevation=float(z)
        )

    def grid(self, dx: float = 0.0, length: float = 10.0):
        def axis(tag, a, b):
            return self.f.createIfcGridAxis(
                tag, self.f.createIfcPolyline([self.point(*a), self.point(*b)]), True
            )

        self.f.createIfcGrid(
            self.guid(),
            ObjectPlacement=self.place(dx, 0, 0),
            UAxes=[axis("A", (0, 0), (length, 0)), axis("B", (0, 6), (length, 6))],
            VAxes=[axis("1", (0, 0), (0, length)), axis("2", (8, 0), (8, length))],
        )

    def pset(self, owner, name: str, **values):
        kinds = {float: "IfcReal", str: "IfcLabel"}
        props = [
            self.f.createIfcPropertySingleValue(k, None, self.f.create_entity(kinds[type(v)], v), None)
            for k, v in values.items()
        ]
        pset = self.f.createIfcPropertySet(self.guid(), Name=name, HasProperties=props)
        self.f.createIfcRelDefinesByProperties(
            self.guid(), RelatedObjects=[owner], RelatingPropertyDefinition=pset
        )

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f.write(str(path))
        return path


BEAM = ((0, 0, 0), (4, 0.3, 0.5))
DUCT = ((1, -1, 0.1), (0.3, 3, 0.2))  # passes through the beam


def _beam(path: Path, schema: str = "IFC4", guid: str | None = None) -> Path:
    m = Model(schema)
    m.box("IfcBeam", "B1", *BEAM, guid=guid)
    return m.save(path)


def _service(path: Path, cls: str = "IfcDuctSegment", schema: str = "IFC4", guid: str | None = None) -> Path:
    m = Model(schema)
    m.box(cls, "Duct 1", *DUCT, guid=guid)
    return m.save(path)


def _config(path: Path, tests: list[dict], **top) -> Path:
    path.write_text(json.dumps({"tests": tests, **top}), encoding="utf-8")
    return path


def _clashes(clash, argv: list, out: Path) -> tuple[int, list[dict]]:
    code = clash.main([*map(str, argv), "--format", "json", "--output", str(out)])
    return code, json.loads(out.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- federation_check.py
def _levels(path: Path, levels: dict[str, float], dx: float = 0.0, grid: float | None = None) -> Path:
    m = Model()
    for name, z in levels.items():
        m.storey(name, z)
    m.box("IfcColumn", "C", (dx, 0, 0), (0.3, 0.3, 3))
    if grid is not None:
        m.grid(grid, length=10 + grid)  # drawn longer than in the other model
    return m.save(path)


def test_federation_compares_elevations_when_no_storey_name_is_shared(federation, tmp_path, capsys):
    a = _levels(tmp_path / "STR.ifc", {"Level 1": 0.0, "Level 2": 3.5})
    b = _levels(tmp_path / "MEP.ifc", {"L01": 0.5, "L02": 4.0}, dx=20)
    assert federation.main([str(a), str(b), "--format", "json"]) == 1
    doc = json.loads(capsys.readouterr().out)
    assert [f["check"] for f in doc["findings"]] == ["F04"]
    same = _levels(tmp_path / "ELE.ifc", {"L01": 0.0, "L02": 3.5})
    assert federation.main([str(a), str(same)]) == 0
    out = capsys.readouterr().out
    assert "compared by elevation only" in out and "shift under 50 m would not show" in out
    assert "map conversion" not in next(x for x in out.splitlines() if x.startswith("OK"))


def test_federation_without_storeys_is_a_finding(federation, tmp_path, capsys):
    a = _levels(tmp_path / "STR.ifc", {"Level 1": 0.0})
    b = _levels(tmp_path / "MEP.ifc", {})
    assert federation.main([str(a), str(b)]) == 1
    assert "Storeys not compared: MEP.ifc" in capsys.readouterr().out


def test_federation_finds_a_shifted_grid(federation, tmp_path, capsys):
    a = _levels(tmp_path / "STR.ifc", {"L1": 0.0}, grid=0.0)
    b = _levels(tmp_path / "MEP.ifc", {"L1": 0.0}, dx=20, grid=20.0)
    assert federation.main([str(a), str(b), "--format", "json"]) == 1
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["check"] for f in findings] == ["F05"] and "dx +20.000" in findings[0]["title"]
    c = _levels(tmp_path / "ELE.ifc", {"L1": 0.0}, grid=0.0)
    assert federation.main([str(a), str(c), "--format", "issues"]) == 0
    skipped = json.loads(capsys.readouterr().out)["skipped_checks"]
    assert [s["title"] for s in skipped] == ["map conversion"]
    assert federation.main([str(a), str(c)]) == 0
    assert "storeys, grid line up" in capsys.readouterr().out


def _georeferenced(path: Path, eastings, owner: str = "project", pset: str = "ePSet_MapConversion") -> Path:
    m = Model("IFC2X3")
    m.storey("L1", 0.0)
    site = m.f.createIfcSite(m.guid(), Name="Site", ObjectPlacement=m.place(0, 0, 0))
    target = m.project if owner == "project" else site
    m.pset(target, pset, Eastings=eastings, Northings=5.0, OrthogonalHeight=0.0)
    return m.save(path)


def test_federation_reads_ifc2x3_georeferencing(federation, tmp_path, capsys):
    a = _georeferenced(tmp_path / "a.ifc", 1000.0)
    b = _georeferenced(tmp_path / "b.ifc", 2000.0, owner="site", pset="ePset_MapConversion")
    assert federation.main([str(a), str(b), "--format", "json"]) == 1
    assert [f["check"] for f in json.loads(capsys.readouterr().out)["findings"]] == ["F02"]
    same = _georeferenced(tmp_path / "c.ifc", 1000.0, owner="site")
    assert federation.main([str(a), str(same)]) == 0
    capsys.readouterr()
    bad = _georeferenced(tmp_path / "bad.ifc", "1 000,5 m")
    assert federation.main([str(a), str(bad)]) == 2
    assert "Eastings" in capsys.readouterr().err


# --------------------------------------------------------------------------- ifc_clash.py
def test_models_with_the_same_file_name(clash, federation, tmp_path, capsys):
    a, b = _beam(tmp_path / "x/model.ifc"), _service(tmp_path / "y/model.ifc")
    code, found = _clashes(clash, [a, b, "--a", "IfcBeam", "--b", "IfcDuctSegment"], tmp_path / "o.json")
    assert code == 1 and len(found) == 1
    assert {found[0]["a"]["model"], found[0]["b"]["model"]} == {"x/model.ifc", "y/model.ifc"}
    assert clash.main([str(a), str(a)]) == 2
    assert federation.main([str(a), str(a)]) == 2
    assert "given twice" in capsys.readouterr().err


def test_set_without_geometry_does_not_crash_or_pass(clash, tmp_path, capsys):
    m = Model()
    m.box("IfcBeam", "B1", *BEAM)
    m.box("IfcDuctSegment", "D1", *DUCT)
    m.axis_only("IfcPipeSegment", "P1")
    model = m.save(tmp_path / "axis.ifc")
    tests = [
        {"name": "real", "a": "IfcBeam", "b": "IfcDuctSegment"},
        {"name": "no shape", "a": "IfcBeam", "b": "IfcPipeSegment"},
    ]
    config = _config(tmp_path / "c.json", tests)
    out = tmp_path / "o.json"
    argv = [str(model), "--config", str(config), "--format", "issues", "--output", str(out)]
    assert clash.main(argv) == 1
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert len(doc["issues"]) == 1
    assert [c["test"] for c in doc["coverage"]] == ["real"]  # the tracker must not close rows of the other
    capsys.readouterr()
    for mode in ("intersection", "duplicates"):
        assert clash.main([str(model), "--a", "IfcPipeSegment", "--mode", mode]) == 1
        assert "NOT CHECKED" in capsys.readouterr().out


def test_key_survives_a_revision_in_the_file_name(clash, triage, tmp_path):
    g1, g2 = "0000000000000000000001", "0000000000000000000002"
    mep = _service(tmp_path / "MEP.ifc", guid=g2)
    keys, groups = set(), set()
    for name in ("STR.ifc", "STR_v1.ifc", "STR-P02.ifc", "STR_2026-12-01.ifc"):
        out = tmp_path / "o.json"
        argv = [_beam(tmp_path / name, guid=g1), mep, "--a", "IfcBeam", "--b", "IfcDuctSegment"]
        keys.add(_clashes(clash, argv, out)[1][0]["key"])
        beam = {"guid": g1, "model": name}
        groups.add(triage.group_key(f"{name}:{g1}", "element", beam))
    assert len(keys) == 1 and len(groups) == 1
    assert clash.stable_model_name("Tower-STR.ifc") == "Tower-STR.ifc"
    for module in (clash, triage):
        assert module.stable_model_name("x/PRJ-STR-01.ifc") == "x/PRJ-STR-01.ifc"


def test_two_revisions_loaded_together_keep_separate_keys(clash, tmp_path):
    g = "0000000000000000000001"
    models = [_beam(tmp_path / f"STR_v{n}.ifc", guid=g) for n in (1, 2)]
    duct = _service(tmp_path / "MEP.ifc")
    argv = [*models, duct, "--a", "IfcBeam", "--b", "IfcDuctSegment"]
    _, found = _clashes(clash, argv, tmp_path / "o.json")
    assert len({r["key"] for r in found}) == len(found) == 2


def test_starter_matrix_covers_ifc2x3_services(clash, tmp_path, capsys):
    old = tmp_path / "old.ifc"
    m = Model("IFC2X3")
    m.box("IfcBeam", "B1", *BEAM)
    m.box("IfcFlowSegment", "Duct 1", *DUCT)
    m.save(old)
    new = _levels(tmp_path / "new.ifc", {}, dx=50)
    for models in ([old], [old, new]):
        code, found = _clashes(clash, [*models, "--config", MATRIX], tmp_path / "o.json")
        assert code == 1 and [r["test"][:2] for r in found] == ["17"]
        assert "IFC2X3, which has no" in capsys.readouterr().err


def test_ifc2x3_services_no_test_selects_are_reported(clash, tmp_path, capsys):
    old = _service(tmp_path / "old.ifc", "IfcFlowSegment", "IFC2X3")
    beam, duct = _beam(tmp_path / "STR.ifc"), tmp_path / "far.ifc"
    m = Model()
    m.box("IfcDuctSegment", "far", (90, 0, 0), (1, 1, 1))
    m.save(duct)
    argv = [str(p) for p in (beam, duct, old)] + ["--a", "IfcBeam", "--b", "IfcDuctSegment"]
    assert clash.main(argv) == 1
    assert "NOT CHECKED: the services of old.ifc" in capsys.readouterr().out
    assert clash.main(argv[:2] + argv[3:]) == 0
    assert "NOT CHECKED" not in capsys.readouterr().out


def test_modelled_opening_leaves_the_services_list(clash, tmp_path):
    """Why clash-matrix tells the reader to add the opening schedule to test 15."""
    for opening, expected in ((False, 1), (True, 0)):
        m = Model()
        wall = m.box("IfcWall", "W", (0, 0, 0), (4, 0.3, 3))
        m.box("IfcDuctSegment", "D", (1, -1, 1), (0.3, 3, 0.2))
        if opening:
            void = m.box("IfcOpeningElement", "O", (0.9, -0.1, 0.9), (0.5, 0.5, 0.4))
            m.f.createIfcRelVoidsElement(m.guid(), RelatingBuildingElement=wall, RelatedOpeningElement=void)
        path = m.save(tmp_path / f"w{opening}.ifc")
        code, found = _clashes(clash, [path, "--a", "IfcWall", "--b", "IfcDuctSegment"], tmp_path / "o.json")
        assert (code, len(found)) == (expected, expected)


@pytest.mark.parametrize(
    "test",
    [
        {"tolerence": 0.1},
        {"tolerance": "10 mm"},
        {"tolerance": -1},
        {"enabled": "false"},
        {"severity": "high"},
        {"a": {"query": "IfcBeam", "model": ["*STR*"]}},
        {"a": {"query": "IfcBeam", "schemas": ["IFC5"]}},
    ],
)
def test_clash_config_rejects_what_it_cannot_read(clash, sample_ifc, tmp_path, capsys, test):
    config = _config(tmp_path / "c.json", [{"name": "t", "a": "IfcBeam", **test}])
    assert clash.main([str(sample_ifc), "--config", str(config)]) == 2
    assert "test #1" in capsys.readouterr().err


def test_clash_config_structure_and_encoding(clash, tmp_path):
    for tests in ([{"name": "t"}, {"name": "t"}], ["IfcBeam"]):
        with pytest.raises(clash.UsageError):
            clash.load_config(_config(tmp_path / "c.json", tests))
    path = tmp_path / "utf16.json"
    path.write_text('{"tests": [{"name": "t", "_note": "x"}]}', encoding="utf-16")
    assert [t.name for t in clash.load_config(path)] == ["t"]


# --------------------------------------------------------------------------- clash-matrix
def test_matrix_table_shows_the_schema_limit(capsys, tmp_path):
    table = load_script(f"{SKILLS}/clash-matrix/scripts/matrix_to_table.py")
    assert table.main([str(MATRIX), "--enabled-only"]) == 0
    row = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("| 17"))
    assert "| IFC2X3 |" in row
    assert table.main([str(_config(tmp_path / "bad.json", ["IfcBeam"]))]) == 2


# --------------------------------------------------------------------------- clash-triage
def _issues(path: Path, *classes: tuple[str, str]) -> Path:
    issues = [
        {
            "id": f"CL-{n}",
            "category": "clash",
            "status": "open",
            "elements": [{"guid": f"{n}{i}", "ifc_class": c, "model": "m.ifc"} for i, c in enumerate(pair)],
            "data": {"mode": "intersection", "distance": 0.05, "key": f"k{n}"},
        }
        for n, pair in enumerate(classes)
    ]
    path.write_text(json.dumps({"schema": "bim-skills/issues@1", "issues": issues}), encoding="utf-8")
    return path


def _owners(triage, src: Path, out: Path, *extra: str) -> list[str]:
    assert triage.main([str(src), "--group-by", "none", "--output", str(out), *extra]) == 1
    return [i["data"]["responsible"] for i in json.loads(out.read_text(encoding="utf-8"))["issues"]]


def test_triage_skill_example_rules(triage, tmp_path):
    """The project-rules example in SKILL.md must give the facade a rank."""
    text = (PLUGINS / "coordination/skills/clash-triage/SKILL.md").read_text(encoding="utf-8")
    rules = tmp_path / "rules.json"
    rules.write_text(text.split("```json\n")[1].split("```")[0], encoding="utf-8")
    src = _issues(tmp_path / "i.json", ("IfcCurtainWall", "IfcCableCarrierSegment"))
    assert _owners(triage, src, tmp_path / "o.json", "--rules", str(rules)) == ["ELE"]


@pytest.mark.parametrize(
    "rules",
    [
        {"disciplines": {"FAC": ["IfcCurtainWall"]}},
        {"name_overrides": {"GAS": ["gas"]}},
        {"rank": {"STR": 1}},
        {"ranks": {"STR": "high"}},
    ],
)
def test_triage_rejects_rules_that_would_not_apply(triage, tmp_path, capsys, rules):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps(rules), encoding="utf-8")
    src = _issues(tmp_path / "i.json", ("IfcBeam", "IfcDuctSegment"))
    assert triage.main([str(src), "--rules", str(path)]) == 2
    assert "rank" in capsys.readouterr().err


def test_triage_knows_lifts_transformers_and_heaters(triage, tmp_path, capsys):
    src = _issues(
        tmp_path / "i.json",
        ("IfcTransportElement", "IfcCableCarrierSegment"),
        ("IfcTransformer", "IfcDuctSegment"),
        ("IfcSpaceHeater", "IfcBeam"),
        ("IfcGeographicElement", "IfcBeam"),
    )
    assert _owners(triage, src, tmp_path / "o.json") == ["ELE", "ELE", "HVAC", "OTHER"]
    err = capsys.readouterr().err
    assert "no discipline rule for IfcGeographicElement (1)" in err


def test_triage_without_an_issues_list_is_bad_input(triage, tmp_path):
    src = tmp_path / "i.json"
    src.write_text('{"schema": "bim-skills/issues@1"}', encoding="utf-8")
    assert triage.main([str(src)]) == 2


# --------------------------------------------------------------------------- navisworks-clash
def test_navisworks_filters_that_match_nothing_are_errors(nw, tmp_path, capsys):
    assert nw.main([str(NW_SAMPLE), "--test", "STR vs MPE"]) == 2
    assert nw.main([str(NW_SAMPLE), "--status", "opened"]) == 2
    assert "not in this report" in capsys.readouterr().err
    assert nw.main([str(NW_SAMPLE), "--test", "MEP clearance", "--status", "new"]) == 0
    empty = tmp_path / "empty.xml"
    empty.write_text('<exchange units="m"/>', encoding="utf-8")
    assert nw.main([str(empty)]) == 2


def test_navisworks_names_what_it_cannot_read(nw, tmp_path, capsys):
    text = NW_SAMPLE.read_text(encoding="utf-8")
    text = text.replace('distance="-0.300"', 'distance="-0,300"').replace('status="new"', 'status="neu"')
    report = tmp_path / "r.xml"
    report.write_text(text, encoding="utf-8")
    assert nw.main([str(report), "--output", str(tmp_path / "o.json")]) == 1
    err = capsys.readouterr().err
    assert "-0,300" in err and "unknown status neu" in err


# --------------------------------------------------------------------------- ids-validation
def _ids(path: Path, *replace: tuple[str, str]) -> Path:
    text = IDS.read_text(encoding="utf-8")
    for old, new in replace:
        assert old in text
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("value", ["TRUE", "FALSE", "True", ".T."])
def test_ids_rejects_booleans_that_are_not_lower_case(ids_validate, sample_ifc, tmp_path, capsys, value):
    ids = _ids(tmp_path / "b.ids", (">true<", f">{value}<"))
    assert ids_validate.main([str(ids), "--check-ids"]) == 1
    assert ids_validate.main([str(ids), str(sample_ifc)]) == 2
    err = capsys.readouterr().err
    assert "Columns are load bearing" in err and "lower case" in err


@pytest.mark.parametrize("value, passed", [("true", 2), ("1", 2), ("false", 1), ("0", 1)])
def test_ids_reads_lower_case_booleans(ids_validate, sample_ifc, tmp_path, capsys, value, passed):
    ids = _ids(tmp_path / "b.ids", (">true<", f">{value}<"))
    assert ids_validate.main([str(ids), "--check-ids"]) == 0
    assert ids_validate.main([str(ids), str(sample_ifc)]) == 1
    assert f"Specifications: {passed}/3 pass" in capsys.readouterr().out


def test_ids_that_applies_to_nothing_does_not_pass(ids_validate, sample_ifc, tmp_path, capsys):
    nothing = [(f">{c}<", ">IFCPUMP<") for c in ("IFCWALL", "IFCCOLUMN", "IFCSPACE")]
    assert ids_validate.main([str(_ids(tmp_path / "n.ids", *nothing)), str(sample_ifc)]) == 1
    captured = capsys.readouterr()
    assert "NOT CHECKED: 3 of 3" in captured.out and "nothing was checked" in captured.err
    some = _ids(tmp_path / "s.ids", nothing[0])
    issues = tmp_path / "i.json"
    assert ids_validate.main([str(some), str(sample_ifc), "--issues", str(issues)]) == 0
    skipped = json.loads(issues.read_text(encoding="utf-8"))["skipped_checks"]
    assert [s["title"] for s in skipped] == ["Walls declare IsExternal and a fire rating"]
    assert set(skipped[0]) == {"check", "title", "reason"}
    assert "NOT CHECKED: 1 of 3" in capsys.readouterr().out


def test_triage_passes_skipped_checks_through(triage, tmp_path):
    src = _issues(tmp_path / "in.json", ("IfcBeam", "IfcDuctSegment"))
    doc = json.loads(src.read_text(encoding="utf-8"))
    doc["skipped_checks"] = [{"check": "F05", "title": "Grids", "reason": "no grid in MEP.ifc"}]
    src.write_text(json.dumps(doc), encoding="utf-8")
    out = tmp_path / "out.json"
    triage.main([str(src), "--output", str(out)])
    assert json.loads(out.read_text(encoding="utf-8"))["skipped_checks"] == doc["skipped_checks"]
