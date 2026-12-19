---
name: marketing-plan
description: "Builds a practical marketing plan for any organisation, B2B or B2C - audience and positioning, a KPI tree with baselines, channel choice, content pillars and calendar, budget, and measurement with UTM tags, GA4 channels, key events and CRM source fields, plus a review cadence. Use when the user plans marketing for a year, quarter, launch or campaign, chooses channels, sets marketing KPIs or budgets, builds UTM links or campaign tracking, asks why traffic shows as Unassigned in GA4, or reviews what is working. Not for writing the content itself (content-marketing), making videos (video-production), the overall digital transformation strategy (digital-strategy) or the plan document layout (document-writer)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Marketing plan

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

One page of decisions beats twenty of theory. Write it with `document-writer`, present
with `presentation-deck`.

## 1. Audience and positioning

| Item | Content |
|---|---|
| Segments | Who buys (sector, size, region, role); rank by value and reachability |
| Buying group | Decision maker, influencers, users, gatekeepers (B2B: several people, long cycle) |
| Problems | In their words, from sales calls, support and interviews, not from the team's guesses |
| Positioning | For [segment] who [need], we are the [category] that [benefit], unlike [alternative] because [proof] |
| Proof | Case studies with measured results, certifications, client logos (with permission) |

AEC/BIM firms: segments are often clients, contractors and partner consultants; proof is
project case studies and model flythroughs.

## 2. Goals, KPI tree and baselines

Build the tree top-down: business goal → marketing goal → KPI → data source → owner →
baseline → target → date. Copy [assets/kpi-tree.csv](assets/kpi-tree.csv).

* **Baseline** = the last 3-6 months of the same KPI, from the same source, in a
  seasonally comparable period. A target without a baseline is a wish.
* Pick 3-5 KPIs that change decisions; report the rest only when asked.
* Email: **opens are not an engagement KPI**. Apple Mail Privacy Protection pre-fetches
  images (since 2021) and security scanners open mail too, so open rates are inflated. Use
  clicks, replies and conversions.
* GA4 calls conversions **key events** (Google Ads keeps "conversions" for the actions it
  bids on). Last verified: 2026-12-17 (support.google.com/analytics/answer/13965727).

## 3. Channels

Decision rule (a working rule, not a benchmark): choose at most 2 primary channels per
segment where the team can publish every week for 6 months; everything else is test
budget, about 20% at most, with a stop date and a KPI. Website is always in: every
campaign lands there. B2B: LinkedIn (company and staff profiles), events with planned
follow-up, partners. Paid: small tests first, stop what does not convert.

## 4. Content pillars, campaigns and calendar

* 3-5 **pillars** (themes the audience cares about and you have proof for).
* **Campaign** = one goal, one audience, one offer, set dates, several channels, one KPI.
* **Calendar**: copy [assets/content-calendar.csv](assets/content-calendar.csv). Rule:
  `utm_campaign` = the `campaign` column, so one campaign is one row in GA4; always-on
  content uses the pillar slug (for example `always-on-newsletter`). Build the workbook
  with `spreadsheet-builder`; repurposing: `content-marketing`.

## 5. Budget

Lines: people and agencies, production, media, events, tools, reserve (holdback moved
into what works). Base amounts on quotes and past spend, never on benchmark percentages.

## 6. Measurement

**UTM naming decides the GA4 channel.** Copy [assets/utm-naming.csv](assets/utm-naming.csv)
as the team's naming sheet. GA4 default channel rules for tagged links (support.google.com/analytics/answer/9756891):

| GA4 channel | `utm_source` / `utm_medium` |
|---|---|
| Paid Social | social site source and paid medium matching `^(.*cp.*\|ppc\|retargeting\|paid.*)$` (`cpc`, `paid_social`) |
| Organic Social | social site source, or medium `social`, `social-network`, `social-media`, `sm` |
| Paid Search | search engine source and paid medium |
| Email | source or medium is `email`, `e-mail` or `e_mail` |
| Referral | medium `referral`, `app` or `link` |
| Display | medium `display`, `banner`, `expandable`, `interstitial` or `cpm` |
| Unassigned | anything else, such as medium `post` from an unknown source |

Last verified: 2026-12-19. For Email the help page writes "=", not "contains", so do not rely
on values such as `email-blast` (not tested in a live property). GA4 also has an
AI Assistant channel (medium `ai-assistant`, or referrals from listed assistants; AI
Overviews are not included).

* Build links with [https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/marketing-plan/scripts/utm_build.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/marketing-plan/scripts/utm_build.py): lower-cases values,
  keeps query strings and fragments, predicts the GA4 channel (including sources on
  multi-part suffixes such as `google.co.uk` and `www.google.com.au`), flags "Unassigned"
  and own-domain sources (full-host comparison, so `example.org` is not your
  `example.com` and `partner.co.uk` is not your `example.co.uk`; exit 1 on errors):

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/marketing-plan/scripts/utm_build.py links.csv --own-domain example.com --output tagged.csv
  ```
* **Never tag internal links** (site to site): a UTM click starts a new session and
  overwrites the real source.
* CRM: pass UTM values into hidden form fields and store them in "original source" and
  "original campaign" fields that never change, so wins trace back to campaigns.
* B2B attribution: with cycles of months, last-click UTM data under-credits events, PR
  and word of mouth. Add a required free-text "How did you hear about us?" field and
  compare it with UTM source every quarter.
* Consent banners: GA4 under-counts visitors who decline cookies. Report trends, not
  absolute totals, and show the consent rate next to the numbers.
* Dashboard: KPIs vs target and baseline, trend, top content, cost per lead.

## 7. Review cadence

Weekly: calendar and quick fixes. Monthly: KPIs vs target, budget burn. Quarterly:
channel mix, pillars, move budget. Yearly: positioning, segments, new plan. Record
decisions and owners with `meeting-notes`.

## Limits

* No market sizing, competitor spend or benchmark cost per lead: those need the user's
  data or a paid source. Do not invent them.
* UTM + GA4 attribution is directional, not causal. For causal answers run holdout or
  geo tests.
* `utm_build.py` predicts the channel with short source lists and common public-suffix
  rules; GA4's own source categories, unusual domains and any custom channel groups can
  classify differently. Pass each own domain with `--own-domain` (subdomains count as
  yours; other domains that share a name do not).
* The plan cannot fix capacity: if no one owns a channel weekly, drop the channel.

## Pitfalls

* **Traffic in "Unassigned".** Medium values like `post`, `linkedin` or `newsletter`
  match no rule; use the naming sheet.
* **`LinkedIn` and `linkedin` as two sources.** UTM values are case-sensitive; lower case only.
* **Campaign wins credited to "Direct".** Links in PDFs and apps lose the referrer; tag them.
* **Lead source overwritten** by the last visit; keep a first-touch field that never changes.
