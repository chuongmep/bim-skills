---
name: meeting-notes
description: "Prepares and records meetings so decisions and actions are not lost - agenda with outcomes and time boxes, pre-reads, note-taking during the meeting, minutes with decisions, actions (owner, due date) and open issues, turning a transcript or rough notes into clean minutes, action logs carried between recurring meetings, and the follow-up email. Use when the user writes an agenda, takes or cleans up notes, summarises a meeting transcript or recording, writes minutes, or tracks actions across a meeting series. Not for long reports (document-writer), composing other emails (email-writer) or BIM coordination and clash review meetings (coordination-meeting)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; no other dependencies."
---

# Meeting notes

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Agenda

| Item | Content |
|---|---|
| Purpose | One line: what the meeting must achieve |
| Outcomes | Decisions needed, information to share, input wanted |
| Items | Topic, owner, time box, type (decide, discuss, inform) |
| Pre-reads | Linked, sent at least a day before, with what to look at |
| Attendees | Required vs optional; who decides |

Put decisions first, while people are fresh. Drop "inform" items that an email can do.
Recurring meetings start with the open actions from last time.

## 2. Minutes

```
Meeting:   [name] M07        Date/time: [date, time, time zone]
Status:    Draft v1 (approved at: [next meeting])
Attendees: [names, organisation]   Apologies: [names]

Decisions
M07-D1  [what was decided, scope, condition]     - decided by [name/role]
        (supersedes M03-D2, if it changes an earlier decision)

Actions
#       Action (verb first)                 Owner     Due
M07-A1  Send revised proposal to ...        [name]    [date]

Discussion (only what the decisions and actions need)
1. [topic] - [key points, options, reasons]

Open issues / risks
- [issue] - next step - owner

Next meeting: [date, time]
```

* Decisions and actions first; discussion is supporting record, kept short.
* Every action has one owner (a person, not a team) and a date.
* Write what was agreed, not who said what, unless attribution matters (contractual,
  technical sign-off, or the group asked for it).
* Neutral wording: no opinions or characterisation of people.
* Mark anything unclear as `[to confirm: ...]` rather than guessing.
* Number decisions and actions uniquely across the series (`M07-A3`: meeting 7, action
  3). `A1` repeats every meeting and breaks the action log.
* Minutes stay `Draft` until the meeting approves them, usually at the next meeting;
  then mark them `Approved` with the date.
* Formal board or committee minutes also record quorum, declarations of interest, the
  exact wording of each resolution and the vote. Follow the organisation's governing
  rules and never summarise a resolution.

## 3. From a transcript or rough notes

1. Identify the decisions, actions and open issues first; then the topics. For a long
   transcript (over about an hour), extract them section by section and then merge, so
   nothing in the middle is lost.
2. Keep the timestamp (`[00:23:15]`) of every decision and action in your working notes,
   so the chair can check it against the recording.
3. Merge repeated discussion; drop small talk and side remarks.
4. Keep numbers, dates, names, document references exactly as said; flag conflicts.
5. Do not invent owners or dates; leave them `[owner?]` for the chair to fill.
6. Respect confidentiality: remove personal remarks and anything flagged off the record.
7. Recordings and AI transcripts: confirm that attendees were told the meeting was
   recorded, and keep the transcript only as long as the minutes need it (follow the
   organisation's retention rules).

## 4. Action log for a series

Keep one log across the meetings: ID, action, owner, raised date, due date, status
(open, done, dropped with reason), notes. Overdue is computed from the due date, not
typed. Review overdue items first each time. Keep a decision register the same way (ID,
decision, date, decided by, superseded by). A spreadsheet works; build it with
`spreadsheet-builder`.

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/meeting-notes/scripts/action_log.py actions.csv --today 2027-03-10                    # check the log
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/meeting-notes/scripts/action_log.py actions.csv new-m08.csv --output actions.csv      # merge new actions in
```

`https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/meeting-notes/scripts/action_log.py` reads one or more CSV logs (columns `id`, `action`, `owner`,
`due`, `status`; later files update earlier rows with the same ID) and reports actions
without an ID, text, owner or due date, owners that are a team or company (`--team-words`
adds your own), overdue open actions, unknown statuses and colliding IDs.

An ID may only ever mean one action. When the same ID arrives with a different action text
(`id-conflict`) or twice in one file, `--output` writes nothing and exits 2: give the new
action its own ID. Use `--force` only when the text was reworded for the same action.

Run it before each meeting and put the overdue list at the top of the agenda.

## 5. Send

Send the minutes within one working day with a short email (`email-writer`): decisions,
actions with owners, link to the full notes, deadline for corrections. Corrections go
into the next version, noted at the top.

## Pitfalls

* Speaker labels from automatic transcription are often wrong; confirm who said or agreed
  something before attributing a decision to a name.
* Recording a discussion as a decision: write it as a decision only when the meeting
  clearly agreed it; otherwise it is an open issue.
* Relative due dates ("next week", "end of month"): convert them to dates from the meeting
  date.
* A team or company as action owner ("the design team", "the client"): name one person.

## Limits

* Automatic transcripts mishear numbers, names and technical terms, and speaker
  labels are often wrong. Agreement shown by a nod or silence is not in the transcript.
* The skill cannot tell who has the authority to decide; the chair confirms decisions.
* `action_log.py` checks the log's form (owner, date, status), not whether an action was
  really done.
