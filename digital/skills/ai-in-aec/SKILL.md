---
name: ai-in-aec
description: "Maps and assesses AI use cases across the AEC lifecycle with the firm's scoring method (value, data readiness, accuracy needed, risk, human review, fit) and decision rules, a ranking script, example products per use case, client confidentiality checks, EU AI Act dates after the 2026 Digital Omnibus (worker-monitoring cameras, emotion recognition, transparency), how to measure accuracy against a baseline, and how to separate real capability from hype. Use when the user asks where AI fits in design or construction, shortlists or ranks AI use cases, reviews an AI vendor claim, asks about the AI Act for site cameras or AI tools, or sets rules for using AI on project data. Not for building LLM agents on model data (llm-bim-agents), the data classification table and AI tool security (ai-security), writing the pilot business case (innovation-proposal) or AI image rendering (ai-render)."
license: MIT
compatibility: "The ranking script needs uv and Python 3.10+ (standard library only)."
---

# AI in AEC

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Use case map

| Stage | Use case | Typical input | Output | Review needed |
|---|---|---|---|---|
| Brief / concept | Option generation, massing, layout studies | Site, brief, rules | Options to compare | Designer selects; see `computational-design` |
| Design | Rule and code checking assistance | Model, rule set | Flagged items with reference | Qualified person confirms each flag |
| Design / tender | Drafting specs, reports, RFIs, minutes | Templates, past documents, model data | Draft text | Author edits and signs |
| Estimating | Takeoff from PDFs and drawings | Drawing sets | Quantities with locations | Spot-check against manual takeoff |
| Coordination | Clash grouping and prioritising | Clash reports | Grouped issues | Coordinator approves; see `clash-triage` |
| Construction | Progress from photos, scans, video | Site imagery, schedule | Percent complete per zone | Site team verifies; see `progress-tracking` |
| Construction | Safety observation from images | Camera feeds | Zone-level alerts | Safety lead; AI Act and privacy rules (section 4) |
| Operations | Work order triage, fault detection, document search | CMMS, BMS, O&M manuals | Suggested actions | FM team; see `digital-twin-architecture` |

Visualisation is covered in `ai-render`. Example products per use case, with the date
each was last checked: [references/landscape-2026.md](references/landscape-2026.md)
(read it before naming a product; re-check before quoting it to a client).

## 2. Assess and rank use cases

This is the firm's one scoring table for AI use cases; `tech-radar-aec` adds the general
technology criteria and `innovation-proposal` uses these scores in its options table.
Score each 1-5 with one line of evidence per score.

| Criterion | Question | 5 means |
|---|---|---|
| Value | Which hours, errors or delays does it remove, and who benefits? | Large, measured saving |
| Data readiness | Is the input available, digital, consistent and legally usable? | Ready today |
| Accuracy needed | What error rate is acceptable, and what happens when it is wrong? | Near-perfect needed (hard) |
| Risk | Safety, liability, contractual or reputational impact of a bad output | Serious harm (bad) |
| Human review | Can a competent person check the output faster than doing the work? | Quick, complete check |
| Fit | Does it sit in an existing workflow and tool, or need a new one? | Existing tool and step |

