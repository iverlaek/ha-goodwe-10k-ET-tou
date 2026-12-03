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

const CARD_VERSION = "2.117";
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
const LANGS = {
  nl: {
    title: "Laadplanning",
    autoRecalc: "elke 15 min herberekenen",
    paused: "Gepauzeerd",
    autoRecalcTitle: "Elke 15 minuten opnieuw de goedkoopste uren berekenen; de vensters blijven staan",
    autoRecalcOffTitle: "automatic recalculation of optimal prices is stopped, click again to start recalculations every 15 minutes",
    writeBlocked: "Alleen-lezen: schrijven naar de omvormer is geblokkeerd. Klik om lezen/schrijven in te schakelen.",
    writeAllowed: "Lezen/schrijven: de omvormer mag worden beschreven. Klik om alleen-lezen in te schakelen.",
    read: "Lezen van omvormer",
    calc: "Optimale prijzen berekenen",
    apply: "write to inverter",
    applyOpt: "Schema toepassen",
    applying: "Schrijven naar omvormer...",
    validating: "Valideren op omvormer...",
    removeSchedule: "Verwijder schema",
    notProgrammed: "Niet geprogrammeerd met het optimale schema",
    programmed: "Met het optimale schema geprogrammeerd",
    programmedInfo: "Met het optimale schema geprogrammeerd",
    manualModeAuto: "Automatische herberekening actief",
    manualModePermanent: "Handmatige modus: automatische herberekening uit tot je dit weer inschakelt",
    manualModeUntilTomorrow: "Handmatige modus: automatische herberekening uit tot morgen",
    inverterQueueTitle: "Naar omvormer (volgende 3, elke 15 min gecontroleerd)",
    inverterQueueEmpty: "Geen actieve vensters",
    spread: "min. export-spread",
    spreadTitle: "Minimale teruglever-spread boven de inkoopprijs, in cent per kWh. Pas dit aan en klik daarna op \u201cOptimale prijzen berekenen\u201d.",
    batteryCost: "batt.verlies",
    batteryCostTitle: "Batterijkosten (slijtage) per kWh, in cent. Telt mee bij elke kWh die de batterij laadt of ontlaadt.",
    rte: "RTE",
    rteTitle: "Rendement van de batterij (round-trip efficiency) in procent. Bij 85% gaat er 15% verloren bij laden en ontladen.",
    maxPower: "max. laden",
    maxPowerTitle: "Maximaal vermogen dat het dynamisch laden mag vragen, in kW. De omvormer verzadigt rond 7 kW; 70% en 100% geven hetzelfde.",
    dynamicBadge: "dynamisch",
    dynamicTitle: "Dit venster volgt elke minuut de meter: bij teruglevering laadt de batterij bij, bij invoeding minder. Start, stop en dagen zijn het tijdvenster.",
    dayLabels: ["ma", "di", "wo", "do", "vr", "za", "zo"],
    dayFull: [
      "Maandag",
      "Dinsdag",
      "Woensdag",
      "Donderdag",
      "Vrijdag",
      "Zaterdag",
      "Zondag",
    ],
    noDays: "geen",
    everyDay: "elke dag",
    weekdays: "ma\u2013vr",
    weekend: "za\u2013zo",
    todaySuffix: " (vandaag)",
    todayColumn: "Vandaag",
    tomorrowColumn: "Morgen",
    predicted: "voorspelde prijzen",
    hint: "sleep een balk om de tijd te wijzigen; vensters mogen elkaar niet overlappen.",
    charge: "laden",
    discharge: "ontladen",
    extraCharge: "extra laden",
    pause: "pauze",
    selfConsumption: "zelfverbruik",
    generalMode: "algemene modus",
    windowN: (n) => `venster ${n}`,
    notOn: (d) => `niet op ${d}`,
    inactive: "inactief",
    expired: "afgelopen",
    active: "actief",
    activate: "activeren",
    notActiveOn: (d) => `niet actief op ${d}`,
    greyGeneral: "Grijs = algemene modus (buiten de vensters)",
    gridCharge: "Laden vanaf net",
    solarCharge: "Laden vanaf zon",
    noCharge: "Geen laden",
    markerLegend: "Paars = net · groen = zon",
    nowPrefix: "Nu: ",
    price: "Prijs",
    whyTimes: "Waarom deze tijden",
    windowPill: (n) => `Venster ${n}`,
    planPill: "Plan",
    compareTitle: "Huidig plan versus optimum",
    currentSchedule: "Uit omvormer / handmatig",
    optimizedSchedule: "Optimaal berekend",
    costEstimate: "Prijsindicatie",
    reason: "Reden voor afwijking van het geprogrammeerde optimum, we gebruiken dit zodat we het algoritme kunnen verbeteren",
    reasonTitle: "Waarom wijkt deze planning af van het optimum? Dit wordt met het plan gelogd.",
    cancel: "Annuleren",
    saveReason: "Opmerking opslaan",
    calcFirst: "Bereken eerst het optimum.",
    appliedOptimum: "Berekend optimum toegepast",
    costBasis: "Indicatie per kW batterijvermogen",
    haUnavailable: "Home Assistant is niet beschikbaar",
    actionFailed: "Actie mislukt",
  },
  en: {
    title: "Charge planning",
    autoRecalc: "auto recalc every 15 min",
    paused: "Paused",
    autoRecalcTitle: "Recalculate the cheapest hours every 15 minutes; windows stay as they are",
    autoRecalcOffTitle: "automatic recalculation of optimal prices is stopped, click again to start recalculations every 15 minutes",
    writeBlocked: "Read-only: writing to the inverter is blocked. Click to enable read/write.",
    writeAllowed: "Read/write: writing to the inverter is allowed. Click to enable read-only.",
    read: "Read from inverter",
    calc: "Calculate cheapest hours",
    apply: "Write to inverter",
    applyOpt: "Apply scheme",
    applying: "Writing to inverter...",
    validating: "Validating on inverter...",
    removeSchedule: "Remove schedule",
    notProgrammed: "Not programmed with the optimal schedule",
    programmed: "Programmed with the optimal schedule",
    programmedInfo: "Programmed with the optimal schedule",
    manualModeAuto: "Automatic recalculation mode",
    manualModePermanent: "Manual mode: automatic recalculation off until re-enabled",
    manualModeUntilTomorrow: "Manual mode: automatic recalculation off until tomorrow",
    inverterQueueTitle: "To inverter (next 3, checked every 15 min)",
    inverterQueueEmpty: "No active windows",
    spread: "min. spread",
    spreadTitle: "Minimum export spread over the purchase price, in cents per kWh. Change it and then click \u201cCalculate cheapest hours\u201d.",
    batteryCost: "batt. loss",
    batteryCostTitle: "Battery wear cost per kWh, in cents. Added to every kWh the battery charges or discharges.",
    rte: "RTE",
    rteTitle: "Battery round-trip efficiency in percent. At 85% about 15% is lost charging and discharging.",
    maxPower: "max. charge",
    maxPowerTitle: "Maximum power dynamic charging may ask for, in kW. The inverter saturates around 7 kW, so 70% and 100% deliver the same.",
    dynamicBadge: "dynamic",
    dynamicTitle: "This window follows the meter every minute: it charges more while the house exports and less while it imports. Start, stop and days form the time window.",
    dayLabels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    dayFull: [
      "Monday",
      "Tuesday",
      "Wednesday",
      "Thursday",
      "Friday",
      "Saturday",
      "Sunday",
    ],
    noDays: "none",
    everyDay: "every day",
    weekdays: "Mon\u2013Fri",
    weekend: "Sat\u2013Sun",
    todaySuffix: " (today)",
    todayColumn: "Today",
    tomorrowColumn: "Tomorrow",
    predicted: "predicted prices",
    hint: "drag a bar to change the time; windows may not overlap.",
    charge: "charge",
    discharge: "discharge",
    extraCharge: "extra charge",
    pause: "pause",
    selfConsumption: "self consumption",
    generalMode: "general mode",
    windowN: (n) => `window ${n}`,
    notOn: (d) => `not on ${d}`,
    inactive: "inactive",
    expired: "expired",
    active: "active",
    activate: "activate",
    notActiveOn: (d) => `not active on ${d}`,
    greyGeneral: "Grey = general mode (outside the windows)",
    gridCharge: "Charging from grid",
    solarCharge: "Charging from solar",
    noCharge: "Not charging",
    markerLegend: "Purple = grid · green = solar",
    nowPrefix: "Now: ",
    price: "Price",
    whyTimes: "Why these times",
    windowPill: (n) => `Window ${n}`,
    planPill: "Plan",
    compareTitle: "Current plan versus optimum",
    currentSchedule: "From inverter / hand-edited",
    optimizedSchedule: "Calculated optimum",
    costEstimate: "Price estimate",
    reason: "Reason for deviating from the programmed optimum; we use this to improve the algorithm",
    reasonTitle: "Why does this plan differ from the optimum? Logged with the plan.",
    cancel: "Cancel",
    saveReason: "Save remark",
    calcFirst: "Calculate the optimum first.",
    appliedOptimum: "Applied the calculated optimum",
    costBasis: "Estimate per kW of battery power",
    haUnavailable: "Home Assistant is not available",
    actionFailed: "Action failed",
  },
};

