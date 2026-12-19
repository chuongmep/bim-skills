---
name: low-code-automation
description: "Automates office and project workflows without full software development - choosing between Power Automate, n8n, Zapier or Make, Excel and Office Scripts, and Dynamo or pyRevit for Revit-side tasks; platform limits and throttling, webhooks instead of polling, connectors and authentication, idempotent steps and retries, logging, ownership, a flow register with a checking script, governance, licence traps, and when to escalate to proper code. Use when the user wants to automate a repetitive task (file transfers, notifications, approvals, reports, model exports), picks a low-code tool, or reviews or hands over an existing flow. Not for writing Revit, Rhino or AutoCAD add-ins (programming plugin), Dynamo graphs (dynamo), pyRevit buttons (pyrevit) or Grasshopper and parametric design (computational-design)."
license: MIT
compatibility: "The register check needs uv and Python 3.10+ (standard library only)."
---

# Low-code automation

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Choosing the tool

| Tool | Good for | Watch out for |
|---|---|---|
| Power Automate | Microsoft 365 flows: SharePoint, Teams, Outlook, approvals, forms | Premium connectors need premium licences; request limits per licence (section 2) |
| n8n | Self-hosted or cloud flows, APIs, data stays in your infrastructure | You patch it if self-hosted. Sustainable Use License: internal use and building workflows for clients are allowed; letting clients build or edit workflows on your instance, or white-labelling, needs a commercial licence |
| Zapier / Make | Quick SaaS-to-SaaS links, simple triggers | Zapier bills per task, Make in credits (since August 2025; one credit per operation, more for Make's own AI features); data leaves your tenant |
| Excel + Office Scripts / Power Query | Data cleaning, reports, transforms on spreadsheets | Not for multi-user processes |
| Dynamo | Revit model tasks | Owned by `dynamo` |
| pyRevit | Revit ribbon buttons from small Python scripts | Owned by `pyrevit` |

Rule of thumb: use the platform the data already lives in; prefer tools IT already
supports. Licence facts last verified: 2026-12-17 (n8n licence FAQ, Make help centre).

## 2. Limits that decide the design

Power Automate (cloud flows; Microsoft Learn "Limits of automated, scheduled, and
instant flows", last verified: 2026-12-17; values change, check the page):

| Limit | Value |
|---|---|
| Run duration | 30 days, then pending steps (approvals) time out |
| Actions per flow | 500 (use child flows) |
| Apply to each items | 5,000 on low-profile licences (Microsoft 365, Free), 100,000 otherwise |
| Platform requests per 24 h | about 10,000 (low), 200,000 (medium), 500,000 (high profile); shared by all of one user's flows after the licensing transition |
| Flows | Not triggered for 90 days may be turned off (non-premium owners); consistently throttled for 14 days are turned off |

Connectors such as SharePoint and Outlook throttle on their own, well below these
numbers. A nightly job over thousands of files belongs in code or a data pipeline.

Triggers: prefer event webhooks (APS webhooks for ACC, SharePoint webhooks) to polling.
Polling every few minutes burns request quota and still misses events in bursts.

## 3. Typical AEC flows

* New file in a CDE or SharePoint folder → check name (`naming-convention`) → notify.
* Transmittal or RFI form → approval → log in a register → reply.
* Nightly model export (IFC, NWC, PDF) → upload → report. Revit has no supported headless
  mode on a desktop, so pick one of three routes (check current names and terms):
  1. **Cloud models:** Autodesk Automation API (called Design Automation API until
     2025-06; the Revit engine is "Revit Automation API") runs Revit in the cloud on
     files in ACC or uploaded files; a developer writes the add-in once (`aps-api`);
     billed per use.
  2. **On-premises models:** a dedicated VM or workstation with Revit licensed for this
     use, an interactive session for a service account, Windows Task Scheduler starting
     a batch tool (pyRevit CLI `pyrevit run`, RevitBatchProcessor or a custom add-in)
     that opens detached copies, exports and closes. Check the licence allows unattended
     use; log each file's result.
  3. **CDE features:** scheduled publishing or export built into the CDE (for example
     publishing of cloud-workshared models in ACC); no code, least control.
  The flow tool only triggers, moves the outputs and sends the report.
* Clash or QA results → summary table → Teams or email message.
* Timesheet or cost data → cleaned table → dashboard (`powerbi-bim`).

## 4. Building a flow

1. Write the process first: trigger, steps, decisions, output, owner, volume per day.
2. Check volume against section 2 before building.
3. Connectors and authentication: service account or managed identity, least privilege,
   secrets in the platform's vault, never in the flow text.
4. Idempotency: before creating a record, look it up by a natural key (file name plus
   revision, RFI number); a retried step then updates instead of duplicating.
5. Errors: retry transient failures with back-off, route the rest to an owner channel.
6. Logging: each run writes start, inputs, outcome and errors to a list or table.
7. Test with copies of real data, including bad inputs and a burst of events.

## 5. Ownership, register and governance

Each flow has a named owner and a deputy, plus one page: purpose, trigger, systems,
account, data accessed, failure behaviour, how to turn it off. Keep one row per flow in
[assets/flow-register.csv](assets/flow-register.csv) and check it before each yearly
review or a leaver's last day:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/low-code-automation/scripts/flow_register_check.py assets/flow-register.csv               # table
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/low-code-automation/scripts/flow_register_check.py register.csv --format issues --strict  # issues@1
```

It flags missing owner or deputy, personal run-as accounts, no off switch, overdue
reviews, tests older than 12 months, data classes outside the `ai-security` table and
Restricted data on external SaaS (Zapier, Make, n8n cloud; write `n8n cloud` or
`n8n self-hosted`). Several classes: `Restricted; Internal`. "TBD" or "none" counts as
empty. Exit 1 on findings. The account check is a name heuristic: confirm by hand.

| Topic | Rule |
|---|---|
| Who may build | Trained makers; production flows approved by IT or the digital lead |
| Environments | Personal sandbox → shared test → production (Power Platform environments) |
| Data access | Power Platform data loss prevention (DLP) policies per environment, by data class from `ai-security` |
| Client data | Check contract limits before sending data to external services (`ai-in-aec`) |

## 6. When to escalate to code

Move to proper software (`revit-api`, `rhino-api`, `autocad-api`) or a data platform
(`databricks-bim`) when the flow needs complex logic or large loops, is business-critical
and needs version control, tests and review, has outgrown one page of documentation, or
hits limits that cost more than development.

## Limits

* Low-code cannot process geometry or large models, and gives no multi-step
  transactions with rollback: a failure halfway leaves partial results.
* A solution export is not version control; there is no line-by-line review like git.
* Revit-side automation still needs a licensed Revit session or the cloud Automation API.
* Platform limits above are Microsoft's published values on the check date; actual
  throttling can come earlier.

## Pitfalls

* **Personal logins.** A flow on a person's account stops when they leave; transfer
  ownership in the leaver checklist.
* **Licence surprises.** Premium connectors, Make credits for AI modules, n8n hosted for
  clients to edit.
* **Revit runtime changes.** Revit 2025 and 2026 started on .NET 8; 2026.5 and 2027 run
  on .NET 10 (2025.5 was planned to follow: check the build). Packages built for 2024 and
  earlier (.NET Framework) often do not load, and a package with an old dependency can
  break on a point update. Test each graph and add-in on the exact build in use, including
  the cloud Automation engine, whose Revit 2026 version was scheduled to move to 2026.5 on
  2026-09-21 (Autodesk and APS blogs, last verified: 2026-12-19; porting: `revit-api`).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
