---
name: test-documentation
description: "Writes test documentation for software, systems or processes - test strategy and test plan (scope, approach, levels, environments, data, entry and exit criteria, risks, schedule, roles), requirements traceability, test cases and scenarios with preconditions, steps, data and expected results, acceptance (UAT) scripts, bug reports, test execution logs and test summary reports with metrics and a release recommendation, aligned with ISO/IEC/IEEE 29119 terms. Use when the user writes a test plan, test cases, UAT script, bug report, traceability matrix or test report, or reviews existing test documents. Not for writing automated test code itself, other technical docs (technical-writing) or acceptance of model deliverables against an IDS (ids-validation)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Test documentation

## 1. Documents and when you need them

| Document | Purpose | Size |
|---|---|---|
| Test strategy | How the organisation or programme tests (levels, tools, standards) | Once, reused |
| Test plan | What, how, when and who for one release or project | Per release |
| Traceability matrix | Each requirement → test cases → results | Living |
| Test cases / scenarios | What to do and what must happen | Per feature |
| UAT script | Business users confirm the system supports their work | Per release |
| Bug report | One defect, reproducible | Per defect |
| Test summary report | What was tested, results, risk, recommendation | Per cycle |

Scale to the project: a small tool may need one page combining plan and report.

## 2. Test plan

Scope (in and out), items and versions under test, approach per level (unit,
integration, system, acceptance, performance, security), environments and test data,
entry criteria (build deployed, data ready) and exit criteria (all critical cases
passed, no open critical or high defects, agreed coverage), risks and mitigations,
schedule, roles, tools, deliverables.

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

Cover the normal path, invalid input, boundaries (empty, maximum, units, special
characters, large files), permissions, and recovery after errors. A tester other than
the author must be able to run it without asking.

### Check traceability

```bash
uv run scripts/traceability_check.py test-cases.csv --requirements traceability.csv --matrix matrix.csv
```

Exit 1 lists requirements with no test case, test cases with no or an unknown requirement,
and duplicate IDs. `matrix.csv` gives each requirement its test cases, results and status
(not covered, not run, failing, passed) for the summary report.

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

## 5. Test summary report

* Scope and build tested; deviations from the plan.
* Metrics: cases planned, run, passed, failed, blocked; defects by severity and status;
  requirement coverage from `matrix.csv`.
* Open risks and known issues with workarounds.
* Recommendation: release, release with conditions, or do not release, with reasons.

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
  with the reason.
