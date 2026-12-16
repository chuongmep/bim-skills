# Which IFC class? (IFC4 / IFC4X3)

Pick the most specific class, then set `PredefinedType`. Values below are the common
ones, not the full enumerations. Check the schema documentation for the rest.

## Architecture and structure

| Element | Class | Useful `PredefinedType` values | Type class |
|---|---|---|---|
| Wall, partition, parapet | `IfcWall` | `STANDARD`, `PARTITIONING`, `SHEAR`, `PARAPET`, `SOLIDWALL`, `PLUMBINGWALL` | `IfcWallType` |
| Curtain wall (assembly) | `IfcCurtainWall` + parts `IfcPlate`, `IfcMember` | `MULLION` (IfcMember), `CURTAIN_PANEL` (IfcPlate) | `IfcCurtainWallType` |
| Floor, roof slab, landing | `IfcSlab` | `FLOOR`, `ROOF`, `LANDING`, `BASESLAB` | `IfcSlabType` |
| Roof (assembly) | `IfcRoof` aggregating `IfcSlab` | `FLAT_ROOF`, `GABLE_ROOF`, `HIP_ROOF` | `IfcRoofType` |
| Column | `IfcColumn` | `COLUMN`, `PILASTER` | `IfcColumnType` |
| Beam, lintel | `IfcBeam` | `BEAM`, `LINTEL`, `JOIST`, `SPANDREL` | `IfcBeamType` |
| Door | `IfcDoor` | `DOOR`, `GATE`, `TRAPDOOR` | `IfcDoorType` |
| Window, skylight | `IfcWindow` | `WINDOW`, `SKYLIGHT`, `LIGHTDOME` | `IfcWindowType` |
| Stair, flight | `IfcStair`, `IfcStairFlight` | `STRAIGHT_RUN_STAIR`, `HALF_TURN_STAIR` | `IfcStairType` |
| Ramp | `IfcRamp`, `IfcRampFlight` | `STRAIGHT_RUN_RAMP` | `IfcRampType` |
| Railing, balustrade | `IfcRailing` | `HANDRAIL`, `GUARDRAIL`, `BALUSTRADE` | `IfcRailingType` |
| Ceiling, cladding, flooring finish | `IfcCovering` | `CEILING`, `CLADDING`, `FLOORING`, `INSULATION`, `ROOFING` | `IfcCoveringType` |
| Footing, pad, strip | `IfcFooting` | `PAD_FOOTING`, `STRIP_FOOTING`, `PILE_CAP` | `IfcFootingType` |
| Pile | `IfcPile` | `BORED`, `DRIVEN` | `IfcPileType` |
| Reinforcing bar | `IfcReinforcingBar` | `MAIN`, `LIGATURE` | `IfcReinforcingBarType` |
| Furniture | `IfcFurniture` | `CHAIR`, `DESK`, `TABLE` | `IfcFurnitureType` |
| Room | `IfcSpace` (aggregated into a storey) | `INTERNAL`, `EXTERNAL`, `PARKING` | `IfcSpaceType` |
| Zone (fire compartment, apartment) | `IfcZone` (group of spaces) | - | - |

## MEP (distribution elements)

| Element | Class | Type class |
|---|---|---|
| Duct | `IfcDuctSegment` | `IfcDuctSegmentType` |
| Duct fitting (elbow, tee) | `IfcDuctFitting` | `IfcDuctFittingType` |
| Pipe | `IfcPipeSegment` | `IfcPipeSegmentType` |
| Pipe fitting | `IfcPipeFitting` | `IfcPipeFittingType` |
| Cable tray, conduit, trunking | `IfcCableCarrierSegment` | `IfcCableCarrierSegmentType` |
| Air terminal (diffuser, grille) | `IfcAirTerminal` | `IfcAirTerminalType` |
| AHU | `IfcUnitaryEquipment` (`AIRHANDLER`) | `IfcUnitaryEquipmentType` |
| Fan | `IfcFan` | `IfcFanType` |
| Pump | `IfcPump` | `IfcPumpType` |
| Valve, damper | `IfcValve`, `IfcDamper` | `IfcValveType`, `IfcDamperType` |
| Light fixture | `IfcLightFixture` | `IfcLightFixtureType` |
| Socket, switch | `IfcOutlet`, `IfcSwitchingDevice` | `IfcOutletType`, `IfcSwitchingDeviceType` |
| Distribution board | `IfcElectricDistributionBoard` | `IfcElectricDistributionBoardType` |
| Sanitary (WC, basin) | `IfcSanitaryTerminal` | `IfcSanitaryTerminalType` |
| Sprinkler, fire alarm | `IfcFireSuppressionTerminal`, `IfcAlarm` | matching `...Type` |
| Sensor | `IfcSensor` | `IfcSensorType` |
| System (supply air, domestic cold water) | `IfcDistributionSystem` (group) | - |

## Not elements

| Thing | Class |
|---|---|
| Opening for a door or a penetration | `IfcOpeningElement` (voids a wall via `IfcRelVoidsElement`) |
| Grid | `IfcGrid` with `IfcGridAxis` |
| 2D annotation, text | `IfcAnnotation` |
| Proxy (unknown) | `IfcBuildingElementProxy`: avoid, map the export instead |
| Georeferencing (IFC4+) | `IfcMapConversion` + `IfcProjectedCRS` |
