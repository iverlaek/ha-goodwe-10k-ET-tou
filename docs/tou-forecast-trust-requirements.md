# TOU planner: forecast-aware optimum requirements

**Date:** 2026-11-29  
**Status:** draft — captured before implementation; decisions and remaining details are at the bottom.

## Scope

- Applies to the `goodwe_tou` planner card and optimizer.
- `.20.112` remains the driving/writable HA instance. `.55.112` remains passive and must not write the inverter.
- Existing safety rules still apply: charging stays off until explicitly changed, only one manager writes the inverter, and every write is validated read → write → validated read with `✓ ✓ ✓` on success.

## Next-iteration note — 2026-11-30

Implemented in **v2.29** (items 1–8 below): brand logo/icon recoloured with a red → 30%-red gradient; activity log text selectable, larger and fully localized; overlap validation added on the backend (and the schema still accepts optional `mode`/`enabled`); “Calculate optimal prices” kept preview-only; today’s blank rows default to the current 15-minute block; the “Akkoord” checkbox removed, an optional remark popup asked after a changed optimized Apply, and remarks stored via `goodwe_tou.log_reason`; decision snapshots exposed on the plan sensor and readable through `goodwe_tou.get_decisions` for replay, including the chosen forecast source; the optimized Apply button loses its blue state on click, shows *writing → validating*, then disappears.

1. **GoodWe logo color.** The Goodwe Time-Of-Use optimiser logo should use the red GoodWe logo, with a color gradient from red to 30% red (not full red). Reverted in **v2.31** at the user's request: `brand/logo.png` and `brand/icon.png` are back to their original pre-v2.29 files.
2. **Log card usability.** Log text must be selectable/copyable (fix CSS/interaction blocking selection). Log font size should be slightly larger. The last two log remarks currently appear in English; they must follow the active/Dutch UI language.
3. **TOU tab apply bug.** Blue “Toepassen” on the TOU tab reports `not a valid windows [0] mode`; investigate/fix payload or validation. Local schema fix applied (accept optional `mode`/`enabled` in `set_windows`), not committed/deployed.
4. **Calculate optimal prices must not write.** “Calculate optimal prices” should only compute/preview; it must not write to the inverter. Verify auto-recalc/manual apply separation so “write to inverter” remains meaningful.
5. **Activate window defaults (today).** When activating a planning row on the Today tab, default start = current time rounded down to current 15-minute block, end = end of that 15-minute block; user can adjust. On Apply, validate and reject overlapping windows.
6. **Deviation reason UX.** Remove “Akkoord” checkbox; reason is optional. Replace “Reden voor afwijzing” with “Reden voor afwijking van het geprogrammeerde optimum, we gebruiken dit zodat we het algoritme kunnen verbeteren”. Show reason input only when schedule differs from programmed optimum; prefer popup after changed Apply to collect remark.
7. **Prediction/algorithm logging & influencers.** Call weather forecasts and other predictions “influencers” (they influence energy usage/costs). Keep a history of all influencer values so a modified calculation can be replayed. Maintain a list of all entities used for decisions and store their values in the same history data. Log prices/spread, SOC/available kWh, load profile assumptions, solar/weather influencers, forecast trust, planned vs actual actions, battery cost/RTE, and user overrides. Treat weather/radar as soft guidance; spread size changes decision value; avoid calculations that beautify a bad battery/solar investment.
8. **Apply optimized button UX.** In TOU planning, when clicking the blue “accept/apply settings” optimized button, it stays blue too long until disappearing. Change so blue state clears immediately on click; button text becomes “writing to inverter”, then “validating on inverter”; when validated, button disappears.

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
- **Superseded 2026-11-29:** the 15-minute recalculation must also write to the inverter, but only when the local “block write to inverter” setting is off. See the next-iteration note below; the read → write → validated read check, single-manager rule, charging-off rule and readable deviation logging still apply.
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

- `goodwe_tou.calculate_cheapest_hours` already returns a preview and does not write; `goodwe_tou.set_cheapest_hours` is the verified write path. Keep that split for “manual apply only after preview”. **Superseded 2026-11-29:** the 15-minute recalculation must now use the same validated write path, gated by the block-write setting; see the next-iteration note.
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
6. Writes stay manual after preview; automatic 15-minute writes are later. Every deviation must be logged with a readable reason. **Superseded 2026-11-29:** see the next-iteration note — automatic 15-minute writes are required when the block-write setting is off.
7. Markers cover charge source only: purple grid, green solar, neutral otherwise.

