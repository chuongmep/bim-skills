---
name: coordination-meeting
description: Prepare and run BIM design coordination meetings - agenda, clash and issue review pack, decision log, minutes with actions, and a clash status tracker that carries issues across meetings. Use when the user asks to prepare a coordination or clash review meeting, write meeting minutes or an agenda for BIM coordination, track clash status over time, or report coordination progress (open/closed clashes per discipline).
---

# Coordination meeting

A coordination meeting exists to make decisions on open issues. Everything in this skill
serves that: a short agenda, a pack built from triaged clashes, decisions written down,
and a tracker that carries actions to the next meeting.

## Before the meeting (pack)

1. Run the clash matrix on the latest shared models (`clash-detection`, or Navisworks).
2. Triage (`clash-triage`) and keep only groups that need a decision. Internal clashes
   go straight to the owning team; they do not need meeting time.
3. Update `templates/clash-tracker.csv`: add new groups, close resolved ones, keep the
   `key`/clash GUID so the same issue is recognised across runs.
4. Fill `templates/agenda.md`: one line per decision needed, owner, time box.
5. Send the agenda, the tracker and the viewpoints/BCF at least one working day before.

## During

* Review by area (grid/level) or by package, not clash by clash.
* For each item record: decision, owner, due date, the model or document that changes.
* Anything without a decision becomes an action ("ARC to confirm ceiling height by ...").
* Approve false positives explicitly and change the clash matrix so they stop appearing.

## After

1. Write minutes from `templates/minutes.md` the same day. Decisions and actions only,
   no transcript.
2. Update the tracker statuses and due dates; publish the BCF/issue updates in the CDE.
3. Report progress: counts by status and by responsible discipline, trend since last
   meeting (opened, closed, overdue).

## Tracker columns (`templates/clash-tracker.csv`)

| Column | Content |
|---|---|
| `id` | issue or group id (CG-0001, NW-0012) |
| `key` | stable key (clash `key` or Navisworks GUID) to match across runs |
| `title` | short description |
| `test` | clash test name |
| `area` | level / grid / zone |
| `severity` | critical, major, minor, info |
| `responsible` | discipline or company |
| `assigned_to` | person |
| `status` | open, in-progress, resolved, closed |
| `raised` / `due` / `closed` | ISO dates (YYYY-MM-DD) |
| `decision` | what was agreed |
| `bcf_guid` | BCF topic GUID if published |
| `notes` | anything else |

## Progress metrics worth showing

* Open critical/major issues per discipline (bar chart).
* Opened vs closed per week (line chart).
* Overdue actions list (due date passed, status not closed).
* Average age of open issues.

Keep the meeting under an hour. If the pack has more than about 25 decisions, split it by
area or discipline.
