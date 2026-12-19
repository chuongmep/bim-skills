---
name: help-desk
description: "Runs a service desk process - intake channels and required ticket fields, categories, a priority matrix (impact x urgency), SLAs, response templates (acknowledge, need info, resolved), knowledge base articles, escalation tiers, incident vs problem vs request, the firm's one IT joiner, mover and leaver checklist (accounts, licences, CDE, VPN, devices), AEC categories (design software licences, CDE access, model performance), metrics (first response time, resolution time, reopen rate, CSAT) and a weekly review. Use when the user sets up or improves a help desk, writes ticket templates or SLAs, defines priorities and escalation, provisions or removes IT access for a starter or leaver, or reviews support metrics. Not for fixing a specific workstation fault (it-support) or the HR side of joining and leaving (onboarding-offboarding)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+ (standard library only)."
---

# Help desk process

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Intake

One front door (portal or shared mailbox that creates tickets); chat and phone are allowed but the agent logs a ticket. Required fields:

| Field | Why |
|---|---|
| Requester, location, device / asset ID | Who and where |
| Summary and description, steps, screenshot or error text | Reproduce |
| Business impact and deadline | Priority |
| Category (below) | Routing |

## 2. Types and categories

* **Incident**: something broken. **Service request**: something new (access, install, equipment). **Problem**: the unknown cause behind repeated incidents.
* Keep categories short (8-15) and two levels at most. Review unused and "Other" monthly.

| Category | Sub-categories (AEC examples) | Route to |
|---|---|---|
| Hardware | Workstation, laptop, monitor, 3D mouse | Service desk |
| Design software | Licence error, crash, install, add-in | Service desk, then `it-support` |
| Model performance | Slow open or sync, file size, warnings | BIM manager (`revit-model-health`); `it-support` if one machine only |
| CDE access | Internal or partner access, sync client, permissions | CDE admin (`cde-administration`) |
| Account and access | Joiner, mover, leaver, password, MFA | Service desk (section 10) |
| Network and VPN | Office, remote, file shares | Systems |
| Printing and plotting | Large-format plotters, PDF printers | Service desk |
| Request | Equipment, new software (`license-management`) | Service desk |

## 3. Priority matrix

| Impact \ Urgency | High (work stopped, deadline today) | Medium (workaround exists) | Low |
|---|---|---|---|
| **Many users / whole site** | P1 | P2 | P3 |
| **Team or key deliverable** | P2 | P3 | P4 |
| **One user** | P3 | P4 | P4 |

A submission or tender deadline within 48 h raises urgency one level (for example a
licence error for one user becomes P2). Record the deadline in the ticket.

## 4. SLAs (set your own targets)

| Priority | First response | Target resolution | Updates |
|---|---|---|---|
| P1 | 15 minutes, by phone or chat, not only e-mail | Same day, all hands | Every hour |
| P2 | Within 1 business hour | 1 business day | Twice daily |
| P3 | Same business day | A few days | On change |
| P4 | 1-2 business days | Planned | On change |

These numbers are starting defaults for a small or mid-size firm, not a benchmark: tune them after three months of data. Pause the clock only while waiting on the requester; auto-close after an agreed number of reminders.

**P1 is a major incident.** Name one incident manager (not the person fixing it), open one status channel or page and post updates there at the stated interval, and hold a post-incident review within 5 working days (cause, timeline, what changes). Security incidents follow `backup-security` §7 from the first hour.

**AEC peaks.** Plotting and licence availability on deadline day are the classic P2s: the day before a known submission, test the plotters and check spare licence seats.

## 5. Response templates

* **Acknowledge**: "Hi {name}, we have your request {ID} ({summary}). Priority {P}; we will update you by {time}."
* **Need info**: "To continue we need: 1) ... 2) ... Reply to this message; we will remind you on {date} and close on {date} if we do not hear back."
* **Resolved**: "Fixed: {what we did}. Cause: {cause}. If it happens again, reply within {n} days to reopen. KB: {link}."

## 6. Escalation tiers

| Tier | Who | Handles |
|---|---|---|
| 0 | Self-service KB, portal | Password reset, how-to |
| 1 | Service desk | Known fixes, requests, triage |
| 2 | Specialists (systems, network, application owners) | Diagnosis, config changes |
| 3 | Vendors, developers | Product defects, licensing back-end |

Escalate with notes, steps tried and logs; the ticket owner stays the single contact.

## 7. Knowledge base

