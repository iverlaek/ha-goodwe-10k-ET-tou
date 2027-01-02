# Goodwe Time-Of-Use optimiser for Home Assistant

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=iverlaek&amp;repository=ha-goodwe-10k-ET-tou&amp;category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open your Home Assistant instance and open a repository inside the Home Assistant Community Store."></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=goodwe_tou"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Open your Home Assistant instance and start setting up a new integration."></a>
</p>

A small, self-contained Home Assistant custom integration that reads and writes
the four **Time-of-Use / Eco Mode** windows of a GoodWe hybrid inverter directly
over the local network — no cloud, no SEMS portal, no dependency on another
integration.

It talks the GoodWe Wi-Fi/LAN dongle protocol (Modbus/RTU over UDP port `8899`)
itself, and exposes each window as native Home Assistant entities so you can
automate them from scripts, automations and dashboards.

> Built and tested against a **GoodWe GW10K-ET** (ARM firmware 17, 8-byte TOU
> layout) with a Wi-Fi/LAN Kit 2.0 dongle. Other ET-series hybrids that use the
> same register map should work.

<p align="center">
  <a href="https://www.goodwe.com/">
    <img src="https://hrmobiles.com/wp-content/uploads/2026/09/GoodWe-GW10K-ET-PLUS.webp" alt="GoodWe GW10K-ET PLUS hybrid inverter" width="420">
  </a>
</p>


## Current status (v4.4.63)

- Release: `v4.4.63` (manifest/tag aligned).
- Planner heading layout uses a compact title with separate info text lines (description and version), preventing the title from wrapping one word per line.
- Removed duplicate "(Day Ahead)" suffixes from card titles and labels; all cards normalize legacy/cached titles such as "Planning using day-ahead electricity prices (Day Ahead)" before appending the version.
- Pause/standby windows in the schedule now show the planner's reason in the row (with a generic fallback), instead of only the kWh/cost fields that charge/discharge windows display.
- Removed the remaining automatic 1% standby/hold windows outside peak times (minimum-SOC standby and cost-hold); pauses are now created only for type-2 peak preparation. This removes the unnecessary evening standby window for tomorrow.
- Future-day fixes: simulated peaks on days ahead (0–6) now trigger peak preparation as well, and the planner card merges the integration's multi-day forecast_prices with the configured price sensor so schedules/prices for days 2–6 are shown and recalculated.
- Fixed the Test button staying highlighted after Reset: only active simulations with a factor other than 1 (or an active test temperature) keep the button highlighted; reset spans with factor 1 no longer count as active.
- Test simulation reset now keeps all configured time spans/dates but sets every multiplication factor back to 1, rebuilds the displayed and calculated prices from the untouched original price data, clears test temperature overrides, and recalculates the plan. Peak simulation already feeds both the planner calculation and the price graph.
- Replaced Test today/Test tomorrow with one Test button. In the Test modal, the date selector (days ahead 0–6) applies a time-span factor to each selected date; the factor is stored per time span, so selecting another date for the same span reuses that factor, and pressing Test again lets you define another time span/factor. Factor range stays -10 to +10 (including 0 and negatives).
- Peak simulation now supports any day ahead 0–6 and multiple test spans/factors: choose a day offset, start/end time and factor from -10 to +10 (including 0) in Test today/Test tomorrow. Each rule multiplies all quarter-hour prices in that span on that day; pressing another test adds or updates another rule, and a clear button removes all active peak simulations. Factor 1 is neutral.
- Added peak simulation to the Test today / Test tomorrow modal: choose a time span (HH:MM–HH:MM, e.g. tomorrow 18:00–22:00) and a multiplier (1–10). Every quarter-hour price in that span on the selected day is multiplied by the factor (for example the current price ×5), in both the planner calculation and the card price graph. Factor 1 leaves prices unchanged.
- Simplified two-tier planning: normal price differences stay in general mode (battery self-consumption, cheapest normal charging, no pauses). Only extreme peak times (>3× the published day/tomorrow average) are prepared: projected battery deficit before each peak is charged to 100% using the cheapest available slots before that peak, with a 1% pause only to preserve the charged energy until the peak starts. The peak itself remains unprogrammed for self-consumption. Old overlapping extra-charge, protective-charge and fixed high-price-zone rules are removed; the peak preparation is a standalone pure helper so it can be tested/reused separately.
- Charging is now optimised quarter-hour by quarter-hour instead of forcing one contiguous charge block per day, so a slightly more expensive quarter-hour inside a cheap period can be skipped. Adjacent selected quarter-hours are merged into one continuous start-to-end charge (or other same-action) window for the planner graph and inverter programming.
- Added a "Visible panels" selector to the right of the planner legend (1–7, persisted in the browser): selecting 2 shows today and tomorrow and hides the other forecast-day panels; selecting 3 also shows the day after tomorrow, and so on.
- The "Calculate cheapest hours" button is neutral by default and only highlighted blue when calculation inputs changed since the last calculation or the user edited windows/test temperatures.
- Moved "Write to inverter" into today's action row next to "Calculate cheapest hours"; removed it from the bottom actions row.
- Planner test-temperature buttons are placed side by side in their own row: Today on the left, Tomorrow on the right.
- Planner tooltip hides the "Post-saldering export adj …" line once saldering has ended and no explicit post-saldering adjustment is configured; it only shows when saldering is still active or a non-zero post-saldering adjustment applies.
- Planner cost tooltips are tax-year aware: the "This year" line shows the tariff active now (for example 2027 after the 2027-01-01 switchover), and the "Next year" line is only shown when a tax profile file exists for the next calendar year (for example nl_2028.yaml). Without such a file the stale "Next year (from 2027)" line is omitted.
- Adaptive extra safety margin: base minimum SOC reserve + a hard extra margin that is raised automatically to the SOC level of a low-voltage cell alarm (e.g. 20+3% extra safety margin at an alarm at 23% SOC). It is stored in the integration options (persistent across Home Assistant restarts), visible/editable on the settings page with clear explanations, recorded in the activity/HA log, and included in planning logs whenever it is non-zero.
- Energy-cost graph: BMS SOC and adjusted SOC are both drawn (including the forecast projection) with a shaded band between the two lines; actual load now uses measured 5-minute statistics for elapsed hours.
- Manual/manual-until-tomorrow schedules now persist across reboot: manual mode never writes or recomputes over the stored plan, stale rolling slot schedules are cleared when a manual window set is applied/loaded, and plan/schedule saves are flushed immediately on apply/mode change.
- On startup the inverter registers are the source of truth for a manual schedule: the displayed today/tomorrow windows are rebuilt from the inverter, and startup price updates no longer recompute over a manual plan.
- The stored plan now always keeps `auto_replan_enabled`; loading a manual-mode plan without that flag no longer silently switches back to Auto mode.
- Reduced BMS notification spam: fast-cell-drop warnings only apply near the low-voltage knee (≤3.30 V), mobile notifications are sent only once per new warning episode (30-minute cooldown) and critical escalations, and clearing the warning also clears the mobile notification tag.
- Demo forced-block start time now uses today's date at the requested time (even if that time just passed) instead of rolling to tomorrow.
- Cell-balancing charge now follows the normal routine power cap (configured charge-control cap, currently 70%) instead of being forced at 100%.
- Cell-balancing block now charges with a conservative duration so it actually reaches 100%, then holds for exactly 4 hours (no longer until day end).
- Added a display-only demo service (`goodwe_tou.set_cell_balance_demo`) to show the cyan fixed cell-balancing block as if the warning started yesterday, without writing to the inverter.
- Cell under-voltage protection: warning to mobile-app users and screen; forced block holds standby until the price is below that day's average −10%, charges to 100%, then holds 4 hours for balancing. The block is cyan (`#34d5eb`), locked against shortening/editing in Auto, shiftable as a whole in manual mode M/M1, and re-applied as a fixed block when Auto is restored.
- Peak times: when a published day-ahead price exceeds 3× the published average, the planner prepares the battery by charging to 100% at the cheapest available moments before the peak and holding it until the peak; the event is recorded in the activity log, HA log, persistent notification and plan notes/reasons.
- After the forced cell-balancing charge finishes, a 1% charge hold window now runs until the end of that day so ECO/TOU does not fall back to self-consumption and drain the freshly balanced battery during low/moderate-price hours.
- Marked forced cell-balancing charge windows in the planner with “Balancing needed, forced charging” and capped their displayed charge energy/cost by the actual room left in the battery (no more >60 kWh estimates for a 30 kWh pack).
- Added early BMS/cell warnings (`cel laag`, `CELL inbalans`, snelle celdaling, BMS-beveiliging/verlaagde ontlaadlimiet) with a visible planner badge, persistent notification and log entries (activity log + Home Assistant log). Fast cell sag is detected from recent lowest-cell voltage history.
- When a cell warning/protection is active, the planner now waits for moderate prices (does not charge during the expensive peak), holds the battery on reserve, then charges continuously to 100% for a long block including extra BMS balancing time.
- Made the watched SOC cell-health aware: the planner now honors the configured SOC entity again and derates its SOC when cell voltage/spread signals weak cells or when the BMS sets the discharge limit to 0 A (protection mode). It treats such a battery as nearly empty instead of trusting an optimistic BMS SOC, and no longer rewrites the configured minimum SOC.
- Moved today's battery cell info (temperature and min/max cell voltage) next to the planner legend, so today's and tomorrow's graphs start at the same height.
- Fixed the `goodwe_tou.set_min_soc` service handler to use the coordinator's `config_entry` (the old attribute caused a 500 error), allowing the auto-adjusted minimum SOC to be restored.
- Restored the predicted SOC line and SOC % axis on tomorrow's planner graph (today still has the actual+predicted line and battery status). Future d2–d6 panels remain free of battery info.
- Fixed the early low-cell guard/auto danger-zone: the default LFP low-cell threshold is now 3000 mV (old stored 3150 mV is migrated), so a momentary 3.14 V dip while 8+ kWh remains above minimum SOC no longer changes min_soc or disables automatic recalculation.
- Removed the second “adjusted SOC” line from today's planner graph; only the actual/predicted SOC line (and its safety guides) remain.
- Validated planner battery colour thresholds against history (Nov–Dec 2026): min cell voltage 2.997–3.263 V, max cell voltage 3.159–3.488 V, min temperature 5–15 °C, max temperature 15–30 °C. The low-voltage indicator now uses LFP display thresholds **warn ≤ 3.10 V / danger ≤ 3.00 V** instead of the 3.15 V automation guard, avoiding an early warning while 8+ kWh remains above minimum SOC. High thresholds remain 3.55/3.65 V; temperature cold <10 °C and hot ≥45 °C.
- Battery information is shown only on today's planner graph; future-day panels no longer show battery temperature, cell voltage, estimated SOC text, SOC axis or SOC overlay. Today's SOC popup now includes current SOC, estimated SOC, stored kWh and usable kWh above the minimum SOC.
- Planner card: the current battery SOC bar moved to the right edge of today's graph (between the SOC percentage axis and card edge) as a vertical bar; its detailed “SOC now … min SOC” text is shown as a hover/focus/click popup. Today's battery status keeps temperature and adds coloured min/max cell-voltage indicators; future panels also show the voltage indicators. LFP warning colours: low voltage warn/danger near the configured threshold (3.15 V), high warn/danger at 3.55/3.65 V; temperature cold warning below 10°C and hot warning at ≥45°C.
- Planner price graphs distinguish official day-ahead prices from predicted prices: days with published prices (today, and tomorrow once Tibber/ENTSO-e has published them) keep the blue/red price colours; days using predicted prices or the copied-today fallback are drawn grey with a subtle grey plot background.
- The planner's “Add scheme” popup now opens as a fixed popup at the clicked graph/timeline position with viewport clamping, instead of being centered over the full multi-day planner card. Clicking outside closes it.
- Added `custom:goodwe-tou-config-link-card`: a compact, automatically translated NL/EN/DE link card to Home Assistant's native GoodWe TOU integration settings. Use it instead of duplicating system/battery settings and help text in dashboard YAML.
- Card titles and language overrides reviewed across NL/EN/DE. Removed the forced English `(day ahead)` suffix, added German support to the overview card title, fixed the savings-card language override and German number format, added `language`/`title` support to the energy-cost and SOC cards, and made the energy-cost card keep its title while showing the price source/date as a subtitle. Example dashboards and visual card previews are in [`examples/`](examples/README.md).
- Fixed the diagnostics log card failing to build because its template lacked the HTML escape helper.
- Planner log now explains the house-load budget with a table per day (date, kWh, profile source), including horizon length and average kWh/day.
- Consumption profile can use a cumulative energy sensor (for example `sensor.total_load`) via hourly energy changes, ignores corrupted meter jumps, and power profiles clamp negative PV values before averaging so historical days are no longer underestimated. Profile refresh runs again after Home Assistant has finished starting.
- Historical-day profile matching now covers the full rolling 7-day horizon using daily forecast temperatures (with last-known forecast extension), instead of falling back to the current temperature for future days.
- Whole-house energy costs now include optional gas: m³ are converted to kWh with the energetic caloric value (default 9.8), gas costs are added to totals, and gas is drawn as a red line using the Home Assistant Energy gas color. Gas information is hidden when there is no gas consumption; a calendar-year check also hides gas from all graphs and totals when no gas was actually used this year, even if a gas meter entity exists. Gas is split into hot water and heating: hot-water gas is learned from the water meter in non-heating months (with correlation/R² diagnostics), heating gas is the remainder and gets its own degree-day model. Heating months are detected when the daily outdoor temperature stays at least 5 °C below the 20.5 °C comfort level for 5 consecutive days (comfort, offset and minimum days are configurable). Missing water history is estimated from average water use, and the split is shown in the planner, energy-cost and savings cards. Historical gas usage is used for passed days and a recency-weighted degree-day model over the last 30 days forecasts future gas use using recent local outdoor temperature readings; today's planner total never drops below gas already measured, and the heating model no longer uses a negative base use.
- Planner card render updates are coalesced and gated by state-change signatures, avoiding full chart rebuilds on every entity state update and making dashboard startup much faster.
- Planner card has a shared legend across all planning panels and planner-card instances to toggle price bars, house load, PV forecast, gas and SOC lines; the selection is remembered in the browser. The current battery SOC bar sits next to the legend (only for today) so it no longer overlaps the “SOC now” text; future-day panels show their estimated SOC text without a bar.
- UI translations reviewed across cards/settings: removed hardcoded English/Dutch labels, fixed Dutch/German language fallbacks, and loaded shared i18n catalogs globally.
- Planner card shows a blue “Initializing…” status while the integration loads and startup recalculation is pending, using the same style as the Calculate status.
- Startup re-planning waits for Home Assistant's started event and for configured price data (and profile if missing) before recalculating.
- Automatic re-planning runs every 15 minutes even while a Time-of-Use window is active, incorporating changed prices, SOC, forecasts and profiles.
- Planner now optimises one rolling horizon of up to 7 days × 96 quarter-hour slots (today + 6 forecast days). Tomorrow and the forecast days are views on the same plan instead of separate per-day calculations; today/tomorrow windows remain the writable/staged part.
- Planner's “To inverter” block is now a single plain-text block, and copying it writes only the selected lines as plain text without surrounding card HTML.
- Added aggressive `$$` planner mode, integration-owned monthly P1 CSV files in `/config/goodwe_tou`, and refreshed UI/translations.
- Configure forms now show descriptive help with a suggested value below every field.
- Tariff profile YAML files are loaded from private `/config/goodwe_tou_tariffs/` (the legacy `/config/www/goodwe_tou_tariffs/` path remains a fallback). The Jeroen.nl token can be entered directly in a masked field; the legacy `/config/.jeroen_token` path is still accepted as a fallback.
- Planner: profitable full-battery hold windows preserve stored energy through cheap periods for later expensive peaks; temperature-matched load prediction, manual/permanent calculation mode, 100% charge target, battery budget with standby charge windows, tomorrow-price fallback and automatic recalculation, and PV forecast with actual GoodWe history for current/past slots.
- Price sources: ENTSO-e/price entity, Tibber, EnerPrice and Jeroen.nl API; with Jeroen the planner shows a 6-day forecast horizon with planning-only charge hints (not written to the inverter).
- PV accounting: PV first offsets house load, excess PV charges the battery before export, and costs/savings use import/export prices accordingly.
- Settings: official HA integration options flow plus the bundled settings pages; cards auto-register from the integration.
- Language: follows the HA user profile; UI texts use the translation tables (`translations/*.json`, `i18n.py`, `www/goodwe-tou-i18n.js`).
- Planning screenshots below are retained from `v3.1.0` as UI reference.

