# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4", "openpyxl>=3.1"]
# ///
"""Extract COBie-style handover worksheets (Facility, Floor, Space, Type, Component) from IFC.

Lengths and areas are converted from model units to metres and square metres.

This produces a COBie 2.4-shaped workbook to *review and complete* the asset data
before handover. It is not a certified COBie export: confirm the result with the
appointing party's COBie checker before you submit it.

Examples::

    uv run scripts/cobie_extract.py model.ifc -o cobie.xlsx --created-by fm@example.com
    uv run scripts/cobie_extract.py model.ifc -o cobie_csv/ --format csv
    uv run scripts/cobie_extract.py model.ifc -o cobie.xlsx --component-classes IfcDoor IfcFlowTerminal
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

import ifcopenshell
import ifcopenshell.util.classification
import ifcopenshell.util.element
import ifcopenshell.util.unit

# Maintainable assets. Walls, slabs and other fabric are not COBie components by default.
DEFAULT_COMPONENT_CLASSES = [
    "IfcDistributionElement",
    "IfcDoor",
    "IfcWindow",
    "IfcFurnishingElement",
    "IfcTransportElement",
]

SHEETS = {
    "Facility": [
        "Name",
        "CreatedBy",
        "CreatedOn",
        "Category",
        "ProjectName",
        "SiteName",
        "LinearUnits",
        "AreaUnits",
        "VolumeUnits",
        "ExternalSystem",
        "ExternalObject",
        "ExternalIdentifier",
        "Description",
    ],
    "Floor": [
        "Name",
        "CreatedBy",
        "CreatedOn",
        "Category",
        "ExtSystem",
        "ExtObject",
        "ExtIdentifier",
        "Description",
        "Elevation",
        "Height",
    ],
    "Space": [
        "Name",
        "CreatedBy",
        "CreatedOn",
        "Category",
        "FloorName",
        "Description",
        "ExtSystem",
        "ExtObject",
        "ExtIdentifier",
        "RoomTag",
        "UsableHeight",
        "GrossArea",
        "NetArea",
    ],
    "Type": [
        "Name",
        "CreatedBy",
        "CreatedOn",
        "Category",
        "Description",
        "AssetType",
        "Manufacturer",
        "ModelNumber",
        "WarrantyGuarantorParts",
        "WarrantyDurationParts",
        "WarrantyGuarantorLabor",
        "WarrantyDurationLabor",
        "WarrantyDurationUnit",
        "ExtSystem",
        "ExtObject",
        "ExtIdentifier",
        "ReplacementCost",
        "ExpectedLife",
        "DurationUnit",
        "NominalLength",
        "NominalWidth",
        "NominalHeight",
        "ModelReference",
    ],
    "Component": [
        "Name",
        "CreatedBy",
        "CreatedOn",
        "TypeName",
        "Space",
        "Description",
        "ExtSystem",
        "ExtObject",
        "ExtIdentifier",
        "SerialNumber",
        "InstallationDate",
        "WarrantyStartDate",
        "TagNumber",
        "BarCode",
        "AssetIdentifier",
    ],
}
# Fields that a COBie checker treats as required: empty values are reported.
REQUIRED = {
    "Space": ["Category", "FloorName"],
    "Type": ["Category", "Manufacturer", "ModelNumber"],
    "Component": ["TypeName", "Space", "SerialNumber"],
}


def _category(element) -> str:
    refs = ifcopenshell.util.classification.get_references(element)
    if not refs:
        element_type = ifcopenshell.util.element.get_type(element)
        refs = ifcopenshell.util.classification.get_references(element_type) if element_type else set()
    for ref in refs:
        code = getattr(ref, "Identification", None) or getattr(ref, "ItemReference", None)
        if code:
            return f"{code}: {ref.Name}" if ref.Name else code
    return ""


def _prop(psets: dict, *candidates: str) -> str:
    for candidate in candidates:
        pset, _, name = candidate.partition(".")
        value = psets.get(pset, {}).get(name)
        if value not in (None, ""):
            return str(value)
    return ""


def _area_scale(model: ifcopenshell.file, length_scale: float) -> float:
    """Factor from model area units to square metres (length scale squared if none is declared)."""
    project = (model.by_type("IfcProject") or [None])[0]
    context = getattr(project, "UnitsInContext", None)
    unit = next(
        (u for u in (context.Units if context else []) if getattr(u, "UnitType", None) == "AREAUNIT"), None
    )
    if unit is None:
        return length_scale**2
    if unit.is_a("IfcSIUnit"):  # the prefix applies to the metre, so it is squared
        return ifcopenshell.util.unit.get_prefix_multiplier(unit.Prefix) ** 2
    return ifcopenshell.util.unit.calculate_unit_scale(model, "AREAUNIT")


def _measure(psets: dict, factor: float, *candidates: str) -> float | str:
    """First quantity found, converted to SI units with ``factor`` (blank if none)."""
    value = _prop(psets, *candidates)
    try:
        return round(float(value) * factor, 3)
    except ValueError:
        return value


def _space_of(element) -> str:
    container = ifcopenshell.util.element.get_container(element)
    return container.Name if container is not None and container.is_a("IfcSpace") else ""


def extract(model: ifcopenshell.file, created_by: str, component_classes: list[str]) -> dict[str, list[dict]]:
    created_on = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    base = {"CreatedBy": created_by, "CreatedOn": created_on}
    scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    area_scale = _area_scale(model, scale)
    authoring = getattr(model.header.file_name, "originating_system", "") or ""
    sheets: dict[str, list[dict]] = {name: [] for name in SHEETS}

    project = (model.by_type("IfcProject") or [None])[0]
    building = (model.by_type("IfcBuilding") or [None])[0]
    site = (model.by_type("IfcSite") or [None])[0]
    if building is not None:
        sheets["Facility"].append(
            {
                **base,
                "Name": building.Name,
                "Category": _category(building),
                "ProjectName": getattr(project, "Name", ""),
                "SiteName": getattr(site, "Name", ""),
                "LinearUnits": "metres",
                "AreaUnits": "square metres",
                "VolumeUnits": "cubic metres",
                "ExternalSystem": authoring,
                "ExternalObject": "IfcBuilding",
                "ExternalIdentifier": building.GlobalId,
                "Description": building.Description or building.Name,
            }
        )

    for storey in sorted(model.by_type("IfcBuildingStorey"), key=lambda s: s.Elevation or 0.0):
        psets = ifcopenshell.util.element.get_psets(storey)
        sheets["Floor"].append(
            {
                **base,
                "Name": storey.Name,
                "Category": _category(storey) or "Floor",
                "ExtSystem": authoring,
                "ExtObject": "IfcBuildingStorey",
                "ExtIdentifier": storey.GlobalId,
                "Description": storey.Description or storey.LongName or storey.Name,
                "Elevation": round((storey.Elevation or 0.0) * scale, 3),
                "Height": _measure(psets, scale, "Qto_BuildingStoreyBaseQuantities.GrossHeight"),
            }
        )

    for space in model.by_type("IfcSpace"):
        psets = ifcopenshell.util.element.get_psets(space)
        parent = ifcopenshell.util.element.get_aggregate(space)
        sheets["Space"].append(
            {
                **base,
                "Name": space.Name,
                "Category": _category(space),
                "FloorName": getattr(parent, "Name", ""),
                "Description": space.LongName or space.Description or "",
                "ExtSystem": authoring,
                "ExtObject": "IfcSpace",
                "ExtIdentifier": space.GlobalId,
                "RoomTag": _prop(psets, "Pset_SpaceCommon.Reference"),
                "UsableHeight": _measure(
                    psets,
                    scale,
                    "Qto_SpaceBaseQuantities.FinishCeilingHeight",
                    "Qto_SpaceBaseQuantities.Height",
                ),
                "GrossArea": _measure(psets, area_scale, "Qto_SpaceBaseQuantities.GrossFloorArea"),
                "NetArea": _measure(psets, area_scale, "Qto_SpaceBaseQuantities.NetFloorArea"),
            }
        )

    components = []
    for ifc_class in component_classes:
        try:
            components += model.by_type(ifc_class)
        except RuntimeError:
            print(f"warning: {ifc_class} is not in schema {model.schema}", file=sys.stderr)
    components = sorted({c.id(): c for c in components}.values(), key=lambda c: (c.is_a(), c.Name or ""))

    seen_types: dict[int, str] = {}
    for component in components:
        element_type = ifcopenshell.util.element.get_type(component)
        if element_type is not None and element_type.id() not in seen_types:
            psets = ifcopenshell.util.element.get_psets(element_type)
            seen_types[element_type.id()] = element_type.Name
            sheets["Type"].append(
                {
                    **base,
                    "Name": element_type.Name,
                    "Category": _category(element_type),
                    "Description": element_type.Description or element_type.Name,
                    "AssetType": _prop(psets, "COBie_Asset.AssetType") or "Fixed",
                    "Manufacturer": _prop(psets, "Pset_ManufacturerTypeInformation.Manufacturer"),
                    "ModelNumber": _prop(
                        psets,
                        "Pset_ManufacturerTypeInformation.ModelLabel",
                        "Pset_ManufacturerTypeInformation.ModelReference",
                    ),
                    "WarrantyGuarantorParts": _prop(psets, "Pset_Warranty.WarrantyIdentifier"),
                    "WarrantyDurationParts": _prop(psets, "Pset_Warranty.WarrantyPeriod"),
                    "WarrantyDurationUnit": "year",
                    "ExtSystem": authoring,
                    "ExtObject": element_type.is_a(),
                    "ExtIdentifier": element_type.GlobalId,
                    "ReplacementCost": _prop(psets, "COBie_EconomicImpactValues.ReplacementCost"),
                    "ExpectedLife": _prop(psets, "Pset_ServiceLife.ServiceLifeDuration"),
                    "DurationUnit": "year",
                    "ModelReference": _prop(psets, "Pset_ManufacturerTypeInformation.ModelReference"),
                }
            )
        psets = ifcopenshell.util.element.get_psets(component)
        sheets["Component"].append(
            {
                **base,
                "Name": component.Name or f"{component.is_a()}-{component.id()}",
                "TypeName": seen_types.get(element_type.id(), "") if element_type is not None else "",
                "Space": _space_of(component),
                "Description": component.Description or component.Name or "",
                "ExtSystem": authoring,
                "ExtObject": component.is_a(),
                "ExtIdentifier": component.GlobalId,
                "SerialNumber": _prop(psets, "Pset_ManufacturerOccurrence.SerialNumber"),
                "InstallationDate": _prop(
                    psets, "COBie_Component.InstallationDate", "Pset_ConstructionOccurence.InstallationDate"
                ),
                "WarrantyStartDate": _prop(psets, "Pset_Warranty.WarrantyStartDate"),
                "TagNumber": getattr(component, "Tag", "") or "",
                "BarCode": _prop(psets, "Pset_ManufacturerOccurrence.BarCode"),
                "AssetIdentifier": _prop(psets, "Pset_ManufacturerOccurrence.AssetIdentifier"),
            }
        )
    return sheets


def gaps(sheets: dict[str, list[dict]]) -> list[dict]:
    rows = []
    for sheet, fields in REQUIRED.items():
        for row in sheets[sheet]:
            for field in fields:
                if row.get(field) in (None, ""):
                    rows.append(
                        {
                            "Sheet": sheet,
                            "Name": row.get("Name"),
                            "Field": field,
                            "ExtIdentifier": row.get("ExtIdentifier", ""),
                        }
                    )
    return rows


def write_xlsx(sheets: dict[str, list[dict]], issues: list[dict], path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    workbook = Workbook()
    workbook.remove(workbook.active)
    header_fill = PatternFill("solid", fgColor="FFF2CC")
    for name, columns in [*SHEETS.items(), ("Gaps", ["Sheet", "Name", "Field", "ExtIdentifier"])]:
        sheet = workbook.create_sheet(name)
        sheet.append(columns)
        for cell in sheet[1]:
            cell.font, cell.fill = Font(bold=True), header_fill
        for row in issues if name == "Gaps" else sheets[name]:
            sheet.append([row.get(c, "") for c in columns])
        sheet.freeze_panes = "A2"
        for i, column in enumerate(columns, start=1):
            sheet.column_dimensions[sheet.cell(1, i).column_letter].width = max(12, min(40, len(column) + 4))
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)


def write_csv(sheets: dict[str, list[dict]], issues: list[dict], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, columns in [*SHEETS.items(), ("Gaps", ["Sheet", "Name", "Field", "ExtIdentifier"])]:
        with (folder / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(issues if name == "Gaps" else sheets[name])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ifc", type=Path)
    parser.add_argument(
        "-o", "--output", type=Path, required=True, help=".xlsx file, or a folder with --format csv"
    )
    parser.add_argument("--format", choices=["xlsx", "csv"], default="xlsx")
    parser.add_argument(
        "--created-by", default="info-manager@example.com", help="CreatedBy e-mail for every row"
    )
    parser.add_argument(
        "--component-classes", nargs="+", default=DEFAULT_COMPONENT_CLASSES, metavar="IFCCLASS"
    )
    args = parser.parse_args(argv)
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    model = ifcopenshell.open(str(args.ifc))
    sheets = extract(model, args.created_by, args.component_classes)
    issues = gaps(sheets)
    if args.format == "csv":
        write_csv(sheets, issues, args.output)
    else:
        write_xlsx(sheets, issues, args.output)
    counts = ", ".join(f"{name}: {len(rows)}" for name, rows in sheets.items())
    print(f"wrote {args.output} ({counts}; {len(issues)} required value(s) missing)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