## Remaining implementation detail

- Solcast currently exists on `.55` but not `.20`. Decide whether to install/configure Solcast on `.20` or read the `.55` Solcast values read-only over HA's API before the scoring work starts.
- The authoritative price entity for the availability gate still needs to be fixed in code: `sensor.goodwe_time_of_use_stroomprijzen` already carries quarter-hour slots, while Akkerv5/Tibber/ENTSO-e/Nordpool entities are also present.

## Dashboard layout and settings — 2026-11-29 (v2.19)

The dashboard has six tabs, down from nine: `planning`, `tou`, `instellingen`, `goodwe-tou-diagnostics`, `weer-radar`, `accu`. `herberekening` merged into `instellingen`, `logboek` into `goodwe-tou-diagnostics`, and `meteogram` into `weer-radar`; each merged pair now sits in two columns. Planning stays first and TOU second; diagnostics keeps its title and path. All edits go through the WebSocket `lovelace/config/save` flow with a rollback JSON first.

The editable planner conditions (`export_min_spread`, `battery_cost`, `rte`, `max_charge_power`) live in config-entry options. `goodwe_tou.apply_settings` writes them there; a reload or reinstall keeps them. The legacy `goodwe_tou_settings_*` store is no longer read by the integration. The saved battery cost of `0.02` €/kWh (2 ct) and `0.90` RTE were restored into the options after the v2.18 Marketplace install showed defaults.

## TOU status and tab merge — 2026-11-29 (v2.20)

The `tou` tab's status markdown now includes staged windows from `sensor.goodwe_time_of_use_plan.tomorrow.windows` when the inverter itself has no windows applied, deduplicating against applied windows and marking staged ones `(gepland)`. The tab is split into two columns: status/cost/battery SOC on the left, TOU calendar/power/log shortcut on the right. The `accu` tab was folded into `tou`, leaving five tabs: `planning`, `tou`, `instellingen`, `goodwe-tou-diagnostics`, `weer-radar`. The stale log shortcut now points at `goodwe-tou-diagnostics`. On `planning`, the `custom:apexcharts-card` moved out of the solar-forecast row into its own column directly beside `custom:goodwe-tou-profile-card`.

## Language consistency — 2026-11-29 (v2.21)

Dutch UI text no longer falls back to English in the planner: the auto-recalc button, the optimized-settings button and the “programmed” state are Dutch. The `write to inverter` / `write is blocked` button texts, the `24 hour self consumption mode` fallback and the inverter-unavailable warning stay in English because those are fixed contracts. The settings tab buttons and their markdown now say `Instellingen toepassen` / `Standaardwaarden`, and the TOU log shortcut says `Toon logboek`.

## System configuration settings — 2026-11-30 (v2.22)

The `Instellingen` tab now exposes system configuration: inverter count and per-inverter max charge/discharge kW; battery count, per-battery capacity kWh, per-battery max charge/discharge kW, chemistry (LFP/NMC/NCA/LTO), coupling (shared/separate), and phase count. Defaults: 1 inverter, 7 kW charge/discharge per inverter, 3 batteries, 10 kWh / 7 kW charge/discharge per battery, LFP, coupled on one 3-phase connection. Settings stage like existing conditions and are written only on `Instellingen toepassen`; `Standaardwaarden` restores defaults. Planner effective capacity is `battery_count * battery_capacity_kwh`; effective charge/discharge power is `min(inverter_count * inverter_kw, battery_count * battery_kw)`. Chemistry/coupling/phases are stored for configuration and future charge-curve/connection-limit modeling.

## Deployment rule — from 2026-11-29

After every update to `.20.112`, restart Home Assistant before calling the deployment done. Wait for it to come back, then re-check the update entity, saved options, dashboard views/resources and the staged plan before reporting success. Do not restart after a documentation-only change; that is not an update.

## Next-iteration note — 2026-11-29