## Screenshots (v3.1.0)

### Planning (belangrijkste pagina)

| EN | NL | DE |
|---|---|---|
| ![Planning EN](docs/screenshots/3.1.0/planning-en.png) | ![Planning NL](docs/screenshots/3.1.0/planning-nl.png) | ![Planning DE](docs/screenshots/3.1.0/planning-de.png) |

### Overzicht

| EN | NL | DE |
|---|---|---|
| ![TOU EN](docs/screenshots/3.1.0/tou-en-full.png) | ![TOU NL](docs/screenshots/3.1.0/tou-nl-full.png) | ![TOU DE](docs/screenshots/3.1.0/tou-de-full.png) |

## Features

- The 4 Time-of-Use windows as entities: **start time**, **stop time**, a
  **signed power** percentage (`-100` charge … `0` off … `+100` discharge) and
  **days**.
- A **Read from inverter** button that pulls the live schedule back into HA.
- An **Apply to inverter** button that writes the schedule in HA back to the
  inverter, with a read-back verification and automatic retries (the dongle is
  flaky).
- A **Set cheapest hours** button and a `goodwe_tou.set_cheapest_hours` service
  that plan the four windows from an electricity price forecast. The battery is
  charged up to the target state of charge in the cheapest hours; the forecast PV
  is a **discount** on the energy the house would otherwise buy (which is why
  charging cheaply now is worth it), not a reduction of the charge. Discharging
  happens in the most expensive hours, capped so the battery is never drained so
  early that the house has to buy expensive power later.
- An **automatic quarter-hour re-check** (`switch.goodwe_time_of_use_auto_herberekening`,
  on by default): every 15 minutes the plan is recomputed and, when it is no
  longer on the minimum-cost line, the new plan is written and the **reason** is
  logged.
- A **bundled card** (`custom:goodwe-tou-card`) — a **read-only** overview: a
  calendar of the current week (ma…zo) with the windows that run on each day, and
  below it a **battery state-of-charge graph** that shows the measured SoC for the
  last `hours_back` hours and continues with the **forecast** SoC (if the plan on
  the inverter is followed) until the end of tomorrow, with a vertical gridline
  every four hours and a hover readout of the time and SoC.
- A **power card** (`custom:goodwe-tou-power-card`) — a live *energy display*
  like the HomeWizard: one big circle whose ring is the **battery SOC** with the
  **current grid power** in the middle (**purple** while drawing from the grid,
  **green** while feeding back), and two smaller circles for the lowest/highest
  **cell temperature** and **cell voltage**.
- A **planner card** (`custom:goodwe-tou-planner-card`) with two views: a
  *now → midnight tomorrow* timeline with draggable bars at the very top, and a
  *whole-week* calendar list of the seven days. Each window has a single power
  field that sits in a **Laden** column (left) or an **Ontladen** column (right);
  clicking the empty cell moves it to the other column. Inactive windows collapse
  to one thin grey line so the active ones stand together. Tomorrow stays greyed
  out — with a warning triangle — until tomorrow's prices are known, and
  overlapping windows are impossible. *Optimale prijzen berekenen* also shows a
  **"Waarom deze tijden"** section: the reason behind every charge and discharge
  window.
