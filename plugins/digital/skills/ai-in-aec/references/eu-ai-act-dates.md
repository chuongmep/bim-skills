# EU AI Act: dates and duties that touch AEC firms

Regulation (EU) 2024/1689 as amended by the Digital Omnibus on AI. Summarised in our own
words; not legal advice. Last verified: 2026-12-17.

## Sources and how sure each fact is

* Adopted text of the amending regulation: Council document PE-CONS 30/1/26 REV 1
  (https://data.consilium.europa.eu/doc/document/PE-30-2026-REV-1/en/pdf), read in full
  on 2026-12-17. The article references below come from it.
* Official Journal: published as Regulation (EU) 2026/1744 on 2026-07-24, in force on
  the third day after publication (2026-07-27). The number and dates come from secondary
  sources (Cuatrecasas, Lewis Silkin, White & Case); EUR-Lex did not load for
  automated reading. **Check** https://eur-lex.europa.eu/eli/reg/2026/1744/oj before
  quoting the number in a contract or policy.
* Procedure: European Parliament vote 2026-06-16, Council approval 2026-06-29 (EP press
  release https://www.europarl.europa.eu/news/en/press-room/20260611IPR45207/).

## Dates

| From | What applies | Article (as amended) |
|---|---|---|
| 2025-02-02 | Prohibited practices, including emotion recognition in the workplace and in education (except for medical or safety reasons) | Art. 5(1)(f), Art. 113(a) |
| 2026-07-27 | Art. 4 AI literacy in its recast form: providers and deployers take measures to support the AI literacy of staff and others operating AI on their behalf, suited to their knowledge and the context; no specific level has to be guaranteed. The Commission and Member States support this, in particular for SMEs | Art. 4 (replaced by the Omnibus, applies from its entry into force) |
| 2026-08-02 | Transparency duties: tell people they are dealing with an AI system, label deepfakes and AI-generated text published to inform the public, mark synthetic content (for systems placed on the market from this date) | Art. 50 |
| 2026-12-02 | Machine-readable marking (Art. 50(2)) for generative systems placed on the market **before** 2026-08-02 | Art. 111(4) |
| 2026-12-02 | New prohibitions: AI systems that generate or manipulate realistic intimate images of identifiable people without consent ("nudifier" apps), and child sexual abuse material | Art. 5(1)(ba), (bb); Art. 113(a) |
| 2027-12-02 | High-risk duties for Annex III systems (stand-alone use cases, including employment and worker management) | Art. 113(c)(i) |
| 2028-08-02 | High-risk duties for Annex I systems (AI that is a safety component of products under EU product law; machinery moved from Section A to Section B) | Art. 113(c)(ii) |

**Sources disagree on one date.** One law-firm summary (DLA Piper, "Digital Omnibus on
AI", 2026) gives 2027-12-02 for the Art. 50(2) transition. The adopted text (new
Art. 111(4)) and the Slovenian regulator AKOS give 2026-12-02. Treat 2026-12-02 as the
working date and confirm it in the Official Journal text before relying on it.

## AEC cases

| Use | Likely position | What to do |
|---|---|---|
| Site cameras that track, score or rank named workers (productivity, behaviour, PPE compliance tied to a person) | Can be high-risk under Annex III point 4 (worker management) from 2027-12-02; the firm is usually the deployer | Prefer zone-level, anonymised alerts; if individual scoring is kept, plan human oversight, logs, worker information and a data protection impact assessment |
| Emotion or fatigue inference from faces or voice of staff | Prohibited in the workplace unless for medical or safety reasons (narrow) | Do not deploy; get legal advice before any "fatigue" product |
| Drafting text, takeoff, clash grouping, search | Not high-risk by itself; Art. 50 applies when output is published to inform the public or people talk to a bot | Label as the law requires; human review per `ai-in-aec` |
| Recruitment screening | High-risk (Annex III, employment) | See `recruitment` |

The role (provider, deployer, importer) and whether an exception applies depend on facts
the skill cannot see. National data protection and AI rules apply on top; check them per
jurisdiction.
