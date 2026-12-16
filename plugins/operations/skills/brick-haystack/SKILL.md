---
name: brick-haystack
description: Builds semantic models of buildings for analytics, fault detection and digital twins with Brick Schema and Project Haystack - when to use which (and ASHRAE 223P), the core concepts (locations, equipment, points, systems, relationships, tags), a script that writes a Brick model from IFC spaces, equipment and systems, adding BMS points and timeseries references, validating with SHACL, querying with SPARQL, and keeping the semantic model in step with BIM and the BMS. Use when the user creates or checks a Brick or Haystack model, maps BMS points to equipment and spaces, links IFC to Brick, or prepares building data for analytics platforms. Not for the overall twin architecture (digital-twin-architecture) or sensor connectivity (iot-integration).
---

# Brick and Haystack

## 1. Which one

| | Brick Schema | Project Haystack |
|---|---|---|
| Form | RDF ontology (classes, relationships), Turtle/JSON-LD | Tags on entities (`ahu`, `equip`, `point`, `sensor`, `temp`), JSON/Zinc; Haystack 4 adds defs |
| Strength | Precise classes and relationships, SPARQL, SHACL validation | Simple, widely supported by BMS and analytics vendors |
| Use when | Analytics across portfolios, linking with IFC and other graphs | The BMS or platform already speaks Haystack |

The two are aligned (Brick can carry Haystack tags and convert), and **ASHRAE 223P**
(semantic data model for building systems) builds on them for detailed topology. Pick
what the platform and the operator use; check the version of each.

## 2. Core concepts (Brick)

* **Location:** Site › Building › Floor › Space/Room, linked with `brick:hasPart`.
* **Equipment:** AHU, Fan, Pump, Chiller, VAV (Terminal_Unit), Meter..., with
  `brick:hasLocation` to where it is and `brick:feeds` for flow (AHU feeds VAV feeds
  HVAC_Zone).
* **Point:** sensors, setpoints, commands, status, with `brick:hasPoint` from equipment
  and a timeseries reference (`ref:hasExternalReference` to the BMS or database id).
* **System / Collection:** groups like the chilled water system, with `brick:hasPart`.

## 3. From IFC

```bash
uv run scripts/ifc_to_brick.py model.ifc building.ttl --namespace https://example.org/bldg-a#
```

The script writes Site, Building, Floor and Space entities, equipment mapped from IFC
classes (Fan, Pump, Chiller, Boiler, Damper, Valve, Sensor, Meter...; others become
`brick:Equipment`), systems with their members, and an IFC reference (GlobalId and name)
on every entity. Extend or override the class map with `--map map.csv`
(`ifc_class,brick_class`); for example map `IfcSpace` to `Room`. Exit code 1 means some
equipment has no location: fix the containment in the model.

IFC has no BMS points, little flow topology (`feeds`) and often generic classes; the
script gives the skeleton, not the full model.

## 4. Complete the model

1. **Points from the BMS:** export the point list (names, units, BACnet object ids).
   Parse the naming convention into equipment and point type (`AHU1_SAT` → AHU-1,
   Supply_Air_Temperature_Sensor). Unparseable names go to a review list.
2. **Topology:** add `feeds` relations from the schematics (AHU → VAV → zone).
3. **Timeseries references:** link each point to its id in the historian or IoT
   platform (`iot-integration`).

## 5. Validate and use

* Validate with the Brick SHACL shapes (`brickschema` Python package, or the
  platform's validator); fix class and relationship errors.
* Query with SPARQL, for example all temperature sensors in rooms on floor 3, or all
  VAVs fed by AHU-1. Analytics apps and fault-detection rules run on these queries, so
  they work across buildings.
* Keep the TTL in version control. When the model or BMS changes, regenerate the IFC part
  and re-merge the points; report the differences.
