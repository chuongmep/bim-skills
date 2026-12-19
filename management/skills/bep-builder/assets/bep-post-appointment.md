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

| Volume / system (functional breakdown) code | Description | Model container | Owner task team |
|---|---|---|---|
| {{ZZ}} | {{whole building}} | {{PRJ-ORG-ZZ-ZZ-M3-A-0001}} | {{team}} |

Federation tool: {{Navisworks / Solibri / BIMcollab / ...}}; federation frequency: {{weekly}}.

### 3.3 Detailed responsibility matrix

See {{container_name}} or Appendix B. Every MIDP deliverable has one accountable task team.

### 3.4 Level of information need

Build the matrix with the `lod-loin-guide` skill; reference the IDS files from `ids-authoring`.

| Stage | Element group | Geometry | Alphanumeric | Documentation | Reference |
|---|---|---|---|---|---|
| {{stage}} | {{walls}} | {{detail, dimensionality, location, appearance, parametric behaviour}} | {{properties / Psets}} | {{documents}} | {{LOIN ref / IDS file}} |

## 4. Information standard

| Topic | Rule |
|---|---|
| Naming convention | {{fields, delimiter, code lists, UK NA edition (pre-2021 / 2021) - reference}} |
| Status and revision codes | {{e.g. UK NA Table NA.1, P01/C01}} |
| Classification | {{Uniclass release date and table versions (Ss, Pr, EF ...)}} |
| Units | {{SI, millimetres for lengths}} |
| Coordinates | {{project base point, survey point, CRS (EPSG code, or a WKT/PROJ definition when there is none), height datum, true north}} |
| Levels and grids | {{naming and ownership}} |
| Properties | {{shared parameters / Psets, IDS file reference}} |

## 5. Information production methods and procedures

### 5.1 Model authoring

{{Templates, worksets, linking rules, element ownership, drawing production from models.}}

### 5.2 Quality assurance before sharing

| Check | EIR acceptance ref | Method / tool | Criterion | Frequency | Responsible |
|---|---|---|---|---|---|
| Naming | {{EIR-A01}} | {{script / CDE rule}} | 100 % valid | each share | task team |
| Model health | {{EIR-A04}} | {{tool}} | 0 critical warnings | weekly | task team |
| Information requirements | {{EIR-A02}} | IDS {{file}} | 100 % pass for stage | each milestone | task team |
| Clash detection | {{EIR-A03}} | {{tool}}, tolerance {{mm}} | 0 unresolved critical clashes | weekly | information manager |

### 5.3 Coordination and issue management

{{Clash matrix, meeting cadence, BCF workflow, issue status definitions.}}

## 6. Information exchange

| Exchange | Format and version | MVD / spec | Frequency | Recipient |
|---|---|---|---|---|
| Discipline models | IFC {{4 ADD2 TC1 / 4.3 ADD2, as the EIR states}} | {{4: Reference View; 4.3: exchange requirement; IDS file for both}} | {{weekly}} | {{all}} |
| Issues | BCF {{2.1 (3.0 when every tool in the chain supports it)}} | - | as raised | {{all}} |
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

## 11. Mobilization and production tests (ISO 19650-2, 5.5)

| Test | Method | Result | Date | Tested by |
|---|---|---|---|---|
| Shared coordinates round trip | {{export, federate, compare origin}} | {{within 1 mm / failed}} | {{date}} | {{name}} |
| IFC export against the IDS | {{tool, IDS file}} | {{pass rate}} | {{date}} | {{name}} |
| Container naming | {{naming check}} | {{100 % valid}} | {{date}} | {{name}} |
| CDE upload and status change | {{platform}} | {{WIP -> Shared works}} | {{date}} | {{name}} |
| BCF round trip | {{tools}} | {{topics open and close}} | {{date}} | {{name}} |

## 12. Handover and asset information

| Item | Value |
|---|---|
| AIM strategy | {{what is handed over, to which system, AIR references}} |
| Asset data format | {{COBie version / IFC with IDS}} |
| Health and safety information (ISO 19650-6) | {{residual risks, H&S file, how they are linked to objects}} |
| Acceptance of the PIM / AIM | {{S6 / S7 -> A<n>, who accepts}} |

## 13. BEP change control

| Revision | Date | Change | Agreed by (appointing party) |
|---|---|---|---|
| {{C01}} | {{date}} | First issue at appointment | {{name}} |

Changes to this BEP need a new revision, a line in this log and the appointing party's
agreement.

## Appendix A - EIR compliance matrix

| EIR clause | Requirement (summary) | BEP section | Compliance | Comment |
|---|---|---|---|---|
| {{ref}} | {{requirement}} | {{section}} | {{Yes / Partial / No}} | {{comment}} |

## Appendix B - Detailed responsibility matrix

| Deliverable | Container | Task team | LOIN ref | Due |
|---|---|---|---|---|
| {{deliverable}} | {{name}} | {{team}} | {{ref}} | {{date}} |