Every iteration must ship as a new version: bump the manifest and cards from `2.2.0` to `2.3`, deploy to `.20.112`, verify, and publish a release. Do not change an already-deployed version in place. **Drop the last digit from now on:** use two-part versions `2.3` / `v2.3` in the manifest, `CARD_VERSION`, resource cache-bust URLs, tag and release title — not `2.3.0` / `v2.3.0`.

1. **Auto recalc writes, unless blocked.** Add a per-HA-instance **block write to inverter** setting. With it off, the 15-minute recalculation registers its optimum on the inverter through the validated read → write → validated read path (`✓ ✓ ✓`). With it on, no writes happen at all — neither auto recalc nor the manual write button — and the write button shows the exact text `write is blocked` instead of `write to inverter`. This lets the user choose the single writer (for example `.20` unblocked, `.55` blocked) and prevents two HA instances writing at once. Charging stays off, deviations stay logged, and the old “manual apply only after preview” decision is superseded.
2. **Proxy write allow-list.** Add a configurable option to the `ha_inverter_proxy` server for the IP address(es) allowed to write. If more than one address is entered, generate a warning that multiple write clients are configured; do not silently accept multiple writers. This is the server-side guard and complements the block-write setting above.
3. **Accepted.** The previous explanation stands: until item 1 is implemented, auto recalc still does not write; `.55.112` stays passive; and `capacity_kwh` is nominal (`30` for a 3 × 10 kWh pack with a 20% floor = 24 kWh usable).
4. **Instellingen button size.** The earlier 75%-of-current target is still too big. Reduce the two blue buttons (**Apply settings** and **revert settings**) much further — target about 25% of their current rendered size — while keeping them tappable; if that is too small to tap, use the smallest tappable size. Labels/actions stay as specified, including `write is blocked` when writes are blocked.
5. **Log tab order.** Move the `logboek` (**Show log**) tab to the last position on `.20.112`, after `planning`. Current order is `tou, instellingen, goodwe-tou-diagnostics, weer-radar, zon-vertrouwen, logboek, meteogram, accu, herberekening, planning`; target order, with items 6 and 7 applied, is `tou, planning, instellingen, goodwe-tou-diagnostics, weer-radar, meteogram, accu, herberekening, logboek`. Save via the WebSocket `lovelace/config/save` flow with a rollback JSON first.
6. **Combine Zon & vertrouwen with Weer & radar.** Merge the `zon-vertrouwen` tab's solar and trust/accuracy cards into the `weer-radar` tab and remove the separate `zon-vertrouwen` view. Keep the existing Buienradar card there; the result is one tab with path `weer-radar`. This is why the target order in item 5 no longer lists `zon-vertrouwen`.
7. **Planning tab position.** Make `planning` the second tab, immediately after `tou`. This supersedes the earlier instruction that `Instellingen` was the second tab; `instellingen` moves to third. Item 5's target order already reflects this.
8. **Pause windows and no-window fallback.** The inverter has charge and discharge but no pause. When the battery must not drain and its energy is needed later (usually when solar is insufficient), the optimizer may use a 1% trickle charge as a pause. It is labelled `pause` (`pauze`) in the planner, overview and log — never `charging` — and the house buys the power it needs straight from the grid. A pause is allowed at expensive hours only to protect energy needed later; real charging still avoids the most expensive hours. When the optimizer produces no planned window at all, switch the inverter to general mode (self consumption) instead of leaving an empty/all-off TOU schedule, and show the exact message `24 hour self consumption mode` in the plan/message shown to the user. The battery then covers the house load, avoiding expensive grid purchases. This applies to manual apply, auto recalc and the midnight swap, but still respects the block-write setting: if writes are blocked, show the message without writing.
9. **Instellingen layout.** Put the explanation markdown on the **right** and the **Condities** entities card on the **left** of the page. Move the two blue buttons out of their separate right-hand card and directly below the conditions, inside that same left card/column area (beneath the four entity rows).
10. **Price-source fallback.** Clicking **Calculate optimal prices** currently shows `the tibber prices have not been published`, which is wrong while ENTSO-e prices are available. If the Tibber integration is missing, unavailable, or has no prices, fall back automatically to the ENTSO-e price entity (for example `sensor.average_electricity_price`, exposed as `sensor.goodwe_time_of_use_stroomprijzen`) and calculate normally. Only show a not-published message when no usable price source exists. This relates to the authoritative price-entity note above.
11. **Planning price chart.** The planning chart must include tomorrow's prices whenever they are published. The previous chart stopped at the end of the selected calendar day even though the next 24 hours of prices were already available. Tomorrow's slots remain labelled *predicted*, never *defined*.
12. **Two four-slot plan columns.** Planning shows two side-by-side columns: one for today and one for tomorrow, each holding four editable time slots with its own price view. At 23:59 the tomorrow plan is automatically written to the inverter through the validated read → write → validated read path (`✓ ✓ ✓`), respecting the block-write setting and the general/no-window fallback. After midnight that plan becomes today's plan and a fresh tomorrow column is ready to calculate.

