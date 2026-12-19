---
name: license-management
description: "Manages design software licences as software asset management - inventory of products and contracts, entitlement vs usage, usage reports from vendor portals and licence server logs, named-user assignment, reclaiming idle seats, renewal calendar, compliance and audits, and cost optimisation for Autodesk, Bentley, Graphisoft, Trimble, McNeel, Adobe and similar vendors. Use when the user plans renewals, finds unused seats, prepares for a vendor audit, assigns licences to staff or compares licence models. Not for fixing a licence error on one machine (it-support), code-signing pipelines (devops-ci-cd) or installing software (software-deployment)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+ (standard library only)."
---

# Licence management for design software

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Vendor programmes, licence models and reporting tools change often: **check the vendor's current terms** before acting on any detail below.

## 1. Inventory

One register (spreadsheet or SAM tool), one row per contract line. Copy
[assets/licence-register.csv](assets/licence-register.csv):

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

Compare monthly: **assigned vs entitled**, **used vs assigned**, **installed but unlicensed**, and **denials** (demand above supply). Vendor reports count different things (a launch, active time, a device per interval, a day of use): compare like with like, and keep your own monthly exports, because portals keep history for a limited time.

Run the monthly check with [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/license-management/scripts/licence_usage_report.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/license-management/scripts/licence_usage_report.py):

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/license-management/scripts/licence_usage_report.py licence-register.csv
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/license-management/scripts/licence_usage_report.py licence-register.csv --usage seat-usage.csv --idle-days 45 --format json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/infrastructure/skills/license-management/scripts/licence_usage_report.py licence-register.csv --usage seat-usage.csv --date-format mdy
```

From the register alone it flags lines with more seats assigned than entitled, renewal
reminders due in the next 30 days (`--within`), and auto-renewing lines whose notice
deadline (`term_end` minus `notice_period_days`) falls in that window or has passed, lines
whose `term_end` is already past, and cells it cannot read (`a few`, `Jan 2027`). With
`--usage` (the latest row per user and product counts; columns `user`, `product` and `last_used` or
`last_access`, such as an Autodesk seat usage export), it lists users idle for more than
`--idle-days`. Exit `1` when anything needs action. Vendor exports change their column
names: map them with `--usage-columns user=Email,product=Product,last_used="Last access"`.
Dates may be ISO, `1 Dec 2026` or slash/dot dates. `--date-format auto` (the default)
infers DD/MM from unambiguous dates such as `31/12/2026` and MM/DD from `12/31/2026`. When
every slash date in the file is ambiguous (`12/01/2026`) it does not guess: each is reported
as `unreadable-date`, not `idle`, until you pass `--date-format dmy` or `mdy`. Never reclaim
a seat on an `unreadable-date` line. Mixed DD/MM and MM/DD dates are an input error.

## 3. Named-user assignment

* Assign through directory groups (SSO / SCIM where the vendor supports it), not by hand.
* Assignment request needs manager approval and a project or role reason.
* Joiners, movers and leavers follow the one IT access checklist in `help-desk`; seats are
  reclaimed on the leaver's last day.

## 4. Reclaim idle seats

1. Report users with no use for a set period (e.g. 30-60 days).
2. Notify them and their manager with a date.
3. Unassign and return to a pool; reassign from the pool before buying.

For network licences, set sensible borrow and timeout options so idle sessions return seats, within the vendor's rules.

## 5. Renewal calendar

* List every end date; set reminders at 120, 90, 60 and 30 days (columns in the register).
* Include code-signing certificates: since 2026-03-01 public code-signing certificates
  last at most 460 days, so they renew every year (`devops-ci-cd`).
* At 90 days: usage review, headcount forecast, product mix changes, quotes from the reseller.
* Note auto-renewal clauses, notice periods and true-up dates.

## 6. Vendor specifics (check against the current terms)

Last verified: 2026-12-17 unless marked.

| Vendor | What to know | Check |
|---|---|---|
| Autodesk | Named user only for new sales; multi-user subscriptions were retired in February 2023 (`it-support` §3). Premium plan adds per-user usage history, SSO options and a reporting API; Standard shows less, so keep monthly exports if an audit may ask for history. The combined seat-and-token "Usage" export is being retired during 2026: use the separate Seat usage and Token usage exports (https://www.autodesk.com/support/account/admin/usage/seat-usage). Exports are deleted after 14 days | Which plan each contract is on; schedule monthly exports |
| Autodesk | Flex tokens are consumed per product per day of use | Token usage report; move daily users to a subscription |
| Bentley | Usage-based: every launch is logged through the Subscription Entitlement Service (SES; SELECTserver still serves older versions, https://www.bentley.com/en/support/subscription-entitlement-service/). Peak use above the entitled quantity is invoiced after the period as Term Licenses (formerly "Quarterly Term Licenses"); the SELECT agreement (section 4.1, modified 2026-04-01) counts unique devices per site, per product and per time interval; Bentley sets the interval and may vary it by product, so ask for it in writing before forecasting peaks. Last verified: 2026-12-19 (https://www.bentley.com/legal/select-program-agreement/). Enterprise agreements and prices: unverified, check yours | Monthly usage report in the Bentley admin portal; usage alerts and access control so only assigned users can launch; review before each quarter end |
| Graphisoft | Licence keys (hardware or cloud) move between machines through the vendor's licence manager tool | Release before replacing a machine; keep key serials in the register |
| McNeel (Rhino) | Perpetual licence; one computer at a time through Cloud Zoo or a Zoo server | Licence ownership by the firm's account, not personal accounts; remove leavers from the team |
| Adobe | Named users; licences on personal Adobe IDs leave with the person | Use business accounts under the firm's admin console |

Virtual machines, VDI and home use: named-user licences usually allow sign-in on several
devices but use on one at a time; multi-session hosts and VDI pools have their own rules
per vendor. Check the terms before deploying to VDI (`workstation-standards`).

## 7. Compliance and audits

* Keep proof of entitlement (orders, invoices, contract PDFs) in one place.
* Run your own check twice a year: installs and users vs entitlements; remove excess installs.
* If a vendor or auditor asks for an audit: involve management and legal, agree scope and timing in writing, provide data through agreed channels, and keep copies. Never send raw installer, usage or directory data before the scope is agreed; reconcile it with your own register first.
* Watch common gaps: old versions still installed, shared accounts, use outside the licensed territory, virtualisation or home use outside the terms, students' or trial licences used for commercial work.

## 8. Cost optimisation

| Lever | Check |
|---|---|
| Right edition | Collections or suites vs single products, by real use |
| Right quantity | Peak use plus a small buffer, not headcount |
| Right model | Named vs network vs token/flex consumption, where offered |
| Timing | Align end dates (co-terming), multi-year vs annual |
| Alternatives | Viewers and free readers for review-only users |

Never share accounts, modify licence files or use unofficial tools to extend usage; buy or reassign instead.

## Pitfalls

* **Headcount as quantity.** Buy for peak concurrent or named use plus a small buffer;
  reclaim idle seats before buying more (section 4).
* **Installed but unlicensed.** Old versions and trial installs left on machines are
  what audits find; remove them in the twice-yearly check.
* **Missed notice periods.** Auto-renewal clauses lock in the old quantity; start the
  usage review at 90 days, before the notice date (section 5).

## Limits

* Licence terms are contract-specific: the skill gives the method, not the answer for
  your contract. Read the agreement before acting on any vendor row above.
* Vendor usage reports differ in what they count and how long they keep it; an idle user
  in one report may be active in another product.
* `licence_usage_report.py` reads CSV exports; it does not log in to vendor portals, and
  column names of vendor exports change without notice. Set
  `--date-format` in scheduled jobs and check the first report against a known user's last
  access.
