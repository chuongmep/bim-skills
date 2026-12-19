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


# --- v0.9.1 review: checks, issues@1 and new scripts ----------------------------------

cobie_check = load_script("plugins/operations/skills/cobie-handover/scripts/cobie_check.py")
twin = load_script("plugins/operations/skills/digital-twin-architecture/scripts/twin_scoring.py")
ts = load_script("plugins/operations/skills/iot-integration/scripts/ts_quality.py")
ppm = load_script("plugins/operations/skills/maintenance-planning/scripts/ppm_schedule.py")
brick_val = load_script("plugins/operations/skills/brick-haystack/scripts/brick_validate.py")
util = load_script("plugins/operations/skills/space-management/scripts/utilisation.py")


def test_cobie_cross_references_and_buildings(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = cobie_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    root = ifcopenshell.api.root
    site = m.by_type("IfcSite")[0]
    second = root.create_entity(m, ifc_class="IfcBuilding", name="Annex")
    ifcopenshell.api.aggregate.assign_object(m, products=[second], relating_object=site)
    building = m.by_type("IfcBuilding")[0]
    loose = root.create_entity(m, ifc_class="IfcSpace", name="ROOF-PLANT")
    ifcopenshell.api.aggregate.assign_object(m, products=[loose], relating_object=building)
    fan = next(e for e in m.by_type("IfcFan") if e.Name == "FAN-01")
    for pset_name in ("CPset_A", "CPset_B"):
        pset = ifcopenshell.api.pset.add_pset(m, product=fan, name=pset_name)
        ifcopenshell.api.pset.edit_pset(m, pset=pset, properties={"Reference": pset_name})
    m.write(str(path))
    out = tmp_path / "cobie"
    assert cobie.main([str(path), "-o", str(out), "--format", "csv"]) == 1
    gaps = {(g["Sheet"], g["Field"]): g for g in read_sheet(out, "Gaps")}
    assert gaps[("Facility", "Name")]["Name"] == "Annex"
    assert "not on the Floor sheet" in gaps[("Space", "FloorName")]["Problem"]
    assert "duplicate attribute key" in gaps[("Attribute", "Reference")]["Problem"]
    # the same workbook through the independent checker
    assert cobie_check.main([str(out), "--format", "json"]) == 1


def test_cobie_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = tmp_path / "c"
    folder.mkdir()
    sheets = {
        "Contact": "Email,CreatedBy,CreatedOn\nim@x.example,im@x.example,2026-12-01T10:00:00\n",
        "Facility": "Name,CreatedBy,CreatedOn\nHQ,im@x.example,2026-12-01T10:00:00\n",
        "Floor": "Name,CreatedBy,CreatedOn\nL1,im@x.example,2026-12-01T10:00:00\n",
        "Space": "Name,CreatedBy,CreatedOn,Category,FloorName\n"
        "101,im@x.example,2026-12-01T10:00:00,SL_20,L1\n"
        "102,im@x.example,01/12/2026,n/a,L9\n",
        "Type": "Name,CreatedBy,CreatedOn,Category,WarrantyGuarantorParts\n"
        "FAN-A,im@x.example,2026-12-01T10:00:00,Pr_60,someone@else.example\n",
        "Component": "Name,CreatedBy,CreatedOn,TypeName,Space\n"
        'F1,im@x.example,2026-12-01T10:00:00,FAN-A,"101,103"\n'
        "F1,ghost@x.example,2026-12-01T10:00:00,FAN-B,101\n",
        "Attribute": "Name,CreatedBy,CreatedOn,SheetName,RowName,Value\n"
        "Speed,im@x.example,2026-12-01T10:00:00,Component,F1,3\n"
        "Speed,im@x.example,2026-12-01T10:00:00,Component,F1,4\n",
    }
    for name, text in sheets.items():
        (folder / f"{name}.csv").write_text(text, encoding="utf-8")
    assert cobie_check.main([str(folder), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["version"] == "2.4"
    found = {(f["rule"], f["sheet"], f["column"], f["detail"]) for f in r["findings"]}
    rules = {(f["rule"], f["sheet"], f["column"]) for f in r["findings"]}
    assert ("broken-reference", "Space", "FloorName", "'L9' not on Floor") in found
    assert ("broken-reference", "Component", "Space", "'103' not on Space") in found
    assert ("broken-reference", "Component", "TypeName", "'FAN-B' not on Type") in found
    assert ("broken-reference", "Type", "WarrantyGuarantorParts") in rules
    assert ("broken-reference", "Contact", "CreatedBy") in rules  # ghost@ not on Contact
    assert ("duplicate-name", "Component", "Name") in rules
    assert ("duplicate-attribute", "Attribute", "Speed") in rules
    assert ("date-format", "Space", "CreatedOn") in rules
    assert ("placeholder", "Space", "Category") in rules
    assert cobie_check.main([str(folder), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)
    assert issues["schema"] == "bim-skills/issues@1" and all(i["data"]["key"] for i in issues["issues"])
    assert cobie_check.main([str(tmp_path / "none.xlsx")]) == 2
    (folder / "Level.csv").write_text("Name\nL1\n", encoding="utf-8")
    (folder / "Floor.csv").unlink()
    cobie_check.main([str(folder), "--format", "json"])
    assert json.loads(capsys.readouterr().out)["version"] == "3"


def test_cobie_check_reads_extract_xlsx(sample_ifc: Path, tmp_path: Path) -> None:
    out = tmp_path / "c.xlsx"
    cobie.main([str(sample_ifc), "-o", str(out)])
    assert cobie_check.main([str(out)]) in (0, 1)  # reads the workbook without error
    (tmp_path / "bad.xlsx").write_text("not a zip", encoding="utf-8")
    assert cobie_check.main([str(tmp_path / "bad.xlsx")]) == 2


def test_asset_register_unique_issues_and_empty(
    sample_ifc_copy: Path, sample_ifc: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    for e in m.by_type("IfcPump"):
        pset = ifcopenshell.api.pset.add_pset(m, product=e, name="Pset_ManufacturerOccurrence")
        ifcopenshell.api.pset.edit_pset(m, pset=pset, properties={"SerialNumber": "SN-1"})
    m.write(str(path))
    spec = "Pset_ManufacturerOccurrence.SerialNumber"
    assets.main([str(path), "--class", "IfcPump", "--unique", spec, "--format", "issues"])
    r = json.loads(capsys.readouterr().out)
    assert r["schema"] == "bim-skills/issues@1"
    dup = [i for i in r["issues"] if i["data"]["rule"] == "duplicate-value"]
    assert len(dup) == 1 and len(dup[0]["elements"]) == 2
    keys = [i["data"]["key"] for i in r["issues"]]
    assets.main([str(path), "--class", "IfcPump", "--unique", spec, "--format", "issues"])
    assert [i["data"]["key"] for i in json.loads(capsys.readouterr().out)["issues"]] == keys  # stable
    assert assets.main([str(sample_ifc), "--class", "IfcChiller"]) == 1  # nothing matched: not a pass


def test_space_inventory_basis_and_issues(sample_ifc_copy: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = base_quantities_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    level1 = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    gross_only = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpace", name="G-01")
    ifcopenshell.api.aggregate.assign_object(m, products=[gross_only], relating_object=level1)
    qto = ifcopenshell.api.pset.add_qto(m, product=gross_only, name="Qto_SpaceBaseQuantities")
    ifcopenshell.api.pset.edit_qto(m, qto=qto, properties={"GrossFloorArea": 40.0})
    m.write(str(path))
    spaces.main([str(path), "--format", "json"])
    captured = capsys.readouterr()
    r = json.loads(captured.out)
    rows = {s["Number"]: s for s in r["spaces"]}
    assert rows["B-01"]["AreaBasis"] == "net" and rows["G-01"]["AreaBasis"] == "gross"
    assert "mix bases" in captured.err
    assert "(none)" not in r["by_classification"] or r["by_classification"]["(none)"] > 0
    spaces.main([str(path), "--format", "json", "--basis", "net"])
    rows = {s["Number"]: s for s in json.loads(capsys.readouterr().out)["spaces"]}
    assert rows["G-01"]["Area_m2"] is None
    assert spaces.main([str(path), "--format", "issues"]) == 1
    issues = json.loads(capsys.readouterr().out)["issues"]
    assert issues and all(i["elements"][0]["ifc_class"] == "IfcSpace" for i in issues)


def test_bms_points_duplicates_parsed_and_ede(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    points = tmp_path / "points.csv"
    points.write_text("name,object\nAHU1_SAT,AI:1\nAHU1_SAT,AI:2\nAHU1_RAT,AI:3\n", encoding="utf-16")
    out = tmp_path / "map.csv"
    pattern = r"^(?P<equip>AHU\d+)_(?P<point>[A-Z]+)$"
    assert bms.main([str(points), "--pattern", pattern, "-o", str(out)]) == 1
    status = [r["status"] for r in csv.DictReader(out.open(encoding="utf-8"))]
    assert status == ["duplicate-name", "duplicate-name", "parsed"]
    ede = tmp_path / "device.csv"
    ede.write_text(
        "# Proposal_Engineering-Data-Exchange - B.I.G.-EU\n"
        "PROJECT_NAME;Demo\n"
        "# keyname;device obj.-instance;object-name;object-type;object-instance;description\n"
        "k1;1001;AHU1_SAT;0;1;supply air temp\n"
        "k2;1001;AHU1_FAN;4;1;fan command\n",
        encoding="cp1252",
    )
    assert bms.main([str(ede), "--ede", "--pattern", pattern, "-o", str(out)]) == 0
    rows = {r["object-name"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}
    assert rows["AHU1_FAN"]["object_type_name"] == "binary-output" and rows["AHU1_SAT"]["point"] == "SAT"
    assert bms.main([str(points), "--ede", "--pattern", pattern]) == 2  # no EDE header


def test_twin_scoring(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    matrix = tmp_path / "m.csv"
    matrix.write_text(
        "criterion,weight_percent,must,a_score,b_score,c_score\n"
        "Fit,50,yes,4,5,5\n"
        "Openness,30,yes,4,2,4\n"
        "Cost,20,no,3,5,2\n",
        encoding="utf-8",
    )
    assert twin.main([str(matrix), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["ruled_out"] == {"b": ["Openness"]}  # 2 < 3 on a must
    assert r["leader"] == "c" and r["scores"]["c"] == pytest.approx(4.1)
    assert twin.main([str(matrix), "--swing", "20", "--format", "json"]) == 1  # c vs a flips
    assert json.loads(capsys.readouterr().out)["flips"]
    matrix.write_text("criterion,weight_percent,must,a_score\nFit,90,yes,4\n", encoding="utf-8")
    assert twin.main([str(matrix)]) == 2  # weights add up to 90
    shipped = Path("plugins/operations/skills/digital-twin-architecture/assets/platform-scoring.csv")
    assert twin.main([str(shipped)]) == 2  # the template is empty until scored


def test_ts_quality(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lines = ["point_id,timestamp,value"]
    for i in range(48):  # 15 min interval with a 3 h gap
        if 10 <= i < 22:
            continue
        lines.append(f"T1,2026-03-01T{i // 4:02d}:{i % 4 * 15:02d}:00Z,{20 + (i % 3) * 0.5}")
    for h in range(10):  # stuck for 9 h, local time without offset
        lines.append(f"T2,2026-03-01 {h:02d}:00:00,21.0")
    lines += ["T3,2026-03-01T00:00:00+01:00,80", "T3,2026-03-01T00:00:00+01:00,nan"]
    lines += [f"S1,2026-03-01T{h:02d}:00:00Z,{h % 2}" for h in range(12)]  # a binary status
    data = tmp_path / "ts.csv"
    data.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ranges = tmp_path / "r.csv"
    ranges.write_text("point_id,min,max\nT3,5,40\n", encoding="utf-8")
    assert ts.main([str(data), "--ranges", str(ranges), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)["points"]
    rules = {p: {f["rule"] for f in info["findings"]} for p, info in r.items()}
    # T3 starts at 00:00+01:00 = 23:00Z, so T1 starts 1 h (4 intervals) after the file does
    assert rules["T1"] == {"gap", "late-start"} and r["T1"]["interval_s"] == 900
    assert rules["T2"] == {"no-offset", "flatline"}
    assert {"duplicate-time", "non-numeric", "out-of-range"} <= rules["T3"]
    assert rules["S1"] == set() and r["S1"]["logging"] == "interval"
    assert ts.main([str(data), "--value-column", "v"]) == 2


def test_ppm_schedule(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reg = tmp_path / "reg.csv"
    reg.write_text(
        "asset,asset_type,safety,service,compliance,cost\n"
        + "".join(f"AHU-{i},AHU,2,3,2,2\n" for i in range(4))
        + "LIFT-1,Lift,5,4,5,3\nCH-1,Chiller,2,5,2,4\n",
        encoding="utf-8",
    )
    tasks = tmp_path / "tasks.csv"
    tasks.write_text(
        "asset_type,task,frequency,duration_h,trade,statutory,reference\n"
        "AHU,Filter change,P3M,2,HVAC,no,\n"
        "AHU,Coil clean,P2Y,4,HVAC,no,\n"
        "Lift,Thorough examination,P6M,3,Lift,yes,\n"
        "Lift,Daily check,P1D,0.2,Lift,no,\n",
        encoding="utf-8",
    )
    out = tmp_path / "plan.csv"
    assert ppm.main([str(reg), str(tasks), "-o", str(out), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    found = {(f["rule"], f["item"]) for f in r["findings"]}
    assert ("statutory-no-reference", "Lift: Thorough examination") in found
    assert ("bad-frequency", "Lift: Daily check") in found
    assert ("no-task", "Chiller") in found and ("critical-no-task", "CH-1") in found  # max(2,5,2,4) = 5
    visits = r["visits"]
    filters = [v for v in visits if v["task"] == "Filter change"]
    assert len(filters) == 4 * 4  # quarterly, 4 assets
    assert len({v["week"] for v in filters}) > 4  # start weeks levelled, not all in week 1
    assert len([v for v in visits if v["task"] == "Coil clean"]) == 2  # P2Y: half the assets this year
    assert r["per_trade"]["HVAC"]["hours"] == pytest.approx(16 * 2 + 2 * 4)
    assert len(out.read_text(encoding="utf-8").splitlines()) == len(visits) + 1
    assert (
        ppm.period_weeks("P1M") == pytest.approx(52 / 12)
        and ppm.period_weeks("P1Y") == 52
        and ppm.period_weeks("P1D") is None
    )
    assert ppm.main([str(reg), str(tmp_path / "none.csv")]) == 2


def test_brick_validate_keeps_own_results() -> None:
    sh = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    report = rdflib.Graph()
    for i, focus in enumerate(["urn:test:pump", "https://qudt.org/vocab/quantitykind/X"]):
        result = rdflib.BNode(f"r{i}")
        report.add((result, rdflib.RDF.type, sh.ValidationResult))
        report.add((result, sh.focusNode, rdflib.URIRef(focus)))
        report.add((result, sh.resultSeverity, sh.Violation))
        report.add((result, sh.resultMessage, rdflib.Literal("bad")))
    kept = brick_val.own_results(report, {"urn:test:pump"})
    assert [r["focus"] for r in kept] == ["urn:test:pump"] and kept[0]["severity"] == "Violation"
    assert brick_val.own_results(report, set(), "urn:test:")[0]["focus"] == "urn:test:pump"
    issues = brick_val.to_issues(kept, "b.ttl")
    assert (
        issues["issues"][0]["data"]["key"] == brick_val.to_issues(kept, "b.ttl")["issues"][0]["data"]["key"]
    )


def test_ifc_to_brick_skips_gfa_spaces_and_maps_kinds(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    level1 = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    for name, kind in (("GFA-L1", "GFA"), ("CAR-01", "PARKING")):
        space = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpace", name=name, predefined_type=kind)
        ifcopenshell.api.aggregate.assign_object(m, products=[space], relating_object=level1)
    m.write(str(path))
    mapping = tmp_path / "map.csv"
    mapping.write_text("ifc_class,brick_class\nIfcSpace.PARKING,rec:ParkingSpace\n", encoding="utf-8")
    ttl = tmp_path / "b.ttl"
    brick.main([str(path), str(ttl), "--namespace", "urn:test:", "--map", str(mapping)])
    g = rdflib.Graph().parse(ttl, format="turtle")
    names = {str(g.value(s, rdflib.RDFS.label)): s for s in g.subjects(rdflib.RDF.type, None)}
    assert "GFA-L1" not in names
    assert (names["CAR-01"], rdflib.RDF.type, REC.ParkingSpace) in g


def test_utilisation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spaces_csv = tmp_path / "spaces.csv"
    spaces_csv.write_text("space_id,capacity,type\nM1,10,Meeting\nM2,4,Meeting\nD1,,Desk\n", encoding="utf-8")
    obs = tmp_path / "obs.csv"
    obs.write_text(
        "space_id,start,end,count\n"
        "M1,2026-03-02T09:00,2026-03-02T11:00,2\n"  # 2 h at 20 %
        "M1,2026-03-02T11:00,2026-03-02T12:00,0\n"
        "M2,2026-03-02T09:00,2026-03-02T14:00,4\n"  # 5 h at 100 %
        "M2,2026-03-02T13:00,2026-03-02T15:00,3\n"  # overlaps
        "X9,2026-03-02T09:00,2026-03-02T10:00,1\n",
        encoding="utf-8",
    )
    assert util.main([str(obs), str(spaces_csv), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    assert r["available_hours"] == 10
    assert r["spaces"]["M1"]["frequency"] == pytest.approx(0.2) and r["spaces"]["M1"][
        "occupancy"
    ] == pytest.approx(0.2)
    assert r["spaces"]["M1"]["utilisation"] == pytest.approx(0.04)
    rules = {(f["rule"], f["space"]) for f in r["findings"]}
    assert {("no-capacity", "D1"), ("unknown-space", "X9"), ("overlap", "M2")} <= rules
    assert util.main([str(obs), str(tmp_path / "none.csv")]) == 2


def test_location_rule_is_the_same_in_three_scripts(sample_ifc_copy: Path) -> None:
    """asset_register, ifc_to_brick and cobie_extract each copy the location rule: keep them in step."""
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    pump1 = next(e for e in m.by_type("IfcPump") if e.Name == "PMP-01")
    space = next(s for s in m.by_type("IfcSpace") if s.Name == "L1-01")
    ifcopenshell.api.spatial.reference_structure(m, products=[pump1], relating_structure=space)
    for e in [*m.by_type("IfcFan"), *m.by_type("IfcPump")]:
        storey, room = assets.location(e)
        located = brick.location_of(e)
        cobie_space = cobie._spaces_of(e)
        assert (located.Name if located is not None else "") == (room or storey)
        assert cobie_space.split(",")[0] == room


# --- P0/P1 review fixes: COBie building scope/hand-fill, area-unit fallback, space type,
# --- utilisation denominator/timezone, P1M frequencies ---------------------------------


def test_cobie_extract_limits_rows_to_first_building(sample_ifc_copy: Path, tmp_path: Path) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    site = m.by_type("IfcSite")[0]
    b2 = ifcopenshell.api.root.create_entity(m, ifc_class="IfcBuilding", name="Building B")
    ifcopenshell.api.aggregate.assign_object(m, products=[b2], relating_object=site)
    level2 = ifcopenshell.api.root.create_entity(m, ifc_class="IfcBuildingStorey", name="B-L1")
    ifcopenshell.api.aggregate.assign_object(m, products=[level2], relating_object=b2)
    space2 = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpace", name="B-S1")
    ifcopenshell.api.aggregate.assign_object(m, products=[space2], relating_object=level2)
    fan2 = ifcopenshell.api.root.create_entity(m, ifc_class="IfcFan", name="B-FAN-01")
    ifcopenshell.api.spatial.assign_container(m, products=[fan2], relating_structure=space2)
    zone2 = ifcopenshell.api.system.add_system(m, ifc_class="IfcZone")
    zone2.Name = "B-ZONE"
    ifcopenshell.api.group.assign_group(m, products=[space2], group=zone2)
    system2 = ifcopenshell.api.system.add_system(m, ifc_class="IfcDistributionSystem")
    system2.Name = "B-SYS"
    ifcopenshell.api.system.assign_system(m, products=[fan2], system=system2)
    m.write(str(path))
    m = ifcopenshell.open(str(path))
    problems: list[dict] = []
    sheets = cobie.extract(m, "fm@example.com", ["IfcFan"], problems)
    names = lambda sheet: {r.get("Name") for r in sheets[sheet]}  # noqa: E731
    assert "FAN-01" in names("Component") and "B-FAN-01" not in names("Component")
    assert "L1-01" in names("Space") and "B-S1" not in names("Space")
    assert "B-L1" not in names("Floor")
    assert "B-ZONE" not in names("Zone") and "B-SYS" not in names("System")
    assert any("second IfcBuilding" in p["Problem"] for p in problems)


def test_cobie_main_exits_zero_when_only_hand_fill_gaps(
    sample_ifc_copy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    sheets: dict[str, list[dict]] = {name: [] for name in cobie.SHEETS}
    sheets["Contact"] = [{"Email": "fm@example.com", "Category": "", "Company": "", "Phone": ""}]
    monkeypatch.setattr(cobie, "extract", lambda *args, **kwargs: sheets)
    out = tmp_path / "cobie-clean"
    out.mkdir()
    assert cobie.main([str(sample_ifc_copy), "-o", str(out), "--format", "csv"]) == 0
    assert "0 model/data gap(s), 3 hand-fill" in capsys.readouterr().err
    assert {g["Problem"] for g in read_sheet(out, "Gaps")} == {cobie.HAND_FILL_PROBLEM}


def test_cobie_hand_fill_gaps_do_not_count_as_data_gaps() -> None:
    sheets: dict[str, list[dict]] = {name: [] for name in cobie.SHEETS}
    sheets["Contact"] = [{"Email": "fm@example.com"}]
    issues = cobie.gaps(sheets)
    assert {g["Field"] for g in issues} == {"Category", "Company", "Phone"}
    assert all(g["Problem"].startswith("hand-fill") for g in issues)
    assert cobie.data_gap_count(issues) == 0
    sheets["Floor"] = [{"Name": "L1"}]
    sheets["Space"] = [{"Name": "S1", "Category": "", "FloorName": "L1", "GrossArea": 10.0, "NetArea": 10.0}]
    issues = cobie.gaps(sheets)
    assert cobie.data_gap_count(issues) == 1
    assert any(g["Field"] == "Category" and g["Problem"] == "missing" for g in issues)


def no_area_unit_model(sample_ifc_mm: Path, tmp_path: Path) -> Path:
    """Millimetre lengths, no AREAUNIT, one space area given in the IFC SI default (m2)."""
    path = tmp_path / "no-area-unit.ifc"
    path.write_bytes(sample_ifc_mm.read_bytes())
    m = ifcopenshell.open(str(path))
    project = m.by_type("IfcProject")[0]
    project.UnitsInContext.Units = [
        u for u in project.UnitsInContext.Units if getattr(u, "UnitType", None) != "AREAUNIT"
    ]
    level = next(s for s in m.by_type("IfcBuildingStorey") if s.Name == "Level 1")
    space = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpace", name="S-50")
    ifcopenshell.api.aggregate.assign_object(m, products=[space], relating_object=level)
    qto = ifcopenshell.api.pset.add_qto(m, product=space, name="Qto_SpaceBaseQuantities")
    ifcopenshell.api.pset.edit_qto(m, qto=qto, properties={"NetFloorArea": 50.0})
    m.write(str(path))
    return path


def test_area_without_areaunit_uses_si_default(tmp_path: Path, sample_ifc_mm: Path) -> None:
    path = no_area_unit_model(sample_ifc_mm, tmp_path)
    assert spaces.area_scale(ifcopenshell.open(str(path))) == 1.0
    inv = spaces.inventory(path, None, None, "net")
    row = next(s for s in inv["spaces"] if s["Number"] == "S-50")
    assert row["Area_m2"] == pytest.approx(50.0)
    m = ifcopenshell.open(str(path))
    assert cobie.area_scale(m) == 1.0
    sheets = cobie.extract(m, "fm@example.com", ["IfcFan"])
    space = next(r for r in sheets["Space"] if r["Name"] == "S-50")
    assert float(space["NetArea"]) == pytest.approx(50.0)


def test_space_inventory_classification_from_space_type(sample_ifc_copy: Path) -> None:
    path = fm_model(sample_ifc_copy)
    m = ifcopenshell.open(str(path))
    space = next(s for s in m.by_type("IfcSpace") if s.Name == "L1-01")
    space_type = ifcopenshell.api.root.create_entity(m, ifc_class="IfcSpaceType", name="Office")
    cls = ifcopenshell.api.classification.add_classification(m, classification="Uniclass")
    ifcopenshell.api.classification.add_reference(
        m, products=[space_type], classification=cls, identification="SL_20_15", name="Offices"
    )
    ifcopenshell.api.type.assign_type(m, related_objects=[space], relating_type=space_type)
    m.write(str(path))
    inv = spaces.inventory(path, None, None, "net")
    row = next(s for s in inv["spaces"] if s["Number"] == "L1-01")
    assert row["Classification"] == "SL_20_15"
    assert not [f for f in inv["findings"] if f["rule"] == "no-classification" and "L1-01" in f["space"]]


def test_utilisation_per_space_dates_and_mixed_timezone(tmp_path: Path, capsys) -> None:
    spaces_csv = tmp_path / "spaces.csv"
    spaces_csv.write_text("space_id,capacity,type\nM1,10,Meeting\nM2,10,Meeting\n", encoding="utf-8")
    obs = tmp_path / "obs.csv"
    obs.write_text(
        "space_id,start,end,count\n"
        "M1,2026-03-02T09:00:00Z,2026-03-02T10:00:00Z,1\n"  # M1 observed on one date only
        "M2,2026-03-02T09:00:00Z,2026-03-02T10:00:00Z,1\n"
        "M2,2026-03-03T09:00:00Z,2026-03-03T10:00:00Z,1\n"
        "M1,2026-03-03T09:00:00,2026-03-03T10:00:00Z,1\n",  # naive start vs aware end
        encoding="utf-8",
    )
    assert util.main([str(obs), str(spaces_csv), "--format", "json"]) == 1
    r = json.loads(capsys.readouterr().out)
    # M1's 1 h is 1/10 h of its own observed date, not 1/20 h diluted by M2's second date.
    assert r["spaces"]["M1"]["available_hours"] == 10
    assert r["spaces"]["M1"]["frequency"] == pytest.approx(0.1)
    assert r["spaces"]["M2"]["available_hours"] == 20
    assert r["spaces"]["M2"]["frequency"] == pytest.approx(0.1)
    assert r["available_hours"] == 20
    assert any(f["rule"] == "bad-row" and f["space"] == "M1" for f in r["findings"])


def test_brick_skill_and_eval_report_ashrae_223_2026_published() -> None:
    root = Path(__file__).resolve().parents[1] / "plugins" / "operations" / "skills" / "brick-haystack"
    skill = (root / "SKILL.md").read_text(encoding="utf-8")
    evals = (root / "evals" / "evals.json").read_text(encoding="utf-8")
    assert "ANSI/ASHRAE Standard 223-2026" in skill
    assert "not published as of December 2026" not in skill
    assert "223-2026 is published" in evals
    assert "not yet published" not in evals


def test_ppm_monthly_is_twelve_visits_and_periods(tmp_path: Path, capsys) -> None:
    reg = tmp_path / "reg.csv"
    reg.write_text("asset,asset_type\nAHU-1,AHU\n", encoding="utf-8")
    tasks = tmp_path / "tasks.csv"
    tasks.write_text(
        "asset_type,task,frequency,duration_h,trade,statutory,reference\n"
        "AHU,Monthly filter,P1M,2,HVAC,no,\n"
        "AHU,Four-monthly,P4M,1,HVAC,no,\n",
        encoding="utf-8",
    )
    assert ppm.main([str(reg), str(tasks), "--format", "json"]) == 0
    r = json.loads(capsys.readouterr().out)
    monthly = [v for v in r["visits"] if v["task"] == "Monthly filter"]
    four = [v for v in r["visits"] if v["task"] == "Four-monthly"]
    assert len(monthly) == 12
    assert len({v["week"] for v in monthly}) == 12
    assert len(four) == 3  # 52 / (4*52/12) = 3; not 4 from a floating 3 x 17.33 = 51.99
    assert r["per_trade"]["HVAC"]["hours"] == pytest.approx(24.0 + 3.0)
    assert ppm.period_weeks("P1M") == pytest.approx(52 / 12)
    assert ppm.period_weeks("P4M") == pytest.approx(4 * 52 / 12)
    assert ppm.period_weeks("P1Y") == 52.0
    assert ppm.period_weeks("P1D") is None and ppm.period_weeks("P6D") is None
