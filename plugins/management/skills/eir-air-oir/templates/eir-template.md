# Exchange information requirements (EIR)

| | |
|---|---|
| Project | {{project_name}} ({{project_code}}) |
| Appointment | {{appointing party}} -> {{lead appointed party / appointed party}} |
| Scope of appointment | {{design / construction / FM}} |
| Version / date | {{version}} / {{date}} |
| Related documents | PIR {{ref}}, AIR {{ref}}, project information standard {{ref}}, production methods and procedures {{ref}}, information protocol {{ref}} |

## 1. Information requirements

### 1.1 Purposes (BIM uses)

| ID | Purpose | Linked PIR / AIR | Stage(s) |
|---|---|---|---|
| EIR-U01 | {{design coordination}} | {{PIR-01}} | {{2-4}} |
| EIR-U02 | {{asset data handover}} | {{AIR-01}} | {{6}} |

### 1.2 Level of information need

| ID | Stage / milestone | Element group (classification) | Geometry | Alphanumeric information | Documentation | Machine-checkable spec |
|---|---|---|---|---|---|---|
| EIR-L01 | {{stage 3}} | {{walls EF_25_10}} | {{detail: low; dimensionality: 3D; location: absolute; appearance: symbolic}} | {{IsExternal, LoadBearing, FireRating}} | {{wall type schedule}} | {{project.ids / spec "Walls stage 3"}} |

### 1.3 Acceptance criteria

| ID | Criterion | Method | Threshold |
|---|---|---|---|
| EIR-A01 | Container names conform | naming check | 100 % |
| EIR-A02 | Information requirements met | IDS validation | 100 % of applicable specifications pass |
| EIR-A03 | Coordination | clash detection, tolerance {{mm}} | 0 open critical clashes |
| EIR-A04 | Model health | audit report | {{criteria}} |

## 2. Delivery milestones

| Milestone | Date | Information to be delivered | Status code |
|---|---|---|---|
| {{stage 2 end}} | {{date}} | {{federated model, drawings, cost plan}} | {{S4 -> A2}} |

## 3. Management requirements

* Information management roles expected from the delivery team: {{...}}
* Information standard and methods to be used: {{references}}
* CDE to be used: {{platform provided by appointing party / delivery team}}, states and
  approval workflow: {{...}}
* Coordination and issue management: {{BCF version, meeting cadence}}
* Security requirements (ISO 19650-5): {{...}}
* Health and safety information (ISO 19650-6): {{...}}

## 4. Technical requirements

| Topic | Requirement |
|---|---|
| Exchange formats | {{IFC 4 ADD2 TC1 Reference View; IFC 4.3 for infrastructure; BCF 2.1; COBie; PDF}} |
| Native formats | {{if required, with software version and reason}} |
| Coordinates | {{CRS, project origin, survey point}} |
| Units | {{SI, mm}} |
| Classification | {{Uniclass 2015 tables ...}} |
| Naming | {{national annex / project standard}} |

## 5. Tender response requirements

The tenderer shall submit:

1. Pre-appointment BEP responding to every section of this EIR (with a compliance matrix).
2. Capability and capacity assessment per task team.
3. Proposed mobilization plan.
4. Information delivery risk assessment.

Evaluation criteria: {{weighting}}.
