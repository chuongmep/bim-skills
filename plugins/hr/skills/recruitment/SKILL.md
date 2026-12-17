---
name: recruitment
description: "Runs hiring end to end - role definition and job description (outcomes, must-have versus nice-to-have, inclusive language, salary range and pay transparency rules such as the EU Pay Transparency Directive), sourcing channels, screening criteria, structured interviews with competency questions, scoring rubrics and panels, fair practical tasks, reference checks, offer letter content, candidate communication and rejection messages, and hiring metrics. Use when the user opens a role, writes a job ad, plans or scores interviews, designs a work sample, prepares an offer or rejection, or reviews hiring performance. Not for the new hire's first weeks (onboarding-offboarding) or employment policies (hr-policy)."
license: MIT
---

# Recruitment

Not legal advice. Anti-discrimination, salary transparency, background check and data
rules differ by country: check local labour law and your HR policy before you publish.

## 1. Define the role

Agree with the hiring manager before writing anything:

| Item | Content |
|---|---|
| Why now | New capacity, replacement, new capability |
| Outcomes | 3-5 results expected in the first 12 months |
| Must-have | Few, testable, truly required on day one |
| Nice-to-have | Learnable on the job; never used to reject on its own |
| Level and pay | Grade, salary range, contract type, location and remote options |
| Process | Stages, interviewers, decision maker, target dates |

## 2. Job description

* Title people search for; one-paragraph summary of the team and purpose.
* Responsibilities as outcomes ("delivers monthly reports to clients"), not a task dump.
* Separate must-have and nice-to-have lists; keep must-haves short so capable people apply.
* Inclusive language: neutral wording, no age or gender coded terms, no "native speaker"
  unless essential, no degree requirement the work does not need.
* Pay transparency: the EU Pay Transparency Directive (EU) 2023/970 requires the starting
  pay or its range to be given before the interview (in the ad or earlier) and bans
  asking about pay history. Its transposition deadline was 2026-06-07, but many member
  states were late, so check the national law; several US states and cities have similar
  rules. Never ask salary history where it is banned.
* State the salary range where law or policy requires it (check local law), plus benefits,
  flexibility, accessibility adjustments on request, and how to apply.
* Technical or AEC roles: name the tools and standards actually used.

## 3. Sourcing and screening

| Channel | Good for |
|---|---|
| Employee referrals | Speed and fit; watch for homogeneous hiring |
| Job boards and professional networks | Volume and reach |
| Direct outreach | Senior or scarce skills |
| Universities, internships | Early-career pipeline |
| Agencies | Urgent or specialist roles; agree fees and terms first |

Screen all applications against the same written must-haves, with a yes/no and reason
per criterion; never screen on photos, names or unexplained gaps.

AI tools: never use a tool that infers a candidate's emotions from face, voice or video
("video interview analysis", "sentiment" or "engagement" scores). The EU AI Act bans AI
that infers emotions in the workplace (Art. 5(1)(f), applies since 2025-02-02), and such
scores have no evidence of predicting job performance anywhere. AI that screens, ranks
or filters candidates is high-risk under the EU AI Act (Annex III point 4); a person
makes every decision, candidates are told AI is used, and the tool is checked for bias. Applications written with AI are judged on evidence in the
interview, not rejected for how they were written.

## 4. Structured interviews

* Same questions, same order, same rubric for every candidate in the round.
* Behavioural ("Tell me about a time you ...") and situational ("What would you do if ...")
  questions, each mapped to one competency. Probe for situation, action, result.
* Panel of 2-3 with assigned competencies; include someone outside the team where possible.
* Each interviewer scores alone before discussion, then the panel calibrates. Record
  scores in [assets/interview-scorecard.csv](assets/interview-scorecard.csv), one
  row per competency and question, with the evidence heard.

| Score | Meaning |
|---|---|
| 1 | No evidence or contrary evidence |
| 2 | Some evidence, gaps on key points |
| 3 | Meets the bar with clear examples |
| 4 | Exceeds the bar; could teach others |

Bias controls: notes as evidence, not impressions; values fit, not "culture fit"; no
questions on family, religion, health or other protected matters (check local law).

## 5. Practical task

* Mirrors real work, has a clear brief and a scoring rubric shared in advance.
* Short (about 2 hours or less) or paid; never free real client work. Same task and
  time for all; adjustments on request.

## 6. References, offer, communication

* References with consent, after interviews; same factual questions for each referee.
* Verbal offer first, then the letter (`document-writer`): title, start date, pay and
  benefits, hours, location, probation, conditions, acceptance deadline.
* Tell every candidate the timeline and keep it. Rejections: prompt, kind, short, with
  feedback for interviewees if policy allows (`email-writer`).
* Keep candidate data only as long as policy allows (`hr-policy`). Keeping a CV for future
  roles needs the candidate's consent under data protection law (for example GDPR); ask at
  rejection and record the answer.

## 7. Metrics

Track in a sheet (`spreadsheet-builder`): time to fill, time to hire, applicants and
interviews per hire, source of hire, offer acceptance rate, candidate feedback, and
new-hire retention at the end of probation. Review per role to fix the slowest stage.

## Pitfalls

* **Pay history.** Asking about salary history is banned in many places; state the pay
  range where the law requires it (section 2).
* **Nice-to-haves as filters.** Rejecting on a learnable skill shrinks the pool for
  nothing; screen only against the written must-haves.
* **Panel scores after discussion.** The loudest voice sets the score; each interviewer
  scores alone, then the panel calibrates.
* **AI screening without controls.** Tools that rank or filter candidates are high-risk
  under the EU AI Act; a person decides, candidates are told, bias is checked.
* **Emotion or "engagement" scoring of video interviews.** Banned in the workplace under
  the EU AI Act (Art. 5(1)(f)); switch the feature off or drop the tool.
* **Long unpaid tasks.** Keep practical tasks about 2 hours or pay for them, and never
  use real client work.
* **CVs kept without consent.** Keeping a CV for future roles needs the candidate's
  consent; ask at rejection.
