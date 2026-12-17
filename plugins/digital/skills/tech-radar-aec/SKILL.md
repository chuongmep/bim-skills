---
name: tech-radar-aec
description: "Runs a technology radar for an AEC firm - sources of candidates, rings (adopt, trial, assess, hold), quadrants (tools, platforms, techniques, standards), technology evaluation criteria (maturity, vendor, openness, security, cost, lock-in), entry format with evidence and dates, a quarterly review cadence, and publishing the radar to staff with build-your-own-radar (CSV) or a JSON radar. Use when the user sets up, updates or reviews a firm technology radar, decides which ring a tool or method belongs in, or turns news and vendor pitches into evidence-based entries. Not for AI use case scoring (ai-in-aec) or the pilot business case (innovation-proposal); daily news digests are outside this repository."
license: MIT
---

# Technology radar for AEC

## Structure

| Ring | Meaning | Evidence needed |
|---|---|---|
| Adopt | Firm default; use on projects | Successful pilot, standard and training exist |
| Trial | Use on selected projects with support | Positive assessment, pilot planned or running |
| Assess | Worth studying; no project use yet | Credible source, relevant use case |
| Hold | Do not start new use; phase out or wait | Problems found, replaced, or not mature |

| Quadrant | Examples of entries |
|---|---|
| Tools | Authoring, coordination, takeoff, reality capture apps |
| Platforms | CDE, twin platforms, cloud data, automation platforms |
| Techniques | Computational design, model-based QA, AI-assisted drafting, low-code flows |
| Standards | IFC versions, IDS, BCF, ISO 19650 parts, classification systems |

Adapt quadrants to the firm, but keep four to six so the radar stays readable.

## Sources

Project teams' requests and lessons learned, client requirements, standards bodies
(buildingSMART, ISO, national BIM bodies), vendor roadmaps, user groups and conferences,
research papers, peer firms. Vendor material is a lead, not evidence.

## Entry format

| Field | Content |
|---|---|
| Name and quadrant | |
| Ring and date set | For example "Trial, 2026-Q3" |
| Previous ring | Movement history with dates |
| Problem it addresses | Linked use case or strategy goal |
| Evidence | Pilot report, project use, test results, references with dates |
| Criteria scores | See below |
| Owner | Person who tracks it |
| Next review | Date or trigger |

## Evaluation criteria

This is the firm's one set of general technology criteria. Score 1-5 with a line of
evidence each: maturity and vendor viability (releases, customers, funding or owner),
fit with current stack and standards (openBIM support, APIs, export), security and data
location, cost (check current terms), skills needed, and lock-in or exit difficulty.
The value side is the "Problem it addresses" field. For AI tools, also score the use
case with `ai-in-aec` section 2. Move to Trial only with an owner and a pilot plan
(`innovation-proposal`); move to Adopt only after the pilot report.

## Cadence

* Quarterly review: owners present changes; the panel (digital lead, IT, two or three
  discipline leads) sets rings. Every entry is reviewed at least once a year or moved
  to Hold or removed.
* Intake form open all year; new items wait in a backlog until the next review.
* Keep a change log: entry, old ring, new ring, date, reason.

## Publishing

* One radar chart plus the entry table, on the intranet. Two ready-made renderers:
  * [thoughtworks/build-your-own-radar](https://github.com/thoughtworks/build-your-own-radar)
    reads a CSV or Google Sheet with the columns `name,ring,quadrant,isNew,description`
    (rings and quadrants as text; `isNew` `TRUE`/`FALSE`; optional `status` = `New`,
    `Moved In`, `Moved Out` or `No Change` to show movement). Export the entry table to
    that CSV each quarter; start from [assets/radar.csv](assets/radar.csv) (three
    sample AEC entries).
  * [zalando/tech-radar](https://github.com/zalando/tech-radar) renders from a JSON
    list of entries (quadrant and ring as indexes, `moved` for movement); a static page
    that suits an intranet.
* Short quarterly note: what moved and why, what is new, what to stop using.
* Link each Adopt entry to the firm standard and training; link Hold entries to the
  replacement.
* Keep entries factual and dated; no ring without evidence.

Use `presentation-deck` for the quarterly briefing and `document-writer` for the note.
Strategic fit comes from `digital-strategy`.

## Pitfalls

* **Vendor material as evidence.** A pitch or press release is a lead; a ring needs a
  pilot, project use or test results with dates.
* **Rings without owners.** Trial needs an owner and a pilot plan; Adopt needs the pilot
  report. Without them the radar is a wish list.
* **Entries never reviewed.** Every entry is reviewed at least yearly or moved to Hold
  or removed; stale Adopt entries mislead projects.
* **Renderer formats differ.** build-your-own-radar wants text rings and quadrants and
  `isNew` as `TRUE`/`FALSE`; zalando/tech-radar wants indexes. Export to the one you use.
* **Too many quadrants.** More than six makes the chart unreadable.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
