# Classification tables

Last verified: 2026-12-17 (NBS Uniclass download page, release of 1 October 2026).

## Uniclass

NBS now calls the system **Uniclass**; older documents, tools and many models say
"Uniclass 2015". Both names refer to the same tables. Pick one system name per project.

Licence: Creative Commons Attribution-NoDerivatives 4.0 (CC BY-ND 4.0). You may use and
redistribute the tables with attribution, but not publish modified tables: keep
project-specific codes in a separate classification system.

Code format: two-letter table prefix, then pairs of digits per level, separated by
underscores, e.g. `EF_25_10_25` (Elements/functions > Wall and barrier elements > Walls >
External walls). Deeper levels refine the parent. Prefixes are case-sensitive in IDS and
bSDD matching (`Ro_`, not `RO_`).

Release 1 October 2026; NBS releases quarterly (January, April, July, October) and each
table has its own version:

| Table | Name | Version (date) | Classifies | Typical use |
|---|---|---|---|---|
| Co | Complexes | v1.23 (Oct 2026) | Groups of entities (an airport, a hospital campus) | Portfolio, masterplanning |
| En | Entities | v1.35 (Oct 2026) | Discrete buildings / structures (a school, a bridge) | Project definition |
| SL | Spaces / locations | v1.37 (Oct 2026) | Rooms, spaces, zones | Space programmes, IfcSpace |
| EF | Elements / functions | v1.16 (Oct 2025) | Main parts of an entity by function (walls, floors, roofs) | Early cost planning, briefing |
| Ss | Systems | v1.44 (Oct 2026) | Collections of products forming a system (framed wall system) | Specification, types in design |
| Pr | Products | v1.44 (Oct 2026) | Individual products (a concrete block, a fan) | Procurement, COBie Type, asset data |
| TE | Tools and equipment | v1.18 (Oct 2024) | Construction plant and tools | Construction planning |
| PM | Project management | v1.31 (Oct 2026) | Project-management activities and documents | Information management |
| Ac | Activities | v1.27 (Jul 2026) | Activities carried out in spaces / by organizations | Briefing, operations |
| FI | Form of information | v1.8 (Oct 2026) | Types of information containers (drawing, report) | Document management |
| Zz | CAD | v1.3 (Jan 2026) | CAD layer naming | Layer standards |
| Ro | Roles | v1.14 (Oct 2026) | Project roles | Responsibility matrices |
| PC | Properties and characteristics | v1.3 (Jul 2024) | Properties used to describe objects | Data templates |
| Ma | Materials | v1.1 (Oct 2023) | Materials products are made of | Material data, sustainability |
| RK | Risk | v1.0 (Oct 2023) | Risks | Risk registers |

These versions go stale every quarter: check https://uniclass.thenbs.com/download before
quoting them in a BEP or EIR. NBS also adds and retires tables over time.

Examples verified on uniclass.thenbs.com (December 2026); NBS revises tables regularly,
so re-check before use:

| Code | Title |
|---|---|
| EF_20_05 | Substructure |
| EF_20_10 | Superstructure |
| EF_25_10 | Walls |
| EF_25_10_25 | External walls |
| EF_25_10_40 | Internal walls |
| EF_30_20 | Floors |
| EF_65_40 | Ventilation |
| Ss_25_10_32 | Framed wall structure systems |
| Pr_65_65_25 | Ductwork and fittings |
| SL_20_15_59 | Offices |

## OmniClass

Codes start with the two-digit table number followed by a dash, then pairs of digits per
level separated by spaces (for example the pattern `23-xx xx xx` for Table 23 Products).
Look codes up in the official tables; formatting varies slightly between tools.

Edition dates below are the table statuses as of June 2018 in CSI's OmniClass introduction
and user's guide (file dated 2019-02-22), the newest list found (last verified: 2026-12-19).
Whether CSI has issued newer tables is **unverified**: check
https://www.csiresources.org/standards/omniclass before naming an edition.

| Table | Name | Edition (June 2018 status) |
|---|---|---|
| 11 | Construction entities by function | 2013-02-26 |
| 12 | Construction entities by form | 2012-10-30 |
| 13 | Spaces by function | 2012-05-16 |
| 14 | Spaces by form | 2006-03-28 (draft) |
| 21 | Elements (includes designed elements) | 2012-05-16 |
| 22 | Work results | 2013-08-25 |
| 23 | Products | 2012-05-16 |
| 31 | Phases | 2012-10-30 |
| 32 | Services | 2012-05-16 |
| 33 | Disciplines | 2012-10-30 |
| 34 | Organizational roles | 2012-10-30 |
| 35 | Tools | 2006-03-28 (draft) |
| 36 | Information | 2012-05-16 |
| 41 | Materials | 2012-10-30 |
| 49 | Properties | 2012-10-30 |

Revit uses OmniClass Table 23 for its "OmniClass Number" family parameter and a
UniFormat-based list for "Assembly Code"; both can be replaced with Uniclass through
the classification file settings.

## Choosing between them

* Projects following UK practice (common in the UK, Commonwealth and parts of Asia):
  Uniclass.
* North American projects or clients with MasterFormat/UniFormat cost systems: OmniClass
  (often UniFormat for elements and MasterFormat for specifications).
* Elsewhere: often no single mandatory system; the client's EIR decides. Uniclass is
  common on projects run under ISO 19650 / UK-style BEPs.
* Whatever you choose, write the system **and its release and table versions** into the BEP.
