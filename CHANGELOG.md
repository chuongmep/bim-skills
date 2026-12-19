# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/);
each plugin is versioned on its own in `.claude-plugin/marketplace.json`.

## [Unreleased]

## [0.10.2] - 2026-12-19

Fixes from a third full review (75 high, 128 medium and 48 low findings), most severe first.
All 16 plugins move to 0.10.2. Most scripts now refuse or report input they used to ignore,
so a file that passed before can exit 1 or 2: the changes to check are listed first.

### Changed behaviour

* **Bad input is never read as empty.** Across the plugins, unreadable numbers and dates,
  unknown statuses, labels and config keys, duplicate ids and rows longer than the header are
  findings (exit 1) or bad input (exit 2). The rule is now in `docs/conventions.md`, with its
  companion: edit only what was selected.
* **IDS booleans are lower case.** `ids_from_spec.py` writes `true`/`false` as IDS 1.0
  requires. `ids_validate.py` rejects `TRUE`/`FALSE`, because IfcTester 0.8 reads `FALSE` as
  true. Regenerate IDS files made with earlier versions.
* **Issue keys.** Clash keys no longer include a revision or date at the end of the model file
  name, so a new revision keeps its tracker rows and BCF topics. Files named that way get new
  keys once.
* `qsra.py` and `cpm_calc.py` use MSPDI Unique IDs, not row numbers, and take the data date's
  time of day into account.
* CSV scripts in `infrastructure` take `--date-format`; an ambiguous date such as
  `05/06/2026` is no longer guessed. `sla_report.py` takes `--tz`.
* `cost_from_qto.py` has `--decimal-comma-in` per file; `cobie_check.py` fails on empty
  Manufacturer, ModelNumber and SerialNumber (`--stage design` for early drops).
* `control_overlay.py`: `--min-recall` applies to `corrected_recall`, default 0.7.
* `scan_injection.py`: new rule PI12 "Not scanned". A file it could not read gives verdict
  REVIEW and exit 1, never OK. It now reads agent rule files such as `.cursorrules` and
  `.mdc`. It still misses most attacks that avoid stock phrases (5 of 56 caught in the
  held-out set), so a clean scan is only a first filter; `SKILL.md` says so.
* `render_batch.py` logs dry runs to `validate-log.csv`, not to the real log.
* `update_tracker.py` reopens an accepted group when new clashes join it, and stores the
  members in a `member_keys` column.

### Fixed

* `ifc_bulk_edit.py` and `progress_to_ifc.py` copy shared property sets before editing, so
  elements that were not selected keep their values.
* Planning: finish dates no longer land one working day late when the data date is at the
  start of the day; remaining lags, percent lags and deleted baseline work are counted.
* Carbon: module D is split into D1/D2 and never mixed into A-C totals; `carbon_from_ifc.py`
  reports assumed material splits. ICE v4.1 figures were removed (the licence has ended).
* Georeferencing: `Scale` 0 and incomplete IFC2X3 map conversions are refused in the civil,
  construction and coordination scripts; combined factors are only given for conformal CRSs.
* Coordination: a clash test with no usable geometry, and an IDS that applies to nothing, no
  longer look like a pass. Reports print what was not checked.
* Deviation, quantity, COBie, occupancy, sensor, LandXML, sheet-issue and licence checks no
  longer pass on missing or unreadable data.
* `email_auth_check.py` follows RFC 9989 (tree walk, `np`, `psd`; `pct` is obsolete).
* Office checks find leftover placeholders, personal metadata and uncalculated workbooks
  they used to miss. `action_log.py` does not write over rows with a conflicting id.
* Add-in CI template builds again (NETSDK1005).
* Facts: Revit 2026.5 and .NET 10, removed Revit API calls per year, Bonsai 0.9.0,
  FreeCAD 26.3, IFC support in Tekla, BricsCAD and Vectorworks, Revit survey point clip.

### Added

