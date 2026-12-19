---
name: coordination-meeting
description: "Prepare and run BIM design coordination meetings - agenda, clash and issue review pack, decision log, minutes with actions, and a clash status tracker that carries issues across meetings. Use when the user asks to prepare a coordination or clash review meeting, write meeting minutes or an agenda for BIM coordination, track clash status over time, or report coordination progress (open/closed clashes per discipline). Not for general meeting minutes (meeting-notes), RFIs (rfi-writer) or grouping clashes (clash-triage)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Coordination meeting

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

A coordination meeting exists to make decisions on open issues. Everything in this skill
serves that: a short agenda, a pack built from triaged clashes, decisions written down,
and a tracker that carries actions to the next meeting.

## Before the meeting (pack)

0. **Freeze a data drop.** Every discipline shares its model in the CDE by a fixed day;
   the clash run uses only those versions, and the agenda lists their revisions. No model
   in the drop, no decision on its issues.
1. Run the clash matrix on the drop (`clash-detection`, or Navisworks), with the same
   matrix and tolerances as last time (record the matrix version on the agenda).
2. Triage (`clash-triage`) and keep only groups that need a decision. Internal clashes
   go straight to the owning team; they do not need meeting time.
3. Update the tracker (copy `assets/clash-tracker.csv` once):

   ```bash
   uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/coordination-meeting/scripts/update_tracker.py clash-tracker.csv triaged.json --in-place
   ```

   It matches rows by `data.key` (stable across runs; ids such as `CG-0001` are
   renumbered), adds new issues, marks rows whose key disappeared as `resolved` with the
   run date in `closed`, reopens `resolved` rows that come back, keeps a status people
   typed (`in-progress`) and does not reopen accepted clashes (`approved`, or `closed` with
   a `decision`) unless new clashes joined an accepted group: then the row reopens, with a
   note and a warning. It keeps `decision`, `due`, `assigned_to` and `notes`, fills `area` from
   `clash-triage --locate`, prints opened / closed / reopened / open / overdue / average
   open age, and appends that line with the number of models and tests to
   `<tracker name>-history.csv` next to the tracker (`clash-tracker-history.csv` for
   `clash-tracker.csv`; `--no-history` to skip).
   A row is only closed when its test ran: the run's `coverage` block (written by
   `clash-detection`, kept by `clash-triage`) or `--tests "01 STR x HVAC (hard)" ...` says
   which tests ran. A present but **empty** coverage list (every test skipped) closes
   nothing; navisworks or older runs have neither, so every missing key is closed and the
   script names the tests without issues — check that they really ran.
   Exit 1: written, but the tracker has dates that are not `YYYY-MM-DD` or unknown status
   labels (named on stderr). Exit 2: bad input, for example one key on two rows.
4. Fill `assets/agenda.md`: one line per decision needed, owner, time box.
5. Send the agenda, the tracker and the viewpoints/BCF at least one working day before.

## During

* Review by area (grid/level) or by package, not clash by clash.
* For each item record: decision, owner, due date, the model or document that changes.
* Anything without a decision becomes an action ("ARC to confirm ceiling height by ...").
* A decision needs the person with authority for it (lead designer, discipline lead), not
  the coordinator. Write that person's name next to each decision in the minutes.
* Approve single clashes (`clash-triage --group-by none`), not groups: the decision then
  covers exactly what was reviewed.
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
| `status` | open, in-progress, resolved, closed, approved (accepted clash, stays accepted) |
| `raised` / `due` / `closed` | ISO dates (YYYY-MM-DD) |
| `decision` | what was agreed |
| `bcf_guid` | BCF topic GUID if published |
| `notes` | anything else |
| `member_keys` | written by the script: the clashes in the row when it was last updated or accepted; do not edit |

Your own extra columns are kept.

## Progress metrics

`update_tracker.py` prints the counts for the run and keeps one line per run in the
history CSV; chart it with `bim-data-analysis` or `powerbi-bim` (open critical/major per
discipline, opened vs closed per week, overdue list, average age). Trends are only valid
with the same matrix and tolerances and the same models and tests; the script warns when
a run has fewer models or tests than the last one.

Keep the meeting under an hour. If the pack has more than about 25 decisions, split it by
area or discipline.

## Limits

* The tracker cannot tell a fixed clash from a clash that was not looked for: a missing
  key means "not found this run". The test guard helps only when the run says which tests
  ran; a model left out of the federation still closes its clashes. Rows with no test name
  are kept open while coverage is known.
* Keys come from the clash tool. A re-export that changes GlobalIds (or Navisworks element
  IDs) makes every clash new and closes the old rows.
* It keeps one CSV; it does not sync with BCF servers, ACC or the CDE. Publish the BCF
  separately (`bcf-workflow`).

## Pitfalls

* A row whose key is missing from the run is marked `resolved`. Run the same tests on the
  full model set before updating: a model or test left out closes its clashes falsely.
* A group's key follows its anchor element, so grouped triage output can close one row
  and open another for the same problem. Use `clash-triage --group-by none` for exactly
  one row per clash.
* A group keeps its key when new clashes join it. The script reopens an accepted group only
  if `member_keys` is filled; for a tracker from before that column it warns once, so check
  those groups by hand.
* A false positive left as `resolved` reopens when it comes back. Set it to `approved`
  with the reason in `decision`, and fix the clash matrix.