- An **aggressive `$$` planner mode** that uses the same inputs but plans with a
  hard 30% BMS SOC floor, PV first, configured battery wear cost, profitable-only
  charge/discharge/export and the 2027 export VAT adjustment. It is only selected
  when its projected cost is lower than the standard `A` plan. See
  [Aggressive `$$` mode](#aggressive--mode).
- **Integration-owned monthly energy CSV and invoices** under
  `/config/goodwe_tou/verbruiksgegevens_YYYY-MM.csv`, with the
  `goodwe_tou.get_invoice` service and an invoice modal in the planner cards. See
  [Monthly energy CSV and invoices](#monthly-energy-csv-and-invoices).
- A `goodwe_tou.set_windows` service that writes an explicit plan (start, stop,
  signed power, days) in a single verified request — used by the planner card.
- A `goodwe_tou.calculate_cheapest_hours` service that returns the cheapest-hours
  plan — with the reasoning behind every window — **without writing** it, so a
  dashboard can show the plan before applying.
- A `goodwe_tou.forecast_soc` service that projects the battery state of charge
  from now until the end of tomorrow, following the windows that are on the
  inverter right now — used by the bundled card's graph.
- An **activity log** of every modification sent to the inverter — successful
  and failed, with the fields that changed, the plan that was written and the
  error message. It survives a restart (persisted to `.storage`, newest 1000
  entries), is exposed as the `sensor.goodwe_time_of_use_activity_log` sensor and
  through the `goodwe_tou.get_activity` service, and is shown by the bundled
  **log card** (`custom:goodwe-tou-log-card`).
- **Automatic re-send for the flaky Wi-Fi dongle.** The older GoodWe Wi-Fi
  dongle (not the LAN/Wi-Fi v2.0 module) is easily overloaded and sometimes does
  not confirm a write. Instead of leaving the programming wrong, the integration
  sends the whole change again (up to 3 times, with a short pause between
  attempts) and, when a write still fails, queues it and **re-sends it after a
  random wait of 20–90 s, then 7 s longer every round, until the inverter
  confirms it** — so the log's newest entry ends up a success instead of a stale
  failure. A **retry counter** (`sensor.goodwe_time_of_use_herpogingen`) tracks
  how often a re-send was needed, and the log shows it: `gelukt (2x)` when it
  took two sends, `3x mislukt` when all three failed, `1x mislukt` for a single
  dropped send, and `· herpoging 2` on the delayed re-send rounds.
- **A measured consumption profile instead of a guessed house load.** Rather than
  one flat "1.8 kW" standby figure, the planner uses the **average power per
  quarter hour** over the last two weeks, split into the house load (which the
  battery covers) and the grid **import** and **export**. That is the real daily
  rhythm — the *duck curve* of a home with solar — so the charge windows are sized
  from what the house actually draws at those hours. The profile is built from the
  recorder's 5-minute statistics (so it needs no extra storage: the raw history
  already lives in Home Assistant), refreshed a few times a day, and falls back to
  the flat standby figure whenever it is switched off or has no data yet. See the
  `sensor.goodwe_time_of_use_verbruiksprofiel` sensor, the `goodwe_tou.get_profile`
  / `goodwe_tou.refresh_profile` services and the bundled **profile card**
  (`custom:goodwe-tou-profile-card`).
- A **cost card** (`custom:goodwe-tou-cost-card`) that prices today's actual
  import and export **only from the P1 meter** (lifetime totals or the high/low
  tariff counters) at the all-in quarter-hour prices and adds the predicted
  cost of the rest of the day. Large battery and grid symbols show live
  charging (red), discharging (green), importing (purple) and exporting (blue).
  Edit one of the four planner windows and it shows a green check when the
  change is cheaper, or a red cross when the predicted cost goes up.
- A **savings card** (`custom:goodwe-tou-savings-card`) with a small table: today
  and this month, columns for grid import cost, the cost of the same measured
  house load without a battery at all-in Tibber prices, the money earned by
  exporting, and the difference. The savings include the export earnings even
  though the cost column is import only. Export is valued at the same all-in Tibber
  price as import minus Tibber's €0.0248/kWh sales fee (2026 net metering);
  the fee disappears when net metering ends in 2027.
- An **ECO mode** switch (`work_mode = 3`); Time-of-Use only runs in ECO mode.
- Local polling with configurable interval, retries and a config flow — no YAML.
- **Dutch, English or German**: follows the Home Assistant user profile and can
  be changed in the options. It translates the planner's reasoning, the activity
  log, the entity names and the bundled cards, while the entity *ids* stay fixed.
- Robust against a dongle that is **shared** with another integration: reads
  ignore foreign frames (two matching reads plus a structural check) and every
  write is confirmed by reading it back, so a change cannot silently revert.

## Installation

### Via the Home Assistant Marketplace (HACS)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iverlaek&repository=ha-goodwe-10k-ET-tou&category=integration)

1. Open **Settings → Devices & services → Marketplace**.
2. Choose **Add repository** / **Add from link** and paste:
   `https://github.com/iverlaek/ha-goodwe-10k-ET-tou`
3. Install **Goodwe Time-Of-Use optimiser** and restart Home Assistant.

Or click the blue **Open in Home Assistant** button above: it opens HACS on your
own instance with this repository already filled in.

### Manually

Copy the `custom_components/goodwe_tou` folder into your Home Assistant
`config/custom_components/` directory and restart Home Assistant.

## Configuration

**Settings → Devices & services → Add integration → Goodwe Time-Of-Use optimiser**.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=goodwe_tou)

The blue **Add integration** button above jumps straight to the setup dialog on
your own instance.

| Field | Default | Description |
| --- | --- | --- |
| Host | `192.168.20.13` | IP address of the GoodWe Wi-Fi/LAN dongle |
| UDP port | `8899` | GoodWe local protocol port |
| Modbus address | `247` | Communication address of the inverter |
| Language | HA user profile language (fallback: Nederlands) | UI language (Dutch, English, German). Follows the Home Assistant user profile automatically. |

The flow probes the inverter before creating the entry, so a wrong host or a
dongle that is offline is reported immediately.

