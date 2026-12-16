---
name: navisworks-clash
description: Set up and run Autodesk Navisworks Manage Clash Detective - search sets and selection sets, test types and tolerances, rules, grouping, status workflow, viewpoints and HTML/XML reports - and convert Clash Detective XML reports to bim-skills issues JSON for triage, BCF or dashboards. Use when the user mentions Navisworks, NWD/NWF/NWC files, Clash Detective, search sets, clash groups, clash reports or exporting clash results.
---

# Navisworks Clash Detective

Navisworks is a GUI tool: the agent cannot click inside it, so this skill does two things:

1. gives the user precise, repeatable setup steps (search sets, tests, rules, grouping,
   reports), and
2. converts exported XML reports with `scripts/navisworks_xml_to_issues.py` so results can
   be triaged, tracked and published as BCF outside Navisworks.

## Recommended setup (summary)

1. **Federate** NWC files in an NWF (Append, not Merge). Check units and origins with a
   known grid intersection in each model. Keep one NWF per coordination package.
2. **Search sets** per discipline/system (Find Items > Save Search), not hand-picked
   selection sets: search sets update when models are refreshed.
   See [references/search-sets.md](references/search-sets.md).
3. **Tests** from the clash matrix (`clash-matrix` skill): one test per discipline pair,
   numbered names (`01 STR x HVAC`), type Hard / Hard (Conservative) / Clearance /
   Duplicates, tolerance from the BEP. See [references/test-setup.md](references/test-setup.md).
4. **Rules**: ignore items in the same file / same layer / same composite object where
   appropriate; add insulation and sleeve rules.
5. **Run, group, assign**: group by element or by level and grid, set status, assign to a
   discipline, add comments. See [references/workflow-and-reports.md](references/workflow-and-reports.md).
6. **Export**: XML report for data (this skill's converter), HTML (tabular) for people,
   viewpoints for the meeting. Export/import the tests (Clash Detective > Import/Export
   Clash Tests) so every federation reuses the same set-up.

## Convert an XML report

```bash
uv run scripts/navisworks_xml_to_issues.py report.xml --format table          # status counts per test
uv run scripts/navisworks_xml_to_issues.py report.xml --output clashes.json   # issues JSON
uv run scripts/navisworks_xml_to_issues.py report.xml --status new active --test "01 STR x HVAC" --output open.json
```

Mapping:

| Navisworks | issues JSON |
|---|---|
| clash test name | `labels[0]`, `data.test` |
| status New / Active | `status: open` |
| Reviewed | `in-progress` |
| Approved | `closed` |
| Resolved | `resolved` |
| clash point | `location` (converted to metres using the report `units`) |
| distance (negative = penetration) | `data.distance`, and severity for hard tests (>= 100 mm critical, >= 25 mm major) |
| Item Name / Item Type smart tags | `elements[].name` / `elements[].ifc_class` |
| `IfcGUID` / `GUID` property | `elements[].guid` |
| Assigned To | `assigned_to` |
| clash group | `labels`, `data.group` |

Then run `clash-triage` (grouping, responsibility) and BCF export as needed.

**Report options**: in the Report tab tick at least Summary, Clash Point, Distance,
Status, Assigned To, Item Path and the smart tags Item Name and Item Type, plus the IFC
GUID property if the models came from IFC. Without the GUID, BCF topics cannot select the
elements in other tools.

**Schema caveat**: Autodesk does not publish the XML schema. The converter matches tags
by name (`exchange > batchtest > clashtests > clashtest > clashresults > clashresult`,
`clashgroup`, `clashpoint/pos3f`, `clashobjects/clashobject` with `objectattribute`,
`pathlink/node` and `smarttags/smarttag`) and tolerates missing elements.
`templates/sample-clash-report.xml` is a **synthetic** example of that structure, not a
real export. If a real report converts with empty fields, compare its tags with the
sample and adjust `parse_object()`.

## Pitfalls

* Selection sets frozen to old element IDs after a model refresh: use search sets.
* "Hard" on curved MEP is slow and noisy; "Hard (Conservative)" reports more but misses
  less. Decide per test.
* Resolved clashes reappear as New when models are re-exported with new element IDs.
  Track by GUID (IFC) or by stable clash grouping, not by clash name.
* Units: the report `units` attribute drives the conversion. A report in feet converts
  correctly only if the attribute is present.
