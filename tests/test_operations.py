"""Tests for the operations plugin scripts (asset register and IFC to Brick)."""

from __future__ import annotations

import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.system
import pytest
import rdflib
from conftest import load_script

assets = load_script("plugins/operations/skills/fm-asset-data/scripts/asset_register.py")
brick = load_script("plugins/operations/skills/brick-haystack/scripts/ifc_to_brick.py")

REQ = "Pset_ManufacturerTypeInformation.Manufacturer"


def fm_model(path: Path) -> Path:
    m = ifcopenshell.open(str(path))
    root = ifcopenshell.api.root
    level1 = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    space = root.create_entity(m, ifc_class="IfcSpace", name="L1-01")
    ifcopenshell.api.aggregate.assign_object(m, products=[space], relating_object=level1)
    ahu = root.create_entity(m, ifc_class="IfcFan", name="FAN-01")
    ahu.Tag = "FAN-01"
    pset = ifcopenshell.api.pset.add_pset(m, product=ahu, name="Pset_ManufacturerTypeInformation")
    ifcopenshell.api.pset.edit_pset(m, pset=pset, properties={"Manufacturer": "ACME"})
    ifcopenshell.api.spatial.assign_container(m, products=[ahu], relating_structure=space)
    pump1 = root.create_entity(m, ifc_class="IfcPump", name="PMP-01")
    pump1.Tag = "PMP-01"
    ifcopenshell.api.spatial.assign_container(m, products=[pump1], relating_structure=level1)
    pump2 = root.create_entity(m, ifc_class="IfcPump", name="PMP-02")
    pump2.Tag = "PMP-01"  # duplicate tag, no location, no manufacturer
    system = ifcopenshell.api.system.add_system(m, ifc_class="IfcDistributionSystem")
    system.Name = "CHW"
    ifcopenshell.api.system.assign_system(m, products=[pump1, pump2], system=system)
    m.write(str(path))
    return path


def test_asset_register(sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = fm_model(sample_ifc_copy)
    out = tmp_path / "assets.csv"
    assert (
        assets.main(
            [
                str(path),
                "--class",
                "IfcFan",
                "--class",
                "IfcPump",
                "--require",
                REQ,
                "--csv",
                str(out),
                "--format",
                "json",
            ]
        )
        == 1
    )
    r = json.loads(capsys.readouterr().out)
    by_name = {a["Name"]: a for a in r["assets"]}
    assert by_name["FAN-01"]["Space"] == "L1-01" and by_name["FAN-01"]["Storey"] == "Level 1"
    assert by_name["FAN-01"][REQ] == "ACME"
    assert by_name["PMP-01"]["Systems"] == "CHW"
    rules = sorted((f["rule"], f["asset"]) for f in r["findings"])
    assert ("duplicate-tag", "PMP-01") in rules
    assert ("no-location", "IfcPump PMP-02") in rules
    assert sum(1 for f in r["findings"] if f["rule"] == "missing-value") == 2
    assert len(out.read_text(encoding="utf-8").splitlines()) == 4


def test_asset_register_bad_input(sample_ifc: Path, tmp_path: Path) -> None:
    assert assets.main([str(tmp_path / "none.ifc")]) == 2
    assert assets.main([str(sample_ifc), "--require", "NoDot"]) == 2


def test_ifc_to_brick_parses(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = fm_model(sample_ifc_copy)
    ttl = tmp_path / "b.ttl"
    mapping = tmp_path / "map.csv"
    mapping.write_text("ifc_class,brick_class\nIfcSpace,Room\n", encoding="utf-8")
    assert brick.main([str(path), str(ttl), "--namespace", "urn:test:", "--map", str(mapping)]) == 1  # PMP-02
    g = rdflib.Graph().parse(ttl, format="turtle")
    B = rdflib.Namespace("https://brickschema.org/schema/Brick#")
    names = {str(g.value(s, rdflib.RDFS.label)): s for s in g.subjects(rdflib.RDF.type, None)}
    assert (names["FAN-01"], rdflib.RDF.type, B.Fan) in g
    assert (names["FAN-01"], B.hasLocation, names["L1-01"]) in g
    assert (names["L1-01"], rdflib.RDF.type, B.Room) in g
    assert (names["Level 1"], B.hasPart, names["L1-01"]) in g
    assert (names["CHW"], B.hasPart, names["PMP-01"]) in g
    assert not list(g.subjects(rdflib.RDF.type, B.Duct_Segment))


def test_ifc_to_brick_bad_input(tmp_path: Path) -> None:
    assert brick.main([str(tmp_path / "none.ifc"), str(tmp_path / "x.ttl")]) == 2
