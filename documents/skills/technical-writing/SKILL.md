---
name: technical-writing
description: "Writes technical documentation that readers can act on - choosing the type (tutorial, how-to guide, reference, explanation), READMEs, installation and user guides, API and CLI reference, architecture and design documents, decision records (ADR), runbooks and troubleshooting guides, release notes and changelogs, with audience analysis, task-based structure, exact commands and code examples that run, diagrams, versioning, docs-as-code in Markdown and review for accuracy. Use when the user writes or improves a README, user manual, API docs, architecture or design doc, ADR, runbook, release notes or any software or system documentation. Not for business reports and procedures on a Word template (document-writer) or test plans and test reports (test-documentation)."
license: MIT
---

# Technical writing

## 1. Pick the type

The four types follow Diátaxis (https://diataxis.fr), which the reader can consult for
more.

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
| API / CLI reference | Every endpoint or command: purpose, syntax, parameters (type, default, required), example, output, errors, exit codes. Generate it from the source of truth (OpenAPI spec, docstrings, `--help`) and write only the overview and examples by hand: hand-written parameter tables drift |
| Architecture / design doc | Context, goals and non-goals, components and data flow (`diagrams`), interfaces, alternatives considered, risks, open questions |
| ADR | Context, decision drivers, considered options, decision outcome with consequences and confirmation (how compliance is checked), pros and cons, status, date; one decision per record. Start from [assets/adr.md](assets/adr.md) (MADR 4.0.0 sections) |
| Runbook | Trigger, impact, who may run it (permissions), expected duration, checks, step-by-step fix with the steps that cannot be undone marked, rollback, escalation, verification, date last tested. An untested runbook is a guess |
| Release notes | Per version, grouped as Added, Changed, Deprecated, Removed, Fixed, Security (Keep a Changelog 1.1.0); breaking changes first, with migration steps and the version that deprecated the feature, following the project's versioning (e.g. SemVer major) |

Last verified: 2026-12-17 (keepachangelog.com 1.1.0), 2026-12-19 (MADR 4.0.0 template).

## 3. Write

General language rules (terms, abbreviations, numbers, dates) are in the
`document-writer` skill's writing-style reference. Specific to technical documents:

* Start from the reader: role, prior knowledge, goal. State prerequisites up front.
* Titles say the task: "Export a report to Excel", not "Export functionality".
* One action per numbered step; put the expected result after the step that produces it.
* Exact names in code format: commands, files, settings, UI labels as they appear.
* Code examples are complete, minimal and tested; show the output; no `...` in commands
  the reader must run. Mark placeholders clearly (`YOUR_PROJECT_ID`).
* Warnings before the step they apply to, not after. Present tense, second person.
* Diagrams for structure and flow (`diagrams`); tables for comparisons and parameters.

## 4. Docs as code

* Markdown next to the code, reviewed in the same pull request as the change.
* Version docs with the product; mark features with the version they appeared in.
* Check links and run code samples in CI where possible; keep a style guide and glossary
  (`translation-glossary` for multilingual docs). A prose linter such as Vale, fed with
  the team's word list, catches terminology drift that markdownlint does not.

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

## Limits

* The agent can run commands only on the platform it runs on. Write down which
  platforms and versions each procedure was tested on; mark the others untested.
* Do not describe product behaviour inferred from code alone: run it, or mark the
  statement as unverified for the owner to confirm.
* Lint and link checks prove form, not truth: only a run on the current version proves a
  procedure.

## Resources

When the docs need a site generator (Markdown site, or .NET API pages generated from
code), read [references/resources.md](references/resources.md).
