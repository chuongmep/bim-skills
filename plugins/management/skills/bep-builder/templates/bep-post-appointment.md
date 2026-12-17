# BIM Execution Plan (post-appointment)

| | |
|---|---|
| Project | {{project_name}} ({{project_code}}) |
| Appointing party | {{appointing_party}} |
| Lead appointed party | {{lead_appointed_party}} |
| Appointment reference | {{appointment_ref}} |
| Document number | {{container_name}} |
| Revision / status | {{revision}} / {{status_code}} |
| Date | {{date}} |
| Approved by | {{approver}} |

> Delivery team's BIM execution plan confirmed at appointment in line with ISO 19650-2
> clause 5.4.1. It supersedes the pre-appointment BEP {{pre_bep_ref}}.

## 1. Project information

| Item | Value |
|---|---|
| Location / site | {{address}} |
| Description | {{description}} |
| Stages / work stages covered | {{stages}} |
| Key dates | {{dates}} |
| Contract form | {{contract}} |

## 2. Information management roles and contacts

| Role | Name | Organisation | Authority | Contact |
|---|---|---|---|---|
| Appointing party's information manager | {{name}} | {{org}} | Acceptance of information models | {{email}} |
| Delivery team information manager | {{name}} | {{org}} | Authorization before submission | {{email}} |
| Task team leader - {{discipline}} | {{name}} | {{org}} | Approval to Shared | {{email}} |
| CDE administrator | {{name}} | {{org}} | Access rights | {{email}} |

## 3. Information delivery strategy

### 3.1 Goals and BIM uses

| BIM use | Requirement reference (PIR/AIR/EIR) | Deliverable | Stage | Responsible |
|---|---|---|---|---|
| {{use}} | {{ref}} | {{deliverable}} | {{stage}} | {{team}} |

### 3.2 Federation strategy and information container breakdown

| Volume / system code | Description | Model container | Owner task team |
|---|---|---|---|
| {{ZZ}} | {{whole building}} | {{PRJ-ORG-ZZ-ZZ-M3-A-0001}} | {{team}} |

Federation tool: {{Navisworks / Solibri / BIMcollab / ...}}; federation frequency: {{weekly}}.

### 3.3 Detailed responsibility matrix

See {{container_name}} or Appendix B. Every MIDP deliverable has one accountable task team.

### 3.4 Level of information need

Build the matrix with the `lod-loin-guide` skill; reference the IDS files from `ids-authoring`.

| Stage | Element group | Geometry | Alphanumeric | Documentation | Reference |
|---|---|---|---|---|---|
| {{stage}} | {{walls}} | {{detail, dimensionality, location, appearance}} | {{properties / Psets}} | {{documents}} | {{LOIN ref / IDS file}} |

## 4. Information standard

| Topic | Rule |
|---|---|
| Naming convention | {{fields, delimiter, code lists - reference}} |
| Status and revision codes | {{e.g. UK NA Table NA.1, P01/C01}} |
| Classification | {{Uniclass 2015 tables Ss/Pr/EF ...}} |
| Units | {{SI, millimetres for lengths}} |
| Coordinates | {{project base point, survey point, CRS (EPSG code, or a WKT/PROJ definition when there is none), height datum, true north}} |
| Levels and grids | {{naming and ownership}} |
| Properties | {{shared parameters / Psets, IDS file reference}} |

## 5. Information production methods and procedures

### 5.1 Model authoring

{{Templates, worksets, linking rules, element ownership, drawing production from models.}}

### 5.2 Quality assurance before sharing

| Check | Method / tool | Criterion | Frequency | Responsible |
|---|---|---|---|---|
| Naming | {{script / CDE rule}} | 100 % valid | each share | task team |
| Model health | {{tool}} | 0 critical warnings | weekly | task team |
| Information requirements | IDS {{file}} | 100 % pass for stage | each milestone | task team |
| Clash detection | {{tool}}, tolerance {{mm}} | 0 unresolved critical clashes | weekly | information manager |

### 5.3 Coordination and issue management

{{Clash matrix, meeting cadence, BCF workflow, issue status definitions.}}

## 6. Information exchange

| Exchange | Format and version | MVD / spec | Frequency | Recipient |
|---|---|---|---|---|
| Discipline models | IFC {{4.3 ADD2 / 4 ADD2 TC1}} | {{4.3: exchange requirement or IDS file; 4: Reference View}} | {{weekly}} | {{all}} |
| Issues | BCF {{3.0 (2.1 if a tool requires it)}} | - | as raised | {{all}} |
| Asset data | COBie {{version}} | - | handover | appointing party |
| Drawings | PDF | - | per milestone | appointing party |

## 7. Common data environment

| Item | Value |
|---|---|
| Platform | {{platform}} |
| Folder / container structure | {{structure}} |
| States and transitions | WIP -> Shared (task team approval) -> Published (authorization + acceptance) -> Archived |
| Access and permissions | {{rules}} |
| Security measures | {{per ISO 19650-5 assessment}} |

## 8. Software, hardware and IT

| Task team | Software and version | Hardware / IT notes |
|---|---|---|
| {{team}} | {{software}} | {{notes}} |

## 9. Delivery programme

Information delivery milestones are in the MIDP {{midp_ref}}; task team plans in TIDPs
{{tidp_refs}}.

| Milestone | Date | Information exchange | Status code required |
|---|---|---|---|
| {{milestone}} | {{date}} | {{exchange}} | {{S4 / A1}} |

## 10. Risks

| ID | Risk | Mitigation | Owner | Status |
|---|---|---|---|---|
| R01 | {{risk}} | {{mitigation}} | {{owner}} | open |

## Appendix A - EIR compliance matrix

| EIR clause | Requirement (summary) | BEP section | Compliance | Comment |
|---|---|---|---|---|
| {{ref}} | {{requirement}} | {{section}} | {{Yes / Partial / No}} | {{comment}} |

## Appendix B - Detailed responsibility matrix

| Deliverable | Container | Task team | LOIN ref | Due |
|---|---|---|---|---|
| {{deliverable}} | {{name}} | {{team}} | {{ref}} | {{date}} |