// Map any language tag (nl, nl-NL, en-GB, ...) onto a language we ship.
const resolveLangCode = (value) => {
  const code = String(value || "").toLowerCase();
  if (code.startsWith("en")) return "en";
  return "nl";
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
  ha-card { position: relative; padding: 16px; }
  .head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .title { font-size: 1.1rem; font-weight: 600; color: var(--primary-text-color); user-select: text; -webkit-user-select: text; cursor: text; }
  .modes { display: flex; gap: 6px; }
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
  .rw-indicator.ro { background: rgba(220,38,38,.12); border-color: var(--error-color,#dc2626); color: var(--error-color,#dc2626); }
  .rw-indicator.rw { background: rgba(22,163,74,.12); border-color: var(--success-color,#16a34a); color: var(--success-color,#16a34a); }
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
  .soc .label { font-size: .72rem; color: var(--secondary-text-color); white-space: nowrap; min-width: 150px; }
  .soc .pct { font-size: 1rem; font-weight: 700; font-variant-numeric: tabular-nums; min-width: 42px; }
  .soc .track { position: relative; flex: 1; height: 16px; border-radius: 8px; overflow: hidden; background: linear-gradient(90deg, #dc2626 0%, #f59e0b 50%, #16a34a 100%); }
  .soc .tail { position: absolute; top: 0; right: 0; bottom: 0; background: rgba(0, 0, 0, .55); }
  .soc .mark { position: absolute; top: 0; bottom: 0; width: 2px; background: #fff; }
  @media (max-width: 900px) { .plans { grid-template-columns: 1fr; } }

  .hint { font-size: .76rem; color: var(--secondary-text-color); margin-bottom: 8px; min-height: 1.1em; }

  .ruler { position: relative; height: 16px; }
  .ruler .tick { position: absolute; top: 9px; bottom: 0; width: 1px; background: var(--divider-color); opacity: .6; }
  .ruler .tick.major { top: 3px; opacity: 1; }
  .ruler .tlabel { position: absolute; top: 0; transform: translateX(-50%); font-size: .62rem; color: var(--secondary-text-color); }

  .prices { position: relative; height: 128px; margin: 2px 0 6px; display: grid; grid-template-columns: 34px 1fr 34px; gap: 4px; }
  .prices .yaxis { position: relative; }
  .prices .ylab { position: absolute; right: 2px; transform: translateY(50%); font-size: .62rem; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; white-space: nowrap; }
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
  ha-card.with-axis .ruler,
  ha-card.with-axis .band,
  ha-card.with-axis .wtrack { margin-left: 38px; }

  .band { position: relative; height: 28px; border-radius: 6px; background: var(--secondary-background-color); overflow: hidden; margin-bottom: 4px; display:flex; cursor: pointer; user-select:none; }
  .band .slot { flex:1 1 0; height:100%; border-right:1px solid rgba(255,255,255,0.04); box-sizing:border-box; }
  .band .slot.charge { background: linear-gradient(180deg, #ef5350, #b71c1c); }
  .band .slot.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .band .slot.extra_charge { background: linear-gradient(180deg, #ab47bc, #6a1b9a); }
  .band .slot.protective_charge { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .band .slot.off { background: transparent; }
  .band .now { position: absolute; top: -2px; bottom: -2px; width: 2px; background: var(--primary-color); z-index: 2; pointer-events:none; }
  .band .pending { position: absolute; top: -2px; bottom: -2px; width: 3px; background: #ff9800; z-index: 3; pointer-events:none; }
  .bandcap { display: flex; justify-content: space-between; gap: 10px; font-size: .72rem; color: var(--secondary-text-color); margin-bottom: 10px; }
  .bandcap .nowmode { font-weight: 600; color: var(--primary-text-color); }
  .daycost { font-size: .72rem; color: var(--secondary-text-color); margin: -4px 0 8px; min-height: 1em; font-variant-numeric: tabular-nums; }
  .addrow { margin: 4px 0 8px; position: relative; }
  .addbtn { font: inherit; font-size: .78rem; padding: 4px 10px; border-radius: 8px; border: 1px solid #2e7d32; background: #2e7d32; color: #fff; cursor: pointer; }
  .addmenu { display: none; position: absolute; z-index: 5; top: 100%; left: 0; margin-top: 4px; background: var(--card-background-color, #1e1e1e); border: 1px solid var(--divider-color); border-radius: 8px; padding: 6px; min-width: 220px; box-shadow: 0 4px 12px rgba(0,0,0,.3); }
  .addmenu.show { display: flex; flex-direction: column; gap: 4px; }
  .addmenu button { font: inherit; font-size: .75rem; padding: 6px 8px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); cursor: pointer; text-align: left; }
  .addmenu button.charge { border-color: #c62828; color: #ef5350; }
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
  button.mode.discharge { background: #2e7d32; border-color: #2e7d32; color: #fff; }
  button.mode.extra_charge { background: #6a1b9a; border-color: #6a1b9a; color: #fff; }
  button.mode.protective_charge { background: #1565c0; border-color: #1565c0; color: #fff; }
  button.mode.pause { background: #1565c0; border-color: #1565c0; color: #fff; }
  button.mode:disabled { cursor: default; }
  .pct { width: 50px; background: transparent; border: 1px solid var(--divider-color); border-radius: 6px; color: var(--primary-text-color); font: inherit; font-size: .74rem; padding: 1px 4px; text-align: right; }
  .wmeta input[type=time], .wmeta input.start, .wmeta input.stop { background: transparent; border: 1px solid var(--divider-color); border-radius: 6px; color: var(--primary-text-color); font: inherit; font-size: .74rem; padding: 1px 3px; width: 52px; }
  .wmeta .dash { color: var(--secondary-text-color); }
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
  .wtrack .bar.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .wtrack .bar.pause { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .wtrack .bar.expired { filter: grayscale(.75); opacity: .7; }
  .wtrack .blabel { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: .62rem; font-weight: 600; color: #fff; white-space: nowrap; pointer-events: none; text-shadow: 0 1px 2px rgba(0,0,0,.5); overflow: hidden; }
  .wtrack .handle { position: absolute; top: 0; bottom: 0; width: 10px; border-radius: 3px; background: #fff; box-shadow: 0 0 0 1px rgba(0,0,0,.3); cursor: ew-resize; touch-action: none; }
  .wtrack .handle.left { left: 0; }
  .wtrack .handle.right { right: 0; }
  .wtrack .empty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: .68rem; color: var(--secondary-text-color); }

  .compare { display: none; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--divider-color); }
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

  .reasons { display: none; margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--divider-color); }
  .reasons.show { display: block; }
  .reasons h4 { margin: 0 0 8px; font-size: .85rem; font-weight: 600; color: var(--primary-text-color); }
  .reasons .note { font-size: .78rem; color: var(--secondary-text-color); margin-bottom: 8px; }
  .reasons .note + .note { margin-top: -4px; }
  .reasons ul { list-style: none; margin: 0; padding: 0; }
  .reasons li { display: flex; gap: 8px; align-items: flex-start; font-size: .8rem; color: var(--primary-text-color); padding: 5px 0; }
  .reasons li + li { border-top: 1px solid var(--divider-color); }
  .reasons .pill { flex: none; font-size: .7rem; font-weight: 600; padding: 2px 7px; border-radius: 10px; color: var(--text-primary-color, #fff); background: var(--disabled-color, #9e9e9e); }
  .reasons .pill.charge { background: var(--primary-color); }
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
    for (const key of ["today", "tomorrow"]) {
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
    this._slotSchedule = [];
    this._paintMode = null;
    this._painting = false;
    this._slotScheduleDirtyUntil = 0;
    this._order = [];
    this._orderKey = "";
    this._reasons = [];
    this._notes = [];
    this._summary = "";
    this._currentWindows = null;
    this._optimized = null;
    this._differs = false;
    this._reason = "";
    this._applying = false;
    this._optApplied = false;
    this._costCurrent = null;
    this._costOptimal = null;
    this._lang = "nl";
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

  setConfig(config) {
    this._config = config || {};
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

    this._now = new Date();
    this._todayIdx = weekdayIndex(this._now);
    this._loadExpectedSoc();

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
    this._day = this._todayIdx;
    this._dayOffset = 0;
    this._syncEconomics();
    this._renderModes();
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

  // Card `language:` override, else the language the integration speaks (on the
  // activity sensor), else Home Assistant's own language, else Dutch.
  _resolveLang(hass) {
    if (this._langOverride) return resolveLangCode(this._langOverride);
    const activity = this._state(this._entity("sensor", "activity_log"));
    const attr = activity && activity.attributes && activity.attributes.language;
    if (attr) return resolveLangCode(attr);
    const locale = hass && hass.locale && hass.locale.language;
    if (locale) return resolveLangCode(locale);
    return "nl";
  }

  _t(key, ...args) {
    const table = LANGS[this._lang] || LANGS.nl;
    const value = table[key];
    return typeof value === "function" ? value(...args) : value;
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
          <div class="title"></div>
          <div class="modes">
            <button id="rw_indicator" class="rw-indicator" type="button" aria-label="Read/write status"></button>
            <button id="auto_recalc" class="modebtn toggle" type="button"></button>
            <button id="manual_mode" class="modebtn manual auto" type="button" title="Manual mode"></button>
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
              <span class="label">${key === "today" ? "SOC Now" : "expected SOC at midnight"}</span>
              <span class="pct"></span>
              <div class="track"><div class="tail"></div><div class="mark"></div></div>
            </div>
            <h3 class="planhead" id="head-${key}"></h3>
            <div class="hint" id="hint-${key}"></div>
            <div class="ruler" id="ruler-${key}"></div>
            <div class="prices" id="prices-${key}">
              <div class="yaxis" id="yaxis-${key}"></div>
              <div class="plot" id="priceplot-${key}"></div>
              <div class="yaxis right" id="yaxis-soc-${key}"></div>
              <div class="tooltip" id="ptip-${key}"></div>
            </div>
            <div class="band" id="band-${key}"></div>
            <div class="bandcap" id="bandcap-${key}"></div>
            <div class="daycost" id="daycost-${key}"></div>
            <div class="addrow">
              <button class="addbtn" id="add-${key}" type="button">+ Add scheme</button>
              ${key === "tomorrow" ? `<button class="addbtn copy-today" id="copy-today-${key}" type="button" style="display:none;margin-left:8px">Copy today to tomorrow</button>` : ""}
              <div class="addmenu" id="addmenu-${key}"></div>
            </div>
            <div class="rows" id="rows-${key}"></div>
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
              <h5>${this._t("optimizedSchedule")}</h5>
              <div class="sched" id="optSched"></div>
              <div class="cost" id="optCost"></div>
            </div>
          </div>
          <div class="basis">${this._t("costBasis")}</div>
          <label class="reason" id="reasonRow" title="${escapeHtml(this._t("reasonTitle"))}">
            ${this._t("reason")}
            <input id="reason" type="text">
          </label>
        </div>
        <div class="actions">
          <button id="read" type="button">${this._t("read")}</button>
          <button id="calc" type="button">${this._t("calc")}</button>
          <button id="apply" type="button">${this._t("apply")}</button>
          <button id="more_info" type="button"><ha-icon icon="mdi:information"></ha-icon>more info about your planning decissions</button>
          <button id="apply_opt" type="button">${this._t("applyOpt")}</button>
          <button id="remove_schedule" type="button">${this._t("removeSchedule")}</button>
        </div>
        <div class="apply-checks" id="applyChecks" role="status" aria-live="polite"></div>
        <div class="apply-status" id="applyStatus" role="status" aria-live="polite"></div>
        <div class="programmed-info" id="programmedInfo"></div>
        <div class="inverter-queue" id="inverterQueue"></div>
        <div class="reasons" id="reasons"></div>
        <div class="error" id="error"></div>
        <div class="reason-modal" id="addSchemeModal">
          <div class="reason-modal-box">
            <label>Add scheme at <span id="addSchemeTime"></span></label>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0;">
              <label><input type="radio" name="addSchemeMode" value="charge" checked> Charge</label>
              <label><input type="radio" name="addSchemeMode" value="discharge"> Discharge</label>
              <label><input type="radio" name="addSchemeMode" value="pause"> Hold</label>
              <label><input type="radio" name="addSchemeMode" value="general"> Self consumption</label>
            </div>
            <label>Duration (minutes) <input id="addSchemeDur" type="number" min="15" max="1440" step="15" value="60" style="width:90px"></label>
            <div class="reason-modal-actions">
              <button id="addSchemeCancel" type="button">${this._t("cancel")}</button>
              <button id="addSchemeSave" class="primary" type="button">Add</button>
            </div>
          </div>
        </div>
        <div class="reason-modal" id="removeModal">
          <div class="reason-modal-box">
            <label>Remove schema - select what to clear</label>
            <div style="display:flex;flex-direction:column;gap:8px;margin:10px 0;">
              <label><input type="checkbox" id="removeToday" checked> Today's scheme (screen/plan)</label>
              <label><input type="checkbox" id="removeTomorrow" checked> Tomorrow's scheme (screen/plan)</label>
              <label><input type="checkbox" id="removeInverter"> Inverter scheme (write to inverter)</label>
            </div>
            <div class="reason-modal-actions">
              <button id="removeCancel" type="button">${this._t("cancel")}</button>
              <button id="removeConfirm" class="primary" type="button">Remove</button>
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

    root.querySelector("#auto_recalc").addEventListener("click", () =>
      this._callService("switch", "toggle", {
        entity_id: this._entity("switch", "auto_herberekening"),
      }).catch((err) => this._showError(err))
    );
    root.querySelector("#manual_mode").addEventListener("click", () =>
      this._callService("goodwe_tou", "cycle_planner_manual_mode", {}).catch((err) =>
        this._showError(err)
      )
    );
    root.querySelector("#rw_indicator").addEventListener("click", () =>
      this._callService("switch", "toggle", {
        entity_id: this._entity("switch", "block_write"),
      }).catch((err) => this._showError(err))
    );

    root.querySelector("#read").addEventListener("click", () => this._read());
    root.querySelector("#calc").addEventListener("click", () => this._calc());
    root.querySelector("#apply").addEventListener("click", () => this._apply());
    root.querySelector("#apply_opt").addEventListener("click", () => this._applyOptimized());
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
      <button type="button" class="charge" data-mode="charge">Charging</button>
      <button type="button" class="discharge" data-mode="discharge">Discharging</button>
      <button type="button" class="hold" data-mode="pause">Hold charge (1% discharge)</button>
      <button type="button" class="eco" data-mode="general">Self consumption mode</button>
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
        <span class="spacer"></span>
        <span class="wtag"></span>
        <button class="toggle" type="button">${this._t("active")}</button>
      </div>
      <div class="wtrack"><div class="empty"></div></div>
    `;
    const refs = {
      row,
      index,
      modeBtn: row.querySelector(".mode"),
      pctInput: row.querySelector(".pct"),
      startInput: row.querySelector(".start"),
      stopInput: row.querySelector(".stop"),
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
    this._plan = plan;
    try {
      return fn();
    } finally {
      this._plan = previous;
    }
  }

  // Tomorrow is staged in the plan sensor; it has no inverter entities yet.
  _readTomorrowWindows() {
    const state = this._state(this._entity("sensor", "plan"));
    const staged = (state && state.attributes && state.attributes.tomorrow) || {};
    const windows = Array.isArray(staged.windows) ? staged.windows : [];
    const sig = JSON.stringify(windows);
    if (sig === this._tomorrowSig) return;
    this._tomorrowSig = sig;
    this._segs = windows.map((window, index) => this._segFromWindow(window, index));
    while (this._segs.length < MAX_WINDOWS) {
      this._segs.push(this._blankSeg(this._segs.length));
    }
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

  _readWindows() {
    const planState = this._state(this._entity("sensor", "plan"));
    const wins = planState && planState.attributes && Array.isArray(planState.attributes.windows)
      ? planState.attributes.windows
      : null;
    const sig = JSON.stringify(wins || []);
    if (wins && wins.length && sig !== this._todaySig) {
      this._todaySig = sig;
      this._segs = wins.map((w, i) => this._segFromWindow(w, i));
      while (this._segs.length < MAX_WINDOWS) this._segs.push(this._blankSeg(this._segs.length));
      return;
    }
    if (wins && wins.length) return;
    this._segs = [];
    for (let n = 1; n <= MAX_WINDOWS; n++) {
      this._segs.push(this._readWindow(n));
    }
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
    const slots = [];
    for (const item of raw) {
      if (!item) continue;
      const rawTime = item.time !== undefined ? item.time : item.start;
      const rawPrice = item.price !== undefined ? item.price : item.value;
      if (rawTime === undefined || rawPrice === undefined) continue;
      const moment = rawTime instanceof Date ? rawTime : new Date(rawTime);
      const price = Number(rawPrice);
      if (Number.isNaN(moment.getTime()) || Number.isNaN(price)) continue;
      slots.push({ t: moment, price });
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

  _render() {
    if (!this._segs.length) return;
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

  async _loadExpectedSoc() {
    const at = Date.now();
    if (this._forecastSocAt && at - this._forecastSocAt < 5 * 60 * 1000) return;
    this._forecastSocAt = at;
    try {
      const data = { soc_entity: this._socEntity, min_soc: Number(this._minSoc) || 0, max_soc: 100 };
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
      if (wins.length) data.windows = wins;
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
      for (const point of (response && response.points) || []) {
        const moment = new Date(point.time);
        const value = Number(point.soc);
        if (Number.isNaN(value)) continue;
        points.push({ t: moment, soc: value });
        if (moment <= endToday) today = value;
        if (moment <= endTomorrow) tomorrow = value;
      }
      this._expectedEndSoc = { today, tomorrow };
      this._forecastSocPoints = points;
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

  _renderApplyButtons() {
    const root = this.shadowRoot;
    const blocked = this._writeBlocked();
    const indicator = root && root.querySelector("#rw_indicator");
    if (indicator) {
      indicator.className = `rw-indicator ${blocked ? "ro" : "rw"}`;
      indicator.title = blocked ? this._t("writeBlocked") : this._t("writeAllowed");
      indicator.setAttribute("aria-label", indicator.title);
      indicator.innerHTML = `<ha-icon icon="${blocked ? "mdi:alert" : "mdi:check"}"></ha-icon>`;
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
    const manualMode = (planState && planState.attributes && planState.attributes.planner_manual_mode) || "auto";
    const isManual = manualMode !== "auto";
    const differs = !!this._differs;
    opt.style.display = this._optApplied && !differs ? "none" : "";
    opt.textContent = blocked
      ? "write is blocked"
      : this._t("applyOpt");
    opt.classList.toggle("primary", !isManual && differs && !blocked && !this._applying);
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
    root.querySelector(".pct").textContent = soc === null ? "—" : `${Math.round(soc)}%`;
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
    const el = this._plans[this._plan].headEl;
    if (!el) return;
    const tomorrow = this._plan === "tomorrow";
    el.textContent = `${this._t(tomorrow ? "tomorrowColumn" : "todayColumn")} · ${
      this._dayFull(this._day)
    }${tomorrow ? ` · ${this._t("predicted")}` : ""}`;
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
        ? " \u00b7 24 hour self consumption mode"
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
    const label = this._plan === "tomorrow" ? "Predicted cost" : "Estimated cost";
    el.textContent = `${label}: €${cost.toFixed(2)}`;
  }

  _renderAxis() {
    const host = this._rulerEl;
    host.innerHTML = "";
    for (let h = 0; h <= 24; h++) {
      const left = (h / 24) * 100;
      const tick = document.createElement("div");
      tick.className = `tick${h % 6 === 0 ? " major" : ""}`;
      tick.style.left = `${left}%`;
      host.appendChild(tick);
      if (h < 24 && h % 2 === 0) {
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

    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "100%");
    svg.setAttribute("height", "100%");
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.style.cssText = "position:absolute;inset:0;pointer-events:none;overflow:visible";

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
    const host = this._pricesEl;
    const plot = this._plotEl;
    const axis = this._axisEl;
    const socAxis = this._socAxisEl;
    const dayStart = this._dayStart();
    const next = addDays(dayStart, 1);
    const visible = (this._priceSlots || []).filter(
      (slot) => slot.t >= dayStart && slot.t < next
    );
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

    const priceState = this._priceEntity ? this._state(this._priceEntity) : undefined;
    this._priceUnit =
      (priceState && priceState.attributes && priceState.attributes.unit_of_measurement) ||
      "";

    // Shared scale across today+tomorrow so both panes are visually comparable.
    const t0 = startOfDay(this._now || new Date());
    const t2 = addDays(t0, 2);
    const both = (this._priceSlots || []).filter((s) => s.t >= t0 && s.t < t2);
    const scaleSlots = both.length ? both : visible;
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

    for (const slot of visible) {
      const minutes = slot.t.getHours() * 60 + slot.t.getMinutes();
      const ratio = range > 0 ? (slot.price - axisLow) / range : 0.5;
      const bar = document.createElement("div");
      bar.className = "pbar";
      bar.style.left = `${(minutes / DAY_MINUTES) * 100}%`;
      bar.style.width = `${Math.max(0.2, (this._slot / DAY_MINUTES) * 100)}%`;
      bar.style.height = `${Math.max(1, yPct(slot.price))}%`;
      bar.style.background = `hsl(${(1 - ratio) * 120}, 62%, 45%)`;
      bar.title = `${hm(slot.t)} \u00b7 ${slot.price.toFixed(3)}`;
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
    this._openAddSchemeModal(this._plan, clamp(minutes, 0, DAY_MINUTES - this._slot));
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
    tip.textContent =
      `${pad(best.t.getHours())}:${pad(best.t.getMinutes())}\n` +
      `${this._t("price")}  ${best.price.toFixed(3)}${unit}` +
      (soc != null ? `\nSOC  ${Math.round(soc)}%` : "") +
      (mode ? `\n${mode}` : "");

    const cx = rect.left - box.left + xRatio * rect.width;
    const cy = rect.top - box.top + (1 - yRatio) * rect.height;
    tip.style.left = `${clamp(cx, 84, Math.max(84, box.width - 84))}px`;
    tip.style.top = `${cy}px`;
    tip.classList.toggle("below", cy < 60);
    tip.classList.add("show");
  }

  _modeText(mode) {
    if (mode === "protective_charge") return "Protective charge";
    if (mode === "extra_charge") return this._t("extraCharge");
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
        seg.mode === "charge" &&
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
        this._withPlan(planKey, () => {
          const slot = e.target.closest(".slot");
          if (!slot) return;
          e.preventDefault();
          const idx = Number(slot.dataset.idx);
          this._openAddSchemeModal(planKey, idx * 15);
        });
      });
    }
    if (this._isToday()) {
      const now = document.createElement("div");
      now.className = "now";
      now.style.left = `${(this._nowMinutes() / DAY_MINUTES) * 100}%`;
      host.appendChild(now);
    }
    const pending = this._plans[this._plan] && this._plans[this._plan].pendingStartMin;
    if (Number.isFinite(pending)) {
      const m = document.createElement("div");
      m.className = "pending";
      m.style.left = `${(pending / DAY_MINUTES) * 100}%`;
      host.appendChild(m);
    }
    this._bandcapEl.innerHTML =
      `<span>${escapeHtml("Click timeline to set start for new scheme, then + Add scheme")} </span>` +
      `<span class="nowmode">${escapeHtml(this._t("nowPrefix") + this._nowModeText())}</span>`;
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

    const editable = seg.enabled || seg.dynamic;
    r.modeBtn.textContent = seg.dynamic
      ? this._t("dynamicBadge")
      : this._modeText(seg.mode);
    r.modeBtn.className = `mode ${seg.mode}`;
    r.modeBtn.disabled = !editable || seg.dynamic;
    r.modeBtn.title = seg.dynamic ? this._t("dynamicTitle") : "";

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
    r.toggleBtn.style.display = seg.dynamic ? "none" : "";

    this._paintTrack(i);
  }

  _paintTrack(i) {
    const r = this._rows[i];
    const seg = this._segs[i];
    const applies = seg.days.has(this._selectedKey());
    const expired = this._isExpired(seg);
    let bar = r.track.querySelector(".bar");

    if (!seg.enabled || !applies) {
      if (bar) bar.remove();
      r.empty.textContent = !seg.enabled
        ? this._t("inactive")
        : this._t("notActiveOn", this._dayLabel(this._day));
      r.empty.style.display = "flex";
      return;
    }

    const from = minutesOf(seg.startHM);
    const to = minutesOf(seg.stopHM);
    if (!bar) {
      bar = document.createElement("div");
      bar.innerHTML =
        '<span class="handle left"></span>' +
        '<span class="blabel"></span>' +
        '<span class="handle right"></span>';
      r.track.appendChild(bar);
    }
    const nLabel = i + 1;
    bar.className = `bar ${seg.mode}${expired ? " expired" : ""}`;
    bar.style.left = `${(from / DAY_MINUTES) * 100}%`;
    bar.style.width = `${Math.max(0.5, ((to - from) / DAY_MINUTES) * 100)}%`;
    const reds = ["#ef5350","#e53935","#c62828","#b71c1c","#ff7043","#d32f2f","#ff5252","#ad1457"];
    const greens = ["#66bb6a","#43a047","#2e7d32","#1b5e20","#81c784","#388e3c","#00c853","#558b2f"];
    const blues = ["#42a5f5","#1e88e5","#1565c0","#0d47a1","#64b5f6","#1976d2","#0288d1","#0277bd"];
    const greys = ["#9e9e9e","#757575","#616161","#424242","#bdbdbd","#8d8d8d","#a0a0a0","#707070"];
    let bg = null;
    if (seg.mode === "charge" || seg.mode === "extra_charge" || seg.mode === "protective_charge") bg = reds[i % reds.length];
    else if (seg.mode === "discharge") bg = greens[i % greens.length];
    else if (seg.mode === "pause") bg = blues[i % blues.length];
    else if (seg.mode === "general") bg = greys[i % greys.length];
    if (bg) bar.style.background = bg;
    else bar.style.background = "";
    bar.querySelector(".blabel").textContent =
      `#${nLabel} ${fmtHM(seg.startHM)}\u2013${fmtHM(seg.stopHM)}`;
    r.empty.style.display = "none";
  }

  _reorderRows() {
    const key = this._order.join(",");
    if (key === this._orderKey) return;
    this._orderKey = key;
    if (this._drag) return;
    for (const i of this._order) this._rowsEl.appendChild(this._rows[i].row);
  }

  _renderReasons() {
    const el = this._reasonsEl;
    if (!el) return;
    if (!this._reasons.length && !this._notes.length) {
      el.className = "reasons";
      el.innerHTML = "";
      return;
    }
    el.className = "reasons show";
    const notes = this._notes
      .map((note) => `<div class="note">${escapeHtml(note)}</div>`)
      .join("");
    const items = this._reasons
      .map((reason) => {
        const mode =
          reason.mode === "discharge"
            ? "discharge"
            : reason.mode === "charge"
              ? "charge"
              : "pause";
        const label =
          reason.window > 0
            ? this._t("windowPill", reason.window)
            : this._t("planPill");
        return `<li><span class="pill ${mode}">${label}</span><span class="why">${escapeHtml(
          reason.text || ""
        )}</span></li>`;
      })
      .join("");
    el.innerHTML = `
      <h4>${this._t("whyTimes")}</h4>
      ${notes}
      ${items ? `<ul>${items}</ul>` : ""}
    `;
  }

  _renderCompare() {
    const el = this._compareEl;
    if (!el) return;
    if (!this._optimized) {
      el.classList.remove("show");
      return;
    }
    el.classList.add("show");
    const current = this._currentWindows || this._currentBothWindows();
    const optimized = (this._optimized.windows || []).concat(
      (this._optimized.tomorrow && this._optimized.tomorrow.windows) || []
    );
    this._currentSchedEl.textContent = this._formatWindowList(current);
    this._optSchedEl.textContent = optimized.length
      ? this._formatWindowList(optimized)
      : "24 hour self consumption mode";
    this._currentCostEl.textContent = this._formatCost(this._costCurrent);
    this._optCostEl.textContent = this._formatCost(this._costOptimal);
    this._reasonRowEl.classList.toggle("show", this._differs);
    this._reasonEl.value = this._reason;
  }

  _formatCost(value) {
    if (value === null || value === undefined) return "\u2013";
    return `€${Number(value).toFixed(2)}`;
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
    const btn = this.shadowRoot && this.shadowRoot.querySelector("#auto_recalc");
    if (btn) {
      const auto = this._state(this._entity("switch", "auto_herberekening"));
      const autoOn = !!auto && auto.state === "on";
      btn.innerHTML = autoOn
        ? '<ha-icon icon="mdi:check"></ha-icon>'
        : '<ha-icon icon="mdi:close"></ha-icon>';
      btn.classList.toggle("on", autoOn);
      btn.classList.toggle("off", !autoOn);
      btn.title = autoOn
        ? this._t("autoRecalcTitle")
        : this._t("autoRecalcOffTitle");
    }
    const mbtn = this.shadowRoot && this.shadowRoot.querySelector("#manual_mode");
    const plan = this._state(this._entity("sensor", "plan"));
    const mode = (plan && plan.attributes && plan.attributes.planner_manual_mode) || "auto";
    if (mbtn) {
      mbtn.classList.remove("auto", "permanent", "until_tomorrow");
      mbtn.classList.add(mode);
      if (mode === "permanent") {
        mbtn.textContent = "M";
        mbtn.title = this._t("manualModePermanent");
      } else if (mode === "until_tomorrow") {
        mbtn.textContent = "M1";
        mbtn.title = this._t("manualModeUntilTomorrow");
      } else {
        mbtn.textContent = "A";
        mbtn.title = this._t("manualModeAuto");
      }
    }
    const copyBtn = this.shadowRoot && this.shadowRoot.querySelector("#copy-today-tomorrow");
    if (copyBtn) copyBtn.style.display = mode !== "auto" ? "" : "none";
    this._renderInverterQueue();
  }

  _renderInverterQueue() {
    const el = this.shadowRoot && this.shadowRoot.querySelector("#inverterQueue");
    if (!el) return;
    const plan = this._state(this._entity("sensor", "plan"));
    const rolling = (plan && plan.attributes && plan.attributes.rolling_windows) || [];
    const rows = rolling
      .slice(0, 3)
      .map((w, i) => {
        const p = Number(w.power) || 0;
        const mode = p < 0 ? "charge" : p > 0 ? "discharge" : "off";
        const label = mode === "charge" ? "Charge" : mode === "discharge" ? "Discharge" : "Off";
        const t = `${fmtHM(parseHM(w.start))}–${fmtHM(parseHM(w.stop))}`;
        return `<div class="iq-row">${i + 1}. ${t} ${label}${p ? ` ${Math.abs(p)}%` : ""} (${escapeHtml(w.days || "all")})</div>`;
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
      const rect = row.track.getBoundingClientRect();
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
    const today = !!(this._removeTodayEl && this._removeTodayEl.checked);
    const tomorrow = !!(this._removeTomorrowEl && this._removeTomorrowEl.checked);
    const inverter = !!(this._removeInverterEl && this._removeInverterEl.checked);
    this._closeRemoveModal();
    if (!today && !tomorrow && !inverter) return;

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

  // Tomorrow can only be staged: the inverter has one four-window bank and the
  // validated 23:59 write puts this staged plan into it.
  _stageTomorrow() {
    const windows = this._withPlan("tomorrow", () => this._collectWindows());
    this._tomorrowSig = JSON.stringify(windows);
    this._callService("goodwe_tou", "stage_tomorrow", {
      windows,
      reason: this._summaryTomorrow || "",
    }).catch((err) => this._showError(err));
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

  _calc() {
    const data = {
      export_min_spread: this._spreadCt / 100,
      battery_cost: this._batteryCostCt / 100,
      rte: this._rtePct / 100,
    };
    this._callServiceWithResponse("goodwe_tou", "calculate_cheapest_hours", data)
      .then((response) => {
        const windows = (response && response.windows) || [];
        const tomorrow = (response && response.tomorrow) || {};
        const tomorrowWindows = tomorrow.windows || [];
        this._reasons = (response && response.reasons) || [];
        this._notes = (response && response.notes) || [];
        this._summary = (response && response.summary) || "";
        this._summaryTomorrow = tomorrow.summary || "";
        // Keep both columns for the comparison before the calculated plan replaces
        // the editable rows. With no windows those rows go off and the hint says
        // self-consumption covers the whole day.
        this._currentWindows = this._currentBothWindows();
        this._optimized = { windows, tomorrow: { windows: tomorrowWindows } };
        const optimum = windows.concat(tomorrowWindows);
        this._differs = this._compareWindows(this._currentWindows, optimum);
        this._reason = "";
        this._costCurrent = this._estimateCost(this._currentWindows);
        this._costOptimal = this._estimateCost(optimum);
        this._withPlan("today", () => this._applyPlan(windows));
        this._withPlan("tomorrow", () => this._applyPlan(tomorrowWindows));
        this._dirty = true;
        this._forecastSocAt = 0;
        this._renderBoth();
        void this._loadExpectedSoc();
      })
      .catch((err) => this._showError(err));
  }

  _currentBothWindows() {
    return this._withPlan("today", () => this._collectWindows()).concat(
      this._withPlan("tomorrow", () => this._collectWindows())
    );
  }

  _renderBoth() {
    const previous = this._plan;
    for (const key of ["today", "tomorrow"]) {
      this._plan = key;
      this._render();
    }
    this._plan = previous;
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

  async _applyOptimized() {
    const hasOptimized = !!this._optimized;
    const windows = hasOptimized
      ? (this._optimized.windows || [])
      : this._withPlan("today", () => this._collectWindows());
    const tomorrowWindows = hasOptimized
      ? ((this._optimized.tomorrow && this._optimized.tomorrow.windows) || [])
      : this._withPlan("tomorrow", () => this._collectWindows());
    const allWindows = windows.concat(tomorrowWindows);
    const logged = [this._summary, this._t("appliedOptimum")]
      .filter(Boolean)
      .join(" | ");
    const differed = !!this._differs;
    const opt = this.shadowRoot && this.shadowRoot.querySelector("#apply_opt");
    const prev = opt ? opt.textContent : "";
    this._applying = true;
    this._applyChecks("");
    this._setApplyStatus(this._t("applying"));
    if (opt) { opt.classList.remove("primary"); opt.textContent = this._t("applying"); opt.disabled = true; }
    try {
      if (tomorrowWindows.length) {
        await this._callService("goodwe_tou", "stage_tomorrow", { windows: tomorrowWindows, reason: logged });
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
      this._renderBoth();
      if (opt) opt.style.display = "none";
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
    if (opt) opt.disabled = this._writeBlocked();
    if (differed) this._askReason();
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

if (!customElements.get("goodwe-tou-planner-card")) {
  customElements.define("goodwe-tou-planner-card", GoodweTouPlannerCard);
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
