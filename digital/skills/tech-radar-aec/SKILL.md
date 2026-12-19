---
name: tech-radar-aec
description: "Runs a technology radar for an AEC firm - sources of candidates, rings (adopt, trial, assess, hold), exactly four quadrants (tools, platforms, techniques, standards), technology criteria scored 1-5 with gate rules (maturity, fit, security, cost, skills, lock-in), entry format with evidence and dates, a quarterly review cadence, and a script that checks the register and exports it to build-your-own-radar CSV or zalando tech-radar JSON. Use when the user sets up, updates or reviews a firm technology radar, decides which ring a tool or method belongs in, publishes the radar, or turns news and vendor pitches into evidence-based entries. Not for AI use case scoring (ai-in-aec) or the pilot business case (innovation-proposal); daily news digests are outside this repository."
license: MIT
compatibility: "The export script needs uv and Python 3.10+ (standard library only)."
---

# Technology radar for AEC

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Structure

| Ring | Meaning | Evidence needed |
|---|---|---|
| Adopt | Firm default; use on projects | Pilot report, a named standard page and training |
| Trial | Use on selected projects with support | Positive assessment, owner, pilot plan |
| Assess | Worth studying; no project use yet | Credible source, relevant use case |
| Hold | Do not start new use; phase out or wait | Problems found, replaced, or not mature |

| Quadrant | Examples of entries |
|---|---|
| Tools | Authoring, coordination, takeoff, reality capture apps |
| Platforms | CDE, twin platforms, cloud data, automation platforms |
| Techniques | Computational design, model-based QA, AI-assisted drafting, low-code flows |
| Standards | IFC versions, IDS, BCF, ISO 19650 parts, classification systems |

Use **exactly four quadrants and at most four rings**: both renderers below enforce it
(build-your-own-radar stops with "less than 4 quadrant names" or "More than 4 rings";
zalando indexes quadrants and rings 0-3). Rename quadrants to suit the firm; do not add
a fifth. Last verified: 2026-12-17 against the two repositories' source and README.

Standards entries are ringed by support in the firm's own stack (for example IFC 4.3
export from the authoring tools you use), not by the standard's publication date.

## 2. Sources

Project teams' requests and lessons learned, client requirements, standards bodies
(buildingSMART, ISO, national BIM bodies), vendor roadmaps, user groups and conferences,
research papers, peer firms. Vendor material is a lead, not evidence.

## 3. Register (one row per entry)

Start from [assets/radar-register.csv](assets/radar-register.csv): `name, quadrant, ring,
previous_ring, ring_date, owner, next_review, pilot_report, evidence, description` and the
six criteria scores (1-5; another value is an issue). "TBD" or "none" counts as empty.
The value side is the "problem it addresses" in `description`,
linked to a use case or strategy goal.

## 4. Criteria and gate rules

Score 1-5 with one line of evidence each. This is the firm's one set of general
technology criteria; for AI tools also score the use case with `ai-in-aec` section 2.

| Criterion (column) | 1 | 3 | 5 |
|---|---|---|---|
| Maturity and vendor viability (`maturity`) | Beta, one maintainer or unfunded start-up | Released, some customers in AEC | Several years in production, many AEC customers, clear owner |
| Fit with stack and standards (`fit`) | Closed format, no API | API or partial IFC/BCF support | Open formats in and out, documented API, works with current tools |
| Security and data location (`security`) | Unknown hosting, trains on customer data | Known region, contract terms checked | Meets `ai-security` rules for the data classes it will hold |
| Cost (`cost`) | Price unknown or rises steeply with use | Known, fits a pilot budget | Known, fits the run budget at firm scale |
| Skills needed (`skills`) | Specialists only | Trainable in days | Existing staff use it with a short guide |
| Lock-in and exit (`lock_in`) | Data cannot be exported | Export with loss (no history, markups) | Full export to open formats |

Gate rules (defaults; adjust and record):

