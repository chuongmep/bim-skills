---
name: brick-haystack
description: "Builds semantic models of buildings for analytics, fault detection and digital twins with Brick Schema and Project Haystack - when to use which (and ASHRAE 223P), the core concepts (locations, equipment, points, systems, relationships, tags), a script that writes a Brick model from IFC spaces, equipment and systems, adding BMS points and timeseries references, validating with SHACL, querying with SPARQL, and keeping the semantic model in step with BIM and the BMS. Use when the user creates or checks a Brick or Haystack model, maps BMS points to equipment and spaces, links IFC to Brick, or prepares building data for analytics platforms. Not for the overall twin architecture (digital-twin-architecture) or sensor connectivity (iot-integration)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# Brick and Haystack

## 1. Which one

| | Brick Schema | Project Haystack |
|---|---|---|
| Form | RDF ontology (classes, relationships), Turtle/JSON-LD | Tags on entities (`ahu`, `equip`, `point`, `sensor`, `temp`), JSON/Zinc; Haystack 4 adds defs |
| Strength | Precise classes and relationships, SPARQL, SHACL validation | Simple, widely supported by BMS and analytics vendors |
| Use when | Analytics across portfolios, linking with IFC and other graphs | The BMS or platform already speaks Haystack |

The two are aligned (Brick can carry Haystack tags and convert), and **ASHRAE 223P**
(semantic data model for analytics and automation in buildings) builds on them for
detailed topology. 223P was still a proposed standard after its first public review in
mid-2025 (check ASHRAE's standards list for the published 223 before you cite it). Pick
what the platform and the operator use; check the version of each.

### Haystack tags in practice

| Entity | Tags (Haystack 4) |
|---|---|
| Site | `id:@siteA site dis:"Site A" tz:"New_York"` |
| Floor / room | `id:@f3 floor siteRef:@siteA`, `id:@r301 space siteRef:@siteA floorRef:@f3` |
| Equipment | `id:@ahu1 equip ahu siteRef:@siteA` |
| Point | `id:@ahu1-sat discharge air temp sensor point kind:"Number" unit:"°C" equipRef:@ahu1 siteRef:@siteA` |

`equipRef`, `siteRef` and `spaceRef` are the relationships; the marker tags make the
type. To convert a Haystack JSON export to Brick:
`Graph(load_brick=True).from_haystack("urn:bldg#", json.load(open("export.json")))`
(`brickschema` package).

## 2. Core concepts (Brick)

* **Location:** Site › Building › Level › Room, linked with `brick:hasPart`. Since Brick
  1.4 the location classes come from RealEstateCore (`rec:Site`, `rec:Building`,
  `rec:Level`, `rec:Room`); `brick:Floor`, `brick:Space` and the like are deprecated.
* **Equipment:** AHU, Fan, Pump, Chiller, VAV (Terminal_Unit), Meter..., with
  `brick:hasLocation` to where it is and `brick:feeds` for flow (AHU feeds VAV feeds
  HVAC_Zone).
* **Point:** sensors, setpoints, commands, status, with `brick:hasPoint` from equipment
  and a timeseries reference (`ref:hasExternalReference` to the BMS or database id).
* **System / Collection:** groups like the chilled water system, with `rec:includes`
  (Brick 1.4; `brick:hasPart` in 1.3).
* **Versions:** Brick 1.4 is the current release; v1.5.0 RC1 appeared in June 2026, so
  check brickschema.org for 1.5 and its deprecations before starting a new model
  (Last verified: 2026-12).

## 3. From IFC

```bash
uv run scripts/ifc_to_brick.py model.ifc building.ttl --namespace https://example.org/bldg-a#
```

The script writes site, building, level and room entities (Brick 1.4 / REC classes;
`--brick-version 1.3` for platforms still on 1.3), equipment mapped from IFC
classes (Fan, Pump, Chiller, Boiler, Damper, Valve, Meter...), systems with their members,
and an IFC reference (GlobalId and name) on every entity.

* IFC2X3 has no `IfcFan` or `IfcPump` occurrences (only `IfcFlowMovingDevice`): the
  script then maps by the type class (`IfcFanType` → Fan).
* Only mapped classes are written. Outlets, switches, sanitary terminals and other
  unmapped distribution elements are left out (count on stderr); add
  `--all-distribution` to write them as `brick:Equipment`.
* `IfcSensor` becomes `brick:Sensor`, which is a **Point**, not Equipment. Brick forbids
  a location on a point, so the sensor is written as a point of its room or level
  (`brick:hasPoint`) and is not part of a system. Link it to its equipment with
  `brick:isPointOf` from the BMS data.

Extend or override the class map with `--map map.csv` (`ifc_class,brick_class`, type
classes allowed); for example map `IfcSpace` to `Room`. Equipment is located in its
containing room, else the room it is referenced to (IfcRelReferencedInSpatialStructure),
else its level: the same rule as the asset register and COBie. Exit code 1 means some
element has no location: fix the containment in the model.

IFC has no BMS points, little flow topology (`feeds`) and often generic classes; the
script gives the skeleton, not the full model.

## 4. Complete the model

1. **Points from the BMS:** export the point list (names, units, BACnet object ids).
   Parse the naming convention into equipment and point type (`AHU1_SAT` → AHU-1,
   Supply_Air_Temperature_Sensor) with `bms_points.py` from the `iot-integration` skill;
   unparsed names and unknown codes come out as a review list.
2. **Topology:** add `feeds` relations from the schematics (AHU → VAV → zone).
3. **Timeseries references:** link each point to its id in the historian or IoT
   platform (`iot-integration`).

## 5. Validate and use

* Validate with the Brick SHACL shapes (`brickschema` package) or the platform's
  validator, and fix class and relationship errors:

  ```bash
  uv run --with brickschema python -c "import brickschema; g = brickschema.Graph(load_brick=True); g.load_file('building.ttl'); ok, _, report = g.validate(); print(ok); print(report)"
  ```

* Query with SPARQL, for example all temperature sensors in rooms on floor 3, or all
  VAVs fed by AHU-1. Analytics apps and fault-detection rules run on these queries, so
  they work across buildings.
* Keep the TTL in version control. When the model or BMS changes, regenerate the IFC part
  and re-merge the points; report the differences.

## Pitfalls

* The SHACL report also lists violations inside the Brick ontology itself (QUDT quantity
  kinds): read only the results whose focus node is in your namespace.
* Brick 1.3 and 1.4 differ (REC location classes, `rec:includes` for systems): write the
  version the platform reads (`--brick-version 1.3`) and do not mix the two in one graph.
* `IfcSensor` becomes a Brick point with no location of its own; link it to its equipment
  with `brick:isPointOf` from the BMS data, not by containment.
* Points and `feeds` added by hand are lost when the IFC part is regenerated into the same
  file: keep them in a separate TTL and merge.
