# TOU planning algorithm (draft spec, 2026-12-11)

Status: **draft / incomplete** (captured from user request; not implemented as written).

## Goal

Minimize electricity cost by using battery capacity to move energy from cheap slots to expensive slots, based on real past usage and forecasted future usage.

## Inputs

- Price slots: 15-minute slots, up to 2 x 96 (today + tomorrow) from supplier (e.g. Tibber day-ahead/all-in as configured).
- **Buy and sell prices must stay separate** (they can diverge because of tax/fee calculations):
  - **Buy/import price** = price for energy taken from grid (used for charging/consumption decisions).
  - **Sell/export price** = price received for energy exported to grid (used for discharge/export decisions).
  - Tax calculations (VAT/energy tax/netting/saldering rules/supplier fees) are applied **on top** of the market price to produce these two effective prices per slot.
- House load per slot (kWh):
  - **Past slots:** real measured energy usage.
  - **Future slots:** average from previous days with the same outdoor temperature, derived from historic Home Assistant data.
  - **Unknown future prices/timeslots (e.g. tomorrow not yet known):** use predicted energy usage from a day with the same *predicted temperature* as that tomorrow day, and use that as the load estimate.
- Battery/inverter limits (config): max charge power, max discharge power (example: 7 kW), effective battery capacity, RTE/efficiency, SOC/reserve limits.
- Current time (`now`).

## Horizon / recalculation rules

