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

| AIR ID | Attribute | Definition / unit | Data type | Example | Source stage | IFC location (Pset.Property) |
|---|---|---|---|---|---|---|
| AIR-01 | Fire rating | Fire resistance classification | text | {{EI 60}} | Design | Pset_DoorCommon.FireRating |
| AIR-01 | Manufacturer | Product manufacturer | text | {{Acme}} | Construction | Pset_ManufacturerTypeInformation.Manufacturer |
| AIR-01 | Serial number | Unique product serial | text | {{SN-001}} | Commissioning | Pset_ManufacturerOccurrence.SerialNumber |
| AIR-01 | Installation date | Date installed | date | {{2027-05-01}} | Construction | {{Pset / COBie Component.InstallationDate}} |

## 4. Documents

| Document type | Asset groups | Format | Stage |
|---|---|---|---|
| O&M manual | {{all maintainable}} | PDF/A | handover |
| Warranty certificate | {{all}} | PDF | handover |
| Test and commissioning certificates | {{MEP}} | PDF | commissioning |

## 5. Delivery and acceptance

* Exchange format: {{COBie version, IFC 4 Reference View, spreadsheet}}.
* Machine-checkable requirements: {{IDS file reference}}.
* Acceptance criteria: {{100 % of maintainable assets with required attributes}}.
* Responsible for acceptance: {{role}}.
