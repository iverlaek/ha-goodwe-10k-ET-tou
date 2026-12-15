# PV/planner fixes (HA 20.112, deployed 2026-12-15)

Applied to the **deployed 3.0.15x** `goodwe_tou` bundle on HA 20.112 (not this repo's 3.0.86 source). Repo port still needed.

## Problems

1. **SOC-forecast showed no PV recharge tomorrow (bell curve missing / tiny).**
   - `forecast_soc` simulated PV as `pv_kw = pv_kwh_slot * 0.5 / hours` and only subtracted PV from load (`net_load = max(0, load-pv)`). It never added PV surplus to battery SOC. The `*0.5` was an intentional safety margin (PV forecast uncertainty) but the unit handling and missing surplus charge made PV effect almost invisible.
   - PV hourly-profile fallback distributed day totals over **07:00–21:00** (hardcoded). In December that adds PV after sunset (~16:30) and flattens the peak.
   - PV reliability factor (new) fell back to 0.5 because `sensor.energy_production_today` had no recorder statistics; actual daily PV (`sensor.total_pv_generation` change) was available (0.6–3.3 kWh recent days) while tomorrow forecast was 14 kWh.

2. **Planner did not pre-charge before expensive hours when price spread was small.**
   - Slot-match plan computed deficits only; with `deficits=0` it relied on a precharge step. Precharge used a narrow cheap band (`min + 30% of spread`), which becomes too restrictive when spread is small. Result: no/full buffer not charged, SOC low at expensive hours.

3. **Decision visibility in logs was poor.**
   - Plan decisions/notes were not consistently logged as readable decision lines.

## Fixes (deployed)

- `optimizer.py` (`forecast_soc`): keep PV safety margin, fix PV kWh/slot → kW conversion, and charge battery with PV surplus (`+ surplus_pv_kw * rte`, clamped by SOC limits). PV profile is reliability-scaled by coordinator.
- `coordinator.py`:
  - PV reliability factor from last 10 days: `actual/forecast` daily ratio (`sensor.total_pv_generation` day `change` vs `sensor.energy_production_today` day max/mean/state). Drops min+max ratio outliers when enough samples; clamp 0.3–1.2; fallback 0.85 when no stats.
  - Reliability factor applied to PV forecast profile (planning + SOC forecast) and remaining-PV credit; not applied to manual PV reference-date override.
  - PV fallback daylight window is month-based (NL/BE): Dec 08:00–17:00 etc., so PV stops around sunset.
  - Real-time lux adjustment (optional/auto-detected): `sensor.bresser_7in1_33868_illuminance` (or `pv_irradiance_entity` option). Scales **today remaining** PV slots + PV credit by `clamp(lux/expected, 0.2..1.2)`, expected = learned clear midday lux reference × daylight sine curve.
  - INFO logs: plan summary/windows/notes/reasons, PV reliability factor ratios, PV lux ratio.
- `optimizer.py` (slot-match planner): precharge uses median-price threshold (cheap half, cheapest-first) instead of narrow 30% spread band; keeps target/buffer precharge across the same today+tomorrow horizon.

## Notes / risks

- Fallback 0.85 is used when forecast-history stats are unavailable; factor becomes data-driven when stats exist.
- Lux reference learns from bright midday observations; sensor placement/shading can bias ratio (clamped).
- Net SOC rise only happens when PV power exceeds house load at that moment; with ~1.5 kW baseload and 14 kWh winter PV the curve may show reduced drain / small bump, not a full recharge.
- Changes were deployed and HA restarted on 20.112; not ported to this repo source.

## Update (load anchor + sun log)

- **Problem:** today actual evening load (~1.7 kW) was much higher than temp-binned profile average (10°C bin, 12.8 kWh/day ≈ 0.53 kW avg), so SOC forecast dropped too slowly.
- **Fix:** for today's remaining slots, anchor profile to live `sensor.house_consumption` (`scale = clamp(live/profile_now, 0.7..2.5)`). Tomorrow keeps historical same-temperature profile. Sunrise/sunset (`sun.sun`) logged in `TOU plan` / `TOU forecast load`.
- **Caveat:** scaling is applied to flat 96-slot profiles; temp-bin dict planning path keeps temp-bin logic (not rescaled the same way).

## Update (load scaling)

- **Problem:** tomorrow forecast still used low historical temp-bin average, so it underestimated vs current real house load.
- **Fix:** scale load-profile shape to live `sensor.house_consumption` (`clamp(live/profile_now, 0.7..2.5)`) for full 96-slot shape (forecast + planning, flat and temp-bin dict). Keeps same-temp/day shape but matches current load level.
- **Logging:** `sunrise/sunset` and `live_load` added to plan/forecast logs.
- **Note:** temporary spikes can overestimate (clamped). “30 kWh in 15 min” report was stale frontend cache (Ctrl+Shift+R).
