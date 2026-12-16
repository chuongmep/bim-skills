---
name: help-desk
description: Runs a service desk process - intake channels and required ticket fields, categories, a priority matrix (impact x urgency), SLAs, response templates (acknowledge, need info, resolved), knowledge base articles, escalation tiers, incident vs problem vs request, metrics (first response time, resolution time, reopen rate, CSAT) and a weekly review. Use when the user sets up or improves a help desk, writes ticket templates or SLAs, defines priorities and escalation, or reviews support metrics. Not for fixing a specific workstation fault (it-support).
---

# Help desk process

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
* Keep categories short (8-15) and two levels at most, e.g. Hardware, Software, Account and access, Network, Printing, Collaboration platform, Request. Review unused and "Other" monthly.

## 3. Priority matrix

| Impact \ Urgency | High (work stopped, deadline today) | Medium (workaround exists) | Low |
|---|---|---|---|
| **Many users / whole site** | P1 | P2 | P3 |
| **Team or key deliverable** | P2 | P3 | P4 |
| **One user** | P3 | P4 | P4 |

## 4. SLAs (set your own targets)

| Priority | First response | Target resolution | Updates |
|---|---|---|---|
| P1 | Minutes | Same day, all hands | Every hour |
| P2 | Within 1 business hour | 1 business day | Twice daily |
| P3 | Same business day | A few days | On change |
| P4 | 1-2 business days | Planned | On change |

Pause the clock only while waiting on the requester; auto-close after an agreed number of reminders.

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

One article per issue: symptom (in the user's words), cause, fix steps, who may do it, last reviewed date. Write an article when a fix is used a second time; link articles from resolved tickets; review stale articles quarterly.

## 8. Incident vs problem

Recurring incidents (e.g. 3+ with the same symptom in a month) open a **problem** record: root cause, workaround published to the KB, permanent fix through change control.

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

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
