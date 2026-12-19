# Asset information requirements (AIR)

| | |
|---|---|
| Organization / asset | {{organization}} / {{asset or portfolio}} |
| Derived from OIR | {{OIR refs}} |
| Version / date | {{version}} / {{date}} |
| Receiving systems | {{CAFM / CMMS / GIS / ERP}} |

## 1. Asset breakdown

| Level | Example | Classification |
|---|---|---|
| Facility | {{building}} | {{Uniclass Co / En}} |
| Floor / zone | {{level}} | - |
| Space | {{room}} | {{Uniclass SL}} |
| System | {{supply air}} | {{Uniclass Ss}} |
| Component / type | {{fan coil unit}} | {{Uniclass Pr}} |

## 2. Assets in scope

| ID | Asset group (classification) | Maintainable? | Reason it is needed (OIR ref) |
|---|---|---|---|
| AIR-01 | {{doors}} | {{yes}} | {{OIR-03 fire door inspections}} |

## 3. Required attributes per asset group

One row per attribute, each with its own ID (`AIR-01.03`), so IDS rules and the BEP
compliance matrix can reference it. Pset names are suggestions per IFC 4: check them
against the schema version of the exchange.

| AIR ID | Attribute | Definition | Unit / allowed values | Data type | Example | Source stage (who provides) | Target system field | IFC location (Pset.Property) | Update trigger in operation |
|---|---|---|---|---|---|---|---|---|---|
| AIR-01.01 | Fire rating | Fire resistance classification | {{picklist: EI 30, EI 60, EI 90}} | text | {{EI 60}} | Design (designer) | {{CAFM Asset.FireRating}} | Pset_DoorCommon.FireRating | {{replacement}} |
| AIR-01.02 | Manufacturer | Product manufacturer | - | text | {{Acme}} | Construction (contractor) | {{CAFM Asset.Manufacturer}} | Pset_ManufacturerTypeInformation.Manufacturer | {{replacement}} |
| AIR-01.03 | Serial number | Unique product serial | - | text | {{SN-001}} | Commissioning (installer) | {{CAFM Asset.Serial}} | Pset_ManufacturerOccurrence.SerialNumber | {{replacement}} |
| AIR-01.04 | Installation date | Date installed | ISO 8601 date | date | {{2027-05-01}} | Construction (contractor) | {{CAFM Asset.InstallDate}} | {{Pset / COBie Component.InstallationDate}} | {{replacement}} |

## 4. Documents

| Document type | Asset groups | Format | Stage |
|---|---|---|---|
| O&M manual | {{all maintainable}} | PDF/A | handover |
| Warranty certificate | {{all}} | PDF | handover |
| Test and commissioning certificates | {{MEP}} | PDF | commissioning |

## 5. Delivery and acceptance

* Exchange format: {{COBie version, IFC 4 ADD2 TC1 Reference View, spreadsheet}}.
* System owner who confirmed the target fields: {{name, date}}.
* Machine-checkable requirements: {{IDS file reference}}.
* Acceptance criteria: {{100 % of maintainable assets with required attributes}}.
* Responsible for acceptance: {{role}}.
