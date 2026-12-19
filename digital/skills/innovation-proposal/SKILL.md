---
name: innovation-proposal
description: "Writes a proposal or business case for a new technology or pilot in an AEC firm - problem statement, options including doing nothing, pilot scope and success criteria, costs and benefits with stated assumptions (loaded rate, hours that are really redeployed), a calculator for low, expected and high cases with payback, NPV and sensitivity, pilot contract and vendor checks, risks, timeline, and the decision asked for - plus a pilot report template for the go, adjust or stop decision. Use when the user needs to justify a new tool, workflow or AI pilot, asks for a business case or pilot plan, or reports pilot results to management. Not for firm-wide strategy (digital-strategy), picking AI use cases (ai-in-aec) or investment or financial advice."
license: MIT
compatibility: "The calculator needs uv and Python 3.10+ (standard library only)."
---

# Innovation proposal and pilot report

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## Proposal structure

| Section | Content | Tip |
|---|---|---|
| 1. Decision asked for | What, how much, by when, from whom | First, one paragraph: "Approve a 12-week pilot of X on project Y, cost Z, decision on rollout at the pilot report on [date]" |
| 2. Problem | Current process, who is affected, measured cost of the problem | Use data from projects, not anecdotes |
| 3. Options | Do nothing, improve current process, 1-3 technology options | Compare in one table |
| 4. Recommended pilot | Scope, team, project(s), duration, what is out of scope | Small, real project data, clear end date |
| 5. Success criteria | Metrics with baseline and target, how measured | Decide thresholds before the pilot |
| 6. Costs and benefits | One-off and running costs; benefits with assumptions | Show a range, not one number |
| 7. Risks | Data, security, contract, adoption, vendor; mitigation | Include exit plan |
| 8. Timeline | Milestones, review points | Pilot report date fixed |
| 9. After the pilot | What scaling would need and cost | Order of magnitude only |

Length: two pages plus appendices; the board reads section 1 and the cost table.

## Options table

Score rows 1-5 with the general criteria in `tech-radar-aec` (for AI pilots, the use case
scores from `ai-in-aec` section 2); add cost and effort here.

| Criterion | Do nothing | Option A | Option B |
|---|---|---|---|
| Solves the problem | | | |
| Cost (one-off / per year) | | | |
| Effort to adopt | | | |
| Fit with current tools and standards | | | |
| Risk | | | |

## Costs and benefits

* Costs: licences (check current pricing), integration, data preparation, staff time
  for the pilot team, training, support, parallel running of the old tool, exit cost.
* Benefits: hours saved × rate, errors and rework avoided, faster delivery, quality,
  bid differentiation. Mark non-financial benefits as such.
* Hours saved are money only when they are redeployed to billable work, avoid a hire or
  overtime, or shorten the programme. Otherwise report them as capacity, not cash.
* Use the loaded cost rate (salary plus overhead) or the billing rate, and say which.
* Write each assumption with its source (timesheet sample, project record, vendor
  claim to be verified). Show low/expected/high cases.
* For anything that runs longer than a year, show discounted payback and NPV at the
  firm's hurdle rate. A payback longer than the tool's likely life (often about 3 years
  for software, a default) is a no.

Worked example (AI takeoff pilot; all figures are assumptions to replace with your own):

| Line | Low | Expected | High |
|---|---|---|---|
| Takeoff hours per week (2 estimators × 10 h) | 20 | 20 | 20 |
| Time cut on suitable drawings | 30% | 40% | 50% |
| Share of jobs where it applies | 40% | 60% | 80% |
| Gross hours saved per week | 2.4 | 4.8 | 8.0 |
| Review time added per week | −2.0 | −2.0 | −2.0 |
| Net hours per year (46 weeks) | 18 | 129 | 276 |
| Value at 50 per hour | 920 | 6,440 | 13,800 |
| Licences per year | −6,000 | −6,000 | −6,000 |
| Net per year | −5,080 | 440 | 7,800 |
| Payback of 4,000 one-off (setup, training) | Never | About 9 years | About 6 months |
| NPV over 3 years at 8% | −17,092 | −2,866 | 16,101 |

Read it as: the case depends on the share of jobs where the tool applies, so the pilot
must measure that, not only the time cut. Compute it rather than by hand, from the
example input [assets/business-case.json](assets/business-case.json) (copy and edit):

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/innovation-proposal/scripts/business_case.py assets/business-case.json            # table and sensitivity
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/innovation-proposal/scripts/business_case.py case.json --format json
```

The sensitivity table swings each driver from low to high and ranks them by NPV
impact: the top one or two are what the pilot must measure. Exit 1 when the expected
case has a negative NPV or a simple payback longer than `life_years`; part years count pro
rata. An unknown key is an error (put remarks under `notes`). A warning appears when
`redeploy_share` is missing.

## Pilot contract and vendor checks

Before project data goes in:

* Free-trial and pilot terms often let the vendor use your data or feedback. Agree in
  writing: no training on firm data, deletion at the end with confirmation, the export
  format for results, and the price after the pilot.
* Vendor due diligence: security certification (ISO/IEC 27001 certificate or a SOC 2
  report), hosting region, sub-processors, exit and export (`ai-security` section 3).

## Success criteria examples

* Time per task reduced by a stated percentage on a stated sample, review included.
* Error rate no worse than the current method.
* At least N of M pilot users would keep using it.
* No breach of client data rules (see `ai-in-aec`).

## Pilot report template

1. **Summary and recommendation:** adopt, adjust and extend, or stop.
2. **What was tested:** scope, project, team, dates, tool version.
3. **Results vs criteria:** table of metric, baseline, target, actual, met or not.
4. **What we learned:** what worked, what did not, surprises, user feedback.
5. **Costs actual vs planned.**
6. **Scaling plan or exit:** rollout steps, training, standards to update, budget; or
   how the pilot is closed and data returned or deleted.
7. **Appendix:** data, method, raw feedback.

A stopped pilot with clear learning is a valid result; report it the same way.

Write the document with `document-writer`, the deck with `presentation-deck`, and update
the `tech-radar-aec` entry with the outcome and date.

## Limits

* The skill cannot forecast adoption; benefit figures are assumptions until the pilot
  measures them.
* Not financial or investment advice: the output is input for the people who decide.
* The calculator models time savings only; quality, risk and bid benefits stay
  qualitative unless you price them yourself.
* Default figures (46 weeks, 8% rate, 3-year life) are placeholders, not benchmarks.

## Pitfalls

* **Thresholds set after the results.** Fix success criteria, baseline and target in the
  proposal, before the pilot starts.
* **Saved hours counted as cash.** Without redeployment they are capacity.
* **Missing cost lines.** Review time, data preparation, parallel running, support and
  exit cost are the lines most often left out.
* **No "do nothing" option.** Without it the board cannot see what the pilot is compared
  with.
