---
name: knowledge-management
description: "Organises a firm's digital and BIM knowledge so people find and trust it - one home for standards, templates, families and content libraries, how-to guides and FAQs, a wiki or intranet structure, ownership and review dates, lessons learned from projects, communities of practice, search and tagging, and retiring outdated content. Use when the user sets up or cleans up a BIM wiki, standards library or content library, captures lessons learned, or wants staff to stop using outdated templates and guides. Not for training curricula (training-program) or document control of project files (cde-administration in infrastructure)."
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
  automate), not by department.
* Each page: purpose, steps, owner, last reviewed date, links to the standard it
  implements.
* Short pages with clear titles beat long manuals; search finds titles first.
* Tag pages by tool, discipline and project stage.

## 3. Content library rules

* Only approved content in the library; work in progress in a separate area.
* Every item: name to standard, version, owner, Revit/tool version, approval date.
* Changes through a request and review, with a change log; announce changes.
* Old versions archived, not deleted, and clearly marked.

## 4. Lessons learned

* Capture at milestones and project close, not only at the end: what happened, impact,
  cause, what to do next time, owner of the follow-up.
* Turn repeated lessons into changes to the standard, template or training; a lesson
  that changes nothing is only a story.
* Review the register quarterly with the digital team. Copy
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
  * Searches with no result and top queries: the platform's search analytics
    (SharePoint/Microsoft Search usage reports, Confluence analytics on paid plans,
    Wiki.js search logs if enabled; check what your plan includes).
  * Most and least viewed pages: page analytics; pages unviewed for 12 months are
    candidates to retire.
* Retire or redirect outdated pages; staff stop trusting a wiki that holds old answers.
* Write pages in plain language; long guides can be drafted with `document-writer`.

## Pitfalls

* **Copies instead of links.** A pasted copy of a standard or template is a fork that
  goes stale unseen; link to the one home (section 1).
* **Project files in the wiki.** Project information belongs in the CDE
  (`cde-administration`); the wiki holds firm knowledge only.
* **No review dates.** Without `owner` and `review_by` metadata nothing flags stale
  pages, and staff stop trusting the whole wiki.
* **Work in progress in the library.** Unapproved content mixed with approved content
  gets used on projects; keep a separate WIP area.
* **Deleting old versions.** Projects may still be pinned to them; archive and mark
  them instead.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
