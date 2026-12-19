---
name: brick-haystack
description: "Builds semantic models of buildings for analytics, fault detection and digital twins with Brick Schema (1.3 to 1.5, RealEstateCore locations) and Project Haystack (Haystack 4 defs, Haystack 5 Xeto) - when to use which (and ASHRAE 223-2026), the core concepts (locations, equipment, points, systems, relationships, tags), a script that writes a Brick model from IFC spaces, equipment and systems, a SHACL validation script that reports only your own entities, adding BMS points and timeseries references, querying with SPARQL, and keeping the semantic model in step with BIM and the BMS. Use when the user creates or checks a Brick or Haystack model, maps BMS points to equipment and spaces, links IFC to Brick, validates TTL, or prepares building data for analytics platforms. Not for the overall twin architecture (see digital-twin-architecture) or sensor connectivity (see iot-integration)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Brick and Haystack

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Which one (last verified: 2026-12-17)

| | Brick Schema | Project Haystack |
|---|---|---|
| Form | RDF ontology (classes, relationships), Turtle/JSON-LD | Tags on entities (`ahu`, `equip`, `point`, `sensor`, `temp`), JSON/Zinc |
| Typing | OWL classes, SHACL shapes | Haystack 4: defs and protos; Haystack 5 (announced May 2025): Xeto specs, with RDF export |
| Strength | Precise classes and relationships, SPARQL, SHACL validation | Simple, widely supported by BMS and analytics vendors |
| Use when | Analytics across portfolios, linking with IFC and other graphs | The BMS or platform already speaks Haystack |

