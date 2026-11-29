# TOU planner: forecast-aware optimum requirements

**Date:** 2026-11-29  
**Status:** draft — captured before implementation; decisions and remaining details are at the bottom.

## Scope

- Applies to the `goodwe_tou` planner card and optimizer.
- `.20.112` remains the driving/writable HA instance. `.55.112` remains passive and must not write the inverter.
- Existing safety rules still apply: charging stays off until explicitly changed, only one manager writes the inverter, and every write is validated read → write → validated read with `✓ ✓ ✓` on success.

## Decisions confirmed 2026-11-29

- **Hosts:** `.20.112` only for the algorithm, writes and tabs. `.55.112` stays passive/read-only; the `20.55` note was a typo.
- **Radar:** use the existing `custom:weather-radar-card` already present on the dashboard; do not install a Buienradar integration. Exact card config:

  ```yaml
  type: custom:weather-radar-card
  card_title: Buienradar
  zoom_level: 9
  show_zoom: true
  show_recenter: true
  show_marker: true
  square_map: false
  show_scale: true
  show_range: false
  show_playback: true
  ```

- **Weather / meteogram:** the existing Meteogram card on `/goodwe-tou/tou` is configured with `entity_id: weather.forecast_home`. Its code calls HA `weather.get_forecasts` for that entity; the entity attribution is Met.no. So the card and the hourly forecast are the same forecast source, not two sources, and must not be double-counted. Use that hourly forecast as the machine-readable weather input; do not scrape the card. Card coordinates are `51.3289979, 6.0077388`, altitude `20`. The card's unused fallback would fetch MET.no directly from `https://aa015h6buqvih86i1.api.met.no/weatherapi/locationforecast/2.0/complete` using those coordinates.
- **Trust sources:** score MET.no (`weather.forecast_home`) for cloud/sunshine/rain accuracy, plus Solcast and `forecast_solar` for solar production. The Meteogram card itself is only a view of MET.no, so it is not an additional trust source.
- **Price labels:** today's slots are *defined*; tomorrow stays *predicted* even after it appears between 13:00 and 15:00.
- **Trust metric:** weighted MAE blend per source, weighting recent days and solar-relevant hours more heavily.
- **Solar sources:** score both Solcast and `forecast_solar`; trust decides which one the optimizer uses.
- **Writes:** for now, manual apply only after a preview. The 15-minute recalculation stays a preview/toggle; automatic writes are a later change. Every deviation from the plan must be logged with a human-readable reason, e.g. “house consumed more than expected” or “predicted sunshine did not reach the house”.
- **Chart markers:** charge source only — purple = grid charge, green = solar charge, neutral = no charge or discharge. The target is the planner's whole-day `.band` bar, which already has the small vertical current-time line on today.

## UI requirements

1. The charge-planning timeline gets a small indicator on every 15-minute step inside the current horizontal schedule bar.
2. The indicator is **purple** when energy in that slot is charged from the grid.
3. The indicator is **green** when energy in that slot is charged from solar.
4. The current time stays visible as a small vertical line on that same bar.
5. Forecast metrics, accuracy percentages and trust graphs go on separate dashboard tab(s), not on the main TOU planning view.

## Optimum-calculation requirements

The user's numbering is kept, including the missing step 6.

1. **Baseline:** read the current TOU settings/window values from the inverter before calculating; keep that as the baseline for comparison.
2. **Prices:** read current prices. Tomorrow's prices are only available between about 13:00 and 15:00 local time. Until then, tomorrow must be shown as *not available yet*. Once available, today is *defined* and tomorrow remains *predicted*.
3. **Weather:** get the hourly forecast from `weather.forecast_home` — the same source the Meteogram card renders — and extract cloud coverage, sunshine/UV and precipitation that hinder solar production. Available hourly fields include `condition`, `datetime`, `cloud_coverage`, `uv_index`, `temperature`, `precipitation` and `humidity`.
4. **Radar:** show the existing `custom:weather-radar-card` Buienradar chart on its own tab and use its rain picture as an input/scenario note. The card already uses the HA location; observed locations are `.20` `51.3260645, 6.0036449` and `.55` `51.3261006, 6.0037327`.
5. **Solar:** get the solar production forecast.
7. **Deviation:** calculate the deviation of the latest forecast metrics against HA-stored actual values over roughly the last 10 days.
8. **Accuracy:** show a percentage indicating how good or bad each forecast was compared with actual values.
9. **Layout:** put the metrics and calculations for each forecast on their own dashboard tab(s) so the main dashboard is not cluttered.
10. **Scenario choice:** let the algorithm decide which forecast scenario is most trustworthy, and normally use the most trustworthy calculation to adjust the TOU schedule and find the cheapest price for that day.
11. **Daily trust refresh:** recalculate trustworthiness every day.
12. **Trust graphs:** in each forecast tab, show a graph of that source's trustworthiness compared with the stored HA values.