- Calculation starts at `now` (current 15-minute boundary).
- **No past timeslots** may be used in the 15-minute recalculation.
- Available horizon = `now` until **midnight next day** (all remaining today slots + tomorrow slots when available).
- If tomorrow prices are not available: assume tomorrow is about the same as today (use today's prices as guess). For unknown future timeslots, use predicted energy usage of a day with the same predicted temperature as that tomorrow day.
- When new dynamic prices become available, next recalculation uses the new prices.
- Every 15-minute interval: replace previous slot estimate with real measured energy usage, then rerun the whole calculation.

## Core algorithm (as requested)

1. **Sort slots** by price (highest to lowest for deficit/expensive side; lowest to highest for source/cheap side).
2. **Walk expensive slots from highest price downward** and determine house energy need for that slot.
3. For each expensive slot, find cheapest slot(s) that can provide compensation:
   - Energy in the cheap slot already used by the house cannot compensate the expensive slot.
   - Available charge energy in cheap slot = `max_charge_energy_per_15min - house_load_cheap_slot` (limited by config max power/capacity).
   - Apply RTE/efficiency loss (example: 5.8 kWh available -> ~5.7 kWh effective).
   - Cost comparison uses **effective buy price** (incl. tax/fees) for the cheap charging slot and **avoided buy price** for the expensive slot.
   - If available effective energy >= expensive-slot need: charge enough (or max, per decision) and keep surplus for next expensive slot.
   - If not enough: use surplus/next cheapest slots until covered.
4. **Carry surplus** to next highest slot. If surplus already covers next expensive slot need, do not consume another cheap slot.
5. Continue until expensive slots are evaluated.
6. **Adjacency/capacity check:** when highest and lowest matched slots are next to each other, know exact energy needed; if <= effective battery capacity, plan is feasible.
7. **Export/discharge for profit (only after needs covered and capacity available):**
   - Discharge at highest-price slots using **sell/export price** (separate from buy price).
   - Capped by configured max discharge (example 7 kW) and by house consumption: exportable = `max_discharge - house_load` for that slot (rest serves house).
   - Export is only worthwhile when effective sell/export price covers battery cost/RTE and tax rules; tax calculations sit on top of this matching result.
   - Consume surplus until exhausted.
8. **Merge neighbouring slots** with same action/amount into windows (e.g. 06:00-06:15 charge + 06:15-06:30 charge => 06:00-06:30 charge).
9. **Output:**
   - Charging/discharging table shown to user.
   - Explanation log: which timeslot compensates which timeslot.
   - Inverter gets 2 15-minute slots: previous 15 minutes and current slot (or next programmed slot); send 1 minute before slot end.

## Example (from request)

- Expensive slot house load: 3.5 kWh.
- Cheap slot house load: 1.2 kWh.
- Max charge: 7 kW (=> 1.75 kWh per 15 min at full power; request text uses kWh values - confirm units).
- Available in cheap slot: 7.0 - 1.2 = 5.8 kWh (before RTE), 5.7 kWh effective after RTE.
- Compensates 3.5 kWh, surplus 2.2/2.3 kWh.
- Next expensive slot needs 2.2 kWh => covered by surplus, no new cheap slot consumed.
- Next expensive slot uses leftover 0.1 kWh and then needs energy from next cheapest slot.

## Interpretation (my reading)

- This is a **greedy energy-matching** planner: sort prices, match expensive demand with cheapest available charging capacity, carry surplus forward.
- The unit of planning is the **15-minute slot** (not just 4 contiguous inverter windows). Inverter windows are a projection of slot actions.
- “Compensation” means: charge earlier in a cheap slot so battery can cover house load in an expensive slot (avoid grid import at high price).
- Export is secondary: only after self-consumption compensation is satisfied and spare capacity remains.
- The plan is rolling: every 15 minutes, replace estimates with measured data and recompute from `now` forward.
- Tomorrow-price-missing fallback is explicit: copy today’s prices as assumption, mark as guessed, replace when real prices arrive.

## Gaps / decisions needed before implementation

- Units in example: 7 kW max for 15 minutes is 1.75 kWh, but example uses 7 kWh/5.8 kWh. Need to confirm whether matching is in kW, kWh per slot, or kWh per hour.
- Buy/sell/tax price model: define exact per-slot formulas for effective import and export prices (VAT, energy tax, supplier fee, saldering/netting, fixed adders) and which one is used for “avoid buying” vs “sell to grid”.
- How to represent “charge max so energy is available at high price” when surplus already exists (charge now vs later)?
- Battery SOC/capacity constraints (min SOC, target SOC, current SOC, reserve) must cap surplus/charge.
- Multiple cheap slots may be needed for one expensive slot; ordering/tie-breakers must be deterministic.
- “Same outdoor temperature” matching needs a defined temperature bin/source and fallback when no history exists.
- Past energy usage source (P1/GoodWe/HA sensor) and exact field mapping must be defined.
- Export uses “surplus after covering needs” — define whether this means SOC surplus, economic surplus, or both.
- Inverter still has limited windows/registers; slot schedule must be projected to ABC/rolling windows safely.
- Logging format for “slot X compensates slot Y” (and kWh/€ values) needs schema.

## Comparison with previous/current spec

| Topic | Previous/current (README/optimizer) | Proposed draft |
|---|---|---|
| Planning method | Window-based: choose cheap/expensive contiguous windows (max windows) and simulate horizon cost | Slot-by-slot greedy matching: sort by price, match expensive slots with cheapest available slots, carry surplus |
| Horizon | `now` to end of tomorrow (horizon_end); optimizer filters future slots | Same horizon (`now` -> midnight next day), explicitly no past slots in 15-min recalc |
| Load input | Measured quarter-hour profile average (fallback standby); simulation uses profile | Past = real measured usage; future = average of previous days with same outdoor temperature |
| Tomorrow prices missing | Depends on available price slots; no explicit “copy today prices” rule in README | Explicit fallback: guess with historic usage + same prices as today until real prices arrive |
| Past slots | Optimizer ignores past (`slot.time >= now`); plan storage recently fixed to keep past windows/slots | Past never recalculated; used only as real data input |
| Charge/discharge sizing | Charge/discharge windows sized by power/profile/SOC/target; export cap per day; spread/battery-cost rules | Per-slot available energy = max power minus house load, minus RTE; surplus carried across expensive slots |
| Export | Only when spread clears min threshold; limited by export cap and simulation | Only after needs covered and capacity available; export limited by max discharge minus house load |
| Output | 4/8 windows + reasons/notes + slot schedule/ABC projection | Explicit slot list with compensation pairing explanation + merged windows |
| Inverter write | Rolling/ABC windows, 15-min flow exists | 2 slots (previous + current/next) sent 1 min before slot end (needs alignment with current ABC logic) |
| Logging | Plan reasons/notes/activity log; no slot-to-slot compensation mapping | Must log which timeslot compensates which timeslot |

## Bottom line

The proposed spec is more explicit and deterministic about **per-slot energy matching** than the current window/simulation optimizer. It fits the 15-minute reality better, but it needs unit clarification and must be mapped onto existing SoC/safety constraints and the inverter’s limited window model before code changes.
