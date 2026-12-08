# Upstream blueprint reference

Source: [jan-trnka/home-assistant-goodwe-pv-control](https://github.com/jan-trnka/home-assistant-goodwe-pv-control)

Reference material only. These are Home Assistant automation blueprints for GoodWe
PV systems; this integration does not import or copy any of their code. Use the
table as background when one of these behaviours needs to be implemented in
`goodwe_tou`: it says what the upstream automation does and which entity or
service here is the natural place for it. The blueprints themselves were removed
from the HA 55 instance, so GitHub is the source of truth.

| Blueprint | Upstream behaviour | Where it maps here |
| --- | --- | --- |
| [Auto Set DoD](https://github.com/jan-trnka/home-assistant-goodwe-pv-control/blob/main/auto_set_dod.yaml) | Adjusts battery depth of discharge from today's PV forecast | Depth-of-discharge number from the core GoodWe integration, plus the PV forecast already used by the planner |
| [Fully Charge Battery Once a Week](https://github.com/jan-trnka/home-assistant-goodwe-pv-control/blob/main/battery_fully_charge.yaml) | Forces a 100 % charge if the battery was not full in the past week | Window power `-100` with the appropriate days, then `button.goodwe_time_of_use_apply_to_inverter`; battery SoC sensor for the weekly check |
| [Disable Overflow](https://github.com/jan-trnka/home-assistant-goodwe-pv-control/blob/main/disable_overflow.yaml) | Sets export limit to 0 at negative prices and restores it when prices turn positive | Export-limit number from the core GoodWe integration plus `sensor.goodwe_time_of_use_stroomprijzen` |
| [Discharge Battery to the Grid](https://github.com/jan-trnka/home-assistant-goodwe-pv-control/blob/main/discharge_battery_to_grid.yaml) | At the most expensive hour, enters eco discharge at a calculated power | `button.goodwe_time_of_use_set_cheapest_hours`, `sensor.goodwe_time_of_use_cost_insight` and the signed window power |
| [Eco Discharge When Low Price at Noon](https://github.com/jan-trnka/home-assistant-goodwe-pv-control/blob/main/eco_discharge_when_low_price.yaml) | Moves afternoon overflow to a cheap morning window using PV forecast and prices | The four windows / `sensor.goodwe_time_of_use_plan`; the planner already treats PV forecast as a discount on bought energy |
| [Time to Use Overflow](https://github.com/jan-trnka/home-assistant-goodwe-pv-control/blob/main/time_to_use_overflow.yaml) | Signals when surplus PV is available for a switched load | PV production and consumption sensors; this integration writes schedules, switching a load stays in Home Assistant |
| [Turn Off Eco Discharge When Peak](https://github.com/jan-trnka/home-assistant-goodwe-pv-control/blob/main/turn_off_eco_discharge_when_peak.yaml) | Stops eco discharge when consumption exceeds production | `select.goodwe_time_of_use_mode`, `switch.goodwe_time_of_use_eco_mode` and the periodic re-check in TOU automation |
