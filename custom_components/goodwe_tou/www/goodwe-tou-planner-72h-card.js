/*
 * goodwe-tou-planner-card
 *
 * A planner for the Goodwe Time-Of-Use optimiser integration.
 *
 * One 24-hour timeline (00:00-24:00) for a chosen day, with a week strip on
 * top to pick the day. The four inverter windows are drawn as four compact,
 * log-like rows ("sliders") on that same axis:
 *
 *   - each row shows the window number, a Laden/Ontladen button, the power
 *     percentage, the start and stop time, and the days it runs on;
 *   - the bar under the row is the slider: drag the left/right handle to move
 *     the start/stop. Windows snap to quarter hours and can never overlap:
 *     a handle stops at the neighbouring window;
 *   - an unconfigured window is grey and stays collapsed until it is set
 *     active; a window that has already passed today is greyed, tagged
 *     "afgelopen" and moved to the bottom of the list.
 *
 * The timeline's grey background is the inverter's **general mode**: outside
 * the windows the GoodWe is not in a Time-of-Use block. A summary band above
 * the rows shows this at a glance (grey = general mode, red = charging,
 * green = discharging), together with what the inverter is doing *now*.
 *
 * The number of a window is the number in the inverter; the card only reorders
 * the rows on screen (expired/inactive windows drop down) and writes every
 * window back to its own number.
 *
 * Buttons at the bottom:
 *   - "Lezen van omvormer" pulls the live schedule from the inverter;
 *   - "Optimale prijzen berekenen" computes the optimum into a side-by-side
 *     preview, without changing the editable rows or writing anything;
 *   - "Toepassen" writes the editable (current) schedule;
 *   - "Optimum toepassen" writes the computed optimum.
 *
 * A deviating hand-edited schedule needs a reason before it can be written;
 * the reason, the plan summary and its weather/PV notes go into the activity log.
 *
 * The price graph above the timeline plots the day's quarter-hour prices.
 * Hovering it draws a crosshair and a readout with the price (and whether the
 * plan is charging or discharging) at the nearest quarter hour.
 *
 * Configure with:
 *
 *   type: custom:goodwe-tou-planner-card
 *   title: Laadplanning                                  # optional; " (Version x.y.z)" is appended
 *   prefix: goodwe_time_of_use                           # optional
 *   price_entity: sensor.average_electricity_price       # optional
 *   slot_minutes: 15                                     # optional, timeline granularity
 *   spread_ct: 20                                        # optional, minimum export spread (ct/kWh)
 *   battery_cost_ct: 5                                   # optional, battery wear (ct/kWh)
 *   rte_pct: 85                                          # optional, round-trip efficiency (%)
 */

const CARD_VERSION = "4.1.0";
const PREFIX_DEFAULT = "goodwe_time_of_use";
const MAX_WINDOWS = 8;
const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DAY_MINUTES = 1440;
// Same defaults as the cost card; used only for the side-by-side estimate.
const CHARGE_KW = 6;
const DISCHARGE_KW = 6;
const BATTERY_COST = 0.05;
// The inverter has no pause mode; a 1% trickle charge stands in for one.
const PAUSE_MAX_PCT = 2;
// The fourth battery mode is no forced flow at all: the house uses its own
// solar/battery power, i.e. self consumption (general mode on the inverter).
const MODES = ["charge", "discharge", "pause", "general"];

// Everything the card says, per language. The Dutch table mirrors the original
// card text exactly; the English table is the translation. A value may be a
// function when it takes an argument (a day label, a window number).
const LANGS = new Proxy({en:{},nl:{},de:{}}, { get(_t, prop){ const src = (window.GOODWE_TOU_I18N && window.GOODWE_TOU_I18N.en) ? window.GOODWE_TOU_I18N : _t; return src[prop]; }, has(_t, prop){ const src = (window.GOODWE_TOU_I18N && window.GOODWE_TOU_I18N.en) ? window.GOODWE_TOU_I18N : _t; return prop in src; } });

// Map any language tag (nl, nl-NL, en-GB, ...) onto a language we ship.
const resolveLangCode = (value) => {
  const code = String(value || "").toLowerCase().replace('_','-');
  const base = code.split('-')[0];
  const available = (typeof LANGS !== 'undefined') ? LANGS : (window.GOODWE_TOU_I18N || {});
  if (available[code]) return code;
  if (available[base]) return base;
  return "en";
};

const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const pad = (value) => String(value).padStart(2, "0");
const escapeHtml = (value) =>
  String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

const startOfDay = (date) => {
  const copy = new Date(date);
  copy.setHours(0, 0, 0, 0);
  return copy;
};
const addDays = (date, days) => {
  const copy = new Date(date);
  copy.setDate(copy.getDate() + days);
  return copy;
};

const localIsoDate = (d) => {
  const x = new Date(d);
  const y = x.getFullYear();
  const m = String(x.getMonth() + 1).padStart(2, "0");
  const da = String(x.getDate()).padStart(2, "0");
  return `${y}-${m}-${da}`;
};
// Monday = 0 ... Sunday = 6.
const weekdayIndex = (date) => (date.getDay() + 6) % 7;
const hm = (date) => `${pad(date.getHours())}:${pad(date.getMinutes())}`;
const fmtHM = (time) => `${pad(time.h)}:${pad(time.m)}`;
const parseHM = (text) => {
  const parts = String(text || "0:0").split(":");
  return {
    h: clamp(Number(parts[0]) || 0, 0, 23),
    m: clamp(Number(parts[1]) || 0, 0, 59),
  };
};
const minutesOf = (time) => time.h * 60 + time.m;
const timeOf = (minutes) => ({
  h: Math.floor(minutes / 60),
  m: minutes % 60,
});

const expandDays = (text) => {
  const value = String(text || "").toLowerCase();
  if (value.includes("all") || value.includes("every") || value.includes("mon-sun")) {
    return new Set(DAY_KEYS);
  }
  if (value.includes("weekday")) return new Set(DAY_KEYS.slice(0, 5));
  if (value.includes("weekend")) return new Set(DAY_KEYS.slice(5));
  if (!value || value === "none" || value === "off" || value === "-") return new Set();
  return new Set(DAY_KEYS.filter((key) => value.includes(key)));
};

const STYLES = `
  :host { display: block; }
  ha-card { background: rgba(76,175,80,0.10) !important; border: 1px solid rgba(76,175,80,0.35); position: relative; padding: 16px; user-select: text; -webkit-user-select: text; }
  button, input, select, textarea, .handle, .modebtn, .rw-indicator, .addbtn, .delbtn { user-select: none; -webkit-user-select: none; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; }
  .title-wrap { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; }
  .title { font-size: 1.35rem; font-weight: 700; color: var(--primary-text-color); user-select: text; -webkit-user-select: text; cursor: text; }
  .pwr-chip { display: inline-flex; align-items: center; gap: 4px; height: 32px; padding: 0 10px; border-radius: 16px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); font-size: .78rem; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .pwr-chip ha-icon { --mdc-icon-size: 18px; color: var(--primary-text-color); }
  .pwr-chip .pwr-val { color: var(--primary-text-color); }
  .modes { display: flex; gap: 6px; flex-shrink: 0; }
  .modebtn { font: inherit; font-size: .78rem; padding: 5px 10px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--secondary-text-color); cursor: pointer; }
  .modebtn.active { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 600; }
  .modebtn.toggle { width: 32px; height: 32px; padding: 0; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; }
  .modebtn.toggle.on { background: var(--success-color, #16a34a); border-color: var(--success-color, #16a34a); color: #fff; }
  .modebtn.toggle.off { background: var(--error-color, #dc2626); border-color: var(--error-color, #dc2626); color: #fff; }
  .modebtn.toggle ha-icon { --mdc-icon-size: 20px; }
  .modebtn.manual { min-width: 32px; height: 32px; padding: 0 8px; border-radius: 16px; font-size: .72rem; font-weight: 600; }
  .modebtn.manual.auto { background: var(--success-color, #16a34a); border-color: var(--success-color, #16a34a); color: #fff; }
  .modebtn.manual.permanent { background: var(--error-color, #dc2626); border-color: var(--error-color, #dc2626); color: #fff; }
  .modebtn.manual.until_tomorrow { background: #f59e0b; border-color: #f59e0b; color: #111; }
  .rw-indicator { width: 32px; height: 32px; padding: 0; border-radius: 50%; border: 1px solid transparent; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; font: inherit; }
  .rw-indicator.ro { background: #e53935; border-color: #e53935; color: #fff; }
  .rw-indicator.rw { background: #43a047; border-color: #43a047; color: #fff; }
  .rw-indicator ha-icon { --mdc-icon-size: 20px; }

  .plans { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .plan { padding: 12px; border: 1px solid var(--divider-color); border-radius: 12px; background: var(--secondary-background-color); }
  .planhead { margin: 0 0 4px; font-size: .86rem; font-weight: 600; color: var(--primary-text-color); }
  .soc { display: flex; align-items: center; gap: 6px; height: 22px; margin-bottom: 8px; }
  .soc ha-icon { --mdc-icon-size: 20px; color: var(--primary-color); }
  .soc .btemp { display:flex; align-items:center; gap:2px; font-size:.72rem; color:var(--secondary-text-color); white-space:nowrap; }
  .soc .btemp .ticon { --mdc-icon-size: 18px; color: var(--primary-text-color, #fff); }
  .soc .btemp.cold .ticon { color: #42a5f5; }
  .soc .btemp.hot .ticon { color: #ef5350; }
  .soc .btemp .tvals { font-variant-numeric: tabular-nums; }
  .soc .label { font-size: .72rem; color: var(--secondary-text-color); white-space: nowrap; min-width: 90px; }
  .soc .pct { font-size: 1rem; font-weight: 700; font-variant-numeric: tabular-nums; min-width: 42px; white-space: nowrap; flex: 0 0 auto; }
  .soc .track { position: relative; flex: 0 0 45%; margin-left: auto; height: 16px; border-radius: 8px; overflow: hidden; background: linear-gradient(90deg, #dc2626 0%, #f59e0b 50%, #16a34a 100%); }
  .soc .tail { position: absolute; top: 0; right: 0; bottom: 0; background: rgba(0, 0, 0, .55); }
  .soc .mark { position: absolute; top: 0; bottom: 0; width: 2px; background: #fff; }
  @media (max-width: 900px) { .plans { grid-template-columns: 1fr; } }

  .hint { font-size: .76rem; color: var(--secondary-text-color); margin-bottom: 8px; min-height: 1.1em; }

  .ruler { position: relative; height: 22px; }
  .ruler .tick { position: absolute; top: 13px; bottom: 0; width: 1px; background: var(--divider-color); opacity: .6; }
  .ruler .tick.major { top: 8px; opacity: 1; }
  .ruler .tlabel { position: absolute; top: 0; transform: translateX(-50%); font-size: .74rem; color: var(--secondary-text-color); }

  .prices { position: relative; height: 256px; margin: 2px 0 6px; display: grid; grid-template-columns: 34px 1fr 34px; gap: 4px; }
  .prices .yaxis { position: relative; }
  .prices .ylab { position: absolute; right: 2px; transform: translateY(50%); font-size: .74rem; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
  .prices .yaxis.right .ylab { right: auto; left: 2px; color: #4fc3f7; }
  .prices .plot { position: relative; border-radius: 6px; background: var(--card-background-color, var(--secondary-background-color)); overflow: hidden; }
  .prices .grid { position: absolute; left: 0; right: 0; height: 1px; background: var(--divider-color); opacity: .45; }
  .prices .grid.zero { opacity: .9; background: var(--secondary-text-color); }
  .pbar { position: absolute; bottom: 0; border-radius: 2px 2px 0 0; opacity: .85; }
  .prices .crosshair { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--primary-text-color); opacity: 0; pointer-events: none; z-index: 2; }
  .prices .crosshair.show { opacity: .5; }
  .prices .hoverdot { position: absolute; width: 8px; height: 8px; margin: -4px 0 0 -4px; border-radius: 50%; background: var(--primary-color); border: 1.5px solid var(--card-background-color, #fff); opacity: 0; pointer-events: none; z-index: 3; }
  .prices .hoverdot.show { opacity: 1; }
  .prices .tooltip { position: absolute; pointer-events: none; transform: translate(-50%, -115%); background: var(--card-background-color, #fff); color: var(--primary-text-color); border: 1px solid var(--divider-color); border-radius: 6px; padding: 3px 7px; font-size: .74rem; font-variant-numeric: tabular-nums; white-space: pre; text-align: left; box-shadow: 0 1px 4px rgba(0, 0, 0, .3); opacity: 0; transition: opacity .08s linear; z-index: 4; }
  .prices .tooltip.show { opacity: 1; }
  .prices .tooltip.below { transform: translate(-50%, 10px); }
  .ruler,
  .band,
  .wtrack { margin-left: 38px; margin-right: 38px; }

  .band { position: relative; height: 28px; border-radius: 6px; background: var(--secondary-background-color); overflow: hidden; margin-bottom: 4px; display:flex; cursor: pointer; user-select:none; }
  .band .slot { flex:1 1 0; height:100%; border-right:1px solid rgba(255,255,255,0.04); box-sizing:border-box; }
  .band .slot.charge { background: linear-gradient(180deg, #ef5350, #b71c1c); }
  .band .slot.compensate { background: linear-gradient(180deg, #ab47bc, #6a1b9a); }
  .band .slot.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .band .slot.extra_charge { background: linear-gradient(180deg, #ab47bc, #6a1b9a); }
  .band .slot.protective_charge { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .band .slot.off { background: transparent; }
  .band .now { position: absolute; top: -2px; bottom: -2px; width: 2px; background: var(--primary-color); z-index: 2; pointer-events:none; }
  .band .pending { position: absolute; top: -2px; bottom: -2px; width: 3px; background: #ff9800; z-index: 3; pointer-events:none; }
  .bandcap { display: flex; justify-content: space-between; gap: 10px; font-size: .86rem; color: var(--secondary-text-color); margin-bottom: 10px; }
  .bandcap .nowmode { font-weight: 600; color: var(--primary-text-color); }
  .daycost { font-size: .86rem; color: var(--secondary-text-color); margin: -4px 0 8px; min-height: 1em; font-variant-numeric: tabular-nums; }
  .addrow { margin: 4px 0 8px; position: relative; }
  .addbtn { font: inherit; font-size: .78rem; padding: 4px 10px; border-radius: 8px; border: 1px solid #2e7d32; background: #2e7d32; color: #fff; cursor: pointer; }
  .addmenu { display: none; position: absolute; z-index: 5; top: 100%; left: 0; margin-top: 4px; background: var(--card-background-color, #1e1e1e); border: 1px solid var(--divider-color); border-radius: 8px; padding: 6px; min-width: 220px; box-shadow: 0 4px 12px rgba(0,0,0,.3); }
  .addmenu.show { display: flex; flex-direction: column; gap: 4px; }
  .addmenu button { font: inherit; font-size: .75rem; padding: 6px 8px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); cursor: pointer; text-align: left; }
  .addmenu button.charge { border-color: #c62828; color: #ef5350; }
  .addmenu button.compensate { border-color: #6a1b9a; color: #ce93d8; }
  .addmenu button.discharge { border-color: #2e7d32; color: #66bb6a; }
  .addmenu button.hold { border-color: #1565c0; color: #42a5f5; }
  .addmenu button.eco { border-color: #757575; color: #bdbdbd; }

  .rows { display: flex; flex-direction: column; }
  .wrow { padding: 6px 0; border-top: 1px solid var(--divider-color); }
  .wrow:first-child { border-top: none; }
  .wrow.off { opacity: .5; }
  .wrow.dim { opacity: .6; }
  .wrow.expired { opacity: .6; }

  .wmeta { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: .78rem; }
  .wnum { font-weight: 700; color: var(--primary-text-color); min-width: 12px; }
  button.mode { font: inherit; font-size: .72rem; padding: 2px 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--secondary-text-color); cursor: pointer; }
  button.mode.charge { background: #c62828; border-color: #c62828; color: #fff; }
  button.mode.compensate { background: #7b1fa2; border-color: #7b1fa2; color: #fff; }
  button.mode.discharge { background: #2e7d32; border-color: #2e7d32; color: #fff; }
  button.mode.extra_charge { background: #6a1b9a; border-color: #6a1b9a; color: #fff; }
  button.mode.protective_charge { background: #1565c0; border-color: #1565c0; color: #fff; }
  button.mode.pause { background: #1565c0; border-color: #1565c0; color: #fff; }
  button.mode:disabled { cursor: default; }
  .pct { width: 50px; background: transparent; border: 1px solid var(--divider-color); border-radius: 6px; color: var(--primary-text-color); font: inherit; font-size: .74rem; padding: 1px 4px; text-align: right; }
  .wmeta input[type=time], .wmeta input.start, .wmeta input.stop { background: transparent; border: 1px solid var(--divider-color); border-radius: 6px; color: var(--primary-text-color); font: inherit; font-size: .74rem; padding: 1px 3px; width: 52px; }
  .wmeta .dash { color: var(--secondary-text-color); }
  .wcost { font-size: .72rem; color: var(--secondary-text-color); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .wcost.gain { color: #4caf50; }
  .wcost.cost { color: #ef5350; }
  .spacer { flex: 1 1 auto; }
  .wtag { font-size: .7rem; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .wtag.expired { color: var(--warning-color, #ff9800); }
  .wtag.dynamic { color: var(--primary-color, #03a9f4); font-weight: 600; }
  button.toggle { font: inherit; font-size: .7rem; padding: 2px 9px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--secondary-text-color); cursor: pointer; }
  button.toggle.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.daysbtn { font: inherit; font-size: .7rem; padding: 1px 6px; border-radius: 6px; border: 1px dashed var(--divider-color); background: transparent; color: var(--secondary-text-color); cursor: pointer; }

  .wtrack { position: relative; height: 16px; margin-top: 4px; border-radius: 6px; background: var(--secondary-background-color); overflow: hidden; }
  .wtrack .bar { position: absolute; top: 2px; bottom: 2px; border-radius: 4px; background: var(--disabled-color, #9e9e9e); min-width: 8px; }
  .wtrack .bar.charge { background: linear-gradient(180deg, #ef5350, #b71c1c); }
  .wtrack .bar.compensate { background: linear-gradient(180deg, #ab47bc, #6a1b9a); }
  .wtrack .bar.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .wtrack .bar.pause { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .wtrack .bar.expired { filter: grayscale(.75); opacity: .7; }
  .wtrack .blabel { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: .62rem; font-weight: 600; color: #fff; white-space: nowrap; pointer-events: none; text-shadow: 0 1px 2px rgba(0,0,0,.5); overflow: hidden; }
  .wtrack .handle { position: absolute; top: 0; bottom: 0; width: 10px; border-radius: 3px; background: #fff; box-shadow: 0 0 0 1px rgba(0,0,0,.3); cursor: ew-resize; touch-action: none; opacity: 0; transition: opacity .1s; }
  .wtrack .bar:hover .handle, .wtrack .bar.dragging .handle { opacity: 1; }
  .wtrack .handle.left { left: 0; }
  .wtrack .handle.right { right: 0; }
  .wtrack .empty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: .68rem; color: var(--secondary-text-color); }
  .wtrack .nowline { position: absolute; top: -2px; bottom: -2px; width: 2px; background: var(--primary-color); z-index: 4; pointer-events: none; }

  .band .bar { position: absolute; top: 2px; bottom: 2px; border-radius: 4px; background: var(--disabled-color, #9e9e9e); min-width: 8px; z-index: 1; }
  .band .bar.charge { background: linear-gradient(180deg, #ef5350, #b71c1c); }
  .band .bar.compensate { background: linear-gradient(180deg, #ab47bc, #6a1b9a); }
  .band .bar.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .band .bar.pause { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .band .bar.expired { filter: grayscale(.75); opacity: .7; }
  .band .blabel { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: .62rem; font-weight: 600; color: #fff; white-space: nowrap; pointer-events: none; text-shadow: 0 1px 2px rgba(0,0,0,.5); overflow: hidden; }
  .band .handle { position: absolute; top: 0; bottom: 0; width: 10px; border-radius: 3px; background: #fff; box-shadow: 0 0 0 1px rgba(0,0,0,.3); cursor: ew-resize; touch-action: none; opacity: 0; transition: opacity .1s; }
  .band .bar:hover .handle, .band .bar.dragging .handle { opacity: 1; }
  .band .handle.left { left: 0; }
  .band .handle.right { right: 0; }

  .compare { display: none; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--divider-color); user-select: text; -webkit-user-select: text; }
  .compare.show { display: block; }
  .compare h4 { margin: 0 0 8px; font-size: .85rem; font-weight: 600; }
  .compare .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .compare .col { padding: 9px; border-radius: 10px; background: var(--secondary-background-color); }
  .compare .col h5 { margin: 0 0 5px; font-size: .76rem; color: var(--secondary-text-color); }
  .compare .sched { font-size: .72rem; line-height: 1.45; font-variant-numeric: tabular-nums; white-space: pre-line; }
  .compare .cost { margin-top: 6px; font-size: .9rem; font-weight: 700; }
  .compare .basis { font-size: .66rem; color: var(--secondary-text-color); }
  .compare .reason { display: none; margin-top: 10px; }
  .compare .reason.show { display: block; }
  .compare .reason input { width: 100%; box-sizing: border-box; padding: 6px 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color, var(--secondary-background-color)); color: var(--primary-text-color); font: inherit; font-size: .78rem; }
  @media (max-width: 520px) { .compare .cols { grid-template-columns: 1fr; } }

  .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
  .actions button { flex: 1 1 30%; padding: 9px 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; cursor: pointer; }
  .actions button.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .actions button ha-icon { --mdc-icon-size: 18px; color: var(--primary-color); vertical-align: -3px; margin-right: 4px; }
  .actions button:active { transform: translateY(1px); }
  .apply-checks { min-height: 1em; margin-top: 6px; font-size: .9rem; font-weight: 700; color: var(--success-color, #16a34a); letter-spacing: .18em; }
  .apply-status { display:none; margin-top:6px; padding:8px 10px; border-radius:8px; background: var(--secondary-background-color); color: var(--primary-text-color); font-size:.82rem; }
  .apply-status.show { display:block; }
  .apply-status.wait { font-size:1.1rem; font-weight:700; color:#2196f3; animation: gw-blink 1s linear infinite; }
  .todo-list { margin-top:10px; padding:10px; border:1px solid var(--divider-color); border-radius:10px; background: var(--secondary-background-color, rgba(128,128,128,.08)); font-size:12px; }
  .todo-list h4 { margin:0 0 6px 0; font-size:13px; }
  .todo-item { padding:4px 0; border-bottom:1px dashed var(--divider-color); }
  .todo-item:last-child { border-bottom:none; }
  .todo-old { text-decoration: line-through; opacity:.65; }
  .todo-meta { opacity:.75; font-size:11px; margin-bottom:2px; }
  @keyframes gw-blink { 0%,100%{opacity:1} 50%{opacity:.25} }
  .programmed-info { margin-top: 4px; font-size: .82rem; color: var(--secondary-text-color); display: none; align-items: center; gap: 6px; }
  .programmed-info.show { display: inline-flex; }
  .programmed-info .info { display:inline-flex; align-items:center; justify-content:center; width:16px; height:16px; border-radius:50%; border:1px solid var(--secondary-text-color); font-size:.72rem; font-weight:700; line-height:1; }
  .inverter-queue { margin-top: 6px; font-size: .78rem; color: var(--secondary-text-color); line-height: 1.4; }
  .inverter-queue .iq-title { font-weight: 600; color: var(--primary-text-color); margin-bottom: 2px; }
  .inverter-queue .iq-row { font-variant-numeric: tabular-nums; }
  .economics { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 10px; }
  .economics label { flex: 1 1 30%; display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--secondary-text-color); }
  .economics label input { flex: 1 1 auto; min-width: 44px; width: 56px; padding: 6px 4px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color, var(--secondary-background-color)); color: var(--primary-text-color); font: inherit; text-align: right; }
  .error { color: var(--error-color, #d32f2f); font-size: .8rem; margin-top: 8px; min-height: 1em; }
  .reason-modal { display: none; position: absolute; inset: 0; z-index: 10; align-items: center; justify-content: center; background: rgba(0,0,0,.45); }
  .reason-modal.show { display: flex; }
  .reason-modal-box { width: min(420px, 92%); padding: 16px; border-radius: 12px; background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 6px 24px rgba(0,0,0,.3); }
  .reason-modal-box label { display: block; margin-bottom: 8px; font-size: .86rem; }
  .reason-modal-box textarea { width: 100%; box-sizing: border-box; padding: 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; font-size: .9rem; resize: vertical; }
  .reason-modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 12px; }
  .reason-modal-actions button { padding: 7px 14px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; cursor: pointer; }
  .reason-modal-actions button.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }

  .reasons { display: none; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--divider-color); user-select: text; -webkit-user-select: text; }
  .reasons.show { display: block; }
  .reasons h4 { margin: 0 0 8px; font-size: .85rem; font-weight: 600; color: var(--primary-text-color); }
  .reasons .note { font-size: .78rem; color: var(--secondary-text-color); margin-bottom: 8px; }
  .reasons .note + .note { margin-top: -4px; }
  .reasons ul { list-style: none; margin: 0; padding: 0; }
  .reasons li { display: flex; gap: 8px; align-items: flex-start; font-size: .8rem; color: var(--primary-text-color); padding: 5px 0; }
  .reasons li + li { border-top: 1px solid var(--divider-color); }
  .reasons .pill { flex: none; font-size: .7rem; font-weight: 600; padding: 2px 7px; border-radius: 10px; color: var(--text-primary-color, #fff); background: var(--disabled-color, #9e9e9e); }
  .reasons .pill.charge { background: #c62828; }
  .reasons .pill.compensate { background: #7b1fa2; }
  .reasons .pill.discharge { background: var(--warning-color, #ff9800); }
  .reasons .pill.pause { background: #1565c0; }
  .reasons .why { flex: 1 1 auto; }
`;

class GoodweTouPlannerCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = {};
    this._built = false;
    this._dirty = false;
    this._drag = null;
    this._plan = "today";
    this._plans = {};
    for (const key of ["yesterday", "today", "tomorrow"]) {
      this._plans[key] = {
        segs: [],
        rows: [],
        day: 0,
        dayOffset: 0,
        order: [],
        orderKey: "",
        rowsEl: null,
        hintEl: null,
        rulerEl: null,
        pricesEl: null,
        axisEl: null,
        plotEl: null,
        socAxisEl: null,
        tipEl: null,
        bandEl: null,
        bandcapEl: null,
        daycostEl: null,
        crossEl: null,
        dotEl: null,
        priceGeom: null,
        priceHoverPos: null,
        priceUnit: "",
        pendingStartMin: null,
      };
    }
    this._priceSlots = [];
    this._priceGeom = null;
    this._priceHoverPos = null;
    this._lastHoverLog = "";
    this._priceUnit = "";
    this._slot = 15;
    this._now = new Date();
    this._todayIdx = weekdayIndex(this._now);
    this._day = this._todayIdx;
    this._dayOffset = 0;
    this._expectedEndSoc = { today: null, tomorrow: null };
    this._forecastSocPoints = [];
    this._actualSocPoints = [];
    this._forecastSocAt = 0;
    this._p1Today = { importKwh: null, exportKwh: null, at: 0 };
    this._slotSchedule = [];
    this._paintMode = null;
    this._painting = false;
    this._slotScheduleDirtyUntil = 0;
    this._order = [];
    this._orderKey = "";
    this._reasons = [];
    this._notes = [];
    this._reasonsToday = [];
    this._notesToday = [];
    this._reasonsTomorrow = [];
    this._notesTomorrow = [];
    this._yesterdaySnapshot = null;
    this._summary = "";
    this._currentWindows = null;
    this._optimized = null;
    this._differs = false;
    this._reason = "";
    this._applying = false;
    this._optApplied = false;
    this._applyStep = 0;
    this._savedScheme = null;
    this._costCurrent = null;
    this._costOptimal = null;
    this._lang = "en";
    this._langOverride = null;
    if (this._spreadCt === undefined) this._spreadCt = 20;
    if (this._batteryCostCt === undefined) this._batteryCostCt = 5;
    if (this._rtePct === undefined) this._rtePct = 85;
    if (this._maxKw === undefined) this._maxKw = 7;
    if (this._spreadTouched === undefined) this._spreadTouched = false;
    if (this._batteryCostTouched === undefined) this._batteryCostTouched = false;
    if (this._rteTouched === undefined) this._rteTouched = false;
    if (this._maxTouched === undefined) this._maxTouched = false;
    this._onPointerMove = this._onPointerMove.bind(this);
    this._onPointerUp = this._onPointerUp.bind(this);
  }

  async _checkVersion(attempt = 1) {
    if (this._versionChecked) return;
    this._versionChecked = true;
    const maxAttempts = 3;
    try {
      const r = await fetch(`/local/goodwe_tou/goodwe-tou-planner-card.js?_=${Date.now()}`, { cache: "no-store" });
      if (!r.ok) throw new Error("http " + r.status);
      const t = await r.text();
      const m = t.match(/const CARD_VERSION = "([^"]+)"/);
      const latest = m && m[1] ? m[1] : null;
      if (!latest || latest === CARD_VERSION) {
        this._updateAvailable = null;
        return; // up to date / install ok
      }
      const reloadKey = "goodwe_tou_planner_reload_" + latest;
      this._updateAvailable = latest;
      if (sessionStorage.getItem(reloadKey) === "1") {
        // reload was already attempted but version still differs -> install did not take
        this._renderUpdateBanner(`Update niet gelukt: v${latest} beschikbaar, huidig v${CARD_VERSION}.`);
        return;
      }
      // initiate install automatically (kiosk): one reload, then verify
      sessionStorage.setItem(reloadKey, "1");
      window.location.reload();
    } catch (_) {
      if (attempt < maxAttempts) {
        this._versionChecked = false;
        setTimeout(() => this._checkVersion(attempt + 1), 1500 * attempt);
      }
    }
  }

  _renderUpdateBanner(status) {
    const root = this.shadowRoot;
    if (!root) return;
    let el = root.querySelector("#updateBanner");
    if (!this._updateAvailable) { if (el) el.remove(); return; }
    if (!el) {
      el = document.createElement("div");
      el.id = "updateBanner";
      el.style.cssText = "margin:8px 0;padding:8px 10px;border-radius:8px;background:#fff3cd;color:#5f4b00;font-size:.9rem;";
      const head = root.querySelector(".head");
      if (head && head.parentNode) head.parentNode.insertBefore(el, head.nextSibling);
      else root.appendChild(el);
    }
    el.textContent = status;
  }

  setConfig(config) {
    this._config = config || {};
    this._ensureGlobalErrorHook();
    this._checkVersion();
    this._prefix = this._config.prefix || PREFIX_DEFAULT;
    this._langOverride = this._config.language || null;
    this._title = this._config.title || null;
    this._priceEntity = this._config.price_entity || null;
    this._socEntity = this._config.soc_entity || "sensor.battery_state_of_charge";
    this._solarEntity = this._config.solar_entity || "sensor.power_production_now";
    const spreadCt = Number(this._config.spread_ct);
    if (Number.isFinite(spreadCt) && spreadCt >= 0) {
      this._spreadCt = clamp(Math.round(spreadCt), 0, 100);
      this._spreadTouched = true;
    }
    const batteryCostCt = Number(this._config.battery_cost_ct);
    if (Number.isFinite(batteryCostCt) && batteryCostCt >= 0) {
      this._batteryCostCt = clamp(batteryCostCt, 0, 100);
      this._batteryCostTouched = true;
    }
    const rtePct = Number(this._config.rte_pct);
    if (Number.isFinite(rtePct) && rtePct >= 0) {
      this._rtePct = clamp(Math.round(rtePct), 10, 100);
      this._rteTouched = true;
    }
    const maxKw = Number(this._config.max_charge_kw);
    if (Number.isFinite(maxKw) && maxKw >= 0) {
      this._maxKw = clamp(maxKw, 0, 10);
      this._maxTouched = true;
    }
    this._slot =
      Number(this._config.slot_minutes) > 0 ? Number(this._config.slot_minutes) : 15;
    this._built = false;
    if (this._hass) this._build();
  }

  set hass(hass) {
    this._hass = hass;
    const lang = this._resolveLang(hass);
    if (lang !== this._lang) {
      this._lang = lang;
      this._built = false;
    }
    if (!this._built) this._build();
    if (!this._built) return;
    // embedded energy-cost cards (today/tomorrow)
    const _ecCards = {};
    for (const key of ["today", "tomorrow"]) { const ec = this.shadowRoot?.querySelector(`#ecost-${key}`); if (ec) _ecCards[key]=ec; }
    if (!this._ecScale) this._ecScale = {};
    for (const key of ["today", "tomorrow"]) {
      const ec = _ecCards[key];
      if (ec && typeof ec.setConfig === "function") {
        if (!ec._cfgSet) { ec.setConfig({ day: key, sharedScale: this._ecScale, peerCards: _ecCards }); ec._cfgSet = true; }
        ec.hass = hass;
      }
    }

    this._now = new Date();
    this._todayIdx = weekdayIndex(this._now);
    this._loadExpectedSoc();
    this._loadP1Today();

    const priceState = this._priceEntity ? this._state(this._priceEntity) : undefined;
    const priceSig = priceState ? priceState.last_updated : null;
    if (priceSig !== this._priceSig) {
      this._priceSig = priceSig;
      this._priceSlots = this._detectPrices();
    }
    this._loadSlotSchedule();
    for (const key of ["today", "tomorrow"]) {
      this._plan = key;
      this._day = key === "today" ? this._todayIdx : (this._todayIdx + 1) % 7;
      this._dayOffset = key === "today" ? 0 : 1;
      if (key === "today") {
        if (!this._dirty) this._readWindows();
      } else {
        this._readTomorrowWindows();
      }
      this._render();
    }
    this._plan = "today";
    this._segs = this._plans.today.segs || this._segs;
    this._day = this._todayIdx;
    this._dayOffset = 0;
    this._syncEconomics();
    this._renderModes();
    this._renderPower();
    this._renderGrid();
    this._renderCostChips();
    this._renderCompare();
    this._renderReasons();
    this._renderApplyButtons();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 12;
  }

  // -- language ----------------------------------------------------------

  // Card `language:` override, else logged-in HA user/UI language, else English.
  _resolveLang(hass) {
    if (window.goodweTouLang) return window.goodweTouLang(this._hass || this.hass || (typeof hass!=='undefined'?hass:null));
    if (this._langOverride) return resolveLangCode(this._langOverride);
    if (window.goodweTouLang) {
      const l = window.goodweTouLang(hass);
      if (l && l !== 'en') return l;
      // if old goodweTouLang returned en, still prefer explicit HA non-en
    }
    const candidates = hass ? [hass.locale && hass.locale.language, hass.language, hass.user && hass.user.language, hass.selectedLanguage, document?.documentElement?.lang, localStorage.getItem('selectedLanguage'), navigator?.language] : [];
    for (const c of candidates) { const r = resolveLangCode(c); if (r && r !== 'en') return r; }
    for (const c of candidates) { const r = resolveLangCode(c); if (r) return r; }
    return "en";
  }

  _t(key, ...args) {
    const ext = (window.GOODWE_TOU_I18N && (window.GOODWE_TOU_I18N[this._lang] || window.GOODWE_TOU_I18N.en)) || {};
    const table = LANGS[this._lang] || LANGS.en;
    const local = (key in ext ? ext[key] : undefined) ?? table[key];
    let out;
    if (local !== undefined) out = typeof local === "function" ? local(...args) : local;
    else {
      const central = window.GOODWE_TOU_TEXTS && window.GOODWE_TOU_TEXTS[key];
      if (central && typeof central === 'object') {
        const lang = (window.goodweTouLang ? window.goodweTouLang(this._hass) : (this._lang || 'en'));
        out = central[lang] || central.en || key;
      } else out = key;
    }
    if (key === "title" && typeof out === "string") {
      out = out.replace(/\s*\((day ahead|day-ahead)\)\s*/ig, " ").replace(/\s{2,}/g, " ").trim();
      out = out.replace(/\bday[- ]ahead\b/ig, " ").replace(/\s{2,}/g, " ").replace(/\s+([:,.])/g, "$1").trim();
      out = out + " (day ahead)";
    }
    return out;
  }

  _dayLabel(index) {
    return this._t("dayLabels")[index];
  }

  _dayFull(index) {
    return this._t("dayFull")[index];
  }

  _daysToText(set) {
    if (!set || !set.size) return this._t("noDays");
    if (set.size === 7) return this._t("everyDay");
    if (set.size === 5 && DAY_KEYS.slice(0, 5).every((key) => set.has(key))) {
      return this._t("weekdays");
    }
    if (set.size === 2 && DAY_KEYS.slice(5).every((key) => set.has(key))) {
      return this._t("weekend");
    }
    return DAY_KEYS.filter((key) => set.has(key))
      .map((key) => this._dayLabel(DAY_KEYS.indexOf(key)))
      .join(", ");
  }

  _entity(domain, suffix) {
    return `${domain}.${this._prefix}_${suffix}`;
  }

  _state(entityId) {
    return this._hass ? this._hass.states[entityId] : undefined;
  }

  // Dynamic charging owns one reserved window (the last one). Its power is set
  // by the regulator every minute, but its start/stop/days are the schedule, so
  // the row stays editable while the power input becomes read-only.
  _dynamicEnabled() {
    const state = this._state(this._entity("switch", "dynamic_charge"));
    return !!state && state.state === "on";
  }

  _writeBlocked() {
    const state = this._state(this._entity("switch", "block_write"));
    return !!state && state.state === "on";
  }

  _dynamicIndex() {
    return this._dynamicEnabled() ? MAX_WINDOWS - 1 : -1;
  }

  // The conditions live on the Instellingen tab; the planner only reads them.
  _syncEconomics() {
    const read = (suffix, current) => {
      const state = this._state(this._entity("number", suffix));
      if (!state || state.state === "unknown" || state.state === "unavailable") {
        return current;
      }
      const value = Number(state.state);
      return Number.isFinite(value) ? value : current;
    };
    if (!this._spreadTouched) {
      this._spreadCt = read("export_min_spread", this._spreadCt);
    }
    if (!this._batteryCostTouched) {
      this._batteryCostCt = read("battery_cost", this._batteryCostCt);
    }
    if (!this._rteTouched) {
      this._rtePct = read("rte", this._rtePct);
    }
    if (!this._maxTouched) {
      this._maxKw = read("max_charge_power", this._maxKw);
    }
  }

  _selectedKey() {
    return DAY_KEYS[this._day];
  }

  _isToday() {
    return this._day === this._todayIdx;
  }

  _nowMinutes() {
    const now = this._now || new Date();
    return now.getHours() * 60 + now.getMinutes();
  }

  _dayStart() {
    // The two columns are fixed offsets from today; wrapping the weekday alone
    // would put tomorrow's chart on the same weekday last week.
    return addDays(startOfDay(this._now || new Date()), this._dayOffset);
  }

  // -- construction ------------------------------------------------------

  _build() {
    if (!this._hass || !this.shadowRoot) return;
    const root = this.shadowRoot;
    root.innerHTML = `
      <style>${STYLES}</style>
      <ha-card>
        <div class="head">
          <div class="title-wrap">
            <div class="title"></div>
            <div class="pwr-chip" id="pwr_chip" title="${this._t('batteryPower')}">
              <ha-icon id="pwr_batt" icon="mdi:battery"></ha-icon>
              <ha-icon id="pwr_icon" icon="mdi:arrow-up-bold"></ha-icon>
              <span class="pwr-val" id="pwr_val">- W</span>
            </div>
            <div class="pwr-chip" id="grid_chip" title="${this._t('gridPowerP1')}">
              <ha-icon id="grid_icon" icon="mdi:transmission-tower"></ha-icon>
              <span class="pwr-val" id="grid_val">- W</span>
            </div>
            <button id="force_eco" class="modebtn" type="button" title="${this._t('forceEcoMode')}" style="display:none">ECO</button>
            <div class="pwr-chip" id="daycost_chip" title="${this._t('expectedCostsToday24h')}">
              <span class="pwr-val" id="daycost_val">Today: -</span>
            </div>
          </div>
          <div class="modes">
            <div class="pwr-chip" id="tomorrow_cost_chip" title="${this._t('expectedCostsTomorrow')}">
              <span class="pwr-val" id="tomorrow_cost_val">Tomorrow: -</span>
            </div>
            <button id="rw_indicator" class="rw-indicator" type="button" aria-label="Read/write status"></button>
            <button id="manual_mode" class="modebtn manual auto" type="button" title="${this._t('manualMode')}"></button>
            <button id="recalc_needed" class="modebtn" type="button" title="Recalculate" style="display:none;background:#1e88e5;color:#fff;font-weight:700">Recalc</button>
          </div>
        </div>
        <div class="plans">
          ${["today", "tomorrow"]
            .map(
              (key) => `
          <div class="plan ${key}">
            <div class="soc" id="soc-${key}" title="${key === "tomorrow" ? "expected soc for the battery at midnight (start of tomorrow)" : ""}">
              <span class="btemp" id="btemp-${key}"><ha-icon class="ticon" icon="mdi:thermometer"></ha-icon><span class="tvals"></span></span>
              <ha-icon icon="mdi:battery"></ha-icon>
              <span class="protect" id="protect-${key}" style="display:none"></span>
              <span class="pct"></span>
              <div class="track"><div class="tail"></div><div class="mark"></div></div>
            </div>
            <h3 class="planhead" id="head-${key}"></h3>
            <div class="hint" id="hint-${key}"></div>
            <div class="ruler" id="ruler-${key}"></div>
            <div class="prices" id="prices-${key}" style="display:block">
              <div class="yaxis" id="yaxis-${key}" style="display:none"></div>
              <div class="plot" id="priceplot-${key}" style="grid-column:1/-1;height:auto;min-height:320px;overflow:visible;background:transparent"><goodwe-tou-energy-cost-card id="ecost-${key}"></goodwe-tou-energy-cost-card></div>
              <div class="yaxis right" id="yaxis-soc-${key}" style="display:none"></div>
              <div class="tooltip" id="ptip-${key}" style="display:none"></div>
            </div>
            <div class="band" id="band-${key}" style="margin-top:260px"></div>
            <div class="bandcap" id="bandcap-${key}"></div>
            <div class="daycost" id="daycost-${key}"></div>
            <div class="addrow" style="display:none"></div>
            ${key === "tomorrow" ? `<div id="tomorrowActions" style="display:flex;flex-direction:column;gap:8px;margin-top:6px">
              <div style="display:flex;gap:10px;align-items:center">
                <div style="font-size:12px;font-weight:600;opacity:.8">${this._t("manualHistoricalSettings")}</div>
                <label style="font-size:12px;display:flex;gap:6px;align-items:center"><input id="tomorrow_same_date" type="checkbox"> ${this._t("sameDateAll")}</label>
              </div>
              <div style="display:grid;grid-template-columns:170px 130px 28px auto;gap:8px;align-items:center;max-width:760px">
                <label style="font-size:12px;display:flex;align-items:center;gap:6px" title="${this._t('priceDate')}"><ha-icon icon="mdi:currency-eur" style="--mdc-icon-size:18px"></ha-icon><span>${this._t("prices")}</span></label>
                <input id="tomorrow_price_date" type="text" placeholder="dd/mm/yyyy" readonly style="padding:4px;width:130px;background:transparent">
                <input id="tomorrow_price_date_picker" type="date" title="${this._t('pickDate')}" style="padding:0;width:28px;height:28px;border:none;background:transparent;color:inherit">
                <button class="addbtn" id="tomorrow_apply_price" type="button" style="display:none">${this._t("applyBtn") || "Toepassen"}</button>
              </div>
              <div style="display:grid;grid-template-columns:170px 130px 28px auto auto;gap:8px;align-items:center;max-width:940px">
                <label style="font-size:12px;display:flex;align-items:center;gap:6px" title="${this._t('consumptionTempDate')}"><ha-icon icon="mdi:transmission-tower" style="--mdc-icon-size:18px"></ha-icon><span>${this._t("consumptionTemp")}</span></label>
                <input id="tomorrow_temp_date" type="text" placeholder="dd/mm/yyyy" readonly style="padding:4px;width:130px;background:transparent">
                <input id="tomorrow_temp_date_picker" type="date" title="${this._t('pickDate')}" style="padding:0;width:28px;height:28px;border:none;background:transparent;color:inherit">
                <input id="tomorrow_temp_target" type="number" step="0.1" placeholder="${this._t('targetTempPlaceholder')}" style="padding:4px;width:90px" title="${this._t('targetTempCompare')}">
                <button class="addbtn" id="tomorrow_load_same_temp" type="button" style="justify-self:start">${this._t("loadSameTempDay")}</button>
                <button class="addbtn" id="tomorrow_apply_usage" type="button" style="display:none">${this._t("applyBtn") || "Toepassen"}</button>
              </div>
              <div style="display:grid;grid-template-columns:170px 130px 28px auto;gap:8px;align-items:center;max-width:760px">
                <label style="font-size:12px;display:flex;align-items:center;gap:6px" title="${this._t('pvYieldDate')}"><ha-icon icon="mdi:solar-power" style="--mdc-icon-size:18px"></ha-icon><span>${this._t("pvYield")}</span></label>
                <input id="tomorrow_weather_date" type="text" placeholder="dd/mm/yyyy" readonly style="padding:4px;width:130px;background:transparent">
                <input id="tomorrow_weather_date_picker" type="date" title="${this._t('pickDate')}" style="padding:0;width:28px;height:28px;border:none;background:transparent;color:inherit">
                <button class="addbtn" id="tomorrow_apply_weather" type="button" style="display:none">${this._t("applyBtn") || "Toepassen"}</button>
              </div>

              <div style="font-size:12px;font-weight:600;opacity:.8;margin-top:8px;border-top:1px solid var(--divider-color,#444);padding-top:8px">${this._t("actualExpected")}</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                <button class="addbtn" id="tomorrow_optimize_shown" type="button" style="display:none">${this._t("optimizeShownScheme")}</button>
                <button class="addbtn" id="tomorrow_optimize" type="button">${this._t("optimizeActualExpectedReset")}</button>
              </div>
              <div class="apply-status" id="applyStatusTomorrow" role="status" aria-live="polite"></div>
            </div>` : ""}
            <div class="rows" id="rows-${key}"></div>
            ${key === "today" ? `
        <div class="actions">
          <button id="read" type="button">${this._t("read")}</button>
          <button id="calc" type="button" style="display:none">${this._t("calc")}</button>
          <button id="apply" type="button" style="display:none">${this._t("apply")}</button>
          <button id="more_info" type="button"><ha-icon icon="mdi:information"></ha-icon>${this._t('moreInfo') || 'More info about planning decisions'}</button>
          <button id="apply_today" type="button">${this._t("apply") || "Apply"}</button>
          <button id="remove_schedule" type="button">${this._t("removeSchedule")}</button>
        </div>
        <div class="apply-checks" id="applyChecks" role="status" aria-live="polite"></div>
        <div class="apply-status" id="applyStatus" role="status" aria-live="polite"></div>
        <div class="todo-list" id="todoList"></div>` : ""}
          </div>`
            )
            .join("")}
        </div>
        <div class="compare" id="compare">
          <h4>${this._t("compareTitle")}</h4>
          <div class="cols">
            <div class="col">
              <h5>${this._t("currentSchedule")}</h5>
              <div class="sched" id="currentSched"></div>
              <div class="cost" id="currentCost"></div>
            </div>
            <div class="col">
              <h5 id="optSchedTitle">${this._t("optimizedSchedule")}</h5>
              <div class="sched" id="optSched"></div>
              <div class="cost" id="optCost"></div>
            </div>
          </div>
          <div class="basis" id="calcBasisDates"></div>
          <div class="basis">${this._t("costBasis")}</div>
          <label class="reason" id="reasonRow" title="${escapeHtml(this._t("reasonTitle"))}">
            ${this._t("reason")}
            <input id="reason" type="text">
          </label>
        </div>
        <div class="programmed-info" id="programmedInfo"></div>
        <div class="inverter-queue" id="inverterQueue"></div>
        <div class="error" id="error"></div>
        <div class="reason-modal" id="addSchemeModal">
          <div class="reason-modal-box">
            <label>${escapeHtml(this._t("addScheme") || "Add scheme")} <span id="addSchemeTime"></span></label>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0;">
              <label><input type="radio" name="addSchemeMode" value="charge" checked> ${this._t("charge")}</label>
              <label><input type="radio" name="addSchemeMode" value="discharge"> ${this._t("discharge")}</label>
              <label><input type="radio" name="addSchemeMode" value="pause"> ${this._t("hold")}</label>
              <label><input type="radio" name="addSchemeMode" value="general"> ${this._t("selfConsumption")}</label>
            </div>
            <label>${this._t("durationMinutes")} <input id="addSchemeDur" type="number" min="15" max="1440" step="15" value="60" style="width:90px"></label>
            <div class="reason-modal-actions">
              <button id="addSchemeCancel" type="button">${this._t("cancel")}</button>
              <button id="addSchemeSave" class="primary" type="button">${this._t("add")}</button>
            </div>
          </div>
        </div>
        <div class="reason-modal" id="removeModal">
          <div class="reason-modal-box">
            <label>${this._t("removeSchemaSelect")}</label>
            <div style="margin:10px 0;">
              <select id="removeScope" style="width:100%;padding:8px;border-radius:8px;">
                <option value="all">${this._t("removeAll") || "All (today + tomorrow + inverter)"}</option>
                <option value="today">${this._t("removeTodayScheme")}</option>
                <option value="tomorrow">${this._t("removeTomorrowScheme")}</option>
                <option value="inverter">${this._t("inverterScheme")}</option>
              </select>
            </div>
            <div class="reason-modal-actions">
              <button id="removeCancel" type="button">${this._t("cancel")}</button>
              <button id="removeConfirm" class="primary" type="button">${this._t("remove")}</button>
            </div>
          </div>
        </div>
        <div class="reason-modal" id="reasonModal">
          <div class="reason-modal-box">
            <label for="reasonModalInput">${this._t("reason")}</label>
            <textarea id="reasonModalInput" rows="3"></textarea>
            <div class="reason-modal-actions">
              <button id="reasonCancel" type="button">${this._t("cancel")}</button>
              <button id="reasonSave" class="primary" type="button">${this._t("saveReason")}</button>
            </div>
          </div>
        </div>
        <div id="invoice_modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;align-items:center;justify-content:center;">
          <div style="background:var(--card-background-color,#fff);color:var(--primary-text-color,#111);max-width:860px;width:95vw;max-height:90vh;overflow:auto;border-radius:12px;padding:16px;box-shadow:0 8px 30px rgba(0,0,0,.35);font-size:13px;">
            <div style="display:flex;gap:8px;align-items:center;justify-content:space-between;margin-bottom:10px;">
              <div style="font-weight:700;font-size:16px;">${this._t("invoiceFactuur")}</div>
              <div style="display:flex;gap:8px;align-items:center;">
                <label>${this._t("month")} <select id="invoice_month" style="padding:4px;"></select></label>
                <button id="invoice_close" class="modebtn" type="button">${this._t("close")}</button>
              </div>
            </div>
            <div id="invoice_body">${this._t("loading")}</div>
          </div>
        </div>
      </ha-card>
    `;
    root.querySelector(".title").textContent = `${
      this._title || this._t("title")
    } (V.${CARD_VERSION})`;
    this._cardEl = root.querySelector("ha-card");
    this._compareEl = root.querySelector("#compare");
    this._currentSchedEl = root.querySelector("#currentSched");
    this._currentCostEl = root.querySelector("#currentCost");
    this._optSchedEl = root.querySelector("#optSched");
    this._optCostEl = root.querySelector("#optCost");
    this._reasonEl = root.querySelector("#reason");
    this._reasonRowEl = root.querySelector("#reasonRow");
    this._reasonModalEl = root.querySelector("#reasonModal");
    this._reasonModalInputEl = root.querySelector("#reasonModalInput");
    this._addSchemeModalEl = root.querySelector("#addSchemeModal");
    this._addSchemeTimeEl = root.querySelector("#addSchemeTime");
    this._addSchemeDurEl = root.querySelector("#addSchemeDur");
    this._removeModalEl = root.querySelector("#removeModal");
    this._removeTodayEl = root.querySelector("#removeToday");
    this._removeTomorrowEl = root.querySelector("#removeTomorrow");
    this._removeInverterEl = root.querySelector("#removeInverter");
    this._reasonsEl = root.querySelector("#reasons");
    this._errorEl = root.querySelector("#error");

    for (const key of ["today", "tomorrow"]) {
      this._plan = key;
      const plan = this._plans[key];
      plan.headEl = root.querySelector(`#head-${key}`);
      plan.socEl = root.querySelector(`#soc-${key}`);
      plan.hintEl = root.querySelector(`#hint-${key}`);
      plan.rulerEl = root.querySelector(`#ruler-${key}`);
      plan.pricesEl = root.querySelector(`#prices-${key}`);
      plan.axisEl = root.querySelector(`#yaxis-${key}`);
      plan.plotEl = root.querySelector(`#priceplot-${key}`);
      plan.socAxisEl = root.querySelector(`#yaxis-soc-${key}`);
      plan.tipEl = root.querySelector(`#ptip-${key}`);
      plan.bandEl = root.querySelector(`#band-${key}`);
      plan.bandcapEl = root.querySelector(`#bandcap-${key}`);
      plan.sharedTrackEl = plan.bandEl; // single timeline row below graph
      plan.sharedEmptyEl = null;
      plan.daycostEl = root.querySelector(`#daycost-${key}`);
      plan.rowsEl = root.querySelector(`#rows-${key}`);
      plan.addBtn = root.querySelector(`#add-${key}`);
      plan.addMenu = root.querySelector(`#addmenu-${key}`);
      plan.rows = [];
      for (let n = 1; n <= MAX_WINDOWS; n++) {
        plan.rows.push(this._makeRow(plan.rowsEl, n, key));
      }
      this._wireAddMenu(key);
    }
    this._plan = "today";
    root.querySelector("#copy-today-tomorrow")?.addEventListener("click", () =>
      this._copyTodayToTomorrow()
    );
    root.querySelector("#copy-tomorrow-today")?.addEventListener("click", () =>
      this._copyTomorrowToToday()
    );

    const showStatus = (msg, ok=true) => { this._setApplyStatus(msg); const targets = [this.shadowRoot?.querySelector('#applyStatusTomorrow'), this.shadowRoot?.querySelector('#applyStatus')].filter(Boolean); for (const st of targets) { st.style.display='block'; st.style.padding='8px'; st.style.background= ok ? 'var(--secondary-background-color, rgba(128,128,128,0.15))' : '#8a3a2a'; st.style.color= ok ? 'var(--primary-text-color)' : '#fff'; st.style.borderRadius='6px'; st.textContent = msg; } };
    const userLocale = () => (this._hass?.locale?.language || this._hass?.language || 'nl-NL');
    const localIsoDate = (d) => { const x=new Date(d); const y=x.getFullYear(); const m=String(x.getMonth()+1).padStart(2,'0'); const da=String(x.getDate()).padStart(2,'0'); return `${y}-${m}-${da}`; };
    const fmtDateInput = (iso) => { if(!iso) return ''; const d=new Date(iso+'T00:00:00'); if(Number.isNaN(d.getTime())) return iso; return new Intl.DateTimeFormat(userLocale(), {day:'2-digit',month:'2-digit',year:'numeric'}).format(d); };
    const parseDateInput = (v) => {
      const s=(v||'').trim(); if(!s) return null;
      if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
      const m=s.match(/^(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})$/);
      if (m) { const a=+m[1], b=+m[2], y=m[3]; const dd=a>12? a : b>12? b : a; const mm=a>12? b : b>12? a : b; return `${y}-${String(mm).padStart(2,'0')}-${String(dd).padStart(2,'0')}`; }
      return null;
    }
    const markBtn = (id, on) => { const b=root.querySelector(`#${id}`); if(!b) return; b.style.background = on ? '#2a6f3a' : ''; b.style.color = on ? '#fff' : ''; b.style.borderColor = on ? '#2a6f3a' : ''; };
    const setBtnAvailable = (id, ok, msg=null) => { const _msg = msg || this._t('noDataForDate'); const b=root.querySelector(`#${id}`); if(!b) return; b.disabled=!ok; b.style.opacity = ok ? '' : '0.5'; b.style.cursor = ok ? '' : 'not-allowed'; b.title = ok ? '' : _msg; if(!ok){ b.style.background=''; b.style.color=''; b.style.borderColor=''; } };
    const _priceSlotsFromStateForDate = (entityId, isoDate) => {
      const st = this._state ? this._state(entityId) : null;
      const attrs = (st && st.attributes) || {};
      const lists = [attrs.raw_tomorrow, attrs.tomorrow, attrs.prices_tomorrow, attrs.raw_today, attrs.today, attrs.prices_today, attrs.prices];
      const out = [];
      for (const raw of lists) {
        for (const r of (Array.isArray(raw) ? raw : [])) {
          const t = new Date(r.start || r.time || r.from || r.datetime || 0);
          const v = Number(r.value ?? r.price ?? r.rate);
          if (Number.isNaN(t.getTime()) || !Number.isFinite(v)) continue;
          const q = new Date(t); q.setMinutes(Math.floor(q.getMinutes()/15)*15,0,0); q.setMilliseconds(0);
          if (isoDate && localIsoDate(q) !== isoDate) continue;
          out.push({t:q, price:v, exportPrice:v});
        }
      }
      const byQ = new Map();
      for (const slot of out) byQ.set(slot.t.toISOString(), slot);
      return [...byQ.values()].sort((a,b)=>a.t-b.t);
    };
    const hasHistoryData = async (entityId, isoDate) => {
      try {
        if (_priceSlotsFromStateForDate(entityId, isoDate).length > 0) return true;
        const start = new Date(isoDate+'T00:00:00');
        const end = new Date(isoDate+'T23:59:59');
        const url = `history/period/${start.toISOString()}?filter_entity_id=${encodeURIComponent(entityId)}&end_time=${encodeURIComponent(end.toISOString())}&minimal_response&no_attributes`;
        const res = await this._hass.callApi('GET', url);
        return Array.isArray(res) && Array.isArray(res[0]) && res[0].length > 0;
      } catch (_e) { return false; }
    };
    const loadPriceSlotsForDate = async (entityId, isoDate) => {
      const start = new Date(isoDate+'T00:00:00');
      const end = new Date(isoDate+'T23:59:59');
      const url = `history/period/${start.toISOString()}?filter_entity_id=${encodeURIComponent(entityId)}&end_time=${encodeURIComponent(end.toISOString())}&minimal_response=1&no_attributes=1`;
      let rows = [];
      try {
        const res = await this._hass.callApi('GET', url);
        rows = Array.isArray(res) && Array.isArray(res[0]) ? res[0] : [];
      } catch (_e) { rows = []; }
      const byQuarter = new Map();
      for (const r of rows) {
        const t = new Date(r.last_changed || r.last_updated || r.lu || r.lc || 0);
        const v = Number(r.state);
        if (Number.isNaN(t.getTime()) || !Number.isFinite(v)) continue;
        const q = new Date(t); q.setMinutes(Math.floor(q.getMinutes()/15)*15,0,0); q.setMilliseconds(0);
        byQuarter.set(q.toISOString(), {t:q, price:v});
      }
      // Fill to full day (today may be partial)
      let slots = [...byQuarter.values()].sort((a,b)=>a.t-b.t).map(x=>({t:x.t, price:x.price, exportPrice:x.price}));
      if (!slots.length) {
        slots = _priceSlotsFromStateForDate(entityId, isoDate);
      }
      if (slots.length) {
        const full = [];
        let last = slots[0].price;
        for (let i=0;i<96;i++) {
          const t = new Date(start); t.setMinutes(i*15,0,0);
          const found = slots.find(s => s.t.getHours()===t.getHours() && s.t.getMinutes()===t.getMinutes());
          if (found) last = found.price;
          full.push({t, price:last, exportPrice:last});
        }
        slots = full;
      }
      return slots;
    };
    const renderTomorrowOnly = () => { this._withPlan('tomorrow', () => this._render()); this._renderCostChips(); this._renderPrices(); };
    const markApplied = (applyId) => {
      markBtn(applyId, false);
      renderTomorrowOnly();
      showStatus(this._t('appliedToTomorrowGraph'));
    };

    try {
      // defaults: when tomorrow prices are known, show tomorrow date for price/weather.
      const todayIso = localIsoDate(new Date());
      const tomorrowIsoStr = localIsoDate(addDays(new Date(), 1));
      const planState = this._state(this._entity("sensor", "plan"));
      const priceState = this._state(this._priceEntity || 'sensor.average_electricity_price');
      const hasList = (o, k) => !!(o && Array.isArray(o[k]) && o[k].length > 0);
      const anyTomorrow = Object.values((this._hass && this._hass.states) || {}).some((s) => {
        const a = s && s.attributes; if (!a) return false;
        if (hasList(a, 'raw_tomorrow')) return true;
        if (hasList(a, 'tomorrow') && a.tomorrow.length >= 12) return true;
        return false;
      });
      const hasTomorrowPrices = anyTomorrow
        || hasList(planState && planState.attributes, 'prices_tomorrow')
        || hasList(priceState && priceState.attributes, 'raw_tomorrow')
        || hasList(priceState && priceState.attributes, 'tomorrow')
        || (this._priceSlots || []).some((s) => s && s.t && startOfDay(s.t).getTime() === startOfDay(addDays(new Date(), 1)).getTime());
      const priceDefaultIso = hasTomorrowPrices ? tomorrowIsoStr : todayIso;
      const weatherDefaultIso = tomorrowIsoStr;
      const usageDefaultIso = todayIso; // consumption stays on today
      const priceEl = root.querySelector("#tomorrow_price_date");
      const tempEl = root.querySelector("#tomorrow_temp_date");
      const weatherEl = root.querySelector("#tomorrow_weather_date");
      const pricePick = root.querySelector("#tomorrow_price_date_picker");
      const tempPick = root.querySelector("#tomorrow_temp_date_picker");
      const weatherPick = root.querySelector("#tomorrow_weather_date_picker");
      if (priceEl && !priceEl.value) { const d = this._tomorrowPriceDate || priceDefaultIso; priceEl.value = fmtDateInput(d); if(pricePick) pricePick.value=d; }
      if (tempEl && !tempEl.value) { const d = this._tomorrowTempDate || usageDefaultIso; tempEl.value = fmtDateInput(d); if(tempPick) tempPick.value=d; }
      if (weatherEl && !weatherEl.value) { const d = this._tomorrowWeatherDate || weatherDefaultIso; weatherEl.value = fmtDateInput(d); if(weatherPick) weatherPick.value=d; }
      // default: colorless / not pending
      ['tomorrow_apply_price','tomorrow_apply_usage','tomorrow_apply_weather','tomorrow_optimize','tomorrow_optimize_manual'].forEach(id=>{ markBtn(id,false); setBtnAvailable(id,true); });
    } catch (_e) { console.warn('tomorrow defaults failed', _e); }

    const syncSameDate = (sourceTextId) => {
      const same = root.querySelector('#tomorrow_same_date');
      if (!same || !same.checked) return;
      const src = root.querySelector(`#${sourceTextId}`);
      if (!src) return;
      const val = src.value;
      const iso = parseDateInput(val);
      const pairs = [['tomorrow_price_date','tomorrow_price_date_picker','tomorrow_apply_price'],['tomorrow_temp_date','tomorrow_temp_date_picker','tomorrow_apply_usage'],['tomorrow_weather_date','tomorrow_weather_date_picker','tomorrow_apply_weather']];
      for (const [tid,pid,aid] of pairs) {
        const t=root.querySelector('#'+tid); const p=root.querySelector('#'+pid);
        if (t) t.value = val;
        if (p && iso) p.value = iso;
        markBtn(aid,true); setBtnAvailable(aid,true);
      }
    };
    const wireDatePicker = (textId, pickerId, applyId, entityForCheck, maxDateIso=null) => {
      const t=root.querySelector(`#${textId}`); const p=root.querySelector(`#${pickerId}`);
      if (p) { const today=localIsoDate(new Date()); p.max=maxDateIso || today; p.min='2024-01-01'; }
      const onChanged = async () => {
        try {
          const iso = parseDateInput(t?.value || '');
          if (!iso) { setBtnAvailable(applyId, false, this._t('invalidDateShort')); markBtn(applyId,false); return; }
          setBtnAvailable(applyId, true);
          markBtn(applyId, true);
          syncSameDate(textId);
          if (entityForCheck) {
            const todayIso = localIsoDate(new Date());
            if (iso > todayIso) {
              setBtnAvailable(applyId, true);
            } else {
              const ok = await hasHistoryData(entityForCheck, iso);
              setBtnAvailable(applyId, ok, this._t('noDataForDate'));
              if (!ok) { markBtn(applyId,false); showStatus(this._t('noDataForDate'), false); }
            }
          }
        } catch (e) { console.warn('date check failed', e); setBtnAvailable(applyId, true); markBtn(applyId, true); }
      };
      const triggerApply = async () => { await onChanged(); const b=root.querySelector('#'+applyId); if(b && !b.disabled) b.click(); };
      if (t) t.addEventListener("input", () => { markBtn(applyId, true); setBtnAvailable(applyId, true); });
      if (t) t.addEventListener("change", triggerApply);
      if (p) p.addEventListener("change", async () => { if(t && p.value){ t.value = fmtDateInput(p.value); } await triggerApply(); });
    };
    const tomorrowIso = localIsoDate(addDays(new Date(), 1));
    wireDatePicker('tomorrow_price_date','tomorrow_price_date_picker','tomorrow_apply_price', this._priceEntity || 'sensor.average_electricity_price', tomorrowIso);
    wireDatePicker('tomorrow_temp_date','tomorrow_temp_date_picker','tomorrow_apply_usage', `sensor.${this._prefix}_verbruiksprofiel`);
    wireDatePicker('tomorrow_weather_date','tomorrow_weather_date_picker','tomorrow_apply_weather', this._pvPowerEntity(), tomorrowIso);

    root.querySelector("#tomorrow_apply_price")?.addEventListener("click", async () => {
      const raw = root.querySelector("#tomorrow_price_date")?.value || '';
      const iso = parseDateInput(raw); if (raw && !iso) { showStatus(this._t('invalidDate'), false); return; }
      this._tomorrowPriceDate = iso;
      if (iso) root.querySelector("#tomorrow_price_date").value = fmtDateInput(iso);
      try {
        if (iso) {
          showStatus(this._t('fetchingHistoricalPrices', null, {date: fmtDateInput(iso)}));
          const entity = this._priceEntity || 'sensor.average_electricity_price';
          const slots = await loadPriceSlotsForDate(entity, iso);
          if (!slots.length) { showStatus(this._t('noPriceDataFor', null, {date: fmtDateInput(iso)}), false); setBtnAvailable('tomorrow_apply_price', false, this._t('noDataForDate')); return; }
          this._manualTomorrowPriceSlots = slots;
          this._manualTomorrowPriceDate = iso;
          showStatus(this._t('pricesApplied', null, {date: fmtDateInput(iso), slots: slots.length}));
        } else {
          this._manualTomorrowPriceSlots = null;
          this._manualTomorrowPriceDate = null;
          showStatus(this._t('pricesAppliedAuto'));
        }
        markApplied('tomorrow_apply_price');
        this._ensureManualForTomorrowEdit();
        this._calc('tomorrow');
      } catch (e) { this._showError(e); }
    });
    root.querySelector("#tomorrow_apply_usage")?.addEventListener("click", async () => {
      const raw = root.querySelector("#tomorrow_temp_date")?.value || '';
      showStatus(this._t('fetchingUsageTemp'));
      const iso = parseDateInput(raw); if (raw && !iso) { showStatus(this._t('invalidDate'), false); return; }
      if (iso) root.querySelector("#tomorrow_temp_date").value = fmtDateInput(iso);
      try {
        const todayIso = localIsoDate(new Date());
        let useIso = iso;
        let copiedFrom = null;
        if (iso && iso > todayIso) {
          const target = this._getTomorrowForecastTemp();
          if (target == null) { showStatus(this._t('noForecastTemp'), false); return; }
          const best = await this._findSameTempDay(target);
          if (!best) { showStatus(this._t('noComparableTempDay'), false); return; }
          useIso = best.day; copiedFrom = best;
        }
        if (useIso) {
          const loadEntity = (() => {
            const cfg = this._config?.load_entity || this._config?.consumption_entity;
            if (cfg && this._state(cfg)) return cfg;
            const pref = `sensor.${this._prefix}_house_consumption`;
            if (this._state(pref)) return pref;
            for (const id of ['sensor.house_consumption', 'sensor.home_consumption', 'sensor.p1_meter_active_power']) {
              if (this._state(id)) return id;
            }
            return cfg || pref;
          })();
          const loadDay = async (dayIso) => {
            const start = new Date(dayIso+'T00:00:00');
            const end = new Date(dayIso+'T23:59:59');
            // Prefer long-term hourly statistics; split each hour into 4x15-min slots.
            try {
              const stat = await this._hass.callWS({ type: 'recorder/statistics_during_period', start_time: start.toISOString(), end_time: end.toISOString(), statistic_ids: [loadEntity], period: 'hour', types: ['mean','change'] });
              const rows = (stat && stat[loadEntity]) || [];
              if (rows.length) {
                const st = this._state(loadEntity);
                const unit = String((st && st.attributes && st.attributes.unit_of_measurement) || '').toLowerCase();
                const isWh = unit === 'w' || unit === 'wh';
                const buckets = Array(96).fill(null);
                for (const r of rows) {
                  const ts = typeof r.start === 'number' ? (r.start > 1e12 ? r.start : r.start * 1000) : r.start;
                  const t = new Date(ts);
                  if (Number.isNaN(t.getTime())) continue;
                  const hour = t.getHours();
                  let kw = null;
                  if (Number.isFinite(Number(r.mean))) { kw = Number(r.mean); if (isWh) kw = kw / 1000; }
                  else if (Number.isFinite(Number(r.change))) { kw = Number(r.change); if (isWh) kw = kw / 1000; } // kWh per hour == kW
                  if (!Number.isFinite(kw)) continue;
                  kw = Math.max(0, kw);
                  for (let q = 0; q < 4; q++) { const idx = hour * 4 + q; if (idx >= 0 && idx < 96) buckets[idx] = kw; }
                }
                if (buckets.some((v) => v !== null)) return buckets.map((v) => (v == null ? 0 : v));
              }
            } catch (_e) { /* fall back to state history */ }
            // Fallback: short-term state history, bucketed to 15-min averages.
            const rows = await this._hass.callApi('GET', `history/period/${start.toISOString()}?filter_entity_id=${encodeURIComponent(loadEntity)}&end_time=${encodeURIComponent(end.toISOString())}&minimal_response&no_attributes`);
            const arr = Array.isArray(rows) && Array.isArray(rows[0]) ? rows[0] : [];
            const buckets = Array(96).fill(0); const counts = Array(96).fill(0);
            for (const r of arr) { const t=new Date(r.last_changed||r.last_updated||0); const v=Number(r.state); if(Number.isNaN(t.getTime())||!Number.isFinite(v)) continue; const idx=Math.min(95, Math.floor((t.getHours()*60+t.getMinutes())/15)); buckets[idx]+=Math.max(0,v); counts[idx]+=1; }
            return buckets.map((v,i)=> counts[i] ? (v/counts[i]) : 0);
          };
          let loadKw = await loadDay(useIso);
          if (!loadKw.some(v=>v>0) && !copiedFrom) {
            const target = this._getTomorrowForecastTemp();
            const best = target == null ? null : await this._findSameTempDay(target);
            if (best) { useIso = best.day; copiedFrom = best; loadKw = await loadDay(useIso); }
          }
          if (loadKw.some(v=>v>0)) {
            this._manualTomorrowLoadKw = loadKw;
            this._tomorrowTempDate = useIso;
            if (copiedFrom) showStatus(`Geschatte verbruiksgegevens gekopieerd van ${fmtDateInput(useIso)} (gem. ${copiedFrom.mean.toFixed(1)}°C, doel ${this._getTomorrowForecastTemp()?.toFixed?.(1) ?? '?'}°C)`);
            else showStatus(this._t('usageTempApplied', null, {date: fmtDateInput(iso), entity: loadEntity}));
            markApplied('tomorrow_apply_usage');
            this._ensureManualForTomorrowEdit();
            this._calc('tomorrow');
            return;
          }
          this._manualTomorrowLoadKw = null;
          showStatus(`Geen verbruiksdata voor ${fmtDateInput(useIso)} (${loadEntity})`, false);
          setBtnAvailable('tomorrow_apply_usage', false, this._t('noDataForDate'));
          return;
        }
        this._manualTomorrowLoadKw = null;
        this._tomorrowTempDate = null;
        showStatus(this._t('usageTempAppliedAuto'));
        markApplied('tomorrow_apply_usage');
        this._ensureManualForTomorrowEdit();
        this._calc('tomorrow');
      } catch (e) { this._showError(e); }
    });
    root.querySelector("#tomorrow_apply_weather")?.addEventListener("click", async () => {
      const raw = root.querySelector("#tomorrow_weather_date")?.value || '';
      showStatus(this._t('pvRefDetermining'));
      const iso = parseDateInput(raw); if (raw && !iso) { showStatus(this._t('invalidDate'), false); return; }
      try {
        const todayIso = localIsoDate(new Date());
        let useIso = iso;
        let copiedFrom = null;
        if (iso && iso >= todayIso) {
          const target = this._getTomorrowForecastTemp();
          if (target == null) { showStatus(this._t('noForecastTemp'), false); return; }
          const best = await this._findSameTempDay(target);
          if (!best) { showStatus(this._t('noComparableTempDay'), false); return; }
          useIso = best.day; copiedFrom = best;
        }
        this._tomorrowWeatherDate = useIso;
        if (useIso) { root.querySelector('#tomorrow_weather_date').value = fmtDateInput(useIso); const pEl=root.querySelector('#tomorrow_weather_date_picker'); if(pEl) pEl.value=useIso; }
        if (copiedFrom) showStatus(this._t('pvRefCopied', null, {date: fmtDateInput(useIso), mean: copiedFrom.mean.toFixed(1), target: this._getTomorrowForecastTemp()?.toFixed?.(1) ?? '?'}));
        else showStatus(this._t('pvDateApplied', null, {date: useIso ? fmtDateInput(useIso) : 'auto'}));
        markApplied('tomorrow_apply_weather');
        this._ensureManualForTomorrowEdit();
        this._calc('tomorrow');
      } catch (e) { this._showError(e); }
    });
    root.querySelector("#tomorrow_load_same_temp")?.addEventListener("click", async () => {
      try {
        showStatus('⏳ Dag met gelijke temperatuur zoeken...');
        const target = this._getTomorrowForecastTemp();
        if (target == null) { showStatus(this._t('noForecastTemp'), false); return; }
        const best = await this._findSameTempDay(target);
        if (!best) { showStatus(this._t('noComparableTempDay'), false); return; }
        this._tomorrowTempDate = best.day;
        const tEl = root.querySelector('#tomorrow_temp_date'); if (tEl) tEl.value = fmtDateInput(best.day);
        const pEl = root.querySelector('#tomorrow_temp_date_picker'); if (pEl) pEl.value = best.day;
        markBtn('tomorrow_apply_usage', true);
        showStatus(`Geschatte verbruiksgegevens gekopieerd van ${fmtDateInput(best.day)} (gem. ${best.mean.toFixed(1)}°C, doel ${target.toFixed(1)}°C)`);
      } catch (e) { this._showError(e); }
    });
    root.querySelector("#tomorrow_optimize_shown")?.addEventListener("click", () => {
      try { this._setApplyStatus(this._t("optimizationStarted") || "Optimalisatie gestart met getoonde instellingen..."); this._calc("tomorrow"); }
      catch (e) { this._showError(e); }
    });
    root.querySelector("#tomorrow_optimize")?.addEventListener("click", async () => {
      try {
        // reset to actual/expected values
        const todayIso = localIsoDate(new Date());
        const tomorrowIso = localIsoDate(addDays(new Date(), 1));
        this._tomorrowPriceDate = tomorrowIso;
        this._tomorrowTempDate = todayIso;
        this._tomorrowWeatherDate = tomorrowIso;
        this._manualTomorrowPriceSlots = null;
        this._manualTomorrowPriceDate = null;
        this._manualTomorrowLoadKw = null;
        const same = root.querySelector('#tomorrow_same_date'); if (same) same.checked = false;
        const set = (id, iso) => { const el=root.querySelector(id); if(el) el.value = fmtDateInput(iso); const p=root.querySelector(id+'_picker'); if(p) p.value=iso; };
        set('#tomorrow_price_date', tomorrowIso); set('#tomorrow_temp_date', todayIso); set('#tomorrow_weather_date', tomorrowIso);
        ['tomorrow_apply_price','tomorrow_apply_usage','tomorrow_apply_weather'].forEach(id=>markBtn(id,false));
        this._renderCostChips(); this._renderPrices(); this._renderBoth();
        this._setApplyStatus("Actuele/verwachte waarden hersteld (reset). Optimalisatie gestart...");
        this._calc("tomorrow");
      } catch (e) { this._showError(e); }
    });

    root.querySelector("#see_invoice")?.addEventListener("click", () => this._openInvoice());
    root.querySelector("#see_history")?.addEventListener("click", () => this._openHistory());
    root.querySelector("#invoice_close")?.addEventListener("click", () => this._closeInvoice());
    root.querySelector("#invoice_modal")?.addEventListener("click", (e) => { if (e.target?.id === "invoice_modal") this._closeInvoice(); });
    root.querySelector("#invoice_month")?.addEventListener("change", (e) => this._renderInvoice(e.target.value));
    root.querySelector("#manual_mode").addEventListener("click", () => {
      const rootEl = this.shadowRoot;
      const old = rootEl.getElementById('mode_popup'); if (old) old.remove();
      const plan = this._state(this._entity("sensor", "plan"));
      const mode = (plan && plan.attributes && plan.attributes.planner_manual_mode) || "auto";
      const selId = this._entity("select", "planner_variant");
      const selState = this._state(selId);
      const selOpt = String((selState && selState.state) || "").toLowerCase();
      const isV2 = selOpt.includes("export") || selOpt === "variant2";
      const opts = (selState && selState.attributes && selState.attributes.options) || [];
      const setVariant = (next) => this._callService("select", "select_option", { entity_id: selId, option: next === "variant2" ? (opts[1]||next) : (opts[0]||next) });
      const popup = document.createElement('div');
      popup.id='mode_popup';
      popup.style.cssText='position:absolute;z-index:50;background:var(--card-background-color,#fff);border:1px solid var(--divider-color);border-radius:10px;padding:8px;box-shadow:0 4px 16px rgba(0,0,0,.25);display:flex;flex-direction:column;gap:6px;min-width:220px;';
      const mk = (label, fn) => { const b=document.createElement('button'); b.className='modebtn'; b.style.textAlign='left'; b.textContent=label; b.onclick=()=>{ popup.remove(); if(this._modeClickTimer) clearTimeout(this._modeClickTimer); const mbtn=rootEl.querySelector('#manual_mode'); const setBusy=(busy)=>{ if(!mbtn) return; if(busy){mbtn.textContent='⏳'; mbtn.style.background='#9e9e9e'; mbtn.style.color='#fff'; mbtn.disabled=true;} else {mbtn.disabled=false;} }; setBusy(true); this._modeClickTimer=setTimeout(()=>{ this._modeClickTimer=null; Promise.resolve(fn()).catch(e=>this._showError(e)).finally(()=>{ setBusy(false); this._renderApplyButtons(); }); },2000); }; return b; };
      popup.appendChild(mk('A1 safety (auto)', ()=> setVariant('variant1').then(()=>{ this._recalcNeeded=true; })));
      popup.appendChild(mk('A2 export (auto)', ()=> setVariant('variant2').then(()=>{ this._recalcNeeded=true; })));
      popup.appendChild(mk('M handmatig', ()=> this._callService('goodwe_tou','set_planner_manual_mode',{mode:'permanent'})));
      popup.appendChild(mk('M1 tot morgen', ()=> this._callService('goodwe_tou','set_planner_manual_mode',{mode:'until_tomorrow'})));
      popup.appendChild(mk('Eco (hele dag/week)', ()=> this._callService('goodwe_tou','set_planner_manual_mode',{mode:'permanent'}).then(()=> this._callService('goodwe_tou','force_eco_mode',{})) ));
      popup.appendChild(mk('Laden (hele dag/week)', ()=> this._callService('goodwe_tou','set_planner_manual_mode',{mode:'permanent'}).then(()=> this._callService('switch','turn_off',{entity_id:this._entity('switch','eco_mode')})) ));
      popup.appendChild(mk('Ontladen (hele dag/week)', ()=> this._callService('goodwe_tou','set_planner_manual_mode',{mode:'permanent'}).then(()=> this._callService('switch','turn_off',{entity_id:this._entity('switch','eco_mode')})) ));
      popup.appendChild(mk('Standby (hele dag/week)', ()=> this._callService('goodwe_tou','set_planner_manual_mode',{mode:'permanent'}).then(()=> this._callService('switch','turn_off',{entity_id:this._entity('switch','eco_mode')})) ));
      const host = rootEl.querySelector('.top') || rootEl.querySelector('ha-card') || rootEl;
      host.style.position = host.style.position || 'relative';
      host.appendChild(popup);
      const btn = rootEl.querySelector('#manual_mode');
      const r = btn.getBoundingClientRect(); const hr = host.getBoundingClientRect();
      popup.style.top = (r.bottom-hr.top+6)+'px'; popup.style.left = (r.left-hr.left)+'px';
      setTimeout(()=>{ const close=(e)=>{ if(!popup.contains(e.target) && e.target!==btn){ popup.remove(); document.removeEventListener('click',close,true);} }; document.addEventListener('click',close,true); },0);
    });

    root.querySelector("#force_eco").addEventListener("click", () => this._forceEco());
    root.querySelector("#rw_indicator").addEventListener("click", () =>
      this._callService("switch", "toggle", {
        entity_id: this._entity("switch", "block_write"),
      }).catch((err) => this._showError(err))
    );

    root.querySelector("#read").addEventListener("click", () => this._read());
    root.querySelector("#calc").addEventListener("click", () => this._calc());
    const applyBtn = root.querySelector("#apply");
    applyBtn.classList.remove("primary");
    applyBtn.addEventListener("click", () => this._apply());
    const _applyOptBtn = root.querySelector("#apply_opt"); if (_applyOptBtn) _applyOptBtn.addEventListener("click", () => this._applyOptimized());
    root.querySelector("#apply_today").addEventListener("click", async () => {
      const btn = this.shadowRoot && this.shadowRoot.querySelector('#apply_today');
      if (btn) { btn.disabled=true; btn.textContent='⏳'; }
      try { await this._callService('goodwe_tou','set_cheapest_hours',{apply:true, overrides:{scope:'all'}}); this._recalcNeeded=false; }
      catch(e){ this._showError(e); }
      finally { if(btn){ btn.disabled=false; btn.textContent=this._t('apply')||'Apply'; } this._renderApplyButtons(); }
    });
    root.querySelector("#more_info").addEventListener("click", () => this._openLog());
    root.querySelector("#remove_schedule").addEventListener("click", () => this._openRemoveModal());
    this._reasonEl.addEventListener("input", () => {
      this._reason = this._reasonEl.value;
    });
    root.querySelector("#reasonCancel").addEventListener("click", () =>
      this._closeReasonModal()
    );
    root.querySelector("#reasonSave").addEventListener("click", () =>
      this._saveReasonModal()
    );
    root.querySelector("#addSchemeCancel").addEventListener("click", () =>
      this._closeAddSchemeModal()
    );
    root.querySelector("#addSchemeSave").addEventListener("click", () =>
      this._saveAddSchemeModal()
    );
    root.querySelector("#removeCancel").addEventListener("click", () =>
      this._closeRemoveModal()
    );
    root.querySelector("#removeConfirm").addEventListener("click", () =>
      this._confirmRemove()
    );

    // The plan's own spread is only a fallback for an older integration.
    const planState = this._state(this._entity("sensor", "plan"));
    const used =
      planState && planState.attributes
        ? Number(planState.attributes.export_min_spread)
        : NaN;
    if (Number.isFinite(used) && used >= 0) {
      this._spreadCt = clamp(Math.round(used * 100), 0, 100);
    }
    this._syncEconomics();

    // Hover: read the price under the pointer on either price graph.
    for (const key of ["today", "tomorrow"]) {
      const plot = this._plans[key].plotEl;
      plot.addEventListener("mousemove", (event) =>
        this._withPlan(key, () => this._onPriceMove(event))
      );
      plot.addEventListener("mouseleave", () =>
        this._withPlan(key, () => this._onPriceLeave())
      );
      plot.addEventListener(
        "touchmove",
        (event) =>
          this._withPlan(key, () => this._onPriceMove(event.touches && event.touches[0])),
        { passive: true }
      );
      plot.addEventListener("touchend", () =>
        this._withPlan(key, () => this._onPriceLeave())
      );
      plot.addEventListener("click", (event) =>
        this._withPlan(key, () => this._onPriceClick(event))
      );
    }

    this._built = true;
  }

  _wireAddMenu(key) {
    const plan = this._plans[key];
    const btn = plan.addBtn;
    const menu = plan.addMenu;
    if (!btn || !menu) return;
    menu.innerHTML = `
      <button type="button" class="charge" data-mode="charge">${this._t('charging') || 'Charging'}</button>
      <button type="button" class="discharge" data-mode="discharge">${this._t('discharging') || 'Discharging'}</button>
      <button type="button" class="hold" data-mode="pause">${this._t('holdCharge') || 'Hold charge (1% discharge)'}</button>
      <button type="button" class="eco" data-mode="general">${this._t('selfConsumptionMode') || 'Self consumption mode'}</button>
    `;
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      menu.classList.toggle("show");
    });
    menu.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-mode]");
      if (!b) return;
      menu.classList.remove("show");
      this._withPlan(key, () => this._addScheme(b.dataset.mode));
    });
    menu.addEventListener("click", (e) => e.stopPropagation());
    this.shadowRoot.addEventListener("click", () => menu.classList.remove("show"));
  }

  _addScheme(mode) {
    const pending = this._plans[this._plan] && this._plans[this._plan].pendingStartMin;
    const dur = Number.isFinite(pending) ? 60 : this._slot;
    const start = Number.isFinite(pending) ? pending : null;
    this._addSchemeAt(mode, start, dur);
  }

  _addSchemeAt(mode, startMin, durationMin) {
    const idx = this._segs.findIndex((s) => !s.enabled);
    if (idx === -1) { this._showError("No free schedule slot"); return; }
    const key = this._selectedKey();
    let start;
    if (Number.isFinite(startMin)) {
      start = clamp(startMin, 0, DAY_MINUTES - this._slot);
    } else {
      let lastStop = 0;
      for (let j = 0; j < this._segs.length; j++) {
        const other = this._segs[j];
        if (!other.enabled || !other.days.has(key)) continue;
        lastStop = Math.max(lastStop, minutesOf(other.stopHM));
      }
      start = clamp(lastStop, 0, DAY_MINUTES - this._slot);
    }
    const stop = clamp(start + clamp(durationMin || this._slot, this._slot, DAY_MINUTES), start + this._slot, DAY_MINUTES);
    // prevent overlap with existing enabled windows on this day
    for (let j = 0; j < this._segs.length; j++) {
      const other = this._segs[j];
      if (!other.enabled || !other.days.has(key)) continue;
      const os = minutesOf(other.startHM);
      const oe = minutesOf(other.stopHM);
      if (start < oe && os < stop) {
        this._showError(`Overlaps window ${j + 1} (${fmtHM(other.startHM)}-${fmtHM(other.stopHM)})`);
        return;
      }
    }
    const seg = this._segs[idx];
    seg.enabled = true;
    seg.mode = mode || "charge";
    seg.pct = seg.mode === "pause" ? 1 : seg.mode === "general" ? 0 : 100;
    seg.days = new Set([key]);
    seg.startHM = timeOf(start);
    seg.stopHM = timeOf(stop);
    if (this._plans[this._plan]) this._plans[this._plan].pendingStartMin = null;
    this._dirty = true;
    this._render();
    this._onEdit();
  }

  _copyTodayToTomorrow() {
    const today = this._plans.today.segs || [];
    const tomorrow = this._plans.tomorrow.segs || [];
    const tomorrowDay = DAY_KEYS[(this._todayIdx + 1) % 7];
    for (let i = 0; i < MAX_WINDOWS; i++) {
      const src = today[i];
      const dst = tomorrow[i] || this._blankSeg(i);
      if (!tomorrow[i]) tomorrow[i] = dst;
      if (src && src.enabled) {
        dst.enabled = true;
        dst.mode = src.mode;
        dst.pct = src.pct;
        dst.startHM = { ...src.startHM };
        dst.stopHM = { ...src.stopHM };
        dst.days = new Set([tomorrowDay]);
        dst.dynamic = false;
      } else {
        dst.enabled = false;
        dst.mode = "charge";
        dst.pct = 100;
        dst.startHM = { h: 0, m: 0 };
        dst.stopHM = { h: 1, m: 0 };
        dst.days = new Set();
        dst.dynamic = false;
      }
    }
    this._plans.tomorrow.segs = tomorrow;
    this._withPlan("tomorrow", () => {
      this._dirty = true;
      this._render();
      this._onEdit();
    });
  }

  _copyTomorrowToToday() {
    const today = this._plans.today.segs || [];
    const tomorrow = this._plans.tomorrow.segs || [];
    const todayDay = DAY_KEYS[this._todayIdx];
    const nowMin = this._nowMinutes();
    for (let i = 0; i < MAX_WINDOWS; i++) {
      const src = tomorrow[i];
      const dst = today[i] || this._blankSeg(i);
      if (!today[i]) today[i] = dst;
      const pastLocked = dst.enabled && dst.days.has(todayDay) && minutesOf(dst.stopHM) <= nowMin;
      if (pastLocked) continue; // rule 1: past locked (current running has stop > now)
      if (src && src.enabled) {
        dst.enabled = true;
        dst.mode = src.mode;
        dst.pct = src.pct;
        dst.startHM = { ...src.startHM };
        dst.stopHM = { ...src.stopHM };
        dst.days = new Set([todayDay]);
        dst.dynamic = false;
      } else {
        dst.enabled = false;
        dst.mode = "charge";
        dst.pct = 100;
        dst.startHM = { h: 0, m: 0 };
        dst.stopHM = { h: 1, m: 0 };
        dst.days = new Set();
        dst.dynamic = false;
      }
    }
    this._plans.today.segs = today;
    this._withPlan("today", () => {
      this._dirty = true;
      this._render();
      this._onEdit();
    });
  }

  _makeRow(host, n, plan) {
    const index = n - 1;
    const inPlan = (fn) => (...args) =>
      this._withPlan(plan, () => fn(...args));
    const row = document.createElement("div");
    row.className = "wrow";
    row.innerHTML = `
      <div class="wmeta">
        <span class="wnum">${n}</span>
        <button class="mode" type="button"></button>
        <input class="pct" type="number" min="1" max="100" step="5">
        <span class="pcpct">%</span>
        <input class="start" type="text" inputmode="numeric" placeholder="HH:MM" size="5">
        <span class="dash">&ndash;</span>
        <input class="stop" type="text" inputmode="numeric" placeholder="HH:MM" size="5">
        <span class="wcost"></span>
        <span class="spacer"></span>
        <span class="wtag"></span>
        <button class="toggle" type="button">${this._t("active")}</button>
      </div>
      <div class="wtrack" style="display:none"><div class="empty"></div></div>
    `;
    const refs = {
      row,
      index,
      modeBtn: row.querySelector(".mode"),
      pctInput: row.querySelector(".pct"),
      startInput: row.querySelector(".start"),
      stopInput: row.querySelector(".stop"),
      costEl: row.querySelector(".wcost"),
      tag: row.querySelector(".wtag"),
      toggleBtn: row.querySelector(".toggle"),
      track: row.querySelector(".wtrack"),
      empty: row.querySelector(".empty"),
    };

    refs.modeBtn.addEventListener("click", inPlan(() => this._toggleMode(index)));
    refs.pctInput.addEventListener("change", inPlan(() => this._setPct(index)));
    refs.startInput.addEventListener("change", inPlan(() => this._setStart(index)));
    refs.stopInput.addEventListener("change", inPlan(() => this._setStop(index)));
    refs.toggleBtn.addEventListener("click", inPlan(() => this._toggleActive(index)));
    refs.track.addEventListener(
      "pointerdown",
      inPlan((event) => this._startDrag(event, index))
    );

    // The column fixes the date; there is no week strip or day picker.
    host.appendChild(row);
    return refs;
  }

  // -- data --------------------------------------------------------------

  _withPlan(plan, fn) {
    const previous = this._plan;
    const prevDay = this._day;
    const prevOffset = this._dayOffset;
    this._plan = plan;
    this._segs = this._plans[plan].segs;
    this._day = plan === "today" ? this._todayIdx : ((this._todayIdx + 1) % 7);
    this._dayOffset = plan === "today" ? 0 : 1;
    try {
      return fn();
    } finally {
      // persist segs back
      this._plans[plan].segs = this._segs;
      this._plan = previous;
      this._segs = this._plans[previous].segs;
      this._day = prevDay;
      this._dayOffset = prevOffset;
    }
  }

  // Tomorrow is staged in the plan sensor; it has no inverter entities yet.
  _readTomorrowWindows() {
    if (this._dirty) return;
    const state = this._state(this._entity("sensor", "plan"));
    const staged = (state && state.attributes && state.attributes.tomorrow) || {};
    const windows = Array.isArray(staged.windows) ? staged.windows : [];
    const sig = JSON.stringify(windows);
    if (sig === this._tomorrowSig) return;
    this._tomorrowSig = sig;
    const segs = windows.map((window, index) => this._segFromWindow(window, index));
    while (segs.length < MAX_WINDOWS) segs.push(this._blankSeg(segs.length));
    this._plans.tomorrow.segs = segs;
    if (this._plan === "tomorrow") this._segs = segs;
    this._forecastSocAt = 0;
    void this._loadExpectedSoc();
  }

  _blankSeg(index) {
    return {
      n: index + 1,
      dynamic: false,
      enabled: false,
      mode: "charge",
      pct: 100,
      days: new Set(),
      startHM: { h: 0, m: 0 },
      stopHM: { h: 1, m: 0 },
    };
  }

  _segFromWindow(window, index) {
    const seg = this._blankSeg(index);
    seg.startHM = parseHM(window.start || "00:00");
    seg.stopHM = parseHM(window.stop || "00:00");
    seg.days = expandDays(window.days || "all");
    const power = Number(window.power) || 0;
    const validTime = minutesOf(seg.stopHM) > minutesOf(seg.startHM);
    if (power < 0) {
      seg.mode = -power <= PAUSE_MAX_PCT ? "pause" : "charge";
      seg.pct = clamp(Math.round(-power), 1, 100);
      seg.enabled = validTime && seg.days.size > 0;
    } else if (power > 0) {
      seg.mode = "discharge";
      seg.pct = clamp(Math.round(power), 1, 100);
      seg.enabled = validTime && seg.days.size > 0;
    } else if (validTime && seg.days.size > 0) {
      seg.mode = "general";
      seg.pct = 0;
      seg.enabled = true;
    }
    return seg;
  }

  _loadSlotSchedule() {
    if (this._painting || Date.now() < this._slotScheduleDirtyUntil) return;
    const state = this._state(this._entity("sensor", "plan"));
    const sched = (state && state.attributes && state.attributes.slot_schedule) || [];
    if (!Array.isArray(sched)) return;
    // Normalize to UTC ISO for consistent matching
    this._slotSchedule = sched.map((s) => {
      try {
        const t = new Date(s.time);
        if (Number.isNaN(t.getTime())) return null;
        return { time: t.toISOString(), mode: String(s.mode || "off"), power: Number(s.power || 0) };
      } catch (_e) { return null; }
    }).filter(Boolean);
  }

  _segsFromSlotSchedule(dayIndex) {
    const sched = this._slotSchedule || [];
    if (!sched.length) return null;
    const slots = [];
    for (const s of sched) {
      const t = new Date(s.time);
      if (Number.isNaN(t.getTime())) continue;
      const local = new Date(t);
      const dow = (local.getDay() + 6) % 7; // Mon=0
      if (dow !== dayIndex) continue;
      slots.push({ startHM: local.getHours()*60 + local.getMinutes(), mode: s.mode || 'off', power: Number(s.power||0) });
    }
    slots.sort((a,b)=>a.startHM-b.startHM);
    if (!slots.length) return null;
    const merged = [];
    for (const sl of slots) {
      const last = merged[merged.length-1];
      if (last && last.mode === sl.mode && last.power === sl.power && last.stopHM === sl.startHM) last.stopHM = sl.startHM + 15;
      else merged.push({ startHM: sl.startHM, stopHM: sl.startHM + 15, mode: sl.mode, power: sl.power });
    }
    return merged.map((m,i) => ({
      id: i, enabled: m.mode !== 'off' && m.power !== 0,
      startHM: m.startHM, stopHM: m.stopHM,
      mode: m.mode === 'charge' || m.mode === 'compensate' ? m.mode : (m.mode === 'discharge' ? 'discharge' : (m.mode === 'off' ? 'general' : m.mode)),
      pct: Math.abs(Number(m.power||0)), days: new Set([DAY_KEYS[dayIndex]]), dynamic: false,
    }));
  }

  _readWindows() {
    if (this._dirty) return;
    const planState = this._state(this._entity("sensor", "plan"));
    const wins = planState && planState.attributes && Array.isArray(planState.attributes.windows)
      ? planState.attributes.windows
      : null;
    const sig = JSON.stringify(wins || []);
    let segs = null;
    // Prefer full slot_schedule (rolling) over 4 inverter windows.
    const slotDayIdx = this._day === 'tomorrow' ? this._tomorrowIdx : this._todayIdx;
    const slotSegs = this._segsFromSlotSchedule(slotDayIdx);
    if (slotSegs && slotSegs.length) {
      while (slotSegs.length < MAX_WINDOWS) slotSegs.push(this._blankSeg(slotSegs.length));
      if (this._day === 'tomorrow') {
        this._plans.tomorrow.segs = slotSegs;
        this._segs = slotSegs;
        return;
      }
      segs = slotSegs;
    } else if (wins && wins.length && sig !== this._todaySig) {
      this._todaySig = sig;
      const todayDay = DAY_KEYS[this._todayIdx];
      const tomorrowDay = DAY_KEYS[(this._todayIdx + 1) % 7];
      const toSegs = (list) => { const out = list.map((w, i) => this._segFromWindow(w, i)); while (out.length < MAX_WINDOWS) out.push(this._blankSeg(out.length)); return out; };
      const hasExplicitDays = wins.some((w) => w && w.days && String(w.days).toLowerCase() !== "all");
      if (hasExplicitDays) {
        const todayWins = wins.filter((w) => expandDays((w && w.days) || "all").has(todayDay));
        const tomorrowWins = wins.filter((w) => expandDays((w && w.days) || "all").has(tomorrowDay));
        segs = toSegs(todayWins);
        this._plans.tomorrow.segs = toSegs(tomorrowWins);
        if (this._plan === "tomorrow") this._segs = this._plans.tomorrow.segs;
        this._tomorrowSig = JSON.stringify(tomorrowWins);
      } else {
        segs = toSegs(wins);
      }
      this._forecastSocAt = 0;
      void this._loadExpectedSoc();
    } else if (wins && wins.length) {
      segs = this._plans.today.segs;
    } else {
      segs = [];
      for (let n = 1; n <= MAX_WINDOWS; n++) segs.push(this._readWindow(n));
    }
    this._plans.today.segs = segs;
    if (this._plan === "today") this._segs = segs;
  }

  _readWindow(n) {
    const startState = this._state(this._entity("time", `window_${n}_start`));
    const stopState = this._state(this._entity("time", `window_${n}_stop`));
    const powerState = this._state(this._entity("number", `window_${n}_power`));
    const daysState = this._state(this._entity("text", `window_${n}_days`));

    const dynamic = n === MAX_WINDOWS && this._dynamicEnabled();
    const seg = {
      n,
      dynamic,
      enabled: false,
      mode: "charge",
      pct: 100,
      days: new Set(),
      startHM: { h: 0, m: 0 },
      stopHM: { h: 1, m: 0 },
    };
    if (!startState || !stopState || !powerState) return seg;

    seg.startHM = parseHM(startState.state);
    seg.stopHM = parseHM(stopState.state);
    if (minutesOf(seg.stopHM) <= minutesOf(seg.startHM)) {
      seg.stopHM = timeOf(clamp(minutesOf(seg.startHM) + this._slot, 0, 1439));
    }
    seg.days = expandDays(daysState ? daysState.state : "all");

    const signed = Number(powerState.state) || 0;
    if (signed < 0) {
      seg.mode = -signed <= PAUSE_MAX_PCT ? "pause" : "charge";
      seg.pct = clamp(Math.round(-signed), 1, 100);
      seg.enabled = true;
    } else if (signed > 0) {
      seg.mode = "discharge";
      seg.pct = clamp(Math.round(signed), 1, 100);
      seg.enabled = true;
    } else if (seg.days.size) {
      // A scheduled zero-power window is an explicit self-consumption block.
      seg.mode = "general";
      seg.enabled = true;
    }
    if (dynamic) {
      // The regulator sets the power, but the schedule is still the user's:
      // keep the row editable even while the power register reads 0 (off).
      seg.mode = "charge";
      seg.pct = signed < 0 ? clamp(Math.round(-signed), 1, 100) : 0;
      seg.enabled =
        seg.days.size > 0 &&
        minutesOf(seg.stopHM) > minutesOf(seg.startHM);
    }
    return seg;
  }

  _pricing() {
    const plan = this._state(this._entity("sensor", "plan"));
    const p = (plan && plan.attributes && plan.attributes.pricing) || {};
    const switchover = String(p.switchover_date || p.saldering_end_date || "2027-01-01");
    const today = new Date().toISOString().slice(0, 10);
    const salderingActive = p.saldering_active !== undefined ? Boolean(p.saldering_active) : today < switchover;
    const vatPercent = Number(p.vat_percent ?? 21);
    const postAdjRaw = Number(p.post_saldering_export_adjustment_per_kwh) || 0;
    const taxNext = Number(p.energy_tax_next_year_per_kwh) || 0;
    const zonneplanMethod = Boolean(p.zonneplan_method);
    let postAdj = postAdjRaw;
    if (postAdj === 0) {
      if (zonneplanMethod) postAdj = 0;
      else if (taxNext > 0) postAdj = -(taxNext * (1 + vatPercent / 100));
    }
    const ny = p.next_year || {};
    const thisYear = {
      importFee: Number(p.import_fee_per_kwh) || 0,
      exportFee: Number(p.export_fee_per_kwh) || 0,
      sellFee: Number(p.sell_fee_per_kwh) || 0,
      networkMonthly: Number(p.network_monthly_eur) || 0,
      supplierMonthly: Number(p.supplier_monthly_eur) || 0,
      systembeheerPerDayEur: Number(p.systembeheer_per_day_eur) || 0,
      vasteLeveringPerMonthEur: Number(p.vaste_levering_per_month_eur) || 0,
      verminderingEbPerDayEur: Number(p.vermindering_eb_per_day_eur) || 0,
      tax: Number(p.energy_tax_this_year_per_kwh) || 0,
    };
    const nextYear = {
      importFee: Number(ny.import_fee_per_kwh) || 0,
      exportFee: Number(ny.export_fee_per_kwh) || 0,
      sellFee: Number(ny.sell_fee_per_kwh) || 0,
      networkMonthly: Number(ny.network_monthly_eur) || 0,
      supplierMonthly: Number(ny.supplier_monthly_eur) || 0,
      tax: taxNext,
    };
    const identical = ["importFee","exportFee","sellFee","networkMonthly","supplierMonthly","tax"].every((k) => thisYear[k] === nextYear[k]);
    return {
      ...thisYear,
      switchoverDate: switchover,
      salderingEnd: switchover,
      postAdj,
      postAdjRaw,
      zonneplanMethod,
      vatPercent,
      netExporter: Boolean(p.net_exporter),
      taxThisYear: thisYear.tax,
      taxNextYear: taxNext,
      salderingActive,
      nextYear,
      identical,
      supplierName: String(p.supplier_name || 'Tibber'),
    };
  }

  _detectPrices() {
    const tryEntity = (id) => {
      const st = id ? this._state(id) : undefined;
      if (!st) return [];
      const a = st.attributes || {};
      let r = [];
      if (Array.isArray(a.prices) && a.prices.length) r = a.prices;
      else r = [].concat(a.prices_today || [], a.prices_tomorrow || [], a.raw_today || [], a.raw_tomorrow || []);
      return r;
    };
    let raw = tryEntity(this._priceEntity);
    if (!raw.length) raw = tryEntity(`sensor.${this._prefix}_stroomprijzen`);
    if (!raw.length) raw = tryEntity(`sensor.${this._prefix}_prices`);
    if (!raw.length) {
      // last resort: any sensor with prices attribute
      const all = Object.values((this._hass && this._hass.states) || {});
      const cand = all.find((s) => s.entity_id && s.entity_id.startsWith("sensor.") && Array.isArray(s.attributes?.prices) && s.attributes.prices.length);
      if (cand) raw = cand.attributes.prices;
    }
    // Optional separate export price entity.
    const planState = this._state ? this._state(this._entity("sensor", "plan")) : null;
    const exportEntity = (planState && planState.attributes && planState.attributes.export_price_entity) || this._config?.export_price_entity || "";
    const exportRaw = tryEntity(exportEntity);
    const exportByTs = new Map();
    for (const item of exportRaw) {
      if (!item) continue;
      const rawTime = item.time !== undefined ? item.time : item.start;
      const rawPrice = item.price !== undefined ? item.price : item.value;
      if (rawTime === undefined || rawPrice === undefined) continue;
      const t = (rawTime instanceof Date ? rawTime : new Date(rawTime)).getTime();
      const p = Number(rawPrice);
      if (!Number.isNaN(t) && !Number.isNaN(p)) exportByTs.set(t, p);
    }
    const pricing = this._pricing();
    const slots = [];
    for (const item of raw) {
      if (!item) continue;
      const rawTime = item.time !== undefined ? item.time : item.start;
      const rawPrice = item.price !== undefined ? item.price : item.value;
      if (rawTime === undefined || rawPrice === undefined) continue;
      const moment = rawTime instanceof Date ? rawTime : new Date(rawTime);
      const price = Number(rawPrice);
      if (Number.isNaN(moment.getTime()) || Number.isNaN(price)) continue;
      const slotDate = moment.toISOString().slice(0, 10);
      const useNext = slotDate >= String(pricing.switchoverDate || "9999-12-31");
      const cfg = useNext ? pricing.nextYear : pricing;
      const importPrice = price + (Number(cfg.importFee) || 0);
      let exportBase = exportByTs.has(moment.getTime()) ? exportByTs.get(moment.getTime()) : price;
      if (!exportByTs.has(moment.getTime())) {
        const vat = Number(pricing.vatPercent ?? 21);
        if (useNext) {
          const taxNext = Number(pricing.taxNextYear || 0);
          const postAdjRaw = Number(pricing.postAdjRaw) || 0;
          const adj = (pricing.zonneplanMethod && postAdjRaw === 0)
            ? 0
            : (postAdjRaw !== 0 ? postAdjRaw : (taxNext > 0 ? -(taxNext * (1 + vat / 100)) : 0));
          exportBase = price + adj;
        } else if (pricing.netExporter && Number(pricing.taxThisYear || 0) > 0) {
          exportBase = price - (Number(pricing.taxThisYear || 0) * (1 + vat / 100));
        }
      }
      const exportPrice = exportBase + (Number(cfg.exportFee) || 0) - (Number(cfg.sellFee) || 0);
      slots.push({ t: moment, price: importPrice, exportPrice });
    }
    slots.sort((a, b) => a.t - b.t);
    return slots;
  }

  // Windows that are on, and run on the selected day.
  _activeDayIndices() {
    const key = this._selectedKey();
    const indices = [];
    for (let i = 0; i < MAX_WINDOWS; i++) {
      const seg = this._segs[i];
      if (seg.enabled && seg.days.has(key)) indices.push(i);
    }
    return indices;
  }

  _isExpired(seg) {
    return (
      this._isToday() &&
      seg.enabled &&
      seg.days.has(this._selectedKey()) &&
      minutesOf(seg.stopHM) <= this._nowMinutes()
    );
  }

  _computeOrder() {
    const key = this._selectedKey();
    const active = [];
    const expired = [];
    const other = [];
    const off = [];
    for (let i = 0; i < MAX_WINDOWS; i++) {
      const seg = this._segs[i];
      if (!seg.enabled) {
        off.push(i);
        continue;
      }
      if (!seg.days.has(key)) {
        other.push(i);
        continue;
      }
      if (this._isExpired(seg)) expired.push(i);
      else active.push(i);
    }
    const byStart = (a, b) =>
      minutesOf(this._segs[a].startHM) - minutesOf(this._segs[b].startHM);
    active.sort(byStart);
    expired.sort(byStart);
    this._order = [...active, ...expired, ...other, ...off];
  }

  // -- rendering ---------------------------------------------------------

  _scheduleSocPreview() {
    clearTimeout(this._socPreviewTimer);
    this._socPreviewTimer = setTimeout(() => {
      this._forecastSocAt = 0;
      void this._loadExpectedSoc();
    }, 800);
  }

  _render() {
    this._segs = this._plans[this._plan].segs || this._segs;
    if (!this._segs.length) return;
    if (this._dirty) this._scheduleSocPreview();
    this._computeOrder();
    this._renderPlanHead();
    this._renderSoc();
    this._renderAxis();
    this._renderPrices();
    this._renderBand();
    for (let i = 0; i < MAX_WINDOWS; i++) this._renderRow(i);
    this._reorderRows();
    this._renderHint();
    this._renderDayCost();
  }

  async _callServiceWithResponse(domain, service, data) {
    const hass = this._hass;
    if (!hass) return null;
    if (typeof hass.callWS === "function") {
      const result = await hass.callWS({
        type: "call_service",
        domain,
        service,
        service_data: data,
        return_response: true,
      });
      return result && result.response !== undefined ? result.response : result;
    }
    const result = await hass.callService(domain, service, data, undefined, true, true);
    return result && result.response !== undefined ? result.response : result;
  }

  async _loadP1Today() {
    const at = Date.now();
    if (this._p1Today?.at && at - this._p1Today.at < 5 * 60 * 1000) return;
    this._p1Today = { ...(this._p1Today || {}), at };
    const importId = this._config?.p1_import_entity || "sensor.p1_meter_energy_import";
    const exportId = this._config?.p1_export_entity || "sensor.p1_meter_energy_export";
    try {
      const now = this._now || new Date();
      const start = new Date(now);
      start.setHours(0, 0, 0, 0);
      const hist = await this._hass.callWS({
        type: "history/history_during_period",
        start_time: start.toISOString(),
        end_time: now.toISOString(),
        entity_ids: [importId, exportId],
        minimal_response: true,
        no_attributes: true,
      });
      const delta = (rows) => {
        const vals = (rows || []).map((r) => Number(r.s)).filter(Number.isFinite);
        if (vals.length < 2) return null;
        return Math.max(0, vals[vals.length - 1] - vals[0]);
      };
      const bySlot = (rows) => {
        const out = Array(96).fill(0);
        const pts = (rows || []).map((r) => ({
          t: new Date((r.lu || r.lc) * 1000 || r.last_changed || r.last_updated),
          v: Number(r.s ?? r.state),
        })).filter((r) => Number.isFinite(r.v) && !Number.isNaN(r.t.getTime())).sort((a, b) => a.t - b.t);
        for (let i = 0; i < pts.length - 1; i++) {
          const dv = Math.max(0, pts[i + 1].v - pts[i].v);
          if (!dv) continue;
          const idx = Math.floor((pts[i].t.getHours() * 60 + pts[i].t.getMinutes()) / 15);
          if (idx >= 0 && idx < 96) out[idx] += dv;
        }
        return out;
      };
      const impRows = (hist && hist[importId]) || [];
      const expRows = (hist && hist[exportId]) || [];
      this._p1Today = {
        importKwh: delta(impRows),
        exportKwh: delta(expRows),
        importBySlot: bySlot(impRows),
        exportBySlot: bySlot(expRows),
        at,
      };
    } catch (_e) {
      // keep previous values
    }
  }

  async _loadExpectedSoc(force = false) {
    const at = Date.now();
    if (!force && this._forecastSocAt && at - this._forecastSocAt < 5 * 60 * 1000) return;
    this._forecastSocAt = at;
    try {
      const planState = this._state(this._entity("sensor", "plan"));
      const cfgMinSoc = Number(planState?.attributes?.min_soc);
      const minSoc = Number.isFinite(cfgMinSoc) ? cfgMinSoc : 20;
      const data = { soc_entity: this._socEntity, min_soc: minSoc, max_soc: 100 };
      let wins = [];
      try {
        wins = this._currentBothWindows ? (this._currentBothWindows() || []) : [];
      } catch (_e) {
        wins = [];
      }
      if (!wins.length && this._optimized) {
        wins = (this._optimized.windows || []).concat(
          (this._optimized.tomorrow && this._optimized.tomorrow.windows) || []
        );
      }
      if (!wins.length) {
        const planState = this._state(this._entity("sensor", "plan"));
        const pa = (planState && planState.attributes) || {};
        const pw = Array.isArray(pa.windows) ? pa.windows : [];
        const tw = (pa.tomorrow && Array.isArray(pa.tomorrow.windows)) ? pa.tomorrow.windows : [];
        wins = pw.concat(tw);
      }
      if (wins.length) data.windows = wins;
      let loadProfile = (Array.isArray(this._manualTomorrowLoadKw) && this._manualTomorrowLoadKw.length === 96)
        ? this._manualTomorrowLoadKw.map((v) => Number(v) || 0)
        : null;
      if (!loadProfile) {
        const prof = this._state(this._config.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`);
        const arr = prof && prof.attributes && prof.attributes.load;
        if (Array.isArray(arr) && arr.length === 96) loadProfile = arr.map((v) => Number(v) || 0);
      }
      if (loadProfile) data.load_profile = loadProfile;
      if (!this._manualTomorrowLoadKw) {
        const loadRef = this._tomorrowTempDate || (() => { const v=this.shadowRoot?.querySelector('#tomorrow_temp_date')?.value?.trim()||''; const m=v.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})$/); if(!m) return null; const a=+m[1],b=+m[2],y=m[3]; const dd=a>12?a:(b>12?b:a); const mm=a>12?b:(b>12?a:b); return `${y}-${String(mm).padStart(2,'0')}-${String(dd).padStart(2,'0')}`; })() || this._tomorrowPriceDate || null;
        if (loadRef) data.load_reference_date = loadRef;
      }
      const pvRef = this._tomorrowWeatherDate || (() => { const v=this.shadowRoot?.querySelector('#tomorrow_weather_date')?.value?.trim()||''; const m=v.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})$/); if(!m) return null; const a=+m[1],b=+m[2],y=m[3]; const dd=a>12?a:(b>12?b:a); const mm=a>12?b:(b>12?a:b); return `${y}-${String(mm).padStart(2,'0')}-${String(dd).padStart(2,'0')}`; })();
      if (pvRef) data.pv_reference_date = pvRef;
      const response = await this._callServiceWithResponse(
        "goodwe_tou",
        "forecast_soc",
        data
      );
      const now = this._now || new Date();
      const endToday = new Date(now);
      endToday.setHours(24, 0, 0, 0);
      const endTomorrow = new Date(endToday);
      endTomorrow.setDate(endTomorrow.getDate() + 1);
      let today = null;
      let tomorrow = null;
      const points = [];
      const toPoints = (arr) => (arr||[]).map((point)=>{ const moment=new Date(point.time); const value=Number(point.soc); return Number.isNaN(value)?null:{t:moment,soc:value}; }).filter(Boolean);
      for (const p of toPoints(response && response.points)) {
        points.push(p);
        if (p.t <= endToday) today = p.soc;
        if (p.t <= endTomorrow) tomorrow = p.soc;
      }
      this._expectedEndSoc = { today, tomorrow };
      this._forecastSocPoints = points;
      this._forecastSocLow = toPoints(response && response.points_low);
      this._forecastSocHigh = toPoints(response && response.points_high);
      try {
        const socEntity = this._socEntity || "sensor.battery_state_of_charge";
        const startToday = new Date(now);
        startToday.setHours(0, 0, 0, 0);
        const hist = await this._hass.callWS({
          type: "history/history_during_period",
          start_time: startToday.toISOString(),
          end_time: now.toISOString(),
          entity_ids: [socEntity],
          minimal_response: true,
          no_attributes: true,
        });
        const rows = (hist && hist[socEntity]) || [];
        this._actualSocPoints = rows
          .map((r) => ({ t: new Date(r.lu * 1000 || r.last_updated || r.lc * 1000), soc: Number(r.s) }))
          .filter((r) => Number.isFinite(r.soc));
      } catch (_e) {
        this._actualSocPoints = this._actualSocPoints || [];
      }
    } catch (err) {
      this._expectedEndSoc = { today: null, tomorrow: null };
      this._forecastSocPoints = this._forecastSocPoints || [];
    }
    this._renderSoc();
    const prev = this._plan;
    for (const key of ["today", "tomorrow"]) {
      this._plan = key;
      this._renderPrices();
    }
    this._plan = prev;
  }

  _openLog() {
    const dashboard = location.pathname.split("/").filter(Boolean)[0] || "lovelace";
    history.pushState(null, "", `/${dashboard}/goodwe-tou-diagnostics`);
    window.dispatchEvent(
      new CustomEvent("location-changed", { detail: { replace: false } })
    );
  }

  _renderPower() {
    const root = this.shadowRoot;
    const chip = root && root.querySelector("#pwr_chip");
    if (!chip || !this._hass) return;
    const pState = this._state("sensor.battery_power");
    const p = pState ? parseFloat(pState.state) : NaN;
    const valEl = root.querySelector("#pwr_val");
    const iconEl = root.querySelector("#pwr_icon");
    const battEl = root.querySelector("#pwr_batt");
    if (!Number.isFinite(p)) {
      if (valEl) { valEl.textContent = "- W"; valEl.style.color = "var(--primary-text-color)"; }
      if (iconEl) { iconEl.setAttribute("icon", "mdi:arrow-up-bold"); iconEl.style.color = "var(--primary-text-color)"; }
      if (battEl) { battEl.style.color = "var(--primary-text-color)"; }
      chip.style.borderColor = "var(--divider-color)";
      return;
    }
    const watts = Math.round(Math.abs(p));
    let g = parseFloat(((this._hass.states["sensor.active_power"] || {}).state));
    const m = parseFloat(((this._hass.states["sensor.meter_active_power_total"] || {}).state));
    if (!Number.isFinite(g)) g = m;

    let color = "var(--primary-text-color)";
    let icon = "mdi:battery";
    if (p < -10) {
      icon = "mdi:arrow-down-bold";
      color = (Number.isFinite(g) && g < -100) ? "#9c27b0" : "#4caf50";
    } else if (p > 10) {
      icon = "mdi:arrow-up-bold";
      color = "#ffffff";
    }
    if (battEl) battEl.style.color = color;
    if (iconEl) {
      iconEl.setAttribute("icon", icon);
      iconEl.style.color = color;
    }
    if (valEl) {
      valEl.textContent = `${watts} W`;
      valEl.style.color = color;
    }
    chip.style.borderColor = (color === "var(--primary-text-color)") ? "var(--divider-color)" : color;
  }

  _renderGrid() {
    const root = this.shadowRoot;
    const chip = root && root.querySelector("#grid_chip");
    if (!chip || !this._hass) return;
    const planState = this._state(this._entity("sensor", "plan"));
    const attrEntity = planState?.attributes?.p1_power_entity;
    const entityId = this._config?.p1_power_entity || this._config?.grid_power_entity || attrEntity || "sensor.p1_meter_power";
    const st = this._state(entityId);
    const p = st ? parseFloat(st.state) : NaN;
    const valEl = root.querySelector("#grid_val");
    const iconEl = root.querySelector("#grid_icon");
    if (!Number.isFinite(p)) {
      if (valEl) { valEl.textContent = "- W"; valEl.style.color = "var(--primary-text-color)"; }
      if (iconEl) iconEl.style.color = "var(--primary-text-color)";
      chip.style.borderColor = "var(--divider-color)";
      return;
    }
    const watts = Math.round(Math.abs(p));
    let color = "#ffffff";
    if (p > 150) color = "#9c27b0";
    else if (p < 0) color = "#4caf50";
    if (valEl) { valEl.textContent = `${watts} W`; valEl.style.color = color; }
    if (iconEl) { iconEl.style.color = color; iconEl.setAttribute("icon", "mdi:transmission-tower"); }
    chip.style.borderColor = (color === "#ffffff") ? "var(--divider-color)" : color;
  }

  _dayCostSummary(dayStart) {
    try {
    const next = addDays(dayStart, 1);
    const now = this._now || new Date();
    let slots = (this._priceSlots || []).filter((s) => s.t >= dayStart && s.t < next);
    let estimatedPrices = false;
    // Tomorrow: if no prices yet, use today's prices as estimate.
    const todayStart = startOfDay(now);
    const isTomorrow = dayStart.toDateString() === addDays(todayStart, 1).toDateString();
    const isToday = dayStart.toDateString() === todayStart.toDateString();
    if (isTomorrow && Array.isArray(this._manualTomorrowPriceSlots) && this._manualTomorrowPriceSlots.length) {
      slots = this._manualTomorrowPriceSlots.map((s) => { const t = new Date(dayStart); t.setHours(s.t.getHours(), s.t.getMinutes(), 0, 0); return { ...s, t }; });
      estimatedPrices = true;
    } else if (!slots.length && isTomorrow) {
      const todaySlots = (this._priceSlots || []).filter((s) => s.t >= todayStart && s.t < addDays(todayStart, 1));
      if (todaySlots.length) {
        slots = todaySlots.map((s) => {
          const t = new Date(s.t);
          t.setDate(t.getDate() + 1);
          return { ...s, t };
        });
        estimatedPrices = true;
      }
    }
    const profileId = this._config?.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`;
    const prof = this._state ? this._state(profileId) : null;
    let loadArr = (prof?.attributes?.load) || [];
    let impArr = (prof?.attributes?.import) || loadArr;
    let expArr = (prof?.attributes?.export) || [];
    if (isTomorrow && Array.isArray(this._manualTomorrowLoadKw) && this._manualTomorrowLoadKw.length === 96) {
      loadArr = this._manualTomorrowLoadKw.map(v => Math.max(0, Number(v)||0)); // kW
      impArr = loadArr;
      expArr = Array(96).fill(0);
    }
    const planKey = isToday ? "today" : "tomorrow";
    const segs = (this._plans && this._plans[planKey] && this._plans[planKey].segs) || this._segs || [];
    const dayKey = isToday ? this._todayIdx : (this._todayIdx + 1) % 7;
    const dayNameKey = DAY_KEYS[dayKey];
    const planState = this._state ? this._state(this._entity("sensor", "plan")) : null;
    const pAttrs = (planState && planState.attributes) || {};
    const maxCharge = Number(pAttrs.max_charge_power || pAttrs.power_kw || 7) || 7;
    const chargeKw = Number(pAttrs.charge_kw || 0) || maxCharge;
    const dischargeKw = Number(pAttrs.discharge_kw || 0) || maxCharge;
    const activeSeg = (minutes) => {
      for (let i = 0; i < segs.length; i++) {
        const s = segs[i];
        if (!s || !s.enabled || !(s.days instanceof Set ? s.days.has(dayNameKey) : (s.days||[]).includes(dayNameKey))) continue;
        if (minutesOf(s.startHM) <= minutes && minutes < minutesOf(s.stopHM)) return s;
      }
      return null;
    };

    let pastCost = 0, pastExport = 0, futureCost = 0, futureExport = 0;
    let pastImpPriceSum = 0, pastExpPriceSum = 0, pastPriceN = 0;
    const p1ImpBySlot = (isToday && this._p1Today && Array.isArray(this._p1Today.importBySlot)) ? this._p1Today.importBySlot : null;
    const p1ExpBySlot = (isToday && this._p1Today && Array.isArray(this._p1Today.exportBySlot)) ? this._p1Today.exportBySlot : null;
    for (const s of slots) {
      const mi = s.t.getHours() * 60 + s.t.getMinutes();
      const idx = Math.floor(mi / 15);
      const impKwh = Math.max(0, Number(impArr[idx] || 0)) * 0.25;
      const expKwh = Math.max(0, Number(expArr[idx] || 0)) * 0.25;
      const isPast = isToday && s.t < now;
      if (isPast) {
        const usedImp = p1ImpBySlot ? Math.max(0, Number(p1ImpBySlot[idx] || 0)) : impKwh;
        const usedExp = p1ExpBySlot ? Math.max(0, Number(p1ExpBySlot[idx] || 0)) : expKwh;
        pastCost += usedImp * Number(s.price);
        pastExport += usedExp * Number(s.exportPrice ?? s.price);
        pastImpPriceSum += Number(s.price);
        pastExpPriceSum += Number(s.exportPrice ?? s.price);
        pastPriceN++;
      } else {
        const seg = activeSeg(mi);
        let mode = seg ? seg.mode : "";
        let pct = seg ? ((seg.mode === "general" ? 0 : (Number(seg.pct) || 100)) / 100) : 1;
        if (!mode || mode === "off" || mode === "auto") {
          const sm = (typeof this._slotModeFor === "function") ? String(this._slotModeFor(dayStart, idx) || "") : "";
          if (sm && sm !== "off" && sm !== "auto") { mode = sm; pct = 1; }
        }
        if (mode === "discharge" || ["charge","extra_charge","protective_charge"].includes(mode)) {
          const houseKwh = Math.max(0, Number(loadArr[idx] || 0)); // kWh per 15-min slot
          const net = mode === "discharge"
            ? (houseKwh - dischargeKw * pct * 0.25)
            : (houseKwh + chargeKw * pct * 0.25);
          if (net >= 0) futureCost += net * Number(s.price); else futureExport += (-net) * Number(s.exportPrice ?? s.price);
        } else {
          futureCost += impKwh * Number(s.price);
          futureExport += expKwh * Number(s.exportPrice ?? s.price);
        }
      }
    }

    // Fallback when per-slot P1 is unavailable: use P1 total delta with average past slot price.
    if (isToday && pastPriceN > 0 && this._p1Today && !p1ImpBySlot && !p1ExpBySlot) {
      const avgPastImportPrice = pastImpPriceSum / pastPriceN;
      const avgPastExportPrice = pastExpPriceSum / pastPriceN;
      if (Number.isFinite(this._p1Today.importKwh)) pastCost = this._p1Today.importKwh * avgPastImportPrice;
      if (Number.isFinite(this._p1Today.exportKwh)) pastExport = this._p1Today.exportKwh * avgPastExportPrice;
    }

    const x = pastCost - pastExport;
    const y = futureCost - futureExport;
    // Expected house consumption (profile) for the day.
    let consumptionKwh = 0;
    for (let i = 0; i < 96; i++) consumptionKwh += Math.max(0, Number(loadArr[i] || 0)); // kWh per 15-min slot
    return { cost: x + y, used: x, expected: y, hasPrices: slots.length > 0, slots: slots.length, estimatedPrices, consumptionKwh };
    } catch (e) { console.error("dayCostSummary failed", e); return { cost: 0, used: 0, expected: 0, hasPrices: false, slots: 0, estimatedPrices: false, consumptionKwh: 0 }; }
  }


  async _loadProfile(kind) {
    const def = kind === 'taxes' ? 'nl_2026.yaml' : 'tibber.yaml';
    const name = window.prompt(`Load ${kind} profile (YAML filename in /config/www/goodwe_tou_tariffs/${kind}/):`, def);
    if (!name) return;
    const service = kind === 'taxes' ? 'load_tax_profile' : 'load_supplier_profile';
    try {
      const res = await this._hass.callService('goodwe_tou', service, {profile: name}, undefined, true, true);
      const msg = res?.response?.loaded ? `Loaded ${res.response.loaded}` : 'Loaded';
      window.alert(msg);
    } catch (e) {
      window.alert(`Failed to load ${kind} profile: ${e?.message || e}`);
    }
  }

  async _openHistory() {
    const root = this.shadowRoot;
    let modal = root.querySelector('#history-modal');
    if (!modal) {
      modal = document.createElement('div');
      modal.id = 'history-modal';
      modal.style.cssText = 'display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;align-items:center;justify-content:center;';
      modal.innerHTML = `<div style="background:var(--card-background-color,#fff);color:var(--primary-text-color,#111);max-width:none;width:98vw;max-height:94vh;overflow:auto;border-radius:12px;padding:16px;box-shadow:0 8px 30px rgba(0,0,0,.35);font-size:13px;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
          <h3 style="margin:0">${this._t("planningHistoryReadOnly")}</h3>
          <div style="display:flex;gap:8px;align-items:center;"><select id="hist-month"></select><button id="hist-close" class="modebtn">${this._t("close")}</button></div>
        </div>
        <div id="hist-body">${this._t("loading")}</div>
      </div>`;
      root.appendChild(modal);
      modal.addEventListener('click', (e)=>{ if(e.target===modal) modal.style.display='none'; });
      modal.querySelector('#hist-close').addEventListener('click', ()=> modal.style.display='none');
      modal.querySelector('#hist-month').addEventListener('change', (e)=> this._renderHistory(e.target.value));
    }
    modal.style.display='flex';
    await this._renderHistory();
  }

  async _renderHistory(month) {
    const root = this.shadowRoot;
    const body = root.querySelector('#hist-body');
    const sel = root.querySelector('#hist-month');
    if (!body) return;
    body.textContent = this._t('loading');
    try {
      const res = await this._hass.callService('goodwe_tou', 'get_plan_history', month ? {month} : {}, undefined, true, true);
      const data = res?.response || res || {};
      const months = data.months || [];
      const cur = data.month || month || (months[months.length-1]||'');
      if (sel && sel.options.length !== months.length) {
        sel.innerHTML = months.map(m=>`<option value="${m}" ${m===cur?'selected':''}>${m}</option>`).join('');
      }
      if (sel && cur) sel.value = cur;
      const rows = data.rows || [];
      if (!rows.length) { body.innerHTML = '<p>No history data for this month yet. (Stored when planning is calculated.)</p>'; return; }
      // group by day
      const byDay = new Map();
      for (const r of rows) {
        const day = String(r.tijd||'').slice(0,10);
        if (!byDay.has(day)) byDay.set(day, []);
        byDay.get(day).push(r);
      }
      const days = Array.from(byDay.keys()).sort();
      const esc = (s)=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
      const selectedDay = this._historyDay && byDay.has(this._historyDay) ? this._historyDay : days[days.length-1];
      this._historyDay = selectedDay;
      const list = days.map(day => {
        const d = new Date(day+'T00:00:00');
        const label = isNaN(d) ? day : d.toLocaleDateString(undefined,{weekday:'short', year:'numeric', month:'2-digit', day:'2-digit'});
        const active = day===selectedDay;
        return `<button data-day="${esc(day)}" style="display:block;width:100%;text-align:left;padding:8px 10px;margin:2px 0;border:1px solid ${active?'var(--primary-color,#03a9f4)':'#ccc'};border-radius:8px;background:${active?'rgba(3,169,244,.12)':'transparent'};cursor:pointer;font:inherit;">${esc(label)}</button>`;
      }).join('');
      const items = byDay.get(selectedDay) || [];
      let table = `<div style="overflow:auto"><table style="width:100%;border-collapse:collapse;font-size:13px;min-width:700px"><thead><tr>
          <th style="text-align:left;border-bottom:1px solid #ccc;padding:6px 8px;min-width:70px">${this._t("time")}</th>
          <th style="text-align:right;border-bottom:1px solid #ccc;padding:6px 8px;min-width:120px">${this._t("import")} €/kWh</th>
          <th style="text-align:right;border-bottom:1px solid #ccc;padding:6px 8px;min-width:120px">${this._t("export")} €/kWh</th>
          <th style="text-align:left;border-bottom:1px solid #ccc;padding:6px 8px;min-width:110px">${this._t("mode")}</th>
          <th style="text-align:left;border-bottom:1px solid #ccc;padding:6px 8px;min-width:220px">${this._t("reason")}</th>
        </tr></thead><tbody>`;
      for (const r of items) {
        const t = String(r.tijd||'').slice(11,16);
        const mode = String(r.planned_mode||'');
        const color = mode==='charge'?'#b71c1c':mode==='compensate'?'#6a1b9a':mode==='discharge'?'#1b5e20':mode==='pause'?'#1565c0':'#666';
        table += `<tr>
            <td style="padding:5px 8px;border-bottom:1px solid #eee">${esc(t)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee;text-align:right">${esc(r.import_eur_kwh)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee;text-align:right">${esc(r.export_eur_kwh)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee;color:${color};font-weight:600">${esc(mode)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee">${esc(r.reason||'')}</td>
          </tr>`;
      }
      table += `</tbody></table></div>`;
      body.innerHTML = `<div style="opacity:.75;margin-bottom:8px">Read-only history. Source: monthly planning CSV in /config/www/&lt;Supplier&gt;/planning_YYYY-MM.csv</div>
        <div style="display:flex;gap:12px;align-items:flex-start;">
          <div style="width:220px;min-width:180px;max-height:60vh;overflow:auto">${list}</div>
          <div style="flex:1;min-width:0">${table}</div>
        </div>`;
      body.querySelectorAll('[data-day]').forEach(btn => btn.addEventListener('click', () => { this._historyDay = btn.getAttribute('data-day'); this._renderHistory(sel?.value); }));
    } catch (e) {
      body.innerHTML = `<p style="color:#c62828">Failed to load history: ${String(e?.message||e)}</p>`;
    }
  }

  async _openInvoice() {
    const modal = this.shadowRoot?.querySelector("#invoice_modal");
    if (!modal) return;
    modal.style.display = "flex";
    const body = this.shadowRoot.querySelector("#invoice_body");
    if (!this._invoiceMonths) {
      if (body) body.textContent = this._t('loadingConsumptionCsv') || 'Loading consumption CSV...';
      try { await this._loadInvoiceCsv(); } catch (e) { if (body) body.textContent = "Could not load /local/verbruiksgegevens.csv: " + (e?.message || e); return; }
    }
    const sel = this.shadowRoot.querySelector("#invoice_month");
    if (sel && !sel.options.length) {
      const months = Object.keys(this._invoiceMonths || {}).sort().reverse();
      for (const m of months) { const o = document.createElement("option"); o.value = m; o.textContent = m; sel.appendChild(o); }
      // default to previous month
      const d = new Date(); d.setDate(1); d.setMonth(d.getMonth()-1);
      const prev = d.toISOString().slice(0,7);
      if (months.includes(prev)) sel.value = prev;
    }
    this._renderInvoice(sel?.value);
  }

  _closeInvoice() {
    const modal = this.shadowRoot?.querySelector("#invoice_modal");
    if (modal) modal.style.display = "none";
  }

  async _loadInvoiceCsv() {
    const names = [];
    const now = new Date();
    for (let i=0;i<18;i++){ const d=new Date(now.getFullYear(), now.getMonth()-i, 1); const ym=`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}`; names.push(`Tibber/verbruiksgegevens_${ym}.csv`); names.push(`Tibber/consumption_data_${ym}.csv`); names.push(`verbruiksgegevens_${ym}.csv`); names.push(`consumption_data_${ym}.csv`); }
    names.push('Tibber/verbruiksgegevens.csv','Tibber/consumption_data.csv','verbruiksgegevens.csv','consumption_data.csv');
    let text = '';
    for (const name of names) {
      try { const resp = await fetch(`/local/${name}`, {cache: 'no-store'}); if (resp.ok) { const t = await resp.text(); if (t && t.includes(';')) text += (text ? '\n' : '') + t.split(/\r?\n/).filter((l,idx)=> idx===0 ? !text : !l.toLowerCase().startsWith('tijd')).join('\n'); } } catch {}
    }
    if (!text) throw new Error('No CSV found in /local/');
    const lines = text.split(/\r?\n/).filter(Boolean);
    if (lines.length < 2) throw new Error("CSV empty");
    const header = lines[0].split(";").map(s => s.trim());
    const idx = (name) => header.findIndex(h => h === name || h.trim() === name);
    const iTime = idx("tijd"), iCons = header.findIndex(h=>h.includes("consumptie")), iProd = header.findIndex(h=>h.includes("production"));
    const iCT1 = header.findIndex(h=>h.trim().startsWith("Cons Tarif 1"));
    const iCT2 = header.findIndex(h=>h.trim().startsWith("Cons Tarif 2"));
    const iPT1 = header.findIndex(h=>h.trim().startsWith("Prod Tarif 1"));
    const iPT2 = header.findIndex(h=>h.trim().startsWith("Prod Tarif 2"));
    const iPrice = header.findIndex(h=>h.toLowerCase().includes("tibber"));
    const num = (v) => { if(v==null) return null; v=String(v).trim().replace(/\s+/g,'').replace(',','.'); if(!v||v==='unknown'||v==='unavailable') return null; const n=Number(v); return Number.isFinite(n)?n:null; };
    const parseDt = (s) => { s=String(s||'').trim(); const m=s.match(/^(\d{4})\.(\d{2})\.(\d{2})-(\d{2}):(\d{2}):(\d{2})/); if(!m) return null; return new Date(+m[1], +m[2]-1, +m[3], +m[4], +m[5], +m[6]); };
    const rows = [];
    for (let i=1;i<lines.length;i++) {
      const cols = lines[i].split(";");
      const dt = parseDt(cols[iTime]); if(!dt) continue;
      rows.push({dt, ct1:num(cols[iCT1]), ct2:num(cols[iCT2]), pt1:num(cols[iPT1]), pt2:num(cols[iPT2]), price:num(cols[iPrice])});
    }
    rows.sort((a,b)=>a.dt-b.dt);
    for (const r of rows) { r.imp=0; r.exp=0; }
    for (let i=1;i<rows.length;i++) {
      const p=rows[i-1], c=rows[i];
      let imp=0, exp=0;
      for (const k of ['ct1','ct2']) { const d=(c[k]!=null&&p[k]!=null)?(c[k]-p[k]):0; if(d>-0.001 && d<100) imp+=Math.max(0,d); }
      for (const k of ['pt1','pt2']) { const d=(c[k]!=null&&p[k]!=null)?(c[k]-p[k]):0; if(d>-0.001 && d<100) exp+=Math.max(0,d); }
      p.imp=imp; p.exp=exp; // delta belongs to the starting slot
    }
    const months = {};
    for (const r of rows) {
      const key = r.dt.toISOString().slice(0,7); // local-ish; good enough
      if (!months[key]) months[key] = {rows:[]};
      months[key].rows.push(r);
    }
    // fix month key using local year-month
    const months2 = {};
    for (const r of rows) {
      const key = `${r.dt.getFullYear()}-${String(r.dt.getMonth()+1).padStart(2,'0')}`;
      if (!months2[key]) months2[key] = [];
      months2[key].push(r);
    }
    this._invoiceMonths = months2;
  }

  _renderInvoice(monthKey) {
    const body = this.shadowRoot?.querySelector("#invoice_body");
    if (!body) return;
    const rows = (this._invoiceMonths||{})[monthKey];
    if (!rows || !rows.length) { body.textContent = "No data for " + monthKey; return; }
    const imp = rows.reduce((a,r)=>a+(r.imp||0),0);
    const exp = rows.reduce((a,r)=>a+(r.exp||0),0);
    const impCost = rows.reduce((a,r)=>a+(r.imp||0)*(r.price||0),0);
    const expVal = rows.reduce((a,r)=>a+(r.exp||0)*(r.price||0),0);
    const avgImpAllIn = imp>0?impCost/imp:0;
    const avgExpAllIn = exp>0?expVal/exp:0;
    const pr = this._pricing ? this._pricing() : {};
    const vatPct = Number(pr.vatPercent ?? 21);
    const vat = 1 + vatPct/100;
    // defaults match Tibber 2026 invoice components
    const inkoop = 0.0205; // €/kWh excl btw
    const energyTax = (Number(pr.taxThisYear)||0) > 0 ? Number(pr.taxThisYear) : 0.0916; // €/kWh excl btw
    const sellFee = (Number(pr.sellFee)||0) > 0 ? Number(pr.sellFee) : inkoop;
    const energyImp = Math.round(((avgImpAllIn/vat) - inkoop - energyTax) * 10000) / 10000; // excl btw, rounded to 0.01 ct
    const energyExp = Math.round(((avgExpAllIn/vat) - inkoop - energyTax) * 10000) / 10000; // excl btw component
    const varExcl = imp*energyImp + imp*inkoop + imp*energyTax;
    const terExcl = -(exp*energyExp) - (exp*inkoop) + (exp*sellFee) - (exp*energyTax); // matches PDF layout
    // fixed costs: use configured values, fall back to Tibber 2026 sample defaults
    const days = new Set(rows.map(r=>`${r.dt.getFullYear()}-${String(r.dt.getMonth()+1).padStart(2,'0')}-${String(r.dt.getDate()).padStart(2,'0')}`)).size;
    const systeembeheerPerDay = (Number(pr.systembeheerPerDayEur)||Number(pr.systembeheer_per_day_eur)||0) || 1.0772;
    const vasteLeveringPerMonth = (Number(pr.vasteLeveringPerMonthEur)||Number(pr.vaste_levering_per_month_eur)||0) || 4.95;
    const vermEnergiebelastingPerDay = (Number(pr.verminderingEbPerDayEur)||Number(pr.vermindering_eb_per_day_eur)||0) || -1.4242;
    const fixedExcl = days*systeembeheerPerDay + vasteLeveringPerMonth + days*vermEnergiebelastingPerDay;
    const subtotaalExcl = varExcl + terExcl + fixedExcl;
    const btwAmount = subtotaalExcl * (vatPct/100);
    const totalIncl = subtotaalExcl + btwAmount;
    const fmt = (n) => `€ ${n.toFixed(2)}`;
    const fmtCt = (n) => `${(n*100).toFixed(2)} ct/kWh`;
    const fmtKwh = (n) => `${n.toFixed(2)} kWh`;
    body.innerHTML = `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px;">
        <div><b>Period:</b> ${monthKey}</div>
        <div><b>Source:</b> /local/verbruiksgegevens.csv (P1 quarter deltas)</div>
      </div>
      <div style="border:1px solid var(--divider-color,#ddd);border-radius:8px;padding:12px;margin-bottom:10px;">
        <div style="font-weight:700;margin-bottom:6px;">${this._t("variableCosts")}</div>
        <div style="display:flex;justify-content:space-between"><span>Stroomverbruik ${fmtKwh(imp)} à ${fmtCt(energyImp)}</span><span>${fmt(imp*energyImp)}</span></div>
        <div style="display:flex;justify-content:space-between"><span>Inkoopvergoeding ${fmtKwh(imp)} à ${fmtCt(inkoop)}</span><span>${fmt(imp*inkoop)}</span></div>
        <div style="display:flex;justify-content:space-between"><span>Energiebelasting ${fmtKwh(imp)} à ${fmtCt(energyTax)}</span><span>${fmt(imp*energyTax)}</span></div>
        <div style="display:flex;justify-content:space-between;font-weight:700;border-top:1px solid #ddd;margin-top:6px;padding-top:6px;"><span>Subtotaal excl. btw</span><span>${fmt(varExcl)}</span></div>
      </div>
      <div style="border:1px solid var(--divider-color,#ddd);border-radius:8px;padding:12px;margin-bottom:10px;">
        <div style="font-weight:700;margin-bottom:6px;">${this._t("exportProduction")}</div>
        <div style="display:flex;justify-content:space-between"><span>Productie ${fmtKwh(exp)} à ${fmtCt(-energyExp)}</span><span>${fmt(-(exp*energyExp))}</span></div>
        <div style="display:flex;justify-content:space-between"><span>Inkoopvergoeding ${fmtKwh(exp)} à ${fmtCt(-inkoop)}</span><span>${fmt(-(exp*inkoop))}</span></div>
        <div style="display:flex;justify-content:space-between"><span>Verkoopvergoeding ${fmtKwh(exp)} à ${fmtCt(sellFee)}</span><span>${fmt(exp*sellFee)}</span></div>
        <div style="display:flex;justify-content:space-between"><span>Energiebelasting ${fmtKwh(exp)} à ${fmtCt(-energyTax)}</span><span>${fmt(-(exp*energyTax))}</span></div>
        <div style="display:flex;justify-content:space-between;font-weight:700;border-top:1px solid #ddd;margin-top:6px;padding-top:6px;"><span>Subtotaal excl. btw</span><span>${fmt(terExcl)}</span></div>
      </div>
      <div style="border:1px solid var(--divider-color,#ddd);border-radius:8px;padding:12px;margin-bottom:10px;">
        <div style="font-weight:700;margin-bottom:6px;">${this._t("fixedCosts")}</div>
        <div style="display:flex;justify-content:space-between"><span>Systeembeheerkosten ${days} dagen à € ${systeembeheerPerDay.toFixed(2)}/dag</span><span>${fmt(days*systeembeheerPerDay)}</span></div>
        <div style="display:flex;justify-content:space-between"><span>${this._t("fixedSupplyCostMonth")}</span><span>${fmt(vasteLeveringPerMonth)}</span></div>
        <div style="display:flex;justify-content:space-between"><span>Vermindering energiebelasting ${days} dagen à € ${vermEnergiebelastingPerDay.toFixed(2)}/dag</span><span>${fmt(days*vermEnergiebelastingPerDay)}</span></div>
        <div style="display:flex;justify-content:space-between;font-weight:700;border-top:1px solid #ddd;margin-top:6px;padding-top:6px;"><span>Subtotaal excl. btw</span><span>${fmt(fixedExcl)}</span></div>
      </div>
      <div style="display:flex;justify-content:space-between;padding:6px 2px;"><span>Btw (${vatPct}%)</span><span>${fmt(btwAmount)}</span></div>
      <div style="display:flex;justify-content:space-between;font-weight:800;font-size:16px;padding:8px 2px;border-top:2px solid #999;"><span>Totaal incl. btw</span><span>${fmt(totalIncl)}</span></div>
      <div style="margin-top:8px;color:var(--secondary-text-color);font-size:11px;">Calculated from P1 quarter-hour counter deltas × Tibber price in CSV. Energy component derived as (Tibber all-in / (1+BTW)) − inkoopvergoeding − energiebelasting. Fixed costs use Tibber 2026 defaults from sample invoices; adjust in code/config if needed.</div>
    `;
  }
  _renderCostChips() {
    const root = this.shadowRoot;
    if (!root || !this._hass) return;
    const todayStart = startOfDay(this._now || new Date());
    const tomorrowStart = addDays(todayStart, 1);

    const today = this._dayCostSummary(todayStart);
    const pr = this._pricing();
    const useNext = localIsoDate(new Date()) >= String(pr.switchoverDate || "9999-12-31");
    const activeFixed = useNext ? pr.nextYear : pr;
    const monthlyFixed = (Number(activeFixed.networkMonthly) || 0) + (Number(activeFixed.supplierMonthly) || 0);
    const totalWithFixed = (Number(today.cost) || 0) + monthlyFixed;
    const todayEl = root.querySelector("#daycost_val");
    const todayChip = root.querySelector("#daycost_chip");
    if (todayChip) todayChip.style.display = "none";

    const tomorrow = this._dayCostSummary(tomorrowStart);
    const tomUseNext = localIsoDate(addDays(todayStart,1)) >= String(pr.switchoverDate || "9999-12-31");
    const tomFixedCfg = tomUseNext ? pr.nextYear : pr;
    const tomMonthlyFixed = (Number(tomFixedCfg.networkMonthly) || 0) + (Number(tomFixedCfg.supplierMonthly) || 0);
    const tomTotal = (Number(tomorrow.cost) || 0) + tomMonthlyFixed;
    const tomEl = root.querySelector("#tomorrow_cost_val");
    const tomChip = root.querySelector("#tomorrow_cost_chip");
    if (tomChip) tomChip.style.display = "none";
  }

  _renderApplyButtons() {
    const root = this.shadowRoot;
    const recalcBtn = root && root.querySelector("#recalc_needed");
    if (recalcBtn) {
      const need = !!this._recalcNeeded;
      recalcBtn.style.display = "";
      recalcBtn.style.background = need ? "#1e88e5" : "transparent";
      recalcBtn.style.color = need ? "#fff" : "var(--secondary-text-color)";
      recalcBtn.style.border = need ? "1px solid #1e88e5" : "1px solid var(--divider-color)";
      recalcBtn.title = need ? "Recalculate needed" : "No recalculation needed";
      if (!recalcBtn._wired) {
        recalcBtn._wired = true;
        recalcBtn.addEventListener("click", async () => {
          recalcBtn.disabled = true; recalcBtn.textContent = "⏳";
          const hint = this.shadowRoot && this.shadowRoot.querySelector('.hint');
          if (hint) { hint.textContent = (this._t("recalculatingWait") || "Bezig met herberekenen, even wachten..."); hint.style.fontWeight = '700'; }
          // clear visible plans first
          for (const key of ["today","tomorrow"]) {
            this._withPlan(key, () => { this._segs = []; for (let i=0;i<MAX_WINDOWS;i++) this._segs.push(this._blankSeg(i)); this._render(); });
          }
          try { await this._callService("goodwe_tou", "set_cheapest_hours", {apply:false, overrides:{scope:"all"}}); this._recalcNeeded = false; }
          catch(e) { this._showError(e); }
          finally { recalcBtn.disabled = false; recalcBtn.textContent = "Recalc"; this._renderApplyButtons(); }
        });
      }
    }
    const blocked = this._writeBlocked();
    const indicator = root && root.querySelector("#rw_indicator");
    if (indicator) {
      const wantClass = `rw-indicator ${blocked ? "ro" : "rw"}`;
      const wantTitle = blocked ? this._t("writeBlocked") : this._t("writeAllowed");
      const wantIcon = blocked ? "mdi:lock" : "mdi:lock-open-variant";
      if (indicator.className !== wantClass || indicator.title !== wantTitle || indicator.dataset.icon !== wantIcon) {
        indicator.className = wantClass;
        indicator.title = wantTitle;
        indicator.setAttribute("aria-label", wantTitle);
        indicator.dataset.icon = wantIcon;
        indicator.innerHTML = `<ha-icon icon="${wantIcon}"></ha-icon>`;
      }
    }
    const opt = root && root.querySelector("#apply_opt");
    if (!opt) return;
    const manual = root && root.querySelector("#apply");
    if (manual) {
      manual.textContent = blocked ? "write is blocked" : this._t("apply");
      manual.disabled = blocked;
    }
    const remove = root && root.querySelector("#remove_schedule");
    if (remove) remove.disabled = blocked;
    const planState = this._state(this._entity("sensor", "plan"));
    const planAvail = planState && planState.state && !["unknown","unavailable"].includes(planState.state);
    const manualMode = (planState && planState.attributes && planState.attributes.planner_manual_mode) || (planAvail ? "auto" : "unknown");
    const isManual = manualMode !== "auto";
    const forceEco = root && root.querySelector("#force_eco");
    if (forceEco) {
      forceEco.style.display = isManual ? "" : "none";
      forceEco.textContent = "ECO";
      forceEco.title = "Force ECO mode (battery compensates grid)";
      forceEco.disabled = blocked;
    }
    const differs = !!this._differs;
    const step = this._applyStep || 0;
    opt.style.display = "";
    if (blocked) {
      opt.textContent = "write is blocked";
      opt.disabled = true;
    } else if (step === 1) {
      opt.textContent = this._t("applyOpt") || "Apply scheme";
      opt.disabled = !!this._applying;
    } else if (step === 2) {
      opt.textContent = this._t("restoreScheme") || "Restore scheme";
      opt.disabled = !!this._applying;
    } else {
      opt.textContent = this._t("showScheme") || "Show scheme";
      opt.disabled = !!this._applying || !this._optimized;
    }
    opt.classList.toggle("primary", !blocked && !this._applying && step === 0 && !!this._optimized);
    opt.disabled = blocked;
    if (manual) manual.classList.toggle("primary", isManual && !blocked && !this._applying);
    const info = root && root.querySelector("#programmedInfo");
    if (info) {
      const show = !differs && !blocked;
      info.classList.toggle("show", show);
      info.innerHTML = show
        ? `<span class="info">i</span><span>${escapeHtml(this._t("programmedInfo"))}</span>`
        : "";
    }
  }

  _renderSoc() {
    const state = this._state(this._socEntity);
    const value = state ? Number(state.state) : NaN;
    const current = Number.isFinite(value) ? Math.min(100, Math.max(0, value)) : null;
    const expected = this._expectedEndSoc || {};
    this._paintSoc(this._plans.today.socEl, current);
    this._paintSoc(this._plans.tomorrow.socEl, expected.today ?? null);
    this._renderBattTemp();
    this._renderProtection();
  }

  _renderProtection() {
    const planState = this._state(this._entity("sensor", "plan"));
    const a = (planState && planState.attributes) || {};
    const text = JSON.stringify([a.summary, a.notes, a.reasons]).toLowerCase();
    const active = text.includes("critical_cell") || text.includes("laagste celspanning") || text.includes("critical cell");
    for (const key of ["today", "tomorrow"]) {
      const el = this._root && this._root.querySelector(`#protect-${key}`);
      if (!el) continue;
      const show = active && key === "today";
      el.style.display = show ? "inline-flex" : "none";
      el.style.marginLeft = "6px";
      el.style.padding = "2px 6px";
      el.style.borderRadius = "8px";
      el.style.fontSize = ".68rem";
      el.style.fontWeight = "700";
      el.style.color = "#fff";
      el.style.background = "#d32f2f";
      el.textContent = show ? "⚠ Battery protection" : "";
      el.title = show ? "Critical/low cell voltage protection active: forced charging" : "";
    }
  }

  _renderBattTemp() {
    const num = (id) => {
      const st = this._state(id);
      const v = st ? Number(st.state) : NaN;
      return Number.isFinite(v) ? v : null;
    };
    const minT = num("sensor.battery_min_cell_temperature");
    const maxT = num("sensor.battery_max_cell_temperature");
    const minV = num("sensor.battery_min_cell_voltage");
    const maxV = num("sensor.battery_max_cell_voltage");
    for (const key of ["today", "tomorrow"]) {
      const el = this._root && this._root.querySelector(`#btemp-${key}`);
      if (!el) continue;
      const vals = el.querySelector(".tvals");
      const icon = el.querySelector(".ticon");
      el.classList.toggle("hot", maxT != null && maxT >= 35);
      el.classList.toggle("cold", !(maxT != null && maxT >= 35) && minT != null && minT <= 13);
      if (vals) {
        const tText = (minT == null && maxT == null) ? "—" : `${minT == null ? "—" : minT.toFixed(1)}°/${maxT == null ? "—" : maxT.toFixed(1)}°C`;
        vals.textContent = tText;
      }
      const tip = [
        `Min cell temp: ${minT == null ? "—" : minT.toFixed(1) + "°C"}`,
        `Max cell temp: ${maxT == null ? "—" : maxT.toFixed(1) + "°C"}`,
        `Min cell voltage: ${minV == null ? "—" : minV.toFixed(3) + "V"}`,
        `Max cell voltage: ${maxV == null ? "—" : maxV.toFixed(3) + "V"}`,
      ].join("\n");
      el.title = tip;
      if (icon) icon.setAttribute("icon", "mdi:thermometer");
    }
  }

  _paintSoc(root, raw) {
    if (!root) return;
    const soc = Number.isFinite(raw) ? Math.min(100, Math.max(0, raw)) : null;
    const planState = this._state(this._entity("sensor", "plan"));
    const a = (planState && planState.attributes) || {};
    let cap = Number(a.capacity_kwh);
    if (!Number.isFinite(cap) || cap <= 0) {
      const count = Number((this._state("number.goodwe_time_of_use_battery_count") || {}).state);
      const each = Number((this._state("number.goodwe_time_of_use_battery_capacity_kwh") || {}).state);
      if (Number.isFinite(count) && Number.isFinite(each) && count > 0 && each > 0) cap = count * each;
    }
    let minSoc = Number(a.min_soc);
    if (!Number.isFinite(minSoc)) minSoc = 20;
    const usableKwh = (soc !== null && Number.isFinite(cap) && cap > 0)
      ? Math.max(0, (soc - minSoc) / 100 * cap)
      : null;
    const pctText = soc === null ? "—" : `${Math.round(soc)}%`;
    const label = root.id === "soc-tomorrow" ? (this._t("socAtMidnight") || "SOC at midnight") : (this._t("socNow") || "SOC now");
    root.querySelector(".pct").textContent =
      usableKwh === null ? `${this._t("estSoc") || "est. SOC"} = ${pctText}` : `${this._t("estSoc") || "est. SOC"} = ${pctText}, ${usableKwh.toFixed(1)} kWh ${this._t("wiggleRoom") || "wiggle room left"}`;
    root.querySelector(".tail").style.width = soc === null ? "100%" : `${100 - soc}%`;
    root.querySelector(".mark").style.left = soc === null ? "-2px" : `calc(${soc}% - 1px)`;
    root.querySelector("ha-icon").setAttribute(
      "icon",
      soc === null
        ? "mdi:battery-off-outline"
        : `mdi:battery${soc >= 90 ? "" : soc >= 70 ? "-90" : soc >= 50 ? "-70" : soc >= 30 ? "-50" : soc >= 10 ? "-30" : "-10"}`
    );
  }

  _renderPlanHead() {
    for (const key of ["today", "tomorrow"]) {
      this._withPlan(key, () => {
    const el = this._plans[this._plan].headEl;
    if (!el) return;
    const tomorrow = this._plan === "tomorrow";
    const dayStart = this._dayStart();
    const summary = this._dayCostSummary(dayStart);
    const x = summary.used;
    const y = summary.expected;
    const z = summary.cost;
    const fmt = (v) => `€${v.toFixed(2)}`;
    const dayName = this._dayFull(this._day);
    const prefix = this._plan === "today" ? `${this._t("todayColumn")} ${dayName}` : `${this._t("tomorrowColumn")} ${dayName}`;
    if (!summary.hasPrices) {
      el.textContent = `${prefix} ${this._t('electricityCosts') || 'Electricity costs'}: ${this._t('waitingPrices') || 'Waiting for prices'}`;
      el.title = this._t("waitingForPriceData") || "Waiting for price data.";
      return;
    }
    const pr = this._pricing();
    const fixed = (Number(pr.networkMonthly) || 0) + (Number(pr.supplierMonthly) || 0);
    const fixedNote = fixed > 0 ? ` (excl. fixed €${fixed.toFixed(2)}/mo)` : "";
    const baseText = `${prefix} ${this._t('electricityCosts') || 'Electricity costs'}: ${fmt(x)} + ${fmt(y)} (${this._t('expected') || 'Expected'}) = ${fmt(z)}${fixedNote}`;
    el.innerHTML = escapeHtml(baseText);
    const salder = pr.salderingActive ? `active (until ${pr.switchoverDate || pr.salderingEnd})` : `ended (${pr.switchoverDate || pr.salderingEnd})`;
    const ny = pr.nextYear || {};
    el.title =
      `Used: import cost − export revenue = ${fmt(x)}\n` +
      `Expected: forecast import cost − forecast export revenue, including battery charge/discharge and self-consumption = ${fmt(y)}\n` +
      `Total: ${fmt(x)} + ${fmt(y)} = ${fmt(z)}\n` +
      `Today past: actual P1 import/export per slot × slot price. Future: house profile/PV/activity plan with battery SOC simulation between min and target SOC, valued at import/export slot prices.\n` +
      `This year: import fee €${pr.importFee.toFixed(4)}/kWh, sell fee €${pr.sellFee.toFixed(4)}/kWh, export adj €${pr.exportFee.toFixed(4)}/kWh, tax €${Number(pr.taxThisYear||0).toFixed(4)}/kWh, fixed €${(Number(pr.networkMonthly||0)+Number(pr.supplierMonthly||0)).toFixed(2)}/mo.\n` +
      `Next year (from ${pr.switchoverDate}): import fee €${Number(ny.importFee||0).toFixed(4)}/kWh, sell fee €${Number(ny.sellFee||0).toFixed(4)}/kWh, export adj €${Number(ny.exportFee||0).toFixed(4)}/kWh, tax €${Number(ny.tax||0).toFixed(4)}/kWh, fixed €${(Number(ny.networkMonthly||0)+Number(ny.supplierMonthly||0)).toFixed(2)}/mo.\n` +
      `Post-saldering export adj €${pr.postAdj.toFixed(4)}/kWh, saldering ${salder}.` +

      (pr.netExporter ? `\nNet exporter 2026 rule active: no energy tax+BTW refund on export surplus (tax ${Number(pr.taxThisYear||0).toFixed(4)} × ${(1+Number(pr.vatPercent||21)/100).toFixed(2)}).` : "");
      });
    }
  }

  _renderHint() {
    const label = `${this._dayFull(this._day)}${
      this._isToday() ? this._t("todaySuffix") : ""
    }`;
    this._hintEl.className = "hint";
    const optimum =
      this._plan === "tomorrow"
        ? (this._optimized && this._optimized.tomorrow) || null
        : this._optimized;
    const eco =
      optimum && !(optimum.windows || []).length
        ? ` \u00b7 ${this._t("ecoMode24h") || "24 hour self consumption mode"}`
        : "";
    this._hintEl.textContent = `${label} \u00b7 ${this._t("hint")}${eco}`;
  }

  _renderDayCost() {
    const el = this._daycostEl;
    if (!el) return;
    const dayStart = this._dayStart();
    const next = addDays(dayStart, 1);
    const slots = (this._priceSlots || []).filter((s) => s.t >= dayStart && s.t < next);
    const profileId = this._config.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`;
    const prof = this._state(profileId);
    const load = (prof && prof.attributes && prof.attributes.load) || [];
    if (!slots.length || !load.length) { el.textContent = ""; return; }
    let cost = 0;
    for (const s of slots) {
      const idx = Math.floor((s.t.getHours() * 60 + s.t.getMinutes()) / 15);
      const kw = Number(load[idx] || 0);
      cost += s.price * kw * 0.25;
    }
    const label = this._plan === "tomorrow" ? (this._t("predictedCost") || "Predicted cost") : (this._t("estimatedCost") || "Estimated cost");
    el.textContent = `${label}: €${cost.toFixed(2)}`;
  }

  _renderAxis() {
    const host = this._rulerEl;
    host.innerHTML = "";
    const isToday = this._isToday();
    const nowMin = this._nowMinutes();
    const nowPct = Math.max(0, Math.min(100, (nowMin / DAY_MINUTES) * 100));
    if (isToday) {
      const elapsed = document.createElement("div");
      elapsed.className = "now-elapsed";
      elapsed.style.position = "absolute";
      elapsed.style.left = "0";
      elapsed.style.width = `${nowPct}%`;
      elapsed.style.bottom = "0";
      elapsed.style.height = "2px";
      elapsed.style.background = "var(--primary-color)";
      elapsed.style.borderRadius = "1px";
      host.appendChild(elapsed);
      const tri = document.createElement("div");
      tri.className = "now-tri";
      tri.style.position = "absolute";
      tri.style.left = `${nowPct}%`;
      tri.style.bottom = "2px";
      tri.style.width = "0";
      tri.style.height = "0";
      tri.style.transform = "translateX(-50%)";
      tri.style.borderLeft = "5px solid transparent";
      tri.style.borderRight = "5px solid transparent";
      tri.style.borderTop = "6px solid var(--primary-color)";
      host.appendChild(tri);
      const nowLabel = document.createElement("div");
      nowLabel.className = "tlabel now-label";
      nowLabel.style.left = `${nowPct}%`;
      nowLabel.style.color = "var(--primary-color)";
      nowLabel.style.fontWeight = "700";
      nowLabel.textContent = `${pad(Math.floor(nowMin / 60))}:${pad(nowMin % 60)}`;
      host.appendChild(nowLabel);
    }
    for (let h = 0; h <= 24; h++) {
      const left = (h / 24) * 100;
      const tick = document.createElement("div");
      tick.className = `tick${h % 6 === 0 ? " major" : ""}`;
      tick.style.left = `${left}%`;
      host.appendChild(tick);
      if (h < 24 && h % 2 === 0) {
        if (isToday && Math.abs(left - nowPct) < 5) continue;
        const label = document.createElement("div");
        label.className = "tlabel";
        label.style.left = `${left}%`;
        label.textContent = pad(h);
        host.appendChild(label);
      }
    }
  }

  _renderSocOverlay(plot, dayStart, next) {
    const now = this._now || new Date();
    const actual = (this._actualSocPoints || []).filter((p) => p.t >= dayStart && p.t < next);
    const forecast = (this._forecastSocPoints || []).filter((p) => p.t >= dayStart && p.t < next);
    if (!actual.length && !forecast.length) return;
    const toX = (t) => {
      const m = t.getHours() * 60 + t.getMinutes() + t.getSeconds() / 60;
      return (m / DAY_MINUTES) * 100;
    };
    const toY = (soc) => 100 - (Math.max(0, Math.min(100, soc)) / 100) * 100;
    const makePath = (pts) => pts.map((p, i) => `${i ? "L" : "M"}${toX(p.t).toFixed(2)} ${toY(p.soc).toFixed(2)}`).join(" ");

    const planState = this._state(this._entity("sensor", "plan"));
    const a = (planState && planState.attributes) || {};
    const dangerSoc = Number(a.min_soc);
    const danger = Number.isFinite(dangerSoc) ? dangerSoc : 20;
    const dodState = this._state("number.goodwe_depth_of_discharge_on_grid");
    const dod = dodState ? Number(dodState.state) : NaN;
    const bmsReserve = (Number.isFinite(dod) && dod > 0 && dod <= 100) ? (100 - dod) : 20;
    const socAdjust = Math.max(0, danger - bmsReserve);

    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "100%");
    svg.setAttribute("height", "100%");
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.style.cssText = "position:absolute;inset:0;pointer-events:none;overflow:visible";

    const addHLine = (yVal, color, dash, label) => {
      const y = toY(yVal).toFixed(2);
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", "0"); line.setAttribute("x2", "100");
      line.setAttribute("y1", y); line.setAttribute("y2", y);
      line.setAttribute("stroke", color);
      line.setAttribute("stroke-width", "1");
      if (dash) line.setAttribute("stroke-dasharray", dash);
      line.setAttribute("vector-effect", "non-scaling-stroke");
      svg.appendChild(line);
      const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
      text.setAttribute("x", "1"); text.setAttribute("y", String(Math.max(3, Number(y) - 1)));
      text.setAttribute("font-size", "3"); text.setAttribute("fill", color);
      text.textContent = label;
      svg.appendChild(text);
    };
    addHLine(bmsReserve, "#ff9800", "3 2", `BMS ${bmsReserve}%`);
    addHLine(danger, "#f44336", "2 2", `Safety ${danger}%`);

    // Actual SOC (solid)
    const actualPts = actual.filter((p) => p.t <= now);
    if (actualPts.length > 1) {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", makePath(actualPts));
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", "#4fc3f7");
      path.setAttribute("stroke-width", "2");
      path.setAttribute("vector-effect", "non-scaling-stroke");
      svg.appendChild(path);
    }
    // Adjusted SOC (actual minus danger-zone delta), solid thinner
    if (socAdjust > 0 && actualPts.length > 1) {
      const adj = actualPts.map((p) => ({...p, soc: Math.max(0, p.soc - socAdjust)}));
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", makePath(adj));
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", "#90caf9");
      path.setAttribute("stroke-width", "1.5");
      path.setAttribute("vector-effect", "non-scaling-stroke");
      svg.appendChild(path);
    }
    // Predicted SOC band (uncertainty)
    const lowAll = (this._forecastSocLow || []).filter((p) => p.t >= dayStart && p.t < next);
    const highAll = (this._forecastSocHigh || []).filter((p) => p.t >= dayStart && p.t < next);
    const predLow = lowAll.filter((p) => p.t >= now);
    const predHigh = highAll.filter((p) => p.t >= now);
    if (predLow.length > 1 && predHigh.length > 1) {
      const hi = predHigh;
      const lo = [...predLow].reverse();
      const d = hi.map((p,i)=>`${i?'L':'M'}${toX(p.t).toFixed(2)} ${toY(p.soc).toFixed(2)}`).join(' ')
        + ' ' + lo.map((p)=>`L${toX(p.t).toFixed(2)} ${toY(p.soc).toFixed(2)}`).join(' ') + ' Z';
      const area = document.createElementNS("http://www.w3.org/2000/svg", "path");
      area.setAttribute("d", d);
      area.setAttribute("fill", "#4fc3f7");
      area.setAttribute("opacity", "0.15");
      area.setAttribute("stroke", "none");
      svg.appendChild(area);
    }
    // Predicted SOC (dashed), continue from now
    const predPts = forecast.filter((p) => p.t >= now);
    if (predPts.length) {
      const bridge = [];
      if (actualPts.length) bridge.push(actualPts[actualPts.length - 1]);
      bridge.push(...predPts);
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", makePath(bridge));
      path.setAttribute("fill", "none");
      path.setAttribute("stroke", "#4fc3f7");
      path.setAttribute("stroke-width", "2");
      path.setAttribute("stroke-dasharray", "5 4");
      path.setAttribute("opacity", "0.85");
      path.setAttribute("vector-effect", "non-scaling-stroke");
      svg.appendChild(path);
    }
    // Label
    const lbl = document.createElementNS("http://www.w3.org/2000/svg", "text");
    lbl.setAttribute("x", "1");
    lbl.setAttribute("y", "4");
    lbl.setAttribute("font-size", "3");
    lbl.setAttribute("fill", "#4fc3f7");
    lbl.textContent = "SOC %";
    svg.appendChild(lbl);

    plot.appendChild(svg);
  }

  _renderPrices() {
    // Replaced by embedded goodwe-tou-energy-cost-card (today/tomorrow).
    return;
    const host = this._pricesEl;
    const plot = this._plotEl;
    const axis = this._axisEl;
    const socAxis = this._socAxisEl;
    const dayStart = this._dayStart();
    const next = addDays(dayStart, 1);
    let visible = (this._priceSlots || []).filter(
      (slot) => slot.t >= dayStart && slot.t < next
    );
    let estimatedTomorrowPrices = false;
    const now = this._now || new Date();
    const todayStart = startOfDay(now);
    const tomorrowStart = addDays(todayStart, 1);
    const isTomorrow = dayStart.toDateString() === tomorrowStart.toDateString();
    if (isTomorrow && Array.isArray(this._manualTomorrowPriceSlots) && this._manualTomorrowPriceSlots.length) {
      visible = this._manualTomorrowPriceSlots.map((s) => {
        const t = new Date(dayStart); t.setHours(s.t.getHours(), s.t.getMinutes(), 0, 0);
        return { ...s, t };
      });
      estimatedTomorrowPrices = true;
    } else if (!visible.length && isTomorrow) {
      // Tomorrow: no prices yet -> show graph using today's prices as estimate.
      const todaySlots = (this._priceSlots || []).filter((s) => s.t >= todayStart && s.t < tomorrowStart);
      if (todaySlots.length) {
        visible = todaySlots.map((s) => { const t = new Date(s.t); t.setDate(t.getDate() + 1); return { ...s, t }; });
        estimatedTomorrowPrices = true;
      }
    }
    if (!visible.length) {
      host.style.display = "none";
      if (this._cardEl) this._cardEl.classList.remove("with-axis");
      this._clearPriceHover();
      return;
    }
    host.style.display = "grid";
    if (this._cardEl) this._cardEl.classList.add("with-axis");
    plot.innerHTML = "";
    axis.innerHTML = "";
    if (socAxis) socAxis.innerHTML = "";
    const planState = Object.values(this._hass?.states || {}).find(
      (s) => s.entity_id?.startsWith("sensor.") && s.entity_id?.endsWith("_plan") && s.attributes?.planner_manual_mode !== undefined
    );
    const manualMode = String((planState && planState.attributes && planState.attributes.planner_manual_mode) || "auto");
    const isManualAdjustMode = manualMode === "permanent" || manualMode === "until_tomorrow";
    const grayTomorrow = isTomorrow && estimatedTomorrowPrices && !isManualAdjustMode;

    const refNote = [];
    const usedTodayPrices = estimatedTomorrowPrices && !(Array.isArray(this._manualTomorrowPriceSlots) && this._manualTomorrowPriceSlots.length);
    if (usedTodayPrices) refNote.push(this._t("tomorrowPricesEstimated"));
    else if (estimatedTomorrowPrices) refNote.push(this._t("predicted"));
    if (this._tomorrowPriceDate) refNote.push(`prijzen-ref: ${this._tomorrowPriceDate}`);
    if (this._tomorrowTempDate) refNote.push(`verbruik/temp-ref: ${this._tomorrowTempDate}`);
    if (this._tomorrowWeatherDate) refNote.push(`PV-ref: ${this._tomorrowWeatherDate}`);
    if (refNote.length) {
      const note = document.createElement("div");
      note.style.cssText = "position:absolute;top:4px;right:8px;max-width:min(520px,calc(100% - 16px));font-size:11px;line-height:1.35;color:var(--secondary-text-color);background:rgba(0,0,0,0.35);padding:4px 8px;border-radius:4px;z-index:5;pointer-events:none;";
      if (usedTodayPrices) { note.style.color = "var(--primary-text-color)"; note.style.background = "rgba(90,90,90,0.45)"; note.style.border = "1px solid rgba(160,160,160,0.35)"; }
      note.textContent = refNote.join(" | ");
      plot.appendChild(note);
    }

    const priceState = this._priceEntity ? this._state(this._priceEntity) : undefined;
    this._priceUnit =
      (priceState && priceState.attributes && priceState.attributes.unit_of_measurement) ||
      "";

    // Fixed scale over last 10 days (when available) so price changes are comparable.
    const t0 = startOfDay(this._now || new Date());
    const t2 = addDays(t0, 2);
    const tMin10 = addDays(t0, -9);
    const last10 = (this._priceSlots || []).filter((s) => s.t >= tMin10 && s.t < t2);
    const both = (this._priceSlots || []).filter((s) => s.t >= t0 && s.t < t2);
    const scaleSlots = last10.length ? last10 : (both.length ? both : visible);
    const prices = scaleSlots.map((slot) => slot.price);
    const low = Math.min(...prices);
    const high = Math.max(...prices);
    const step = 0.05;
    const axisLow = Math.min(0, Math.floor(low / step + 1e-9) * step);
    let axisHigh = Math.ceil(high / step - 1e-9) * step;
    if (axisHigh <= axisLow) axisHigh = axisLow + step;
    const range = axisHigh - axisLow;
    const yPct = (value) => ((value - axisLow) / range) * 100;

    for (
      let cents = Math.round(axisLow * 100);
      cents <= Math.round(axisHigh * 100);
      cents += 5
    ) {
      const bottom = yPct(cents / 100);
      const label = document.createElement("div");
      label.className = "ylab";
      label.style.bottom = `${bottom}%`;
      label.textContent = `${cents}\u00a2`;
      axis.appendChild(label);

      const grid = document.createElement("div");
      grid.className = `grid${cents === 0 ? " zero" : ""}`;
      grid.style.bottom = `${bottom}%`;
      plot.appendChild(grid);
    }

    if (socAxis) {
      for (const pct of [0, 25, 50, 75, 100]) {
        const lab = document.createElement("div");
        lab.className = "ylab";
        lab.style.bottom = `${pct}%`;
        lab.textContent = `${pct}%`;
        socAxis.appendChild(lab);
      }
    }

    // PV yield area (kWh per 15 min) for the displayed day/reference.
    const dayIso = `${dayStart.getFullYear()}-${String(dayStart.getMonth()+1).padStart(2,'0')}-${String(dayStart.getDate()).padStart(2,'0')}`;
    const pvRefIso = isTomorrow ? (this._tomorrowWeatherDate || null) : null; // today: show predicted forecast
    if (pvRefIso) {
      const pvVals = (this._pvDayCache || {})[pvRefIso];
      if (pvVals && pvVals.length === 96) {
        const pvMax = Math.max(0.01, ...pvVals);
        const W = 1000, H = 100;
        const xForMin = (m) => (m / DAY_MINUTES) * W;
        let d = `M 0 ${H}`;
        let area = `M 0 ${H}`;
        for (let i=0;i<96;i++) {
          const m0 = i*15, m1 = m0+15;
          const y = H - (Math.max(0, pvVals[i]) / pvMax) * 90;
          const x0 = xForMin(m0), x1 = xForMin(m1);
          area += ` L ${x0.toFixed(2)} ${y.toFixed(2)} L ${x1.toFixed(2)} ${y.toFixed(2)}`;
          d += ` L ${x0.toFixed(2)} ${y.toFixed(2)} L ${x1.toFixed(2)} ${y.toFixed(2)}`;
        }
        area += ` L ${W} ${H} Z`;
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
        svg.setAttribute('preserveAspectRatio', 'none');
        svg.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:1;';
        const path = document.createElementNS('http://www.w3.org/2000/svg','path');
        path.setAttribute('d', area);
        path.setAttribute('fill', 'rgba(255, 193, 7, 0.22)');
        path.setAttribute('stroke', 'rgba(255, 193, 7, 0.85)');
        path.setAttribute('stroke-width', '1');
        svg.appendChild(path);
        plot.appendChild(svg);
        const lbl = document.createElement('div');
        lbl.style.cssText = 'position:absolute;top:4px;left:8px;font-size:10px;color:#f5c84c;background:rgba(0,0,0,0.25);padding:2px 6px;border-radius:4px;z-index:5;pointer-events:none;';
        lbl.textContent = `PV ${pvRefIso.slice(8,10)}.${pvRefIso.slice(5,7)} (max ${pvMax.toFixed(2)} kWh/15m)`;
        plot.appendChild(lbl);
      } else if (!this._pvDayCache || !this._pvDayCache['loading_'+pvRefIso]) {
        void this._loadPvDay(pvRefIso);
      }
    } else {
      const forecast = this._pvForecastSlots(dayStart, isTomorrow ? 'tomorrow' : 'today');
      const isEstimate = isTomorrow ? this._tomorrowPvForecastIsEstimate : this._todayPvForecastIsEstimate;
      if (forecast && forecast.length === 96) {
        const pvMax = Math.max(0.01, ...forecast);
        const W = 1000, H = 100;
        const xForMin = (m) => (m / DAY_MINUTES) * W;
        let area = `M 0 ${H}`;
        for (let i=0;i<96;i++) {
          const m0 = i*15, m1 = m0+15;
          const y = H - (Math.max(0, forecast[i]) / pvMax) * 90;
          const x0 = xForMin(m0), x1 = xForMin(m1);
          area += ` L ${x0.toFixed(2)} ${y.toFixed(2)} L ${x1.toFixed(2)} ${y.toFixed(2)}`;
        }
        area += ` L ${W} ${H} Z`;
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
        svg.setAttribute('preserveAspectRatio', 'none');
        svg.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:1;';
        const path = document.createElementNS('http://www.w3.org/2000/svg','path');
        path.setAttribute('d', area);
        path.setAttribute('fill', 'rgba(255, 193, 7, 0.18)');
        path.setAttribute('stroke', 'rgba(255, 193, 7, 0.75)');
        path.setAttribute('stroke-width', '1');
        svg.appendChild(path);
        plot.appendChild(svg);
        const lbl = document.createElement('div');
        lbl.style.cssText = 'position:absolute;top:4px;left:8px;font-size:10px;color:#f5c84c;background:rgba(0,0,0,0.25);padding:2px 6px;border-radius:4px;z-index:5;pointer-events:none;';
        const pvTotalKwh = forecast.reduce((a,v)=>a+Math.max(0,Number(v)||0),0);
        const pvTotalValue = forecast.reduce((a,v,i)=>{ const sl=visible.find(s=>{const m=s.t.getHours()*60+s.t.getMinutes(); return Math.floor(m/15)===i;}); return a + (Math.max(0,Number(v)||0) * Number(sl?.price ?? 0)); },0);
        lbl.textContent = `${this._t('pvForecast') || 'PV forecast'}${isEstimate ? ` (${this._t('estimated') || 'estimate'})` : ''} ${pvTotalKwh.toFixed(1)} kWh ≈ €${pvTotalValue.toFixed(2)}`;
        plot.appendChild(lbl);
      }
    }

    const _planState = Object.values(this._hass?.states || {}).find(
      (s) => s.entity_id?.startsWith("sensor.") && s.entity_id?.endsWith("_plan") && s.attributes?.fixed_price !== undefined
    );
    const fixedPriceRaw = Number(_planState?.attributes?.fixed_price);
    const colorThreshold = (Number.isFinite(fixedPriceRaw) && fixedPriceRaw > 0 ? fixedPriceRaw : 0.50); // EUR/kWh: below = blue/orange, above = orange/red
    // Load profile (kW per 15 min) for cost-per-kWh visualization
    const _prof = this._state(this._config.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`);
    const _loadArr = (Array.isArray(_prof?.attributes?.load) && _prof.attributes.load.length === 96) ? _prof.attributes.load.map(v=>Number(v)||0) : null;
    const _pvArr = (() => {
      if (pvRefIso && this._pvDayCache && Array.isArray(this._pvDayCache[pvRefIso]) && this._pvDayCache[pvRefIso].length===96) return this._pvDayCache[pvRefIso].map(v=>Number(v)||0);
      const fc = this._pvForecastSlots(dayStart, isTomorrow ? 'tomorrow' : 'today');
      return (fc && fc.length===96) ? fc.map(v=>Number(v)||0) : null;
    })();
    for (const slot of visible) {
      const minutes = slot.t.getHours() * 60 + slot.t.getMinutes();
      const qi = Math.floor(minutes / 15);
      const loadKwh = _loadArr ? Math.max(0, _loadArr[qi] || 0) : null; // kWh per 15-min slot
      const pvKwh = _pvArr ? Math.max(0, _pvArr[qi] || 0) : null;
      const pvUsed = (loadKwh != null && pvKwh != null) ? Math.min(loadKwh, pvKwh) : 0;
      const pvShare = (loadKwh && loadKwh > 0.0001) ? Math.min(1, pvUsed / loadKwh) : 0;
      const gridKwh = (loadKwh != null) ? Math.max(0, loadKwh - pvUsed) : null;
      const bar = document.createElement("div");
      bar.className = "pbar";
      bar.style.left = `${(minutes / DAY_MINUTES) * 100}%`;
      bar.style.width = `${Math.max(0.2, (this._slot / DAY_MINUTES) * 100)}%`;
      const h = Math.max(1, yPct(slot.price));
      bar.style.height = `${h}%`;
      let baseColor;
      if (grayTomorrow) {
        const t = Math.min(1, Math.max(0, (slot.price - axisLow) / Math.max(range, 0.01)));
        baseColor = `hsl(0, 0%, ${58 - t * 22}%)`; bar.style.opacity = "0.85";
      } else if (slot.price < colorThreshold) {
        const t = Math.min(1, Math.max(0, (colorThreshold - slot.price) / Math.max(range, colorThreshold * 0.5, 0.01)));
        baseColor = `hsl(${205 + t * 25}, ${60 + t * 25}%, ${62 - t * 28}%)`;
      } else {
        const t = Math.min(1, Math.max(0, (slot.price - colorThreshold) / Math.max(range, colorThreshold * 0.5, 0.01)));
        baseColor = `hsl(${8 - t * 8}, ${70 + t * 20}%, ${58 - t * 20}%)`;
      }
      bar.style.background = baseColor;
      if (pvShare > 0.001) {
        const solar = document.createElement('div');
        solar.style.cssText = `position:absolute;left:0;right:0;top:0;height:${(pvShare*100).toFixed(1)}%;background:rgba(255,214,0,0.85);border-radius:2px 2px 0 0;`;
        bar.style.position = 'absolute';
        bar.appendChild(solar);
      }
      const cost = (loadKwh != null) ? (loadKwh * slot.price) : null;
      const solarSaved = (loadKwh != null) ? (pvUsed * slot.price) : null;
      const gridCost = (loadKwh != null) ? (gridKwh * slot.price) : null;
      bar.title = `${hm(slot.t)} · ${slot.price.toFixed(3)}`
        + (loadKwh != null ? ` | load ${loadKwh.toFixed(2)} kWh (€${cost.toFixed(2)})` : '')
        + (pvShare > 0 ? ` | sun ${pvUsed.toFixed(2)} kWh saved €${solarSaved.toFixed(2)} | grid ${gridKwh.toFixed(2)} kWh €${gridCost.toFixed(2)}` : '')
        + `${grayTomorrow ? ` (${this._t('estimated') || 'estimate'})` : ""}`;
      plot.appendChild(bar);
    }

    // SOC overlay: actual (past) + predicted (future) as a line on 0-100%.
    this._renderSocOverlay(plot, dayStart, next);

    // Crosshair + dot for the hover readout, drawn on top of the bars.
    this._crossEl = document.createElement("div");
    this._crossEl.className = "crosshair";
    plot.appendChild(this._crossEl);
    this._dotEl = document.createElement("div");
    this._dotEl.className = "hoverdot";
    plot.appendChild(this._dotEl);

    this._priceGeom = { visible, axisLow, axisHigh, range };
    if (this._priceHoverPos) this._updatePriceHover();
    else this._hidePriceHover();
  }

  _tomorrowPvForecastSlots(dayStart) { return this._pvForecastSlots(dayStart, 'tomorrow'); }

  _pvForecastSlots(dayStart, kind='tomorrow') {
    const states = (this._hass && this._hass.states) || {};
    const dayIso = `${dayStart.getFullYear()}-${String(dayStart.getMonth()+1).padStart(2,'0')}-${String(dayStart.getDate()).padStart(2,'0')}`;
    const out = Array(96).fill(0);
    let used = false;
    const addKwhAt = (dtStr, kwh) => {
      const t = new Date(dtStr);
      if (Number.isNaN(t.getTime())) return;
      const localIso = `${t.getFullYear()}-${String(t.getMonth()+1).padStart(2,'0')}-${String(t.getDate()).padStart(2,'0')}`;
      if (localIso !== dayIso) return;
      const idx = Math.min(95, Math.floor((t.getHours()*60 + t.getMinutes())/15));
      out[idx] += Math.max(0, Number(kwh) || 0);
      used = true;
    };
    for (const st of Object.values(states)) {
      const attrs = st && st.attributes || {};
      const hourly = attrs.detailedHourly || attrs.detailed_hourly || attrs.forecast || attrs.forecasts;
      if (!Array.isArray(hourly)) continue;
      for (const item of hourly) {
        if (!item || typeof item !== 'object') continue;
        const t = item.period_start || item.start || item.time || item.datetime;
        const v = item.pv_estimate ?? item.pv_estimation ?? item.estimate ?? item.energy_production ?? item.wh;
        if (t == null || v == null) continue;
        let kwh = Number(v);
        if (!Number.isFinite(kwh)) continue;
        if (String(item.wh) !== 'undefined' && item.pv_estimate == null && item.pv_estimation == null) kwh = kwh / 1000; // Wh -> kWh
        for (let q=0;q<4;q++) addKwhAt(new Date(new Date(t).getTime() + q*15*60000).toISOString(), kwh/4);
      }
      if (used) break;
    }
    if (!used) {
      // Fallback: distribute total into a simple solar bell curve.
      const totalEntity = kind === 'today' ? 'sensor.energy_production_today' : 'sensor.energy_production_tomorrow';
      const total = Number((states[totalEntity] || {}).state);
      if (Number.isFinite(total) && total > 0) {
        const weights = Array(96).fill(0);
        let sum = 0;
        for (let i=0;i<96;i++) {
          const hour = i/4;
          // rough daylight bell around 12:00
          const w = Math.max(0, Math.cos(((hour - 12) / 5) * Math.PI / 2));
          const ww = w*w;
          weights[i]=ww; sum+=ww;
        }
        if (sum > 0) for (let i=0;i<96;i++) out[i] = total * weights[i] / sum;
        used = out.some(v=>v>0);
        this._pvForecastIsEstimate = used;
      }
    } else {
      this._pvForecastIsEstimate = false;
    }
    if (kind === 'tomorrow') {
      this._tomorrowPvForecastIsEstimate = !!this._pvForecastIsEstimate;
      this._tomorrowPvForecast = used ? out : null;
      return this._tomorrowPvForecast;
    }
    this._todayPvForecastIsEstimate = !!this._pvForecastIsEstimate;
    this._todayPvForecast = used ? out : null;
    return this._todayPvForecast;
  }

  async _loadPvDay(isoDate) {
    if (!isoDate || !this._hass) return null;
    this._pvDayCache = this._pvDayCache || {};
    if (this._pvDayCache[isoDate] !== undefined) return this._pvDayCache[isoDate];
    if (this._pvDayCache['loading_'+isoDate]) return null;
    this._pvDayCache['loading_'+isoDate] = true;
    try {
      const entities = this._pvPowerEntities();
      const start = new Date(isoDate + 'T00:00:00');
      const end = new Date(isoDate + 'T23:59:59');
      const total = Array(96).fill(0);
      let used = false;
      for (const entity of entities) {
        const buckets = Array(96).fill(0);
        const counts = Array(96).fill(0);
        let entUsed = false;
        const st = this._state ? this._state(entity) : null;
        const unit = String((st && st.attributes && st.attributes.unit_of_measurement) || '').toLowerCase();
        const isEnergy = unit === 'kwh' || unit === 'wh' || unit === 'mwh';
        const isW = unit === 'w';
        const isKw = unit === 'kw';
        const toKw = (v) => {
          const n = Math.abs(Number(v));
          if (!Number.isFinite(n)) return 0;
          if (isW) return n / 1000;
          if (isKw) return n;
          return n > 100 ? n / 1000 : n; // heuristic fallback
        };
        if (isEnergy) {
          try {
            const stat = await this._hass.callWS({ type: 'recorder/statistics_during_period', start_time: start.toISOString(), end_time: end.toISOString(), statistic_ids: [entity], period: 'hour', types: ['change'] });
            const rows = (stat && stat[entity]) || [];
            for (const r of rows) {
              const ts = typeof r.start === 'number' ? (r.start > 1e12 ? r.start : r.start * 1000) : r.start;
              const t = new Date(ts);
              if (Number.isNaN(t.getTime())) continue;
              const hour = t.getHours();
              let kwh = Number(r.change);
              if (!Number.isFinite(kwh)) continue;
              if (unit === 'wh') kwh = kwh / 1000;
              if (unit === 'mwh') kwh = kwh * 1000;
              for (let q=0;q<4;q++){ const idx=hour*4+q; if (idx<96){ buckets[idx]+=Math.max(0,kwh)/4; counts[idx]+=1; entUsed=true; } }
            }
          } catch (_e) {}
          if (entUsed) { used = true; for (let i=0;i<96;i++) total[i] += buckets[i]; }
          continue;
        }
        try {
          const url = `history/period/${start.toISOString()}?filter_entity_id=${encodeURIComponent(entity)}&end_time=${encodeURIComponent(end.toISOString())}&minimal_response=1&no_attributes=1`;
          const res = await this._hass.callApi('GET', url);
          const rows = Array.isArray(res) && Array.isArray(res[0]) ? res[0] : [];
          for (const r of rows) {
            const t = new Date(r.last_changed || r.last_updated || 0);
            const v = Number(r.state);
            if (Number.isNaN(t.getTime()) || !Number.isFinite(v)) continue;
            const idx = Math.min(95, Math.floor((t.getHours() * 60 + t.getMinutes()) / 15));
            buckets[idx] += toKw(v); counts[idx] += 1; entUsed = true;
          }
        } catch (_e) {}
        if (!entUsed) {
          try {
            const stat = await this._hass.callWS({ type: 'recorder/statistics_during_period', start_time: start.toISOString(), end_time: end.toISOString(), statistic_ids: [entity], period: 'hour', types: ['mean'] });
            const rows = (stat && stat[entity]) || [];
            for (const r of rows) {
              const ts = typeof r.start === 'number' ? (r.start > 1e12 ? r.start : r.start * 1000) : r.start;
              const t = new Date(ts);
              if (Number.isNaN(t.getTime())) continue;
              const hour = t.getHours();
              const mean = Number(r.mean);
              if (!Number.isFinite(mean)) continue;
              const kw = toKw(mean);
              for (let q=0;q<4;q++){ const idx=hour*4+q; if (idx<96){ buckets[idx]+=kw; counts[idx]+=1; entUsed=true; } }
            }
          } catch (_e) {}
        }
        if (entUsed) { used = true; for (let i=0;i<96;i++) total[i] += counts[i] ? (buckets[i]/counts[i])*0.25 : 0; }
      }
      this._pvDayCache[isoDate] = used && total.some(v=>v>0.001) ? total : null;
    } catch (_e) {
      this._pvDayCache[isoDate] = null;
    } finally {
      delete this._pvDayCache['loading_'+isoDate];
    }
    this._renderPrices();
    this._updatePriceHover();
    return this._pvDayCache[isoDate];
  }

  // -- hover -------------------------------------------------------------

  _onPriceMove(event) {
    if (!event) return;
    this._priceHoverPos = { clientX: event.clientX };
    this._updatePriceHover();
  }

  _onPriceLeave() {
    this._priceHoverPos = null;
    this._hidePriceHover();
  }

  _onPriceClick(event) {
    const plot = event?.currentTarget || this._plotEl;
    if (!plot) return;
    const rect = plot.getBoundingClientRect();
    if (!rect.width) return;
    const ratio = clamp((event.clientX - rect.left) / rect.width, 0, 1);
    const minutes = Math.round((ratio * DAY_MINUTES) / this._slot) * this._slot;
    const startMin = clamp(minutes, 0, DAY_MINUTES - this._slot);
    if (this._plan === "today" && startMin + this._slot <= this._nowMinutes()) { this._showError("Historic data cannot be modified"); return; }
    this._openAddSchemeModal(this._plan, startMin);
  }

  _clearPriceHover() {
    this._priceGeom = null;
    this._crossEl = null;
    this._dotEl = null;
    this._hidePriceHover();
  }

  _hidePriceHover() {
    if (this._crossEl) this._crossEl.classList.remove("show");
    if (this._dotEl) this._dotEl.classList.remove("show");
    if (this._tipEl) this._tipEl.classList.remove("show");
  }

  // What the inverter is doing at a given minute on the selected day, or "" in
  // its general mode.
  _modeAtMinutes(minutes) {
    for (const i of this._activeDayIndices()) {
      const seg = this._segs[i];
      if (minutesOf(seg.startHM) <= minutes && minutes < minutesOf(seg.stopHM)) {
        return this._modeText(seg.mode);
      }
    }
    return "";
  }

  _socAtMinutes(minutes) {
    const dayStart = this._dayStart();
    const next = addDays(dayStart, 1);
    const now = this._now || new Date();
    const actual = (this._actualSocPoints || []).filter(
      (p) => p.t >= dayStart && p.t < next && p.t <= now
    );
    const pred = (this._forecastSocPoints || []).filter(
      (p) => p.t >= dayStart && p.t < next && p.t >= now
    );
    const pts = actual.concat(pred).sort((a, b) => a.t - b.t);
    if (!pts.length) return null;
    const target = dayStart.getTime() + minutes * 60000;
    if (target <= pts[0].t.getTime()) return pts[0].soc;
    if (target >= pts[pts.length - 1].t.getTime()) return pts[pts.length - 1].soc;
    for (let i = 1; i < pts.length; i++) {
      if (pts[i].t.getTime() >= target) {
        const a = pts[i - 1];
        const b = pts[i];
        const span = b.t.getTime() - a.t.getTime() || 1;
        const r = (target - a.t.getTime()) / span;
        return a.soc + (b.soc - a.soc) * r;
      }
    }
    return pts[pts.length - 1].soc;
  }

  // Snap the pointer to the nearest price slot and show its price.
  _updatePriceHover() {
    const geom = this._priceGeom;
    const plot = this._plotEl;
    const tip = this._tipEl;
    const pos = this._priceHoverPos;
    if (!geom || !plot || !tip || !pos || !geom.visible.length) return;
    const rect = plot.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const box = this._pricesEl.getBoundingClientRect();
    // only show tooltip when hovering over the time axis/ruler strip
    const ruler = this.shadowRoot && this.shadowRoot.querySelector('.ruler');
    const rulerRect = ruler ? ruler.getBoundingClientRect() : null;
    const inRuler = rulerRect ? (pos.clientY >= rulerRect.top && pos.clientY <= rulerRect.bottom) : ((pos.clientY - rect.top) / rect.height >= 0.95);
    if (!inRuler) { tip.classList.remove("show"); return; }

    const ratio = clamp((pos.clientX - rect.left) / rect.width, 0, 1);
    const minutes = ratio * DAY_MINUTES;
    let best = geom.visible[0];
    let bestDist = Infinity;
    for (const slot of geom.visible) {
      const slotMinutes = slot.t.getHours() * 60 + slot.t.getMinutes();
      const dist = Math.abs(slotMinutes - minutes);
      if (dist < bestDist) {
        bestDist = dist;
        best = slot;
      }
    }

    const m = best.t.getHours() * 60 + best.t.getMinutes();
    const xRatio = m / DAY_MINUTES;
    const yRatio =
      geom.range > 0 ? clamp((best.price - geom.axisLow) / geom.range, 0, 1) : 0.5;

    if (this._crossEl) {
      this._crossEl.style.left = `${xRatio * 100}%`;
      this._crossEl.classList.add("show");
    }
    if (this._dotEl) {
      this._dotEl.style.left = `${xRatio * 100}%`;
      this._dotEl.style.top = `${(1 - yRatio) * 100}%`;
      this._dotEl.classList.add("show");
    }

    const mode = this._modeAtMinutes(m);
    const unit = this._priceUnit ? ` ${this._priceUnit}` : "";
    const soc = this._socAtMinutes(m);
    const profileId = this._config?.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`;
    const prof = this._state ? this._state(profileId) : null;
    let loadArr = (prof?.attributes?.load) || [];
    let impArr = (prof?.attributes?.import) || loadArr;
    let expArr = (prof?.attributes?.export) || [];
    const now = this._now || new Date();
    const dayStart = this._dayStart ? this._dayStart() : null;
    const nextDay = dayStart ? addDays(dayStart, 1) : null;
    const isTomorrow = !!(dayStart && dayStart.toDateString() === addDays(startOfDay(now), 1).toDateString());
    if (isTomorrow && Array.isArray(this._manualTomorrowLoadKw) && this._manualTomorrowLoadKw.length === 96) {
      loadArr = this._manualTomorrowLoadKw.map(v => Math.max(0, Number(v)||0)); // kW
      impArr = loadArr;
      expArr = Array(96).fill(0);
    }
    const slotIdx = Math.floor(m / 15);
    const daySlots = (this._priceSlots || []).filter((s) => dayStart && s.t >= dayStart && s.t < nextDay);
    const isToday = !!(dayStart && dayStart.toDateString() === startOfDay(now).toDateString());
    let pastProfileImport = 0, pastProfileExport = 0;
    if (isToday) {
      for (const s of daySlots) {
        if (s.t >= now) break;
        const idx = Math.floor((s.t.getHours() * 60 + s.t.getMinutes()) / 15);
        pastProfileImport += Math.max(0, Number(impArr[idx] || 0)) * 0.25;
        pastProfileExport += Math.max(0, Number(expArr[idx] || 0)) * 0.25;
      }
    }
    const impScale = (isToday && Number.isFinite(this._p1Today?.importKwh) && pastProfileImport > 0) ? (this._p1Today.importKwh / pastProfileImport) : 1;
    const expScale = (isToday && Number.isFinite(this._p1Today?.exportKwh) && pastProfileExport > 0) ? (this._p1Today.exportKwh / pastProfileExport) : 1;
    const planState = this._state(this._entity("sensor", "plan"));
    const pAttrs = (planState && planState.attributes) || {};
    const maxCharge = Number(pAttrs.max_charge_power || pAttrs.power_kw || 7) || 7;
    const chargeKw = Number(pAttrs.charge_kw || 0) || maxCharge;
    const dischargeKw = Number(pAttrs.discharge_kw || 0) || maxCharge;
    const p1ImpBySlot = (isToday && this._p1Today && Array.isArray(this._p1Today.importBySlot)) ? this._p1Today.importBySlot : null;
    const p1ExpBySlot = (isToday && this._p1Today && Array.isArray(this._p1Today.exportBySlot)) ? this._p1Today.exportBySlot : null;
    const slotNetKwh = (idx, past, minutes) => {
      const imp = (past && p1ImpBySlot) ? Math.max(0, Number(p1ImpBySlot[idx] || 0)) : (Math.max(0, Number(impArr[idx] || 0)) * 0.25 * (past ? impScale : 1));
      const exp = (past && p1ExpBySlot) ? Math.max(0, Number(p1ExpBySlot[idx] || 0)) : (Math.max(0, Number(expArr[idx] || 0)) * 0.25 * (past ? expScale : 1));
      const base = imp - exp;
      if (past || !Number.isFinite(minutes)) return base;
      // For future programmed windows, adjust for planned charge/discharge.
      let seg = null;
      for (const i of (this._activeDayIndices ? this._activeDayIndices() : [])) {
        const s = this._segs[i];
        if (minutesOf(s.startHM) <= minutes && minutes < minutesOf(s.stopHM)) { seg = s; break; }
      }
      let mode = seg ? seg.mode : "";
      let pct = seg ? ((seg.mode === "general" ? 0 : (Number(seg.pct) || 100)) / 100) : 1;
      if (!mode || mode === "off" || mode === "auto") {
        const sm = (typeof this._slotModeFor === "function" && dayStart) ? String(this._slotModeFor(dayStart, idx) || "") : "";
        if (sm && sm !== "off" && sm !== "auto") { mode = sm; pct = 1; }
      }
      if (!mode) return base;
      const houseKwh = Math.max(0, Number(loadArr[idx] || 0)); // kWh per 15-min slot
      if (mode === "discharge") return houseKwh - dischargeKw * pct * 0.25;
      if (["charge", "extra_charge", "protective_charge"].includes(mode)) return houseKwh + chargeKw * pct * 0.25;
      return base;
    };
    const historic = best.t < now;
    const energyKwh = slotNetKwh(slotIdx, historic, m);
    const slotPrice = energyKwh < 0 ? Number(best.exportPrice ?? best.price) : Number(best.price);
    const slotCost = slotPrice * energyKwh;
    let cum = 0;
    for (const s of daySlots) {
      const mi = s.t.getHours() * 60 + s.t.getMinutes();
      if (mi > m) break;
      const idx = Math.floor(mi / 15);
      const kwh = slotNetKwh(idx, isToday && s.t < now, mi);
      const p = kwh < 0 ? Number(s.exportPrice ?? s.price) : Number(s.price);
      cum += p * kwh;
    }
    const energyLabel = historic ? (this._t("used") || "Used") : (this._t("expectedLabel") || "Expected");
    let progMode = (typeof this._slotModeFor === "function" && dayStart) ? String(this._slotModeFor(dayStart, slotIdx) || "") : "";
    if (!progMode || progMode === "off" || progMode === "auto") {
      for (const i of (this._activeDayIndices ? this._activeDayIndices() : [])) {
        const seg = this._segs[i];
        if (minutesOf(seg.startHM) <= m && m < minutesOf(seg.stopHM)) { progMode = seg.mode || ""; break; }
      }
    }
    const modeLower = progMode.toLowerCase();
    let tipColor = "";
    if (modeLower.includes("discharge")) tipColor = "#16a34a";
    else if (modeLower.includes("charge")) tipColor = "#dc2626";
    tip.style.borderColor = tipColor || "var(--divider-color)";
    tip.style.color = tipColor || "var(--primary-text-color)";

    const pvRefIso = isTomorrow ? (this._tomorrowWeatherDate || null) : null; // predicted PV for both today/tomorrow
    const pvVals = pvRefIso
      ? ((this._pvDayCache || {})[pvRefIso] || null)
      : (isTomorrow ? (this._tomorrowPvForecast || null) : (this._todayPvForecast || this._pvForecastSlots(dayStart, 'today')));
    const pvKwh = (pvVals && pvVals.length === 96) ? (Number(pvVals[slotIdx]) || 0) : null;
    // PV value uses day price (excl. taxes not available on frontend slot); negative price => PV cost.
    const pvValue = (pvKwh != null) ? (pvKwh * Number(best.price)) : null;
    tip.textContent =
      `${pad(best.t.getHours())}:${pad(best.t.getMinutes())}\n` +
      `€${slotCost.toFixed(3)} : ${this._t("price")} (${slotPrice.toFixed(3)}${unit} × ${energyKwh.toFixed(2)} kWh)` +
      `\n${energyKwh.toFixed(2)} kWh : ${energyLabel}` +
      (pvKwh != null ? `\n€${pvValue.toFixed(3)} : PV (${pvKwh.toFixed(2)} kWh × ${Number(best.price).toFixed(3)}${unit})` : "") +
      (soc != null ? `\n${Math.round(soc)}% : SOC` : "") +
      (mode ? `\n${mode} : mode` : "") +
      `\n€${cum.toFixed(2)} : ${this._t("expectedCosts") || "Expected costs"}`;
    const isChargeDischarge = modeLower.includes("discharge") || modeLower.includes("charge");
    if (isChargeDischarge && tip.textContent !== this._lastHoverLog) {
      this._lastHoverLog = tip.textContent;
      console.log("[goodwe-tou hover]", tip.textContent);
    }

    const cx = rect.left - box.left + xRatio * rect.width;
    const timeline = this.shadowRoot && this.shadowRoot.querySelector('.timeline, .timebar, .ruler, .axis-x');
    const tRect = timeline ? timeline.getBoundingClientRect() : null;
    const anchorTop = tRect ? (tRect.bottom - box.top + 6) : (box.height - 10);
    tip.style.left = `${clamp(cx, 84, Math.max(84, box.width - 84))}px`;
    tip.style.top = `${anchorTop}px`;
    tip.classList.add("below");
    tip.classList.add("show");
  }

  _modeText(mode) {
    if (mode === "protective_charge") return this._t("protectiveCharge") || "Protective charge";
    if (mode === "extra_charge") return this._t("extraCharge");
    if (mode === "compensate") return this._t("compensate") || "Compensate";
    const key = MODES.includes(mode) ? mode : "pause";
    return this._t(key === "general" ? "selfConsumption" : key);
  }

  _nowModeText() {
    if (!this._isToday()) return "\u2013";
    const nowMin = this._nowMinutes();
    for (const i of this._activeDayIndices()) {
      const seg = this._segs[i];
      if (minutesOf(seg.startHM) <= nowMin && nowMin < minutesOf(seg.stopHM)) {
        return `${this._t("windowN", i + 1)} ${this._modeText(seg.mode)}`;
      }
    }
    return this._t("generalMode");
  }

  _chargeSourceAt(minutes) {
    const charging = this._activeDayIndices().some((i) => {
      const seg = this._segs[i];
      return (
        (seg.mode === "charge" || seg.mode === "compensate") &&
        minutesOf(seg.startHM) <= minutes &&
        minutes < minutesOf(seg.stopHM)
      );
    });
    if (!charging) return "none";
    const state = this._state(this._solarEntity);
    const pvKw = state ? Number(state.state) / 1000 : 0;
    const daylight = minutes >= 7 * 60 && minutes < 19 * 60;
    return daylight && pvKw > 0.1 ? "solar" : "grid";
  }

  _slotKey(dayStart, idx) {
    const t = new Date(dayStart.getTime() + idx * 15 * 60000);
    return t.toISOString();
  }

  _slotModeFor(dayStart, idx) {
    const key = this._slotKey(dayStart, idx);
    const found = (this._slotSchedule || []).find((s) => s.time === key);
    return (found && found.mode) || "off";
  }

  _setSlotMode(dayStart, idx, mode) {
    const key = this._slotKey(dayStart, idx);
    const list = (this._slotSchedule || []).slice();
    const i = list.findIndex((s) => s.time === key);
    const entry = { time: key, mode, power: mode === "off" ? 0 : 100 };
    if (i >= 0) list[i] = entry; else list.push(entry);
    this._slotSchedule = list;
  }

  async _saveSlotSchedule() {
    this._slotScheduleDirtyUntil = Date.now() + 8000;
    try {
      await this._callService("goodwe_tou", "set_slot_schedule", { slots: this._slotSchedule });
    } catch (err) {
      this._showError(err);
    }
  }

  _renderBand() {
    const host = this._bandEl;
    host.innerHTML = "";
    const dayStart = this._dayStart();
    const slots = [];
    for (let i = 0; i < 96; i++) {
      const mode = this._slotModeFor(dayStart, i);
      const el = document.createElement("div");
      el.className = `slot ${mode}`;
      el.dataset.idx = String(i);
      const t = new Date(dayStart.getTime() + i * 15 * 60000);
      el.title = `${hm(t)} ${mode}`;
      host.appendChild(el);
      slots.push(el);
    }
    if (!host._wired) {
      host._wired = true;
      const planKey = this._plan;
      host.addEventListener("pointerdown", (e) => {
        // Drag window bar handles if clicked.
        const handle = e.target.closest('.handle');
        const bar = e.target.closest('.bar');
        if (handle && bar) { this._startDragShared(e, planKey); return; }
        this._withPlan(planKey, () => {
          const slot = e.target.closest(".slot");
          if (!slot) return;
          e.preventDefault();
          const idx = Number(slot.dataset.idx);
          if (planKey === "today" && idx * 15 + 15 <= this._nowMinutes()) { this._showError("Historic data cannot be modified"); return; }
          this._openAddSchemeModal(planKey, idx * 15);
        });
      });
    }

    const pending = this._plans[this._plan] && this._plans[this._plan].pendingStartMin;
    if (Number.isFinite(pending)) {
      const m = document.createElement("div");
      m.className = "pending";
      m.style.left = `${(pending / DAY_MINUTES) * 100}%`;
      host.appendChild(m);
    }
    // Current time marker (blue line) on today.
    if (this._plan === "today") {
      const nowMin = this._nowMinutes();
      const now = document.createElement("div");
      now.className = "now";
      now.style.left = `${(nowMin / DAY_MINUTES) * 100}%`;
      now.title = this._t("now") || "Now";
      host.appendChild(now);
    }
    this._bandcapEl.innerHTML =
      `<span>${escapeHtml(this._t("clickTimeline") || "Click timeline to set start for new scheme, then + Add scheme")} </span>` +
      `<span class="nowmode">${escapeHtml(this._t("nowPrefix") + this._nowModeText())}</span>`;
    // Repaint window bars into the single timeline row (band was rebuilt).
    if (this._rows) for (let i = 0; i < this._rows.length; i++) this._paintTrack(i);
  }

  _renderRow(i) {
    const r = this._rows[i];
    const seg = this._segs[i];
    const focused = this.shadowRoot.activeElement;
    const applies = seg.days.has(this._selectedKey());
    const expired = this._isExpired(seg);

    r.row.style.display = seg.enabled ? "" : "none";
    r.row.classList.toggle("off", !seg.enabled);
    r.row.classList.toggle("dim", seg.enabled && !applies);
    r.row.classList.toggle("expired", expired);

    const pastLocked = this._plan === "today" && expired; // past windows locked, except currently running (not expired)
    const editable = (seg.enabled || seg.dynamic) && !pastLocked;
    r.modeBtn.textContent = seg.dynamic
      ? this._t("dynamicBadge")
      : this._modeText(seg.mode);
    r.modeBtn.className = `mode ${seg.mode}`;
    r.modeBtn.disabled = !editable || seg.dynamic;
    const pctLabel = (seg.mode === "general" || seg.mode === "eco") ? "" : ` ${seg.pct || 100}%`;
    const compensateHint = seg.mode === "compensate" ? ` — ${this._t("compensateTitle") || ""}` : "";
    r.modeBtn.title = pastLocked ? (this._t("pastLocked") || "Past window is locked") : (seg.dynamic ? this._t("dynamicTitle") : `${this._modeText(seg.mode)}${pctLabel}${compensateHint} (${this._t("clickToChange") || "click to change"})`);

    if (focused !== r.pctInput) {
      r.pctInput.value = String(seg.mode === "general" ? 0 : seg.pct);
    }
    if (focused !== r.startInput) r.startInput.value = fmtHM(seg.startHM);
    if (focused !== r.stopInput) r.stopInput.value = fmtHM(seg.stopHM);
    r.pctInput.disabled = !editable || seg.dynamic || seg.mode === "general";
    r.startInput.disabled = !editable;
    r.stopInput.disabled = !editable;

    r.tag.className = "wtag";
    if (seg.dynamic) {
      r.tag.textContent = this._t("dynamicBadge");
      r.tag.classList.add("dynamic");
    } else if (!seg.enabled) {
      r.tag.textContent = this._t("inactive");
    } else if (expired) {
      r.tag.textContent = this._t("expired");
      r.tag.classList.add("expired");
    } else if (!applies) {
      r.tag.textContent = this._t("notOn", this._dayLabel(this._day));
    } else {
      r.tag.textContent = "";
    }

    r.toggleBtn.textContent = seg.enabled ? this._t("active") : this._t("activate");
    r.toggleBtn.classList.toggle("on", seg.enabled);
    r.toggleBtn.disabled = !!pastLocked;
    r.toggleBtn.style.display = seg.dynamic ? "none" : "";
    r.toggleBtn.title = pastLocked ? (this._t("pastLocked") || "Past window is locked") : (seg.enabled ? (this._t("clickToDelete") || "Click to delete") : (this._t("clickToActivate") || "Click to activate"));

    // Estimated cost/gain for this window (profile-based).
    if (r.costEl) {
      let text = "";
      r.costEl.className = "wcost";
      const startMin = minutesOf(seg.startHM);
      const stopMin = minutesOf(seg.stopHM);
      const durH = (stopMin > startMin ? (stopMin - startMin) : 0) / 60;
      const planState = this._state(this._entity("sensor", "plan"));
      const attrs = (planState && planState.attributes) || {};
      const maxCharge = Number(attrs.max_charge_power || attrs.power_kw || 7) || 7;
      const chargeKw = Number(attrs.charge_kw || 0) || maxCharge;
      const dischargeKw = Number(attrs.discharge_kw || 0) || maxCharge;
      const pct = seg.mode === "general" ? 0 : (Number(seg.pct) || 100);
      const profileId = this._config?.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`;
      const prof = this._state ? this._state(profileId) : null;
      const loadArr = (prof?.attributes?.load) || [];
      const impArr = (prof?.attributes?.import) || loadArr;
      const expArr = (prof?.attributes?.export) || [];
      const dayStart = this._dayStart ? this._dayStart() : null;
      const nextDay = dayStart ? addDays(dayStart, 1) : null;
      let slots = (this._priceSlots || []).filter((s) => dayStart && s.t >= dayStart && s.t < nextDay);
      if (!slots.length && dayStart) {
        const todayStart = startOfDay(this._now || new Date());
        const tomorrowStart = addDays(todayStart, 1);
        if (dayStart.toDateString() === tomorrowStart.toDateString()) {
          const todaySlots = (this._priceSlots || []).filter((s) => s.t >= todayStart && s.t < tomorrowStart);
          if (todaySlots.length) slots = todaySlots.map((s) => { const t=new Date(s.t); t.setDate(t.getDate()+1); return {...s,t}; });
        }
      }
      if (seg.enabled && durH > 0 && slots.length) {
        let totalKwh = 0, totalCost = 0, n = 0;
        const now = this._now || new Date();
        const isToday = dayStart && dayStart.toDateString() === startOfDay(now).toDateString();
        for (const s of slots) {
          const m = s.t.getHours() * 60 + s.t.getMinutes();
          if (m < startMin || m >= stopMin) continue;
          const idx = Math.floor(m / 15);
          const houseKwh = Math.max(0, Number(loadArr[idx] || 0)); // kWh per 15-min slot
          const isPast = isToday && s.t < now;
          let net = 0;
          if (isPast) {
            // past: use profile net scaled? keep simple - use profile net (actual P1 total is handled elsewhere)
            const imp = Math.max(0, Number((impArr[idx] || 0))) * 0.25;
            const exp = Math.max(0, Number((expArr[idx] || 0))) * 0.25;
            net = imp - exp;
          } else {
            const p = (seg.mode === "general" ? 0 : (Number(seg.pct) || 100) / 100);
            if (seg.mode === "discharge") net = houseKwh - dischargeKw * p * 0.25;
            else if (["charge","extra_charge","protective_charge"].includes(seg.mode)) net = houseKwh + chargeKw * p * 0.25;
            else { const imp = Math.max(0, Number((impArr[idx] || 0))) * 0.25; const exp = Math.max(0, Number((expArr[idx] || 0))) * 0.25; net = imp - exp; }
          }
          totalKwh += net;
          const price = net < 0 ? (Number(s.exportPrice ?? s.price)) : Number(s.price);
          totalCost += net * price;
          n++;
        }
        if (n > 0) {
          if (seg.mode === "discharge") {
            const exportKwh = Math.max(0, -totalKwh);
            text = `${exportKwh.toFixed(1)} kWh +€${(-totalCost).toFixed(2)}`;
            r.costEl.classList.add("gain");
            r.costEl.title = `Export ~${exportKwh.toFixed(1)} kWh, gain ~€${(-totalCost).toFixed(2)} (discharge ${dischargeKw}kW ${pct}% − house, per-slot prices)`;
          } else if (["charge", "extra_charge", "protective_charge"].includes(seg.mode)) {
            const gridKwh = Math.max(0, totalKwh);
            text = `${gridKwh.toFixed(1)} kWh €${totalCost.toFixed(2)}`;
            r.costEl.classList.add("cost");
            r.costEl.title = `Grid ~${gridKwh.toFixed(1)} kWh, cost ~€${totalCost.toFixed(2)} (charge ${chargeKw}kW ${pct}% + house, per-slot prices)`;
          }
        }
      }
      r.costEl.textContent = text;
    }

    this._paintTrack(i);
  }

  _paintTrack(i) {
    const r = this._rows[i];
    const seg = this._segs[i];
    const applies = seg.days.has(this._selectedKey());
    const expired = this._isExpired(seg);
    const track = (this._plans[this._plan] && this._plans[this._plan].sharedTrackEl) || r.track;
    let bar = track.querySelector(`.bar[data-index="${i}"]`);
    // current time marker on shared track (today only). Band already renders .now.
    let nowLine = track.querySelector('.nowline');
    if (this._plan === 'today' && !track.classList.contains('band')) {
      if (!nowLine) { nowLine = document.createElement('div'); nowLine.className='nowline'; track.appendChild(nowLine); }
      nowLine.style.left = `${(this._nowMinutes()/DAY_MINUTES)*100}%`;
      nowLine.style.display = '';
    } else if (nowLine) { nowLine.style.display = 'none'; }

    if (!seg.enabled || !applies) {
      if (bar) bar.remove();
      r.empty.textContent = !seg.enabled
        ? this._t("inactive")
        : this._t("notActiveOn", this._dayLabel(this._day));
      r.empty.style.display = "none";
      this._updateSharedEmpty();
      return;
    }

    const from = minutesOf(seg.startHM);
    const to = minutesOf(seg.stopHM);
    if (!bar) {
      bar = document.createElement("div");
      bar.dataset.index = String(i);
      bar.innerHTML =
        '<span class="handle left"></span>' +
        '<span class="blabel"></span>' +
        '<span class="handle right"></span>';
      track.appendChild(bar);
    }
    const nLabel = i + 1;
    bar.className = `bar ${seg.mode}${expired ? " expired" : ""}`;
    bar.dataset.index = String(i);
    bar.style.left = `${(from / DAY_MINUTES) * 100}%`;
    bar.style.width = `${Math.max(0.5, ((to - from) / DAY_MINUTES) * 100)}%`;
    const reds = ["#ef5350","#e53935","#c62828","#b71c1c","#ff7043","#d32f2f","#ff5252","#ad1457"];
    const greens = ["#66bb6a","#43a047","#2e7d32","#1b5e20","#81c784","#388e3c","#00c853","#558b2f"];
    const blues = ["#42a5f5","#1e88e5","#1565c0","#0d47a1","#64b5f6","#1976d2","#0288d1","#0277bd"];
    const greys = ["#9e9e9e","#757575","#616161","#424242","#bdbdbd","#8d8d8d","#a0a0a0","#707070"];
    let bg = null;
    if (seg.mode === "charge" || seg.mode === "extra_charge" || seg.mode === "protective_charge") bg = reds[i % reds.length];
    else if (seg.mode === "compensate") bg = ["#ce93d8","#ba68c8","#ab47bc","#9c27b0","#8e24aa","#7b1fa2","#6a1b9a","#4a148c"][i % 8];
    else if (seg.mode === "discharge") bg = greens[i % greens.length];
    else if (seg.mode === "pause") bg = blues[i % greens.length];
    else if (seg.mode === "general") bg = greys[i % greens.length];
    if (bg) bar.style.background = bg;
    else bar.style.background = "";
    bar.querySelector(".blabel").textContent = `#${nLabel} ${fmtHM(seg.startHM)}\u2013${fmtHM(seg.stopHM)}`;
    r.empty.style.display = "none";
    this._updateSharedEmpty();
  }

  _updateSharedEmpty() {
    const track = this._plans[this._plan] && this._plans[this._plan].sharedTrackEl;
    if (!track) return;
    const any = track.querySelector('.bar');
    const empty = track.querySelector('.empty');
    if (empty) empty.style.display = any ? 'none' : 'flex';
  }

  _reorderRows() {
    const key = this._order.join(",");
    if (key === this._orderKey) return;
    this._orderKey = key;
    if (this._drag) return;
    for (const i of this._order) this._rowsEl.appendChild(this._rows[i].row);
  }

  _dayScheduleHtml() {
    try {
      const dayStart = this._dayStart();
      const nextDay = addDays(dayStart, 1);
      const slots = (this._priceSlots || []).filter((s) => s.t >= dayStart && s.t < nextDay);
      if (!slots.length) return "";
      const profileId = this._config?.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`;
      const prof = this._state ? this._state(profileId) : null;
      const loadArr = (prof?.attributes?.load) || [];
      const planState = this._state ? this._state(this._entity("sensor", "plan")) : null;
      const pAttrs = (planState && planState.attributes) || {};
      const maxCharge = Number(pAttrs.max_charge_power || pAttrs.power_kw || 7) || 7;
      const chargeKw = Number(pAttrs.charge_kw || 0) || maxCharge;
      const dischargeKw = Number(pAttrs.discharge_kw || 0) || maxCharge;
      const pvEntity = this._plan === "tomorrow" ? "sensor.energy_production_tomorrow" : "sensor.energy_production_today_remaining";
      const pvState = this._state ? this._state(pvEntity) : null;
      const pvTotal = Number(pvState?.state);
      const pvKwhTotal = Number.isFinite(pvTotal) && pvTotal > 0 ? pvTotal : 0;
      // build segments from active windows on selected day
      const segs = [];
      for (const i of (this._activeDayIndices ? this._activeDayIndices() : [])) {
        const s = this._segs[i];
        segs.push({ start: minutesOf(s.startHM), stop: minutesOf(s.stopHM), mode: s.mode, pct: Number(s.pct)||100 });
      }
      segs.sort((a,b)=>a.start-b.start);
      const full = [];
      let cursor = 0;
      for (const s of segs) {
        if (s.start > cursor) full.push({ start: cursor, stop: s.start, mode: "eco", pct: 0 });
        full.push(s);
        cursor = Math.max(cursor, s.stop);
      }
      if (cursor < 1440) full.push({ start: cursor, stop: 1440, mode: "eco", pct: 0 });
      const fmtMin = (m)=>`${pad(Math.floor(m/60))}:${pad(m%60)}`;
      // daylight weights for rough solar distribution
      const slotSolar = (m) => {
        if (!pvKwhTotal) return 0;
        const h = m/60;
        if (h < 7 || h >= 21) return 0;
        const x = (h - 7) / 14;
        return Math.sin(Math.PI * x);
      };
      let solarWeightSum = 0;
      for (const s of slots) { const m=s.t.getHours()*60+s.t.getMinutes(); solarWeightSum += slotSolar(m); }
      const rows = full.map((seg) => {
        let importKwh=0, exportKwh=0, cost=0, exportRev=0, houseKwh=0, solarKwh=0;
        for (const s of slots) {
          const m = s.t.getHours()*60+s.t.getMinutes();
          if (m < seg.start || m >= seg.stop) continue;
          const idx = Math.floor(m/15);
          const house = Math.max(0, Number(loadArr[idx]||0))*0.25;
          houseKwh += house;
          const solar = solarWeightSum > 0 ? pvKwhTotal * (slotSolar(m) / solarWeightSum) : 0;
          solarKwh += solar;
          const p = Number(s.price);
          const ep = Number(s.exportPrice ?? s.price);
          const pct = (seg.pct||100)/100;
          if (seg.mode === "discharge") {
            const net = (house - solar) - dischargeKw*pct*0.25; // negative=export
            if (net >= 0) { importKwh += net; cost += net*p; }
            else { exportKwh += -net; exportRev += (-net)*ep; }
          } else if (["charge","extra_charge","protective_charge"].includes(seg.mode)) {
            const net = (house - solar) + chargeKw*pct*0.25;
            if (net >= 0) { importKwh += net; cost += net*p; }
            else { exportKwh += -net; exportRev += (-net)*ep; }
          } else {
            // eco/self consumption: solar covers house first, rest battery/grid (rough: grid)
            const net = house - solar;
            if (net >= 0) { importKwh += net; cost += net*p; }
            else { exportKwh += -net; exportRev += (-net)*ep; }
          }
        }
        const modeLabel = seg.mode === "eco" ? "ECO/self-consumption (battery/grid)" : seg.mode;
        const pctLabel = seg.mode === "eco" ? "-" : `${seg.pct||100}%`;
        const netCost = cost - exportRev;
        return `<li><span class="pill ${seg.mode==="discharge"?"discharge":seg.mode==="eco"?"pause":(seg.mode==="compensate"?"compensate":"charge")}"">${fmtMin(seg.start)}-${fmtMin(seg.stop)}</span><span class="why">${escapeHtml(modeLabel)} ${pctLabel} · house ${houseKwh.toFixed(1)}kWh · solar ${solarKwh.toFixed(1)}kWh · import ${importKwh.toFixed(1)}kWh · export ${exportKwh.toFixed(1)}kWh · cost €${cost.toFixed(2)} · solar/export rev €${exportRev.toFixed(2)} · net €${netCost.toFixed(2)}</span></li>`;
      }).join("");
      return `<h4 style="margin-top:10px">${this._t('fullDaySchedule') || 'Full day schedule (incl. ECO)'}</h4><ul>${rows}</ul>`;
    } catch (_e) {
      return "";
    }
  }

  _planSnapshotKey(dateStr) { return `goodwe_tou_plan_${dateStr}`; }

  _savePlanSnapshot() {
    try {
      const today = this._todayIso();
      const snap = {date: today, reasons: this._reasonsToday || [], notes: this._notesToday || [], summary: this._summary || ""};
      localStorage.setItem(this._planSnapshotKey(today), JSON.stringify(snap));
      // keep yesterday loaded
      const y = new Date(); y.setDate(y.getDate()-1);
      const yKey = y.getFullYear()+"-"+String(y.getMonth()+1).padStart(2,"0")+"-"+String(y.getDate()).padStart(2,"0");
      const raw = localStorage.getItem(this._planSnapshotKey(yKey));
      this._yesterdaySnapshot = raw ? JSON.parse(raw) : null;
    } catch (_e) {}
  }

  _loadYesterdaySnapshot() {
    try {
      const y = new Date(); y.setDate(y.getDate()-1);
      const yKey = y.getFullYear()+"-"+String(y.getMonth()+1).padStart(2,"0")+"-"+String(y.getDate()).padStart(2,"0");
      const raw = localStorage.getItem(this._planSnapshotKey(yKey));
      this._yesterdaySnapshot = raw ? JSON.parse(raw) : null;
    } catch (_e) { this._yesterdaySnapshot = null; }
  }

  _renderReasonItems(reasons) {
    return (reasons || []).map((reason) => {
      const mode = reason.mode === "discharge" ? "discharge" : (reason.mode === "charge" || reason.mode === "compensate") ? reason.mode : "pause";
      const label = reason.window > 0 ? this._t("windowPill", reason.window) : this._t("planPill");
      return `<li><span class="pill ${mode}">${label}</span><span class="why">${escapeHtml(reason.text || "")}</span></li>`;
    }).join("");
  }

  _renderReasons() {
    const el = this._reasonsEl;
    if (el) { el.className = 'reasons'; el.innerHTML=''; }
    return;
    if (!el) return;
    this._loadYesterdaySnapshot();
    const tomorrowAvailable = ((this._reasonsTomorrow || []).length > 0) || ((this._notesTomorrow || []).length > 0) || Boolean(this._summaryTomorrow);
    const todayItems = this._renderReasonItems(this._reasonsToday && this._reasonsToday.length ? this._reasonsToday : this._reasons);
    const todayNotes = (this._notesToday && this._notesToday.length ? this._notesToday : this._notes).map((note) => `<div class="note">${escapeHtml(note)}</div>`).join("");
    const tomorrowItems = this._renderReasonItems(this._reasonsTomorrow || []);
    const tomorrowNotes = (this._notesTomorrow || []).map((note) => `<div class="note">${escapeHtml(note)}</div>`).join("");
    const y = this._yesterdaySnapshot;
    const showYesterday = !tomorrowAvailable && y && ((y.reasons && y.reasons.length) || (y.notes && y.notes.length));
    const yItems = showYesterday ? this._renderReasonItems(y.reasons || []) : "";
    const yNotes = showYesterday ? (y.notes || []).map((note) => `<div class="note" style="text-decoration:line-through;opacity:.7">${escapeHtml(note)}</div>`).join("") : "";
    const daySchedule = this._dayScheduleHtml();
    const hasAnything = todayItems || todayNotes || tomorrowItems || tomorrowNotes || yItems || yNotes || daySchedule;
    if (!hasAnything) {
      el.className = "reasons";
      el.innerHTML = "";
      return;
    }
    el.className = "reasons show";
    const dayName = (d) => { try { return d.toLocaleDateString(undefined,{weekday:'long'}); } catch { return ''; } };
    const cap = (s) => s ? s.charAt(0).toUpperCase()+s.slice(1) : s;
    const todayD = this._now || new Date();
    const tomorrowD = new Date(todayD); tomorrowD.setDate(tomorrowD.getDate()+1);
    const yesterdayD = new Date(todayD); yesterdayD.setDate(yesterdayD.getDate()-1);
    const yesterdayBlock = showYesterday ? `
      <h4 style="margin-top:8px;opacity:.7;text-decoration:line-through">Yesterday - ${cap(dayName(yesterdayD))} (${escapeHtml(y.date || "")})</h4>
      <div style="text-decoration:line-through;opacity:.7">
        ${yNotes}
        ${yItems ? `<ul>${yItems}</ul>` : ""}
      </div>` : "";
    const todayBlock = (todayItems || todayNotes) ? `
      <div style="height:6px"></div>
      <h4 style="margin-top:8px">Today - ${cap(dayName(todayD))}</h4>
      ${todayNotes}
      ${todayItems ? `<ul>${todayItems}</ul>` : ""}` : "";
    const tomorrowBlock = (tomorrowItems || tomorrowNotes) ? `
      <div style="height:6px"></div>
      <h4 style="margin-top:8px">Tomorrow - ${cap(dayName(tomorrowD))}</h4>
      ${tomorrowNotes}
      ${tomorrowItems ? `<ul>${tomorrowItems}</ul>` : ""}` : "";
    el.innerHTML = `
      <h4>${this._t("whyTimes")}</h4>
      ${yesterdayBlock}
      ${todayBlock}
      ${tomorrowBlock}
      ${daySchedule}
    `;
  }

  _renderCompare() {
    const el = this._compareEl;
    const optBtn = this.shadowRoot && this.shadowRoot.querySelector('#apply_opt');
    const applyTodayBtn = this.shadowRoot && this.shadowRoot.querySelector('#apply_today');
    if (!el) return;
    if (!this._optimized) {
      el.classList.remove("show");
      if (optBtn) optBtn.classList.toggle('primary', !!this._dirty);
      if (applyTodayBtn) applyTodayBtn.classList.toggle('primary', !!this._dirty);
      return;
    }
    el.classList.add("show");
    if (applyTodayBtn) applyTodayBtn.classList.toggle('primary', !!this._dirty);
    const current = this._currentWindows || this._currentBothWindows();
    const optimized = (this._optimized.windows || []).concat(
      (this._optimized.tomorrow && this._optimized.tomorrow.windows) || []
    );
    const optTitle = this.shadowRoot && this.shadowRoot.querySelector('#optSchedTitle');
    if (optTitle) {
      const now = this._now || new Date();
      const fmt = (d) => d.toLocaleDateString(undefined, { weekday:'short', day:'2-digit', month:'2-digit' });
      optTitle.textContent = `${this._t("optimizedSchedule")} (${fmt(startOfDay(now))} / ${fmt(addDays(startOfDay(now), 1))})`;
    }
    const basis = this.shadowRoot && this.shadowRoot.querySelector('#calcBasisDates');
    if (basis) {
      const fmtD = (iso) => { if (!iso) return 'auto'; const m=String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/); return m?`${m[3]}.${m[2]}.${m[1]}`:String(iso); };
      const readIso = (id) => { const v=this.shadowRoot?.querySelector(id)?.value?.trim()||''; const m=v.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})$/); if(!m) return null; const a=+m[1],b=+m[2],y=m[3]; const dd=a>12?a:(b>12?b:a); const mm=a>12?b:(b>12?a:b); return `${y}-${String(mm).padStart(2,'0')}-${String(dd).padStart(2,'0')}`; };
      const priceRef = this._tomorrowPriceDate || readIso('#tomorrow_price_date');
      const tempRef = this._tomorrowTempDate || readIso('#tomorrow_temp_date');
      const weatherRef = this._tomorrowWeatherDate || readIso('#tomorrow_weather_date');
      const loadRef = (!this._manualTomorrowLoadKw ? (tempRef || priceRef) : tempRef);
      basis.textContent = `Basis: prijzen ${fmtD(priceRef)} · verbruik ${fmtD(loadRef)} · PV-opbrengst ${fmtD(weatherRef)}`;
    }
    this._currentSchedEl.textContent = this._formatWindowListFull(current);
    this._optSchedEl.textContent = this._formatWindowListFull(optimized);
    this._currentCostEl.textContent = this._formatCost(this._costCurrent);
    this._optCostEl.textContent = this._formatCost(this._costOptimal);
    this._reasonRowEl.classList.toggle("show", this._differs);
    this._reasonEl.value = this._reason;
    if (optBtn) optBtn.classList.toggle('primary', !!this._differs);
  }

  _formatCost(value) {
    if (value === null || value === undefined) return "\u2013";
    return `€${Number(value).toFixed(2)}`;
  }

  _formatWindowListFull(windows) {
    const list = (windows || []).filter((w) => (Number(w.power) || 0) !== 0);
    const byDay = new Map();
    for (const w of list) {
      const day = String(w.days || "all");
      if (!byDay.has(day)) byDay.set(day, []);
      byDay.get(day).push(w);
    }
    const planState = this._state ? this._state(this._entity("sensor", "plan")) : null;
    const pAttrs = (planState && planState.attributes) || {};
    const maxCharge = Number(pAttrs.max_charge_power || pAttrs.power_kw || 7) || 7;
    const chargeKw = Number(pAttrs.charge_kw || 0) || maxCharge;
    const dischargeKw = Number(pAttrs.discharge_kw || 0) || maxCharge;
    const profileId = this._config?.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`;
    const prof = this._state ? this._state(profileId) : null;
    const loadArr = (prof?.attributes?.load) || [];
    const daySlots = (dayName) => {
      const now = this._now || new Date();
      const dayIdx = DAY_KEYS.indexOf(dayName);
      let base = startOfDay(now);
      if (dayIdx >= 0) {
        const diff = (dayIdx - weekdayIndex(now) + 7) % 7;
        base = addDays(base, diff === 0 ? 0 : diff); // today or next
      }
      const next = addDays(base,1);
      return (this._priceSlots||[]).filter(s=>s.t>=base && s.t<next);
    };
    const calc = (w, slots) => {
      let houseKwh=0, importKwh=0, exportKwh=0, cost=0, rev=0;
      const start = minutesOf(parseHM(String(w.start||"00:00").slice(0,5)));
      const stop = minutesOf(parseHM(String(w.stop||"00:00").slice(0,5)));
      const pwr = Number(w.power)||0;
      for (const s of slots) {
        const m=s.t.getHours()*60+s.t.getMinutes(); if(m<start||m>=stop) continue;
        const idx=Math.floor(m/15); const house=Math.max(0,Number(loadArr[idx]||0))*0.25; houseKwh+=house;
        const pr=Number(s.price); const ep=Number(s.exportPrice ?? s.price);
        if (pwr < 0) { const net=house + chargeKw*(Math.abs(pwr)/100)*0.25; if(net>=0){importKwh+=net;cost+=net*pr;} else {exportKwh+=-net;rev+=(-net)*ep;} }
        else if (pwr > 0) { const net=house - dischargeKw*(pwr/100)*0.25; if(net>=0){importKwh+=net;cost+=net*pr;} else {exportKwh+=-net;rev+=(-net)*ep;} }
        else { if(house>=0){importKwh+=house;cost+=house*pr;} }
      }
      return {houseKwh,importKwh,exportKwh,cost,rev};
    };
    const dayFull = (code) => {
      const map = {mon:'Monday',tue:'Tuesday',wed:'Wednesday',thu:'Thursday',fri:'Friday',sat:'Saturday',sun:'Sunday'};
      const c = String(code||'').toLowerCase().trim();
      if (map[c]) return map[c];
      // try to parse date-like or comma list
      return String(code||'');
    };
    const fmtInfo = (label, c) => `${label} · house ${c.houseKwh.toFixed(1)}kWh · import ${c.importKwh.toFixed(1)}kWh · export ${c.exportKwh.toFixed(1)}kWh · cost €${c.cost.toFixed(2)} · rev €${c.rev.toFixed(2)} · net €${(c.cost-c.rev).toFixed(2)}`;
    const fmtW = (w, slots, dayLabel) => {
      const start = String(w.start || "00:00").slice(0,5);
      const stop = String(w.stop || "00:00").slice(0,5);
      const p = Number(w.power) || 0;
      const wMode = String(w.mode || (p < 0 ? "charge" : "discharge"));
      const mode = wMode === "compensate" ? (this._t("compensate") || "compensation charging")
        : (p < 0 ? (this._t("charge") || "laden") : (this._t("discharge") || "ontladen"));
      const pct = Math.abs(p);
      return fmtInfo(`${start}–${stop} ${mode} ${pct}% ${dayLabel}`, calc(w, slots));
    };
    if (!list.length) return "00:00–23:59 ECO/self-consumption 100% (no planned charge/discharge)";
    const lines = [];
    let firstDay = true;
    for (const [day, ws] of byDay.entries()) {
      const dayLabel = dayFull(day.split(",")[0]);
      if (!firstDay) lines.push(""); // blank line when day changes
      lines.push(`${dayLabel}`);
      firstDay = false;
      ws.sort((a,b)=>String(a.start).localeCompare(String(b.start)));
      const slots = daySlots(day.split(",")[0]);
      let cursor = "00:00";
      for (const w of ws) {
        const s = String(w.start||"00:00").slice(0,5);
        const e = String(w.stop||"00:00").slice(0,5);
        if (s > cursor) lines.push(fmtInfo(`${cursor}–${s} ECO/self-consumption ${dayLabel}`, calc({start:cursor,stop:s,power:0,days:day}, slots)));
        lines.push(fmtW(w, slots, dayLabel));
        cursor = e > cursor ? e : cursor;
      }
      if (cursor < "23:59") lines.push(fmtInfo(`${cursor}–23:59 ECO/self-consumption ${dayLabel}`, calc({start:cursor,stop:"23:59",power:0,days:day}, slots)));
    }
    return lines.join("\n");
  }

  _formatWindowList(windows) {
    const lines = [];
    for (const window of windows || []) {
      const power = Number(window.power) || 0;
      if (!power) continue;
      const mode = this._modeText(
        power < 0 ? (-power <= PAUSE_MAX_PCT ? "pause" : "charge") : "discharge"
      );
      const start = String(window.start || "00:00").slice(0, 5);
      const stop = String(window.stop || "00:00").slice(0, 5);
      lines.push(
        `${start}\u2013${stop} ${mode} ${Math.abs(power)}% ${this._daysToText(
          expandDays(window.days || "all")
        )}`
      );
    }
    return lines.length ? lines.join("\n") : this._t("noDays");
  }

  _compareWindows(current, optimized) {
    const normalize = (window) => ({
      start: String((window && window.start) || "00:00:00").slice(0, 5),
      stop: String((window && window.stop) || "00:00:00").slice(0, 5),
      power: Math.round(Number((window && window.power) || 0)),
      days: [...expandDays((window && window.days) || "none")].sort().join(","),
    });
    const list = (windows) => (windows || []).map(normalize);
    return JSON.stringify(list(current)) !== JSON.stringify(list(optimized));
  }

  // Best-effort estimate with the price entity the card already reads. The
  // cost card has the accurate all-in tariff; this only compares two schedules.
  _estimateCost(windows) {
    const slots = this._priceSlots || [];
    if (!slots.length) return null;
    const now = this._now || new Date();
    // Cost is judged until tomorrow's midnight, not just the current day.
    const limit = new Date(now);
    limit.setDate(limit.getDate() + 1);
    limit.setHours(23, 59, 59, 999);
    let total = 0;
    for (let i = 0; i < slots.length; i++) {
      const slot = slots[i];
      if (slot.t < now) continue;
      if (slot.t > limit) break;
      const next = slots[i + 1];
      const minutes = next ? (next.t - slot.t) / 60000 : this._slot;
      if (!(minutes > 0)) continue;
      const day = DAY_KEYS[weekdayIndex(slot.t)];
      const minute = slot.t.getHours() * 60 + slot.t.getMinutes();
      for (const window of windows || []) {
        const power = Number(window.power) || 0;
        if (!power || !expandDays(window.days || "all").has(day)) continue;
        const start = minutesOf(parseHM(window.start));
        const stop = minutesOf(parseHM(window.stop));
        const inside =
          start < stop
            ? minute >= start && minute < stop
            : minute >= start || minute < stop;
        if (!inside) continue;
        const price = Number(slot.price) || 0;
        const energy =
          (power < 0 ? CHARGE_KW : DISCHARGE_KW) *
          (Math.abs(power) / 100) *
          (minutes / 60);
        total += power < 0 ? energy * (price + BATTERY_COST) : -energy * price;
        break;
      }
    }
    return Math.round(total * 100) / 100;
  }

  _renderModes() {
    const eco = this._state(this._entity("switch", "eco_mode"));
    const ecoOn = !!eco && eco.state === "on";

    const ecoBtn = this.shadowRoot && this.shadowRoot.querySelector("#force_eco");
    if (ecoBtn && !ecoBtn.dataset.busy) {
      const plan = this._state(this._entity("sensor", "plan"));
      const attrs = (plan && plan.attributes) || {};
      const planAvail2 = plan && plan.state && !["unknown","unavailable"].includes(plan.state);
      const manualMode = (attrs.planner_manual_mode) || (planAvail2 ? "auto" : "auto");
      const isManual = manualMode !== "auto";
      const mode = String(attrs.current_mode || attrs.mode || (ecoOn ? "eco" : "idle")).toLowerCase();
      let bg = "#43a047"; let fg = "#fff"; let label = "ECO";
      if (isManual) {
        if (mode === "charge" || mode === "laden") { bg = "#e53935"; fg = "#fff"; }
        if (mode === "compensate") { bg = "#7b1fa2"; fg = "#fff"; }
        if (mode === "compensate" || mode === "compenseren" || mode === "kompensieren") { bg = "#7b1fa2"; fg = "#fff"; }
        else if (mode === "discharge" || mode === "ontladen") { bg = "#43a047"; fg = "#fff"; }
        else if (mode === "eco" || mode === "self_consumption" || ecoOn) { bg = "#1e88e5"; fg = "#fff"; }
        else { bg = ""; fg = ""; }
      }
      ecoBtn.textContent = label;
      ecoBtn.style.background = bg;
      ecoBtn.style.color = fg;
      ecoBtn.disabled = !isManual;
      ecoBtn.style.opacity = isManual ? "1" : "0.65";
      ecoBtn.style.cursor = isManual ? "pointer" : "not-allowed";
      ecoBtn.title = isManual ? `${this._t("currentMode") || "Current mode"}: ${mode}` : (this._t("autoModeShort") || "Automatic mode") + " (" + (this._t("switchToManual") || "switch to manual to change") + ")";
    }
    const mbtn = this.shadowRoot && this.shadowRoot.querySelector("#manual_mode");
    const plan = this._state(this._entity("sensor", "plan"));
    const planAvail2 = plan && plan.state && !["unknown","unavailable"].includes(plan.state);
    const mode = (plan && plan.attributes && plan.attributes.planner_manual_mode) || (planAvail2 ? "auto" : "unknown");
    const selId = this._entity("select", "planner_variant");
    const selState = this._state(selId);
    const selOpt = String((selState && selState.state) || "").toLowerCase();
    const isV2 = selOpt.includes("export") || selOpt === "variant2";
    if (mbtn) {
      mbtn.classList.remove("auto", "permanent", "until_tomorrow");
      mbtn.classList.add(mode);
      if (mode === "permanent") {
        mbtn.textContent = "M";
        mbtn.title = this._t("manualModePermanent");
        mbtn.style.background = "";
        mbtn.style.color = "";
      } else if (mode === "until_tomorrow") {
        mbtn.textContent = "M1";
        mbtn.title = this._t("manualModeUntilTomorrow");
        mbtn.style.background = "";
        mbtn.style.color = "";
      } else {
        mbtn.textContent = isV2 ? "A2 export" : "A1 safety";
        mbtn.title = isV2 ? "Auto V2 (export oriented)" : "Auto V1 (safety optimised)";
        mbtn.style.background = isV2 ? "#b8860b" : "#f2d675"; /* dark yellow / light yellow */
        mbtn.style.color = "#111";
        mbtn.style.minWidth = "92px";
      }
    }
    const copyBtn = this.shadowRoot && this.shadowRoot.querySelector("#copy-today-tomorrow");
    if (copyBtn) copyBtn.style.display = mode !== "auto" ? "" : "none";
    const copyBackBtn = this.shadowRoot && this.shadowRoot.querySelector("#copy-tomorrow-today");
    if (copyBackBtn) copyBackBtn.style.display = mode !== "auto" ? "" : "none";
    this._renderInverterQueue();
  }

  _renderInverterQueue() {
    const el = this.shadowRoot && this.shadowRoot.querySelector("#inverterQueue");
    if (!el) return;
    const plan = this._state(this._entity("sensor", "plan"));
    const rolling = (plan && plan.attributes && plan.attributes.rolling_windows) || [];
    const dayShort = {mon:this._t('dayMonShort')||'Mon',tue:this._t('dayTueShort')||'Tue',wed:this._t('dayWedShort')||'Wed',thu:this._t('dayThuShort')||'Thu',fri:this._t('dayFriShort')||'Fri',sat:this._t('daySatShort')||'Sat',sun:this._t('daySunShort')||'Sun'};
    const fmtDays = (v) => {
      const raw = String(v||'').toLowerCase();
      if (!raw || raw==='all' || raw==='everyday' || raw==='mon-sun') return this._t('everyDay')||raw;
      if (raw==='none' || raw==='off') return this._t('none')||raw;
      return raw.split(',').map(x=>x.trim()).filter(Boolean).map(x=>dayShort[x]||x).join(',');
    };
    const rows = rolling
      .slice(0, 3)
      .map((w, i) => {
        const p = Number(w.power) || 0;
        const mode = p < 0 ? "charge" : p > 0 ? "discharge" : "off";
        const label = mode === "compensate" ? (this._t('compensate')||'Compensate') : mode === "charge" ? (this._t('charge')||'Charge') : mode === "discharge" ? (this._t('discharge')||'Discharge') : (this._t('off') || 'Off');
        const t = `${fmtHM(parseHM(w.start))}–${fmtHM(parseHM(w.stop))}`;
        return `<div class="iq-row">${i + 1}. ${t} ${label}${p ? ` ${Math.abs(p)}%` : ""} (${escapeHtml(fmtDays(w.days || "all"))})</div>`;
      })
      .join("");
    el.innerHTML = `<div class="iq-title">${escapeHtml(this._t("inverterQueueTitle"))}</div>${rows || `<div class="iq-row">${escapeHtml(this._t("inverterQueueEmpty"))}</div>`}`;
  }

  // -- editing -----------------------------------------------------------

  _toggleActive(index) {
    const seg = this._segs[index];
    if (!seg) return;
    seg.enabled = !seg.enabled;
    if (seg.enabled) {
      const key = this._selectedKey();
      if (!seg.days.size) seg.days = new Set([key]);
      // Default to current 15-min block on today tab when activating a blank row.
      if (this._plan === "today" && minutesOf(seg.startHM) === 0 && minutesOf(seg.stopHM) === 60) {
        const now = new Date();
        const m = now.getHours() * 60 + now.getMinutes();
        const start = Math.floor(m / this._slot) * this._slot;
        const stop = clamp(start + this._slot, 0, 1439);
        seg.startHM = timeOf(start);
        seg.stopHM = timeOf(stop === start ? clamp(start + this._slot, start + this._slot, 1439) : stop);
      } else if (minutesOf(seg.startHM) === 0 && minutesOf(seg.stopHM) === 60) {
        // Place newly activated blank window after last active window on this day.
        let lastStop = 0;
        for (let j = 0; j < MAX_WINDOWS; j++) {
          if (j === index) continue;
          const other = this._segs[j];
          if (!other.enabled || !other.days.has(key)) continue;
          lastStop = Math.max(lastStop, minutesOf(other.stopHM));
        }
        const start = clamp(lastStop, 0, DAY_MINUTES - this._slot);
        const stop = clamp(start + this._slot, start + this._slot, DAY_MINUTES);
        seg.startHM = timeOf(start);
        seg.stopHM = timeOf(stop);
      }
    }
    this._dirty = true;
    this._render();
    this._onEdit();
  }

  _toggleMode(index) {
    const seg = this._segs[index];
    if (!seg || (!seg.enabled && seg.mode !== "general")) return;
    const next = MODES[(MODES.indexOf(seg.mode) + 1) % MODES.length];
    seg.mode = next;
    seg.enabled = true;
    if (next === "pause") seg.pct = 1;
    if (!seg.days.size) seg.days = new Set([this._selectedKey()]);
    this._dirty = true;
    this._render();
    this._onEdit();
  }

  _setPct(index) {
    const seg = this._segs[index];
    const row = this._rows[index];
    if (!seg || !row) return;
    seg.pct = clamp(Math.round(Number(row.pctInput.value)) || 0, 1, 100);
    this._dirty = true;
    this._renderRow(index);
    this._onEdit();
  }

  _setStart(index) {
    const seg = this._segs[index];
    const row = this._rows[index];
    if (!seg || !row) return;
    const value = minutesOf(parseHM(row.startInput.value));
    const stop = minutesOf(seg.stopHM);
    const bounds = this._dragBounds(index);
    seg.startHM = timeOf(clamp(value, bounds.lo, Math.min(stop - this._slot, bounds.hi)));
    this._dirty = true;
    this._renderRow(index);
    this._renderBand();
    this._onEdit();
  }

  _setStop(index) {
    const seg = this._segs[index];
    const row = this._rows[index];
    if (!seg || !row) return;
    const value = minutesOf(parseHM(row.stopInput.value));
    const start = minutesOf(seg.startHM);
    const bounds = this._dragBounds(index);
    seg.stopHM = timeOf(clamp(value, Math.max(start + this._slot, bounds.lo), bounds.hi));
    this._dirty = true;
    this._renderRow(index);
    this._renderBand();
    this._onEdit();
  }

  // -- dragging ----------------------------------------------------------

  // How far a handle may move before it hits the neighbouring window on the
  // selected day, so two windows can never overlap.
  _dragBounds(index) {
    const key = this._selectedKey();
    const start = minutesOf(this._segs[index].startHM);
    const stop = minutesOf(this._segs[index].stopHM);
    let lo = 0;
    let hi = DAY_MINUTES;
    for (let j = 0; j < MAX_WINDOWS; j++) {
      if (j === index) continue;
      const other = this._segs[j];
      if (!other.enabled || !other.days.has(key)) continue;
      const otherStart = minutesOf(other.startHM);
      const otherStop = minutesOf(other.stopHM);
      if (otherStop <= start) lo = Math.max(lo, otherStop);
      if (otherStart >= stop) hi = Math.min(hi, otherStart);
    }
    if (hi < start + this._slot) hi = start + this._slot;
    if (lo > stop - this._slot) lo = stop - this._slot;
    return { lo, hi };
  }

  _startDragShared(event, planKey) {
    this._withPlan(planKey, () => {
      const handle = event.target.closest('.handle');
      const bar = event.target.closest('.bar');
      if (!handle || !bar) return;
      const index = Number(bar.dataset.index);
      if (!Number.isFinite(index)) return;
      const seg = this._segs[index];
      if (!seg || !seg.enabled || !seg.days.has(this._selectedKey())) return;
      event.preventDefault();
      this._drag = {
        index,
        which: handle.classList.contains('left') ? 'left' : 'right',
        plan: planKey,
        bar,
      };
      bar.classList.add('dragging');
      window.addEventListener('pointermove', this._onPointerMove);
      window.addEventListener('pointerup', this._onPointerUp);
      window.addEventListener('pointercancel', this._onPointerUp);
    });
  }

  _startDrag(event, index) {
    const handle = event.target.closest(".handle");
    if (!handle) return;
    const seg = this._segs[index];
    if (!seg || !seg.enabled || !seg.days.has(this._selectedKey())) return;
    event.preventDefault();
    this._drag = {
      index,
      which: handle.classList.contains("left") ? "left" : "right",
      plan: this._plan,
    };
    window.addEventListener("pointermove", this._onPointerMove);
    window.addEventListener("pointerup", this._onPointerUp);
    window.addEventListener("pointercancel", this._onPointerUp);
  }

  _onPointerMove(event) {
    if (!this._drag) return;
    this._withPlan(this._drag.plan || this._plan, () => {
      const { index, which } = this._drag;
      const seg = this._segs[index];
      const row = this._rows[index];
      if (!seg || !row) return;
      const track = (this._plans[this._plan] && this._plans[this._plan].sharedTrackEl) || row.track;
      const rect = track.getBoundingClientRect();
      if (rect.width <= 0) return;
      const ratio = clamp((event.clientX - rect.left) / rect.width, 0, 1);
      const raw = Math.round((ratio * DAY_MINUTES) / this._slot) * this._slot;
      const bounds = this._dragBounds(index);
      const start = minutesOf(seg.startHM);
      const stop = minutesOf(seg.stopHM);
      if (which === "left") {
        seg.startHM = timeOf(clamp(raw, bounds.lo, stop - this._slot));
      } else {
        seg.stopHM = timeOf(clamp(raw, start + this._slot, bounds.hi));
      }
      this._dirty = true;
      this._renderRow(index);
      this._renderBand();
      this._onEdit();
    });
  }

  _onPointerUp() {
    const drag = this._drag;
    if (drag && drag.bar) drag.bar.classList.remove('dragging');
    this._drag = null;
    window.removeEventListener("pointermove", this._onPointerMove);
    window.removeEventListener("pointerup", this._onPointerUp);
    window.removeEventListener("pointercancel", this._onPointerUp);
    if (drag && drag.plan === "tomorrow") this._stageTomorrow();
    if (drag) {
      this._forecastSocAt = 0;
      void this._loadExpectedSoc();
    }
  }

  // -- actions -----------------------------------------------------------

  // Always four windows, in the inverter's own order, so a window keeps its
  // number even when the rows are reordered on screen.
  _collectWindows() {
    const windows = [];
    for (let i = 0; i < MAX_WINDOWS; i++) {
      const seg = this._segs[i];
      const days = DAY_KEYS.filter((key) => seg.days.has(key));
      if (seg.enabled && days.length) {
        windows.push({
          start: `${fmtHM(seg.startHM)}:00`,
          stop: `${fmtHM(seg.stopHM)}:00`,
          // Dynamic power is owned by the regulator, so never send a fixed
          // charge value for it; the next minute re-arms the window.
          power:
            seg.dynamic || seg.mode === "general"
              ? 0
              : seg.mode === "discharge"
                ? seg.pct
                : -seg.pct,
          days: days.join(","),
        });
      } else {
        windows.push({ start: "00:00:00", stop: "00:00:00", power: 0, days: "none" });
      }
    }
    return windows;
  }

  _read() {
    this._dirty = false;
    this._callService("button", "press", {
      entity_id: this._entity("button", "read_from_inverter"),
    }).catch((err) => this._showError(err));
  }

  _openRemoveModal() {
    if (this._removeModalEl) this._removeModalEl.classList.add("show");
  }

  _closeRemoveModal() {
    if (this._removeModalEl) this._removeModalEl.classList.remove("show");
  }

  async _confirmRemove() {
    const scope = (this.shadowRoot && this.shadowRoot.querySelector('#removeScope') && this.shadowRoot.querySelector('#removeScope').value) || 'all';
    const today = scope === 'all' || scope === 'today';
    const tomorrow = scope === 'all' || scope === 'tomorrow';
    const inverter = scope === 'all' || scope === 'inverter';
    this._closeRemoveModal();

    this._setApplyStatus("Wait a moment...");
    if (today || tomorrow) {
      this._dirty = true;
      const planState = this._state(this._entity("sensor", "plan"));
      if (today) this._todaySig = JSON.stringify((planState && planState.attributes && planState.attributes.windows) || []);
      if (tomorrow) this._tomorrowSig = JSON.stringify(((planState && planState.attributes && planState.attributes.tomorrow) || {}).windows || []);
      for (const key of ["today", "tomorrow"]) {
        if ((key === "today" && !today) || (key === "tomorrow" && !tomorrow)) continue;
        this._withPlan(key, () => {
          this._segs = [];
          for (let i = 0; i < MAX_WINDOWS; i++) this._segs.push(this._blankSeg(i));
          this._render();
        });
      }
      this._forecastSocAt = 0;
      void this._loadExpectedSoc();
    }

    try {
      if (today || tomorrow) {
        await this._callService("goodwe_tou", "clear_plan_schemes", { today, tomorrow });
      }
      if (inverter) {
        const empty = Array.from({ length: 4 }, () => ({ start: "00:00:00", stop: "00:00:00", power: 0, days: "none" }));
        await this._callService("goodwe_tou", "set_windows", {
          windows: empty,
          reason: "Remove schema (inverter)",
          update_plan: false,
        });
      }
      if (today || tomorrow) {
        this._dirty = false;
        if (today) this._todaySig = "";
        if (tomorrow) this._tomorrowSig = "";
      }
      this._setApplyStatus("OK");
      setTimeout(() => this._setApplyStatus(""), 3000);
    } catch (err) {
      this._dirty = false;
      this._setApplyStatus("");
      this._showError(err);
    }
  }

  _onEdit() {
    if (this._plan === "tomorrow") {
      if (!this._drag) this._stageTomorrow();
    } else {
      this._notifyCostCard();
    }
    if (!this._drag) {
      this._forecastSocAt = 0;
      void this._loadExpectedSoc();
    }
    this._renderCompare();
  }

  _ensureManualForTomorrowEdit() {
    const plan = this._state(this._entity("sensor", "plan"));
    const planAvail2 = plan && plan.state && !["unknown","unavailable"].includes(plan.state);
    const mode = (plan && plan.attributes && plan.attributes.planner_manual_mode) || (planAvail2 ? "auto" : "unknown");
    if (mode === "permanent" || mode === "until_tomorrow") return;
    this._callService("goodwe_tou", "set_planner_manual_mode", { mode: "until_tomorrow" }).catch((err) => this._showError(err));
  }

  // Tomorrow can only be staged: the inverter has one four-window bank and the
  // validated 23:59 write puts this staged plan into it.
  _stageTomorrow() {
    const windows = this._withPlan("tomorrow", () => this._collectWindows());
    this._tomorrowSig = JSON.stringify(windows);
    this._callService("goodwe_tou", "stage_tomorrow", {
      windows,
      reason: this._summaryTomorrow || "",
    }).catch((err) => this._showError(err));
    this._ensureManualForTomorrowEdit();
  }

  // The cost card compares the predicted cost of the schedule before and after
  // an edit. The planner keeps its edits in memory until "Toepassen", so the
  // window entities alone cannot show that; this event carries them live.
  _notifyCostCard() {
    try {
      window.dispatchEvent(
        new CustomEvent("goodwe-tou-windows-changed", {
          detail: { windows: this._collectWindows() },
        })
      );
    } catch (_err) {
      // Without CustomEvent the cost card simply follows the entities.
    }
  }

  async _forceEco() {
    const btn = this.shadowRoot && this.shadowRoot.querySelector('#force_eco');
    const entity = this._entity('switch', 'eco_mode');
    const plan = this._state(this._entity("sensor", "plan"));
    const attrs = (plan && plan.attributes) || {};
    const planAvail2 = plan && plan.state && !["unknown","unavailable"].includes(plan.state);
    const manualMode = (attrs.planner_manual_mode) || (planAvail2 ? "auto" : "auto");
    if (manualMode === "auto") return;
    if (btn) { btn.dataset.busy = '1'; btn.textContent = 'ECO'; btn.style.background = '#1e88e5'; btn.style.color = '#fff'; }
    try {
      await this._callService('switch', 'turn_on', { entity_id: entity });
    } catch (err) {
      if (btn) { btn.dataset.busy = ''; btn.textContent = 'X ECO'; btn.style.background = '#e53935'; btn.style.color = '#fff'; }
      this._showError(err);
      return;
    }
    for (let i = 0; i < 3; i++) {
      await new Promise(r => setTimeout(r, 1000));
      const st = this._state(entity);
      if (st && st.state === 'on') {
        if (btn) { btn.dataset.busy = ''; btn.textContent = 'ECO'; btn.style.background = '#43a047'; btn.style.color = '#fff'; }
        return;
      }
      if (i < 2) {
        try { await this._callService('switch', 'turn_on', { entity_id: entity }); } catch (_) {}
      }
    }
    if (btn) { btn.dataset.busy = ''; btn.textContent = 'X ECO'; btn.style.background = '#e53935'; btn.style.color = '#fff'; }
  }

  _calc(scope) {
    const st0 = this.shadowRoot && this.shadowRoot.querySelector('#applyStatus');
    if (st0) { st0.style.display='block'; st0.style.padding='8px'; st0.style.background='#607d8b'; st0.style.color='#fff'; st0.style.borderRadius='6px'; st0.textContent = (this._t('calcBusy') || '⏳ Herberekening bezig...'); }
    this._setApplyStatus(this._t('calcBusy') || '⏳ Herberekening bezig...');
    const data = {
      export_min_spread: this._spreadCt / 100,
      battery_cost: this._batteryCostCt / 100,
      rte: this._rtePct / 100,
    };
    if (scope === 'today' || scope === 'tomorrow' || scope === 'both') data.scope = scope;
    if (scope === 'tomorrow' && this._expectedEndSoc && Number.isFinite(Number(this._expectedEndSoc.today))) {
      data.soc_start = Number(this._expectedEndSoc.today);
    }
    const priceRef = this._tomorrowPriceDate || (() => { const v=this.shadowRoot?.querySelector('#tomorrow_price_date')?.value?.trim()||''; const m=v.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})$/); if(!m) return null; const a=+m[1],b=+m[2],y=m[3]; const dd=a>12?a:(b>12?b:a); const mm=a>12?b:(b>12?a:b); return `${y}-${String(mm).padStart(2,'0')}-${String(dd).padStart(2,'0')}`; })();
    if (priceRef) data.price_reference_date = priceRef;
    let loadProfile = (Array.isArray(this._manualTomorrowLoadKw) && this._manualTomorrowLoadKw.length === 96)
      ? this._manualTomorrowLoadKw.map((v) => Number(v) || 0)
      : null;
    if (!loadProfile) {
      const prof = this._state(this._config.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`);
      const arr = prof && prof.attributes && prof.attributes.load;
      if (Array.isArray(arr) && arr.length === 96) loadProfile = arr.map((v) => Number(v) || 0);
    }
    if (loadProfile) data.load_profile = loadProfile;
    if (!this._manualTomorrowLoadKw) {
      const loadRef = this._tomorrowTempDate || (() => { const v=this.shadowRoot?.querySelector('#tomorrow_temp_date')?.value?.trim()||''; const m=v.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})$/); if(!m) return null; const a=+m[1],b=+m[2],y=m[3]; const dd=a>12?a:(b>12?b:a); const mm=a>12?b:(b>12?a:b); return `${y}-${String(mm).padStart(2,'0')}-${String(dd).padStart(2,'0')}`; })() || priceRef;
      if (loadRef) data.load_reference_date = loadRef;
    }
    const pvRef = this._tomorrowWeatherDate || (() => { const v=this.shadowRoot?.querySelector('#tomorrow_weather_date')?.value?.trim()||''; const m=v.match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})$/); if(!m) return null; const a=+m[1],b=+m[2],y=m[3]; const dd=a>12?a:(b>12?b:a); const mm=a>12?b:(b>12?a:b); return `${y}-${String(mm).padStart(2,'0')}-${String(dd).padStart(2,'0')}`; })();
    if (pvRef) data.pv_reference_date = pvRef;
    this._callServiceWithResponse("goodwe_tou", "calculate_cheapest_hours", data)
      .then((response) => {
        const windows = (response && response.windows) || [];
        const tomorrow = (response && response.tomorrow) || {};
        const tomorrowWindows = tomorrow.windows || [];
        const prevOpt = this._optimized || {};
        if (scope !== "tomorrow") {
          this._reasonsToday = (response && response.reasons) || [];
          this._notesToday = (response && response.notes) || [];
          this._summary = (response && response.summary) || "";
        }
        this._reasonsTomorrow = (tomorrow && tomorrow.reasons) || [];
        this._notesTomorrow = (tomorrow && tomorrow.notes) || [];
        this._reasons = this._plan === 'tomorrow' ? this._reasonsTomorrow : this._reasonsToday;
        this._notes = this._plan === 'tomorrow' ? this._notesTomorrow : this._notesToday;
        if (scope === "tomorrow") {
          this._summaryTomorrow = tomorrow.summary || this._summaryTomorrow || "";
        } else {
          this._summaryTomorrow = tomorrow.summary || "";
        }
        this._savePlanSnapshot();
        // Keep both columns for the comparison before the calculated plan replaces
        // the editable rows. With no windows those rows go off and the hint says
        // self-consumption covers the whole day.
        this._currentWindows = this._currentBothWindows();
        this._optimized = {
          windows: scope === "tomorrow" ? (prevOpt.windows || this._withPlan("today", () => this._collectWindows())) : windows,
          tomorrow: { windows: tomorrowWindows }
        };
        const optimum = windows.concat(tomorrowWindows);
        this._differs = this._compareWindows(this._currentWindows, optimum);
        this._reason = "";
        this._costCurrent = this._estimateCost(this._currentWindows);
        this._costOptimal = this._estimateCost(optimum);
        if (scope !== "tomorrow") this._withPlan("today", () => this._applyPlan(windows));
        this._withPlan("tomorrow", () => this._applyPlan(tomorrowWindows));
        this._dirty = true;
        this._forecastSocAt = 0;
        this._renderBoth();
        void this._loadExpectedSoc(true);
        // Auto-preview calculated result so the graph visibly changes.
        this._applyStep = 0;
        this._applyOptimized();
        const nToday = windows.length;
        const nTom = tomorrowWindows.length;
        const msg = (scope === 'tomorrow'
          ? `Morgen berekend: ${nTom} venster(s)`
          : `Planning berekend: vandaag ${nToday}, morgen ${nTom}`) + (priceRef ? ` [prijsref ${priceRef}]` : '') + ' (preview getoond)';
        this._setApplyStatus(msg);
        const st = this.shadowRoot && this.shadowRoot.querySelector('#applyStatus');
        if (st) { st.style.display='block'; st.style.padding='8px'; st.style.background='var(--secondary-background-color, rgba(128,128,128,0.15))'; st.style.color='var(--primary-text-color)'; st.style.borderRadius='6px'; }
        ['tomorrow_optimize','tomorrow_optimize_manual'].forEach(id=>{ const b=this.shadowRoot&&this.shadowRoot.querySelector('#'+id); if(b){b.style.background=''; b.style.color=''; b.style.borderColor='';}});
        this._tomorrowNeedsOptimize = false;
      })
      .catch((err) => this._showError(err));
  }

  _currentBothWindows() {
    return this._withPlan("today", () => this._collectWindows()).concat(
      this._withPlan("tomorrow", () => this._collectWindows())
    );
  }

  _renderBoth() {
    for (const key of ["today", "tomorrow"]) {
      this._withPlan(key, () => this._render());
    }
  }

  _applyPlan(windows) {
    const dynamicIndex = this._segs.findIndex((seg) => seg.dynamic);
    this._segs.forEach((seg, index) => {
      if (index === dynamicIndex) return;
      seg.enabled = false;
      seg.mode = "charge";
      seg.pct = 100;
      seg.days = new Set();
    });
    windows.slice(0, MAX_WINDOWS).forEach((window, index) => {
      if (index === dynamicIndex) return;
      const seg = this._segs[index];
      if (!seg) return;
      seg.startHM = parseHM(window.start);
      seg.stopHM = parseHM(window.stop);
      const power = Number(window.power) || 0;
      if (power < 0) {
        seg.mode = -power <= PAUSE_MAX_PCT ? "pause" : "charge";
        seg.pct = clamp(Math.round(-power), 1, 100);
        seg.enabled = true;
      } else if (power > 0) {
        seg.mode = "discharge";
        seg.pct = clamp(Math.round(power), 1, 100);
        seg.enabled = true;
      }
      seg.days = expandDays(window.days || "all");
    });
    this._onEdit();
  }

  _overlapError(windows) {
    const active = [];
    for (let i = 0; i < windows.length; i++) {
      const w = windows[i];
      const power = Number(w.power) || 0;
      if (!power) continue;
      const days = expandDays(w.days || "all");
      const start = minutesOf(parseHM(String(w.start).slice(0,5)));
      const stop = minutesOf(parseHM(String(w.stop).slice(0,5)));
      if (stop <= start) return `Window ${i+1}: end must be after start`;
      for (const d of days) active.push({d,start,stop,i});
    }
    for (let a=0;a<active.length;a++) for (let b=a+1;b<active.length;b++) {
      const x=active[a], y=active[b];
      if (x.d!==y.d) continue;
      if (x.start < y.stop && y.start < x.stop) return `Overlapping windows on ${x.d}: ${x.i+1} and ${y.i+1}`;
    }
    return null;
  }

  _apply() {
    const todayWindows = this._withPlan("today", () => this._collectWindows());
    const tomorrowWindows = this._withPlan("tomorrow", () => this._collectWindows());
    const windows = todayWindows.concat(tomorrowWindows);
    const overlap = this._overlapError(windows);
    if (overlap) { this._showError(overlap); return; }
    const reason = this._reason.trim();
    // Carry the calculation and the user's reason into the activity log, so a
    // hand-edited schedule explains itself just like the auto-replan path.
    const parts = [this._summary];
    if (reason) parts.push(`${this._t("reason")}: ${reason}`);
    const logged = parts.filter(Boolean).join(" | ");
    const data = logged ? { windows, reason: logged } : { windows };
    this._applyChecks("");
    this._setApplyStatus("Schrijven naar omvormer...");
    (tomorrowWindows.length ? this._callService("goodwe_tou", "stage_tomorrow", { windows: tomorrowWindows, reason: logged }) : Promise.resolve())
      .then(() => this._callService("goodwe_tou", "set_windows", data))
      .then(async () => {
        this._setApplyStatus("Lezen van omvormer...");
        await this._callService("button", "press", {entity_id: this._entity("button", "read_from_inverter")});
        this._currentWindows = windows;
        this._dirty = false;
        this._applyChecks("✓ ✓ ✓");
        this._setApplyStatus("OK");
        this._forecastSocAt = 0;
        void this._loadExpectedSoc();
        setTimeout(()=>this._setApplyStatus(""), 3000);
      })
      .catch((err) => {
        this._applyChecks("");
        this._setApplyStatus("");
        this._showError(err);
      });
  }

  _todoKey() { return 'goodwe_tou_todo_history_v1'; }
  _loadTodoHistory() {
    try { return JSON.parse(localStorage.getItem(this._todoKey()) || '[]'); } catch { return []; }
  }
  _saveTodoHistory(items) {
    try { localStorage.setItem(this._todoKey(), JSON.stringify((items||[]).slice(0, 200))); } catch {}
  }
  _formatLongDateTime(d) {
    const dt = d instanceof Date ? d : new Date(d);
    const locale = this._hass?.locale?.language || this._hass?.language || undefined;
    const tz = this._hass?.config?.time_zone || undefined;
    try {
      return new Intl.DateTimeFormat(locale, { timeZone: tz, weekday:'long', year:'numeric', month:'long', day:'numeric', hour:'2-digit', minute:'2-digit' }).format(dt);
    } catch {
      return dt.toLocaleString();
    }
  }
  _windowSummary(w) {
    const start = w.start || '?'; const stop = w.stop || '?'; const mode = w.mode || (Number(w.power||0)<0?'charge':Number(w.power||0)>0?'discharge':'off');
    const p = w.power ?? 0; return `${start}-${stop} ${mode} ${p}%`;
  }
  _pushTodoHistory(entry) {
    const items = this._loadTodoHistory();
    items.unshift(entry);
    // keep 7 days
    const cutoff = Date.now() - 7*24*3600*1000;
    const pruned = items.filter(it => new Date(it.ts||0).getTime() >= cutoff).slice(0, 200);
    this._saveTodoHistory(pruned);
    this._renderTodoList();
  }
  _renderTodoList() {
    const el = this.shadowRoot?.querySelector('#todoList');
    if (!el) return;
    const todayWindows = this._withPlan ? this._withPlan('today', () => this._collectWindows()).slice(0,4) : [];
    const tomorrowWindows = this._withPlan ? this._withPlan('tomorrow', () => this._collectWindows()).slice(0,4) : [];
    const now = new Date();
    const pending = todayWindows.concat(tomorrowWindows);
    const history = this._loadTodoHistory();
    const cutoff = Date.now() - 7*24*3600*1000;
    const recent = history.filter(it => new Date(it.ts||0).getTime() >= cutoff);
    const fmt = (it) => {
      const when = this._formatLongDateTime(it.ts);
      const wins = (it.windows||[]).map(w=>this._windowSummary(w)).join(' | ') || '-';
      const mode = it.mode ? ` [${it.mode}]` : '';
      return `<div class="todo-meta">${when}${mode}</div><div>${wins}</div>`;
    };
    const pendingHtml = pending.length ? `<div class="todo-item"><div class="todo-meta">${this._formatLongDateTime(now)} [pending]</div><div>${pending.map(w=>this._windowSummary(w)).join(' | ')}</div></div>` : `<div class="todo-item"><div class="todo-meta">${this._formatLongDateTime(now)}</div><div>-</div></div>`;
    const histHtml = recent.map(it => `<div class="todo-item todo-old">${fmt(it)}</div>`).join('');
    el.innerHTML = `<h4>Todo / inverter-instellingen</h4>${pendingHtml}${histHtml ? `<h4 style="margin-top:8px">Historie (7 dagen)</h4>${histHtml}` : ''}`;
  }

  async _applyToday() {
    const mode = this.shadowRoot?.querySelector('#apply_mode')?.value || 'm1';
    const prev = this.shadowRoot?.querySelector('#apply_today')?.textContent || '';
    const btn = this.shadowRoot?.querySelector('#apply_today');
    try {
      this._applying = true;
      if (btn) { btn.disabled = true; btn.textContent = this._t('applying') || 'Applying...'; }
      await this._callService('goodwe_tou', 'set_planner_manual_mode', { mode });
      if (mode === 'preview') {
        this._setApplyStatus('Preview mode: no write');
        return;
      }
      const todayWindows = this._withPlan('today', () => this._collectWindows()).slice(0, 4);
      const tomorrowWindows = this._withPlan('tomorrow', () => this._collectWindows()).slice(0, 4);
      const reason = this._t('appliedOptimum') || 'apply today';
      // Write in blocks of max 4 windows.
      if (tomorrowWindows.length) {
        await this._callService('goodwe_tou', 'stage_tomorrow', { windows: tomorrowWindows, reason });
      }
      await this._callService('goodwe_tou', 'set_windows', { windows: todayWindows.concat(tomorrowWindows), reason });
      this._pushTodoHistory({ ts: new Date().toISOString(), mode, windows: todayWindows.concat(tomorrowWindows), scope: 'today+tomorrow' });
      this._setApplyStatus('OK');
      setTimeout(() => this._setApplyStatus(''), 2000);
    } catch (err) {
      this._showError(err);
    } finally {
      this._applying = false;
      if (btn) { btn.disabled = false; btn.textContent = prev || (this._t('applyToday') || 'Apply today'); }
    }
  }

  async _applyOptimized() {
    const opt = this.shadowRoot && this.shadowRoot.querySelector("#apply_opt");
    const step = this._applyStep || 0; // 0=show,1=apply,2=restore

    if (step === 0) {
      // Show scheme (preview only); calculate first if needed.
      if (!this._optimized) { this._calc(this._plan); return; }
      this._savedScheme = {
        today: this._withPlan("today", () => this._collectWindows()),
        tomorrow: this._withPlan("tomorrow", () => this._collectWindows()),
      };
      const windows = this._optimized.windows || [];
      const tomorrowWindows = (this._optimized.tomorrow && this._optimized.tomorrow.windows) || [];
      this._withPlan("today", () => this._applyPlan(windows));
      this._withPlan("tomorrow", () => this._applyPlan(tomorrowWindows));
      this._dirty = true;
      this._applyStep = 1;
      if (opt) { opt.textContent = this._t("applyOpt") || "Apply scheme"; opt.disabled = this._writeBlocked(); opt.style.display = ""; }
      const wb=this.shadowRoot&&this.shadowRoot.querySelector("#apply"); if(wb){wb.classList.add("primary"); wb.disabled=this._writeBlocked();}
      this._renderBoth();
      void this._loadExpectedSoc(true);
      return;
    }

    if (step === 2) {
      // Restore scheme
      const saved = this._savedScheme || {today:[], tomorrow:[]};
      this._applying = true;
      this._setApplyStatus(this._t("applying"));
      if (opt) { opt.textContent = this._t("applying"); opt.disabled = true; }
      try {
        await this._callService("goodwe_tou", "set_windows", { windows: (saved.today||[]).concat(saved.tomorrow||[]), reason: "restore scheme" });
        this._withPlan("today", () => this._applyPlan(saved.today || []));
        this._withPlan("tomorrow", () => this._applyPlan(saved.tomorrow || []));
        this._applyStep = 0;
        this._dirty = false;
        this._renderBoth();
        void this._loadExpectedSoc(true);
        this._setApplyStatus("OK");
        setTimeout(() => this._setApplyStatus(""), 2000);
      } catch (err) {
        this._showError(err);
      } finally {
        this._applying = false;
        if (opt) { opt.textContent = this._t("showScheme") || "Show scheme"; opt.disabled = this._writeBlocked(); }
      }
      return;
    }

    // step === 1: Apply scheme
    const hasOptimized = !!this._optimized;
    const mode = this.shadowRoot?.querySelector('#apply_mode')?.value || 'm1';
    const windows = hasOptimized
      ? (this._optimized.windows || [])
      : this._withPlan("today", () => this._collectWindows());
    const tomorrowWindows = hasOptimized
      ? ((this._optimized.tomorrow && this._optimized.tomorrow.windows) || [])
      : this._withPlan("tomorrow", () => this._collectWindows());
    const allWindows = windows.slice(0,4).concat(tomorrowWindows.slice(0,4));
    const logged = [this._summary, this._t("appliedOptimum")]
      .filter(Boolean)
      .join(" | ");
    const prev = opt ? opt.textContent : "";
    this._applying = true;
    this._applyChecks("");
    this._setApplyStatus(this._t("applying"));
    if (opt) { opt.classList.remove("primary"); opt.textContent = this._t("applying"); opt.disabled = true; }
    try {
      await this._callService("goodwe_tou", "set_planner_manual_mode", { mode });
      if (mode === "preview") {
        this._setApplyStatus("Preview mode: no write");
        this._applyStep = 2;
        if (opt) { opt.textContent = this._t("restore") || "Restore"; opt.disabled = false; }
        return;
      }
      if (tomorrowWindows.length) {
        await this._callService("goodwe_tou", "stage_tomorrow", { windows: tomorrowWindows.slice(0,4), reason: logged });
      }
      await this._callService("goodwe_tou", "set_windows", { windows: allWindows, reason: logged });
      this._setApplyStatus(this._t("validating"));
      if (opt) opt.textContent = this._t("validating");
      await this._callService("button", "press", { entity_id: this._entity("button", "read_from_inverter") });
      this._withPlan("today", () => this._applyPlan(windows));
      this._withPlan("tomorrow", () => this._applyPlan(tomorrowWindows));
      this._currentWindows = allWindows;
      this._differs = false;
      this._reason = "";
      this._dirty = false;
      this._optApplied = true;
      this._applying = false;
      this._applyStep = 2;
      this._pushTodoHistory({ ts: new Date().toISOString(), mode, windows: allWindows, scope: 'today+tomorrow' });
      this._renderBoth();
      if (opt) { opt.textContent = this._t("restoreScheme") || "Restore scheme"; opt.disabled = this._writeBlocked(); opt.style.display = ""; }
      this._applyChecks("✓ ✓ ✓");
      this._setApplyStatus("OK");
      setTimeout(() => this._setApplyStatus(""), 3000);
    } catch (err) {
      this._applying = false;
      this._applyChecks("");
      this._setApplyStatus("");
      if (opt) { opt.textContent = prev || this._t("applyOpt"); opt.disabled = this._writeBlocked(); opt.style.display = ""; }
      this._showError(err);
      return;
    }
  }

  _askReason() {
    if (!this._reasonModalEl || !this._reasonModalInputEl) return;
    this._reasonModalInputEl.value = "";
    this._reasonModalEl.classList.add("show");
    this._reasonModalInputEl.focus();
  }

  _closeReasonModal() {
    if (this._reasonModalEl) this._reasonModalEl.classList.remove("show");
  }

  async _saveReasonModal() {
    const reason = (this._reasonModalInputEl && this._reasonModalInputEl.value || "").trim();
    this._closeReasonModal();
    if (!reason) return;
    try {
      await this._callService("goodwe_tou", "log_reason", { reason });
    } catch (err) {
      this._showError(err);
    }
  }

  _openAddSchemeModal(planKey, startMin) {
    if (!this._addSchemeModalEl) return;
    this._addSchemePending = { planKey, startMin };
    if (this._addSchemeTimeEl) this._addSchemeTimeEl.textContent = fmtHM(timeOf(startMin));
    if (this._addSchemeDurEl) this._addSchemeDurEl.value = "60";
    this._addSchemeModalEl.classList.add("show");
  }

  _closeAddSchemeModal() {
    this._addSchemePending = null;
    if (this._addSchemeModalEl) this._addSchemeModalEl.classList.remove("show");
  }

  _saveAddSchemeModal() {
    const pending = this._addSchemePending;
    if (!pending) return;
    const mode = (this.shadowRoot.querySelector('input[name="addSchemeMode"]:checked') || {}).value || "charge";
    const dur = clamp(Math.round(Number(this._addSchemeDurEl && this._addSchemeDurEl.value) / this._slot) * this._slot, this._slot, DAY_MINUTES);
    this._closeAddSchemeModal();
    this._withPlan(pending.planKey, () => this._addSchemeAt(mode, pending.startMin, dur));
  }

  _applyChecks(text) {
    const el = this.shadowRoot && this.shadowRoot.querySelector("#applyChecks");
    if (!el) return;
    el.textContent = text;
    clearTimeout(this._applyChecksTimer);
    if (text) {
      this._applyChecksTimer = setTimeout(() => {
        el.textContent = "";
      }, 8000);
    }
  }

  _setApplyStatus(text) {
    const el = this.shadowRoot && this.shadowRoot.querySelector("#applyStatus");
    if (!el) return;
    const wait = typeof text === "string" && text.toLowerCase().includes("wait");
    el.textContent = wait && !text.includes("(!)") ? `(!) ${text}` : text;
    el.classList.toggle("show", !!text);
    el.classList.toggle("wait", wait);
  }

  _callService(domain, service, data) {
    if (!this._hass) return Promise.resolve();
    return this._hass.callService(domain, service, data);
  }

  async _callServiceWithResponse(domain, service, data) {
    const hass = this._hass;
    if (!hass) throw new Error(this._t("haUnavailable"));
    if (typeof hass.callWS === "function") {
      const result = await hass.callWS({
        type: "call_service",
        domain,
        service,
        service_data: data,
        return_response: true,
      });
      return result && result.response !== undefined ? result.response : result;
    }
    const result = await hass.callService(domain, service, data, undefined, true, true);
    return result && result.response !== undefined ? result.response : result;
  }

  _findOutdoorTempEntity() {
    const cfgTemp = this._config?.temperature_entity || this._config?.temp_entity || this._config?.outdoor_temperature_entity;
    const candidates = [cfgTemp, 'sensor.buitentemperatuur','sensor.outdoor_temperature','sensor.bresser_temperature','sensor.gw1100a_outdoor_temperature','sensor.bresser_7in1_33868_temperature'].filter(Boolean);
    const states = (this._hass && this._hass.states) || {};
    for (const id of candidates) {
      const s = states[id];
      if (s && !['unknown','unavailable'].includes(s.state) && Number.isFinite(Number(s.state))) return id;
    }
    // Fallback: pick a numeric outdoor/buiten/bresser temperature sensor.
    for (const s of Object.values(states)) {
      const id = String(s.entity_id || '');
      if (!id.startsWith('sensor.')) continue;
      if (!/(buiten|outdoor|bresser).*(temp|temperature)|temperature.*(buiten|outdoor|bresser)/i.test(id)) continue;
      if (!Number.isFinite(Number(s.state))) continue;
      return id;
    }
    return null;
  }

  async _findSameTempDay(targetTemp) {
    const tempEntity = this._findOutdoorTempEntity();
    if (!tempEntity) return null;
    const end = new Date(); end.setHours(0,0,0,0);
    // Prefer long-term statistics (years of history). Fall back to 30-day state history.
    try {
      const start = new Date('2015-01-01T00:00:00Z');
      const stat = await this._hass.callWS({ type: 'recorder/statistics_during_period', start_time: start.toISOString(), end_time: end.toISOString(), statistic_ids: [tempEntity], period: 'day', types: ['mean'] });
      const rows = (stat && stat[tempEntity]) || [];
      let best=null, bestDiff=Infinity;
      for (const r of rows) {
        const mean = Number(r.mean);
        if (!Number.isFinite(mean)) continue;
        const ts = typeof r.start === 'number' ? (r.start > 1e12 ? r.start : r.start * 1000) : r.start;
        const day = localIsoDate(new Date(ts));
        if (!day || day === 'NaN-aN-aN') continue;
        const diff = Math.abs(mean - targetTemp);
        if (diff < bestDiff) { bestDiff = diff; best = { day, mean, diff }; }
      }
      if (best) return best;
    } catch (_e) { /* fall back below */ }
    const start = new Date(end); start.setDate(start.getDate()-30);
    const res = await this._hass.callApi('GET', `history/period/${start.toISOString()}?filter_entity_id=${encodeURIComponent(tempEntity)}&end_time=${encodeURIComponent(end.toISOString())}&minimal_response&no_attributes`);
    const rows = Array.isArray(res)&&Array.isArray(res[0])?res[0]:[];
    const byDay = new Map();
    for (const r of rows){ const t=new Date(r.last_changed||r.last_updated||0); const v=Number(r.state); if(!Number.isFinite(v)||Number.isNaN(t.getTime())) continue; const k=localIsoDate(t); const o=byDay.get(k)||{sum:0,n:0}; o.sum+=v; o.n++; byDay.set(k,o); }
    let best=null, bestDiff=Infinity;
    for (const [day,o] of byDay.entries()){ if(o.n<6) continue; const mean=o.sum/o.n; const diff=Math.abs(mean-targetTemp); if(diff<bestDiff){bestDiff=diff; best={day,mean,diff};}}
    return best;
  }

  _weatherEntity() {
    const cfg = this._config?.weather_entity;
    if (cfg && this._state && this._state(cfg)) return cfg;
    for (const id of ['weather.forecast_home', 'weather.home']) {
      if (this._state && this._state(id)) return id;
    }
    const any = Object.values((this._hass && this._hass.states) || {}).find((s) => String(s.entity_id||'').startsWith('weather.'));
    return (any && any.entity_id) || cfg || 'weather.forecast_home';
  }

  _pvPowerEntities() {
    const cfg = this._config?.pv_power_entities || this._config?.pv_power_entity || this._config?.pv_entity;
    const list = Array.isArray(cfg) ? cfg : (cfg ? [cfg] : []);
    const out = [];
    const add = (id) => { if (id && !out.includes(id) && this._state && this._state(id)) out.push(id); };
    list.forEach(add);
    if (!out.length) {
      // Prefer energy-dashboard PV production entities (combined, no double count).
      const dashboard = ['sensor.envoy_122017039973_lifetime_energy_production','sensor.total_pv_generation','sensor.solaredge_lifetime_energy'];
      const hasDashboard = dashboard.some((id) => this._state && this._state(id));
      if (hasDashboard) {
        dashboard.forEach(add);
        // also include any other envoy lifetime energy production entities
        for (const s of Object.values((this._hass && this._hass.states) || {})) {
          const id = String(s.entity_id || '');
          if (id.includes('envoy') && id.includes('lifetime_energy_production')) add(id);
        }
      } else {
        // Fallback: power sensors
        const hasTotal = !!(this._state && (this._state('sensor.pv_power') || this._state(`sensor.${this._prefix}_pv_power`)));
        add(`sensor.${this._prefix}_pv_power`);
        add('sensor.pv_power');
        add('sensor.goodwe_pv_power');
        if (!hasTotal) { add('sensor.pv1_power'); add('sensor.pv2_power'); add('sensor.pv3_power'); }
        add('sensor.solaredge_ac_power');
        add('sensor.solaredge_current_power');
        add('sensor.solaredge_power');
        for (const s of Object.values((this._hass && this._hass.states) || {})) {
          const id = String(s.entity_id || '');
          if (!id.startsWith('sensor.')) continue;
          if (id.includes('envoy') && id.includes('current_power_production')) add(id);
          if (id.includes('enphase') && id.includes('power')) add(id);
        }
      }
    }
    return out.length ? out : (list.length ? list : ['sensor.pv_power']);
  }

  _pvPowerEntity() {
    return this._pvPowerEntities()[0];
  }

  _getTomorrowForecastTemp() {
    const inp = this.shadowRoot && this.shadowRoot.querySelector('#tomorrow_temp_target');
    if (inp && inp.value !== '') {
      const v = Number(inp.value);
      if (Number.isFinite(v) && v >= -40 && v <= 60) return v;
      return null; // unknown/invalid input
    }
    const w = this._state ? this._state(this._weatherEntity()) : null;
    const attrs = (w && w.attributes) || {};
    const fc = attrs.forecast || [];
    const tom = new Date(); tom.setDate(tom.getDate()+1); const tomIso = localIsoDate(tom);
    const hit = fc.find(x => String(x.datetime||'').startsWith(tomIso));
    if (hit && Number.isFinite(Number(hit.temperature))) return Number(hit.temperature);
    if (Number.isFinite(Number(attrs.temperature))) return Number(attrs.temperature);
    return null;
  }

  _ensureGlobalErrorHook() {
    if (window.__goodweTouPlannerErrHook) return;
    window.__goodweTouPlannerErrHook = true;
    const send = (msg) => {
      try {
        const hass = this._hass;
        if (!hass) return;
        const payload = { type: 'call_service', domain: 'goodwe_tou', service: 'log_reason', service_data: { reason: String(msg).slice(0,500), action: 'ui_js_error', result: 'error' } };
        if (typeof hass.callWS === 'function') hass.callWS(payload).catch(() => {});
        else hass.callService('goodwe_tou','log_reason', payload.service_data).catch(() => {});
      } catch (_e) {}
    };
    window.addEventListener('error', (e) => send(e?.message || String(e)));
    window.addEventListener('unhandledrejection', (e) => send(e?.reason?.message || String(e?.reason || e)));
  }

  _showError(err) {
    if (!this._errorEl) return;
    const msg = typeof err === "string" ? err : (err && err.message) || this._t("actionFailed");
    this._errorEl.textContent = msg;
    clearTimeout(this._errorTimer);
    this._errorTimer = setTimeout(() => {
      this._errorEl.textContent = "";
    }, 8000);
    this._callService("goodwe_tou", "log_reason", {
      reason: msg,
      action: "ui_error",
      result: "error",
    }).catch(() => {});
  }
}

