<!--
Title: imperative mood, prefixed with the plugin, e.g. "coordination: add door-swing clearance check".
One topic per PR. See CONTRIBUTING.md and docs/conventions.md.
-->

## What this changes

<!-- One or two sentences: the problem, and what this PR does about it. -->

Closes #

## Type of change

- [ ] New skill
- [ ] Improvement to an existing skill (guidance, references, script)
- [ ] Fix: wrong guidance or a script bug
- [ ] New plugin
- [ ] CI, installer, release or repository tooling
- [ ] Documentation only

## Plugins and skills touched

<!-- e.g. data / bim-data-analysis (new), data / sqlite-bim (cross-reference only) -->

-

## How it was tested

<!--
Commands you ran and what you checked. For scripts: which test cases cover them.
For guidance: which tool and version you tried it on (Revit 2026, IfcOpenShell 0.8.4, ...).
-->

-

## Sources checked

<!-- Links to the documentation, standard clause or API reference used for every fact that matters. -->

-

## Checklist

**Quality**

- [ ] `uv run scripts/validate_repo.py` passes
- [ ] `uv run --group dev ruff check . && uv run --group dev ruff format --check .` passes
- [ ] `uv run --group dev pytest` passes, and new or changed scripts have tests
- [ ] SKILL.md `description` says what the skill does **and when to use it**, with "Not for ..." when a neighbouring skill could match
- [ ] Scripts follow the conventions: PEP 723 header, `main(argv)`, read-only by default, SI units, exit codes 0/1/2
- [ ] Skill folders stay self-contained (no imports from other skills)

**Accuracy and data**

- [ ] Facts about standards, software menus and APIs were checked against a primary source (linked above); anything unverified is marked as unverified
- [ ] No copyrighted standard or vendor text is reproduced
- [ ] No client, project or personal data in code, tests, samples or screenshots

**Release**

- [ ] Plugin `version` bumped in both `plugin.json` and `.claude-plugin/marketplace.json` (skill changes only)
- [ ] `CHANGELOG.md` updated under **Unreleased**
- [ ] `docs/catalog.md` and the plugin README updated if a skill was added, renamed or removed

## Notes for reviewers

<!-- Optional: open questions, trade-offs, follow-ups, screenshots of charts or UI. -->
