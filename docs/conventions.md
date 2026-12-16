# Conventions

Every plugin, skill and script in this repository follows the rules below. The
repository validator (`scripts/validate_repo.py`) enforces the mechanical ones in CI.

## 1. Layout

```
plugins/<group>/                    # one plugin per work area: modeling, design, planning,
                                    # coordination, data, programming, documents, innovation
├── .claude-plugin/plugin.json      # required
├── README.md                       # required: what the plugin does, skill table, examples
├── skills/<skill>/
│   ├── SKILL.md                    # required
│   ├── references/*.md             # optional, loaded on demand
│   ├── scripts/*.py                # optional, runnable helpers
│   └── templates/*                 # optional, files the agent copies and fills in
├── commands/<command>.md           # optional slash commands
└── agents/<agent>.md               # optional subagents
```

Keep the tree flat: `plugins/<group>/skills/<skill>/`, with no further nesting. Skill
names are unique across the whole repository.

A skill folder must be **self-contained**: users copy single skill folders into
`~/.claude/skills/`, upload them as zips to Claude.ai, or use them in other agents.
Never import code from another skill or from outside the skill folder. Referring the
reader to another skill by name ("for BCF export, see the `bcf-workflow` skill") is fine.

## 2. SKILL.md

```markdown
---
name: ifc-query
description: Query IFC models with IfcOpenShell ... Use when the user asks to ...
---
```

| Field | Rule |
|---|---|
| `name` | kebab-case, equal to the folder name, at most 64 characters |
| `description` | at most 1024 characters, third person, says **what** the skill does **and when** to use it, names the trigger words people actually type (file extensions, product names, acronyms) |

Body rules:

* Lead with the task, not with background. The agent already knows what BIM is.
* Keep `SKILL.md` under ~400 lines. Move long tables, schema dumps and standards
  excerpts to `references/` and link them with a relative path (one level deep).
* Give exact commands. Scripts are run as `uv run scripts/<name>.py ...` from the skill
  folder (paths in SKILL.md are relative to the skill folder).
* State the decision rules (when to use which approach), the pitfalls, and how to verify
  the result.
* Never reproduce copyrighted standards text (ISO, BS, NBS). Summarise in your own words
  and cite clause numbers.

### One home per fact

Each rule, table or how-to lives in exactly one skill. Other skills mention it in one line
and name the skill that owns it ("units and parameters: see `revit-api-csharp`") instead of
repeating it. A description ends with "Not for X (see skill Y)" when a neighbouring skill
could match the same request. Keep SKILL.md under about 200 lines; move long tables and
examples to `references/`, which the agent loads only when needed.

## 3. Scripts

* Python 3.10+, standard library plus declared dependencies only.
* Start with a [PEP 723](https://peps.python.org/pep-0723/) header so `uv run` installs
  dependencies on the fly:

  ```python
  # /// script
  # requires-python = ">=3.10"
  # dependencies = ["ifcopenshell>=0.8.4"]
  # ///
  ```

  Scripts that use `ifcopenshell.geom.tree` (clash detection) pin `ifcopenshell>=0.8.4,<0.9`:
  the 0.9 release changed the geometry-tree backends and the clash API is not available there yet.
* `argparse` CLI with `--help`. Positional input path first.
* **Read-only by default.** Scripts that modify a model write to `--output`; they only
  overwrite the input with an explicit `--in-place`.
* Results go to stdout (or `--output`), logs and progress to stderr.
* `--format` chooses `table` (human), `json` or `csv` where it makes sense.
* Exit codes: `0` success / no findings, `1` check ran and found issues, `2` usage or
  input error.
* Lengths, areas and volumes are reported in SI (m, m², m³). Convert with
  `ifcopenshell.util.unit.calculate_unit_scale(model)`.
* Expose a `main(argv: list[str] | None = None) -> int` function so tests can call it.

## 4. Issues JSON (shared exchange format)

QA/QC checks, clash runs and the BCF tool all speak one JSON format, so outputs can be
chained (`clash -> triage -> bcf`).

```json
{
  "schema": "bim-skills/issues@1",
  "source": "coordination/clash-detection",
  "generated": "2026-12-16T09:30:00Z",
  "models": ["arch.ifc", "mep.ifc"],
  "issues": [
    {
      "id": "CL-0001",
      "title": "IfcBeam BEA-300x500-01 x IfcDuctSegment DUC-400x300-01",
      "description": "Hard clash, penetration 0.300 m",
      "category": "clash",
      "severity": "major",
      "status": "open",
      "location": [5.0, 2.85, 2.75],
      "elements": [
        {"guid": "2O2Fr$t4X7Zf8NOew3FLOH", "ifc_class": "IfcBeam", "name": "BEA-300x500-01", "model": "arch.ifc"}
      ],
      "labels": ["STR", "MEP"],
      "assigned_to": null,
      "data": {}
    }
  ]
}
```

| Field | Values |
|---|---|
| `category` | `clash`, `geometry`, `data`, `naming`, `classification`, `model-health`, `other` |
| `severity` | `critical`, `major`, `minor`, `info` |
| `status` | `open`, `in-progress`, `resolved`, `closed` (maps to BCF `TopicStatus`) |
| `location` | world coordinates in metres, optional |
| `data` | free-form details from the producing check |

## 5. Plugin manifest

`plugins/<plugin>/.claude-plugin/plugin.json`:

```json
{
  "name": "data",
  "version": "0.1.0",
  "description": "...",
  "author": {"name": "bim-skills contributors"},
  "license": "MIT",
  "keywords": ["ifc", "openbim"]
}
```

The `name` and `version` must match the entry in `.claude-plugin/marketplace.json`.

## 6. Commands and agents

* Commands (`commands/<name>.md`) have frontmatter with `description` and, when they take
  input, `argument-hint`. Use `$ARGUMENTS` for the user's input.
* Agents (`agents/<name>.md`) have frontmatter with `name`, `description` and `tools`
  (comma separated, least privilege).

## 7. Language and tone

English, plain and direct. Use the vocabulary of ISO 19650 and buildingSMART
(appointing party, lead appointed party, information container, LOIN). Spell out an
acronym the first time it appears in a file.
