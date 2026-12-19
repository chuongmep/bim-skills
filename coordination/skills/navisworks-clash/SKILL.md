---
name: navisworks-clash
description: "Set up and run Autodesk Navisworks Manage Clash Detective - search sets and selection sets, test types and tolerances, rules, grouping, status workflow, viewpoints and HTML/XML reports - and convert Clash Detective XML reports to bim-skills issues JSON for triage, BCF or dashboards. Use when the user mentions Navisworks, NWD/NWF/NWC files, Clash Detective, search sets, clash groups, clash reports or exporting clash results. Not for the Navisworks .NET API or plug-ins (navisworks-api), ACC Model Coordination clash results (aps-api) or IFC clash runs without Navisworks (clash-detection)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. Clash Detective steps need Autodesk Navisworks Manage; the script reads its XML reports without it."
---

# Navisworks Clash Detective

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Navisworks is a GUI tool: the agent cannot click inside it, so this skill does two things:

1. gives the user precise, repeatable setup steps (search sets, tests, rules, grouping,
   reports), and
2. converts exported XML reports with `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/navisworks-clash/scripts/navisworks_xml_to_issues.py` so results can
   be triaged, tracked and published as BCF outside Navisworks.

Clash Detective is in **Navisworks Manage** only; Simulate and Freedom cannot run clash
tests (Autodesk product comparison, last verified: 2026-12-17).

**Version note (last verified: 2026-12-17).** The workflow is the same in 2025-2027, but
the Clash Detective window changed in **2027**:

| 2025-2026 | 2027 |
|---|---|
| Tabs: Select, Rules, Results, Report | Select settings are in the main window; Rules, Results and Report open as separate windows (buttons of those names) |
| One test created at a time | Add Tests creates several tests at once (Autodesk's what's-new calls it a clash test matrix) |
| Flat test list | Folders and subfolders; Reset, Compact, Update and Delete and rules apply per folder; drag to reorder |

Names below use "Rules", "Results" and "Report" for both the 2025-2026 tab and the 2027
window. Sources: Navisworks 2027 help, *Clash Tests*; Graitec, *Navisworks 2027*
(2026-05-14). Check the help of your release when a label differs.

Many teams now run automatic clash detection in Autodesk Forma (Autodesk Construction Cloud, ACC,
until March 2026) Model Coordination instead of Clash Detective; its results come through the APS API
(`aps-api`, `references/forma-acc.md`), not this converter. The Navisworks Coordination
Issues add-in opens Model Coordination models and views in Navisworks and lets you work
with Model Coordination issues there (Navisworks 2020 and later).

## Recommended setup (summary)

1. **Export NWC** from the authoring tools with the same coordinate base. From Revit:
   shared coordinates, element parameters converted (without them, search sets on Revit
   properties find nothing), element IDs converted, linked files as agreed (option names
   differ by exporter version: check the NWC export options of yours).
2. **Federate** NWC files in an NWF (Append, not Merge). Check units and origins with a
   known grid intersection in each model. Keep one NWF per coordination package.
3. **Search sets** per discipline/system (Find Items > Save Search), not hand-picked
   selection sets: search sets update when models are refreshed.
   See [references/search-sets.md](references/search-sets.md).
4. **Tests** from the clash matrix (`clash-matrix` skill): one test per discipline pair,
   numbered names (`01 STR x HVAC`), type Hard / Hard (Conservative) / Clearance /
   Duplicates, tolerance from the BEP. See [references/test-setup.md](references/test-setup.md).
5. **Rules**: ignore items in the same file / same layer / same composite object where
   appropriate; add insulation and sleeve rules.
6. **Run, group, assign**: group by element or by level and grid, set status, assign to a
   discipline, add comments. See [references/workflow-and-reports.md](references/workflow-and-reports.md).
