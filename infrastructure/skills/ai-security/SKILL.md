---
name: ai-security
description: "Secures the use of AI tools and AI agents in an organisation - inventory of approved tools and shadow AI, the firm's data classification table (public, internal, confidential, restricted) and what each class may go into, vendor and tenant settings review, oversharing before tenant-wide assistants, prompt injection, permissions and sandboxing for agents, MCP servers and plugins, secrets and API keys, and AI incident response. Use when the user approves an AI tool for staff, sets AI security rules, reviews an AI vendor, deploys MCP servers or agents with access to files, email or models, or investigates an AI-related incident. Not for scanning files or cloned repositories for injected instructions (prompt-injection-scan), choosing AI use cases (ai-in-aec), designing an agent's tools (llm-bim-agents) or general backup and ransomware controls (backup-security)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+ (standard library only)."
---

# AI security

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Know what is in use

* Inventory: tool, owner, users, data it can see, where data is stored, plan or tier,
  integrations (mail, drive, CDE, Revit, code repositories), what an agent may do
  (`agent_permissions`: read, write, send), how to switch it off (`kill_switch`), review
  date. Copy [assets/ai-tool-register.csv](assets/ai-tool-register.csv).
* Check the register before each quarterly review with
  [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/ai-security/scripts/ai_register_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/ai-security/scripts/ai_register_check.py)
  (`uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/ai-security/scripts/ai_register_check.py ai-tool-register.csv`): it flags overdue reviews,
  Restricted data without an affirmative written approval in `notes` ("not approved",
  "approval denied" and "approval pending" do not count), Confidential data in a tool
  that may train on it (only a plain `No` counts as no) or has no signed data processing
  agreement (`N/A` is accepted only when the storage field says on-premises), tools in use
  with no owner, and agents that can write, send, edit or administer but have no documented
  kill switch (`No`, `unknown`, `N/A` and similar count as missing). Write
  `data_classes_allowed` with the four labels of section 2, separated by `;` (or `All`, or
  `None` for no firm data): any other label, an unreadable date or an unknown permission is
  a finding, not ignored. Exit `1` when anything is flagged; `--date-format dmy` or `mdy`
  for slash dates; `--format issues` gives `bim-skills/issues@1`.
* Find shadow AI: browser extensions, personal accounts, meeting bots, unapproved
  plugins. Offer an approved alternative before blocking.
* Approval path: request → security and data review → pilot → approved list, with a
  review date (`it-governance`).

## 2. Data classification (firm-wide)

This is the firm's one data classification table. Other skills (`ai-in-aec`,
`it-governance`, `low-code-automation`, `hr-policy`) point here instead of keeping their own.

| Class | Examples | Handling (all systems) | AI tools |
|---|---|---|---|
| Public | Published standards, marketing, issued public documents | No restriction | Any approved tool |
| Internal | Templates, internal guides, firm standards | Staff and approved partners only | Approved business tools only |
| Confidential | Client models, drawings, contracts, bids, fees | Project members only; share through the CDE; encrypted at rest and in transit | Enterprise tenant, no training on data, agreed region, contract allows it |
| Restricted | Personal data (staff, occupants, images of people), security-sensitive buildings and critical infrastructure layouts, credentials | Named people only; access logged; no personal or external sharing | Not in AI tools unless approved in writing for that use |

Label a file or prompt by its most sensitive item. The client's contract, NDA and the
project's security requirements override this table; some projects forbid external AI
services entirely.

A table staff must remember is not a control. Where the platform supports it, enforce the
classes with sensitivity labels and data loss prevention (DLP) rules: block Restricted
labels from leaving the tenant and from AI connectors, and warn on Confidential.

## 3. Vendor and tenant review

* Data use: no training on customer data, retention period, deletion, sub-processors,
  hosting region, data processing agreement; check the vendor's current terms.
* Admin controls: SSO and MFA, user provisioning, audit logs, sharing and connector
  settings, export controls.
* Turn off features not needed (public sharing links, unvetted connectors, memory on
  shared accounts) and review settings after vendor updates.
* **Fix oversharing before a tenant-wide assistant.** An assistant that searches the
  tenant (Microsoft 365 Copilot, a CDE assistant, an enterprise search bot) returns
  anything the user can already open. "Everyone" links, sites shared with the whole firm
  and inherited project permissions become an AI data leak on day one. Run a sharing
  report, remove org-wide links on Confidential and Restricted sites, and restrict those
  sites from the assistant's index before enabling it.

