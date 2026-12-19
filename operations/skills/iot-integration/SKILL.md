---
name: iot-integration
description: "Integrates building systems and IoT sensors with BIM and digital twin platforms - inventorying data sources (BMS, meters, sensors, access, lighting), building protocols (BACnet including MS/TP, EDE point lists and BACnet/SC, Modbus, KNX, LonWorks, M-Bus) and IoT protocols (MQTT, LoRaWAN, OPC UA, HTTP APIs), gateways and edge, point naming and mapping points to assets and spaces (with a BMS point-list and EDE parser that flags duplicate names), timeseries data quality (gaps, flat lines, ranges, DST timestamps, COV versus interval logging) with a checker script, sensor accuracy, storage, and OT security. Use when the user connects sensors or a BMS to a twin or analytics platform, maps BMS points to model elements, checks trend data quality, plans a sensor deployment, or troubleshoots building data pipelines. Not for the semantic model format (see brick-haystack) or the overall twin design (see digital-twin-architecture)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# IoT and BMS integration

> **Directory build.** The scripts and code templates of this skill are not bundled here; the commands below run them from chuongmep/bim-skills at `v0.10.2`. Installing from GitHub (`/plugin marketplace add chuongmep/bim-skills`) keeps them in the plugin.

## 1. Inventory the sources

| Source | Typical protocol | Data |
|---|---|---|
| BMS / BAS | BACnet/IP, BACnet MS/TP, BACnet/SC, Modbus, vendor APIs | HVAC temperatures, setpoints, status, alarms |
| Legacy controls | LonWorks (ISO/IEC 14908) via a LON/IP or LON-to-BACnet gateway | Older HVAC and lighting controllers |
| Energy meters | Modbus, M-Bus, pulse, utility APIs | kWh, kW, water and gas volume |
| Lighting, blinds | DALI, KNX | Status, occupancy, lux |
| Wireless sensors | LoRaWAN, Zigbee, BLE, Wi-Fi via gateway, MQTT | IAQ, occupancy, temperature, leaks |
| Industrial plant | OPC UA, Modbus | Plant status and analogues |
| Access, booking, CMMS | REST APIs | Occupancy, bookings, work orders |

For each: owner, point count, protocol, polling or event, sample rate, and whether
read-only access is possible.

## 2. Architecture

* Read through **gateways or edge devices** on the OT network that publish outbound only
  (MQTT or HTTPS); buffer at the edge so outages lose no data. Never expose BMS
  controllers to the internet.
* Prefer read-only. In BACnet, a write to an output (AO, BO, MSO) lands in a **priority
  array**: agree the priority level with the BMS contractor. Writing at a high priority
  overrides operators and can stick after the twin stops relinquishing it.
* **BACnet MS/TP** is a slow serial bus (EIA-485, typically 38.4-76.8 kbit/s, at most 32
  unit loads per segment without repeaters; master addresses 0-127). Polling hundreds of
  points a second through one gateway times out the trunk: prefer COV subscriptions and
  agree poll rates with the BMS contractor.

## 3. Point mapping

* Ask for the point list as a **BACnet EDE** (Engineering Data Exchange) export or a
  device discovery (object list) rather than a hand-typed spreadsheet: object name, type,
  instance, units and COV support come with it.
* Object types tell the role: AI and AV are measured or calculated values, AO and BO are
  commands, BI is status, MSV/MSI/MSO are modes.
* Parse names into **equipment, location and point type** with the naming convention;
  where the convention is broken, map by hand and fix it for new points:

  ```bash
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/iot-integration/scripts/bms_points.py points.csv --pattern "^(?P<equip>[A-Z]+-?\d+)_(?P<point>[A-Z]+)$" \
      --point-map point_types.csv -o mapping.csv
  uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/iot-integration/scripts/bms_points.py device_1001.csv --ede --pattern "^(?P<equip>AHU\d+)_(?P<point>\w+)$"
  ```

  The regex needs the named group `point` (`equip`, `space` optional) and runs on `name`
  (`object-name` with `--ede`, which also adds `object_type_name`). `--point-map`
  (`code,point_type`, e.g. `SAT,Supply_Air_Temperature_Sensor`) and `--equip-map`
  (`code,asset`) map codes. Status per row: `ok`, `parsed` (no point map: type unchecked),
  `unparsed`, `unknown-point`, `unknown-equip`, `duplicate-name` (one name on two objects,
  a common mapping fault; with `--ede` per device, because BACnet object names are unique
  within a device only: key points on device instance + name). Exit code 1 for anything but ok/parsed. `--ignore-case` when the
  BMS mixes cases.