* `security` 1 blocks Trial and Adopt.
* `lock_in` 1 needs a written exit plan (`exit_plan`) before Trial.
* Trial needs a named owner and a pilot plan (`innovation-proposal`); Adopt needs a pilot
  report or project evidence link and a named standard page. The register check enforces
  the owner (`trial-no-owner`) and the report/evidence link (`adopt-no-report`); record the
  pilot plan and standard page in the entry or its linked documents.
* An Assess entry older than 12 months with no owner is removed, not kept "just in case".
  The script flags any entry ringed more than 12 months ago with no future review
  (`stale-entry`); the panel decides whether to remove it.

## 5. Cadence

* Quarterly review: owners present changes; the panel (digital lead, IT, two or three
  discipline leads) sets rings. Every entry is reviewed at least once a year or moved
  to Hold or removed.
* Intake form open all year; new items wait in a backlog until the next review.
* Keep a change log: entry, old ring, new ring, date, reason. In the register,
  `previous_ring` drives the movement markers: once a move is published, set it to the
  current ring so the next edition shows "No Change".

## 6. Check and publish

Run the export from the skill folder each quarter; it checks the gate rules, overdue
reviews and stale entries, derives `isNew`/`status` (BYOR) or `moved` (zalando), and
refuses to write a file that would not render. An entry without `previous_ring` is "New"
only when `ring_date` is in the current quarter or empty (`--period-start` for another
period). Trial and Adopt entries without a `security` or `lock_in` score are named as not
checked:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/tech-radar-aec/scripts/radar_export.py register.csv                       # summary and issues
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/tech-radar-aec/scripts/radar_export.py register.csv --format byor --output radar.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/tech-radar-aec/scripts/radar_export.py register.csv --format zalando --output entries.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/tech-radar-aec/scripts/radar_export.py register.csv --format issues       # issues@1 for tracking
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/digital/skills/tech-radar-aec/scripts/radar_export.py register.csv --hosted              # names for radar.thoughtworks.com
```

Exit 0 = no issues, 1 = issues found (or the radar cannot render), 2 = bad input or an
output path that cannot be written. [assets/radar.csv](assets/radar.csv) is the BYOR
output of the sample register for 2026-Q4.

Renderers:

* [thoughtworks/build-your-own-radar](https://github.com/thoughtworks/build-your-own-radar)
  (AGPL-3.0): CSV, JSON or Google Sheet with `name,ring,quadrant,isNew,description` and
  optional `status` (`New`, `Moved In`, `Moved Out`, `No Change`). The hosted app at
  radar.thoughtworks.com only accepts its own names (quadrants Techniques, Platforms,
  Tools, Languages & Frameworks; rings Adopt, Trial, Assess, Caution, with Hold read as
  Caution). A "Standards" quadrant needs a self-hosted copy with the `QUADRANTS`
  environment variable set. Uploading a CSV to the hosted app sends it to a third
  party: keep internal entries off it.
* [zalando/tech-radar](https://github.com/zalando/tech-radar) (MIT): a static page; paste
  the exported `quadrants`, `rings` and `entries` into its `radar_visualization({...})`
  call. `moved`: -1 out, 0 none, 1 in, 2 new.

Publish one chart plus the entry table on the intranet, a short quarterly note (what
moved and why, what is new, what to stop), each Adopt entry linked to its standard and
training, each Hold entry to its replacement. Use `presentation-deck` for the briefing
and `document-writer` for the note; strategic fit comes from `digital-strategy`.

## Limits

* A radar records a decision; it does not prove value. The proof is the pilot report.
* Scores are judgement with evidence, not measurement; two panels can differ by a point.
* Thresholds above (12 months, gate scores) are defaults, not industry figures.
* The script checks structure and dates only; it cannot judge whether evidence is good.
* Renderers: four quadrants, at most four rings, one ring per entry; no per-office radars
  without separate files.

## Pitfalls

* **Vendor material as evidence.** A pitch or press release is a lead; a ring needs a
  pilot, project use or test results with dates.
* **A fifth quadrant or ring.** The chart will not render; merge or rename instead.
* **Hosted BYOR with firm names.** "Standards" and custom rings fail on
  radar.thoughtworks.com; self-host or run with `--hosted` first.
* **Sample entries kept.** Replace every row of the sample register with the firm's own.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
