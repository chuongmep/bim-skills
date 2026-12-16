---
name: vietnam-bim
description: Guides BIM work on Vietnamese projects - the legal framework (Prime Minister Decisions 2500/QD-TTg 2016 and 258/QD-TTg 2023 roadmap, Ministry of Construction guidance Decisions 347/QD-BXD and 348/QD-BXD 2021, Decree 175/2024/ND-CP Article 8, Construction Law 2025), the TCVN 14177 adoption of ISO 19650, and how to map Vietnamese requirements onto ISO 19650 deliverables. Use when the user mentions Vietnam, Viet Nam, Vietnamese regulations, Bo Xay dung (Ministry of Construction), TCVN, mo hinh thong tin cong trinh, BIM roadmap, mandatory BIM for grade I/II works, or asks whether a Vietnamese project must use BIM.
---

# BIM in Vietnam

Vietnamese BIM rules come from three layers: Prime Minister decisions (policy and
roadmap), decrees and laws (legal obligation), and Ministry of Construction (MoC,
*Bo Xay dung*) guidance and national standards (how to do it).

Details, dates and sources: [references/legal-framework.md](references/legal-framework.md).
Mapping to ISO 19650 deliverables: [references/iso19650-mapping.md](references/iso19650-mapping.md).

## Ground rules

* **Law changes fast here.** A new Construction Law (No. 135/2025/QH15) took effect on
  1 July 2026 with new implementing decrees. Before advising on obligations, tell the user
  to confirm the current text on an official source (vanban.chinhphu.vn, moc.gov.vn,
  thuvienphapluat.vn) and say which document and date your answer relies on.
* Items marked **unverified** in the references must be presented as such.
* Give legal context, not legal advice. For contractual or compliance decisions, the
  user should confirm with the project's legal advisor or the competent authority.
* Vietnamese terms help users search: BIM = *mo hinh thong tin cong trinh*; investor /
  owner = *chu dau tu*; works grade = *cap cong trinh*; feasibility study report =
  *bao cao nghien cuu kha thi*.

## Answering "Must this project use BIM?"

Collect: (1) funding source (public investment capital, other state capital, PPP, or
private), (2) works grade (special, I, II ...), (3) new build or not, (4) project stage
and date, (5) any exemption (e.g. state secrets). Then:

1. Check the roadmap in Decision 258/QD-TTg (phases from 2023 and 2025 for public / state
   capital; owner obligations from 2024 and 2026 for other capital), see the table in
   the legal-framework reference.
2. Check the decree in force (Decree 175/2024/ND-CP Article 8 until replaced; confirm
   whether a newer decree under the 2025 Construction Law applies).
3. State the answer with the documents relied on and what to verify.

## Setting up a Vietnamese project to ISO 19650

1. The investor (*chu dau tu*) acts as **appointing party**: decides the BIM content and
   level of detail (Decision 258 leaves this to the investor), writes the EIR (use the
   `eir-air-oir` skill) and sets up the CDE.
2. Use MoC Decision 348/QD-BXD (general guidance) for the overall process and 347/QD-BXD
   for civil and urban technical infrastructure works; both align with ISO 19650 concepts.
3. Use TCVN 14177-1:2024 and TCVN 14177-2:2024 as the national basis for information
   management (adopted from ISO 19650-1 and -2).
4. Budget BIM costs within the total investment (Decision 2500 principle; MoC guidance
   on BIM cost estimation, see references).
5. Plan deliverables so they can feed appraisal (*tham dinh*): Decree 175/2024 allows
   specialized construction agencies to use BIM data in appraisal.
6. Naming, classification and status codes: no single mandatory national scheme; adopt
   the UK National Annex structure or the client's standard via `naming-convention`
   and record it in the BEP (`bep-builder`).

## Coordinates and units

Use VN-2000 (national reference system) with the project's provincial central meridian
and zone, as required by the survey; state the EPSG/CRS definition and survey point in
the BEP. Metric units (mm for drawings and models, m for site).

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
