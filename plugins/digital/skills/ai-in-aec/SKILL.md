---
name: ai-in-aec
description: Maps and assesses AI use cases across the AEC lifecycle - design generation, code and rule checking, document and specification drafting, takeoff from drawings, clash triage, site progress from images, facility management - with a scoring method (value, data readiness, risk, accuracy needed, human review), data privacy and client confidentiality rules, how to measure results against a baseline, and how to separate real capability from hype. Use when the user asks where AI fits in design or construction, shortlists or ranks AI use cases, reviews an AI vendor claim, or sets rules for using AI on project data. Not for building LLM agents on model data (llm-bim-agents), writing the pilot business case (innovation-proposal) or AI image rendering (ai-render).
---

# AI in AEC

## 1. Use case map

| Stage | Use case | Typical input | Output | Review needed |
|---|---|---|---|---|
| Brief / concept | Option generation, massing, layout studies | Site, brief, rules | Options to compare | Designer selects; see `computational-design` |
| Design | Rule and code checking assistance | Model, rule set | Flagged items with reference | Qualified person confirms each flag |
| Design / tender | Drafting specs, reports, RFIs, minutes | Templates, past documents, model data | Draft text | Author edits and signs |
| Estimating | Takeoff from PDFs and drawings | Drawing sets | Quantities with locations | Spot-check against manual takeoff |
| Coordination | Clash grouping and prioritising | Clash reports | Grouped issues | Coordinator approves; see `clash-triage` |
| Construction | Progress from photos, scans, video | Site imagery, schedule | Percent complete per zone | Site team verifies; see `progress-tracking` |
| Construction | Safety observation from images | Camera feeds | Alerts | Safety lead; privacy rules apply |
| Operations | Work order triage, fault detection, document search | CMMS, BMS, O&M manuals | Suggested actions | FM team; see `digital-twin-architecture` |

Visualisation is covered in `ai-render`.

## 2. Assess a use case

Score each 1-5 and write one line of evidence per score.

| Criterion | Question |
|---|---|
| Value | Which hours, errors or delays does it remove, and who benefits? |
| Data readiness | Is the input available, digital, consistent and legally usable? |
| Accuracy needed | What error rate is acceptable, and what happens when it is wrong? |
| Risk | Safety, liability, contractual or reputational impact of a bad output |
| Human review | Can a competent person check the output faster than doing the work? |
| Fit | Does it sit in an existing workflow and tool, or need a new one? |

Good first candidates: high value, data ready, errors caught cheaply in review
(drafting, search, triage). Poor ones: outputs that carry professional liability with
no practical check (structural sizing, code compliance sign-off).

## 3. Data privacy and confidentiality

* Check the client contract, NDA and appointment for restrictions on third-party
  processing before any project data goes into an AI service.
* Prefer enterprise tiers with no training on customer data, a known hosting region
  and a data processing agreement; check the current terms, they change.
* Classify data: public, internal, client-confidential, personal, security-sensitive
  (for example critical infrastructure layouts). Set which tools each class may use.
* Personal data (site images, occupancy, staff records) falls under privacy law:
  minimise, blur or aggregate, inform people, set retention.
* Tool inventory, vendor review and agent permissions are IT controls: see `ai-security`
  in the infrastructure plugin.

## 4. Measure results

1. Baseline first: time, error rate or cost of the current method on a sample.
2. Run the AI method on the same sample, including review time.
3. Report net saving, accuracy (precision and recall where it fits), rework caused,
   and user feedback. Record the tool version and date.
4. Decide: adopt, adjust and re-test, or stop. Track the same metric after rollout.

## 5. Avoiding hype

* Ask vendors for a demo on your own data, not their sample.
* Ask what happens on failure: does it say "unsure", or produce a confident wrong answer?
* Distinguish assistance (human decides) from automation (no human in the loop); most
  AEC uses today should be assistance.
* Discount claims without a stated baseline, sample size and date.
* Watch total cost: licences, integration, data preparation, review time, training.

Record promising tools in the firm radar (`tech-radar-aec`) and take a shortlisted use
case to a pilot with `innovation-proposal`.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
