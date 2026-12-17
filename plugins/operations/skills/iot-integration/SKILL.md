---
name: iot-integration
description: "Integrates building systems and IoT sensors with BIM and digital twin platforms - inventorying data sources (BMS, meters, sensors, access, lighting), building protocols (BACnet including MS/TP and BACnet/SC, Modbus, KNX, LonWorks, M-Bus) and IoT protocols (MQTT, LoRaWAN, OPC UA, HTTP APIs), gateways and edge, point naming and mapping points to assets and spaces (with a BMS point-list parser), data quality (units, gaps, timestamps), timeseries storage, and OT security. Use when the user connects sensors or a BMS to a twin or analytics platform, maps BMS points to model elements, plans a sensor deployment, or troubleshoots building data pipelines. Not for the semantic model format (brick-haystack) or the overall twin design (digital-twin-architecture)."
license: MIT
compatibility: "Scripts need uv and Python 3.10+; dependencies install on first run."
---

# IoT and BMS integration

## 1. Inventory the sources

| Source | Typical protocol | Data |
|---|---|---|
| BMS / BAS | BACnet/IP, BACnet MS/TP, BACnet/SC, Modbus, vendor APIs | HVAC points: temperatures, setpoints, status, alarms |
| Legacy controls | LonWorks (LonTalk, ISO/IEC 14908), often via a LON/IP or LON-to-BACnet gateway | Older HVAC and lighting controllers |
| Energy meters | Modbus, M-Bus, pulse, utility APIs | kWh, kW, water and gas volume |
| Lighting, blinds | DALI, KNX | Status, occupancy, lux |
| Wireless IoT sensors | LoRaWAN, Zigbee, BLE, Wi-Fi via gateway, MQTT | IAQ, occupancy, temperature, leaks |
| Industrial plant | OPC UA, Modbus | Plant status and analogues |
| Access, booking, CMMS | REST APIs | Occupancy, bookings, work orders |

For each: owner, number of points, protocol, polling or event, sample rate, and
whether read-only access is possible.

## 2. Architecture

* Read data through **gateways or edge devices** on the OT network, which publish to the
  platform (MQTT or HTTPS) outbound only. Never open BMS controllers to the internet.
* Prefer read-only. Write-back (setpoints, commands) needs the BMS contractor's
  agreement, limits and audit logs.
* Buffer at the edge, so network outages do not lose data.

## 3. Point mapping

* Get the BMS point list (name, description, units, object type and id).
* Parse names into **equipment, location and point type** using the naming convention;
  where the convention is broken, map by hand and fix the convention for new points:

  ```bash
  uv run scripts/bms_points.py points.csv --pattern "^(?P<equip>[A-Z]+-?\d+)_(?P<point>[A-Z]+)$" \
      --point-map point_types.csv -o mapping.csv
  ```

  The script applies the regex (named groups `equip`, `point`, optional `space`) to the
  `name` column, maps the point code to a point type with `--point-map`
  (`code,point_type`, e.g. `SAT,Supply_Air_Temperature_Sensor`), writes the mapping CSV
  and lists unparsed names and unknown codes (exit code 1). Matching is case-sensitive;
  `--ignore-case` accepts `ahu01_sat` for `AHU01` and `SAT` when the BMS mixes cases.
* Link each point to its asset (asset tag, IFC GlobalId) and space; store the mapping in
  the semantic model (`brick-haystack`).
* For new sensors, plan placement in the model (space, height, away from sun and
  diffusers), and record each sensor as an element with its device id.

## 4. Data quality

| Problem | Check |
|---|---|
| Units | Explicit units per point; convert at ingestion (°F/°C, kW/W) |
| Timestamps | UTC with time zone stored; clock drift on devices |
| Gaps and flat lines | Alert on missing data and stuck values |
| Outliers | Physical range checks (a room at 80 °C is a sensor fault) |
| Change of value vs interval | Know the logging method before computing averages |

Publish a data-quality dashboard; analytics on bad data give confident wrong answers.

## 5. Storage and access

Timeseries database or the platform's historian, with retention by use (raw for months,
aggregates for years). Expose data through APIs keyed by point id, which the semantic
model links to assets and spaces.

## 6. Security

* Network segregation (OT separate from IT and guest), firewall rules per gateway,
  unique credentials, encrypted connections, firmware updates, an asset inventory of
  connected devices. Follow IEC 62443 guidance and the owner's IT security policy.
* Classic BACnet/IP and MS/TP have no encryption or authentication. **BACnet/SC**
  (Secure Connect, added to ASHRAE 135 by Addendum bj and part of 135-2020) carries BACnet
  over TLS-secured WebSockets through a hub with device certificates. Specify it for new
  IP networks and gateways, and plan certificate management with the owner's IT team.
* LonWorks and Modbus are also unauthenticated: keep them behind the gateway.
* Occupancy and badge data are personal data: minimise, aggregate and follow privacy
  law.

## Pitfalls

* Local timestamps without an offset repeat or skip an hour at daylight-saving changes:
  store UTC and the time zone.
* Averaging change-of-value logs as if they were interval samples weights the busy hours:
  resample to a fixed interval first.
* Polling many points fast over BACnet MS/TP (a slow serial bus) through a gateway can
  load the trunk and the controllers: agree the poll rates with the BMS contractor.
* A gateway that repeats the last value while a device is offline looks like valid data:
  alert on flat lines as well as on gaps.
