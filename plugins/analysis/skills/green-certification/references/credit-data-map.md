# Credit areas and BIM data sources

Generic map from the credit areas most rating systems share to the BIM data that supports
them. Credit names, codes and thresholds differ by system and version: take them from the
reference guide of the version the project registers under, and record them in the
tracker ([../templates/credit-tracker.csv](../templates/credit-tracker.csv)).

| Credit area | Typical measures | BIM data |
|---|---|---|
| Energy | Window-to-wall ratio, shading, roof and wall insulation, glazing, lighting power, HVAC efficiency, energy model result | Facade and glazing areas per orientation (`gbxml_check.py` in `energy-modeling`), constructions and U-values on wall and roof types, lighting power from fixture schedules |
| Water | Fixture flow rates, rainwater and grey water reuse, irrigation | Plumbing fixture schedule with flow rate per type; landscape irrigation areas |
| Materials and embodied carbon | Whole-building LCA, EPDs, recycled and regional content, reuse | Material per type and quantities by element class (`quantity-takeoff`, `embodied-carbon`); EPD references and recycled content as type properties |
| Site and ecology | Green, permeable and hardscape areas, heat island, parking | Site model areas by surface type |
| Indoor environment | Daylight, views, ventilation rates, acoustics, materials emissions | Room schedules (areas, occupancy, ventilation rates), daylight and view studies (`daylight-solar`) |
| Waste, management, community | Construction waste plan, commissioning, operations | Mostly documents, not model data |

## EDGE specifics

EDGE certifies at least 20 % predicted savings against a local baseline in each of energy,
water and materials, entered in the EDGE app; measure groups are energy (EEM), water (WEM)
and materials (MEM). Since version 3 the materials indicator is embodied carbon (earlier
versions used embodied energy). EDGE v4 was presented in August 2026; which version a new
project registers under, and any change to the materials method, is unverified: check the
EDGE site before planning credits. Last verified: 2026-12 (edgebuildings.com webinar page).
