---
name: recruitment
description: "Runs hiring end to end - role definition, job ads with pay transparency, choosing selection methods by evidence of validity, structured interviews and scorecards, work samples, references and background checks, offers and rejections, adjustments, adverse-impact monitoring, hiring metrics and the legal limits on AI in hiring. Summarises and checks interview scorecards with a script. Use when the user opens a role, writes or reviews a job ad, plans or scores interviews, compares candidates, designs a work sample, prepares an offer or rejection, buys or reviews an AI hiring tool, or reviews hiring performance. Not for the new hire's first weeks (onboarding-offboarding), employment policies (hr-policy), a candidate preparing for their own interview, or recruiting research participants."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; standard library only."
---

# Recruitment

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

Not legal advice: anti-discrimination, pay transparency, background-check and data rules
differ by jurisdiction. EU rules below are examples of one system; check local law.

## 1. Define the role

Agree with the hiring manager before writing anything: why now (capacity, replacement,
new capability); 3-5 outcomes for the first 12 months; must-haves (few, testable, truly
needed on day one); nice-to-haves (learnable, never a reason to reject on their own);
grade, pay range, contract, location and remote options; stages, interviewers, the
decision maker and the **hiring bar**, written before the first interview.

## 2. Job ad

* Title people search for; responsibilities as outcomes, not a task dump; separate,
  short must-have and nice-to-have lists (long lists deter capable applicants).
* Neutral wording: no age or gender coded terms, no "native speaker" unless the work
  needs it (say the language level instead), no degree the work does not need.
* Pay, adjustments on request, how and by when to apply. Technical or AEC roles: name
  the tools and standards actually used.
* **EU Pay Transparency Directive (EU) 2023/970** (one example; several US states and
  cities have similar rules): applicants get the starting pay or its range before the
  interview (Art. 5(1)); employers must not ask about pay history (Art. 5(2)); ads and job
  titles must be gender-neutral and the process non-discriminatory (Art. 5(3)).
  Transposition deadline 2026-06-07 (Art. 34); many member states were late, so the
  national law may still be pending or differ: check it.

Last verified: 2026-12-17 (Directive text from the EU Publications Office, the EUR-Lex source).

## 3. Choose the selection methods

Prefer predictors with the best evidence. In the largest recent re-analysis (Sackett,
Zhang, Berry & Lievens 2022, *J. Applied Psychology* 107(11)), mean operational validity
was highest for structured interviews (about .42), then job knowledge tests (.40),
empirically keyed biodata (.38), work samples (.33) and cognitive ability tests (.31).
Unstructured interviews, years of experience and reference checks predict much less.

* Combine 2-3 job-related methods (for example structured interview + work sample)
  instead of adding interview rounds; each extra unstructured round adds noise.
* Even the best methods leave most of job performance unexplained: expect some wrong
  hires, and use probation (`onboarding-offboarding`) as the last check.
* Cognitive tests show larger group differences than interviews or work samples: use
  them only with a job analysis and pass-rate monitoring (section 8).

## 4. Screening and AI tools

Screen every application against the same written must-haves, yes/no with a reason per
criterion; never on photos, names, age or unexplained gaps.

* **Banned:** tools that infer a candidate's emotions from face, voice or video ("video
  interview analysis", "engagement" or "sentiment" scores). The EU AI Act bans AI that
  infers emotions in the workplace (Art. 5(1)(f), applies since 2025-02-02); the
  Commission's 2025 guidelines on prohibited practices give recruitment as an example
  (read in secondary summaries, not checked against the guidelines text). Elsewhere
  such scores still have no evidence of predicting performance.
* **High-risk:** AI that screens, ranks, filters or evaluates candidates is high-risk under
  the EU AI Act (Annex III point 4(a)). After the Digital Omnibus on AI (Regulation (EU)
  2026/1744, OJ 2026-07-24), the high-risk obligations for Annex III systems apply from
  **2027-12-02** (Art. 113 as amended). Apply the controls now: a person makes every
  decision, candidates are told AI is used, the vendor shows its bias audit, and you
  check your own pass rates. General AI Act dates: `ai-in-aec`.
* Applications drafted with AI are judged on evidence in the interview, not rejected for
  how they were written.

Last verified: 2026-12-17 (AI Act and Regulation (EU) 2026/1744 text from the EU Publications Office).

## 5. Structured interviews

