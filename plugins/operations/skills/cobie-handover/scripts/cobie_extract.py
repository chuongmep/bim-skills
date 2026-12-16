# /// script
# requires-python = ">=3.10"
# dependencies = ["ifcopenshell>=0.8.4,<0.9", "openpyxl>=3.1"]
# ///
"""Extract COBie 2.4-shaped handover worksheets from IFC and list the missing values.

Sheets: Contact, Facility, Floor, Space, Zone, Type, Component, System, plus Gaps.
Column names and order follow COBie 2.4 (NBIMS-US V3). Lengths and areas are converted
from model units to metres and square metres. Durations (Pset_Warranty.WarrantyPeriod,
Pset_ServiceLife.ServiceLifeDuration) are ISO 8601 strings such as ``P5Y`` and are
converted to years; a plain number is read as seconds (IfcTimeMeasure). Values that cannot
be parsed are left blank and listed in Gaps.

Components are maintainable assets only (the list owned by the ``fm-asset-data`` skill,
plus doors, windows and furniture for COBie). Pipe, duct and cable segments, fittings and
ports are never components, even when a parent class such as IfcDistributionElement is
passed with ``--component-classes``.

This is a workbook to *review and complete* before handover, not a certified COBie export:
confirm the result with the appointing party's COBie checker.

Examples::

    uv run scripts/cobie_extract.py model.ifc -o cobie.xlsx --created-by fm@example.com
    uv run scripts/cobie_extract.py model.ifc -o cobie_csv/ --format csv
    uv run scripts/cobie_extract.py model.ifc -o cobie.xlsx --component-classes IfcDoor IfcFlowTerminal

Exit codes: 0 written with no gaps, 1 written with gaps, 2 usage or read error.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# Maintainable assets: same list as fm-asset-data/scripts/asset_register.py (fm-asset-data owns
# the definition), plus the architectural items COBie also registers.
MAINTAINABLE_CLASSES = [
    "IfcEnergyConversionDevice",
    "IfcFlowController",
    "IfcFlowMovingDevice",
    "IfcFlowStorageDevice",
    "IfcFlowTerminal",
    "IfcFlowTreatmentDevice",
    "IfcDistributionControlElement",
    "IfcTransportElement",
]
DEFAULT_COMPONENT_CLASSES = [*MAINTAINABLE_CLASSES, "IfcDoor", "IfcWindow", "IfcFurnishingElement"]
# Never components: runs of pipe/duct/cable, their fittings, and connection ports.
EXCLUDED_CLASSES = ("IfcFlowSegment", "IfcFlowFitting", "IfcDistributionPort")

EXT = ["ExtSystem", "ExtObject", "ExtIdentifier"]
SHEETS = {
    "Contact": [
        "Email",
        "CreatedBy",
        "CreatedOn",
        "Category",
        "Company",
        "Phone",
        *EXT,
        "Department",
        "OrganizationCode",
        "GivenName",
        "FamilyName",
        "Street",
        "PostalBox",
        "Town",
        "StateRegion",
        "PostalCode",
        "Country",
    ],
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
        "CurrencyUnit",
        "AreaMeasurement",
        "ExternalSystem",
        "ExternalProjectObject",
        "ExternalProjectIdentifier",
        "ExternalSiteObject",
        "ExternalSiteIdentifier",
        "ExternalFacilityObject",
        "ExternalFacilityIdentifier",
        "Description",
        "ProjectDescription",
        "SiteDescription",
        "Phase",
    ],
    "Floor": ["Name", "CreatedBy", "CreatedOn", "Category", *EXT, "Description", "Elevation", "Height"],
    "Space": [
        "Name",
        "CreatedBy",
        "CreatedOn",
        "Category",
        "FloorName",
        "Description",
        *EXT,
        "RoomTag",
        "UsableHeight",
        "GrossArea",
        "NetArea",
    ],
    "Zone": ["Name", "CreatedBy", "CreatedOn", "Category", "SpaceNames", *EXT, "Description"],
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
        *EXT,
        "ReplacementCost",
        "ExpectedLife",
        "DurationUnit",
        "WarrantyDescription",
        "NominalLength",
        "NominalWidth",
        "NominalHeight",
        "ModelReference",
        "Shape",
        "Size",
        "Color",
        "Finish",
        "Grade",
        "Material",
        "Constituents",
        "Features",
        "AccessibilityPerformance",
        "CodePerformance",
        "SustainabilityPerformance",
    ],
    "Component": [
        "Name",
        "CreatedBy",
        "CreatedOn",
        "TypeName",
        "Space",
        "Description",
        *EXT,
        "SerialNumber",
        "InstallationDate",
        "WarrantyStartDate",
        "TagNumber",
        "BarCode",
        "AssetIdentifier",
    ],
    "System": ["Name", "CreatedBy", "CreatedOn", "Category", "ComponentNames", *EXT, "Description"],
}
GAP_COLUMNS = ["Sheet", "Name", "Field", "Problem", "ExtIdentifier"]
# Fields that a COBie checker treats as required: empty values are reported.
REQUIRED = {
    "Contact": ["Category", "Company", "Phone"],
    "Space": ["Category", "FloorName"],
    "Type": ["Category", "Manufacturer", "ModelNumber"],
    "Component": ["TypeName", "Space", "SerialNumber"],
}
# Sheets whose Name must be unique.
UNIQUE = ["Floor", "Space", "Zone", "Type", "Component", "System"]
SECONDS_PER_YEAR = 365.25 * 86400


def _category(element) -> str:
    import ifcopenshell.util.classification as uc
    import ifcopenshell.util.element as ue

    refs = uc.get_references(element)
    if not refs:
        element_type = ue.get_type(element)
        refs = uc.get_references(element_type) if element_type else set()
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


def area_scale(model, length_scale: float) -> float:
    """Factor from model area units to m2. An SI prefix applies to the metre, so MILLI = mm2."""
    import ifcopenshell.util.unit as uu

    project = (model.by_type("IfcProject") or [None])[0]
    context = getattr(project, "UnitsInContext", None)
    unit = next(
        (u for u in (context.Units if context else []) if getattr(u, "UnitType", None) == "AREAUNIT"), None
    )
    if unit is None:
        return length_scale**2
    if unit.is_a("IfcSIUnit"):
        return uu.get_prefix_multiplier(unit.Prefix) ** 2
    return uu.calculate_unit_scale(model, "AREAUNIT")


def _measure(psets: dict, factor: float, *candidates: str) -> float | str:
    """First quantity found, converted to SI units with ``factor`` (blank if none)."""
    value = _prop(psets, *candidates)
    try:
        return round(float(value) * factor, 3)
    except ValueError:
        return value


_ISO = re.compile(
    r"^P(?:(?P<Y>[\d.]+)Y)?(?:(?P<M>[\d.]+)M)?(?:(?P<W>[\d.]+)W)?(?:(?P<D>[\d.]+)D)?"
    r"(?:T(?:(?P<h>[\d.]+)H)?(?:(?P<m>[\d.]+)M)?(?:(?P<s>[\d.]+)S)?)?$"
)


def duration_years(value) -> float | None:
    """ISO 8601 duration (``P5Y``, ``P18M``, ``P2Y6M``, ``P365D``) or seconds -> years."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return round(value / SECONDS_PER_YEAR, 2)
    match = _ISO.match(str(value).strip().upper())
    if not match or str(value).strip().upper() in ("P", "PT"):
        return None
    n = {k: float(v) if v else 0.0 for k, v in match.groupdict().items()}
    days = n["W"] * 7 + n["D"] + (n["h"] * 3600 + n["m"] * 60 + n["s"]) / 86400
    return round(n["Y"] + n["M"] / 12 + days / 365.25, 2)


