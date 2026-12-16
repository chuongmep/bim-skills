# UK National Annex naming fields

Summary of the container naming scheme in the UK National Annex to BS EN ISO 19650-2.
Code lists below are the commonly published defaults; the project information standard
may extend or restrict them. Verify against the edition referenced in your appointment.

## Fields

| # | Field | Typical length | Rule |
|---|---|---|---|
| 1 | Project | 2-6 characters | One code for the whole project (sub-projects may add a code) |
| 2 | Originator | 3-6 characters | Unique code per organization, agreed at mobilization |
| 3 | Volume / system (functional breakdown) | 2 characters (project may extend) | `ZZ` all volumes, `XX` no volume applies |
| 4 | Level / location (spatial breakdown) | 2 characters (project may extend) | e.g. `00` ground, `01` first, `B1` basement, `RF` roof, `ZZ` multiple levels, `XX` not applicable |
| 5 | Type | 2 characters | See type codes |
| 6 | Role | 1 character (2 allowed for project-specific roles) | See role codes |
| 7 | Number | 4-6 digits | Sequential, unique within fields 1-6 |
| (8) | Classification | optional | Some projects append a classification code as metadata |

Delimiter: hyphen `-`. Only upper-case letters A-Z, digits and the hyphen. No spaces.

## Type codes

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

## Role codes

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

## Status (suitability) codes - metadata

| Code | Meaning | CDE state |
|---|---|---|
| S0 | Initial status / work in progress | WIP |
| S1 | Suitable for coordination | Shared |
| S2 | Suitable for information | Shared |
| S3 | Suitable for review and comment | Shared |
| S4 | Suitable for stage approval | Shared |
| S6 | Suitable for PIM authorization | Shared |
| S7 | Suitable for AIM authorization | Shared |
| A1 ... An | Authorized and accepted (n = stage) | Published |
| B1 ... Bn | Partially authorized and accepted, with comments | Published |
| CR | As-constructed record | Published |

S5 appears in older guidance but is withdrawn in current editions; do not use it on new
projects unless the project standard requires it.

## Revision codes - metadata

| Pattern | Meaning |
|---|---|
| `P01.01`, `P01.02` | WIP versions |
| `P01`, `P02` | Preliminary revisions (Shared) |
| `C01`, `C02` | Contractual revisions (Published) |

## Examples

| Name | Reading |
|---|---|
| `PRJ1-ABC-ZZ-01-DR-A-0001` | Project PRJ1, originator ABC, all volumes, level 01, drawing, architect, number 0001 |
| `PRJ1-XYZ-B1-ZZ-M3-S-0001` | Structural 3D model of volume B1 covering all levels |
| `PRJ1-ABC-ZZ-XX-SP-M-0003` | Mechanical specification, no specific level |
