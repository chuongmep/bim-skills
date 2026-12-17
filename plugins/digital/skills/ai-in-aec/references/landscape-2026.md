# AI in AEC: example tools per use case (late 2026)

Examples only, compiled from memory in December 2026 and **not verified**: products are
renamed, merged and retired often. Before naming a product to a client or in a proposal,
check its current website, pricing and data terms, and date the check. Maturity is the
typical state of the *category*, not a rating of the product.

| Use case | Category maturity | Commercial examples | Open source / build-your-own |
|---|---|---|---|
| Option generation, massing, layout | Production for early-stage studies; designer selects | Autodesk Forma, TestFit, Finch3D | Grasshopper with Galapagos or Wallacei (`computational-design`) |
| Rule and code checking assistance | Pilot; rule-based checkers are mature, AI interpretation of code text is not | Solibri (rule-based), UpCodes, Archistar | IfcOpenShell + IDS checks (`ids-authoring`) |
| Drafting specs, reports, RFIs, minutes | Production with human review | Microsoft 365 Copilot, ChatGPT Enterprise, Claude (Team or Enterprise plans) | Local LLMs via Ollama for Internal data |
| Takeoff from PDFs and drawings | Pilot to production for simple elements (areas, counts) | Togal.AI, Kreo, Bluebeam features | — |
| Clash grouping and prioritising | Pilot | Features in coordination platforms (Revizto, ACC); check current AI features | Scripted grouping (`clash-triage`) |
| Progress from photos, scans, video | Production on large projects | OpenSpace, Buildots, Doxel, Disperse | Point-cloud comparison (`point-cloud-processing`) |
| Safety observation from images | Pilot; privacy rules apply | Oracle Construction Intelligence (ex-Newmetrix), viAct | — |
| Work orders, fault detection, O&M search | Pilot to production | Features in CMMS and twin platforms (e.g. Willow) | RAG over O&M manuals (`llm-bim-agents` for model data) |

Record each product you actually assess in the firm radar (`tech-radar-aec`) with the
date and evidence; this table is a starting list, not evidence.
