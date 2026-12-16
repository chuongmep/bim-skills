---
name: vietnam-bim
description: Guides BIM work on Vietnamese projects - the legal framework (Construction Law 135/2025/QH15, Decree 217/2026/ND-CP Article 8 in force from 1 Jul 2026, earlier Decree 175/2024/ND-CP, Prime Minister Decisions 2500/QD-TTg and 258/QD-TTg roadmap, Ministry of Construction general BIM guidance Decision 1986/QD-BXD of 2026 replacing 348/QD-BXD, and 347/QD-BXD), the TCVN 14177 adoption of ISO 19650, BIM data for appraisal (tham dinh), VN-2000 coordinates, and how to map Vietnamese requirements onto ISO 19650 deliverables. Use when the user mentions Vietnam, Viet Nam, Vietnamese regulations, Bo Xay dung (Ministry of Construction), TCVN, mo hinh thong tin cong trinh, BIM roadmap, mandatory BIM for grade II works, or asks whether a Vietnamese project must use BIM. Not for the generic ISO 19650 process (see iso-19650) or for legal advice.
---

# BIM in Vietnam

Vietnamese BIM rules come from three layers: Prime Minister decisions (policy and
roadmap), decrees and laws (legal obligation), and Ministry of Construction (MoC,
*Bo Xay dung*) guidance and national standards (how to do it).

Details, dates and sources: [references/legal-framework.md](references/legal-framework.md).
Mapping to ISO 19650 deliverables: [references/iso19650-mapping.md](references/iso19650-mapping.md).

## Ground rules

* **Law changes fast here.** Construction Law No. 135/2025/QH15 and its implementing
  decrees (among them Decree 217/2026/ND-CP) took effect on 1 July 2026. Before advising
  on obligations, tell the user to confirm the current text, including any later
  amendment, on an official source (vanban.chinhphu.vn, vbpl.vn, moc.gov.vn) and say which
  document and date your answer relies on. Legal references last verified: 2026-12.
* Items marked **unverified** in the references must be presented as such.
* Give legal context, not legal advice. For contractual or compliance decisions, the
  user should confirm with the project's legal advisor or the competent authority.
* Vietnamese terms help users search: BIM = *mo hinh thong tin cong trinh*; *chu dau tu*
  = investor, who acts as the appointing party / client; works grade = *cap cong trinh*;
  feasibility study report = *bao cao nghien cuu kha thi* (BCNCKT); economic-technical
  report = *bao cao kinh te - ky thuat* (BCKTKT).

## Answering "Must this project use BIM?"

Collect: (1) funding source (public investment capital, other state capital, PPP, or
private), (2) works grade (special, I, II ...), (3) new build or not, (4) project stage
and date, (5) any exemption (e.g. state secrets). Then:

1. Dossiers from 1 July 2026: **Decree 217/2026/ND-CP Article 8.1(a)**. BIM is mandatory
   for **new construction works of grade II and above, from the BCNCKT / BCKTKT stage**
   (the article as read names no capital-source limit; confirm in the official text). The
   investment decision-maker may decide not to apply it for linear works, works in
   special areas, and projects that must protect state
   secrets. Other works: encouraged (8.1(b)).
2. Dossiers before 1 July 2026: Decree 175/2024/ND-CP Article 8 and the Decision
   258/QD-TTg roadmap (see the legal-framework reference) still explain what applied.
3. Grade I and above public investment works under 8.1(a) must also set up and run a
   CDE (8.4).
4. State the answer with the documents relied on and what to verify (for example a later
   amending decree).

## Setting up a Vietnamese project to ISO 19650

1. The investor (*chu dau tu*) acts as **appointing party**: decides the BIM content and
   level of detail (Decision 258 leaves this to the investor), writes the EIR (use the
   `eir-air-oir` skill) and sets up the CDE.
2. Use the current MoC general guidance: **Decision 1986/QD-BXD (18 Nov 2026)**, which
   replaces 348/QD-BXD (2021). It works with LOIN instead of LOD, adds rules for
   subcontractors and suppliers in the BEP, data for the appraisal agency, as-built models
   and an expanded model-check list. Sector guidance (e.g. 347/QD-BXD for civil and urban
   technical infrastructure works, issued under the 2021 guidance) must stay consistent
   with it; check moc.gov.vn for newer sector guidance before citing.
3. Use TCVN 14177-1:2024 and TCVN 14177-2:2024 as the national basis for information
   management (adopted from ISO 19650-1 and -2).
4. Budget BIM costs within the total investment (Decision 2500 principle; MoC guidance
   on BIM cost estimation, see references).
5. Plan deliverables for appraisal (*tham dinh*), Decree 217/2026 Art. 8.3 and 8.5:
   submit the BIM data with the appraisal dossier in an **open format (IFC)**; the
   authority may also ask for the **native files**, unchanged. The data must show the
   3D location and shape, main dimensions and connections to internal and external
   infrastructure. Where the agency is equipped, the model can replace paper drawings
   for the content it fully shows. The investor answers for completeness and consistency
   of the data, and after completion updates the as-built model to the national database
   and hands the full BIM dataset to the operator.
6. Naming, classification and status codes: no single mandatory national scheme; adopt
   the UK National Annex structure or the client's standard via `naming-convention`
   and record it in the BEP (`bep-builder`).

## Coordinates

Use VN-2000 as the survey requires, and write the CRS into the model
(`IfcProjectedCRS` + `IfcMapConversion`, see `shared-coordinates` / `gis-bim`).

| Projection | Typical use | How to declare it |
|---|---|---|
| UTM 6° zone (k = 0.9996), zones 48N / 49N | Small-scale maps, regional GIS | EPSG:3405 / EPSG:3406 (VN-2000 / UTM) |
| TM 3° provincial zone (k = 0.9999, central meridian set per province) | Cadastral and project surveys | Usually no EPSG code: a custom WKT/PROJ definition with the official 7-parameter TOWGS84 shift |

Take the central meridian and transformation parameters from the survey report, not from
memory; provincial meridians and the 2025 provincial mergers are unverified here. Record
the CRS definition and survey control point in the BEP.

## Resources

Libraries, SDKs, samples and tools: [references/resources.md](references/resources.md).