* Same questions, order and rubric for every candidate in the round; behavioural ("Tell
  me about a time...") and situational ("What would you do if...") questions, each mapped
  to one competency; probe for situation, action, result.
* Panel of 2-3 with assigned competencies, trained on the rubric; someone outside the team
  where possible. No unscored "chat" phase: it is where bias returns.
* Each interviewer writes notes and scores alone within 24 hours and **before** the panel
  discussion. Record them in [assets/interview-scorecard.csv](assets/interview-scorecard.csv):
  one row per competency and question with the evidence heard, `must_have`, `weight`,
  `submitted_at`, `panel_at` and the interviewer's `recommendation`.

| Score | Meaning |
|---|---|
| 1 | No evidence or contrary evidence |
| 2 | Some evidence, gaps on key points |
| 3 | Meets the bar with clear examples |
| 4 | Exceeds the bar; could teach others |

**Decision rule.** A 1 on any must-have is a no-hire whatever the average (no
compensation across must-haves). Above that, compare weighted means against the bar set
in section 1 and decide on the evidence table, not on a gut-feel discussion. Record the
reason for every hire and no-hire. "Culture fit" is not a criterion; name the value and
its evidence.

Before the panel meets, run
`uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/hr/skills/recruitment/scripts/scorecard_summary.py <scorecards.csv...>` (`--format json`, `csv` or
`issues` for issues@1): it prints per candidate and competency the mean, min, max and
number of scores, the weighted mean, a no-hire flag and an incomplete flag (a competency,
especially a must-have, with no score), and flags
competencies a candidate has no row for although others in the same role and stage do,
repeated rows, empty names, scores out of range, scores without evidence, evidence with no score, impression words ("seems", "culture fit"), unscored
rows, interviewers whose mean scores differ by 2+ points on one competency (calibrate
those first; several questions scored by one interviewer are averaged, not treated as
rater disagreement), different questions for candidates in the same round and scores
submitted after the panel met. Exit 1 means findings; fix or discuss them before
deciding.

## 6. Work sample

Mirrors real work, clear brief, rubric shared in advance; about 2 hours or less, or paid;
never real client work; same task and time for all.

## 7. Adjustments, references, background checks, offer

* Ask every candidate before each stage whether they need adjustments (extra time,
  format, accessible venue, breaks); record what was given; score the competency, not
  the format.
* References with consent, after interviews, for the final candidate(s); same factual
  questions per referee. They confirm facts; they are weak predictors, so they do not
  overturn interview evidence on their own.
* Background, credit or criminal-record checks only where the role justifies them and
  the law allows, with notice, for the final candidate; many places allow
  criminal-record questions only after a conditional offer.
* Verbal offer, then the letter (`document-writer`): title, start date, pay and benefits,
  hours, location, probation, conditions, acceptance deadline.
* Tell every candidate the timeline and keep it. Rejections prompt, kind, short, with
  feedback for interviewees where policy allows (`email-writer`).
* Keep candidate data only as long as policy allows (`hr-policy`). Keeping a CV for future
  roles is usually done on the candidate's consent (the safest basis under GDPR-style
  laws, because refusing costs them nothing): ask at rejection, record the answer and a
  deletion date.

## 8. Metrics and adverse impact

Track in a sheet (`spreadsheet-builder`):

* Time to fill = approval of the role to accepted offer; time to hire = application to
  accepted offer. Applicants and interviews per hire, source of hire, offer acceptance
  rate and decline reasons, candidate feedback.
* Quality of hire: performance and retention 6-12 months after start, by source and by
  method, to learn which stages predict.
* Pass rates per stage for groups where the data is lawfully collected (voluntary,
  separated from the decision makers). A stage where one group passes at well under the
  rate of the highest group (for example below four-fifths of it: a widely used
  screening threshold, not a legal test) needs review; with small numbers treat it as a signal, not proof.

## Limits

* This skill designs the process and the documents. It cannot verify a candidate's
  claims, confirm a referee's identity, or show that a screening tool is unbiased (that
  needs the vendor's bias audit and your own pass-rate data).
* Validity figures are averages across many studies; local validity depends on the job
  analysis, rubric quality and interviewer training. Structured interviews remain
  imperfect predictors.
* `scorecard_summary.py` checks recorded data only: it cannot tell whether the evidence is
  true, whether the questions were job-related, or whether scores were changed before
  `submitted_at` was written. Its impression-word list is English and incomplete. An
  `incomplete` candidate or a `no-score` finding must be resolved before the decision;
  the script does not invent a score. It compares candidates only within a role and stage,
  so a competency nobody was scored on goes unnoticed: check it against section 1.
* Pay transparency, salary-history bans, background checks, retention periods and AI
  rules are jurisdiction-specific and change; dates above are verified 2026-12-17 only.

## Pitfalls

* **Compensatory averaging.** A strong score on a nice-to-have hides a 1 on a
  must-have; apply the decision rule in section 5 before looking at means.
* **Calibrating before scoring.** Once the panel talks, later scores converge on the
  first or loudest speaker; `late-score` findings mean the record no longer shows
  independent judgements.
* **Extra rounds instead of better rounds.** A fourth unstructured interview adds delay
  and dropout, not accuracy.
* **Emotion or "engagement" scoring switched on by default** in a video-interview
  platform; check the settings, not only the contract.
* **Reference checks as a veto** on vague negative comments; ask for facts or ignore.
