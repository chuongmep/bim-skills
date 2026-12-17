---
name: marketing-plan
description: "Builds a practical marketing plan for any organisation, B2B or B2C - audience and positioning, goals and KPIs, channel mix (website, LinkedIn and other social, email, events, PR, partners), content pillars, campaign plan and calendar, budget split, measurement of reach, engagement, leads and conversion with UTM tags, and a review cadence. Use when the user plans marketing for a year, quarter, launch or campaign, chooses channels, sets marketing KPIs or budgets, or reviews what is working. Not for writing the content itself (content-marketing), making videos (video-production) or the plan document layout (document-writer)."
license: MIT
---

# Marketing plan

One page of decisions beats twenty of theory. Write it with `document-writer`, present with `presentation-deck`.

## 1. Audience and positioning

| Item | Content |
|---|---|
| Segments | Who buys (sector, size, region, role); rank by value and reachability |
| Buying group | Decision maker, influencers, users, gatekeepers (B2B: several people, long cycle) |
| Problems | What they are trying to fix, in their words (from sales calls, support, interviews) |
| Positioning | For [segment] who [need], we are the [category] that [key benefit], unlike [alternative] because [proof] |
| Proof points | Case studies, results with numbers, awards, certifications, client logos (with permission) |
| Messages | One core message, three supporting messages, each with proof |

AEC/BIM firms: segments are often clients, contractors and partner consultants; proof is
project case studies and model flythroughs.

## 2. Goals and KPIs

Link each marketing goal to a business goal; make it measurable and dated.

| Funnel stage | Example KPIs |
|---|---|
| Awareness | Reach, impressions, website visitors, share of voice, followers |
| Engagement | Engagement rate, time on page, video completion, email open and click rate |
| Leads | Enquiries, downloads, event sign-ups, marketing-qualified leads |
| Conversion | Sales-qualified leads, proposals, wins, win rate, cost per lead, pipeline value |
| Retention | Repeat clients, referrals, newsletter retention |

Set a baseline before targets. Pick 3-5 KPIs that drive decisions; report the rest only if asked.

## 3. Channel mix

| Channel | Best for | Notes |
|---|---|---|
| Website | Credibility, conversion, search | Every campaign lands here; clear calls to action |
| LinkedIn | B2B reach, thought leadership, hiring | Company page plus staff and leadership profiles |
| Other social | Visual work, younger audiences, community | Choose where the audience actually is |
| Email / newsletter | Nurturing, retention | Owned audience; consent and unsubscribe required |
| Events, webinars | Relationships, demos, leads | Plan follow-up before the event |
| PR, media | Authority, awards | News hooks: wins, launches, research, milestones |
| Partners | Borrowed reach, joint offers | Co-marketing with clear roles and approvals |
| Paid | Fast reach, testing | Small tests first; stop what does not convert |

Few channels done well beat many done thinly; match channel to funnel stage and capacity.

## 4. Content pillars and campaigns

* 3-5 **pillars** (themes the audience cares about, where you have proof), each with formats.
* **Campaign** = one goal, one audience, one offer, set dates, several channels, one KPI.
* **Calendar**: copy [assets/content-calendar.csv](assets/content-calendar.csv)
  (date, channel, pillar, campaign, format, owner, status, link, utm_campaign); build
  the workbook with `spreadsheet-builder`. Mix campaign peaks with always-on content.
* Plan reuse: one big piece per month repurposed across channels (see `content-marketing`).

## 5. Budget

| Line | Content |
|---|---|
| People and agencies | Internal time, freelancers, agencies |
| Production | Photo, video, design, writing, translation |
| Media | Paid social, search, sponsorships |
| Events | Fees, stands, travel, materials |
| Tools | Website, email platform, CRM, analytics, scheduling |
| Reserve | Holdback to move into what works |

Base amounts on quotes and past spend; do not assume benchmark percentages.

## 6. Measurement

* Tag every campaign link with **UTM** parameters: `utm_source` (linkedin), `utm_medium`
  (social, email, paid), `utm_campaign` (q3-launch), optional `utm_content`. Keep a
  naming sheet; lower case, no spaces.
* Data sources: GA4 for website sessions and conversions by UTM (Traffic acquisition by
  session source / medium / campaign); LinkedIn Campaign Manager and page analytics,
  and the other platforms' exports, for paid and organic reach; the email platform for
  opens and clicks.
* Track leads into the CRM with source: pass UTM values into hidden form fields and
  store them in an "original source" and "original campaign" field that never changes,
  so wins can be traced to campaigns.
* Dashboard: KPIs vs target, trend, top content, cost per lead (BI tool or sheet).

## 7. Review cadence

| When | What |
|---|---|
| Weekly | Calendar, publishing, quick fixes |
| Monthly | KPIs vs target, top and bottom content, budget burn |
| Quarterly | Channel mix, pillars, campaign results; move budget |
| Yearly | Positioning, segments, goals; new plan |

Record decisions and owners with `meeting-notes`.

## Pitfalls

* **Targets before baselines.** Measure where you are before setting the number.
* **Benchmark budget percentages.** Base amounts on quotes and past spend.
* **Inconsistent UTM values.** `LinkedIn` and `linkedin` are two sources in GA4; keep a
  naming sheet, lower case, no spaces.
* **Overwritten lead source.** Store the first UTM values in an "original source" field
  that never changes, or wins cannot be traced to campaigns.
* **Too many channels.** A few channels done well beat many done thinly; match them to
  the team's capacity.
