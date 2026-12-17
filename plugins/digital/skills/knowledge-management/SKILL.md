---
name: knowledge-management
description: "Organises a firm's digital and BIM knowledge so people find and trust it - one home for standards, templates, families and content libraries (one branch per Revit version), how-to guides and FAQs, a wiki or intranet structure, ownership and review dates, lessons learned from projects, communities of practice, search and tagging, preparing content before enterprise AI search, and retiring outdated content. Use when the user sets up or cleans up a BIM wiki, standards library or content library, captures lessons learned, or wants staff to stop using outdated templates and guides. Not for training curricula (training-program) or document control of project files (cde-administration in infrastructure)."
license: MIT
---

# Knowledge management

## 1. One home per item

| Knowledge | Home | Owner |
|---|---|---|
| Standards (BIM manual, naming, modelling rules) | Standards library, versioned | BIM/digital lead |
| Templates and content (RTE, RFA, DWT, title blocks, styles) | Content library on a managed share or platform | Content manager |
| How-to guides and FAQs | Wiki or intranet | Topic owner |
| Lessons learned | Lessons register | Project leads |
| Training materials | Learning platform (`training-program`) | Trainer |
| Project information | The CDE (`cde-administration`), not the wiki | Project team |

A copy is a fork: link to the home instead of pasting content into another page or folder.

## 2. Structure the wiki

* Top level by what people are doing (start a project, model, coordinate, deliver,
  automate), not by department; tag pages by tool, discipline and project stage.
* Each page carries metadata and states the standard it implements; start from
  [assets/page-metadata.md](assets/page-metadata.md) (front matter `owner`,
  `last_reviewed`, `review_by`, `implements`, `applies_to`).

## 3. Content library rules

* Only approved content in the library; work in progress in a separate area.
* Every item: name to standard, version, owner, Revit/tool version, approval date.
* **Versions are one-way.** A Revit family or template saved in a newer release cannot
  be opened in an older one. Keep one library branch per Revit version in use, upgrade
  with a batch tool only when the firm moves, and never let users "save as" library
  content in a newer version.
* Before approval: purge unused types and nested families, remove embedded images not
  needed, and check file size against a firm limit (for example about 1 MB for a typical
  door family; a default to set per category). Family checks: `revit-families`.
* Changes through a request and review, with a change log; announce changes.
* Old versions archived, not deleted, and clearly marked: projects may be pinned to them.

## 4. Lessons learned

* Capture at milestones and project close, not only at the end: what happened, impact,
  cause, what to do next time, owner of the follow-up.
* Turn repeated lessons into changes to the standard, template or training; a lesson
  that changes nothing is only a story.
* Tag each lesson with the standard or template it should change. Review the register
  quarterly with the digital team, starting with lessons still `open` after 90 days. Copy
  [assets/lessons-register.csv](assets/lessons-register.csv) (id, project, stage,
  what happened, impact, cause, action, owner, standard changed, status).

## 5. Communities of practice

A regular session (for example monthly) per topic (Revit, coordination, automation,
visualisation): show-and-tell from projects, questions, proposed standard changes. Keep
notes and decisions on the wiki.

## 6. Keep it alive

* Metadata on every page and library item: `owner`, `last_reviewed`, `review_by`
  (default 12 months; 6 for fast-changing tool guides). The owner gets a reminder.
* Monthly report, and where the data comes from:
  * Pages past review: filter or query on `review_by` (SharePoint list view or Power
    Automate, Confluence page properties report, Wiki.js metadata or API).
  * Searches with no result and top queries: Microsoft Search usage reports for
    SharePoint. Confluence Cloud shows page views on Standard; site and space analytics
    need Premium or Enterprise (Atlassian support pages, last verified: 2026-12-17).
    Wiki.js search analytics: not verified; check your version.
  * Pages unviewed for 12 months are candidates to retire.
* Retire or redirect outdated pages; staff stop trusting a wiki that holds old answers.
* Write pages in plain language; long guides can be drafted with `document-writer`.

## 7. Before switching on AI search

Enterprise AI search and assistants (Microsoft 365 Copilot, Confluence Rovo, Glean and
similar) answer from whatever the user can read. Stale pages become confident wrong
answers and over-shared folders leak. Before enabling it: fix permissions on shared
sites, retire or label stale pages, and exclude archives of superseded standards. Data
rules for the tool itself: `ai-security`.

## Limits

* The wiki is not a CDE: no document control, status codes or audit trail for project
  information (`cde-administration`).
* Analytics depend on the platform plan; some reports need a higher licence tier.
* The skill sets structure and rules; keeping content current needs owners with time.

## Pitfalls

* **Copies instead of links.** A pasted copy of a standard or template is a fork that
  goes stale unseen; link to the one home (section 1).
* **Project files in the wiki.** Project information belongs in the CDE.
* **Library content saved in a newer Revit.** Older projects can no longer load it.
* **AI search on an unpruned wiki.** It repeats old answers with confidence.

## Resources

Wiki platforms and document converters: [references/resources.md](references/resources.md).