* Output evals for the 31 skills that had none; every skill now has them.
* `skipped_checks` and `coverage` are documented as optional fields of `issues@1`.
* `bim-measures.tmdl` for Power BI, and an edge-case test file for each plugin.

## [0.10.1] - 2026-12-17

Fixes from the full audit of v0.10.0 (16 P0 and 38 P1 findings, most severe first). All 16
plugins move to 0.10.1. Every functional fix has a regression test; the suite now runs 1,242
tests on Python 3.10 and 3.12.

### Fixed

* Wrong-result and safety-critical gates: Speckle 2026.9 versions now load through
  `operations.receive3` with `specklepy[bundle]==2026.9.3` and Python 3.11+;
  `qsra.py` compares the target by calendar date and recomputes the finish per iteration;
  `sla_report.py` counts unanswered tickets as first-response breaches and open tickets past
  target in resolution; `scorecard_summary.py` flags unscored must-haves and incomplete
  candidates; `bep_check.py` reads the Appendix A Compliance column, fails `No`/`Partial`
  and requires the template sections; `egress_calc.py` excludes nested and GFA spaces;
  `cobie_extract.py` limits rows to one building, handles hand-fill Contact gaps and uses
  the IFC square-metre default when AREAUNIT is missing; `space_inventory.py` does the same
  and reads type-level classification; `setting_out.py` reads IFC2X3 `ePSet_MapConversion`
  on project or site with its MapUnit; `grid_passing.py` reports spaces with no grid points;
  `ifc_alignment_info.py` compares ALB012 in metres and requires a valid Axis; and
  `alignment_compare.py` no longer passes a 2D IFC against a profile.
* Coordination: clash groups keep `test`, mode and distance, `clash-run` does not run
  duplicates twice, and an empty coverage list no longer closes tracker rows. Federation
  F02 compares effective scale and CRS. Model health accepts both ePSet spellings and
  `IfcRigidOperation`, and marks H12/H13 skipped when geometry fails. Transmittal flags a
  missing revision suffix.
* Data and checks: SQLite and charts no longer count openings and virtual elements as
  physical; BCF enforces a title and rejects malformed fields; IDS/BCF document no-id
  support; the area comparison refuses a different basis; xlsx literal `#N/A` text is no
  longer an error cell; modular COBie and space units are consistent; APS webhooks request
  `data:write` and paginate correctly; IFC2X3 pset spelling is consistent across GIS and
  model health.
* Planning: MSPDI inactive tasks are excluded; calendar comparison matches XER/MSPDI;
  failed BEI emits an issue; monthly PPM is 12 visits; milestone gaps stop rebasing total
  slip; the CPM finish test uses open ends; `schedule-updating` no longer calls a sibling
  skill's script by relative path.
* Documents and office: PowerPoint checks recurse into groups, rendering clears stale slide
  images, DOCX placeholders are read from text boxes, tracked property changes are counted,
  and review/performance checks handle blank comments and Markdown headings.
* Facts and wording: LOD 2026 with LOD 250, Primavera P6 Version 26, ANSI/ASHRAE 223-2026,
  Speckle 2026.9, Autodesk Forma/ACC naming, prompt-injection corpus count, CDE
  end-of-life wording.
* Misc: unhandled output paths return `error:` + exit 2; README data count is 9; UI/UX
  sections are back in order; `ifc_clash.py` no longer uses `wrapped_data`.

### Added

* Output-quality evals for `navisworks-clash`, `workstation-standards` and `ms-project`.
* Regression coverage for every P0/P1 fix, including cross-format schedule comparison,
  Python 3.10 UTC timestamps, multi-building COBie, missing AREAUNIT and IFC2X3 setting-out.

## [0.10.0] - 2026-12-17

Fixes from the expert review of v0.9.1 (one report per plugin: 55 critical, 198 major,
91 minor findings), most severe first. All 16 plugins move to 0.10.0. Every skill now has a
`## Limits` section, and most skills ship output-quality evals in `skills/<skill>/evals/evals.json`.

