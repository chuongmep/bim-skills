# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/);
each plugin is versioned on its own in `.claude-plugin/marketplace.json`.

## [Unreleased]

### Changed

* **Flat layout by work area (0.2.0):** seven plugins, `modeling`, `design`, `planning`,
  `coordination`, `data`, `programming` and `documents`, replace the earlier tool-named
  plugins. Install with `/plugin install <group>@bim-skills`. Skill names are unchanged.

### Added

* **One-line installers** `install.sh` / `install.ps1` for Claude Code, Codex, Gemini CLI,
  GitHub Copilot, Cursor and OpenCode (auto-detect, `--plugin`, `--project`, `--uninstall`).
  Releases now publish them with `bim-skills.zip/.tar.gz` and `SHA256SUMS.txt`, then
  install from the release on Linux, macOS and Windows; CI tests both installers.
* documents: `spreadsheet-builder` (`xlsx_check.py`), `email-writer`, `diagrams`,
  `translation-glossary` (`glossary_check.py`).

* **programming 0.1.0** (first skills of batch 2): `revit-addin-scaffold` (Nice3point
  templates, `Nice3point.Revit.Sdk`, Toolkit, Extensions, `.addin` manifests),
  `revit-lookup` (RevitLookup install, shortcuts, lookup-to-code workflow) and
  `revit-testing` (Nice3point.TUnit.Revit with sample tests; comparison with
  ricaun.RevitTest, RevitXunit.TestAdapter, Geberit Revit.TestRunner, RevitTestLibrary).

* **data 0.1.0**: `sqlite-bim` with `ifc_to_sqlite.py`, `powerbi-bim`, `databricks-bim`.
* Validator warns when a SKILL.md exceeds 200 lines.
* **design 0.1.0**: `rhino-mcp` (rhinomcp, McNeel RhinoAI and others),
  `rhinocommon` with `rhino_inspect.py` (rhino3dm), `grasshopper` (data trees, Hops),
  `rhino-inside-revit`, `computational-design`.
* **documents 0.1.0** (general purpose, not BIM-specific): `document-writer` with a Word template gate, document types and
  writing style references, and `docx_template.py` (`inspect`, `check`, `convert`).
* **visualization 0.1.0**: `presentation-deck` with a template gate (asks for the company or
  client PowerPoint template and brand guide before any slide), `template_inspect.py`
  (layouts, placeholders, theme, `.potx` to `.pptx`) and a brand intake checklist; builds
  files with Anthropic's Apache-2.0 pptx skill.
* revit-lookup: Revit Database Explorer (RDQ, RDS). revit-testing: RevitAddInManager for the
  edit-build-run loop; Nice3point.TUnit.Revit is the single recommended framework.
* programming: `revit-api-csharp`, the single checklist for correct Revit API code (units,
  parameters, transactions, threading, collectors, coordinates, versions) with four
  references; revit-lookup and revit-testing now point to it instead of repeating rules.
* revit-addin-scaffold: free installer options (WixSharp/WiX, Inno Setup with Pascal
  Script, NSIS, `.bundle`) with licences and an Inno Setup template.
* data: ifcnext and IFClite engines, CLIs and MCP servers (`ifc-query/references/ifc-engines.md`).

## [0.1.0] - 2026-12-16

First public release (batch 1).

### Added

* **data 0.1.0**: skills `ifc-fundamentals`, `ifc-query`, `ifc-edit`, `ifc-create`,
  `ifc-export-mapping`, `ids-authoring`, `bcf-workflow`, `cobie-handover`,
  `bonsai-blenderbim`; command `/ifc-summary`.
* **coordination 0.1.0**: skills `model-health-check`, `ids-validation`,
  `naming-convention-check`, `parameter-completeness`, `qaqc-report`; agent `bim-auditor`;
  command `/qaqc-check`.
* **coordination 0.1.0**: skills `clash-detection`, `clash-matrix`, `navisworks-clash`,
  `clash-triage`, `coordination-meeting`; agent `clash-coordinator`; command `/clash-run`.
* **planning 0.1.0**: skills `iso-19650`, `bep-builder`, `eir-air-oir`, `midp-tidp`,
  `naming-convention`, `uniclass-omniclass`, `vietnam-bim`; command `/bep`.
* Shared issues JSON format, sample IFC model with planted defects, repository validator,
  skill packager, CI on Linux and Windows, release workflow publishing one zip per skill.

### Known limitations

* Clash detection needs IfcOpenShell 0.8.x (`<0.9`): the 0.9 geometry-tree backends do not
  yet provide the clash API. Other scripts work with 0.8 and 0.9.
* The Navisworks XML importer is written against the documented report structure but has
  not yet been tested on a wide range of real exports. Please send anonymised samples.
* Some items in `vietnam-bim` are marked unverified; see its `references/legal-framework.md`.