7. **Export**: XML report for data (this skill's converter), HTML (tabular) for people,
   viewpoints for the meeting. Export/import the tests (Clash Detective > Import/Export
   Clash Tests) so every federation reuses the same set-up. In 2027, put the tests of one
   discipline pair in a folder and run or reset the folder.

## Convert an XML report

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/navisworks-clash/scripts/navisworks_xml_to_issues.py report.xml --format table          # status counts per test
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/navisworks-clash/scripts/navisworks_xml_to_issues.py report.xml --output clashes.json   # issues JSON
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/coordination/skills/navisworks-clash/scripts/navisworks_xml_to_issues.py report.xml --status new active --test "01 STR x HVAC" --output open.json
```

Mapping:

| Navisworks | issues JSON |
|---|---|
| clash test name | `labels[0]`, `data.test` |
| status New / Active | `status: open` |
| Reviewed | `in-progress` |
| Approved | `closed` |
| Resolved | `resolved` |
| clash point | `location` (converted to metres using the report `units`; unknown units exit 2 unless `--units` is given) |
| test type Duplicates | `category: geometry`, severity major |
| distance (negative = penetration) | `data.distance`, and severity for hard tests (>= 100 mm critical, >= 25 mm major) |
| Item Name smart tag | `elements[].name` |
| IFC Entity / Entity property, or Item Type when it starts with `Ifc` | `elements[].ifc_class` (else null; the raw Item Type is kept in `elements[].item_type`) |
| `IfcGUID` / `GUID` property | `elements[].guid` |
| Assigned To | `assigned_to` |
| clash group | `labels`, `data.group` |

Then run `clash-triage` (grouping, responsibility) and BCF export as needed.

**Report options**: in Report (tab up to 2026, window in 2027) tick at least Summary,
Clash Point, Distance, Status, Assigned To, Item Path and the smart tags Item Name and Item Type, plus the IFC
GUID property if the models came from IFC. Without the GUID, BCF topics cannot select the
elements in other tools.

**Schema caveat**: Autodesk does not publish the XML schema. The converter matches tags
by name (`exchange > batchtest > clashtests > clashtest > clashresults > clashresult`,
`clashgroup`, `clashpoint/pos3f`, `clashobjects/clashobject` with `objectattribute`,
`pathlink/node` and `smarttags/smarttag`) and tolerates missing elements.
`assets/sample-clash-report.xml` is a **synthetic** example of that structure, not a
real export. If a real report converts with empty fields, compare its tags with the
sample and adjust `parse_object()`.

## Limits

* The agent cannot click in Navisworks: every set-up step is an instruction for the user,
  and this skill cannot check that it was followed. Ask for the exported test XML
  (Import/Export Clash Tests) or a report to verify.
* Autodesk publishes no schema for the clash report or test XML. The converter is built on
  the observed structure and a synthetic sample; a release can rename tags without notice.
  The skill does not write test XML for the same reason.
* Clash points are in the NWF's coordinates, not necessarily the IFC or survey ones.
* Approved status lives on the clash result: when element IDs change on re-export, the
  result is new and the approval is lost (see Pitfalls).
* Numbers the converter cannot read (a decimal comma) and unknown statuses are named in a
  warning on stderr: the value stays empty, the status is read as open. Check them by hand.

## Pitfalls

* Selection sets stay frozen to old element IDs after a model refresh: use search sets.
* "Hard" on curved MEP is slow and noisy; "Hard (Conservative)" reports more but misses
  less. Decide per test.
* Resolved clashes reappear as New when models are re-exported with new element IDs.
  Track by GUID (IFC) or by stable clash grouping, not by clash name.
* Units: the report `units` attribute drives the conversion; an unknown value stops the
  converter and a missing one is read as metres with a warning (`--units ft` overrides).
  `ft-in` is read as decimal feet (unverified): check one clash point against the model.
* Item Type is often "Solid", "Geometry" or a family name, so `clash-triage` cannot infer
  the discipline. Tick an IFC Entity property in the report, or give `clash-triage`
  rules by model name or name keywords.
* Clash points are in the NWF's coordinates, which can differ from the IFC coordinates a
  BCF viewer uses (shared vs internal origin, NWC transforms). Check one clash point
  against the IFC before publishing BCF cameras.

## Resources and evals

Output-quality test cases: [evals/evals.json](evals/evals.json).