def _spaces_of(element) -> str:
    """Space names that contain or reference the element (comma separated, as COBie allows)."""
    import ifcopenshell.util.element as ue

    spaces = []
    container = ue.get_container(element)
    if container is not None and container.is_a("IfcSpace"):
        spaces.append(container)
    spaces += [s for s in ue.get_referenced_structures(element) if s.is_a("IfcSpace")]
    names = dict.fromkeys(s.Name or s.GlobalId for s in spaces)
    return ",".join(names)


def _currency(model) -> str:
    project = (model.by_type("IfcProject") or [None])[0]
    context = getattr(project, "UnitsInContext", None)
    for unit in context.Units if context else []:
        if unit.is_a("IfcMonetaryUnit"):
            return str(unit.Currency)
    return ""


def extract(
    model, created_by: str, component_classes: list[str], problems: list[dict] | None = None
) -> dict[str, list[dict]]:
    """COBie sheets as lists of rows. Values present but unusable are appended to ``problems``."""
    import ifcopenshell.util.element as ue
    import ifcopenshell.util.unit as uu

    created_on = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    base = {"CreatedBy": created_by, "CreatedOn": created_on}
    scale = uu.calculate_unit_scale(model)
    a_scale = area_scale(model, scale)
    authoring = getattr(model.header.file_name, "originating_system", "") or ""
    sheets: dict[str, list[dict]] = {name: [] for name in SHEETS}
    if problems is None:
        problems = []  # values present but unusable

    def ext(entity) -> dict:
        return {"ExtSystem": authoring, "ExtObject": entity.is_a(), "ExtIdentifier": entity.GlobalId}

    project = (model.by_type("IfcProject") or [None])[0]
    building = (model.by_type("IfcBuilding") or [None])[0]
    site = (model.by_type("IfcSite") or [None])[0]
    if building is not None:
        sheets["Facility"].append(
            {
                **base,
                "Name": building.Name,
                "Category": _category(building),
                "ProjectName": getattr(project, "Name", "") or "",
                "SiteName": getattr(site, "Name", "") or "",
                "LinearUnits": "metres",
                "AreaUnits": "square metres",
                "VolumeUnits": "cubic metres",
                "CurrencyUnit": _currency(model),
                "AreaMeasurement": _prop(ue.get_psets(building), "COBie_Facility.AreaMeasurement"),
                "ExternalSystem": authoring,
                "ExternalProjectObject": "IfcProject" if project else "",
                "ExternalProjectIdentifier": getattr(project, "GlobalId", "") or "",
                "ExternalSiteObject": "IfcSite" if site else "",
                "ExternalSiteIdentifier": getattr(site, "GlobalId", "") or "",
                "ExternalFacilityObject": "IfcBuilding",
                "ExternalFacilityIdentifier": building.GlobalId,
                "Description": building.Description or building.LongName or building.Name,
                "ProjectDescription": getattr(project, "Description", "") or "",
                "SiteDescription": getattr(site, "Description", "") or "",
                "Phase": getattr(project, "Phase", "") or "",
            }
        )

    for storey in sorted(model.by_type("IfcBuildingStorey"), key=lambda s: s.Elevation or 0.0):
        psets = ue.get_psets(storey)
        sheets["Floor"].append(
            {
                **base,
                **ext(storey),
                "Name": storey.Name,
                "Category": _category(storey) or "Floor",
                "Description": storey.Description or storey.LongName or storey.Name,
                "Elevation": round((storey.Elevation or 0.0) * scale, 3),
                "Height": _measure(psets, scale, "Qto_BuildingStoreyBaseQuantities.GrossHeight"),
            }
        )

    for space in model.by_type("IfcSpace"):
        psets = ue.get_psets(space)
        parent = ue.get_aggregate(space)
        sheets["Space"].append(
            {
                **base,
                **ext(space),
                "Name": space.Name,
                "Category": _category(space),
                "FloorName": getattr(parent, "Name", "") or "",
                "Description": space.LongName or space.Description or "",
                "RoomTag": _prop(psets, "Pset_SpaceCommon.Reference"),
                "UsableHeight": _measure(
                    psets,
                    scale,
                    "Qto_SpaceBaseQuantities.FinishCeilingHeight",
                    "Qto_SpaceBaseQuantities.Height",
                ),
                "GrossArea": _measure(psets, a_scale, "Qto_SpaceBaseQuantities.GrossFloorArea"),
                "NetArea": _measure(psets, a_scale, "Qto_SpaceBaseQuantities.NetFloorArea"),
            }
        )

    for zone in model.by_type("IfcZone"):
        members = [o for rel in zone.IsGroupedBy or [] for o in rel.RelatedObjects if o.is_a("IfcSpace")]
        sheets["Zone"].append(
            {
                **base,
                **ext(zone),
                "Name": zone.Name,
                "Category": _category(zone) or (getattr(zone, "ObjectType", "") or ""),
                "SpaceNames": ",".join(dict.fromkeys(s.Name or s.GlobalId for s in members)),
                "Description": zone.Description or zone.Name,
            }
        )

    components = []
    for ifc_class in component_classes:
        try:
            components += model.by_type(ifc_class)
        except RuntimeError:
            print(f"warning: {ifc_class} is not in schema {model.schema}", file=sys.stderr)
    components = [c for c in components if not any(c.is_a(x) for x in EXCLUDED_CLASSES)]
    components = sorted({c.id(): c for c in components}.values(), key=lambda c: (c.is_a(), c.Name or ""))

    def years(row: dict, field: str, raw) -> float | str:
        value = duration_years(raw)
        if value is None and raw not in (None, ""):
            problems.append({**row, "Field": field, "Problem": f"cannot read duration {raw!r}"})
        return "" if value is None else value

    seen_types: dict[int, str] = {}
    contacts: list[str] = [created_by]
    for component in components:
        element_type = ue.get_type(component)
        if element_type is not None and element_type.id() not in seen_types:
            psets = ue.get_psets(element_type)
            seen_types[element_type.id()] = element_type.Name
            ref = {"Sheet": "Type", "Name": element_type.Name, "ExtIdentifier": element_type.GlobalId}
            guarantor = _prop(psets, "COBie_Warranty.WarrantyGuarantorParts", "Pset_Warranty.PointOfContact")
            labor = _prop(psets, "COBie_Warranty.WarrantyGuarantorLabor")
            for field, value in (("WarrantyGuarantorParts", guarantor), ("WarrantyGuarantorLabor", labor)):
                if value and "@" not in value:
                    problems.append({**ref, "Field": field, "Problem": "not an e-mail on the Contact sheet"})
                elif value:
                    contacts.append(value)
            warranty = psets.get("COBie_Warranty", {}).get("WarrantyDurationParts") or psets.get(
                "Pset_Warranty", {}
            ).get("WarrantyPeriod")
            sheets["Type"].append(
                {
                    **base,
                    **ext(element_type),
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
                    "WarrantyGuarantorParts": guarantor,
                    "WarrantyDurationParts": years(ref, "WarrantyDurationParts", warranty),
                    "WarrantyGuarantorLabor": labor,
                    "WarrantyDurationLabor": years(
                        ref,
                        "WarrantyDurationLabor",
                        psets.get("COBie_Warranty", {}).get("WarrantyDurationLabor"),
                    ),
                    "WarrantyDurationUnit": "year",
                    "ReplacementCost": _prop(psets, "COBie_EconomicImpactValues.ReplacementCost"),
                    "ExpectedLife": years(
                        ref, "ExpectedLife", psets.get("Pset_ServiceLife", {}).get("ServiceLifeDuration")
                    ),
                    "DurationUnit": "year",
                    "WarrantyDescription": _prop(
                        psets, "COBie_Warranty.WarrantyDescription", "Pset_Warranty.WarrantyContent"
                    ),
                    "ModelReference": _prop(psets, "Pset_ManufacturerTypeInformation.ModelReference"),
                }
            )
        psets = ue.get_psets(component)
        sheets["Component"].append(
            {
                **base,
                **ext(component),
                "Name": component.Name or f"{component.is_a()}-{component.id()}",
                "TypeName": seen_types.get(element_type.id(), "") if element_type is not None else "",
                "Space": _spaces_of(component),
                "Description": component.Description or component.Name or "",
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

    component_ids = {c.id(): c for c in components}
    for system in model.by_type("IfcSystem"):
        if system.is_a("IfcZone") or system.is_a("IfcStructuralAnalysisModel"):
            continue
        members = [
            o for rel in system.IsGroupedBy or [] for o in rel.RelatedObjects if o.id() in component_ids
        ]
        sheets["System"].append(
            {
                **base,
                **ext(system),
                "Name": system.Name,
                "Category": _category(system) or (getattr(system, "ObjectType", "") or ""),
                "ComponentNames": ",".join(dict.fromkeys(m.Name or m.GlobalId for m in members)),
                "Description": system.Description or system.Name,
            }
        )

    for email in dict.fromkeys(contacts):
        sheets["Contact"].append({**base, "Email": email})
    return sheets


def gaps(sheets: dict[str, list[dict]], problems: list[dict] | None = None) -> list[dict]:
    rows = []
    for sheet, fields in REQUIRED.items():
        for row in sheets[sheet]:
            for field in fields:
                if row.get(field) in (None, ""):
                    rows.append(
                        {
                            "Sheet": sheet,
                            "Name": row.get("Name") or row.get("Email"),
                            "Field": field,
                            "Problem": "missing",
                            "ExtIdentifier": row.get("ExtIdentifier", ""),
                        }
                    )
    for sheet in UNIQUE:
        for name, n in Counter(r.get("Name") for r in sheets[sheet]).items():
            if n > 1:
                rows.append(
                    {"Sheet": sheet, "Name": name, "Field": "Name", "Problem": f"duplicate ({n} rows)"}
                )
    return rows + list(problems or [])


def write_xlsx(sheets: dict[str, list[dict]], issues: list[dict], path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    workbook = Workbook()
    workbook.remove(workbook.active)
    header_fill = PatternFill("solid", fgColor="FFF2CC")
    for name, columns in [*SHEETS.items(), ("Gaps", GAP_COLUMNS)]:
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
    for name, columns in [*SHEETS.items(), ("Gaps", GAP_COLUMNS)]:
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
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.ifc.is_file():
        print(f"error: {args.ifc} not found", file=sys.stderr)
        return 2
    if args.ifc.suffix.lower() == ".ifc":
        with args.ifc.open("rb") as fh:
            if not fh.read(64).lstrip().startswith(b"ISO-10303-21"):
                print(f"error: {args.ifc} is not an IFC-SPF file", file=sys.stderr)
                return 2
    try:
        import ifcopenshell

        model = ifcopenshell.open(str(args.ifc))
        problems: list[dict] = []
        sheets = extract(model, args.created_by, args.component_classes, problems)
    except Exception as exc:  # unreadable IFC
        print(f"error: cannot read {args.ifc}: {exc}", file=sys.stderr)
        return 2
    issues = gaps(sheets, problems)
    try:
        if args.format == "csv":
            write_csv(sheets, issues, args.output)
        else:
            write_xlsx(sheets, issues, args.output)
    except OSError as exc:
        print(f"error: cannot write {args.output}: {exc}", file=sys.stderr)
        return 2
    counts = ", ".join(f"{name}: {len(rows)}" for name, rows in sheets.items())
    print(f"wrote {args.output} ({counts}; {len(issues)} gap(s))", file=sys.stderr)
    if not sheets["Component"]:
        print("warning: no components matched the component classes", file=sys.stderr)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