// The two columns share every method; only the active plan's state changes.
for (const field of [
  "segs",
  "rows",
  "day",
  "dayOffset",
  "order",
  "orderKey",
  "rowsEl",
  "hintEl",
  "rulerEl",
  "pricesEl",
  "axisEl",
  "plotEl",
  "socAxisEl",
  "tipEl",
  "bandEl",
  "bandcapEl",
  "daycostEl",
  "crossEl",
  "dotEl",
  "priceGeom",
  "priceHoverPos",
  "priceUnit",
]) {
  Object.defineProperty(GoodweTouPlannerCard.prototype, `_${field}`, {
    get() {
      return this._plans[this._plan][field];
    },
    set(value) {
      this._plans[this._plan][field] = value;
    },
  });
}

GoodweTouPlannerCard.prototype.getGridOptions = function() {
  return { columns: "full", rows: "auto", min_columns: 6, min_rows: 4 };
};

if (!customElements.get("goodwe-tou-planner-72h-card")) {
  customElements.define("goodwe-tou-planner-72h-card", GoodweTouPlannerCard);
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "goodwe-tou-planner-card",
  name: "Goodwe Time-Of-Use optimiser planner",
  description:
    "Plan the Time-of-Use windows on a 24-hour timeline with one slider per window, a Laden/Ontladen button, and a clear view of the inverter's general mode.",
  preview: false,
});

console.info(
  `%c GOODWE-TOU-PLANNER %c v${CARD_VERSION} `,
  "background:#2e7d32;color:#fff;font-weight:bold",
  "background:#333;color:#fff"
);