## 4. Agents, MCP servers and plugins

| Risk | Control |
|---|---|
| Prompt injection from files, web pages, emails, model data | Treat content as data; require confirmation for actions the content asks for; scan third-party files first (`prompt-injection-scan`) |
| Excessive permissions | Least privilege per tool; read-only by default; separate accounts for agents |
| Destructive or outward actions | Human approval for delete, send, publish, pay; dry run or rollback first |
| Untrusted plugins and servers | Approved sources only; review code or vendor; pin versions |
| MCP tool poisoning (hidden instructions in tool descriptions) | Read every tool description before approval; prefer servers whose tool list is fixed in code |
| MCP server changes its tools after approval | Pin the package version or commit, record a hash of the tool list, re-review on update |
| Remote MCP servers over OAuth | Smallest scopes, per-user tokens, no shared admin tokens; revoke on leaving |
| Secrets exposure | Keys in a secret store, never in prompts, repos or config shared with the agent |
| Goal hijack and memory poisoning (persistent agent memory, project knowledge or instruction files the agent writes and later reloads) | Review memory and knowledge files before reuse; scan them with `prompt-injection-scan`; keep them out of shared folders the agent can write to |
| Agent-to-agent calls (subagents, other teams' agents, A2A or MCP agents) | Treat another agent's output as untrusted data, like a web page; the calling agent keeps its own confirmation rules |
| Data leaving | Allow-list of hosts; no uploads of restricted data |
| Coding agents on staff machines | Never enable a permission-bypass mode on a machine with production credentials, CDE sync folders or file-server drives; run such sessions in a container or VM without those mounts |
| No way to stop an agent | Every approved agent has a named owner and a tested kill switch that works in minutes: revoke its token, disable the app registration or remove the connector |

Run new agents in a sandbox or on test data first, and before production feed them
files with injected instructions (the attack phrasings in `prompt-injection-scan`) and
confirm they ask before every write or send. See `llm-bim-agents` for BIM tool design.

Clients and auditors ask about two OWASP lists: the Top 10 for Agentic Applications 2026
(published 2025-12-09; ASI01 Agent Goal Hijack onwards), which maps to this section, and
the Top 10 for LLM Applications 2026 (published 2026-08). Last verified: 2026-12-17
(https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-for-2026/,
https://genai.owasp.org/2026/08/03/owasp-genai-llm-top-10-2026).
Management-system frameworks (ISO/IEC 42001, NIST AI RMF) are mapped in `it-governance`. To scan
files for hidden instructions before an agent reads them, see `prompt-injection-scan`.

## 5. Logs and review

* Keep logs of prompts, tool calls and actions for agents that change data, with access
  limited and a retention period agreed with privacy rules.
* Review AI output before it reaches clients or models: a person is accountable.
* Monitor for unusual volume, new connectors, mass downloads or sharing.

## 6. Incidents

Examples: confidential data pasted into a public tool, an agent deleting or sending
data, a malicious plugin, leaked API key. Steps: contain (revoke key, disable account
or connector), assess what data and who is affected, ask the vendor for deletion where
possible, notify per policy, contract and law, fix the control, record the lesson. The
general incident process and the legal notification deadlines (for example GDPR and NIS2)
are in `backup-security`.

## Pitfalls

* **A second classification scheme.** Other policies point to section 2; two tables
  diverge and staff follow the looser one.
* **Approving an MCP server once.** Pin the version and record a hash of the tool list
  (section 4); an unpinned server can change its tools the day after approval.
* **Blocking shadow AI without an alternative.** Use moves to personal devices; offer an
  approved tool first.
* **Enabling a tenant-wide assistant first, cleaning permissions later.** The first
  week's searches already return what was overshared (section 3).

## Limits

* The skill sets controls; it cannot verify a vendor's claims (no training, region,
  deletion) beyond the contract, the admin settings and the vendor's audit reports.
* No tool detects prompt injection reliably: `prompt-injection-scan` finds known
  patterns only, so least privilege and human confirmation stay mandatory.
* It does not replace legal review of AI-specific or privacy laws in the project's
  jurisdiction.
* `ai_register_check.py` checks the register's internal consistency, not whether the
  register is complete: shadow AI never appears in it until someone adds it.
