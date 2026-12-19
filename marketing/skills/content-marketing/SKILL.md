---
name: content-marketing
description: "Writes and checks marketing content that is credible and reusable - case studies with measured results and client approval, articles, social posts, newsletters that reach the inbox (SPF, DKIM, DMARC, one-click unsubscribe, spam rate), website copy, on-page SEO and visibility in AI search, repurposing, and an approval log for claims, names and images. Use when the user drafts or edits a case study, article, post, newsletter or web page, asks why a newsletter goes to spam, optimises a page for search, or plans how to reuse content. Not for the overall plan, KPIs or UTM tags (marketing-plan), videos (video-production), general emails (email-writer), reports (document-writer) or slides (presentation-deck)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run. email_auth_check.py needs DNS access."
---

# Content marketing

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Every piece: one audience, one message, one call to action, proof for every claim.
Topics, KPIs and UTM tags come from `marketing-plan`; format rules from `email-writer`,
`document-writer` and `presentation-deck`.

## 1. Case study

| Section | Content |
|---|---|
| Headline | Result plus client type: "How [client] cut [X] by [N]%" |
| Snapshot | Client (or anonymised profile), sector, scope, date, services, 2-3 key numbers |
| Challenge | The client's problem and why it mattered, in their terms |
| Approach | What was done, by whom, tools and methods; specific, not generic |
| Result | Measured outcomes with baseline, method and timeframe |
| Quote | Short quote in the client's real words, approved by the named person |
| Call to action | Related service, contact, similar projects |

* **Every % needs a baseline and a method**: "30% fewer clashes than the previous phase,
  same model scope, counted in Navisworks". A number without both is a claim, not a result.
* Numbers come from client or project records, never estimates dressed as results.
* Client will not be named: anonymise fully (sector, size band, region), and remove
  identifying images, project names and unusual numbers. A recognisable photo makes an
  "anonymous" case study identifiable.
* Testimonials: the client's own words, edited only for length with their approval;
  disclose any discount, fee or relationship behind an endorsement.
* AEC/BIM: model views or a flythrough from `render-engines`.

## 2. Articles and AI-assisted text

1. One question the audience searches for or asks in sales calls; the headline promises
   the answer and the first paragraph gives it.
2. Add what only you have: project data, photos, named author with credentials, lessons.
3. Google's spam policies treat many pages made mainly to rank, by AI or not, as scaled
   content abuse. Publish AI-assisted drafts only after an expert edit that adds
   first-hand evidence; never publish unreviewed batches.

## 3. Social posts

* Hook in the first line (shown before "see more"); one idea; one call to action with a
  tagged link (UTM: `marketing-plan`); alt text on images.
* Tag people and companies only with their consent.
* Post lengths, image sizes and algorithms change: read the platform's current help page.

## 4. Newsletter deliverability

Gmail and Yahoo rules since 2024, Microsoft (Outlook.com, Hotmail, Live) since 2025-05-05,
for senders of about 5,000+ messages a day; worth meeting at any volume. Google ramped up
enforcement from November 2025: failing mail gets temporary and then permanent rejections;
Microsoft junks it, then rejects with `550 5.7.515`.
Last verified: 2026-12-17 (support.google.com/a/answer/14229414;
techcommunity.microsoft.com/blog/microsoftdefenderforoffice365blog/strengthening-email-ecosystem/4399730).

* [ ] SPF and DKIM pass and align with the From domain; DMARC record with a policy.
  DMARC is now RFC 9989 (May 2026, replaces RFC 7489): receivers look at
  `_dmarc.<From domain>`, then walk up the DNS tree. For a subdomain that inherits a record,
  `sp=` (or `np=` if the subdomain does not exist in DNS) is the policy that applies, and
  `p=` only without them. Do not add `pct=` to new records: it was removed; `t=y` marks a
  test. Last verified: 2026-12-19 (rfc-editor.org/rfc/rfc9989). A policy
  of `none` meets the minimum, but Google gives bulk senders with `p=none` no delivery
  support or mitigation: move to `quarantine` once reports are clean.
