---
name: technology-adoption
description: "Rolls out a chosen tool, platform or standard across a firm so people actually use it - readiness check, pilot to rollout stages, champions network, communication plan, training and support at go-live, integrating with templates and IT deployment, retiring the old tool (read-only access that still needs a licence or viewer, what data migrates, dual-running cost), adoption metrics and feedback, and handling resistance. Use when the user plans the rollout of new software (a CDE, a renderer, an AI tool, a new Revit template), wants better adoption of a tool the firm already bought, or plans a switch from one tool to another. Not for deciding whether to adopt (innovation-proposal, tech-radar-aec) or the training curriculum itself (training-program)."
license: MIT
---

# Technology adoption

## 1. Ready before rollout

| Check | Ready when |
|---|---|
| Decision | Pilot report approved (`innovation-proposal`), radar ring Adopt (`tech-radar-aec`) |
| Standard | How the firm uses it is written: templates, settings, naming, workflows |
| IT | Packaged and deployable, licences assigned (`software-deployment`, `license-management`) |
| Training | Role-based modules ready (`training-program`) |
| Support | Who answers questions, help desk categories and FAQ (`help-desk`) |
| Data and security | Approved for the data classes it will hold (`ai-security` table; `backup-security` for backups) |

## 2. Stages and gates

Set the thresholds with the sponsor before go-live. The 70% and 50% weekly-active figures
below are starting assumptions, not industry benchmarks.

| Stage | Who | Move on when |
|---|---|---|
| Pilot (done) | One or two teams | Pilot report approved |
| Early adopters | Willing teams, one champion each | ≥ 70% of licensed users active weekly for 4 weeks; no open P1/P2 tickets for 2 weeks; champion sign-off |
| Rollout by wave | By office, discipline, or new projects first | Same gate per wave; a wave below 50% weekly active after 4 weeks gets extra support before the next wave starts |
| Standard practice | Everyone | New way is the default in templates and project start-up checklists |
| Retire the old way | IT | Old tool read-only from go-live + 90 days (D+90); licences removed at the next renewal; old templates archived |

Do not switch tools mid-stage on live projects unless the benefit is clear and agreed;
those projects finish on the old tool, read-only access stays as long as they need it.

## 3. Retiring the old tool: data and cost

* **Read-only is not free.** Many vendors need an active subscription even to open
  files. Confirm a free viewer exists, or export everything to an open or archive format
  (PDF, IFC, BCF, CSV) before licences lapse, and keep the export with the project
  record.
* **Plan the migration explicitly.** Markups, issues, comments, approvals and history
  often do not move between tools (markup tools, issue trackers, CDEs). List what is
  migrated, what is archived and what is lost, and tell users before D0.
* **Budget dual running** from D0 to D+90: both licences, both support routes and
  double training. Leave it out and the business case looks better than it is.

## 4. Champions

One per team or office, trained first, with time allowed in their week (for example
2 hours), meeting the digital team every two weeks during rollout.

## 5. Communication plan

| Day | Channel | Message |
|---|---|---|
| D−30 | All-staff email, team meetings | Why (business reason), what changes for whom, dates |
| D−14 | Intranet page | How-to, training dates, FAQ, support channel |
| D−7 | Email to the wave | Training booked, what to prepare, champion's name |
| D0 | Chat channel, champions on the floor | How to start, first tasks, where to get help |
| D+14 | Email | Early results, tips, fixes made after feedback |
| D+60 | Email | Reminder: old tool read-only from D+90 |
| D+90 | Email, IT change | Old tool read-only; where old files are |

## 6. Measure adoption

* Leading: licences activated, weekly active users, projects set up on the new
  standard, help-desk tickets by topic (`help-desk`). Where the numbers come from:
  * Vendor desktop and cloud tools: the vendor's usage report in its admin portal
    (Autodesk, Bentley and others; see `license-management` §2). These show sign-ins
    or days of use for named-user products, not depth of use; pair them with the
    outcome metric.
  * Microsoft 365 and Teams apps: Microsoft 365 admin center usage reports.
  * Network-licensed tools: licence server logs (`license-management`).
  * In-house add-ins and scripts: a usage log written by the tool itself (with staff
    informed).
* Outcome: the metric that justified the tool (`innovation-proposal`).
* Slow waves need support, not reminders; ask why (missing training, a real workflow
  gap, too much at once, no visible benefit) and fix the cause.

## Limits

* The skill plans the rollout; it cannot make a poor tool succeed. If the pilot's outcome
  metric does not hold at scale, stop or go back to `innovation-proposal`.
* Usage data depends on what each vendor reports; desktop tools without usage reports
  need licence-server logs or self-reporting.
* Gates and dates (D+90, 4 weeks) are defaults to agree with the sponsor.

## Pitfalls

* **The old way never retired.** Without a read-only date (D+90) and licence removal at
  renewal, both tools run for years and the new one stays optional.
* **Activations as adoption.** An activated licence is not use; track weekly active
  users and the outcome metric from the pilot.
* **Reminders for slow waves.** Ask why (training, workflow gap, too much at once) and
  fix the cause instead.
