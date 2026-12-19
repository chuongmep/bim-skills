# documents

Office work on an organisation's own templates: Word documents, PowerPoint decks, Excel workbooks, work emails, diagrams and glossary-checked translations, each with a final quality check.

| Skill | What it does | Script |
|---|---|---|
| [document-writer](skills/document-writer/SKILL.md) | Reports, proposals, procedures, policies, memos and specifications on the Word template | `docx_template.py` (inspect, check, release-check) |
| [presentation-deck](skills/presentation-deck/SKILL.md) | Decks on the PowerPoint template, one message per slide | `template_inspect.py` (inspect, check), `deck_render.py` |
| [spreadsheet-builder](skills/spreadsheet-builder/SKILL.md) | Workbooks with separate input, calculation and output sheets, formulas instead of typed numbers, and validation | `xlsx_check.py`, `xlsx_map.py` |
| [email-writer](skills/email-writer/SKILL.md) | Work emails in the user's language, by type, tone and pre-send check (drafts only) | – |
| [meeting-notes](skills/meeting-notes/SKILL.md) | Agendas, minutes with decisions and actions, transcript clean-up, action logs | `action_log.py` |
| [diagrams](skills/diagrams/SKILL.md) | Flowcharts, swimlanes, org charts, timelines and architecture diagrams in Mermaid, with one visual language | `mermaid_check.py` |
| [technical-writing](skills/technical-writing/SKILL.md) | READMEs, user guides, API reference, architecture docs, ADRs, runbooks, release notes | – |
| [test-documentation](skills/test-documentation/SKILL.md) | Test plans, test cases, UAT scripts, bug reports, traceability, test status and completion reports | `traceability_check.py` |
| [translation-glossary](skills/translation-glossary/SKILL.md) | Translation with a glossary, in-place editing and locale rules | `glossary_check.py`, `bilingual_table.py` |

All skills are general purpose: nothing in them depends on BIM. The files themselves
are built with Anthropic's Apache-2.0 document skills
(`/plugin install document-skills@anthropic-agent-skills`).

Install: `/plugin install documents@bim-skills`.