### Fixed

* Scripts that exited 0 with wrong results, each with a regression test written first:
  `cost_from_qto.py` and `replacement_forecast.py` misread thousands and decimal separators
  (now refused as ambiguous unless `--decimal-comma` / `--thousands-comma`);
  `schedule_check.py` BEI used P6 planned dates on XER files and printed a ratio as a percent
  (now needs `--baseline`); `xlsx_check.py` passed workbooks with no cached values;
  `warnings_summary.py` hid new warning types when the total was unchanged;
  `cobie_extract.py` copied type properties onto components; `ids_from_spec.py` wrote IDS
  with misspelled entities and properties (new `--lint`); `area_check.py` gave 0 m² on the
  sample model; `ifc_summary.py` reported storey elevation in model units;
  `ifc_alignment_info.py` missed ALB004 and other alignment rules; the QA/QC score reached 0
  on real models (new `--score-mode`); `carbon_from_ifc.py` overwrote the source per module;
  `glossary_check.py` failed on CJK and Thai terms; `render_batch.py` wrote invalid JSON.
* `prompt-injection-scan` caught 18 of 46 known attack phrasings; it now catches 46 with no
  false positives on a 50-sentence AEC corpus.
* `ids_validate.py --html/--bcf` crashed on IfcTester 0.9 because the model was freed before
  the reports were written; the model is now kept alive. `element.wrapped_data.file` replaced
  by `element.file`. `docs/conventions.md` gives the real reasons for the `<0.9` pin.
* Wrong or outdated facts corrected and dated "last verified: 2026-12-17", among them:
  FIDIC Yellow Book 1.9, Navisworks 2027 Clash Detective UI, Rhino 9 / Grasshopper 2,
  Tekla 2026 IFC 4.3.2, Civil 3D `GetAlignmentIds`, all-users add-in folders for Revit 2027
  and AutoCAD 2026, APS Free/Paid tiers and Developer Hub, GDPR legal basis for employee
  data, EU AI Act dates after Regulation (EU) 2026/1744, Sora shutdown, FAQPage advice,
  LEED v5, EN 15978:2026, ICE v4.1, Brick 1.5, UK National Annex 2021 naming (new
  `--edition 2021`), MCP 2026-07-28, BOMA Z65.1-2024 and withdrawn ISO 9836, TimeLiner data
  sources, MS Project MPX, Project Online retirement, Autodesk Construction Cloud renamed
  Autodesk Forma (March 2026).

### Added

* planning: new skill `schedule-risk-analysis` (Monte Carlo QSRA, P50/P80, criticality)
  with `qsra.py`. 144 skills in total.
* 66 new scripts (64 to 130), each with tests on synthetic data, for example
  `cpm_calc.py`, `update_trend.py`, `windows_analysis.py`, `xer_summary.py` (planning);
  `cobie_check.py`, `ppm_schedule.py`, `brick_validate.py` (operations); `crs_probe.py`,
  `mass_haul.py`, `alignment_compare.py` (civil); `federation_check.py`, `rfi_log_stats.py`
  (coordination); `revit_compat_scan.py`, `addin_manifest_check.py`, `dyn_inspect.py`
  (programming); `check_media.py`, `subtitle_check.py`, `email_auth_check.py` (marketing);
  `scorecard_summary.py`, `review_comment_lint.py` (hr); `egress_calc.py`, `pdf_preflight.py`
  (design); `mermaid_check.py`, `deck_render.py` (documents); `speckle_inventory.py` (data).
* `--format issues` (issues@1) on many more checkers; `documents` office checks are exempt.
* `templates/skill-template` has a `## Limits` section; `pyproj` added to the dev group.

## [0.9.1] - 2026-12-17

modeling and data at 0.9.1; other plugins stay at 0.9.0.

### Fixed

