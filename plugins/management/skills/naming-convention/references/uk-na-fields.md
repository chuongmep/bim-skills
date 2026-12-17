# UK National Annex naming fields

Summary of the container naming scheme in the UK National Annex (NA) to BS EN ISO 19650-2,
in our own words. The NA text is copyrighted: buy it from BSI for the authoritative tables.
The project information standard may extend or restrict everything below.

Last verified: 2026-12-17. Sources: UK BIM Framework, *Guidance Part 2* Edition 6
(February 2021), section 3 "About the 2021 National Annex" (field names and the removal of
recommended field lengths, checked against its table of contents); code-list changes from
secondary sources only, marked unverified below.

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

**Unverified (2021 code lists):** secondary sources report that the 2021 annex revised the
Form and Discipline code lists (for example single-character form codes, `X` meaning "not
discipline-specific" instead of "subcontractor", `H` deprecated). We could not check these
against the annex text, so no 2021 code list is bundled. Load the lists from your licensed
copy of the NA or from the project information standard into `codes`.

## Pre-2021 code lists

The Type and Role lists below are the pre-2021 lists as widely published. **Do not use
them for a project on the 2021 annex** without checking: several codes changed meaning.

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
| `PRJ1-ABC-ZZ-Z1L02-M3-A-0001` | 2021 edition only: spatial breakdown zone 1, level 02 (fails the pre-2021 config) |
