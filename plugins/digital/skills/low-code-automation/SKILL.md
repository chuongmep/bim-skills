---
name: low-code-automation
description: "Automates office and project workflows without full software development - choosing between Power Automate, n8n, Zapier or Make, Excel and Office Scripts, and Dynamo or pyRevit for Revit-side tasks; connectors and authentication, error handling and retries, logging, ownership and documentation, governance (who may build, data access, approval), and when to escalate to proper code. Use when the user wants to automate a repetitive task (file transfers, notifications, approvals, reports, model exports), picks a low-code tool, or reviews or hands over an existing flow. Not for writing Revit, Rhino or AutoCAD add-ins (programming plugin) or Grasshopper and parametric design (computational-design)."
license: MIT
---

# Low-code automation

## Choosing the tool

| Tool | Good for | Watch out for |
|---|---|---|
| Power Automate | Microsoft 365 flows: SharePoint, Teams, Outlook, approvals, forms | Premium connector licensing; check current terms |
| n8n | Self-hosted or cloud flows, APIs, data stays in your infrastructure | You run and patch it if self-hosted; fair-code Sustainable Use License: internal use is fine, check the terms before embedding it in a service you sell to clients |
| Zapier / Make | Quick SaaS-to-SaaS links, simple triggers | Per-task pricing, data leaves your tenant |
| Excel + Office Scripts / Power Query | Data cleaning, reports, transforms on spreadsheets | Not for multi-user processes |
| Dynamo | Revit model tasks: parameter filling, placement, checks | Version-bound packages; test per Revit version |
| pyRevit | Revit ribbon buttons from small Python scripts | Deployment and updates to all users |

Rule of thumb: use the platform the data already lives in; prefer tools IT already
supports.

## Typical AEC flows

* New file in a CDE or SharePoint folder → check name (see `naming-convention`) → notify.
* Transmittal or RFI form → approval → log in a register → reply.
* Nightly model export (IFC, NWC, PDF) → upload → report. Revit has no supported headless
  mode on a desktop, so pick one of three routes (check current names and terms):
  1. **Cloud models:** Autodesk Automation API (called Design Automation API until 2025)
     runs Revit in the cloud on files in ACC or uploaded files; a developer writes the
     add-in once (`aps-api`); billed per use.
  2. **On-premises models:** a dedicated VM or workstation with Revit installed and
     licensed for this use, an interactive session for a service account, Windows Task
     Scheduler starting a batch tool (pyRevit CLI `pyrevit run`, RevitBatchProcessor or
     a custom add-in) that opens detached copies, exports and closes. Check that the
     licence terms allow unattended use; log each file's result.
  3. **CDE features:** scheduled publishing or export built into the CDE where it exists
     (for example publishing of cloud-workshared models in ACC); no code, least control.
  The flow tool only triggers, moves the outputs and sends the report.
* Clash or QA results → summary table → Teams or email message.
* Timesheet or cost data → cleaned table → dashboard (`powerbi-bim`).

## Building a flow

1. Write the process first: trigger, steps, decisions, output, owner, volume.
2. Connectors and authentication: use a service account or managed identity, not a
   personal login; least privilege; secrets in the platform's vault, never in the flow
   text.
3. Error handling: retry transient failures, catch and route errors to an owner
   channel, make steps idempotent (re-running does not duplicate records).
4. Logging: each run writes start, inputs, outcome and errors to a list or table.
5. Test with copies of real data, including bad inputs, before connecting to live
   folders or models.

## Ownership and documentation

Each flow has a named owner and a deputy, plus one page: purpose, trigger, systems
touched, account used, data accessed, failure behaviour, how to turn it off. Keep one row
per flow in [assets/flow-register.csv](assets/flow-register.csv). Review yearly;
retire flows nobody owns.

## Governance

| Topic | Rule |
|---|---|
| Who may build | Trained makers; production flows approved by IT or the digital lead |
| Environments | Personal sandbox → shared test → production (Power Platform environments) |
| Data access | Power Platform data loss prevention (DLP) policies per environment (or the equivalent in other tools): which connectors may be combined, by data class from `ai-security` |
| Client data | Check contract limits before sending data to external services (`ai-in-aec`) |
| Inventory | Register of all production flows with owner and data accessed |

## When to escalate to code

Move to proper software (programming plugin: `revit-api`, `rhino-api`, `autocad-api`)
or a data platform (`databricks-bim`) when the flow:

* needs complex logic, loops over large data or performance the tool cannot give;
* is business-critical and needs version control, tests and code review;
* has grown past what one page of documentation can explain;
* hits licensing or rate limits that cost more than development.

## Pitfalls

* **Personal logins.** A flow on a person's account stops when they leave; use a
  service account or managed identity and transfer ownership in the leaver checklist.
* **Retries that duplicate.** A retried step that creates records twice corrupts
  registers; make steps idempotent (Building a flow, step 3).
* **Headless Revit.** Desktop Revit has no supported headless mode; pick one of the
  three export routes and check the licence allows unattended use.
* **Licence surprises.** Power Automate premium connectors, Zapier and Make per-task
  pricing, and n8n's Sustainable Use License for services sold to clients: check the
  terms before building.
* **Dynamo package versions.** Packages are bound to a Revit version; test each graph
  on every version in use.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