* modeling 0.9.1, data 0.9.1: version facts checked against vendor sources on 2026-12-17.
  Revit IFC property mapping in *Modify Setup* dates from 2026.3, not 2027 (`revit-families`,
  `template-setup`, `ifc` export mapping); Civil 3D drainage tools from 2026.2 and Daylight
  Feature Line from 2026.1; `multiconn_archicad` is a community client, not official;
  Archicad 30 noted; Bonsai 0.9.x alpha and Blender 5.3 / 5.2 LTS; USIBD LOA v3.1;
  iModelHub API deprecated, not retired; FreeCAD 1.1.1 noted.

### Changed

* modeling 0.9.1: the 24 skill descriptions are rewritten around user intent (what the user
  is doing or seeing, the words they type) instead of a list of contents, 24 % shorter
  (15 915 to 12 071 characters), each still ending with "Not for ... (see ...)".
  `tekla-structures` moves its note on Open API code from the description to the body.

## [0.9.0] - 2026-12-17

Fixes from the second skill review of 2026-12-17 (3 P0, 47 P1, 110 P2, 54 P3 items), the
Agent Skills specification and the Claude plugin directory rules. All plugins at 0.9.0.

### Removed

* management: the `vietnam-bim` skill, and every national law, decree, QCVN/TCVN and
  Vietnamese-language example in other skills (hr-policy, it-governance, building-codes,
  area-calculation, cost-estimation, site-logistics, maintenance-planning, delay-analysis,
  rfi-writer, translation-glossary, email-writer and others). Skills stay country-neutral;
  `validate_repo.py` fails on national law references. LOTUS dropped from green-certification.

### Fixed

* P0: `ifc` edit example no longer uses the non-existent `IfcBollard`; `excel_diff`
  `--read-only Area` matches `Area [m2]` and `--format csv` refuses to write while problems
  remain; the `devops-ci-cd` add-in workflow strips the `v` from the tag before `-p:Version`.
* units: `ifc`, `databricks-bim` and `cad-interop` teach `unit_to_si` for areas, volumes and
  masses (no squared length factor, no `calculate_unit_scale` for prefixed units).
* clash-detection: overlaps that share a face (wall in slab) are found by a collision pass;
  clearance mode reports them as collisions. coordination-meeting keeps approved clashes
  and human statuses. Every issues@1 writer adds a stable `data.key`; misspelled IFC classes
  exit 2 instead of passing.
* gis-bim / field-bim: `IfcMapConversion.Scale` is checked against the units (`unit-scale`);
  `setting_out` stops when it does not match. space-management and COBie read any quantity
  set (IFC2X3 `BaseQuantities`). `gbxml_check` keeps doors out of the WWR; `voltage_drop`
  takes a resistance per batch row; `area_check` sums one area basis and skips nested spaces.
* prompt-injection-scan: fewer false positives on ordinary text; nested archives, split
  hidden Word runs and requests to read and post secret files are caught; `--since` keeps an
  earlier BLOCKED verdict; `--repo` scans git files (`--include-ignored` for the rest).
* scripts that read text accept UTF-8 with or without BOM, UTF-16 and cp1252 and normalise to
  NFC (`glossary_check`, `iso19650_name`); `xlsx_check --sheet` rejects unknown sheets;
  `build_midp` reports unwritable output with exit 2.
* Revit 2027: add-in folders under Program Files (software-deployment, it-support), the
  installer template, .NET 10 targets, the IFC property-mapping screen; analytical model text
  for Revit 2023+.

### Changed

* Behaviour: `deviation_classes` reports `tolerance` as `{minus, plus}` and takes
  `--max-out-percent`; `cost_from_qto` rejects decimal commas without `--decimal-comma`;
  `crane_reach` checks the pick radius (`--pick`); `pointcloud_summary` flags
  `unit-unknown` and reads the horizontal WKT unit; `ifc_clash` self-checks flag overlapping
  wall corners (`--no-collision` turns the pass off); `model_health` adds H11-H13;
  `check_names` exits 1 when it checked no name; COBie adds an Attribute sheet and no longer
  defaults AssetType to Fixed; `schedule_compare` uses one constraint vocabulary.
