# Fix: “Tomorrow” date/price/PV selection (HA 20.112, 2026-12-15)

## Reported symptoms
- On HA 20.112, the **tomorrow** date field could not select tomorrow’s date even when tomorrow prices were already known.
- Same for the **PV forecast** date field.
- After making the date selectable, choosing tomorrow for **prices** showed “Geen Preisdaten…” / no data, while PV loading worked and the temperature/usage field correctly stayed limited to today.

## Scope / where it happened
- Affected the **deployed** planner card on 20.112 (`goodwe-tou-planner-card.js`, deployed 3.0.15x bundle), not the 3.0.86 planner card in this repo (that repo version does not contain the same tomorrow date-picker UI).
- 20.112 had two copies of the planner card JS:
  - `/config/custom_components/goodwe_tou/www/goodwe-tou-planner-card.js` (integration bundle, auto-registered via `add_extra_js_url` as `/goodwe_tou/goodwe-tou-planner-card.js?v=<manifest version>`)
  - `/config/www/goodwe_tou/goodwe-tou-planner-card.js` (manual Lovelace resource `/local/goodwe_tou/goodwe-tou-planner-card.js?v=...`)
- Both must be kept in sync; the integration bundle is the one auto-loaded.

## Root causes
1. **UTC date bug (date pickers disabled tomorrow).**  
   “Today/tomorrow” ISO dates were computed with `new Date().toISOString().slice(0,10)` (UTC). In CET/CEST this is the wrong local calendar day around midnight, so the `type="date"` `max` for the tomorrow price/PV pickers was computed as local-today instead of local-tomorrow, blocking tomorrow selection.

2. **Tomorrow price fallback missed flat `prices` attribute.**  
   Manual price loading checked history first; on history miss it fell back to sensor state only via `raw_tomorrow/tomorrow/prices_tomorrow` (and only for tomorrow). The `sensor.goodwe_time_of_use_stroomprijzen` (Tibber) sensor exposes a flat `prices` list (`time`/`price`, containing today+tomorrow). The fallback found nothing for tomorrow → “no price data”. PV used a different path, so PV worked.

3. **Scope bug introduced during fix (temporary blank screen).**  
   `localIsoDate()` was first defined only inside `_build()` but also called from other methods (`_renderCostChips()` etc.), causing a runtime `ReferenceError` and a blank card. Fixed by defining `localIsoDate()` at module scope.

4. **Stale frontend / wrong copy loaded.**  
   The manual `/local/...` copy was updated first while the integration bundle `/goodwe_tou/...` (auto-registered) was still old, so the browser kept running the old card. After fixing both copies, the service worker still cached the auto-registered URL because the manifest version (URL `?v=`) was unchanged; bumping the manifest version forced a new URL.

## Fix (applied on 20.112 deployed bundle)
- Added module-scope `localIsoDate()` and replaced UTC calendar-date `toISOString().slice(0,10)` uses with local-date formatting for date-picker defaults/max checks and day comparisons.
- Generalized price-state fallback to `_priceSlotsFromStateForDate(entityId, isoDate)`: reads `raw_tomorrow/tomorrow/prices_tomorrow/raw_today/today/prices_today/prices` and filters to the requested date; used by both “has data” check and price loading fallback.
- Updated both JS copies on 20.112, bumped manifest version (cache-bust for auto-registered resource), updated Lovelace resource `?v=`, restarted HA.

## Verification / evidence
- `sensor.goodwe_time_of_use_stroomprijzen` on 20.112 contained 192 15-min slots covering today+tomorrow (`2026-12-15T00:00:00+01:00` through `2026-12-16T23:45:00+01:00`).
- `sensor.energy_production_tomorrow` was available (14.764 kWh).
- After the final fix, HA 20.112 served card v3.0.161 and the browser loaded v3.0.161.

## Follow-up
- Port the same fix into the source branch/build that produces the 3.0.15x planner card (this repo’s planner card is currently 3.0.86 and lacks this date-picker UI).
- When changing card JS, keep integration bundle and `/config/www` copy in sync, bump card version + Lovelace resource `?v=`, and bump manifest version when the auto-registered frontend URL must be cache-busted.
