# UK National Annex naming fields

Summary of the container naming scheme in the UK National Annex (NA) to BS EN ISO 19650-2,
in our own words. The NA text is copyrighted: buy it from BSI for the authoritative tables.
The project information standard may extend or restrict everything below.

Last verified: 2026-12-19 (2021 code lists), 2026-12-17 (the rest). Sources: UK BIM Framework, *Guidance Part 2* Edition 6
(February 2021), section 3 "About the 2021 National Annex" (field names and the removal of
recommended field lengths, checked against its table of contents); for the 2021 code lists,
the UK Department for Education *Projects Information Standard* (below).

## Two editions in use

The NA was revised in 2021. Appointments signed earlier, and many company standards, still
use the earlier field set, so **ask which edition the project information standard names**.

| # | Pre-2021 field (`naming-config.json`) | 2021 field (`naming-config-2021.json`) | Notes |
|---|---|---|---|
| 1 | Project | Project | One code for the whole project |
| 2 | Originator | Originator | Unique code per organization, agreed at mobilization |
| 3 | Volume / system | Functional breakdown | Agreed in the federation strategy; `ZZ` all, `XX` not applicable |
| 4 | Level / location | Spatial breakdown | 2021: may combine zone and level (for example `Z1L02`); `ZZ` multiple, `XX` not applicable |
| 5 | Type | Form | Form of the container (model, drawing, specification ...) |
| 6 | Role | Discipline | 2021: a technical activity, not a job title |
| 7 | Number | Number | Sequential, unique within fields 1-6, zero-padded |

Field lengths:

* **Pre-2021** recommended lengths, as widely published: project 2-6, originator 3-6,
  volume 2, level 2, type 2, role 1 (2 for project-specific roles), number 4-6 digits. The
  default config enforces these.
* **2021**: the annex removed the recommended field lengths (keep codes short; the project
  sets the length of each field and of the number). The 2021 config accepts any length of
  A-Z and 0-9; put the project's patterns and code lists in a copy.

Both editions: hyphen `-` delimiter, upper-case letters A-Z, digits and the hyphen only, no
spaces. The container ID applies to files; status and revision are metadata (below).

## 2021 code lists

As reproduced in the UK Department for Education
[*Projects Information Standard*](https://assets.publishing.service.gov.uk/media/698f239543eb912f2e15b3ea/ER-DFE-XX-XX-T-X-0003-Projects_Information_Standard-A-C01.docx)
(C01), which cites NA.3.6 and NA.3.7. Checked against that document, not the annex text:
confirm with your licensed copy.

* **Form** (one character): D drawing, G diagram, I image, L list, M model, T textual,
  V video/audio. The old two-character codes (`DR`, `M3`, `SP`) are not in this list.
* **Discipline:** A architecture, B building surveying, C civil, D demolition, E electrical,
  F facilities/asset management, G ground engineering, H highways and transport,
  L landscape, M mechanical, O other, P public health, Q quantity surveying, R project
  management, S structural, T town planning and building control, W water, X not
  discipline-specific, Y topographical surveying, Z multiple disciplines. I, J, K, N, U and
  V are spare: a project may assign them.

`naming-config-2021.json` holds these as `reference_codes` (warning only).

## Pre-2021 code lists

The Type and Role lists below are the pre-2021 lists as widely published. **Do not use
them for a project on the 2021 annex**: several codes changed meaning (`D`, `H`, `W`, `X`).

### Type codes

| Code | Type | Code | Type |
|---|---|---|---|
| AF | Animation file | MR | Model rendition (for other renditions) |
| BQ | Bill of quantities | MS | Method statement |
| CA | Calculations | PP | Presentation |
| CM | Combined model | PR | Programme |
| CP | Cost plan | RD | Room data sheet |
| CR | Clash rendition | RI | Request for information |
| DB | Database | RP | Report |
| DR | Drawing (2D) | SA | Schedule of accommodation |
| FN | File note | SH | Schedule |
| HS | Health and safety | SN | Snagging list |
| IE | Information exchange file | SP | Specification |
| M2 | 2D model | SU | Survey |
| M3 | 3D model | VS | Visualisation |
| MI | Minutes / action notes | | |

Some project standards add further codes (for example CO, correspondence); whether a
given code is in the annex table of the edition you use is unverified here, so check the
project information standard.

### Role codes

| Code | Role | Code | Role |
|---|---|---|---|
| A | Architect | K | Client |
| B | Building surveyor | L | Landscape architect |
| C | Civil engineer | M | Mechanical engineer |
| D | Drainage, highways engineer | P | Public health engineer |
| E | Electrical engineer | Q | Quantity surveyor |
| F | Facilities manager | S | Structural engineer |
| G | Geographical and land surveyor | T | Town and country planner |
| H | Heating and ventilation designer | W | Contractor |
| I | Interior designer | X | Subcontractor |
| | | Y | Specialist designer |
| | | Z | General (non-disciplinary) |

## Status (suitability) and revision codes - metadata

The UK NA status codes (Table NA.1), CDE states and revision convention live in the
`iso-19650` skill (`references/process-and-cde.md`). The machine-readable copy used by
the script is `status_rules` in both config files: keep it in step with the
project's information standard.

## Examples

| Name | Reading |
|---|---|
| `PRJ1-ABC-ZZ-01-DR-A-0001` | Project PRJ1, originator ABC, all volumes, level 01, drawing, architect, number 0001 |
| `PRJ1-XYZ-B1-ZZ-M3-S-0001` | Structural 3D model of volume B1 covering all levels |
| `PRJ1-ABC-ZZ-XX-SP-M-0003` | Mechanical specification, no specific level |
| `PRJ1-ABC-ZZ-Z1L02-M-A-0001` | 2021 edition only: model, architecture, spatial breakdown zone 1, level 02 (fails the pre-2021 config) |
