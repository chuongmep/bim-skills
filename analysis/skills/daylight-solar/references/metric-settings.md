# Daylight metric settings

Summaries of the method settings, in our own words. Check each value against the edition
the project or credit cites before reporting; certification manuals can override them.
Last verified: 2026-12-17 (LEED v4.1 EQc7 and LEED v5 NC EQc2 on LEEDuser; IES LM-83-23 on the
ANSI webstore).

## Grid, height, sky and simulation per metric

| Metric | Grid | Height | Sky / data | Radiance and method notes |
|---|---|---|---|---|
| sDA300/50% and ASE1000,250h (IES LM-83; LM-83-23 is the current edition and LEED v5 cites it; LEED v4 and v4.1 cite LM-83-12. LM-83-23 reports ASE as ASEnet; how it differs from the 2012 ASE in detail is unverified: read the edition the credit cites) | at most 0.6 m (2 ft) spacing, regularly spaced over the regularly occupied floor area | 0.76 m (30 in) above floor | annual climate-based, hourly weather file (TMY/EPW) for 08:00-18:00 local standard time | ambient bounces at least 6 (`-ab 6`) for sDA; ASE counts direct sun only (`-ab 0`) with blinds open; sDA with dynamic blinds operated as LM-83 describes |
| LEED v4 daylight, option 1 | as LM-83 | as LM-83 | as LM-83 | sDA300/50% for at least 55 % (2 points) or 75 % (3 points) of the regularly occupied floor area, and ASE1000,250 at most 10 % |
| LEED v4.1 daylight, option 1 | as LM-83 | as LM-83 | as LM-83 | average sDA300/50% of the regularly occupied spaces at least 40 % (1 point), 55 % (2) or 75 % (3); a space with ASE1000,250 above 10 % needs a glare-control explanation, it is not a fail |
| LEED v5 BD+C daylight (EQc2 Occupant Experience, option Lighting Environment, path Daylight Simulation, 1-4 points) | as LM-83-23 | as LM-83-23 | as LM-83-23 | sDA300/50% per regularly occupied space (sDA150/50% allowed where there are no visual tasks); points from the sDA averaged over the total regularly occupied floor area: at least 40 % (1), 55 % (2), 65 % (3), 75 % (4); no space is excluded for ASE, but a space with ASEnet1000,250 above 20 % needs a glare-control description |
| EN 17037 daylight provision | grid derived from EN 12464-1 (cell size grows with room size), 0.5 m border excluded | 0.85 m above floor | climate-based hourly data, or daylight factor equivalent per site | target illuminance over 50 % and minimum target over 95 % of the reference plane for half of daylight hours: 300/100 lx (minimum), 500/300 lx (medium), 750/500 lx (high) for vertical windows |
| EN 17037 glare | per view point and view direction | seated eye height, about 1.2 m | annual or worst-case dates | DGP limits not exceeded for more than 5 % of occupied time: 0.45 (minimum), 0.40 (medium), 0.35 (high) |
| Daylight factor | as the code requires (often 0.5-1 m) | work plane | CIE overcast sky | static; `-ab 5` or more |
| UDI | as sDA | as sDA | annual | bands commonly 100-2000 lx (useful), below 100 (too little), above 2000 lx (too much); state the bands used |

Honeybee-Radiance recipes take a `radiance_parameters` string: check the recipe's default
against the table above (ambient bounces, ambient divisions) and raise it for reporting
runs. Record the parameters in the report.

## Result table (reporting against targets)

| Space | Floor area m² | Metric | Target | Result | Area passing | Pass |
|---|---|---|---|---|---|---|
| L2 Office open plan | 420 | sDA300/50% | at least 55 % | 61 % of grid points | 256 m² | yes |
| L2 Office open plan | 420 | ASE1000,250h | at most 10 % | 14 % | | no: add shading on the west |
| L1 Classroom 3 | 64 | EN 17037 medium | 500 lx over 50 %, 300 lx over 95 % | 50 % at 520 lx, 95 % at 240 lx | | no |

Give one row per space and metric, the floor area that passes, the design change tested
for each failure, and plans of the grid results beside the table. `https://raw.githubusercontent.com/chuongmep/bim-skills/v0.10.2/plugins/analysis/skills/daylight-solar/scripts/grid_passing.py`
computes the share of points (and area) meeting the target per space from the grid CSV.

For LEED v4.1 and v5 the score is the sDA averaged over all regularly occupied area: use
the area-weighted `TOTAL` line of the script (`--scale leed-v4.1` or `leed-v5`), not the mean
of the per-space percentages.
