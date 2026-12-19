---
name: test-documentation
description: "Writes test documentation for software, systems or processes - test strategy and test plan (scope, approach, levels, environments, data, entry and exit criteria, risks, schedule, roles), requirements traceability, test cases and scenarios with preconditions, steps, data and expected results, acceptance (UAT) scripts, bug reports, test execution logs, test status and test completion (summary) reports with metrics and a release recommendation, test design techniques and risk-based priorities, aligned with ISO/IEC/IEEE 29119 terms. Use when the user writes a test plan, test cases, UAT script, bug report, traceability matrix or test report, or reviews existing test documents. Not for writing automated test code itself, other technical docs (technical-writing) or acceptance of model deliverables against an IDS (ids-validation)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Test documentation

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Documents and when you need them

| Document | Purpose | Size |
|---|---|---|
| Test strategy | How the organisation or programme tests (levels, tools, standards) | Once, reused |
| Test plan | What, how, when and who for one release or project | Per release |
| Traceability matrix | Each requirement → test cases → results | Living |
| Test cases / scenarios | What to do and what must happen | Per feature |
| UAT script | Business users confirm the system supports their work | Per release |
| Bug report | One defect, reproducible | Per defect |
| Test status report | Progress against the plan, blockers, new risks | Per period |
| Test completion report | What was tested, results, residual risk, recommendation | Per cycle or release |

Scale to the project: a small tool may need one page combining plan and report.
ISO/IEC/IEEE 29119-3:2021 names the two reports "test status report" and "test
completion report"; "test summary report" is the older IEEE 829 name, still common.
Use the name the organisation uses. Last verified: 2026-12-17 (29119-3:2021 table of
contents; the standard's text was not read).

## 2. Test plan

| Section | Contents |
|---|---|
| Scope | In and out of scope; items and versions under test |
| Risks | Product risks scored likelihood × impact; the score sets test depth and order |
| Approach | Per level (unit, integration, system, acceptance, performance, security) and the design techniques used |
| Environments and data | Where tests run; test data source. Never production personal data: mask it or generate synthetic data |
| Entry criteria | Build deployed, data ready, blocking defects of the last cycle fixed |
| Exit criteria | Numbers, e.g. 100 % of critical cases run, at least 95 % passed, 0 open critical defects, every high-risk requirement covered |
| Schedule, roles, tools | Who runs, who fixes, who signs off; dates |
| Deliverables | Which documents of section 1, and where they are stored |

## 3. Test cases

Start from [assets/test-cases.csv](assets/test-cases.csv) (one row per case) and
list the requirements in [assets/traceability.csv](assets/traceability.csv).

| Field | Rule |
|---|---|
| ID and title | `TC-<area>-<nnn>`; title states the behaviour: "Rejects export when no view is selected" |
| Requirement | ID(s) it verifies |
| Preconditions | State and data needed before step 1 |
| Steps | Numbered, one action each, exact inputs |
| Expected result | Observable and specific (values, messages, files); one per step or at the end |
| Priority | Critical, high, medium, low |
| Type | Positive, negative, boundary, regression |

Derive cases with design techniques, not intuition:

| Technique | Use for | Cases |
|---|---|---|
| Equivalence partitions | Input ranges and categories | One value per valid and invalid class |
| Boundary values | Limits (lengths, amounts, dates) | min-1, min, max, max+1 |
| Decision table | Rules that combine conditions | One case per rule column |
| State transition | Workflows and statuses | Every valid transition and one invalid per state |
| Error guessing | Known weak spots | Empty, special characters, large files, lost connection |

Also cover permissions and recovery after errors. Test the highest risks first and
deepest. A tester other than the author must be able to run each case without asking.

### Check traceability

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/test-documentation/scripts/traceability_check.py test-cases.csv --requirements traceability.csv --matrix matrix.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/documents/skills/test-documentation/scripts/traceability_check.py test-cases.csv --requirements traceability.csv --summary --format json
```

Exit 1 lists requirements with no test case, test cases with no or an unknown requirement,
rows without an ID (still counted), duplicate IDs, and results that are not pass, fail, blocked or not run (`unknown-result`:
decide what "Passed with remarks" means and rename it). `matrix.csv` keeps the
requirement's own columns and adds its test cases, results and status: failing, blocked,
unknown result, not run, passed or not covered. `--summary` gives the counts per result
and status and the coverage and pass percentages for the reports. CSV files saved by Excel in any locale
(`;` separator, cp1252 or UTF-16) are read.

## 4. Bug report

```
Title:    [what is wrong] when [condition]
Build:    version, environment, OS, browser/app
Steps:    1. ... 2. ... 3. ...
Expected: ...
Actual:   ... (error text verbatim)
Evidence: screenshot, log, sample file (no confidential data)
Severity: critical / high / medium / low      Frequency: always / sometimes / once
```

One defect per report; reproduce it before filing; attach the smallest file that shows it.
Life cycle: new, triaged, fixed, retest, then closed or reopened. Only the tester who
retested closes a defect; "fixed" is the developer's claim, not the result.

## 5. Test completion report

* Scope and build tested; deviations from the plan.
* Metrics: cases planned, run, passed, failed, blocked; defects by severity and status;
  requirement and risk coverage from `--summary`. A pass rate without coverage misleads:
  95 % passed of 40 % covered is not a release.
* Residual risks and known issues with workarounds; untested areas named.
* Recommendation: release, release with conditions, or do not release, with reasons,
  measured against the plan's exit criteria.
* UAT sign-off is a named business owner's decision with a date. Record who and when.

Write long plans and reports on the organisation's template with `document-writer`;
keep matrices and logs in `spreadsheet-builder`.

## Pitfalls

* Expected results like "works correctly" or "as expected" cannot fail; state the value,
  message or file the tester must see.
* Confusing severity (impact of the defect) with priority (order of fixing); report both
  when the team uses both.
* Test cases that depend on the state left by another case: one failure cascades. Give
  each case its own preconditions.
* Requirement IDs must match exactly in both CSV files (`REQ-1` and `REQ-001` are different
  requirements to the check).
* Blocked cases counted as failed, or dropped from the metrics: report them separately
  with the reason (the matrix gives them their own status).

## Limits

* `traceability_check.py` proves that a link exists, not that the test really verifies
  the requirement. Review the expected results against the requirement text.
* IDs match exactly and case-sensitively, and requirement lists separated by `;` or `,`
  are split; other separators are read as one ID.
* Coverage percentages count requirements, not their risk or size. Weigh them with the
  risk table of the plan.
* Not for automated test code: this skill documents tests, it does not write them.