* Link each point to its asset (asset tag, IFC GlobalId) and space; store the mapping in
  the semantic model (`brick-haystack`).
* For new sensors, plan placement in the model (space, height, away from sun, diffusers
  and doors) and record each as an element with its device id.

## 4. Data quality

```bash
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/iot-integration/scripts/ts_quality.py trends.csv --ranges ranges.csv --format issues > ts.issues.json
uv run https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/operations/skills/iot-integration/scripts/ts_quality.py trends.csv --from 2026-01-01T00:00Z --to 2026-02-01T00:00Z --steady "_SP$"
```

Input: `point_id,timestamp,value` (ISO 8601, or epoch seconds or milliseconds) and optional
`point_id,min,max` ranges. Per point it gives the % complete and reports `bad-timestamp`
(unreadable, such as `13/01/2026`: convert to ISO 8601), `late-start` and `stopped` (silent at
the start or end of the period), `no-readings` (a point of `--ranges` without rows), `no-offset` (local times without UTC
offset), `duplicate-time`, `gap` (step over 3× the median interval), `flatline` (same
value for 6 h or more; 0/1 status points skipped; give setpoints and modes to `--steady`), `out-of-range` and `non-numeric`, and
whether logging is `interval` or `irregular` (COV or broken trends). Exit code 1 on
findings.

* A dead sensor has no gap, only an end: compare each point's last reading with the end of the
  period. The period defaults to the first and last reading in the file: give `--from`/`--to`
  for an export of one point or one gateway, where everything may have stopped together.
* Store UTC plus the site time zone; convert units at ingestion (°F/°C, W/kW).
* **COV vs interval:** averaging change-of-value logs as if they were interval samples
  weights the busy hours. Resample to a fixed interval (last value carried forward) first.
* A gateway that repeats the last value while a device is offline looks like valid data:
  alert on flat lines as well as gaps.
* **Sensor accuracy bounds the analytics.** Typical room temperature sensors are about
  ±0.3-0.5 K and NDIR CO₂ sensors about ±(30-50 ppm + 3 % of reading), and both drift;
  take the figures from the installed sensor's datasheet. Fault rules tighter than the
  accuracy raise false alarms. CO₂ sensors with automatic baseline calibration assume the
  room reaches outdoor level daily and drift in 24/7 occupied rooms.

## 5. Storage and access

A timeseries database or the platform historian, with retention by use (raw for months,
aggregates for years), exposed through APIs keyed by point id that the semantic model
links to assets and spaces.

## 6. Security

* Network segregation (OT apart from IT and guest), firewall rules per gateway, unique
  credentials, encrypted links, firmware updates, an inventory of connected devices;
  IEC 62443 practices and the owner's IT security policy.
* Classic BACnet/IP and MS/TP, LonWorks and Modbus have no encryption or authentication:
  keep them behind the gateway.
* **BACnet/SC** (Secure Connect: BACnet over TLS WebSockets through a hub, with device
  certificates) was added by Addendum bj and is in 135-2020. The current edition,
  **ANSI/ASHRAE 135-2024** (published 31 December 2024), adds BACnet/SC configuration with
  certificate management, a file format for certificate-authority requirements, and
  authentication and authorization (bacnet.org; last verified: 2026-12-17). Specify SC for
  new IP networks and plan certificate renewal with the owner's IT team.
* Occupancy and badge data are personal data: minimise and aggregate.

## Limits

* `bms_points.py` parses names only: it does not talk to BACnet devices, check units
  against point types or read trend data; a regex cannot repair an inconsistent naming
  convention. The EDE reader expects the EDE 2.x layout (header on the `# keyname` line);
  vendor variants may need `--name-column`.
* `ts_quality.py` finds structural faults; it cannot tell a real temperature from a
  miscalibrated sensor within range, and it reads the whole CSV into memory (export one
  month or one building at a time for large historians).
* Accuracy figures above are typical classes, not specifications.

## Pitfalls

* Local timestamps without an offset repeat or skip an hour at daylight-saving changes.
* Writing setpoints from analytics at the wrong BACnet priority silently overrides the
  operator or never takes effect.
* Trusting a point list typed from drawings: duplicate and stale names are common;
  compare it with an EDE export or a discovery.
