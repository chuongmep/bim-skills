---
name: performance-review
description: "Runs performance management - goals and OKRs, 1-to-1s, mid-year and annual reviews, self-assessment, evidence-based feedback, rating scales and calibration given how noisy single ratings are, fair adjustments for leave, part-time and disability, performance improvement plans (PIPs), and objective criteria for promotion and pay. Lints review comments with a script. Use when the user sets objectives, prepares a 1-to-1 or review, writes or checks feedback or review comments, writes a self-assessment, calibrates ratings, or plans or runs a PIP. Not for probation of new starters (onboarding-offboarding), training design (training-program), disciplinary misconduct or policy wording (hr-policy), or software or model performance."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; standard library only."
---

# Performance review

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Not legal advice. Capability and dismissal processes must follow local law, the contract
and HR policy; some laws allow termination for poor performance only against written work
criteria published in advance: check those exist before a PIP starts.

## 1. Goals and 1-to-1s

* 3-5 goals linked to team goals, written with a measure and a date ("cut report
  turnaround from 5 to 3 days by June", not "improve reporting"); OKRs for team direction
  (stretch is normal, so do not rate people on OKR completion); one development goal.
* 1-to-1s every 1-2 weeks, employee's agenda first. Short shared notes (`meeting-notes`)
  are the review's evidence and HR records: limit access, keep per `hr-policy` retention.

## 2. Review cycle

| Step | Who | Output |
|---|---|---|
| Self-assessment | Employee | Results per goal with evidence, strengths, development wishes; template in [assets/review-form.md](assets/review-form.md) |
| Input from others | Peers, clients (optional) | Specific examples, not ratings |
| Manager draft | Manager | Rating, comments, development plan, in the same form |
| Calibration | Managers of a group | Consistent ratings across teams (section 4) |
| Conversation | Manager and employee | Discussion, agreed plan, sign-off with employee comments |

Mid-year: progress check and goal reset, usually without a rating. Self-ratings run higher
than manager ratings on average: use the self-assessment for evidence and the employee's
view, not as a rating anchor. Feedback through the year: situation, behaviour, impact,
soon after the event.

## 3. Ratings are noisy

In large multi-rater studies more than half of the variance in performance ratings
reflected the individual rater rather than the person rated (Scullen, Mount & Goff 2000,
*J. Applied Psychology* 85(6): 62% and 53% in two samples; later work debates how much of
that is bias). So:

* Base each rating on recorded evidence against the goals, not overall impression.
* Do not take high-stakes decisions (dismissal, promotion, bonus bands) on one manager's
  rating alone; use calibration, a second reviewer or several sources.
* Do not rank people on small rating differences.

Default 5-point scale: below expectations, partly meets, meets, exceeds, outstanding. Use
3 points for small teams or when ratings drive little; drop ratings entirely when the
firm has no pay or promotion use for them and the conversation matters more.

## 4. Calibration

* Before ratings are shared. The manager presents 2-3 pieces of evidence per rating;
  the group compares evidence, not reputations.
* The facilitator watches for anchoring on the first speaker, recency (last month's
  events), similarity and halo, and leniency differences between managers.
* Check outcomes by gender, age, part-time status and other groups where data is lawfully
  held; explain or correct gaps.
* No forced distribution (stack ranking) on small groups: below roughly 20-30 people a
  quota forces misratings (a practice threshold, not a standard).

## 5. Fair adjustments

* Prorate goals for parental, sick or other protected leave and for part-time hours;
  absence for a protected reason must not lower a rating.
* If a health condition or disability may explain a gap, consider reasonable adjustments
  first, and pause or adapt a PIP while a related grievance or medical review is open.

## 6. Writing review comments

Cite results, dates and examples; describe behaviour and results, never personality
("missed 3 of 5 deadlines", not "lazy"); 1-3 development areas with what good looks like;
consistent with the rating and with what was said in 1-to-1s. Then run
`uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/hr/skills/performance-review/scripts/review_comment_lint.py <reviews.csv | comments.md>` (CSV columns
`employee,rating,comment`, or one paragraph per comment; Markdown headings are ignored;
`--format json`). It flags an empty comment row, personality labels, comments with no
number or date, stock phrases, a low rating with no development point (or a top rating
with only gaps), ratings it cannot read (use 1-5 or the section 3 words) and comments far
shorter than others with the same rating. Exit 1 means findings: rewrite and run again.

## 7. Development plan

Per development area: goal, actions (on-the-job, mentoring, courses from
`training-program`), support, date, how progress is checked.

## 8. Underperformance and PIP

1. Raise it early in a 1-to-1 with examples; check causes (unclear goals, workload,
   skills, tools, health or personal issues) and offer support (section 5).
2. If no improvement, a written PIP agreed in a meeting: gaps as facts, measurable
   targets achievable in the period with the support listed, review dates, possible
   outcomes. Default length 6-12 weeks, reviews every 2 weeks; extend only once and for
   a stated reason.
3. Do not start a PIP during a disciplinary investigation into the same facts, and keep
   capability (PIP) separate from conduct (`hr-policy`).
4. Review and document each meeting; close it as passed, extended or moved to the formal
   process in `hr-policy`. A PIP is a real chance to improve, not paperwork for an exit
   already decided.

Copy [assets/pip.md](assets/pip.md) for the written plan and review record.

## 9. Promotion and pay

Use the calibrated rating and evidence of working at the next level against written
criteria; separate the development conversation from the pay conversation where
possible; document decision and reason. Where pay transparency law applies (for example
the EU Pay Transparency Directive (EU) 2023/970, Art. 6: pay, pay level and progression
criteria must be objective, gender-neutral and easily accessible to workers; member states
may exempt employers under 50 workers from the progression part), publish the criteria
and review pay outcomes by gender after each cycle. AI used to monitor or evaluate staff
performance is high-risk under the EU AI Act (Annex III point 4(b)); a person decides.

Last verified: 2026-12-17 (Directive and AI Act text from the EU Publications Office).

## Limits

* This skill structures goals, evidence and wording. Wording cannot make a biased process
  fair, and the skill cannot verify the facts a manager supplies.
* Ratings are not precise measurements (section 3); no scale fixes rater noise.
* `review_comment_lint.py` uses English word lists: it catches common faults, not subtle
  or coded bias, and a clean run does not mean the review is accurate or fair. It flags
  empty comments in a CSV but cannot read comments written in another language or infer
  whether a comment is true.
* It cannot decide a capability dismissal; PIPs and rating records have legal weight in
  some jurisdictions: check local law and the contract before the PIP.

## Pitfalls

* **Ratings shared before calibration.** Changing a rating the employee has seen damages
  trust; calibrate first.
* **Surprises in the review.** A rating at odds with the 1-to-1s means feedback was
  withheld; raise issues when they happen.
* **PIP targets nobody could hit** in the period, or support listed but never given:
  the PIP then shows an exit already decided.
* **Rating down for protected absence** or part-time hours (section 5).
* **Stack ranking a team of eight.** Quotas on small groups force wrong ratings.