* Facts brought up to date: ISO 19650 revision status, Uniclass 15 tables (`Ro`, `RK`),
  Project Online retirement, LEED v4.1 daylight tiers, EDGE v4, ASHRAE Guideline 14-2023,
  OWASP LLM and Agentic Top 10 2026, MCP 2026-07-28, Bonsai on Blender 5.1+, FreeCAD 1.1,
  Archicad 29, Tekla 2026, Civil 3D 2027, Autodesk multi-user retirement.
* repo: skills follow the Agent Skills specification layout. Every skill `templates/` folder
  is now `assets/`; every SKILL.md has `license: MIT`, double-quoted `description`, and a
  `compatibility` line when it needs scripts (uv, Python 3.10+) or a host application.
  SKILL.md names every file in `references/`, `assets/` and `scripts/` (one level deep).
  The validator enforces these, and CI runs `skills-ref validate` on every skill.
* repo: every plugin has a square `.claude-plugin/icon.png` and `icon` in plugin.json;
  `scripts/build_directory.py` and `.github/workflows/directory.yml` publish a script-free
  copy of each plugin to the `directory` branch for the Claude plugin directory (scripts run
  from GitHub, pinned to the tag). Command and agent descriptions are double-quoted.
* repo: `scripts/eval_triggers.py` measures whether each skill triggers on its eval set in
  `evals/triggers/` (calls the Claude API; `--dry-run` to check the sets).

## [0.8.0] - 2026-12-17

Fixes from the full skill review of 2026-12-17 (20 P0, 89 P1, 205 P2, 100 P3 items). All
plugins at 0.8.0.

### Fixed

* repo: every script that uses IfcOpenShell or IfcTester pins `>=0.8.4,<0.9` (the 0.9
  ifctester crashed on `--html`/`--bcf`), and every script writes UTF-8 on Windows. The
  validator enforces both, warns on descriptions without "Not for", on "Not for" names that
  are not skills, and on "Last verified" dates over a year old.
* units: quantities are converted per unit type, and an SI prefix is raised to the unit's
  power (`calculate_unit_scale` gives 0.001 for mm², not 1e-6, and 1000 for kg). Fixed in
  sqlite-bim, ifc_query, model-diff, parameter-completeness, area-calculation,
  quantity-takeoff, embodied-carbon, ifc-infrastructure and COBie. Power BI, Databricks and
  Polars guidance no longer cubes the length scale. New `examples/sample-model-mm.ifc` and
  `tests/test_units.py`.
* coordination, data: a stable `data.key` runs from clash through triage, report and BCF,
  so BCF topic GUIDs no longer collide between rounds; triage keyword false positives,
  Navisworks unknown units, the completeness gate, report deduplication and model-health
  rules fixed; IDS booleans upper case.
* modeling: VN-2000 EPSG codes (UTM 48N/49N and the TM-3 zones), FormIt maintenance status,
  Bonsai Pset snippet, Revit built-in IFC export parameters, Coordinate Base and
  Geographic Reference settings.
* programming: `aps.py` keeps Model Derivative calls in the data's region; pyRevit uses
  `ElementId.Value` (IntegerValue was removed in Revit 2026); Dynamo PythonNet3 defaults,
  .NET 8/10 porting guide.
* operations: `cobie_extract.py` writes COBie 2.4 Contact, Zone and System sheets, takes the
  guarantor from the point of contact, parses ISO 8601 durations and excludes segments and
  fittings from Components; it returns 1 when it finds gaps.
* civil: `ifc_alignment_info.py` uses the file's angle and length units and checks ALB015;
  IFC 4.3 facility-part wording.
* management: `classify_ifc.py` writes schema-valid IFC2X3 and classifies types by default;
  vietnam-bim follows Decree 217/2026/NĐ-CP and Decision 1986/QĐ-BXD.
* planning: `schedule_check.py` reads MSPDI slack in tenths of a minute, baselines and
  calendars, and adds BEI, dangling and out-of-sequence checks.
