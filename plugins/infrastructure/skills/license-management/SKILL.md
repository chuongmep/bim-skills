---
name: license-management
description: Manages design software licences as software asset management - inventory of products and contracts, entitlement vs usage, usage reports from vendor portals and licence server logs, named-user assignment, reclaiming idle seats, renewal calendar, compliance and audits, and cost optimisation for Autodesk, Bentley, Graphisoft, Trimble, McNeel, Adobe and similar vendors. Use when the user plans renewals, finds unused seats, prepares for a vendor audit, assigns licences to staff or compares licence models. Not for fixing a licence error on one machine (it-support).
---

# Licence management for design software

Vendor programmes, licence models and reporting tools change often: **check the vendor's current terms** before acting on any detail below.

## 1. Inventory

One register (spreadsheet or SAM tool), one row per contract line:

| Field | Example content |
|---|---|
| Vendor, product, edition | Product and tier as on the contract |
| Licence model | Named user, network/concurrent, node-locked, perpetual + maintenance, enterprise agreement |
| Quantity, term, start and end | From the order or contract |
| Cost, cost centre | For chargeback |
| Reseller / account manager | Contact for renewal |
| Admin portal and admins | Who can assign |
| Terms links | Licence agreement, territory, home-use and virtualisation rules |

## 2. Entitlement vs usage

| Source | Gives |
|---|---|
| Vendor admin portals | Assignments, last-used dates, usage per product (where reported) |
| Licence server logs (FlexNet or vendor tools) | Peak concurrent use, denials, check-out duration |
| Endpoint inventory (`software-deployment`) | Installed versions per machine |
| HR / directory | Leavers, role changes |

Compare monthly: **assigned vs entitled**, **used vs assigned**, **installed but unlicensed**, and **denials** (demand above supply).

## 3. Named-user assignment

* Assign through directory groups (SSO / SCIM where the vendor supports it), not by hand.
* Assignment request needs manager approval and a project or role reason.
* Leaver process removes assignments on the last day; movers are reviewed.

## 4. Reclaim idle seats

1. Report users with no use for a set period (e.g. 30-60 days).
2. Notify them and their manager with a date.
3. Unassign and return to a pool; reassign from the pool before buying.

For network licences, set sensible borrow and timeout options so idle sessions return seats, within the vendor's rules.

## 5. Renewal calendar

* List every end date; set reminders at 120, 90, 60 and 30 days.
* At 90 days: usage review, headcount forecast, product mix changes, quotes from the reseller.
* Note auto-renewal clauses, notice periods and true-up dates.

## 6. Compliance and audits

* Keep proof of entitlement (orders, invoices, contract PDFs) in one place.
* Run your own check twice a year: installs and users vs entitlements; remove excess installs.
* If a vendor or auditor asks for an audit: involve management and legal, agree scope and timing in writing, provide data through agreed channels, and keep copies.
* Watch common gaps: old versions still installed, shared accounts, use outside the licensed territory, virtualisation or home use outside the terms, students' or trial licences used for commercial work.

## 7. Cost optimisation

| Lever | Check |
|---|---|
| Right edition | Collections or suites vs single products, by real use |
| Right quantity | Peak use plus a small buffer, not headcount |
| Right model | Named vs network vs token/flex consumption, where offered |
| Timing | Align end dates (co-terming), multi-year vs annual |
| Alternatives | Viewers and free readers for review-only users |

Never share accounts, modify licence files or use unofficial tools to extend usage; buy or reassign instead.
