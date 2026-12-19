# Conventions

Every plugin, skill and script in this repository follows the rules below. The
repository validator (`scripts/validate_repo.py`) enforces the mechanical ones in CI.

## 1. Layout

```
plugins/<group>/                    # one plugin per work area: modeling, design, planning,
                                    # coordination, data, programming, documents, digital
├── .claude-plugin/plugin.json      # required
├── README.md                       # required: what the plugin does, skill table, examples
├── skills/<skill>/
│   ├── SKILL.md                    # required
│   ├── references/*.md             # optional, loaded on demand
│   ├── scripts/*.py                # optional, runnable helpers
│   └── assets/*                    # optional, templates and data files the agent copies or reads
├── commands/<command>.md           # optional slash commands
└── agents/<agent>.md               # optional subagents
```

Keep the tree flat: `plugins/<group>/skills/<skill>/`, with no further nesting. Skill
names are unique across the whole repository.

The three optional folders are the ones the [Agent Skills specification](https://agentskills.io/specification)
names: `scripts/` (code the agent runs), `references/` (documents it reads on demand) and
`assets/` (templates, examples and data files it copies or reads).

A skill folder must be **self-contained**: users copy single skill folders into
`~/.claude/skills/`, upload them as zips to Claude.ai, or use them in other agents.
Never import code from another skill or from outside the skill folder. Referring the
reader to another skill by name ("for BCF export, see the `bcf-workflow` skill") is fine.

## 2. SKILL.md

```markdown
---
name: ifc
description: "Query IFC models with IfcOpenShell ... Use when the user asks to ..."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---
```

| Field | Rule |
|---|---|
| `name` | kebab-case, equal to the folder name, at most 64 characters |
| `description` | at most 1024 characters, third person, says **what** the skill does **and when** to use it, names the trigger words people actually type (file extensions, product names, acronyms). One double-quoted line (escape `\"` and `\\`): plain values are misread by some parsers |
| `license` | required, `MIT` |
| `compatibility` | only when the skill needs more than a plain agent: `scripts/` (uv and Python 3.10+) or a host application or service (Revit, Navisworks, Rhino, Databricks, APS account). One double-quoted line, under 200 characters (the spec allows 500), no angle brackets |
| `metadata`, `allowed-tools` | allowed by the spec; not used in this repository |

Body rules:

* Lead with the task, not with background. The agent already knows what BIM is.
* Keep `SKILL.md` under about 200 lines (the validator warns above that). Move long tables,
  schema dumps and standards excerpts to `references/` and link them with a relative path.
* References are one level deep: `SKILL.md` links every file in `references/`, `assets/`
  and `scripts/` itself, with a phrase that says when to read or use it ("Read
  `references/porting.md` when moving to a newer Revit"). A
  reference may link a sibling file, but never as the only way to reach it. The validator
  fails on a file `SKILL.md` does not name.
* Give exact commands. Scripts are run as `uv run scripts/<name>.py ...` from the skill
  folder (paths in SKILL.md are relative to the skill folder).
* State the decision rules (when to use which approach), the pitfalls, and how to verify
  the result.
* Never reproduce copyrighted standards text (ISO, BS, NBS). Summarise in your own words
  and cite clause numbers.

### One home per fact

Each rule, table or how-to lives in exactly one skill. Other skills mention it in one line
and name the skill that owns it ("units and parameters: see `revit-api`") instead of
repeating it. A description ends with "Not for X (see skill Y)" when a neighbouring skill
could match the same request (the validator warns when it is missing). Tool-specific facts
such as a product's unit settings stay in that tool's skill; generic rules (SI output, unit
scales) live once, in `ifc`.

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

  Every script that uses IfcOpenShell or IfcTester pins `>=0.8.4,<0.9` (the validator
  enforces it). The dev environment and the tests use 0.8.x, so the pin keeps users on what
  was tested. IfcOpenShell 0.9.0.post1 and IfcTester 0.9.0 are out (PyPI, last verified:
  2026-12-17); these 0.9 changes break code written for 0.8 (each reproduced in a throwaway
  environment on 2026-12-17):

  * `entity_instance.wrapped_data` is gone. Use `element.file` (works in 0.8 and 0.9).
  * Entity instances no longer keep their file alive. Once the `ifcopenshell.file` is garbage
    collected, reading one of its entities crashes the process (access violation, no Python
    exception). `ifcopenshell.open(p).by_type("IfcWall")[0].Name` crashes, and so do the
    IfcTester `Json`, `Html` and `Bcf` reporters when they run after the model variable went
    out of scope (this is why `ids_validate.py --html/--bcf` crashed on 0.9; the reporters
    themselves work while the model is referenced). Keep the model in a variable until the
    last entity or report is used.
  * `by_type` returns a tuple, not a list (`== []` is always false).
  * `calculate_unit_scale` gives 1e-6 for MILLI SQUARE_METRE in 0.9 (0.001 in 0.8); mass is
    still measured from grams in both.

  Before lifting the pin: replace every `wrapped_data` use, keep models referenced, and run
  the whole suite with `uv run --group dev --with ifcopenshell==0.9.0.post1 --with
  ifctester==0.9.0 pytest`. The clash and geometry-tree scripts have not been checked on 0.9.
* `argparse` CLI with `--help`. Positional input path first.
* **Read-only by default.** Scripts that modify a model write to `--output`; they only
  overwrite the input with an explicit `--in-place`.
* Results go to stdout (or `--output`), logs and progress to stderr. Call
  `sys.stdout.reconfigure(encoding="utf-8", errors="replace")` at the start of `main()`:
  agents read scripts through pipes, which are cp1252 on Windows.
* `--format` chooses `table` (human), `json` or `csv` where it makes sense.
* Exit codes: `0` success / no findings, `1` check ran and found issues, `2` usage or
  input error.
* Lengths, areas, volumes, masses and angles are reported in SI (m, m², m³, kg, rad). Use the
  file's own unit for each kind (`LENGTHUNIT`, `AREAUNIT`, `VOLUMEUNIT`, `MASSUNIT`,
  `PLANEANGLEUNIT`). Never square or cube the length scale: a Revit export in mm has m² and
  m³ quantities. `calculate_unit_scale(model, unit_type)` is right for length and angle but
  not for prefixed areas and volumes in IfcOpenShell 0.8 (0.001 for MILLI SQUARE_METRE,
  which is mm², 1e-6) nor for mass in 0.8 or 0.9 (1000 for KILO GRAM). Copy `unit_to_si`
  from `ifc/scripts/ifc_query.py` (the `ifc` skill owns the unit rules), which raises the
  prefix to the unit's power and returns mass in kg. `tests/test_units.py` checks every
  script that reports quantities.
* Custom property sets use a project prefix or `CPset_`, never `Pset_` or `Qto_`, which
  buildingSMART reserves.
* Bad input (missing file, unreadable model, invalid rules) prints `error: ...` and returns 2,
  never a traceback. A check whose rules match nothing warns on stderr instead of passing.
* Text input: accept UTF-8 with or without BOM and UTF-16 with BOM, fall back to cp1252,
  and exit 2 on undecodable input. Normalise to Unicode NFC before matching text.
* Every issue in issues@1 output carries a stable `data.key` (sha1 of the check name and
  element GUIDs or other stable ids), so BCF rounds update topics instead of duplicating them.
* Expose a `main(argv: list[str] | None = None) -> int` function so tests can call it.

* **Never treat bad input as empty.** A cell that has text but cannot be parsed (a date, a
  number, a unit), a label the script does not know, an unknown key in a spec, a duplicate id
  or file name that would overwrite something, and a file that cannot be read are each a
  finding (exit 1) or bad input (exit 2), named in the output. A check that skipped
  something never prints a clean result: say what was not checked. Test with messy data:
  duplicates, missing rows, other date orders, IFC2X3, values with their own unit, zeros.
* **Edit only what was selected.** An IFC property set or type can serve many elements:
  unshare it before editing one of them.

## 4. Issues JSON (shared exchange format)

QA/QC checks, clash runs and the BCF tool all speak one JSON format, so outputs can be
chained (`clash -> triage -> bcf`). The `documents` plugin's office checks (docx, pptx,
xlsx, glossary, traceability) are exempt: their findings have no element GUIDs or model
locations that map to BCF.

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
      "data": {"key": "3f9a1c0b7d2e"}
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
| `data.key` | stable identity of the finding across runs (for a clash: a hash of the test name and the element GUIDs). `id` is only a sequence number of one run. Tools that merge, triage or export issues keep `key`; `bcf_tool.py` derives the topic GUID from project and key, so a re-run updates the same BCF topic instead of creating a new one |

Two optional top-level fields say what was *not* checked, so a short issue list is never
read as a clean model. Reports print them; consumers ignore them if absent.

| Field | Values |
|---|---|
| `skipped_checks` | list of `{"check", "title", "reason"}`, one per check or rule that did not run or applied to nothing |
| `coverage` | per clash test, how many elements were tested and how many had no usable geometry |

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

Stay country-neutral: no national laws, decrees, circulars or national codes (they go
stale fast and are noise for most users). Tell the reader to check the local rules of
the project's jurisdiction instead. A national system may appear as one example in a
list of several (national grids such as OSGB36 or RD New). `validate_repo.py`
fails on national law and code references (`COUNTRY_SPECIFIC`).
