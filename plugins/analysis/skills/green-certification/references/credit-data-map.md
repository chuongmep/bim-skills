# Credit areas and BIM data sources (EDGE, LOTUS)

Category names below are from memory of the current manuals and are **unverified**: check
the credit list and codes in the edition the project registers under before using them in
a tracker ([../templates/credit-tracker.csv](../templates/credit-tracker.csv)).

## EDGE (version 3, EDGE app)

EDGE certifies at least 20 % predicted savings against a local baseline in each of
energy, water and materials. Since version 3 the materials indicator is embodied carbon
(earlier versions used embodied energy); the Version 3 Material Measures guide Rev 1
applies from 1 January 2025.

| Measure group | BIM data |
|---|---|
| Energy (EEM): window-to-wall ratio, shading, roof and wall insulation, glazing, lighting, HVAC efficiency | Facade areas and glazing per orientation (`gbxml_check.py` in `energy-modeling`), construction types and U-values on wall/roof types, lighting power from fixture schedules |
| Water (WEM): fixture flow rates, rainwater and grey water | Plumbing fixture schedule with flow rate per type |
| Materials (MEM): floor slabs, roof, walls, windows, insulation | Material per type and quantities by element class (`quantity-takeoff`, `embodied-carbon`) |

## LOTUS (VGBC, Vietnam)

LOTUS has separate tools by building type (for example new non-residential, residential,
interiors, buildings in operation). Typical categories and BIM sources:

| Category | BIM data |
|---|---|
| Energy | Energy model and envelope data (`energy-modeling`), QCVN energy compliance results |
| Water | Fixture schedule with flow rates, landscape irrigation areas |
| Materials and resources | Material quantities, recycled and local content on types, EPD references |
| Ecology / site | Site model areas: green, permeable, hardscape |
| Waste and pollution | Construction waste plan (not from the model) |
| Health and comfort | Room schedules (areas, ventilation rates), daylight and views (`daylight-solar`) |
| Adaptation and mitigation, community, management | Mostly documents, not model data |