* Every SKILL.md description has a "Not for" line; facts that could not be checked against a
  primary source are marked "(unverified)".

### Added

* Scripts: `warnings_summary.py`, `catalog_check.py`, `pointcloud_summary.py` (modeling);
  `update_tracker.py`, `check_issue_set.py` (coordination); `excel_diff.py` (data);
  `area_check.py` (design); `schedule_compare.py` (planning); `template_inspect.py check`,
  `traceability_check.py` (documents); `voltage_drop.py`, `gbxml_check.py` (analysis);
  `place_by_station.py` (civil); `crane_reach.py`, `cost_from_qto.py`, `setting_out.py`,
  `progress_to_ifc.py`, `deviation_classes.py` (construction); `space_inventory.py`,
  `bms_points.py`, `replacement_forecast.py` (operations); `render_batch.py` (marketing).
* Templates: RFI form and log, transmittal and document register, LOIN matrix, basis of
  schedule, delay event register, competency matrix, LLM eval set, AI tool, licence and
  risk registers, content calendar, README, ADR and test-case templates.
* Current facts: Vietnam personal data law 91/2025/QH15 and Decree 356/2025, Cybersecurity
  Law 116/2025, AI Law 134/2025, QCVN 04-3:2026/BXD, EU AI Act Art. 50, EU Pay Transparency
  Directive, Windows 10 end of support, 460-day code-signing certificates, Gmail bulk-sender
  rules, voice-model weight licences.

## [0.7.0] - 2026-12-17

### Added

* infrastructure: new `prompt-injection-scan` skill. `scan_injection.py` checks IFC, BCF,
  Word, Excel, PowerPoint, PDF, e-mail, HTML, Markdown, XML/IDS, JSON, CSV and zip files
  for prompt injection before an agent reads them: instruction overrides, fake system
  markers, claimed approval, destructive tool and shell commands, exfiltration links, text
  addressed to an AI (English and Vietnamese), hidden Unicode, encoded payloads and hidden
  carriers (white or tiny text, very hidden sheets, comments, invisible PDF text). Writes
  issues JSON and, for text and IFC, a sanitized copy. `ai-security` now points to it.
  `--repo` scans a cloned reference repository on first clone and after each pull: agent
  instruction files as trusted context, source code (Trojan Source bidi), and settings
  that run code (agent hooks, pre-approved tools, MCP servers, folder-open tasks,
  devcontainer and npm install scripts), with a ledger of scanned commits (`--record`,
  `--since last`).
* dev: `pypdf` in the dev dependency group for the PDF tests.

### Changed

* All plugins at 0.7.0.

## [0.6.0] - 2026-12-17

### Added

* data: new `bim-data-analysis` skill. It analyses the `sqlite-bim` export with Polars and
  charts it with Matplotlib and Seaborn. `bim_charts.py` draws element counts, a property
  completeness heatmap and a GlobalId diff between two exports, and prints the numbers
  behind each chart. References cover Polars patterns and chart rules.
* README: Update section on updating each install method (npx skills, installer, Claude Code plugin).

### Changed

* CI: `actions/download-artifact` moved to v7; v6 still targeted Node 20.
* GitHub: issue forms (bug report, skill improvement, skill request) with required
  fields and a plugin dropdown; blank issues disabled; fuller pull request template.
* data: `databricks-bim` reorganised around the CLI (profiles, Unity Catalog commands,
  `databricks fs cp` to volumes), the data layer (raw/bronze/silver/gold) and ETL (parse
  task, Auto Loader `read_files`, Lakeflow Spark Declarative Pipelines with expectations).
  New `references/bundle-example.md` deploys the nightly job and pipeline as a bundle.

## [0.5.0] - 2026-12-17

### Changed

* CI and release: GitHub Actions moved to Node 24 versions (`actions/checkout@v5`,
  `astral-sh/setup-uv@v7`, `actions/setup-node@v5`, `actions/upload-artifact@v6`,
  `actions/download-artifact@v6`) ahead of the Node 20 deprecation on runners.

