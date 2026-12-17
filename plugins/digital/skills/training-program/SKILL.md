---
name: training-program
description: "Builds BIM and digital training programmes that change how people work - a competency framework by role and level, skills assessment and gap analysis, role-based learning paths, a BIM onboarding module for new staff, formats (courses, workshops, on-the-job coaching, self-paced, lunch-and-learn), writing exercises on real project data, assessing competence by observed work, training records and certification, and measuring impact on projects. Use when the user plans a training programme, writes a curriculum or competency matrix, onboards staff to BIM tools and standards, or prepares a training session or exercise. Not for the overall digital strategy (digital-strategy), rolling out one new tool (technology-adoption) or general new-starter administration and first week (onboarding-offboarding)."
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
6 competency groups with sample target levels). Keep competencies few and specific
("produces a federated clash report to the firm template"), not vague ("knows
Navisworks").

## 2. Assess and find the gaps

* Self-assessment against the matrix, then a short practical check by a proficient
  colleague for key competencies.
* Gap = target level − current level, per person and per team. Prioritise gaps that block
  current projects and the strategy's goals (`digital-strategy`).

## 3. Learning paths

| Format | Best for | Watch for |
|---|---|---|
| Instructor-led course | New tool basics, a whole group at once | Forgotten if not used within weeks |
| Workshop on project data | Firm standards and workflows | Needs prepared data and a facilitator |
| On-the-job coaching | Moving from practitioner to proficient | Needs coach time in the project budget |
| Self-paced (vendor or internal videos) | Refreshers, individual gaps | Low completion without follow-up |
| Lunch-and-learn, community of practice | Sharing tips and lessons | Not a substitute for structured training |

Each path: role, sequence of modules, prerequisites, duration, and the practical task
that proves the level.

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
* Measure impact on projects, not attendance: model checks passing first time, clash
  rework, time to produce deliverables, support tickets per user.
* Review the matrix and paths yearly with the tech radar (`tech-radar-aec`) and the
  standards.

## Pitfalls

* **Vague competencies.** "Knows Navisworks" cannot be assessed; write each one as an
  observable task to the firm standard.
* **Quizzes on menu names.** Prove the level with a checked practical task on real
  (cleaned) project data.
* **Training long before use.** Course content is forgotten within weeks if not used;
  schedule it just before the person needs it on a project.
* **Attendance as impact.** Measure model checks passing first time, rework and tickets
  per user, not hours trained.
* **Duplicated onboarding.** The general first week lives in `onboarding-offboarding`;
  the BIM module adds only standards, CDE, templates and a supervised task.