* [ ] One-click unsubscribe (`List-Unsubscribe` and `List-Unsubscribe-Post`, RFC 8058)
  on marketing mail, honoured within 48 hours.
* [ ] Spam rate in Google Postmaster Tools under 0.1%; at 0.3% or more you lose
  mitigation until it stays below 0.3% for 7 consecutive days.
* [ ] Recipients' local anti-spam law: consent rules and subject-line labels vary.

Verify before the first send:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/content-marketing/scripts/email_auth_check.py example.com --selector s1   # SPF, DKIM, DMARC; --format json for issues@1
```

[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/content-marketing/scripts/email_auth_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/content-marketing/scripts/email_auth_check.py) reads DNS only: also send a
test to a Gmail inbox and check "Show original" shows SPF, DKIM and DMARC `PASS`.

## 5. Website copy and on-page SEO

* Each page answers: who it is for, the problem, the offer, the proof, the next step.
  Layout and UI: `ui-ux-design`, `web-ui-components`.
* Search intent first: match what the searcher wants (learn, compare, buy, find).
* Unique title (main topic early) and meta description per page, one H1, descriptive
  internal links, alt text, canonical URL.
* **AI search** (AI Overviews, AI Mode, chat assistants): Google says generative AI search
  needs no special schema.org markup and ignores llms.txt. Do not add `FAQPage` for
  Google: the FAQ rich result is no longer shown (since 2026-05). Keep `Article` and
  `Organization` structured data for normal rich results; be quotable (direct answer,
  named author, date, sources).
  Last verified: 2026-12-17 (developers.google.com/search/docs/appearance/ai-features).

Check saved pages or the site build before publishing:

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/content-marketing/scripts/page_seo_check.py dist/          # title, description, H1, alt, canonical, lang, noindex, JSON-LD
```

[https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/content-marketing/scripts/page_seo_check.py](https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/marketing/skills/content-marketing/scripts/page_seo_check.py) checks local HTML only (no
JavaScript rendering, no live fetch, no `X-Robots-Tag` header, no speed).

## 6. Repurposing

One substantial piece (case study, report, webinar) → article → 3-5 social posts →
newsletter item → short video or carousel → slides → sales email. Adapt hook and length
per channel; keep facts and numbers identical to the approved source.

## 7. Approvals and claims

* "Best", "first", "leading", "only" and every number need evidence on file.
* Written permission for client names, logos, quotes, project images and staff photos;
  image and font licences kept (edit images with `photoshop` or `illustrator`).
* AI-generated text or images (`ai-render`): fact-check, check rights, disclose where required.
* Review chain: author → subject expert → client (if named) → approver. Record each
  approval in [assets/approval-log.csv](assets/approval-log.csv) (item, approver, date,
  scope such as web, social or print, expiry, evidence link); copy it per campaign.

## Limits

* No markup or wording guarantees inclusion or citation in AI Overviews, AI Mode or chat
  assistants; AI visibility follows from ranking and being quotable.
* Platform limits and algorithms are not stored here; read the current help pages.
* This is not legal clearance: comparative claims, "best/first/only" and endorsements go
  to whoever owns legal review.
* The scripts check DNS records and page structure; they cannot measure inbox placement,
  sender reputation, rankings or whether the content is good.

## Pitfalls

* **Newsletter to spam after a platform switch.** The new platform's DKIM selector is not
  published: run `email_auth_check.py` with its selector.
* **SPF permerror.** More than 10 DNS lookups after adding another sender, or an include
  whose domain no longer has an SPF record: remove unused includes.
* **Case study pulled after publishing.** Approval covered the text but not the photo or
  logo: log each item separately.
* **Thin AI pages lose traffic.** Edit for first-hand evidence before publishing.