### Added

* design: `web-ui-components` "Before shipping" covers Playwright checks (screenshot
  comparison, `@axe-core/playwright` scan, reduced-motion and dark-mode emulation,
  Playwright MCP for agents); resources gain a Testing section; `ui-ux-design` points its
  automated accessibility check there.

* design: `web-ui-components` and `ui-ux-design` no longer mention IFC, BIM, Revit or
  `powerbi-bim`, so they apply to any web UI.

## [0.4.0] - 2026-12-17

### Changed

* CI and release: macOS runners removed from the installer matrices; GitHub-hosted macOS
  runners were not being acquired and held runs in the queue.

### Added

* 40 skills: the "New projects" section in `references/resources.md` now covers all of 2026
  and gains 86 more repositories (MCP servers for Revit, AutoCAD, FreeCAD, Grasshopper,
  CesiumJS; official APS and Cesium agent skills; DWG/IFC/point-cloud libraries; takeoff
  and estimating tools), screened for activity and fake listings.

* README: four badges instead of eleven.

* modeling: `archicad` gains an "Automation (JSON / Python API)" section on Tapir (port,
  `ExecuteAddOnCommand`, `multiconn_archicad`, `dryRun`, MCP server); resources add
  multiconn_archicad and tapir-archicad-MCP.

## [0.3.0] - 2026-12-16

### Added

* planning: `primavera-p6` gains `references/resources.md` with open-source XER readers (MPXJ,
  xerparser), minimal examples and the XER table layout; `scheduling-tools` lists xerparser.

* programming: `pyrevit` covers the pyRevit Agent Runtime (MCP setup, tools, script contract,
  guard errors, security) in `references/agent-runtime.md`, and more extension features (smart,
  URL and invoke buttons, WPF windows, output charts, hooks, Routes, admin CLI) in
  `references/extension-features.md`; resources gain the official docs.

* programming: `dynamo` gains `references/resources.md`, curated links (official docs, Python
  nodes, Zero-Touch C# guides and repositories, DesignScript guides, packages, launchers,
  courses), partly from Awesome-Dynamo.

* 55 skills gain `references/resources.md`: 191 curated open-source repositories (SDKs,
  official samples, libraries, tools), linked from a new `## Resources` section in each
  SKILL.md.

* 36 skills gain a "New projects (second half of 2026)" section in `references/resources.md`:
  90 open-source repositories created since June 2026 (MCP servers for Revit, AutoCAD,
  Navisworks, Archicad, SketchUp, P6; file readers; takeoff tools), screened for activity.

## [0.2.0] - 2026-12-16

### Added

* Install with `npx skills add chuongmep/bim-skills` (the open `skills` CLI) for any agent.
  CI checks that the CLI finds every skill and installs them on Linux and Windows; the
  release checks an install from the new tag.

* `validate_repo.py` rejects links in a skill's Markdown that point outside the skill
  folder, since skills are installed one by one.

### Changed

* The former `planning` plugin (ISO 19650, BEP, EIR, MIDP, naming, classification) is now
  `management`; its command is `/management:bep`. `planning` now holds project scheduling.

* data: `ifc-fundamentals`, `ifc-query`, `ifc-edit`, `ifc-create` and `ifc-export-mapping` merged
  into one `ifc` skill (details in `references/`, all scripts in `scripts/`).

* `cobie-handover` moved from data to the new operations plugin.

* programming is one skill per API: `revit-addin-scaffold`, `revit-api-csharp`, `revit-lookup` and
  `revit-testing` merged into `revit-api` (details in `references/`); `rhinocommon` and `rhino-mcp`
  merged into `rhino-api`.

* **Flat layout by work area (0.2.0):** seven plugins, `modeling`, `design`, `planning`,
  `coordination`, `data`, `programming` and `documents`, replace the earlier tool-named
  plugins. Install with `/plugin install <group>@bim-skills`. Skill names are unchanged.

