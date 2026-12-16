# Classification tables

## Uniclass 2015

Code format: two-letter table prefix, then pairs of digits per level, separated by
underscores, e.g. `EF_25_10_25` (Elements/functions > Wall and barrier elements > Walls >
External walls). Deeper levels refine the parent.

| Table | Name | Classifies | Typical use |
|---|---|---|---|
| Co | Complexes | Groups of entities (an airport, a hospital campus) | Portfolio, masterplanning |
| En | Entities | Discrete buildings / structures (a school, a bridge) | Project definition |
| SL | Spaces / locations | Rooms, spaces, zones | Space programmes, IfcSpace |
| EF | Elements / functions | Main parts of an entity by function (walls, floors, roofs) | Early cost planning, briefing |
| Ss | Systems | Collections of products forming a system (framed wall system) | Specification, types in design |
| Pr | Products | Individual products (a concrete block, a fan) | Procurement, COBie Type, asset data |
| TE | Tools and equipment | Construction plant and tools | Construction planning |
| PM | Project management | Project-management activities and documents | Information management |
| Ac | Activities | Activities carried out in spaces / by organizations | Briefing, operations |
| FI | Form of information | Types of information containers (drawing, report) | Document management |
| Zz | CAD | CAD layer naming | Layer standards |
| RO | Roles | Project roles | Responsibility matrices |
| PC | Properties and characteristics | Properties used to describe objects | Data templates |

NBS adds and retires tables over time (a Materials table, prefix `Ma`, has been reported;
unverified). Check the current table list at https://uniclass.thenbs.com before naming a
table in a BEP or EIR.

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

## OmniClass

Codes start with the two-digit table number followed by a dash, then pairs of digits per
level separated by spaces (for example the pattern `23-xx xx xx` for Table 23 Products).
Look codes up in the official tables; formatting varies slightly between tools.

| Table | Name |
|---|---|
| 11 | Construction entities by function |
| 12 | Construction entities by form |
| 13 | Spaces by function |
| 14 | Spaces by form |
| 21 | Elements (includes designed elements) |
| 22 | Work results |
| 23 | Products |
| 31 | Phases |
| 32 | Services |
| 33 | Disciplines |
| 34 | Organizational roles |
| 35 | Tools |
| 36 | Information |
| 41 | Materials |
| 49 | Properties |

Revit uses OmniClass Table 23 for its "OmniClass Number" family parameter and a
UniFormat-based list for "Assembly Code"; both can be replaced with Uniclass through
the classification file settings.

## Choosing between them

* UK, Commonwealth projects and many Asian projects following UK practice: Uniclass 2015.
* North American projects or clients with MasterFormat/UniFormat cost systems: OmniClass
  (often UniFormat for elements and MasterFormat for specifications).
* Vietnam: no mandatory national classification system for BIM; the client's EIR decides.
  Uniclass is common on projects run under ISO 19650 / UK-style BEPs.
* Whatever you choose, write the system **and its release version** into the BEP.
