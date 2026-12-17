---
name: coordination-meeting
description: "Prepare and run BIM design coordination meetings - agenda, clash and issue review pack, decision log, minutes with actions, and a clash status tracker that carries issues across meetings. Use when the user asks to prepare a coordination or clash review meeting, write meeting minutes or an agenda for BIM coordination, track clash status over time, or report coordination progress (open/closed clashes per discipline). Not for general meeting minutes (meeting-notes), RFIs (rfi-writer) or grouping clashes (clash-triage)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Coordination meeting

A coordination meeting exists to make decisions on open issues. Everything in this skill
serves that: a short agenda, a pack built from triaged clashes, decisions written down,
and a tracker that carries actions to the next meeting.

## Before the meeting (pack)

1. Run the clash matrix on the latest shared models (`clash-detection`, or Navisworks).
2. Triage (`clash-triage`) and keep only groups that need a decision. Internal clashes
   go straight to the owning team; they do not need meeting time.
3. Update the tracker (copy `assets/clash-tracker.csv` once):

   ```bash
   uv run scripts/update_tracker.py clash-tracker.csv triaged.json --in-place
   ```

   It matches rows by `data.key` (stable across runs; ids such as `CG-0001` are
   renumbered), adds new issues, marks rows whose key disappeared as `resolved` with the
   run date in `closed`, reopens `resolved` rows that come back, keeps a status people
   typed (`in-progress`) and never reopens accepted clashes (`approved`, or `closed` with
   a `decision`). It keeps `decision`, `due`, `assigned_to` and `notes`, prints opened /
   closed / reopened / open / overdue / average open age, and appends that line to
   `clash-tracker-history.csv` (`--no-history` to skip).
4. Fill `assets/agenda.md`: one line per decision needed, owner, time box.
5. Send the agenda, the tracker and the viewpoints/BCF at least one working day before.

## During

* Review by area (grid/level) or by package, not clash by clash.
* For each item record: decision, owner, due date, the model or document that changes.
* Anything without a decision becomes an action ("ARC to confirm ceiling height by ...").
* Approve false positives explicitly: set the row to `approved` with the reason in
  `decision` (it stays approved in later runs), list it under "Approved (accepted)
  clashes" in the minutes, and change the clash matrix so it stops appearing.

## After

1. Write minutes from `assets/minutes.md` the same day. Decisions and actions only,
   no transcript.
2. Update the tracker statuses and due dates; publish the BCF/issue updates in the CDE.
3. Report progress: counts by status and by responsible discipline, trend since last
   meeting (opened, closed, overdue).

## Tracker columns (`assets/clash-tracker.csv`)

| Column | Content |
|---|---|
| `id` | issue or group id (CG-0001, NW-0012) |
| `key` | stable key (`data.key` from clash-detection, clash-triage or the Navisworks GUID) to match across runs |
| `title` | short description |
| `test` | clash test name |
| `area` | level / grid / zone |
| `severity` | critical, major, minor, info |
| `responsible` | discipline or company |
| `assigned_to` | person |
| `status` | open, in-progress, resolved, closed, approved (accepted clash, never reopened) |
| `raised` / `due` / `closed` | ISO dates (YYYY-MM-DD) |
| `decision` | what was agreed |
| `bcf_guid` | BCF topic GUID if published |
| `notes` | anything else |

## Progress metrics worth showing

`update_tracker.py` prints the counts for the run and keeps one line per run in
`clash-tracker-history.csv`; chart it with `bim-data-analysis` or `powerbi-bim`.

* Open critical/major issues per discipline (bar chart).
* Opened vs closed per week (line chart).
* Overdue actions list (due date passed, status not closed).
* Average age of open issues.

Keep the meeting under an hour. If the pack has more than about 25 decisions, split it by
area or discipline.

## Pitfalls

* A row whose key is missing from the run is marked `resolved`. Run the same tests on the
  full model set before updating: a model or test left out closes its clashes falsely.
* A group's key follows its anchor element, so grouped triage output can close one row
  and open another for the same problem. Use `clash-triage --group-by none` for exactly
  one row per clash.
* A false positive left as `resolved` reopens when it comes back. Set it to `approved`
  with the reason in `decision`, and fix the clash matrix.
* The copied `assets/clash-tracker.csv` holds an example row; delete it before the first
  update, or the first run marks it resolved and counts it as closed.
