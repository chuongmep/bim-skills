---
name: meeting-notes
description: "Prepares and records meetings so decisions and actions are not lost - agenda with outcomes and time boxes, pre-reads, note-taking during the meeting, minutes with decisions, actions (owner, due date) and open issues, turning a transcript or rough notes into clean minutes, action logs carried between recurring meetings, and the follow-up email. Use when the user writes an agenda, takes or cleans up notes, summarises a meeting transcript or recording, writes minutes, or tracks actions across a meeting series. Not for long reports (document-writer), composing other emails (email-writer) or BIM coordination and clash review meetings (coordination-meeting)."
license: MIT
---

# Meeting notes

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
Meeting:   [name]            Date/time: [date, time, time zone]
Attendees: [names, organisation]   Apologies: [names]

Decisions
D1  [what was decided, scope, condition]            - decided by [name/role]

Actions
#   Action (verb first)                 Owner     Due
A1  Send revised proposal to ...        [name]    [date]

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

## 3. From a transcript or rough notes

1. Identify the decisions, actions and open issues first; then the topics.
2. Merge repeated discussion; drop small talk and side remarks.
3. Keep numbers, dates, names, document references exactly as said; flag conflicts.
4. Do not invent owners or dates; leave them `[owner?]` for the chair to fill.
5. Respect confidentiality: remove personal remarks and anything flagged off the record.

## 4. Action log for a series

Keep one log across the meetings: ID, action, owner, raised date, due date, status
(open, done, overdue, dropped with reason), notes. Review overdue items first each time.
A spreadsheet works; build it with `spreadsheet-builder`.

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
* A team or company as action owner ("MEP", "the client"): name one person.