### Added

* Daily BIM work: modeling `point-cloud-processing`, `scan-to-bim`, `lod-loin-guide`,
  `template-setup`; coordination `model-diff` (`ifc_diff.py`), `rfi-writer`, `transmittal`;
  design `area-calculation`, `building-codes`; data `speckle`, `schedule-excel-roundtrip`;
  programming `dynamo`, `pyrevit`.

* programming: `aps-api` (Autodesk Platform Services: tokens, Data Management, Model Derivative, ACC).

* documents: `technical-writing` (READMEs, guides, API reference, architecture docs, ADRs,
  runbooks, release notes) and `test-documentation` (test plans, test cases, UAT, bug reports,
  test summary reports).

* **marketing** plugin: `marketing-plan`, `content-marketing`, `video-production`,
  `programmatic-video` (Remotion, Motion Canvas, Manim, gifenc, ffmpeg), `ai-voice-audio`
  (Whisper, F5-TTS, Coqui TTS, Bark, RVC, OpenVoice).
* design: `ui-ux-design`, `web-ui-components` (shadcn/ui and animated collections, Motion,
  anime.js, Lottie, Two.js, Konva, Lume).

* **hr** plugin: `recruitment`, `onboarding-offboarding`, `performance-review`, `hr-policy`.
* documents: `meeting-notes`. infrastructure: `ai-security`, `it-governance`.
* Units: a shared units checklist in `cad-interop`, and a short Units section with the
  tool-specific traps in each modelling, data, civil, analysis and design skill.

* **planning** plugin (scheduling): `scheduling-fundamentals`, `primavera-p6`, `ms-project`,
  `scheduling-tools`, `schedule-quality-check` (`schedule_check.py` for P6 XER and MS Project XML,
  DCMA-style metrics), `schedule-updating`, `delay-analysis`.

* **civil** plugin: `ifc-infrastructure` (`ifc_alignment_info.py`), `gis-bim` (`georef_check.py`),
  `alignment-corridor` (`landxml_alignment.py`), `bridge-bim`, `earthworks` (`cut_fill.py`).
* **infrastructure** plugin (IT): `devops-ci-cd`, `it-support`, `help-desk`, `software-deployment`,
  `license-management`, `cde-administration`, `workstation-standards`, `backup-security`.
* **digital** plugin: `digital-strategy`, `ai-in-aec`, `llm-bim-agents`, `innovation-proposal`,
  `tech-radar-aec`, `technology-adoption`, `training-program`, `knowledge-management`,
  `low-code-automation`.
* design: `rhino-modeling`, `render-engines`, `ai-render`, `illustrator`, `photoshop`, `indesign`.
* modeling: `blender`, `freecad`, `formit`, `microstation-openroads`, `allplan`, `vectorworks`, `bricscad-bim`.

* **operations** plugin: `fm-asset-data` (`asset_register.py`), `maintenance-planning`,
  `digital-twin-architecture`, `iot-integration`, `brick-haystack` (`ifc_to_brick.py`), `space-management`.

* **analysis** plugin: `embodied-carbon` (`carbon_from_ifc.py`), `energy-modeling`, `daylight-solar`,
  `green-certification`, `structural-analysis-exchange`, `mep-calculations` (`mep_sizing.py`).

* **construction** plugin: `quantity-takeoff` (`qto_from_ifc.py`), `cost-estimation`,
  `4d-scheduling` (`link_schedule.py`), `site-logistics`, `field-bim`, `progress-tracking`,
  `as-built-verification`.

* programming: `autocad-api`, `civil3d-api`, `navisworks-api`.

* modeling: `revit-modeling`, `revit-families`, `revit-documentation`, `revit-model-health`,
  `autocad` (`dxf_audit.py`), `civil3d` (`landxml_summary.py`), `3dsmax`, `sketchup`, `archicad`,
  `tekla-structures`, `shared-coordinates`, `cad-interop`.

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
