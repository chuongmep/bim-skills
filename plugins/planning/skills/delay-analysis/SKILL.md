---
name: delay-analysis
description: "Supports preparing time-related claims and extension of time submissions - contract notice and EOT requirements, delay events and contemporaneous records, delay analysis methods (as-planned vs as-built, impacted as-planned, time impact analysis, windows or contemporaneous period analysis, collapsed as-built) and when each fits, concurrency, float ownership, the SCL Delay and Disruption Protocol and AACE RP 29R-03 as references, the documentation and evidence an analysis needs and a delay event register template. Use when the user records delay events, prepares a notice or EOT submission, chooses or runs a delay analysis method on schedule updates, or reviews a delay claim. Not legal advice and not a substitute for a delay expert; not for routine updates (schedule-updating)."
license: MIT
---

# Delay analysis

**Scope:** delay analysis for claims is expert and legal work. This skill helps prepare
records, notices and a transparent analysis; entitlement, concurrency and quantum are
decided under the contract and the law of the project, by the parties, their advisers
and, if disputed, a tribunal. Say so in every output.

## Contract first

* Read the contract's clauses on notices, extension of time, programme submission,
  employer's risk events, concurrent delay and float. Check your contract's clauses;
  standard forms (for example the FIDIC families, NEC, JCT, AIA) differ by edition and
  are often amended.
* Note the **notice periods** and form (to whom, how, by when).
* Note what the contract says about the programme the analysis must use (accepted
  programme, updates) and any required method.

## Records

| Record | Why |
|---|---|
| Baseline and every schedule update (native files, XER or XML, PDF) | The analysis is built on them; keep them unchanged |
| Site diaries, daily reports, labour and plant returns | Actual dates and resources |
| Instructions, RFIs and responses, drawing issue registers | When information was late or changed |
| Correspondence, notices, meeting minutes | When events were raised and by whom |
| Photos (dated), weather records, inspection and test records | Independent evidence of status |
| Delay event register | One line per event; copy [assets/delay-event-register.csv](assets/delay-event-register.csv) |

Start the register on day one; records made at the time weigh far more than ones built later.

## Methods

| Method | How | Fits when | AACE MIP |
|---|---|---|---|
| As-planned vs as-built | Compare planned and actual dates; explain the critical differences | Simple projects, poor schedule quality; weak on cause | 3.1, 3.2 |
| Impacted as-planned | Add delay fragments to the baseline, reschedule | Early, prospective estimate; ignores actual progress | 3.6 |
| Time impact analysis (TIA) | Insert a fragnet for the event into the update just before it, reschedule, compare completion | Prospective EOT during the project (AACE RP 52R-06); retrospective TIA | 3.7 |
| Windows / contemporaneous period analysis | Split the project into periods between updates; find critical path and delay per window | Retrospective, reliable updates exist | 3.3, 3.4 (3.5 with recreated updates) |
| Collapsed as-built (but-for) | Remove delay events from an as-built schedule to see when work would have finished | Retrospective, good as-built records, poor updates | 3.8 (single step), 3.9 (multiple steps) |

MIP numbers follow AACE RP 29R-03; check the mapping against the RP itself before citing it.

Choose by contract requirements, the records available, the time of analysis
(prospective or retrospective) and proportionality. State the method and why.

## Key issues

* **Critical path:** only delay to the critical path (or the path that becomes
  critical) affects completion; show the path in each window.
* **Concurrency:** two or more delays, with different parties at risk, affecting
  completion in the same period. Treatment depends on the contract and jurisdiction;
  present the facts per window and let the contract decide.
* **Float ownership:** check whether the contract says who owns float; if silent,
  practice differs. Show float consumed by each event.
* **Mitigation and acceleration:** record what was done and its cost.

## Pitfalls

* A missed notice time bar can lose entitlement whatever the analysis shows; diarise each
  notice period from the date the event became known.
* Correcting logic in the contemporaneous updates: analyse a copy, list every correction
  with its reason, and keep the originals unchanged as evidence.
* Impacted as-planned used retrospectively ignores actual progress; once reliable updates
  or as-built records exist, use windows, TIA or collapsed as-built.
* Counting delay to activities with float as delay to completion: only delay to the
  critical path (or the path it makes critical) moves completion.
* Stating concurrency or float ownership as a conclusion: give the facts per window and
  leave the finding to the contract and the parties.

## References

* SCL Delay and Disruption Protocol, 2nd edition (Society of Construction Law, February 2017).
* AACE International RP 29R-03, Forensic Schedule Analysis (revision of April 2011):
  method implementation protocols MIP 3.1-3.9.
* AACE International RP 52R-06, Time Impact Analysis - as applied in construction (prospective TIA).
* Check for a newer edition before citing. Use them as guidance on method and terminology;
  the contract prevails.

## Governing law and contract form

Public and donor-funded projects may impose their own contract forms (often FIDIC with
particular conditions) and governing law, and courts or arbitral tribunals may read time
bars differently from the contract text. Read the particular conditions for notice periods
and the programme clause, and ask local counsel.

## Output

A submission states: event and dates, contract clauses relied on, notices given, method
and why, schedule used (data date, version), fragnets or windows, result (days of
delay to completion and to key dates), concurrency and float discussion, records
attached, assumptions and limitations. Schedule checks before analysis:
`schedule-quality-check`; update history: `schedule-updating`; write-up:
`document-writer`.