The poll interval (seconds, `0` to disable polling) can be changed in the
integration **Configure** dialog. The same dialog holds the planner's boundary
conditions (see [Cheapest hours](#cheapest-hours)), the language, the window the
[manual buttons](#manual-charge--discharge) drive (`manual_window`, default `4`)
and the Tibber price sensor (`tibber_prices`, on by default; `tibber_home` when
your account has several homes). It also holds the [consumption
profile](#the-profile-card) settings: `profile_enabled` (on by default),
`profile_days` (14), `profile_load_entity`, `profile_grid_entity` and
`profile_grid_invert`.

### Language

Pick **Nederlands**, **English** or **Deutsch** at installation; the form
pre-selects the Home Assistant language when the integration speaks it. The
choice drives the planner's reasons and notes, the activity log, the entity
names and the bundled cards. You can change it later in the **Configure**
dialog.

Entity *ids* never change with the language (they are pinned to
`goodwe_time_of_use_*`), so a dashboard or automation keeps working after a
switch. The bundled cards follow the same language automatically — they read it
from the activity sensor — and each card also accepts a `language:` override:

```yaml
type: custom:goodwe-tou-planner-card
language: en
```

## Entities

With the default device name the entities are:

| Entity | Purpose |
| --- | --- |
| `time.goodwe_time_of_use_window_1_start` … `_4_start` | Window start time |
| `time.goodwe_time_of_use_window_1_stop` … `_4_stop` | Window stop time |
| `number.goodwe_time_of_use_window_1_power` … `_4_power` | Signed power % (`-100` charge … `+100` discharge, `0` off) |
| `text.goodwe_time_of_use_window_1_days` … `_4_days` | Active days |
| `switch.goodwe_time_of_use_eco_mode` | ECO work mode on/off |
| `switch.goodwe_time_of_use_auto_herberekening` | Automatic quarter-hour re-check on/off |
| `button.goodwe_time_of_use_read_from_inverter` | Read the schedule from the inverter |
| `button.goodwe_time_of_use_apply_to_inverter` | Apply the schedule to the inverter (verified) |
| `button.goodwe_time_of_use_set_cheapest_hours` | Plan + apply the cheapest hours |
| `button.goodwe_time_of_use_auto_eco_mode` | Resume the automation (ECO + re-check on) |
| `button.goodwe_time_of_use_manual_override` | Pause the automation, keep the windows |
| `button.goodwe_time_of_use_remove_schedule` | Clear the schedule and leave the inverter in general/manual mode (verified) |
| `button.goodwe_time_of_use_manual_charge` | Make the manual window charge now |
| `button.goodwe_time_of_use_manual_discharge` | Make the manual window discharge now |
| `sensor.goodwe_time_of_use_activity_log` | Activity log: number of writes, newest entries as attributes |
| `sensor.goodwe_time_of_use_plan` | Last computed plan: number of windows, with `reasons` (per window) and `notes` as attributes |
| `sensor.goodwe_time_of_use_herpogingen` | Retry counter: how often a write had to be re-sent today (`total` = all-time, `last_attempts` / `last_time` = most recent retried write) |
| `sensor.goodwe_time_of_use_verbruiksprofiel` | Consumption profile: house load in kWh per day, with the 96 quarter-hour `load` / `import` / `export` arrays (kW) and their daily totals as attributes |
| `sensor.goodwe_time_of_use_stroomprijzen` | Tibber day-ahead prices (state = current price; `prices` attribute = the full list) |

Entity IDs are derived from the device name, so they may differ if you rename the
device. Always pick entities from the UI rather than hard-coding the IDs above.

### The `days` text entity

The **days** entity accepts:

- `all` / `every` / `mon-sun` — every day
- `weekdays` — Monday to Friday
- `weekend` — Saturday and Sunday
- `none` — no days (window never runs)
- a comma separated list such as `mon,wed,fri` or `sat,sun`

### Charging vs discharging

The **power** number is *signed*:

- a **negative** value charges the battery (the inverter stores a negative
  percentage),
- `0` disables the window,
- a **positive** value discharges the battery.

Setting a non-zero value also enables the window's switch; setting `0` turns it
off. The integration handles the sign for you.

### Manual charge / discharge

`button.goodwe_time_of_use_manual_charge` and
`button.goodwe_time_of_use_manual_discharge` force the battery to charge or
discharge **now**. They only flip the **direction and power** of one window —
window 4 by default, changeable with the `manual_window` addon option — and leave
that window's start, stop and days exactly as you set them. They are **mutually
exclusive** (one window has one direction) and pressing the direction that is
already running switches the window off again. Pressing either button also pauses
the automatic re-check, so the next quarter-hour cannot undo your choice; pick
**Auto/ECO mode** to hand control back to the planner.

On the dashboard they only appear while the automation is paused. See the
[manual buttons](#manual-charge--discharge-buttons) example below.

### Removing the schedule

`button.goodwe_time_of_use_remove_schedule` is the full manual handoff. It pauses
the automatic re-check, empties tomorrow's staged plan so the 23:59 swap cannot
re-arm it, and writes four empty windows through the validated path. An empty
plan also sets `work_mode = 0` (general), so the battery covers the house load
until **Auto/ECO mode** is pressed again. The write respects the block-write
setting; when writing is blocked, the HA-side pause and staging still happen and
the activity log records that nothing was sent.

## The bundled card

`custom:goodwe-tou-card` is a **read-only** overview of the schedule and the
battery:

- a **calendar of the current week** (ma…zo) listing the windows that run on each
  day, with their time range and charge/discharge percentage; today is highlighted;
- below it a **battery state-of-charge graph**: the *measured* SoC (solid line) for
  the last `hours_back` hours, continuing with the *forecast* SoC (dashed orange)
  until the end of tomorrow. The forecast follows the windows that are on the
  inverter right now, so it shows what you get if you leave the plan as it is. A
  **vertical gridline** marks every four hours, and **hovering** the graph shows
  the time and state of charge of the nearest measured or forecast point.

It has no sliders, buttons or switches — editing happens in the planner card. It
is served at `/goodwe_tou/goodwe-tou-card.js` and loaded automatically, so you only
have to add it to a dashboard:

```yaml
type: custom:goodwe-tou-card
title: Goodwe Time-Of-Use optimiser                     # optional; " (Version x.y.z)" is appended
prefix: goodwe_time_of_use                    # optional entity-id prefix
soc_entity: sensor.battery_state_of_charge    # optional, for the graph
hours_back: 24                                # optional, measured hours shown
```

The graph needs the recorder (it reads history through the HA API) and the
`goodwe_tou.forecast_soc` service. A ready-to-paste dashboard is in
[`dashboards/goodwe_tou.yaml`](dashboards/goodwe_tou.yaml).

## The power card

`custom:goodwe-tou-power-card` is a **read-only**, live widget styled after the
HomeWizard Energy Display:

- one **big circle** whose ring is the **battery state of charge** (0–100%), with
  the **current grid power** in the middle. The circle is **purple** while the
  house draws from the grid (afname) and **green** while it feeds back
  (teruglevering); below 25 W it is grey ("in balans");
- two **smaller circles** next to it — the lowest/highest **cell temperature**
  (`12–27 °C`) and the lowest/highest **cell voltage** (`3.18–3.31 V`).

The big circle is 50% larger than the two smaller ones. It is served at
`/goodwe_tou/goodwe-tou-power-card.js` and loaded automatically:

```yaml
type: custom:goodwe-tou-power-card
title: GoodWe vermogen                        # optional; " (Version x.y.z)" is appended
grid_entity: sensor.meter_active_power_total  # optional; defaults to the GoodWe meter
invert_grid: false                            # see "Grid sign" below
soc_entity: sensor.battery_state_of_charge
min_temp_entity: sensor.battery_min_cell_temperature
max_temp_entity: sensor.battery_max_cell_temperature
min_volt_entity: sensor.battery_min_cell_voltage
max_volt_entity: sensor.battery_max_cell_voltage
language: nl                                  # optional, overrides the language
```

**Grid sign.** The GoodWe meter (`sensor.meter_active_power_total`) reports a
*negative* value while the house draws from the grid, so the card's default
(`invert_grid: false`) is correct for it. For a meter that reports consumption as
*positive*, such as a P1/DSMR meter (`sensor.p1_meter_power`), set
`invert_grid: true`.

## The planner card

`custom:goodwe-tou-planner-card` is a *planner* for the same four windows.

**One 24-hour timeline (00:00–24:00) with four sliders.** A **week strip**
(ma…zo) at the top picks the day; the number under each day is how many windows
run on it. On the timeline:

- the **grey background is the inverter's general mode** — outside the windows
  the GoodWe is not in a Time-of-Use block. A summary band above the rows shows
  the whole day at a glance (grey = general mode, red = charging, green =
  discharging) together with what the inverter is doing **now**;
- every window is a **compact row** (its number, a **Laden/Ontladen** button, the
  power **%**, the start and stop time and the days) with its own **bar** on the
  shared axis. Drag the **left/right handle** to move the start/stop; bars snap
  to quarter hours and **cannot overlap** — a handle stops at the neighbouring
  window. The **%** and the times can also be typed directly;
- an **unconfigured window is grey** and stays inactive until you press
  *Activeren*;
- a window that has **already passed today** is greyed, tagged **afgelopen** and
  moved to the bottom of the list. A window that does not run on the selected day
  is dimmed and tagged *niet op <dag>*;
- the **price graph** above the band shows the quarter-hour prices for the
  selected day as bars, with the price on the **left axis in whole cents**
  (5¢, 10¢, 15¢ … and −5¢ when prices go negative). The 0¢ line is drawn a bit
  darker so you can see at a glance when the price is negative. **Hovering** the
  graph draws a crosshair and a readout with the price — and whether the plan is
  charging or discharging — at the nearest quarter hour. Planned
  discharge/export slots are highlighted **purple**;

Only the **order on screen** changes; the windows keep the number they have in
the inverter, and *Toepassen* writes every window back to its own number.

**Buttons at the bottom:**

- **Lezen van omvormer** pulls the live schedule from the inverter;
- **Optimale prijzen berekenen** calls `goodwe_tou.calculate_cheapest_hours`,
  fills the rows with the plan and does **not** write anything — review it, then
  press *Toepassen*. Below the buttons it shows **"Waarom deze tijden"**: the
  reason behind every window (which slots were the cheapest or most expensive,
  the average price, the energy involved) and the plan's notes. The calculation
  shows a large blue **Berekenen... / Calculating...** toast for 2 seconds.
  Calculating a preview stays in the current mode and does **not** switch a
  `$$` automatic plan to manual `M`;
- **Toepassen** writes the whole plan at once through `goodwe_tou.set_windows`;
- **Factuur / Invoice** opens the monthly invoice modal, which loads its data
  through `goodwe_tou.get_invoice` (also present on the 72-hour planner card).

### Planner modes

The mode button cycles **`A → $$ → M → M1 → A`**:

| Mode | Meaning |
| --- | --- |
| `A` | Standard automatic planner. Switching back to `A` recalculates immediately. |
| `$$` | Aggressive automatic mode. Remains automatic, recalculates immediately when selected and continues the quarter-hour automatic re-check. Uses [Aggressive `$$` mode](#aggressive--mode); if its projected cost is not lower than `A`, the `A` plan stays active with a note. |
| `M` | Permanent manual mode. Automatic recalculation is off until you switch back to `A` or `$$`. |
| `M1` | Manual mode until tomorrow. Automatic recalculation resumes at the start of tomorrow. |

The same modes are available through `goodwe_tou.cycle_planner_manual_mode` and
`goodwe_tou.set_planner_manual_mode` (`auto`, `aggressive`, `permanent`,
`until_tomorrow`, `keep_today`, `keep_tomorrow`).

```yaml
type: custom:goodwe-tou-planner-card
title: Laadplanning                                  # optional; " (Version x.y.z)" is appended
prefix: goodwe_time_of_use                           # optional
price_entity: sensor.average_electricity_price       # optional, for the price bars
slot_minutes: 15                                     # optional, timeline granularity
```

## The price card

<p align="center">
  <a href="https://tibber.com/">
    <img src="https://app.tibber.com/images/logos/tibber-logo.svg" alt="Tibber" width="150">
  </a>
</p>

`custom:goodwe-tou-planner-card` draws its own compact price strip, but for a
clearer two-day overview the integration also exposes the **Tibber** day-ahead
prices as a sensor so you can drop the familiar *Stroomprijs vandaag & morgen*
card next to the planner:

- `sensor.goodwe_time_of_use_stroomprijzen` — state is the price of the quarter
  hour that is running now (`EUR/kWh`); the `prices` attribute holds **every**
  slot for today and tomorrow as `{time, price}` records, the same shape the
  ENTSO-e/Nordpool sensors use;
- the values come from Tibber's `tibber.get_prices` service (all-in €/kWh), which
  the integration refreshes every 15 minutes on its own. No YAML, template or
  token is needed. When Tibber is not installed the sensor simply stays empty.

A ready-made card for the HACS [`apexcharts-card`](https://github.com/RomRider/apexcharts-card)
frontend (the same style as the start dashboard) is included in the example
dashboard:

```yaml
type: custom:apexcharts-card
graph_span: 2d
span:
  start: day
now:
  show: true
  label: nu
header:
  show: true
  show_states: true
  colorize_states: true
  title: Stroomprijs vandaag & morgen (€/kWh)
update_interval: 5m
yaxis:
  - id: Prijs
    decimals: 2
series:
  - entity: sensor.goodwe_time_of_use_stroomprijzen
    name: Tibber
    type: column
    float_precision: 3
    data_generator: |
      return entity.attributes.prices.map((record) => {
        return [new Date(record.time).getTime(), record.price];
      });
```

The planner and the price card are independent. By default the planner reads its
forecast from `price_entity` (ENTSO-e/Nordpool). Set the **Price source** option
to **Tibber** to let the planner use the same Tibber prices the sensor exposes —
no `price_entity` needed then. You can also point the card's `price_entity` at
the Tibber sensor, because `prices` uses the same `{time, price}` format.

## The log card

`custom:goodwe-tou-log-card` is a **read-only** activity log: every modification
the integration sent to the inverter, newest first. Each entry shows when it
happened, what action it was, the fields that changed (old → new), the plan that
was written and whether the inverter **confirmed** it — or, in red, why it did
not (for example a read-back mismatch or a timeout). An automatic re-check
(`auto_replan`) also shows **why** the plan was changed.

A changed window is shown on **one line** — its number, the action (laden /
ontladen / uit) and the time range before and after, e.g.
`1: laden 03:45–04:30 → 01:30–05:45`. The windows that were written are listed
below it as `1: laden 01:30–05:45 · wo`.

Filters at the top narrow the list by **result** (Alles / Gelukt / Mislukt) and
by **window** (Alle / 1–4). The card fetches the full log through the
`goodwe_tou.get_activity` service, so it can show more entries than fit in the
sensor's attributes, and it refreshes whenever the activity sensor changes:

```yaml
type: custom:goodwe-tou-log-card
title: Logboek                                   # optional; " (Version x.y.z)" is appended
prefix: goodwe_time_of_use                        # optional entity-id prefix
sensor: sensor.goodwe_time_of_use_activity_log    # optional, refresh trigger
limit: 200                                        # optional, entries fetched
```

When a write needed a **re-send** (the flaky Wi-Fi dongle did not confirm it the
first time) the badge shows how many attempts it took: `gelukt (2x)` on success,
`3x mislukt` when every attempt failed, and `1x mislukt` for a single dropped
send. When a whole write still failed, the integration **queues it and re-sends
it after a random wait of 20–90 s, growing by 7 s every round, until the inverter
confirms it**; each round is logged with a `· herpoging 2` marker, so the log's
newest entry ends up a success. While the dongle needed a re-send **today** the
card also shows a small orange note — *Herpogingen vandaag: 3 (totaal 12)* — fed
by the `retry` counter on the activity sensor. A healthy dongle leaves the
counter at 0 and the note stays hidden.

## The profile card

`custom:goodwe-tou-profile-card` shows the measured consumption profile the
planner uses as the house load. Instead of a single standby number it draws the
average power in each of the **96 quarter hours of the day**, split into three
curves:

- **Huisverbruik** (blue) — the house load, which the battery covers in ECO mode.
  This is the curve the planner uses to size the charge windows.
- **Inkoop** (red) — what the house still buys from the grid (the meter drawing).
- **Verkoop** (green) — what flows back to the grid (the meter feeding in).

**Hovering** the graph shows the house load, import and export at the nearest
quarter hour.

Together they show the real daily "duck curve" of a home with solar: a quiet
night, a morning peak, a midday dip while the panels cover the house, and an
evening peak. The panels at the top give the **daily totals** (house load, import
and export in kWh), the **totals over the measured window** (the daily figure ×
the number of measured days), and the load's **peak** and **average**. The header
reports how many days were actually measured — the recorder keeps a limited
history, so the card tells you the real coverage (e.g. `10 of 14 days measured`)
instead of pretending the full window is there.

The profile is built from the recorder's **5-minute statistics** for the house
consumption sensor and the grid power sensor, averaged per quarter of the *local*
day and converted to kW. Nothing extra is stored: the raw history already lives in
Home Assistant's recorder database. The card fetches the 96 × 3 values through the
`goodwe_tou.get_profile` service (they are too many for a state attribute) and
refreshes whenever the profile sensor changes:

```yaml
type: custom:goodwe-tou-profile-card
title: Verbruiksprofiel                            # optional; " (Version x.y.z)" is appended
prefix: goodwe_time_of_use                         # optional entity-id prefix
sensor: sensor.goodwe_time_of_use_verbruiksprofiel # optional, refresh trigger
language: en                                       # optional, overrides the language
```

The profile is controlled by four options (see **Configuration**): whether to use
it at all, how many days to average over, which entity carries the house load and
which carries the grid power (with a sign toggle for meters that report import as
positive). `goodwe_tou.refresh_profile` rebuilds it on demand; otherwise the
integration refreshes it at setup and every six hours.

## The cost card

`custom:goodwe-tou-cost-card` answers two questions at a glance:

- **Nu al gebruikt** — what today's electricity has cost so far. The **P1 meter
  is the only source of truth** for import and export: the card reads its
  lifetime totals from Home Assistant's long-term statistics (or sums the
  high/low `tariff_1` / `tariff_2` counters), so it works even when the
  dashboard was not open at midnight. If the statistics are unavailable it
  subtracts the midnight totals read from the history API; it never falls back
  to the inverter's own `today_energy_*` counters, which measure something else.
  The kWh are spread over the elapsed quarter hours with the measured
  consumption profile (the same shape the planner uses), so each quarter hour
  gets its own price instead of one daily average.
- The imported kWh are priced **all-in**: the integration's Tibber price sensor
  (`sensor.goodwe_time_of_use_stroomprijzen`) carries the quarter-hour prices
  including energy tax and VAT, so the card's euros match the Tibber app. While
  that forecast is still empty (for example just after a restart) the card adds
  the measured taxes/fees to the wholesale prices, derived from
  `all_in_average_entity`'s `avg_price`; `import_price_adder` overrides it.
  Exported kWh are credited at the wholesale price, because the taxes are not
  paid back on feed-in.
- **Verwacht totaal vandaag** — that cost so far plus the predicted cost of the
  remaining quarter hours. The prediction starts from the measured import/export
  profile, scaled to the energy actually used today, and adds the effect of the
  four Time-of-Use windows: charging buys its grid energy (including the
  `battery_cost` adder), discharging earns the export price.

The planner sends every edit of the four windows — start, stop, direction and
power — to the cost card, even before **Toepassen**. The card recalculates the
predicted total for the old and the new schedule and shows a **green check** when
the change is cheaper or a **red cross** when the predicted cost goes up, with
the difference in euros. Without a change there is no symbol.

Two large symbols at the top show what the system is doing right now:

- **Batterij** — a battery whose fill follows the state of charge. **Grey** when
  it is idle, **red** while it is charging and **green** while it is
  discharging, with the current power in kW underneath.
- **Net** — a grid pylon. **Grey** when there is no meaningful flow, **purple**
  while the house imports from the grid and **blue** while it exports, again
  with the current power in kW.

Both symbols read the live power sensors, so they follow the inverter within the
normal polling interval. The grey band is 25 W by default (`power_idle_w`), so
meter noise around zero does not flicker between states.

```yaml
type: custom:goodwe-tou-cost-card
title: Elektriciteitskosten                     # optional
import_entity: sensor.p1_meter_energy_import
export_entity: sensor.p1_meter_energy_export
price_entity: sensor.average_electricity_price  # wholesale market prices
all_in_price_entity: sensor.goodwe_time_of_use_stroomprijzen
all_in_average_entity: sensor.akkerv5_electricity_price
import_price_adder: 0.16                        # optional, €/kWh taxes/fees
profile_entity: sensor.goodwe_time_of_use_verbruiksprofiel
soc_entity: sensor.battery_state_of_charge
battery_power_entity: sensor.battery_power      # + discharging, - charging
grid_power_entity: sensor.meter_active_power_total
invert_grid: false                              # true flips the grid sign
power_idle_w: 25                                # grey below this many watts
capacity_kwh: 30
min_soc: 20
charge_kw: 6
discharge_kw: 6
battery_cost: 0.05                              # €/kWh added to grid charging
rte: 0.85
prefix: goodwe_time_of_use                      # optional entity-id prefix
language: nl                                    # optional, overrides the language
```

## Cheapest hours

The **Set cheapest hours** button (and the `goodwe_tou.set_cheapest_hours`
service) reads the quarter-hourly price forecast from a price entity, works out
how much energy the battery still needs (from the state of charge, the battery
capacity and the target state of charge) and fills the four windows with the
cheapest charging hours and the most expensive discharging hours.

The house's load and the GoodWe's power limits are taken into account: the battery
charges at up to `charge_kw` (6 kW, AC + DC together) and discharges at up to
`discharge_kw` (6 kW over AC). By default the house load is the **measured
quarter-hour profile** (see [The profile card](#the-profile-card)), so the charge
windows are sized from what the house really draws at those hours; with the
profile off it falls back to the flat `standby_kw`. Discharging is capped at
`export_hours` at full power **per day**, so the rest of today gets its own
discharge window instead of the whole budget being spent on tomorrow's peak, and
a bad solar period cannot drain the battery so early that the house has to buy
expensive power at the peak.

Charging and doing nothing are compared by **simulating the whole price horizon**
against the measured load profile. Every kWh taken from the grid is grossed up
for the round-trip losses of the battery (`rte`, 85% by default), and the
simulation follows what the inverter really does in general mode: outside a
window the battery covers the house load, so energy that is not needed yet drains
away before the evening peak. The planner therefore picks the cheaper of:

* **charge** the cheapest quarter hours, sized to reach the target;
* **do nothing**, when charging is not cheaper than letting the inverter
  self-consume.

A 1% trickle charge used to "hold" the battery until a peak, but it masked real
overnight charging and showed up as `pauze`. It is gone. When tomorrow's
05:00–11:00 prices are at least the battery-cost adder above the night before,
the planner charges **00:00–06:00** instead of sizing a short cheap block: the
last 20% of the charge curve is slow, so the longer window is needed to finish,
and those hours are still among the cheapest. The inverter's reported SoC is
left untouched. A separate helper, `sensor.goodwe_effective_soc`, subtracts the
30% empty offset (`reported - 30`, clamped 0–70), and the integration's
`soc_entity` option plus `min_soc: 0` make the planner treat reported 30% as
empty: at a reported 57% it sees 27%, or 8.1 kWh of a 30 kWh pack. The dashboard's
planning and status cards use the same helper; the history graph labels the
inverter value as reported. The fourth battery mode in the planner is zero-power
**self consumption** (general mode on the inverter); the other three are charge,
discharge and a manual 1% pause.

The plan notes and the activity log state the outcome in euros, for example
"charging is expected to save €0.52: €4.44 instead of €4.96", so you can see
which option won and by how much.

Purchased electricity is priced **5 ct/kWh higher** in that calculation to cover
battery wear: the buy price is the market slot price plus €0.05. The battery only
**exports** in the expensive hours when the spread — the export price minus that
battery-cost-adjusted buy price — is at least **20 ct/kWh** by default. Below
that, the plan leaves the battery for the house instead of forcing an export. The
threshold is selectable: change `export_min_spread` in the **Configure** dialog,
pass it to the service, or edit the **min. spread** box (in cents) on the planner
card before recalculating. The plan notes and the activity log state the
calculation with the actual numbers, so you can see which buy price, spread and
threshold the planner used.

The defaults can be changed in the integration **Configure** dialog or passed to
the service:

```yaml
action: goodwe_tou.set_cheapest_hours
data:
  price_source: entity                                 # entity (ENTSO-e/Nordpool) or tibber
  price_entity: sensor.average_electricity_price
  soc_entity: sensor.battery_state_of_charge
  pv_entity: sensor.energy_production_today_remaining
  capacity_kwh: 30
  charge_kw: 6
  discharge_kw: 6
  standby_kw: 1.2
  weather_entity: weather.forecast_home
  load_entity: sensor.house_consumption
  export_hours: 1
  export_min_spread: 0.20
  target_soc: 100
  min_soc: 20
  pv_factor: 0.5
  rte: 0.85
```

| Option | Default | Meaning |
| --- | --- | --- |
| `price_source` | `entity` | Where the planner reads its forecast: `entity` uses `price_entity` below (ENTSO-e/Nordpool style), `tibber` uses the day-ahead prices the integration fetches from Tibber itself |
| `price_entity` | `sensor.average_electricity_price` | Entity exposing the quarter-hourly forecast — ENTSO-e (`prices` with `{time, price}`) or Nordpool (`raw_today`/`raw_tomorrow` with `{start, value}`) |
| `soc_entity` | `sensor.battery_state_of_charge` | Battery state of charge (%) |
| `pv_entity` | `sensor.energy_production_today_remaining` | Remaining PV production today (kWh) |
| `capacity_kwh` | `30` | Total nominal battery capacity; `min_soc` is subtracted once (3 × 10 kWh with 20% floor = 24 kWh usable) |
| `charge_kw` | `6` | Maximum charge power (GoodWe limit, AC + DC) |
| `discharge_kw` | `6` | Maximum discharge power (GoodWe limit over AC) |
| `weather_entity` | `weather.forecast_home` | Weather entity for the outdoor temperature, humidity and wind; the feels-like temperature is computed from them |
| `load_entity` | `sensor.house_consumption` | The sensor with the house's real consumption, compared with the plan |
| `export_hours` | `1` | How long the battery may export at full power **per day** before it is kept for the house; `0` disables the cap |
| `export_min_spread` | `0.20` | Minimum export spread over the battery-cost-adjusted buy price (€/kWh); the planner card exposes it in cents |
| `target_soc` | `100` | Charge up to / discharge down from |
| `min_soc` | `20` | Stop discharging at |
| `pv_factor` | `0.5` | Fraction of the PV forecast counted as a discount on the energy the house would buy |
| `rte` | `0.85` | Round-trip efficiency of the battery; charging only pays off when the cheap price / `rte` beats the price bought later |
| `power_kw` | `7` | Legacy combined charge/discharge power, used when `charge_kw`/`discharge_kw` are not set |

### Aggressive `$$` mode

The `$$` mode is selected with the planner mode button or with the
`goodwe_tou.set_planner_manual_mode` service (`mode: aggressive`). It uses the
same price, load, PV, SOC and power inputs as `A`, but plans a chronological
battery dispatch with:

- a **hard 30% BMS SOC floor** (the higher of the configured `min_soc` and 30%);
- **PV first**: PV covers house load, then charges the battery, and only excess
  PV is exported;
- the configured **battery wear cost** (`battery_cost`, default `0.05` €/kWh),
  round-trip efficiency (`rte`) and minimum export spread (`export_min_spread`);
- **profitable-only** grid charging, battery discharge and export — the planner
  only takes an action when its projected cost is better than doing nothing;
- the **2027 export VAT adjustment** — from the configured pricing switchover
  date (default `2027-01-01`), the export price used for decisions is reduced by
  the configured VAT percentage (for example `export_price / 1.21` at 21%);
- the configured per-day `export_hours` cap, applied to the highest-value export
  slots first.

After computing both plans, the integration compares the projected cost of the
`$$` plan with `A`. The `$$` plan is used **only when it is cheaper**; otherwise
the `A` plan remains active and the plan notes say that aggressive mode fell
back to `A`. If the `$$` planner cannot produce a valid plan within the inverter
window budget, it also keeps the `A` plan.

Jeroen.nl's extra 6-day forecast horizon is display/planning-only: the planner
may show hints from it, but only today's and tomorrow's applicable windows are
ever written to the inverter.

### Automatic quarter-hour re-check

Every quarter hour the integration recomputes the plan and compares it with the
windows that are on the inverter. When they differ — because the prices, the
state of charge or the PV forecast changed — the new plan is written and the
**reason** is added to the activity log (action `auto_replan`). Turn the
`switch.goodwe_time_of_use_auto_herberekening` switch off to keep the plan that
is on the inverter as it is.

### Calculating without applying

`goodwe_tou.calculate_cheapest_hours` takes the same options but **returns** the
plan instead of writing it. It is what the planner card's *Optimale prijzen
berekenen* button calls:

```yaml
action: goodwe_tou.calculate_cheapest_hours
data:
  price_entity: sensor.average_electricity_price
response_variable: plan
```

The response is the plan: a `windows` list, a `reasons` list (one entry per
window with `window`, `mode` and a human readable `text`), a one-line `summary`
and general `notes` (for example about the PV discount and the export cap):

```yaml
windows:
  - start: "02:00"
    stop: "05:00"
    power: -100
    days: "mon,tue,wed,thu,fri,sat,sun"
    mode: charge
    enabled: true
reasons:
  - window: 1
    mode: charge
    text: "Goedkoopste 180 min van de komende periode (gemiddeld €0.081/kWh)…"
summary: "Batterij 40% → doel 100% = 14.4 kWh. …"
notes:
  - "PV-prognose levert nog 5.0 kWh voor niets. …"
```

## Monthly energy CSV and invoices

The integration keeps its own quarter-hour energy history under
`/config/goodwe_tou/`:

```text
/config/goodwe_tou/verbruiksgegevens_YYYY-MM.csv
```

A new monthly file is created automatically. Each coordinator update appends at
most one row per quarter hour (duplicates for the same `tijd` timestamp are
skipped), using these P1 cumulative meter entities:

- `sensor.p1_meter_energy_import_tariff_1`
- `sensor.p1_meter_energy_import_tariff_2`
- `sensor.p1_meter_energy_export_tariff_1`
- `sensor.p1_meter_energy_export_tariff_2`

The row stores the cumulative import/export counters, the quarter-hour import and
export differences, and the all-in price for that slot. If the P1 entities or a
price are unavailable, no row is written for that update. The file has a `#`
metadata header and semicolon-separated columns; the integration's invoices and
cost calculations read these monthly files directly. The old external
`/config/www/.../verbruiksgegevens.csv` file is not required.

`goodwe_tou.get_invoice` calculates a monthly invoice from the monthly files:

```yaml
action: goodwe_tou.get_invoice
data:
  month: "2026-12"        # optional; previous month when available, else newest month
response_variable: invoice
```

The response contains the month, number of days, import/export kWh, the rates used
(import fee, export/sell fee, energy tax, VAT, fixed daily/monthly costs and
energy-tax reduction), variable/export/fixed subtotals excluding VAT, VAT amount
and total including VAT, plus the available `months` and the source `csv` /
`csv_files`. Rates come from the integration options; from the pricing switchover
date the next-year tax/fee options are used for months from that date onward.

The planner card and the 72-hour planner card show the same invoice in their
**Factuur / Invoice** modal, including a month selector and the source filename.
They call `goodwe_tou.get_invoice` instead of fetching a file from `/local`.

## Forecasting the state of charge

`goodwe_tou.forecast_soc` projects the battery state of charge from now until the
end of tomorrow, following the Time-of-Use windows that are currently on the
inverter. The house's load is drawn from the battery too — the measured
quarter-hour profile when it is available, else the flat `standby_kw` — so the
forecast shows the real drain. It is what the bundled card draws after the
measured part of its graph:

```yaml
action: goodwe_tou.forecast_soc
data:
  soc_entity: sensor.battery_state_of_charge   # optional
  capacity_kwh: 30                             # optional
  charge_kw: 6                                 # optional; max charge power
  discharge_kw: 6                              # optional; max discharge power
  standby_kw: 1.2                              # optional; house standby load
  min_soc: 20                                  # optional; discharge floor
  rte: 0.85                                    # optional; round-trip efficiency
response_variable: forecast
```

The response is a list of `{time, soc}` points, starting at the battery's current
state of charge:

```yaml
points:
  - time: "2026-11-17T13:30:00+01:00"
    soc: 77.0
  - time: "2026-11-17T13:45:00+01:00"
    soc: 77.0
  # …
```

## Reading the activity log

Every write the integration sends to the inverter is recorded (successful and
failed) and kept newest-first, capped at 1000 entries and persisted across
restarts. The `sensor.goodwe_time_of_use_activity_log` sensor exposes the count
as its state and the newest 50 entries as its `entries` attribute, together with
`total`, `last_time`, `last_action` and `last_result`.

`goodwe_tou.get_activity` returns the full log, optionally filtered:

```yaml
action: goodwe_tou.get_activity
data:
  limit: 100        # optional, newest N entries (1..1000)
  window: 2         # optional, only entries about this window
  result: error     # optional, "ok" or "error"
response_variable: log
```

Each entry has `time`, `action`, `result` (`ok` / `error`), `error` (or `null`),
`changes` (a list of `{field, old, new}`) and `windows` (the plan that was
written, `{n, start, stop, power, days}`). This is what the log card uses.

## Applying an explicit plan

The `goodwe_tou.set_windows` service writes a list of windows in one verified
request. It is what the planner card uses, and it is handy for automations that
compute their own plan:

```yaml
action: goodwe_tou.set_windows
data:
  windows:
    - start: "02:00"
      stop: "05:00"
      power: -80        # negative = charge
      days: "mon"
    - start: "18:30"
      stop: "20:00"
      power: 50         # positive = discharge
      days: "mon"
```

`power` is a signed percentage (`-100` charge … `+100` discharge). `days` is
optional and defaults to `all`. The list is padded to four windows — any window
you leave out is turned off — and the result is verified by reading it back.

## Example: cheap-rate battery charging

```yaml
automation:
  - alias: Charge battery in the cheap night window
    triggers:
      - trigger: time
        at: "01:00:00"
    actions:
      - action: time.set_value
        target:
          entity_id: time.goodwe_time_of_use_window_4_start
        data:
          time: "04:00:00"
      - action: time.set_value
        target:
          entity_id: time.goodwe_time_of_use_window_4_stop
        data:
          time: "06:00:00"
      - action: number.set_value
        target:
          entity_id: number.goodwe_time_of_use_window_4_power
        data:
          value: -100        # negative = charge
      - action: button.press
        target:
          entity_id: button.goodwe_time_of_use_apply_to_inverter
```

Or let the integration pick the hours for you every day:

```yaml
automation:
  - alias: Plan the cheapest hours every afternoon
    triggers:
      - trigger: time
        at: "15:00:00"
    actions:
      - action: goodwe_tou.set_cheapest_hours
```

## A dashboard

A ready-to-paste dashboard is in
[`dashboards/goodwe_tou.yaml`](dashboards/goodwe_tou.yaml). Localized card
examples in Dutch, English and German are in [`examples/`](examples/README.md).
It opens with the
cost card, then shows the read-only overview, the planner, the battery SOC
history graph, the solar power-flow card, the solar forecast clock, the Tibber
price card, the manual charge/discharge buttons, the activity log and the
Create a dashboard (**Settings → Dashboards → Add dashboard → New
dashboard from scratch**), open the **raw configuration editor** and paste this
in:

```yaml
title: GoodWe TOU
views:
  - title: Time of Use
    path: tou
    icon: mdi:battery-clock-outline
    cards:
      - type: custom:goodwe-tou-cost-card
        title: Elektriciteitskosten
        import_entity: sensor.p1_meter_energy_import
        export_entity: sensor.p1_meter_energy_export
        price_entity: sensor.average_electricity_price
        all_in_price_entity: sensor.goodwe_time_of_use_stroomprijzen
        all_in_average_entity: sensor.akkerv5_electricity_price
        profile_entity: sensor.goodwe_time_of_use_verbruiksprofiel
        soc_entity: sensor.battery_state_of_charge
        capacity_kwh: 30
        min_soc: 20
        charge_kw: 6
        discharge_kw: 6

      - type: custom:goodwe-tou-card
        title: Goodwe Time-Of-Use optimiser
        soc_entity: sensor.battery_state_of_charge
        hours_back: 24

      # Battery state of charge over the last two days (built-in card).
      - type: history-graph
        title: Batterij SOC
        hours_to_show: 48
        entities:
          - entity: sensor.battery_state_of_charge

      - type: custom:goodwe-tou-planner-card
        title: Laadplanning
        price_entity: sensor.average_electricity_price

      # Live "energy display" - on a wide screen this lands top-right as the
      # third card. See "The power card" above.
      - type: custom:goodwe-tou-power-card
        title: GoodWe vermogen
        grid_entity: sensor.meter_active_power_total
        invert_grid: false
        soc_entity: sensor.battery_state_of_charge
        min_temp_entity: sensor.battery_min_cell_temperature
        max_temp_entity: sensor.battery_max_cell_temperature
        min_volt_entity: sensor.battery_min_cell_voltage
        max_volt_entity: sensor.battery_max_cell_voltage

      # PV input, the same "Solar battery input from panels" gauge as on the
      # start screen (HACS "modern-circular-gauge").
      - type: custom:modern-circular-gauge
        entity: sensor.pv_power
        name: Solar battery input from panels
        gauge_type: half
        min: 0
        max: 7500
        needle: false
        header_position: top
        show_state: true
        show_unit: true
        secondary:
          entity: sensor.pv1_power
          min: 0
          max: 2500
          show_gauge: inner
        tertiary:
          entity: sensor.pv2_power
          min: 0
          max: 2500
          show_gauge: inner

      # Live solar power flow with the production forecast overlaid (HACS
      # "solar-bar-card"). The forecast is the dotted line.
      - type: custom:solar-bar-card
        inverter_size: 10
        production_entity: sensor.pv_power
        self_consumption_entity: sensor.house_consumption
        grid_power_entity: sensor.meter_active_power_total
        invert_grid_power: false
        forecast_entity: sensor.power_production_now
        battery_soc_entity: sensor.battery_state_of_charge
        battery_power_entity: sensor.battery_power
        invert_battery_power: true
        battery_capacity: 24
        import_history_entity: sensor.p1_meter_energy_import
        export_history_entity: sensor.p1_meter_energy_export
        production_history_entity: sensor.energy_production_today
        show_header: true
        header_title: Solar
        show_stats: true
        show_legend: true
        color_palette: classic-solar

      # Solar production forecast as a clock (HACS "pv-forecast-card").
      - type: custom:clock-pv-forecast-card
        bar_style: gradient
        bar_type: segmented
        color_thresholds_manual: ""
        date_format: short
        display_mode: relative
        entity_remaining: sensor.energy_production_today_remaining
        entity_today: sensor.energy_production_today
        entity_tomorrow: sensor.energy_production_tomorrow
        gradient_fixed: false
        max_value: 75
        relative_plus_one: false
        remaining_blink: false
        remaining_indicator: marker
        remaining_inverted: false
        remaining_threshold: 41
        scale_mode: fixed
        show_attribute_value: false
        show_tooltips: true

      # Manual charge / discharge. Only visible while the automation is paused
      # (Auto re-check off). They flip the direction of one window - window 4 by
      # default, see the "manual_window" addon option - and leave its start, stop
      # and days alone. Pressing the active direction again switches it off.
      - type: conditional
        conditions:
          - entity: switch.goodwe_time_of_use_auto_herberekening
            state_not: "on"
        card:
          type: horizontal-stack
          cards:
            - type: custom:button-card
              entity: button.goodwe_time_of_use_manual_charge
              name: Handmatig laden
              icon: mdi:battery-arrow-up
              show_state: false
              tap_action:
                action: perform-action
                perform_action: button.press
                target:
                  entity_id: button.goodwe_time_of_use_manual_charge
              styles:
                icon:
                  - color: |
                      [[[
                        var p = hass.states['number.goodwe_time_of_use_window_4_power'];
                        return p && Number(p.state) < 0 ? '#4caf50' : 'var(--disabled-text-color)';
                      ]]]
            - type: custom:button-card
              entity: button.goodwe_time_of_use_manual_discharge
              name: Handmatig ontladen
              icon: mdi:battery-arrow-down
              show_state: false
              tap_action:
                action: perform-action
                perform_action: button.press
                target:
                  entity_id: button.goodwe_time_of_use_manual_discharge
              styles:
                icon:
                  - color: |
                      [[[
                        var p = hass.states['number.goodwe_time_of_use_window_4_power'];
                        return p && Number(p.state) > 0 ? '#ff9800' : 'var(--disabled-text-color)';
                      ]]]

      # Day-ahead price card, fed by the integration's Tibber price sensor.
      - type: custom:apexcharts-card
        graph_span: 2d
        span:
          start: day
        now:
          show: true
          label: nu
        header:
          show: true
          show_states: true
          colorize_states: true
          title: Stroomprijs vandaag & morgen (€/kWh)
        update_interval: 5m
        yaxis:
          - id: Prijs
            decimals: 2
        series:
          - entity: sensor.goodwe_time_of_use_stroomprijzen
            name: Tibber
            type: column
            float_precision: 3
            opacity: 1
            stroke_width: 2
            color_threshold:
              - value: -0.1
                color: "#000fff"
              - value: 0
                color: "#00ffd5"
              - value: 0.1
                color: "#ff8000"
              - value: 0.2
                color: "#0080ff"
              - value: 0.3
                color: "#ff2a00"
              - value: 1
                color: "#ff00d4"
            data_generator: |
              return entity.attributes.prices.map((record) => {
                return [new Date(record.time).getTime(), record.price];
              });

      # Retry counter: only visible while the flaky Wi-Fi dongle needed a
      # re-send today. A healthy dongle keeps the sensor at 0, hiding the card.
      - type: conditional
        conditions:
          - entity: sensor.goodwe_time_of_use_herpogingen
            state_not: "0"
        card:
          type: entities
          title: Herpogingen
          show_header_toggle: false
          entities:
            - entity: sensor.goodwe_time_of_use_herpogingen
              name: Herpogingen vandaag
            - type: attribute
              entity: sensor.goodwe_time_of_use_herpogingen
              attribute: total
              name: Totaal
            - type: attribute
              entity: sensor.goodwe_time_of_use_herpogingen
              attribute: last_time
              name: Laatste herpoging

      - type: custom:goodwe-tou-log-card
        title: Logboek

      # How far reality drifted from the plan, with the weather variables behind
      # it and the house-load model learned from it.

      # The measured quarter-hour house load the planner uses instead of the flat
      # standby, split into grid import and export: the real daily "duck curve".
      - type: custom:goodwe-tou-profile-card
        title: Verbruiksprofiel

      - type: entities
        title: Status
        show_header_toggle: false
        entities:
          - entity: button.goodwe_time_of_use_auto_eco_mode
            name: Auto/ECO Mode (automatisch)
          - entity: button.goodwe_time_of_use_manual_override
            name: Manual override (pauzeer automatisering)
          - entity: button.goodwe_time_of_use_remove_schedule
            name: Verwijder schema (handmatig / algemeen)
          - entity: switch.goodwe_time_of_use_eco_mode
            name: ECO mode (Time-of-Use active)
          - entity: sensor.goodwe_time_of_use_laagste_celspanning
          - entity: sensor.battery_state_of_charge
          - entity: sensor.battery_power
          - entity: sensor.average_electricity_price
          - entity: sensor.energy_production_today_remaining
```

The bundled `custom:goodwe-tou-*` cards are served by the integration itself, so
they need no extra resources. The example also uses the HACS frontend cards
[`button-card`](https://github.com/custom-cards/button-card),
[`apexcharts-card`](https://github.com/RomRider/apexcharts-card),
[`modern-circular-gauge`](https://github.com/selvalt7/modern-circular-gauge),
[`solar-bar-card`](https://github.com/0xAHA/solar-bar-card) and
[`pv-forecast-card`](https://github.com/dropqube/pv-forecast-card).

### Manual charge / discharge buttons

The `conditional` card above shows two buttons **only while the automation is
paused** (the `switch.goodwe_time_of_use_auto_herberekening` is off). They flip
the direction of the window named by the `manual_window` addon option (window 4
by default) and leave its start, stop and days alone; the icon lights up green
while charging and orange while discharging. Pressing the active direction again
switches the window off. Change the two `number..._window_4_power` references if
you picked a different `manual_window`.

If you do not want the HACS `button-card`, a plain `entities` card works too:

```yaml
type: conditional
conditions:
  - entity: switch.goodwe_time_of_use_auto_herberekening
    state_not: "on"
card:
  type: entities
  title: Handmatig
  entities:
    - button.goodwe_time_of_use_manual_charge
    - button.goodwe_time_of_use_manual_discharge
```

### A compact status card

To show the state of the automation next to your battery card, drop this
`vertical-stack` anywhere on a dashboard. It needs the HACS
[`button-card`](https://github.com/custom-cards/button-card) and (optionally)
[`card-mod`](https://github.com/thomasloven/lovelace-card-mod) frontend cards.
The first card shows **Auto/ECO vs Handmatig** (and whether ECO mode is on); the
second derives the **next planned window** and **tomorrow's programming** live
from the four window entities, and adds the planner's **reason per window** from
the `sensor.goodwe_time_of_use_plan` sensor, so no extra helper is needed.

```yaml
type: vertical-stack
cards:
  - type: custom:button-card
    entity: switch.goodwe_time_of_use_auto_herberekening
    name: Goodwe Time-Of-Use optimiser
    show_name: true
    show_state: true
    show_icon: true
    icon: mdi:battery-clock-outline
    state_display: |
      [[[
        var auto = (entity && entity.state) || 'off';
        var eco = (hass.states['switch.goodwe_time_of_use_eco_mode'] || {}).state;
        var label = auto === 'on' ? 'Auto/ECO' : 'Handmatig';
        var sub = auto === 'on' ? (eco === 'on' ? 'ECO-modus aan' : 'ECO-modus uit')
                                : 'automatische herberekening gepauzeerd';
        return `<div style="text-align:center;line-height:1.35">
          <span style="font-size:34px;font-weight:900;color:#2196f3">${label}</span>
          <div style="font-size:14px;opacity:.85;margin-top:8px">${sub}</div>
        </div>`;
      ]]]
    styles:
      icon:
        - color: |
            [[[ return (entity && entity.state) === 'on' ? '#4caf50' : '#ff9800'; ]]]
    triggers_update:
      - switch.goodwe_time_of_use_auto_herberekening
      - switch.goodwe_time_of_use_eco_mode

  - type: markdown
    content: |
      {% set dns = ['mon','tue','wed','thu','fri','sat','sun'] %}
      {% set nls = {'mon':'ma','tue':'di','wed':'wo','thu':'do','fri':'vr','sat':'za','sun':'zo'} %}
      {% set now_ = now() %}
      {% set cur = now_.hour * 60 + now_.minute %}
      {% set today = dns[now_.weekday()] %}
      {% set tmr = dns[(now_.weekday() + 1) % 7] %}
      {% set reasons = state_attr('sensor.goodwe_time_of_use_plan', 'reasons') or [] %}
      {% set ns = namespace(act=None, td=None, tdk=None, tmr=None, tmrk=None, mlist=[]) %}
      {% for i in range(1, 5) %}
        {% set start = states('time.goodwe_time_of_use_window_' ~ i ~ '_start') %}
        {% set stop = states('time.goodwe_time_of_use_window_' ~ i ~ '_stop') %}
        {% set power = states('number.goodwe_time_of_use_window_' ~ i ~ '_power') | float(0) %}
        {% set days = states('text.goodwe_time_of_use_window_' ~ i ~ '_days') %}
        {% set sp = start.split(':') %}
        {% set ep = stop.split(':') %}
        {% if power != 0 and sp | length >= 2 and ep | length >= 2 %}
          {% set smin = sp[0] | int(0) * 60 + sp[1] | int(0) %}
          {% set emin = ep[0] | int(0) * 60 + ep[1] | int(0) %}
          {% set on_today = days == 'all' or today in days.split(',') %}
          {% set on_tmr = days == 'all' or tmr in days.split(',') %}
          {% set act = 'laden' if power < 0 else 'ontladen' %}
          {% set why = (reasons | selectattr('window', 'eq', i) | map(attribute='text') | list | first) | default('', true) %}
          {% set win = {'act': act, 'start': start[:5], 'stop': stop[:5], 'why': why} %}
          {% if on_today and smin <= cur and cur < emin %}{% set ns.act = win %}{% endif %}
          {% if on_today and smin > cur and (ns.tdk is none or smin < ns.tdk) %}
            {% set ns.td = win %}{% set ns.tdk = smin %}
          {% endif %}
          {% if on_tmr %}
            {% set ns.mlist = ns.mlist + [win] %}
            {% if ns.tmrk is none or smin < ns.tmrk %}{% set ns.tmr = win %}{% set ns.tmrk = smin %}{% endif %}
          {% endif %}
        {% endif %}
      {% endfor %}
      {% if ns.act %}🔋 **Nu: {{ ns.act.act }}** {{ ns.act.start }}–{{ ns.act.stop }}
      {% elif ns.td %}⏱️ **Volgende: {{ ns.td.act }}** {{ ns.td.start }}–{{ ns.td.stop }} (vandaag)
      {% elif ns.tmr %}⏱️ **Volgende: {{ ns.tmr.act }}** {{ ns.tmr.start }}–{{ ns.tmr.stop }} (morgen)
      {% else %}⏱️ Geen gepland venster
      {% endif %}
      {% if ns.mlist %}📅 **Morgen ({{ nls[tmr] }})**{% for w in ns.mlist | sort(attribute='start') %}<br>{{ w.act }} {{ w.start }}–{{ w.stop }}{% if w.why %}<br><span style="font-size:12.5px;opacity:.65">{{ w.why }}</span>{% endif %}{% endfor %}
      {% else %}📅 **Morgen ({{ nls[tmr] }}):** geen vensters
      {% endif %}
```

The `markdown` card re-renders whenever one of the entities it reads changes; the
window times themselves rarely change, so add a hidden reference to a
frequently-updating entity (for example the voltage sensor) if you want the
*Nu* / *Volgende* / *Morgen* labels to roll over within a minute:

```yaml
<span style="display:none">{{ states('sensor.goodwe_time_of_use_laagste_celspanning') }}</span>
```

## Register map

See [`docs/registers.md`](docs/registers.md) for the full register layout and the
day-mask encoding.

## Troubleshooting

- **Cannot connect.** Check the dongle IP, that it is reachable
  (`ping 192.168.20.13`) and that nothing else is holding the dongle. The dongle
  only answers one request at a time and cannot tell which client a reply belongs
  to, so when the official GoodWe integration polls it at the same time you may
  see occasional timeouts. The client retries automatically, ignores replies that
  answer somebody else's request and confirms every write by reading it back.
- **Writes seem to do nothing.** Time-of-Use only runs while the inverter is in
  ECO mode — make sure `switch.goodwe_time_of_use_eco_mode` is on
  (`work_mode = 3`).
- **Enable debug logging:**

  ```yaml
  logger:
    logs:
      custom_components.goodwe_tou: debug
  ```

## Disclaimer

This integration writes to your inverter over an undocumented local protocol.
It has been tested on a single GW10K-ET. Use it at your own risk, and keep the
SEMS portal or the inverter keypad available as a fallback.

## License

MIT — see [LICENSE](LICENSE).
