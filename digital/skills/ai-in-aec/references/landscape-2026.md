# AI in AEC: example tools per use case (late 2026)

Examples only: products are renamed, merged and retired often. The "Checked" column says
which names were confirmed active on 2026-12-17 (a current vendor page or dated 2026
news) and which were not re-checked. Before naming a product to a client or in a
proposal, check its website, pricing and data terms yourself and date the check.
Maturity is the typical state of the *category*, not a rating of the product; vendor
accuracy and speed claims seen during the check were not independently verified.

| Use case | Category maturity | Commercial examples | Checked | Open source / build-your-own |
|---|---|---|---|---|
| Option generation, massing, layout | Production for early-stage studies; designer selects | Autodesk Forma, TestFit, Finch3D | Finch3D: third-party listings only (2026), not confirmed on the vendor site; others not re-checked | Grasshopper with Galapagos or Wallacei (`computational-design`) |
| Rule and code checking assistance | Pilot; rule-based checkers are mature, AI interpretation of code text is not | Solibri (rule-based), UpCodes, Archistar | Not re-checked | IfcOpenShell + IDS checks (`ids-authoring`) |
| Drafting specs, reports, RFIs, minutes | Production with human review | Microsoft 365 Copilot, ChatGPT Enterprise, Claude (Team or Enterprise plans) | Not re-checked | Local LLMs via Ollama for Internal data |
| Takeoff from PDFs and drawings | Pilot to production for simple elements (areas, counts) | Togal.AI, Kreo, Bluebeam features | Togal.AI: active (estimating-platform integration announced 2026-05); others not re-checked | — |
| Clash grouping and prioritising | Pilot | Features in coordination platforms (Revizto, ACC) | Not re-checked | Scripted grouping (`clash-triage`) |
| Progress from photos, scans, video | Production on large projects | OpenSpace, Buildots, Doxel, Disperse | Doxel: active (2026 news); others not re-checked | Point-cloud comparison (`point-cloud-processing`) |
| Safety observation from images | Pilot; AI Act and privacy rules apply (worker scoring) | Oracle Construction Intelligence Cloud (Newmetrix; safety advisor generally available 2026-03), viAct | Oracle: active (press release 2026-03-05); viAct not re-checked | — |
| Work orders, fault detection, O&M search | Pilot to production | Features in CMMS and twin platforms (e.g. Willow) | Willow: active (public-sector partnership news 2026-05) | RAG over O&M manuals (`llm-bim-agents` for model data) |

Sources of the checks: Oracle press release
https://www.oracle.com/news/announcement/oracle-transforms-construction-safety-management-with-ai-2026-03-05/;
Doxel (Business Wire, 2026-03-19); Togal.AI and Ediphi integration (ediphi.com, 2026-05);
Willow and Carahsoft (GlobeNewswire, 2026-05-06, seen through a secondary listing).

Record each product you actually assess in the firm radar (`tech-radar-aec`) with the
date and evidence; this table is a starting list, not evidence.
