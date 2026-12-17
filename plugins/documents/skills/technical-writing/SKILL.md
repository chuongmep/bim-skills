---
name: technical-writing
description: "Writes technical documentation that readers can act on - choosing the type (tutorial, how-to guide, reference, explanation), READMEs, installation and user guides, API and CLI reference, architecture and design documents, decision records (ADR), runbooks and troubleshooting guides, release notes and changelogs, with audience analysis, task-based structure, exact commands and code examples that run, diagrams, versioning, docs-as-code in Markdown and review for accuracy. Use when the user writes or improves a README, user manual, API docs, architecture or design doc, ADR, runbook, release notes or any software or system documentation. Not for business reports and procedures on a Word template (document-writer) or test plans and test reports (test-documentation)."
license: MIT
---

# Technical writing

## 1. Pick the type

| Type | Reader's need | Shape |
|---|---|---|
| Tutorial | Learn by doing, first time | One path, every step, a working result |
| How-to guide | Do a specific task | Goal, prerequisites, numbered steps, result check |
| Reference | Look up exact facts | Complete, consistent entries (parameters, types, defaults, errors) |
| Explanation | Understand why | Concepts, trade-offs, diagrams; no step lists |

Keep the types apart: a reference page full of tutorials is hard to scan, a tutorial full
of options loses the learner. Put each fact in one place and link to it.

## 2. Common documents

| Document | Must contain |
|---|---|
| README | What it is, who it is for, install, a minimal working example, where to go next, licence. Start from [assets/readme.md](assets/readme.md) |
| Installation guide | Supported platforms and versions, prerequisites, steps, verify, uninstall, common errors |
| User guide | Tasks in the order users meet them, screenshots only where the UI is unclear |
| API / CLI reference | Every endpoint or command: purpose, syntax, parameters (type, default, required), example, output, errors, exit codes |
| Architecture / design doc | Context, goals and non-goals, components and data flow (`diagrams`), interfaces, alternatives considered, risks, open questions |
| ADR | Context, decision, options, consequences, status, date; one decision per record. Start from [assets/adr.md](assets/adr.md) |
| Runbook | Trigger, impact, checks, step-by-step fix, rollback, escalation, verification |
| Release notes | Per version: added, changed, fixed, removed, breaking changes with migration steps |

## 3. Write

* Start from the reader: role, prior knowledge, goal. State prerequisites up front.
* Titles say the task: "Export a schedule to Excel", not "Export functionality".
* One action per numbered step; put the expected result after the step that produces it.
* Exact names in code format: commands, files, settings, UI labels as they appear.
* Code examples are complete, minimal and tested; show the output; no `...` in commands
  the reader must run. Mark placeholders clearly (`YOUR_PROJECT_ID`).
* Warnings before the step they apply to, not after.
* Present tense, active voice, second person; short sentences; define each acronym once.
* Diagrams for structure and flow (`diagrams`); tables for comparisons and parameters.

## 4. Docs as code

* Markdown next to the code, reviewed in the same pull request as the change.
* Version docs with the product; mark features with the version they appeared in.
* Check links and run code samples in CI where possible; keep a style guide and glossary
  (`translation-glossary` for multilingual docs).

## 5. Review before publishing

```bash
npx -y markdownlint-cli2 "docs/**/*.md" README.md     # Markdown style
lychee --offline docs/ README.md                      # internal links; drop --offline for web links
# or: npx -y markdown-link-check README.md
```

* [ ] Every fenced command was run in a clean shell (new container or fresh virtual
      environment), and the output shown is the real output pasted from that run
* [ ] Followed by someone new to it, on a clean machine, without help
* [ ] Matches the product's actual behaviour, names and defaults; versions and paths are current
* [ ] Prerequisites, errors and rollback covered
* [ ] Link and lint checks pass; owner and last-reviewed date set

## Pitfalls

* Shell prompts (`$`, `PS>`) or output inside a command block break copy and paste; keep
  commands and output in separate blocks.
* Writing what the product should do instead of what it does: run every step on the
  current version.
* Screenshots of UI that changes often go stale first; use the exact label text instead
  where the UI is clear.
* Release notes that list commits: write user-facing changes, and give migration steps for
  every breaking change.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
