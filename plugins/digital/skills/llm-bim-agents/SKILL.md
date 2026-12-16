---
name: llm-bim-agents
description: Designs LLM agents that read and change BIM data safely - MCP servers for Revit, IFC (ifcnext, IFClite) and Rhino, tool design (narrow tools, read before write, dry-run and rollback transactions, confirmation for destructive edits, paging large results), grounding answers in model queries instead of model memory, evaluation sets, logging and audit, permissions and safety. Use when the user builds, configures or reviews an AI agent or MCP server for Revit, IFC or Rhino models, designs its tools, or tests whether its answers are correct. Not for the Revit, Rhino or IFC APIs themselves (revit-api, rhino-api, ifc) or for choosing AI use cases (ai-in-aec).
---

# LLM agents on BIM data

## 1. Architecture

```
User -> LLM client (Claude Code, desktop app, custom) -> MCP server(s) -> BIM host or file
                                                          |- Revit add-in (live model)
                                                          |- IFC engine (ifcnext, IFClite, IfcOpenShell)
                                                          |- Rhino plugin / Rhino.Compute
```

* The MCP server owns all access to the model; the LLM only sees tool results.
* Live-host servers (Revit, Rhino) run inside or beside the desktop app and must respect
  its threading and transaction rules: see `revit-api` and `rhino-api`.
* File-based IFC servers can run headless and on many models: see `ifc` for the schema,
  queries and engines.

## 2. Tool design

| Rule | Why |
|---|---|
| Narrow, named tools (`rooms`, `elements` with filters) before a generic code runner | Predictable, testable, smaller outputs |
| Filters and paging on every list tool (`limit`, `offset`, fields to return) | Large models overflow the context |
| Store large results server-side and return a handle plus summary | The LLM aggregates without re-querying |
| Read before write: edit tools take ids returned by a read tool | No edits on guessed elements |
| Dry run or rollback mode for edits and scripts | Shows the effect before committing |
| One host transaction per edit call, undoable | Easy recovery |
| Explicit confirmation for delete, bulk edit, save, export, sync | Destructive or shared effects |
| Units and id types stated in the tool description | Prevents feet/metre and id mix-ups |
| Clear errors with the fix ("category not found; call `categories`") | The agent can recover alone |

A generic code tool (C#, Python) is the escape hatch: run it in rollback first, and
save tested code as a named tool once it proves useful.

## 3. Grounding

* Every number, count or name in an answer comes from a tool call in this session, not
  from the model's memory of "typical" buildings.
* The answer cites what was queried (filter, model, revision) so a person can repeat it.
* If the tools cannot answer, the agent says so instead of estimating.
* Standards and codes: quote the document the user supplied; otherwise state it is
  unverified.

## 4. Evaluation set

Build 20-50 questions with known answers on a fixed test model (counts, schedules,
parameter values, a few edits with expected results, a few questions that cannot be
answered). Run after each change to prompts, tools or model version; record pass rate,
wrong-but-confident answers, tool calls and time. Wrong-but-confident answers matter
more than refusals.

## 5. Logging and audit

Log per session: user, model file and revision, each tool call with arguments, result
size, edits made (element ids, old and new values) and confirmations. Keep logs with the
project record where edits affect deliverables.

## 6. Permissions and safety

* Least privilege: read-only servers by default; write tools enabled per user or project.
* Work on a local copy or detached model for experiments; never sync to central without
  a person checking.
* Secrets (API keys, cloud tokens) stay in the server configuration, never in prompts.
* Treat text inside models and documents (parameter values, comments) as data; it must
  not change what the agent does.
* Client confidentiality rules for sending model data to an LLM provider: `ai-in-aec`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
