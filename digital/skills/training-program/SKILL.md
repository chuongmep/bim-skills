---
name: training-program
description: "Builds BIM and digital training programmes that change how people work - a competency framework by role and level, skills assessment and gap analysis, role-based learning paths, a BIM onboarding module for new staff, formats (courses, workshops, on-the-job coaching, self-paced, lunch-and-learn), writing exercises on real project data, assessing competence by observed work, spaced practice, AI literacy, training records and external certification, and measuring impact on four levels (Kirkpatrick). Use when the user plans a training programme, writes a curriculum or competency matrix, onboards staff to BIM tools and standards, or prepares a training session or exercise. Not for the overall digital strategy (digital-strategy), rolling out one new tool (technology-adoption) or general new-starter administration and first week (onboarding-offboarding)."
license: MIT
---

# Training programme

## 1. Competency framework

Define what each role must be able to do, at levels everyone understands:

| Level | Meaning |
|---|---|
| 1 Aware | Knows what it is and where to find the standard |
| 2 Practitioner | Does the task on projects with occasional help |
| 3 Proficient | Does it alone, to standard, and checks others' work |
| 4 Expert | Sets the standard, trains others, solves new problems |

Matrix: roles (modeller, BIM coordinator, BIM/information manager, designer, project
manager, site engineer, executive) × competencies (tool skills, firm standards,
ISO 19650 process, coordination, data and IFC, automation) with the target level per
cell. Copy [assets/competency-matrix.csv](assets/competency-matrix.csv) (7 roles ×
6 competency groups with sample target levels) for the overview, then break each group
into 3-5 observable competencies with the evidence that proves level 3, as in
[assets/competencies-observable.csv](assets/competencies-observable.csv). A competency is
a task to the firm standard ("produces a federated clash report to the firm template"),
not a tool name ("knows Navisworks").

## 2. Assess and find the gaps

* Self-assessment against the matrix to screen, then a short practical check by a
  proficient colleague for key competencies. Self-ratings are often inflated, most by
  the least experienced, so never record a level from self-assessment alone.
* Gap = target level − current level, per person and per team. Prioritise gaps that block
  current projects and the strategy's goals (`digital-strategy`).

## 3. Learning paths

Formats: instructor-led course (new tool basics), workshop on project data (firm
standards), on-the-job coaching (practitioner to proficient; budget coach time in the
project), self-paced video (refreshers; low completion without follow-up),
lunch-and-learn and communities of practice (sharing, not structured training).

* Each path: role, sequence of modules, prerequisites, duration, and the practical task
  that proves the level.
* Spaced practice: follow each course with a real project task within 2 weeks and a
  short refresher task at 6-8 weeks (defaults). Without use, most procedural skill
  fades within weeks.
* External certificates (buildingSMART Professional Certification, vendor
  certifications) prove baseline knowledge, not work to the firm standard: use them as
  prerequisites, not as level 3 evidence.
* AI literacy for everyone who uses AI tools: what the firm's tools may receive (data
  classes from `ai-security`), how to check outputs, when to disclose AI use (use cases
  and AI Act background in `ai-in-aec`). For firms in scope of the EU AI Act, Art. 4 asks
  providers and deployers to take measures for staff AI literacy; keep the training
  record as evidence.

## 4. BIM onboarding module

The general first week (accounts, equipment, buddy, policies) is in
`onboarding-offboarding`; IT access is the `help-desk` joiner checklist. This module
adds, in the first two weeks: the firm's BIM standards and where they live
(`knowledge-management`), the CDE and naming (`iso-19650`, `naming-convention`), the
templates and content library, and one small supervised task on a live project checked
against the standard. Record the level reached in the training record.

## 5. Write good sessions and exercises

* One learning objective per module, stated as a task ("Export an IFC with the project
  mapping and check it").
* Use real (cleaned, non-confidential) project data and the firm's templates.
* Show → do together → do alone → check against a checklist.
* End with a short task that is checked, not a quiz on menu names.
* Give materials a version and an owner; update them when the standard changes.

## 6. Records and impact

* Training records: person, module, date, assessor, level reached.
* Measure on four levels (Kirkpatrick): reaction (feedback), learning (checked task at
  the end), behaviour on projects (model checks, observed work at 30-90 days), results
  (rework hours, first-time model check pass rate, support tickets per user). Report
  levels 3 and 4 to management; attendance and hours are not impact.
* Review the matrix and paths yearly with the tech radar (`tech-radar-aec`) and the
  standards.

## Limits

* The skill designs the programme; it does not write tool-specific course content
  (use the tool's own skill, for example `revit-modeling`, and vendor material).
* Levels 3 and 4 results need project data (model checks, rework) the firm must collect.
* Timings (2 weeks, 6-8 weeks, 30-90 days) are defaults, not research-fixed values.

## Pitfalls

* **Vague competencies.** "Knows Navisworks" cannot be assessed; write each one as an
  observable task to the firm standard.
* **Quizzes on menu names.** Prove the level with a checked practical task on real
  (cleaned) project data.
* **Training long before use.** Schedule it just before the person needs it on a project.
* **Duplicated onboarding.** The general first week lives in `onboarding-offboarding`;
  the BIM module adds only standards, CDE, templates and a supervised task.
