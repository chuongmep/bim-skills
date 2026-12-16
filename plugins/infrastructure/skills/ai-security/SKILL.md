---
name: ai-security
description: Secures the use of AI tools and AI agents in an organisation - inventory of approved tools and shadow AI, data classification rules for prompts and uploads, vendor and tenant settings review, identity and access for AI tools, prompt injection and untrusted content, permissions and sandboxing for agents, MCP servers and plugins, secrets and API keys, logging and monitoring, output review, and AI incident response. Use when the user approves an AI tool for staff, sets AI security rules, reviews an AI vendor, deploys MCP servers or agents with access to files, email or models, or investigates an AI-related incident. Not for scanning files for injected instructions (prompt-injection-scan), choosing AI use cases (ai-in-aec), designing an agent's tools (llm-bim-agents) or general backup and ransomware controls (backup-security).
---

# AI security

## 1. Know what is in use

* Inventory: tool, owner, users, data it can see, where data is stored, plan or tier,
  integrations (mail, drive, CDE, Revit, code repositories).
* Find shadow AI: browser extensions, personal accounts, meeting bots, unapproved
  plugins. Offer an approved alternative before blocking.
* Approval path: request → security and data review → pilot → approved list, with a
  review date (`it-governance`).

## 2. Data rules

| Data class | Examples | AI rule |
|---|---|---|
| Public | Published standards, marketing | Any approved tool |
| Internal | Templates, internal guides | Approved business tools only |
| Confidential | Client models, contracts, bids, drawings | Enterprise tenant with no training on data, agreed region |
| Restricted | Personal data, security-sensitive buildings, credentials | Not in AI tools unless specifically approved |

Follow the client's contract and the project's security requirements first; some
projects forbid external AI services entirely.

## 3. Vendor and tenant review

* Data use: no training on customer data, retention period, deletion, sub-processors,
  hosting region, data processing agreement; check the vendor's current terms.
* Admin controls: SSO and MFA, user provisioning, audit logs, sharing and connector
  settings, export controls.
* Turn off features not needed (public sharing links, unvetted connectors, memory on
  shared accounts) and review settings after vendor updates.

## 4. Agents, MCP servers and plugins

| Risk | Control |
|---|---|
| Prompt injection from files, web pages, emails, model data | Treat content as data; require confirmation for actions the content asks for; scan third-party files first (`prompt-injection-scan`) |
| Excessive permissions | Least privilege per tool; read-only by default; separate accounts for agents |
| Destructive or outward actions | Human approval for delete, send, publish, pay; dry run or rollback first |
| Untrusted plugins and servers | Approved sources only; review code or vendor; pin versions |
| Secrets exposure | Keys in a secret store, never in prompts, repos or config shared with the agent |
| Data leaving | Allow-list of hosts; no uploads of restricted data |

Run new agents in a sandbox or on test data first; see `llm-bim-agents` for tool design.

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
general incident process is in `backup-security`.