Decision rules (defaults): **reject** when Risk ≥ 4 and Human review ≤ 2; **pilot** when
Value ≥ 4, Data readiness ≥ 3 and Human review ≥ 3; otherwise **assess**. Rank by
Value × Data readiness. Output one row per use case with the six scores, the evidence
lines and the decision, as in [assets/usecase-scores.csv](assets/usecase-scores.csv):

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/ai-in-aec/scripts/usecase_score.py assets/usecase-scores.csv            # ranked table
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/ai-in-aec/scripts/usecase_score.py usecases.csv --format csv --output ranked.csv
```

Exit 1 when a score has no evidence line ("TBD" and "none" count as missing), 2 on a score
outside 1-5 or an output path that cannot be written.

Good first candidates: drafting, search, triage (errors caught cheaply). Poor ones:
outputs that carry professional liability with no practical check (structural sizing,
code compliance sign-off). AI output carries no professional responsibility: the signing
engineer or architect stays liable, and some professional indemnity policies require
disclosure of AI use, so ask the insurer.

## 3. Data, confidentiality and vendor terms

* Which data classes may go into which AI tools: the firm table in `ai-security`
  section 2. Do not define another set of classes here.
* Client contract, NDA and appointment can forbid third-party processing or fix a
  hosting region; security-sensitive assets (critical infrastructure, defence, prisons,
  data centres) stay Restricted in any tool.
* Vendor terms (training on your data, retention, sub-processors, region): checklist in
  `ai-security` section 3. Business plans usually exclude training on your data;
  consumer and free plans often do not, so read the plan you will actually buy.
* Rights in the output: check who owns it and whether the vendor indemnifies against
  third-party claims; in several jurisdictions purely AI-generated output is not
  protected by copyright.
* Personal data in site images, occupancy and staff records: minimise, blur or
  aggregate, inform people, set retention.

## 4. Regulation (check the current text)

EU AI Act dates as amended by the 2026 Digital Omnibus, with sources, the one date on
which sources disagree, and AEC cases: [references/eu-ai-act-dates.md](references/eu-ai-act-dates.md)
(read it before stating any AI Act date or duty). The short version (Last verified:
2026-12-17):

* Emotion recognition of staff at work is prohibited (since 2025-02-02).
* Art. 50 transparency since 2026-08-02; machine-readable marking for generative systems
  already on the market before then by 2026-12-02.
* High-risk duties moved to 2027-12-02 (Annex III, which includes cameras that monitor or
  score individual workers) and 2028-08-02 (Annex I products).
* Art. 4 AI literacy was recast as a duty to take measures, without a guaranteed level;
  training content is in `training-program`.

National AI and personal-data laws apply where the firm, its staff or the data subjects
are: check them per jurisdiction. Governance frameworks clients ask about (OWASP LLM and
Agentic Top 10, ISO/IEC 42001, NIST AI RMF) are mapped in `ai-security` and
`it-governance`. Record each check in the AI tool register (`ai-security`).

## 5. Measure results

1. Baseline first: time, error rate or cost of the current method on a sample.
2. Sample at least 30 items per drawing or document type (a default), stratified by
   input quality (vector vs scanned PDF, discipline, sheet scale).
3. Run the AI method on the same sample, review time included.
4. Report net saving, precision and recall separately (a takeoff that misses 10% of
   items is worse than one that flags 10% extra for review), rework caused and user
   feedback. Record tool version and date.
5. Decide: adopt, adjust and re-test, or stop. Track the same metric after rollout.

Vision models read small text on raster PDFs poorly and lose scale on unscaled or
mixed-scale sheets: takeoff from scans needs a calibrated scale and manual spot checks.

## 6. Avoiding hype

* Demo on your own data, not the vendor's sample; ask what the tool does when unsure.
* Distinguish assistance (human decides) from automation (no human in the loop); most
  AEC uses today should be assistance.
* Discount claims without a stated baseline, sample size and date.
* Total cost: licences, integration, data preparation, review time, training.

Record promising tools in the firm radar (`tech-radar-aec`) and take a shortlisted use
case to a pilot with `innovation-proposal`.

## Limits

* Not legal advice: the skill cannot decide the firm's AI Act role (provider or
  deployer) or whether an exception applies; that needs the facts and a lawyer.
* The landscape table is a dated starting list, not an evaluation of any product.
* Scores and thresholds (30 items, decision cut-offs) are firm defaults, not
  industry benchmarks.
* Accuracy of a specific product can only come from a test on your data.

## Pitfalls

* **Time saved without review time.** Measure on the same sample with review included.
* **"Enterprise tool" is not "allowed".** The contract or appointment can still forbid
  it (section 3).
* **Worker scoring as "safety".** Cameras that score named workers move into high-risk
  territory; keep alerts zone-level and anonymised.
* **AI Act dates from memory or one law-firm note.** Use the reference file and the
  Official Journal text.

## Resources

Libraries, datasets and agent skill collections: [references/resources.md](references/resources.md).
