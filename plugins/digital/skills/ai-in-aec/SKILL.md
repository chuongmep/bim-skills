---
name: ai-in-aec
description: "Maps and assesses AI use cases across the AEC lifecycle - design generation, code and rule checking, document and specification drafting, takeoff from drawings, clash triage, site progress from images, facility management - with the firm's scoring method for AI use cases (value, data readiness, risk, accuracy needed, human review), example products per use case, client confidentiality rules, the regulations that govern sending project data to AI services (EU AI Act, national AI and personal data laws), how to measure results against a baseline, and how to separate real capability from hype. Use when the user asks where AI fits in design or construction, shortlists or ranks AI use cases, reviews an AI vendor claim, or sets rules for using AI on project data. Not for building LLM agents on model data (llm-bim-agents), the data classification table and AI tool security (ai-security), writing the pilot business case (innovation-proposal) or AI image rendering (ai-render)."
license: MIT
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

Visualisation is covered in `ai-render`. Example products and open-source tools per use
case, with typical maturity: [references/landscape-2026.md](references/landscape-2026.md)
(verify before quoting).

## 2. Assess a use case

This is the firm's one scoring table for AI use cases; `tech-radar-aec` adds the general
technology criteria (maturity, vendor, lock-in) and `innovation-proposal` uses these
scores in its options table. Score each 1-5 and write one line of evidence per score.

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

* Which data classes may go into which AI tools: the firm table in `ai-security`
  section 2. Do not define another set of classes here.
* AEC-specific checks before any project data goes into an AI service: the client
  contract, NDA and appointment (some forbid third-party processing or require a named
  hosting region); security-sensitive assets (critical infrastructure, defence, prisons,
  data centres), whose layouts are Restricted even in a "safe" tool.
* Personal data in site images, occupancy and staff records: minimise, blur or
  aggregate, inform people, set retention.

## Regulation (check the current text)

* EU AI Act (Regulation (EU) 2024/1689): AI literacy duty for staff using AI (Art. 4)
  since 2025-02-02; transparency duties (Art. 50: tell people they deal with an AI,
  label deepfakes and AI-generated text published to inform the public) since
  2026-08-02. The 2026 Digital Omnibus moved only the machine-readable marking duty of
  Art. 50(2): 2026-12-02 for generative systems placed on the market before
  2026-08-02; systems placed on the market later must mark from 2026-08-02 (adopted:
  EP vote 2026-06-16, Council 2026-06-29; Last verified: 2026-12,
  https://www.europarl.europa.eu/news/en/press-room/20260611IPR45207/).
* National AI and personal-data laws (risk-based duties, personal data in prompts and
  uploads, transfers abroad) apply where the firm, its staff or the data subjects are:
  check them per jurisdiction.
* Governance frameworks clients ask about (OWASP LLM and Agentic Top 10, ISO/IEC 42001,
  NIST AI RMF): mapped in `ai-security` and `it-governance`.
* These laws decide whether project or personal data may go to an AI service and what
  must be disclosed; record the check in the AI tool register (`ai-security`).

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

## Pitfalls

* **Time saved without review time.** A tool that is fast but whose output must be
  re-checked in full saves nothing; measure on the same sample with review included
  (section 4).
* **Vendor sample data.** A demo on the vendor's data says nothing about your drawings
  and models; insist on your own data and ask what the tool does when it is unsure.
* **"Enterprise tool" is not "allowed".** The client contract, NDA or appointment can
  forbid third-party processing or fix a hosting region, and security-sensitive assets
  stay Restricted in any tool (section 3).
* **Liability without a check.** Structural sizing or code compliance sign-off with no
  practical review is a poor candidate whatever the accuracy claim.
* **AI Act dates from memory.** The Digital Omnibus moved only the Art. 50(2) marking
  date; the other Art. 50 duties still apply from 2026-08-02. Quote the current text.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