One article per issue, from [assets/kb-article.md](assets/kb-article.md): symptom (in the user's words), cause, fix steps, who may do it, last reviewed date. Write an article when a fix is used a second time; link articles from resolved tickets; review stale articles quarterly.

## 8. Incident vs problem

Recurring incidents (e.g. 3+ with the same symptom in a month) open a **problem** record: root cause, workaround published to the KB, permanent fix through change control (`it-governance` §3). Do not change configuration to fix a root cause inside an incident ticket.

## 9. Metrics and weekly review

| Metric | Watch for |
|---|---|
| First response time, % within SLA | Staffing gaps |
| Resolution time by priority and category | Slow categories |
| Backlog and age | Tickets older than target |
| Reopen rate | Fixes that do not hold |
| CSAT (one-question survey) | Comments, not just scores |
| Top categories and repeat requesters | Problems, training, KB gaps |

Weekly 30-minute review: SLA breaches, oldest tickets, top 5 categories, new problems, KB articles to write, one improvement action with an owner.

Produce the numbers from a ticket export with [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/help-desk/scripts/sla_report.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/help-desk/scripts/sla_report.py) before the review:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/help-desk/scripts/sla_report.py tickets.csv                       # table for the meeting
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/help-desk/scripts/sla_report.py tickets.csv --format json --as-of 2026-12-18
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/help-desk/scripts/sla_report.py tickets.csv --sla P1=0.25:8 --sla P2=1:24
```

The CSV needs `id, priority, category, created, first_response, resolved` and may have
`reopened` (yes/no or a count), `csat` (1-5) and `summary` (comma, semicolon or tab
separated). Times are ISO, `1 Dec 2026 09:00` or slash dates: DD/MM or MM/DD is inferred
from the file, and a file where every slash date is ambiguous stops with exit `2` until you
pass `--date-format dmy` or `mdy`. Times without a zone are in this machine's zone, or in
`--tz +08:00`. The default targets are the table above in
clock hours (first response:resolution; P3 8:72, P4 16:240): override with `--sla`. It
reports % within SLA per priority, backlog by age, top categories, reopen rate, average
CSAT and problem candidates (3 or more tickets in one category in 30 days). A missing first
response is reported as `unanswered` and is a breach once its target has passed; an open ticket past its resolution target
appears as `open_past_target` and counts against the resolution percentage. It counts
clock hours, not business hours, and does not know when the clock was paused: treat it as
a trend, and use the ticketing tool for contract reporting. Tickets it cannot count
(unreadable times, a response before creation, a repeated id) and CSAT outside 1-5 are
listed under `NOT COUNTED` with exit `1`: fix them before quoting the numbers. Exit `0` when
everything was counted, `2` on a missing column or unreadable file.

## 10. Joiners, movers and leavers (IT access)

The firm's one checklist for IT access. HR triggers it (`onboarding-offboarding`); the
service desk runs it as a standard service request, one ticket per person, with the date
and person for each line.

| Order | Item | Joiner (ready before day 1) | Leaver (last day; same hour if dismissed) |
|---|---|---|---|
| 1 | Directory account and SSO groups by role | Create; add role groups | Disable sign-in, revoke sessions and tokens, reset MFA |
| 2 | Email and calendars | Mailbox, distribution lists | Convert to shared mailbox or forward to the manager for an agreed period; out-of-office |
| 3 | Design software licences | Assign via group (`license-management`) | Remove from groups; reclaim seats the same day |
| 4 | CDE and project platforms | Add to projects by role (`cde-administration`) | Remove from every project; check files owned in WIP; stop desktop sync |
| 5 | VPN, remote access, Wi-Fi certificates | Enrol | Revoke |
| 6 | Shared vaults, admin and service accounts | Grant only what the role needs | Rotate any shared secret the person knew |
| 7 | Vendor portals, cloud and AI tools outside SSO | Add from the AI and SaaS registers | Remove; transfer ownership of flows and files (`low-code-automation`) |
| 8 | Devices and phone | Issue from the asset register, enrolled in Intune/SCCM | Collect; check for a data hold; wipe; update the asset register |
| 9 | Building access | Badge | Disable badge |

**Data hold before deletion.** Disable access on time, but before deleting any account or
mailbox or wiping a device (row 8), ask HR or legal whether a data hold applies and record
the answer in the ticket; `onboarding-offboarding` owns the rule.

**Verify identity first.** Before any password reset, MFA reset, new device enrolment
or access change asked for by phone, chat or e-mail, call the person back on the number
in the directory (not the one they give) or confirm with their manager, and record how in
the ticket. The service desk is the main social-engineering route to account takeover;
"I am the director, I am travelling, reset my MFA now" is the classic script. Urgency
never skips the check.

**Movers:** apply the joiner rows for the new role and the leaver rows for access the old
role needed; review licence and CDE access with the new manager within one week.
**Check:** a monthly report of enabled accounts with no HR record, and of licences or CDE
members belonging to disabled accounts.

## Pitfalls

* **Pausing the SLA clock** for anything other than waiting on the requester hides
  backlog.
* **Resetting MFA on a phone call.** Call back on the directory number or confirm with the
  manager first (section 10), however senior or urgent the caller sounds.
* **Repeat incidents closed one by one.** Three or more with the same symptom in a month
  open a problem record.
* **Leaver access half removed.** Disabling sign-in without revoking sessions and
  tokens, rotating shared secrets and transferring owned flows leaves access open.

## Limits

* SLA targets and the priority matrix are defaults to tune, not industry benchmarks.
* The skill does not choose or configure a ticketing tool; open-source options exist
  (for example UVdesk), but the process matters more than the tool.
* `sla_report.py` uses clock hours from the export and cannot see paused time, business
  hours or holidays.