## Next-iteration note — 2026-11-29 (v2.8)

1. **The two schedules sit in one full-width panel.** Make the planning card twice as wide (full width of the two-column dashboard section) and style today/tomorrow as two card-like columns side by side, like a horizontal stack. Item 11 was only half done in v2.7: the weekday wrap put tomorrow's chart on the same weekday last week, so tomorrow showed no prices. Each column must plot its own day's quarter-hour slots, with tomorrow still labelled *predicted*.
2. **Charge before the morning peak.** The 1% trickle "hold" won over real charging and was shown as `pauze`; remove it from the optimizer. When tomorrow's 05:00–11:00 prices are at least the battery-cost adder above the night before, charge in the cheapest pre-05:00 block and leave 05:00–11:00 to self consumption. The euro simulation alone rejected this because €0.18 night + 5 ct wear and 85% RTE is close to the €0.25–0.29 morning; the peak-avoidance rule takes precedence.
3. **Fourth battery mode.** There are four modes, not three: charge, discharge, manual 1% pause, and **self consumption** (zero power / general mode). The planner lets the user cycle to self consumption; the house then covers its load from solar and battery. The house load is the average of the last 10 days at the same quarter hour (`DEFAULT_PROFILE_DAYS = 10`, from the measured consumption profile).

## Next-iteration note — 2026-11-29 (v2.9)

1. **Remove schedule button.** Add `button.goodwe_time_of_use_remove_schedule` for a one-tap manual handoff. It pauses auto-recalc, empties tomorrow's staged plan so the 23:59 swap cannot re-arm it, and writes four empty windows through the validated path. Empty windows also set `work_mode = 0` (general), so the battery covers the house. The button must respect block-write and log `24 hour self consumption mode`.
2. **Algorithm review is next.** After the button ships, investigate why the optimizer kept choosing a 1% hold / pre-05:00 charge while the battery had enough energy for the expensive evening. The button gives a safe manual escape while the cost model is reviewed.

## Next-iteration note — 2026-11-29 (v2.14)

1. **Use a separate SOC entity, never rewrite the reported one.** The inverter's SoC is optimistic, so leave `sensor.battery_state_of_charge` as reported. A helper, `sensor.goodwe_effective_soc`, applies `reported - 30` (clamped 0–70) and the integration's `soc_entity` option points at it. With `min_soc: 0`, reported 30% is empty and reported 57% is 27% of the nominal 30 kWh, i.e. 8.1 kWh. The dashboard's planning cards use the helper too; the raw sensor stays visible in the history graph labelled as reported.
2. **Charge 00:00–06:00, not a sized cheap block.** When tomorrow's 05:00–11:00 prices clear the battery-cost adder over the night before, use a fixed midnight-to-06:00 charge window even if a shorter cheap block wins the euro simulation. The last 20% of the charge curve is slow; six hours at 7 kW gives time to finish, and the house adds ~1.5 kW to the meter during charging (8.5 kW total). Continuing to draw grid power after the battery is full is acceptable because those are still cheap hours.
3. **Show the daily saving on the TOU panel.** A top card compares today and this month: grid import cost versus the measured house load priced at all-in Tibber rates as if there were no battery, with export earnings in their own column. Savings are the no-battery cost minus import plus export earnings; the cost column itself stays import-only. Tibber's Dutch 2026 net-metering rule pays exports at the same all-in price as imports, minus a €0.0248/kWh sales fee. The fee is removed from 2027, when exports will be paid at the wholesale price.