* Ask whether the platform reads Haystack 4 defs or Haystack 5 Xeto specs; the Haystack 5
  sources here are a press release and the
  [Project-Haystack/xeto](https://github.com/Project-Haystack/xeto) repository, not checked
  against the project-haystack.org specification.
* **ASHRAE 223P** (semantic data model for analytics and automation, building on Brick
  and Haystack for detailed topology) had a second public review from April to June 2026.
  **ANSI/ASHRAE Standard 223-2026** is now published: ASHRAE's 4 December 2026 Standards
  Actions notice lists it as a new standard (ANSI approved), and it is available for
  purchase (ASHRAE Standards Actions, last verified: 2026-12-17). It is a standard now,
  but apply it only where the owner or contract adopts it; Brick and Haystack remain the
  current open formats for this skill's scripts.
* Brick can carry Haystack tags and convert a Haystack JSON export:
  `Graph(load_brick=True).from_haystack("urn:bldg#", json.load(open("export.json")))`
  (`brickschema` 0.9.0, checked 2026-12-17).

### Haystack tags in practice

| Entity | Tags (Haystack 4) |
|---|---|
| Site | `id:@siteA site dis:"Site A" tz:"New_York"` |
| Floor / room | `id:@f3 floor space floorNum:3 siteRef:@siteA`, `id:@r301 room space siteRef:@siteA spaceRef:@f3` |
| Equipment | `id:@ahu1 equip ahu siteRef:@siteA` |
| Point | `id:@ahu1-sat discharge air temp sensor point kind:"Number" unit:"°C" equipRef:@ahu1 siteRef:@siteA` |

`equipRef`, `siteRef` and `spaceRef` are the relationships; marker tags make the type. A
room points at its floor with `spaceRef` (there is no `floorRef` def; project-haystack.org,
last verified: 2026-12-19).

## 2. Core concepts (Brick)

* **Location:** Site › Building › Level › Room with `brick:hasPart`. Since 1.4 the
  location classes are RealEstateCore (`rec:Site`, `rec:Building`, `rec:Level`,
  `rec:Room`); `brick:Floor`, `brick:Space` and the like are deprecated. HVAC zones are
  `brick:HVAC_Zone`, which is not an IfcSpace.
* **Equipment:** AHU, Fan, Pump, Chiller, VAV (Terminal_Unit), Meter..., with
  `brick:hasLocation` and `brick:feeds` for flow (AHU feeds VAV feeds HVAC_Zone).
* **Point:** sensors, setpoints, commands, status, with `brick:hasPoint` from equipment and
  a timeseries reference (`ref:hasExternalReference`).
* **System / Collection:** `rec:includes` for members (1.4 and 1.5; `brick:hasPart` in 1.3).
* **Brick 1.5.0** (released 29 October 2026, GitHub release notes): `brick:Collection`
  becomes a subclass of `rec:Collection` (new models may use `rec:Collection`); REC spaces
  are accepted wherever Brick locations are; meters are no longer inferred as points;
  `brick:connectedTo` is removed; `brick:Riser` is replaced by `rec:ServiceShaft`; several
  Brick quantities are deprecated in favour of QUDT quantity kinds. Check the
  deprecations before upgrading an existing model.

## 3. From IFC

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/brick-haystack/scripts/ifc_to_brick.py model.ifc building.ttl --namespace https://example.org/bldg-a#
```

Writes site, building, level and room entities, equipment mapped from IFC classes (Fan,
Pump, Chiller, Boiler, Damper, Valve, Meter...), systems with their members, and an IFC
reference (GlobalId, name) on every entity. `--brick-version 1.5` is the default (same
output as 1.4); `1.3` writes `brick:` location classes and `hasPart` for older platforms.
Always give `--namespace`: the default `urn:example:building:` is a placeholder (warned).

* IFC2X3 has no `IfcFan` or `IfcPump` occurrences: the script maps by the type class
  (`IfcFanType` → Fan).
* Only mapped classes are written (unmapped count on stderr); `--all-distribution` writes
  the rest as `brick:Equipment`.
* `IfcSensor` becomes `brick:Sensor`, a **Point**: Brick forbids a location on a point, so
  it is written as a point of its room or level and is not part of a system. Link it to its
  equipment with `brick:isPointOf` from the BMS data.
* **IfcSpace is not always a room.** Spaces with PredefinedType GFA (gross-area
  boundaries) are left out; other kinds map with `--map` keys such as
  `IfcSpace.EXTERNAL` or `IfcSpace.PARKING` (ObjectType for USERDEFINED). Check the target
  class exists in your REC/Brick version first (risers and shafts: `rec:ServiceShaft` in
  1.5).

`--map map.csv` (`ifc_class,brick_class`, type classes allowed) extends or overrides the
map. Equipment is located in its containing room, else a referenced room, else its level
(the rule of the asset register and COBie). Exit code 1: an element without location.

## 4. Complete the model

1. **Points from the BMS:** parse the point list (`bms_points.py` in `iot-integration`)
   into equipment and point type; unparsed names come out as a review list.
2. **Topology:** add `feeds` relations from the schematics (AHU → VAV → zone).
3. **Timeseries references:** link each point to its historian id.

Keep the IFC-generated TTL and the hand-made points and `feeds` in **separate files** and
merge them: regenerating the IFC part into one file loses the manual work.

## 5. Validate and use

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/brick-haystack/scripts/brick_validate.py building.ttl --format issues > brick.issues.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/brick-haystack/scripts/brick_validate.py building.ttl --brick Brick-v1.5.0.ttl
```

Runs the Brick SHACL shapes and keeps only results whose focus node is one of your
entities (the raw report also lists violations inside the ontology, such as QUDT
quantity kinds), counts entities per class, and prints the Brick version used: the one
bundled with `brickschema` unless `--brick` gives the release's Brick.ttl. Exit code 1 on
a violation.

* SPARQL over a Brick model needs the ontology loaded (or the inferred `rdf:type`
  closure): without it `?s a brick:Temperature_Sensor` misses every subclass.
* Analytics and fault-detection rules run on such queries, so they work across buildings.
* Keep the TTL in version control; when the model or BMS changes, regenerate the IFC part,
  re-merge the points and report the differences.

## Limits

* `ifc_to_brick.py` writes a skeleton: no points except `IfcSensor`, no `feeds`, no HVAC or
  lighting zones, no Haystack output. Its class names are checked against the 1.5.0
  release notes, not against a loaded ontology: run `brick_validate.py` on the result.
* `brick_validate.py` validates against one Brick version; a platform may run its own
  shapes or an older version, so also run the platform's validator.
* Neither handles Haystack 5 Xeto or 223-2026 models.

## Pitfalls

* Mixing 1.3 and 1.4+ classes in one graph: write the version the platform reads.
* Locating sensors by containment instead of linking them to their equipment.
* One IFC GlobalId as the only key: re-created elements get new ids; keep the asset tag
  as well (`fm-asset-data`).
