"""Tests for the operations plugin scripts (asset register, COBie, IFC to Brick, space inventory)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.classification
import ifcopenshell.api.group
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.system
import ifcopenshell.api.type
import ifcopenshell.guid
import pytest
import rdflib
from conftest import load_script

assets = load_script("plugins/operations/skills/fm-asset-data/scripts/asset_register.py")
brick = load_script("plugins/operations/skills/brick-haystack/scripts/ifc_to_brick.py")
cobie = load_script("plugins/operations/skills/cobie-handover/scripts/cobie_extract.py")
spaces = load_script("plugins/operations/skills/space-management/scripts/space_inventory.py")
bms = load_script("plugins/operations/skills/iot-integration/scripts/bms_points.py")
forecast = load_script("plugins/operations/skills/maintenance-planning/scripts/replacement_forecast.py")

REQ = "Pset_ManufacturerTypeInformation.Manufacturer"
B = rdflib.Namespace("https://brickschema.org/schema/Brick#")
REC = rdflib.Namespace("https://w3id.org/rec#")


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
    assert r["completeness"]["Tag"] == 100.0
    assert r["completeness"][REQ] == pytest.approx(33.3)
    assert r["completeness"]["Location"] == pytest.approx(66.7)


def test_asset_register_referenced_space_and_no_segments(
    sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    pump2 = next(e for e in m.by_type("IfcPump") if e.Name == "PMP-02")
    space = next(s for s in m.by_type("IfcSpace") if s.Name == "L1-01")
    ifcopenshell.api.spatial.reference_structure(m, products=[pump2], relating_structure=space)
    m.write(str(path))
    assets.main([str(path), "--class", "IfcDistributionElement", "--format", "json"])
    r = json.loads(capsys.readouterr().out)
    by_name = {a["Name"]: a for a in r["assets"]}
    assert by_name["PMP-02"]["Space"] == "L1-01" and by_name["PMP-02"]["Storey"] == "Level 1"
    assert "DUC-400x300-01" not in by_name  # segments are never assets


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
    names = {str(g.value(s, rdflib.RDFS.label)): s for s in g.subjects(rdflib.RDF.type, None)}
    assert (names["FAN-01"], rdflib.RDF.type, B.Fan) in g
    assert (names["FAN-01"], B.hasLocation, names["L1-01"]) in g
    assert (names["L1-01"], rdflib.RDF.type, REC.Room) in g
    assert (names["Level 1"], rdflib.RDF.type, REC.Level) in g
    assert (names["Level 1"], B.hasPart, names["L1-01"]) in g
    assert (names["CHW"], REC.includes, names["PMP-01"]) in g
    assert not list(g.subjects(rdflib.RDF.type, B.Duct_Segment))


def test_ifc_to_brick_13(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = fm_model(sample_ifc_copy)
    ttl = tmp_path / "b.ttl"
    brick.main([str(path), str(ttl), "--brick-version", "1.3"])
    g = rdflib.Graph().parse(ttl, format="turtle")
    names = {str(g.value(s, rdflib.RDFS.label)): s for s in g.subjects(rdflib.RDF.type, None)}
    assert (names["Level 1"], rdflib.RDF.type, B.Floor) in g
    assert (names["L1-01"], rdflib.RDF.type, B.Space) in g
    assert (names["CHW"], B.hasPart, names["PMP-01"]) in g


def test_ifc_to_brick_bad_input(tmp_path: Path) -> None:
    assert brick.main([str(tmp_path / "none.ifc"), str(tmp_path / "x.ttl")]) == 2


def cobie_model(path: Path) -> Path:
    path = fm_model(path)
    m = ifcopenshell.open(str(path))
    root = ifcopenshell.api.root
    # areas in mm2: 50 m2 = 5e7 mm2
    area_unit = next(u for u in m.by_type("IfcSIUnit") if u.UnitType == "AREAUNIT")
    area_unit.Prefix = "MILLI"
    space = next(s for s in m.by_type("IfcSpace") if s.Name == "L1-01")
    qto = ifcopenshell.api.pset.add_qto(m, product=space, name="Qto_SpaceBaseQuantities")
    ifcopenshell.api.pset.edit_qto(m, qto=qto, properties={"NetFloorArea": 5.0e7})
    fan_type = root.create_entity(m, ifc_class="IfcFanType", name="FAN-TYPE-A")
    pump_type = root.create_entity(m, ifc_class="IfcPumpType", name="FAN-TYPE-A")  # duplicate type name
    ifcopenshell.api.type.assign_type(m, related_objects=[m.by_type("IfcFan")[0]], relating_type=fan_type)
    ifcopenshell.api.type.assign_type(m, related_objects=m.by_type("IfcPump"), relating_type=pump_type)
    w = ifcopenshell.api.pset.add_pset(m, product=fan_type, name="Pset_Warranty")
    ifcopenshell.api.pset.edit_pset(
        m, pset=w, properties={"PointOfContact": "service@acme.example", "WarrantyIdentifier": "W-123"}
    )
    period = m.createIfcPropertySingleValue("WarrantyPeriod", None, m.createIfcDuration("P2Y6M"), None)
    w.HasProperties = [*w.HasProperties, period]
    life = ifcopenshell.api.pset.add_pset(m, product=fan_type, name="Pset_ServiceLife")
    bad = m.createIfcPropertySingleValue("ServiceLifeDuration", None, m.createIfcDuration("fifteen"), None)
    life.HasProperties = [bad]
    zone = ifcopenshell.api.system.add_system(m, ifc_class="IfcZone")
    zone.Name = "Fire zone 1"
    ifcopenshell.api.group.assign_group(m, products=[space], group=zone)
    m.write(str(path))
    return path


def read_sheet(folder: Path, name: str) -> list[dict]:
    with (folder / f"{name}.csv").open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_cobie_extract(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = cobie_model(sample_ifc_copy)
    out = tmp_path / "cobie"
    assert cobie.main([str(path), "-o", str(out), "--format", "csv", "--created-by", "im@x.example"]) == 1
    facility = read_sheet(out, "Facility")
    assert list(facility[0])[9:18] == [
        "CurrencyUnit",
        "AreaMeasurement",
        "ExternalSystem",
        "ExternalProjectObject",
        "ExternalProjectIdentifier",
        "ExternalSiteObject",
        "ExternalSiteIdentifier",
        "ExternalFacilityObject",
        "ExternalFacilityIdentifier",
    ]
    assert facility[0]["ExternalFacilityObject"] == "IfcBuilding"
    space = next(r for r in read_sheet(out, "Space") if r["Name"] == "L1-01")
    assert float(space["NetArea"]) == pytest.approx(50.0)
    types = {r["ExtObject"]: r for r in read_sheet(out, "Type")}
    fan = types["IfcFanType"]
    assert fan["WarrantyGuarantorParts"] == "service@acme.example"
    assert float(fan["WarrantyDurationParts"]) == pytest.approx(2.5)
    assert fan["WarrantyDurationUnit"] == "year" and fan["ExpectedLife"] == ""
    components = {r["Name"]: r for r in read_sheet(out, "Component")}
    assert "DUC-400x300-01" not in components  # duct segments are not components
    assert components["FAN-01"]["Space"] == "L1-01" and components["FAN-01"]["TypeName"] == "FAN-TYPE-A"
    assert read_sheet(out, "Zone")[0]["SpaceNames"] == "L1-01"
    assert read_sheet(out, "System")[0]["ComponentNames"] == "PMP-01,PMP-02"
    assert {r["Email"] for r in read_sheet(out, "Contact")} == {"im@x.example", "service@acme.example"}
    gaps = {(g["Sheet"], g["Field"], g["Problem"].split(" ")[0]) for g in read_sheet(out, "Gaps")}
    assert ("Type", "Name", "duplicate") in gaps
    assert ("Type", "ExpectedLife", "cannot") in gaps
    assert ("Component", "Space", "missing") in gaps


def test_cobie_duration_years() -> None:
    assert cobie.duration_years("P5Y") == 5
    assert cobie.duration_years("P18M") == 1.5
    assert cobie.duration_years("P365D") == pytest.approx(1.0, abs=0.01)
    assert cobie.duration_years(31557600) == 1.0
    assert cobie.duration_years("5 years") is None and cobie.duration_years("P") is None


def test_cobie_bad_input(tmp_path: Path) -> None:
    junk = tmp_path / "junk.ifc"
    junk.write_text("not an ifc", encoding="utf-8")
    assert cobie.main([str(junk), "-o", str(tmp_path / "c.xlsx")]) == 2
    assert cobie.main([str(tmp_path / "none.ifc"), "-o", str(tmp_path / "c.xlsx")]) == 2


def test_cobie_xlsx(sample_ifc: Path, tmp_path: Path) -> None:
    from openpyxl import load_workbook

    out = tmp_path / "c.xlsx"
    assert cobie.main([str(sample_ifc), "-o", str(out)]) in (0, 1)
    wb = load_workbook(out)
    assert wb.sheetnames == [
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


def test_ifc_to_brick_sensor_is_point(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    sensor = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSensor", name="TS-01")
    level1 = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    ifcopenshell.api.spatial.assign_container(m, products=[sensor], relating_structure=level1)
    outlet = ifcopenshell.api.root.create_entity(m, ifc_class="IfcOutlet", name="SOCKET-01")
    ifcopenshell.api.spatial.assign_container(m, products=[outlet], relating_structure=level1)
    chw = next(s for s in m.by_type("IfcSystem") if s.Name == "CHW")
    ifcopenshell.api.system.assign_system(m, products=[sensor], system=chw)
    m.write(str(path))
    ttl = tmp_path / "b.ttl"
    brick.main([str(path), str(ttl)])
    g = rdflib.Graph().parse(ttl, format="turtle")
    names = {str(g.value(s, rdflib.RDFS.label)): s for s in g.subjects(rdflib.RDF.type, None)}
    assert (names["TS-01"], rdflib.RDF.type, B.Sensor) in g
    assert (names["Level 1"], B.hasPoint, names["TS-01"]) in g  # points have no location
    assert not list(g.objects(names["TS-01"], B.hasLocation))
    assert (names["CHW"], REC.includes, names["TS-01"]) not in g
    assert "SOCKET-01" not in names  # unmapped: left out by default
    brick.main([str(path), str(ttl), "--all-distribution"])
    g = rdflib.Graph().parse(ttl, format="turtle")
    assert "SOCKET-01" in {str(o) for o in g.objects(None, rdflib.RDFS.label)}


def test_ifc_to_brick_ifc2x3_type_class(tmp_path: Path) -> None:
    m = ifcopenshell.file(schema="IFC2X3")
    new = ifcopenshell.guid.new
    metre = m.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
    project = m.createIfcProject(new(), Name="P", UnitsInContext=m.createIfcUnitAssignment([metre]))
    storey = m.createIfcBuildingStorey(new(), Name="Level 1")
    m.createIfcRelAggregates(new(), RelatingObject=project, RelatedObjects=[storey])
    device = m.createIfcFlowMovingDevice(new(), Name="FAN-01")
    fan_type = m.createIfcFanType(new(), Name="Fan type", PredefinedType="CENTRIFUGALFORWARDCURVED")
    m.createIfcRelDefinesByType(new(), RelatedObjects=[device], RelatingType=fan_type)
    m.createIfcRelContainedInSpatialStructure(new(), RelatedElements=[device], RelatingStructure=storey)
    path = tmp_path / "2x3.ifc"
    m.write(str(path))
    ttl = tmp_path / "b.ttl"
    assert brick.main([str(path), str(ttl)]) == 0
    g = rdflib.Graph().parse(ttl, format="turtle")
    fan = next(s for s in g.subjects(rdflib.RDFS.label, rdflib.Literal("FAN-01")))
    assert (fan, rdflib.RDF.type, B.Fan) in g


def test_space_inventory(sample_ifc_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = cobie_model(sample_ifc_copy)  # L1-01 has 5e7 mm2 = 50 m2, in "Fire zone 1"
    m = ifcopenshell.open(str(path))
    level1 = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    dup = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpace", name="L1-01")
    ifcopenshell.api.aggregate.assign_object(m, products=[dup], relating_object=level1)
    qto = ifcopenshell.api.pset.add_qto(m, product=dup, name="Qto_SpaceBaseQuantities")
    ifcopenshell.api.pset.edit_qto(m, qto=qto, properties={"NetFloorArea": 0.0})
    system = ifcopenshell.api.classification.add_classification(m, classification="Uniclass")
    ifcopenshell.api.classification.add_reference(
        m, products=[dup], classification=system, identification="SL_20_15", name="Offices"
    )
    m.write(str(path))
    out = tmp_path / "spaces.csv"
    assert spaces.main([str(path), "--format", "json", "--csv", str(out)]) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["total_area_m2"] == pytest.approx(50.0)
    assert r["by_zone"]["Fire zone 1"] == pytest.approx(50.0)
    assert r["by_classification"]["SL_20_15"] == 0.0
    rules = {(f["rule"], f["space"]) for f in r["findings"]}
    assert ("duplicate-number", "L1-01") in rules
    assert ("zero-area", "L1-01") in rules
    assert ("missing-area", "101") in rules
    assert len(out.read_text(encoding="utf-8").splitlines()) == 4  # header + 3 spaces


def test_space_inventory_bad_input(tmp_path: Path) -> None:
    assert spaces.main([str(tmp_path / "none.ifc")]) == 2
    assert spaces.main([str(tmp_path / "none.ifc"), "--department", "NoDot"]) == 2


def test_bms_points(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    points = tmp_path / "points.csv"
    points.write_text("name,units\nAHU1_SAT,degC\nAHU1_XYZ,\nAHU2_SAT,degC\nbadname,\n", encoding="utf-8")
    pmap = tmp_path / "p.csv"
    pmap.write_text("code,point_type\nSAT,Supply_Air_Temperature_Sensor\n", encoding="utf-8")
    emap = tmp_path / "e.csv"
    emap.write_text("code,asset\nAHU1,B1-HVAC-AHU-001\n", encoding="utf-8")
    out = tmp_path / "map.csv"
    pattern = r"^(?P<equip>AHU\d+)_(?P<point>[A-Z]+)$"
    args = [
        str(points),
        "--pattern",
        pattern,
        "--point-map",
        str(pmap),
        "--equip-map",
        str(emap),
        "-o",
        str(out),
    ]
    assert bms.main(args) == 1
    rows = {r["name"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    assert rows["AHU1_SAT"]["point_type"] == "Supply_Air_Temperature_Sensor"
    assert rows["AHU1_SAT"]["asset"] == "B1-HVAC-AHU-001" and rows["AHU1_SAT"]["status"] == "ok"
    assert rows["AHU1_XYZ"]["status"] == "unknown-point"
    assert rows["AHU2_SAT"]["status"] == "unknown-equip"
    assert rows["badname"]["status"] == "unparsed"
    assert bms.main([str(points), "--pattern", "(?P<equip>x"]) == 2
    assert bms.main([str(points), "--pattern", "(?P<equip>x)"]) == 2  # no point group


def test_replacement_forecast(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reg = tmp_path / "assets.csv"
    reg.write_text(
        "asset,install_date,expected_life,replacement_cost\n"
        "PMP-01,2020-06-01,10,1000\n"  # due 2030 and 2040
        "FAN-01,2000,P15Y,500\n"  # overdue (2015): counted in 2027, then 2042 (outside)
        "AHU-01,2020,,9000\n",  # no life: skipped
        encoding="utf-8",
    )
    args = [str(reg), "--start-year", "2027", "--years", "14", "--escalation", "0.1", "--format", "json"]
    assert forecast.main(args) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["per_year"]["2027"] == pytest.approx(500.0)
    assert r["per_year"]["2030"] == pytest.approx(1000 * 1.1**3, rel=1e-4)
    assert r["per_year"]["2040"] == pytest.approx(1000 * 1.1**13, rel=1e-4)
    assert [s["asset"] for s in r["skipped"]] == ["AHU-01"]
    assert any(e["overdue"] for e in r["events"])
    assert forecast.main([str(reg), "--asset-column", "tag"]) == 2


# --- review 2 fixes -------------------------------------------------------------------


def base_quantities_model(path: Path) -> Path:
    """IFC2X3-style space areas in a set named BaseQuantities, one in square feet."""
    m = ifcopenshell.open(str(path))
    level1 = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    for name, area in (("B-01", 25.0), ("B-02", None)):
        space = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpace", name=name)
        ifcopenshell.api.aggregate.assign_object(m, products=[space], relating_object=level1)
        qto = ifcopenshell.api.pset.add_qto(m, product=space, name="BaseQuantities")
        if area is not None:  # in m2, whatever the project area unit
            m2 = m.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
            qto.Quantities = [
                m.createIfcQuantityArea("NetFloorArea", None, m2, area),
                m.createIfcQuantityArea("GrossFloorArea", None, m2, 27.5),
            ]
        else:  # 100 ft2 in the quantity's own unit
            dims = m.createIfcDimensionalExponents(2, 0, 0, 0, 0, 0, 0)
            m2 = m.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
            factor = m.createIfcMeasureWithUnit(m.createIfcAreaMeasure(0.09290304), m2)
            ft2 = m.createIfcConversionBasedUnit(dims, "AREAUNIT", "square foot", factor)
            qto.Quantities = [m.createIfcQuantityArea("NetFloorArea", None, ft2, 100.0)]
    m.write(str(path))
    return path


def test_space_inventory_reads_base_quantities(
    sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = base_quantities_model(sample_ifc_copy)
    spaces.main([str(path), "--format", "json"])
    rows = {r["Number"]: r for r in json.loads(capsys.readouterr().out)["spaces"]}
    assert rows["B-01"]["Area_m2"] == pytest.approx(25.0)
    assert rows["B-02"]["Area_m2"] == pytest.approx(9.29, abs=1e-3)
    assert spaces.unit_to_si(None) == 1.0


def test_cobie_areas_asset_type_and_attributes(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = base_quantities_model(cobie_model(sample_ifc_copy))
    m = ifcopenshell.open(str(path))
    chair_type = ifcopenshell.api.root.create_entity(m, ifc_class="IfcFurnitureType", name="CHAIR-A")
    chair = ifcopenshell.api.root.create_entity(m, ifc_class="IfcFurniture", name="CH-01")
    ifcopenshell.api.type.assign_type(m, related_objects=[chair], relating_type=chair_type)
    m.write(str(path))
    out = tmp_path / "cobie"
    assert cobie.main([str(path), "-o", str(out), "--format", "csv"]) == 1
    space_rows = {r["Name"]: r for r in read_sheet(out, "Space")}
    assert float(space_rows["B-01"]["GrossArea"]) == pytest.approx(27.5)
    assert float(space_rows["B-02"]["NetArea"]) == pytest.approx(9.29)
    types = {r["Name"]: r for r in read_sheet(out, "Type")}
    assert types["CHAIR-A"]["AssetType"] == "Movable"
    fan = next(r for r in read_sheet(out, "Type") if r["ExtObject"] == "IfcFanType")
    assert fan["AssetType"] == ""  # never a placeholder
    gaps = {(g["Sheet"], g["Name"], g["Field"]) for g in read_sheet(out, "Gaps")}
    assert ("Space", "B-02", "GrossArea") in gaps
    assert ("Type", "FAN-TYPE-A", "AssetType") in gaps
    attrs = {(a["SheetName"], a["RowName"], a["Name"]): a for a in read_sheet(out, "Attribute")}
    warranty = attrs[("Type", "FAN-TYPE-A", "WarrantyIdentifier")]
    assert warranty["Value"] == "W-123" and warranty["Category"] == "Pset_Warranty"
    assert ("Component", "FAN-01", "Manufacturer") in attrs


def test_ifc_to_brick_prefers_referenced_room(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    pump1 = next(e for e in m.by_type("IfcPump") if e.Name == "PMP-01")  # contained in Level 1
    space = next(s for s in m.by_type("IfcSpace") if s.Name == "L1-01")
    ifcopenshell.api.spatial.reference_structure(m, products=[pump1], relating_structure=space)
    m.write(str(path))
    ttl = tmp_path / "b.ttl"
    brick.main([str(path), str(ttl), "--namespace", "urn:test:"])
    g = rdflib.Graph().parse(ttl, format="turtle")
    names = {str(g.value(s, rdflib.RDFS.label)): s for s in g.subjects(rdflib.RDF.type, None)}
    assert (names["PMP-01"], B.hasLocation, names["L1-01"]) in g
    assert (names["PMP-01"], B.hasLocation, names["Level 1"]) not in g


def test_bms_points_ignore_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    points = tmp_path / "points.csv"
    points.write_text("name\nahu1_sat\nAHU1_SAT\n", encoding="utf-8")
    pmap = tmp_path / "p.csv"
    pmap.write_text("code,point_type\nSAT,Supply_Air_Temperature_Sensor\n", encoding="utf-8")
    emap = tmp_path / "e.csv"
    emap.write_text("code,asset\nAHU1,B1-AHU-001\n", encoding="utf-8")
    out = tmp_path / "map.csv"
    base = [str(points), "--pattern", r"^(?P<equip>AHU\d+)_(?P<point>[A-Z]+)$", "--point-map", str(pmap)]
    base += ["--equip-map", str(emap), "-o", str(out)]
    assert bms.main(base) == 1  # lower case is unparsed
    assert bms.main([*base, "--ignore-case"]) == 0
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert {(r["asset"], r["point_type"]) for r in rows} == {("B1-AHU-001", "Supply_Air_Temperature_Sensor")}
    pmap.write_text("code,point_type\nSAT,A\nsat,B\n", encoding="utf-8")
    assert bms.main([*base, "--ignore-case"]) == 2  # codes that differ only by case
    points.write_text("name\n", encoding="utf-8")
    assert bms.main([str(points), "--pattern", "(?P<point>x)"]) == 1  # no rows


def test_replacement_forecast_dates_and_npv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reg = tmp_path / "assets.csv"
    reg.write_text(
        "asset,install_date,expected_life,replacement_cost\n"
        "A,2007,20.5,100\n"  # due mid-2027: 2027
        "B,2008,20.5,100\n"  # due mid-2028: 2028 (banker's rounding put it in 2028 too)
        "C,2008-07-01,20.5,100\n"  # due 2029-01-01: 2029, not 2028
        "D,2008-12-01,20,100\n",  # due 2028-12-01: 2028
        encoding="utf-8",
    )
    args = [str(reg), "--start-year", "2027", "--years", "3", "--discount", "0.05", "--format", "json"]
    assert forecast.main(args) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["per_year"] == {"2027": 100.0, "2028": 200.0, "2029": 100.0}
    assert r["npv"] == pytest.approx(100 + 200 / 1.05 + 100 / 1.05**2, abs=0.01)
    assert {e["asset"]: e["present_value"] for e in r["events"]}["C"] == pytest.approx(90.70, abs=0.01)
    assert forecast.main([str(reg), "--discount", "-1"]) == 2


# --- v0.9.1 review: severe bugs -------------------------------------------------------


def test_cobie_attribute_type_properties_not_repeated_on_components(
    sample_ifc_copy: Path, tmp_path: Path
) -> None:
    path = cobie_model(sample_ifc_copy)
    out = tmp_path / "cobie"
    cobie.main([str(path), "-o", str(out), "--format", "csv"])
    attrs = read_sheet(out, "Attribute")
    fan_rows = {
        (a["Category"], a["Name"])
        for a in attrs
        if a["SheetName"] == "Component" and a["RowName"] == "FAN-01"
    }
    assert ("Pset_Warranty", "WarrantyIdentifier") not in fan_rows  # a type property, on the Type row only
    assert ("Pset_ManufacturerTypeInformation", "Manufacturer") in fan_rows  # set on the occurrence itself
    assert ("Type", "FAN-TYPE-A", "WarrantyIdentifier") in {
        (a["SheetName"], a["RowName"], a["Name"]) for a in attrs
    }


def test_replacement_forecast_number_formats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert forecast.parse_number("1234.5") == 1234.5
    assert forecast.parse_number("1,234.50") == 1234.5
    assert forecast.parse_number("1 234.50") == 1234.5
    assert forecast.parse_number("1.234,50") is None  # decimal comma without the flag: refuse, never 1.23
    assert forecast.parse_number("1,5") is None  # ambiguous
    assert forecast.parse_number("1.234,50", decimal_comma=True) == 1234.5
    assert forecast.parse_number("1,5", decimal_comma=True) == 1.5
    assert forecast.parse_number("1,234.50", decimal_comma=True) is None
    reg = tmp_path / "assets.csv"
    reg.write_text(
        'asset,install_date,expected_life,replacement_cost\nA,2000,10,"1.234,50"\nB,2000,10,"1,234.50"\n',
        encoding="utf-8",
    )
    args = [str(reg), "--start-year", "2027", "--years", "1", "--format", "json"]
    assert forecast.main(args) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["per_year"]["2027"] == pytest.approx(1234.5)  # B only
    assert [s["asset"] for s in r["skipped"]] == ["A"] and "decimal" in r["skipped"][0]["reason"]
    assert forecast.main([*args, "--decimal-comma"]) == 1  # now B is the unreadable one
    r = json.loads(capsys.readouterr().out)
    assert r["per_year"]["2027"] == pytest.approx(1234.5) and [s["asset"] for s in r["skipped"]] == ["B"]


def test_ifc_to_brick_15(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = fm_model(sample_ifc_copy)
    ttl = tmp_path / "b.ttl"
    brick.main([str(path), str(ttl), "--brick-version", "1.5", "--namespace", "urn:test:"])
    g = rdflib.Graph().parse(ttl, format="turtle")
    names = {str(g.value(s, rdflib.RDFS.label)): s for s in g.subjects(rdflib.RDF.type, None)}
    assert (names["Level 1"], rdflib.RDF.type, REC.Level) in g
    assert (names["CHW"], REC.includes, names["PMP-01"]) in g
    assert (names["CHW"], rdflib.RDF.type, B.System) in g


def test_asset_register_tag_property_and_revit_ids(
    sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    for i, e in enumerate(m.by_type("IfcFlowMovingDevice")):
        e.Tag = str(345678 + i)  # what the Revit exporter writes: the ElementId
        pset = ifcopenshell.api.pset.add_pset(m, product=e, name="CPset_FM")
        ifcopenshell.api.pset.edit_pset(m, pset=pset, properties={"AssetTag": f"B1-HVAC-{i:03d}"})
    m.write(str(path))
    assets.main([str(path), "--class", "IfcFlowMovingDevice", "--format", "json"])
    captured = capsys.readouterr()
    assert "ElementId" in captured.err
    assets.main(
        [str(path), "--class", "IfcFlowMovingDevice", "--tag", "CPset_FM.AssetTag", "--format", "json"]
    )
    r = json.loads(capsys.readouterr().out)
    assert {a["Tag"] for a in r["assets"]} == {"B1-HVAC-000", "B1-HVAC-001", "B1-HVAC-002"}
