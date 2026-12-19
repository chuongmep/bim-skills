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
| EIR-L01 | {{stage 3}} | {{walls EF_25_10}} | {{detail: low; dimensionality: 3D; location: absolute; appearance: symbolic; parametric behaviour: none}} | {{IsExternal, LoadBearing, FireRating}} | {{wall type schedule}} | {{project.ids / spec "Walls stage 3"}} |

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
| {{stage end}} | {{date}} | {{federated model, drawings, cost plan}} | {{S4 -> A<n>}} |

## 3. Management requirements

* Information management roles expected from the delivery team: {{...}}
* Information standard and methods to be used: {{references}}
* CDE to be used: {{platform provided by appointing party / delivery team}}, states and
  approval workflow: {{...}}
* Coordination and issue management: {{BCF 2.1 (3.0 when every tool in the chain supports it), meeting cadence}}
* Security requirements (ISO 19650-5): {{triage outcome; security management plan reference or "not required"; access restrictions per container}}
* Information protocol (appointment document, legal input needed): {{licences and permitted use, liability for reliance, confidentiality, intellectual property}}
* Health and safety information (ISO 19650-6): {{...}}

## 4. Reference information and shared resources

Provided by the appointing party with the invitation to tender (ISO 19650-2, 5.1.6 and
5.2.2). List what exists and its status; tenderers must not have to guess.

| Item | Description | Format | Status / reliability | Location |
|---|---|---|---|---|
| Survey | {{topographic, measured building, utilities}} | {{DWG, IFC, point cloud}} | {{date, accuracy}} | {{CDE path}} |
| Existing models / record information | {{as-built, AIM extract}} | {{IFC, native}} | {{verified / indicative}} | {{...}} |
| Templates | {{drawing borders, model templates, title blocks}} | {{...}} | {{version}} | {{...}} |
| Object libraries | {{families, product data templates}} | {{...}} | {{version}} | {{...}} |
| Standards and methods | {{project information standard, naming, classification}} | {{PDF}} | {{revision}} | {{...}} |

## 5. Technical requirements

| Topic | Requirement |
|---|---|
| Exchange formats | {{IFC 4 ADD2 TC1 Reference View (buildings) or IFC 4.3 ADD2, ISO 16739-1:2024 (infrastructure), with the IDS file; BCF 2.1 (3.0 when every tool in the chain supports it); COBie; PDF}} |
| Native formats | {{if required, with software version and reason}} |
| Coordinates | {{CRS, project origin, survey point}} |
| Units | {{SI, mm}} |
| Classification | {{Uniclass release date and table versions, e.g. Pr v1.44 ...}} |
| Naming | {{national annex / project standard}} |

## 6. Tender response requirements

The tenderer shall submit:

1. Pre-appointment BEP responding to every section of this EIR (with a compliance matrix).
2. Capability and capacity assessment per task team.
3. Proposed mobilization plan.
4. Information delivery risk assessment.

Evaluation criteria: {{weighting}}.
