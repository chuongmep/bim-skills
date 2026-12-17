---
name: content-marketing
description: "Writes marketing content that is clear, credible and reusable - case studies (challenge, approach, result with numbers and client approval), blog posts and articles, social posts (hook, one idea, call to action), newsletters with the 2024+ bulk-sender rules (SPF, DKIM, DMARC, one-click unsubscribe, spam rate), website copy, SEO basics (search intent, titles, headings, meta descriptions, internal links) and AI search answers, repurposing one piece across channels, and approvals for claims, client names and image rights. Use when the user drafts or edits a case study, article, post, newsletter or web page, optimises content for search, or plans how to reuse content. Not for the overall plan (marketing-plan), videos (video-production), general emails (email-writer), reports (document-writer) or slides (presentation-deck)."
license: MIT
---

# Content marketing

Every piece: one audience, one message, one call to action, proof for every claim.
Plan topics with `marketing-plan`; use `email-writer`, `document-writer` and
`presentation-deck` for format rules.

## 1. Case study

| Section | Content |
|---|---|
| Headline | Result plus client type: "How [client] cut [X] by [N]%" |
| Snapshot | Client, sector, location, scope, date, services, 2-3 key numbers |
| Challenge | The client's problem and why it mattered, in their terms |
| Approach | What was done, by whom, tools and methods; specific, not generic |
| Result | Measured outcomes with numbers and timeframe; before and after |
| Quote | Short, approved quote from a named client person |
| Call to action | Related service, contact, similar projects |

Numbers must come from the client or project records. Get written approval for the text,
the client name, logo, quotes and images before publishing. AEC/BIM example: a project
case study with model views or a flythrough from `render-engines`.

## 2. Blog post or article

1. Pick one question the audience searches for or asks in sales calls.
2. Headline that promises the answer; intro states the problem and what the reader gets.
3. Body in short sections with descriptive headings; examples, numbers, visuals (`diagrams`).
4. Conclusion with the key takeaway and one call to action.
Write for skimming: short paragraphs, lists, bold key terms sparingly. Credit sources.

## 3. Social posts

* **Hook** in the first line (shown before "see more"): a result, a question, a surprise.
* **One idea** per post; plain language; line breaks for readability.
* **Call to action**: read, comment, register, visit; one only. Tagged link (UTM, `marketing-plan`).
* Visual: image, carousel, short video (`video-production`); alt text on images.
* Tag people and companies only with their consent; few, relevant hashtags.
* Length and image sizes differ by platform and change often: **check current platform limits**.

## 4. Newsletter

Consistent schedule and template; one lead story plus 2-4 short items; clear subject line
and preview text; one main call to action. Consent, sender identity and unsubscribe link
are required. Email wording rules live in `email-writer`.

Technical checklist (Gmail and Yahoo rules since 2024, Microsoft Outlook.com, Hotmail and
Live since 2025-05-05, for senders of about 5,000+ messages a day; worth meeting at any
volume). Microsoft junks failing mail and then rejects it with `550 5.7.515` (Last
verified: 2026-12,
https://techcommunity.microsoft.com/blog/microsoftdefenderforoffice365blog/strengthening-email-ecosystem/4399730):

* [ ] SPF and DKIM on the sending domain, aligned with the From domain; DMARC record (at
  least `p=none`).
* [ ] One-click unsubscribe headers (`List-Unsubscribe` and `List-Unsubscribe-Post`,
  RFC 8058) on marketing mail, honoured within 2 days.
* [ ] Spam complaint rate in Google Postmaster Tools kept below 0.3% (aim for under 0.1%).
* [ ] Local anti-spam law: some countries require prior consent and an advertising
  label in the subject line; check where the recipients are.

## 5. Website copy

| Page | Must answer |
|---|---|
| Home | Who you help, with what, why you; next step |
| Service | Problem, offer, process, proof, call to action |
| About | Who, track record, people, values with evidence |
| Landing page | One offer, one form, no navigation distractions |

Benefits before features; the reader's words, not internal jargon. UI and layout belong in
`ui-ux-design` and `web-ui-components`.

## 6. SEO basics

| Item | Rule |
|---|---|
| Search intent | Match what the searcher wants (learn, compare, buy, find) |
| Title tag | Main topic early, unique per page, concise |
| Headings | One H1; H2/H3 in logical order, descriptive |
| Meta description | Summary plus reason to click; unique per page |
| Body | Answer the question fully; natural wording, no keyword stuffing |
| Internal links | Link related pages with descriptive anchor text |
| Images | Descriptive file names, alt text, compressed size |
| URL | Short, readable, lower case, hyphens |
| AI search (AI Overviews, AI Mode, chat assistants) | No special markup: Google says generative AI search needs no extra schema.org markup and ignores llms.txt. Do not add `FAQPage` for Google (the FAQ rich result is no longer shown since 2026-05). Keep `Article`/`Organization` structured data for normal rich results; answer the question in the first paragraph, with named author, date and cited sources so the page can be quoted |

## 7. Repurposing

One substantial piece (case study, report, webinar) → article → 3-5 social posts →
newsletter item → short video or carousel → slides (`presentation-deck`) → sales email.
Adapt the hook and length per channel; keep facts identical.

## 8. Approvals and claims

* No unverified claims: no "best", "first", "leading" or numbers without evidence on file.
* Written permission for client names, logos, quotes, project images and staff photos.
* Image and font rights: own work, licensed stock (check licence terms) or permission;
  credit photographers when required. Edit images with `photoshop` or `illustrator`.
* AI-generated text or images (`ai-render`): fact-check, check rights, disclose where required.
* Review chain: author → subject expert → client (if named) → approver; keep the record.

## Pitfalls

* **Numbers without a source.** Case study figures come from client or project records;
  "best", "first" and "leading" need evidence on file.
* **Names, logos and images without permission.** Get written approval for each before
  publishing (section 8).
* **Bulk mail without authentication.** Missing aligned SPF, DKIM, a DMARC record or
  one-click unsubscribe gets mail junked, then rejected (`550 5.7.515` at Microsoft).
* **Spam rate.** Above 0.3% in Google Postmaster Tools, delivery drops; aim under 0.1%.
* **Platform limits from memory.** Post lengths and image sizes change often; check the
  current limits.
