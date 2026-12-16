# Standard properties most often asked for

Names are exact (case-sensitive) and come from the buildingSMART IFC4 property set
definitions. Use these before you invent a custom property.

| Need | Property | Data type |
|---|---|---|
| Internal or external | `Pset_<Element>Common.IsExternal` (Wall, Slab, Door, Window, Roof, Column, Beam, Covering...) | IfcBoolean |
| Load bearing | `Pset_<Element>Common.LoadBearing` | IfcBoolean |
| Fire resistance | `Pset_<Element>Common.FireRating` | IfcLabel (e.g. `REI 60`, `EI 30`, `2HR`) |
| Acoustic rating | `Pset_<Element>Common.AcousticRating` | IfcLabel |
| Thermal transmittance (U-value) | `Pset_<Element>Common.ThermalTransmittance` | IfcThermalTransmittanceMeasure (W/(m²·K)) |
| Type reference / mark | `Pset_<Element>Common.Reference` | IfcIdentifier |
| Status (new, existing, demolish) | `Pset_<Element>Common.Status` | IfcLabel (`NEW`, `EXISTING`, `DEMOLISH`, `TEMPORARY`) |
| Combustible | `Pset_<Element>Common.Combustible` | IfcBoolean |
| Surface spread of flame | `Pset_<Element>Common.SurfaceSpreadOfFlame` | IfcLabel |
| Door/window security, handicap access | `Pset_DoorCommon.SecurityRating`, `Pset_DoorCommon.HandicapAccessible` | IfcLabel, IfcBoolean |
| Space occupancy | `Pset_SpaceOccupancyRequirements.OccupancyType`, `.OccupancyNumber` | IfcLabel, IfcCountMeasure |
| Space category | IFC2X3: `Pset_SpaceCommon.Category`; IFC4/IFC4X3 dropped it, use `IfcSpace.ObjectType` or a classification reference | IfcLabel |
| Manufacturer | `Pset_ManufacturerTypeInformation.Manufacturer`, `.ModelReference`, `.ModelLabel` | IfcLabel |
| Serial number, barcode | `Pset_ManufacturerOccurrence.SerialNumber`, `.BarCode` | IfcIdentifier |
| Warranty | `Pset_Warranty.WarrantyPeriod`, `.WarrantyStartDate`, `.WarrantyIdentifier` | IfcDuration, IfcDate, IfcIdentifier |
| Service life | `Pset_ServiceLife.ServiceLifeDuration` | IfcDuration |
| Concrete strength | `Pset_ConcreteElementGeneral.StrengthClass`, `.ExposureClass` | IfcLabel |
| Storey above ground | `Pset_BuildingStoreyCommon.AboveGround`, `.EntranceLevel` | IfcLogical, IfcBoolean |
| Building gross area / year | `Pset_BuildingCommon.GrossPlannedArea`, `.YearOfConstruction` | IfcAreaMeasure, IfcLabel |

## Base quantities

| Element | Quantity set | Common quantities |
|---|---|---|
| Wall | `Qto_WallBaseQuantities` | `Length`, `Height`, `Width`, `GrossSideArea`, `NetSideArea`, `GrossVolume`, `NetVolume` |
| Slab | `Qto_SlabBaseQuantities` | `Width` (thickness), `Perimeter`, `GrossArea`, `NetArea`, `GrossVolume`, `NetVolume` |
| Column / Beam | `Qto_ColumnBaseQuantities` / `Qto_BeamBaseQuantities` | `Length`, `CrossSectionArea`, `OuterSurfaceArea`, `GrossVolume`, `NetVolume` |
| Door / Window | `Qto_DoorBaseQuantities` / `Qto_WindowBaseQuantities` | `Width`, `Height`, `Area` |
| Space | `Qto_SpaceBaseQuantities` | `Height`, `FinishCeilingHeight`, `GrossFloorArea`, `NetFloorArea`, `GrossVolume` |
| Duct / Pipe | `Qto_DuctSegmentBaseQuantities` / `Qto_PipeSegmentBaseQuantities` | `Length`, `GrossCrossSectionArea`, `OuterSurfaceArea` |

Quantities are only as good as the exporter. For a reliable takeoff, recompute them from
geometry (Bonsai: *Quantity Take-off > Calculate*, or `ifcopenshell.util.shape`).
