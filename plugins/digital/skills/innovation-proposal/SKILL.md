---
name: innovation-proposal
description: Writes a proposal or business case for a new technology or pilot in an AEC firm - problem statement, options including doing nothing, pilot scope and success criteria, costs and benefits with stated assumptions, risks, timeline, and the decision asked for - plus a pilot report template for the go, adjust or stop decision. Use when the user needs to justify a new tool, workflow or AI pilot, asks for a business case or pilot plan, or reports pilot results to management. Not for firm-wide strategy (digital-strategy), picking AI use cases (ai-in-aec) or investment or financial advice.
---

# Innovation proposal and pilot report

## Proposal structure

| Section | Content | Tip |
|---|---|---|
| 1. Decision asked for | What, how much, by when, from whom | Put it first, in one paragraph |
| 2. Problem | Current process, who is affected, measured cost of the problem | Use data from projects, not anecdotes |
| 3. Options | Do nothing, improve current process, 1-3 technology options | Compare in one table |
| 4. Recommended pilot | Scope, team, project(s), duration, what is out of scope | Small, real project data, clear end date |
| 5. Success criteria | Metrics with baseline and target, how measured | Decide thresholds before the pilot |
| 6. Costs and benefits | One-off and running costs; benefits with assumptions | Show a range, not one number |
| 7. Risks | Data, security, contract, adoption, vendor; mitigation | Include exit plan |
| 8. Timeline | Milestones, review points | Pilot report date fixed |
| 9. After the pilot | What scaling would need and cost | Order of magnitude only |

## Options table

| Criterion | Do nothing | Option A | Option B |
|---|---|---|---|
| Solves the problem | | | |
| Cost (one-off / per year) | | | |
| Effort to adopt | | | |
| Fit with current tools and standards | | | |
| Risk | | | |

## Costs and benefits

* Costs: licences (check current pricing), integration, data preparation, staff time
  for the pilot team, training, support, exit cost.
* Benefits: hours saved × rate, errors and rework avoided, faster delivery, quality,
  bid differentiation. Mark non-financial benefits as such.
* Write each assumption with its source (timesheet sample, project record, vendor
  claim to be verified). Show low/expected/high cases. Do not present the result as
  investment advice; it is input to the people who decide.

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

## Producing the files

Write the document with `document-writer` and the decision deck with
`presentation-deck` (documents plugin). Update the entry in `tech-radar-aec` with the
outcome and date.