## Observed data sources

| Need | `.20.112` | `.55.112` |
|---|---|---|
| TOU price slots | `sensor.goodwe_time_of_use_stroomprijzen` currently has 96 quarter-hour slots for today only; `sensor.akkerv5_electricity_price` | `sensor.akkerv5_current_electricity_price`, `sensor.akkerv5_tomorrow_s_lowest_price` etc. are currently `unknown` |
| Weather / cloud / sunshine | `weather.forecast_home` is Met.no: current `cloud_coverage` plus hourly forecast via `weather.get_forecasts`; this backs the existing Meteogram card | `weather.home`, `weather.openweathermap`, `sensor.openweathermap_cloud_coverage` |
| Solar forecast | `forecast_solar` entry `Enphase Zuid`; `sensor.energy_production_today`, `_today_remaining`, `_tomorrow`, `_current_hour`, `_next_hour` | `forecast_solar` entries `Tuinhuis-8340Wp` and `Enphase 11640`; Solcast sensors including `sensor.solcast_pv_forecast_forecast_today/_tomorrow` with `detailedHourly`; extra `energy_production_*_2`, `_3` series |
| Radar | No Buienradar integration; use existing `custom:weather-radar-card` | No Buienradar integration; same card available; `pirateweather` is in `setup_error` |
| Existing planner | `goodwe_tou` loaded, planner card deployed | `goodwe_tou` not loaded; card file stored only |

## Implementation notes from the current code

- `goodwe_tou.calculate_cheapest_hours` already returns a preview and does not write; `goodwe_tou.set_cheapest_hours` is the verified write path. Keep that split for “manual apply only after preview”.
- `_price_slots` already understands `prices`, `prices_today + prices_tomorrow`, and `raw_today + raw_tomorrow`. The new work is the 13:00–15:00 availability gate and the defined/predicted label, not a new price parser.
- `_weather_now()` currently reads only temperature, humidity and wind speed. `cloud_coverage` is available on the weather entity but unused; `weather.get_forecasts` supplies the hourly cloud/UV/precipitation series the Meteogram card shows. That is the hook for the meteo input.
- The optimizer's PV input is a note/discount only (`pv_entity × pv_factor`). Rain, radar and forecast scoring do not exist yet and must be added as new inputs.
- The planner card's `.band` already draws the 24-hour bar and the small vertical now line. The 15-minute source markers belong there, not on each draggable window row.
- Pre-work reconciliation needed: `select.py` imports `CONSTANT_RETURN_MODES` that is not defined in `const.py`; planner JS references `number.export_min_spread`, `number.battery_cost`, `number.max_charge_power` and `switch.dynamic_charge` that the Python integration does not create; `battery_cost` is passed to `calculate_cheapest_hours` but is absent from `SERVICE_SET_CHEAPEST_HOURS_SCHEMA`.

## Acceptance criteria

- Before ~13:00 local, tomorrow has no usable price values in the UI or the optimizer.
- The baseline read from the inverter is visible in the calculation/compare output and in the activity log.
- Each forecast source has a stored accuracy/trust score and a graph on its own tab.
- The chosen scenario and its reason are logged with the plan.
- The main TOU view only gains the 15-minute charge-source indicators; the heavy diagnostics stay on separate tabs.
- No inverter writes from `.55`, and charging remains off unless the user explicitly changes that rule.

## Resolved questions

1. `20.55` was a typo: this work is on `.20.112` only.
2. Use the existing `custom:weather-radar-card`; no Buienradar integration install is needed.
3. Tomorrow stays *predicted* after it appears; only today is *defined*.
4. Trust is a weighted MAE blend, with recent days and solar-relevant hours weighted more heavily.
5. Score both Solcast and `forecast_solar`; let trust pick the better source.
6. Writes stay manual after preview; automatic 15-minute writes are later. Every deviation must be logged with a readable reason.
7. Markers cover charge source only: purple grid, green solar, neutral otherwise.

## Remaining implementation detail

- Solcast currently exists on `.55` but not `.20`. Decide whether to install/configure Solcast on `.20` or read the `.55` Solcast values read-only over HA's API before the scoring work starts.
- The authoritative price entity for the availability gate still needs to be fixed in code: `sensor.goodwe_time_of_use_stroomprijzen` already carries quarter-hour slots, while Akkerv5/Tibber/ENTSO-e/Nordpool entities are also present.
