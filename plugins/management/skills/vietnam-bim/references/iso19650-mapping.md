# Mapping Vietnamese practice to ISO 19650

| Vietnamese term / requirement | ISO 19650 concept | Deliverable / skill |
|---|---|---|
| Chu dau tu (investor) | Appointing party / client | EIR, CDE, acceptance (`eir-air-oir`) |
| Tong thau / nha thau chinh (general / main contractor), lead design consultant | Lead appointed party | BEP, MIDP (`bep-builder`, `midp-tidp`) |
| Nha thau phu, tu van chuyen nganh (subcontractor, specialist consultant) | Appointed party / task team | TIDP, information production |
| Yeu cau thong tin / nhiem vu BIM (BIM requirements, BIM brief) | EIR, plus PIR and AIR | `eir-air-oir` |
| Ke hoach thuc hien BIM (BIM execution plan) per MoC general guidance (Decision 1986/QD-BXD, replacing 348) | Pre- and post-appointment BEP | `bep-builder` |
| Moi truong du lieu chung (common data environment) | CDE (ISO 19650-1 clause 12) | `iso-19650` |
| Mo hinh thong tin cong trinh at handover for operation | AIM | AIR template, COBie |
| Cap cong trinh (works grade) and nguon von (capital source) | Not in ISO 19650: determines whether BIM is mandatory | `vietnam-bim` roadmap table |
| Tham dinh (appraisal) by specialized construction agency | Information exchange to a third party; acceptance criteria per ISO 19650-4 | IFC model with the appraisal dossier, native files on request (Decree 217/2026 Art. 8.3); plan it in the MIDP |
| TCVN 14177-1, -2 | ISO 19650-1, -2 | Same process |

## Practical checklist for a Vietnamese project

1. Confirm whether BIM is mandatory (grade, capital, date) and record the legal basis in
   the EIR.
2. Investor defines BIM uses and the level of information need in the EIR (Decree
   217/2026 Art. 8.2 leaves scope and information requirements to the contracts;
   Decision 1986/QD-BXD uses LOIN), preferably with LOIN tables and IDS files.
3. Agree naming (UK NA structure is common), classification and coordinate system
   (VN-2000 zone) in the project information standard.
4. Include BIM costs in the total investment and in consultant/contractor fees.
5. Plan model-based submissions for appraisal and, where accepted, permits.
6. Prepare handover information for operation (AIR, COBie or client format).
7. Prepare bilingual (Vietnamese/English) BEP and EIR when foreign parties are involved;
   the Vietnamese text normally governs for authorities.
