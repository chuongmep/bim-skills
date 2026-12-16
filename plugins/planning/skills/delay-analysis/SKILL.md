---
name: delay-analysis
description: Supports preparing time-related claims and extension of time submissions - contract notice and EOT requirements, delay events and contemporaneous records, delay analysis methods (as-planned vs as-built, impacted as-planned, time impact analysis, windows or contemporaneous period analysis, collapsed as-built) and when each fits, concurrency, float ownership, the SCL Delay and Disruption Protocol and AACE RP 29R-03 as references, the documentation and evidence an analysis needs, a delay event register template and notes for Vietnam projects (FIDIC on ODA projects, the construction contract decree). Use when the user records delay events, prepares a notice or EOT submission, chooses or runs a delay analysis method on schedule updates, or reviews a delay claim. Not legal advice and not a substitute for a delay expert; not for routine updates (schedule-updating).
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
* Note the **notice periods** and form (to whom, how, by when). A missed time bar can
  lose entitlement regardless of the analysis.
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
| Delay event register | One line per event; copy [templates/delay-event-register.csv](templates/delay-event-register.csv) |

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

## References

* SCL Delay and Disruption Protocol, 2nd edition (Society of Construction Law, February 2017).
* AACE International RP 29R-03, Forensic Schedule Analysis (revision of April 2011):
  method implementation protocols MIP 3.1-3.9.
* AACE International RP 52R-06, Time Impact Analysis - as applied in construction (prospective TIA).
* Check for a newer edition before citing. Use them as guidance on method and terminology;
  the contract prevails.

## Vietnam projects

* **Contract form:** ODA and other foreign-funded projects often use FIDIC (commonly the
  1999 or 2017 Red and Yellow Books, amended by particular conditions); domestic public
  projects use the Ministry of Construction contract forms. Read the particular conditions
  for notice periods and the programme clause.
* **Law:** contract adjustment, including time, follows the construction contract decree.
  Decree 37/2015/NĐ-CP (amended by Decree 50/2021/NĐ-CP) is reported to be replaced from
  1 Jul 2026 by Decree 210/2026/NĐ-CP under the Construction Law 2025 (unverified: confirm
  the number and the clauses on time adjustment on vbpl.vn or thuvienphapluat.vn). Contracts
  signed before that date usually stay under the decree in force when signed; check the
  transition clause.
* Vietnamese law governs contracts on public projects, and FIDIC time bars may be read
  differently by Vietnamese courts or arbitration (VIAC): ask local counsel.

## Output

A submission states: event and dates, contract clauses relied on, notices given, method
and why, schedule used (data date, version), fragnets or windows, result (days of
delay to completion and to key dates), concurrency and float discussion, records
attached, assumptions and limitations. Schedule checks before analysis:
`schedule-quality-check`; update history: `schedule-updating`; write-up:
`document-writer`.
