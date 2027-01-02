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

const CARD_VERSION = "4.4.63";

const normalizeCardTitle = (value) => {
  let text = String(value || "").replace(/\s+/g, " ").trim();
  // Remove legacy repeated "(Day Ahead)" suffixes; the title already describes
  // the day-ahead planning context.
  text = text.replace(/\s*\(\s*day[- ]ahead\s*\)\s*$/i, "").trim();
  return text;
};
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
const LEGEND_STORAGE_KEY = "goodwe_tou_planner_legend_v1";
const VISIBLE_PANELS_STORAGE_KEY = "goodwe_tou_planner_visible_panels_v1";
const LEGEND_DEFAULT = { price: true, house: true, pv: true, gas: true, soc: true };

// Everything the card says, per language. The Dutch table mirrors the original
// card text exactly; the English table is the translation. A value may be a
// function when it takes an argument (a day label, a window number).
const LANGS = {
  nl: {
    title: "Laadplanning met day-ahead stroomprijzen",
    titleShort: "Laadplanning",
    titleInfo: "Met day-ahead stroomprijzen",
    autoRecalc: "elke 15 min herberekenen",
    paused: "Gepauzeerd",
    autoRecalcTitle: "Elke 15 minuten opnieuw de goedkoopste uren berekenen; de vensters blijven staan",
    autoRecalcOffTitle: "Automatische herberekening staat uit; klik om elke 15 minuten opnieuw te berekenen",
    writeBlocked: "Alleen-lezen: schrijven naar de omvormer is geblokkeerd. Klik om lezen/schrijven in te schakelen.",
    writeAllowed: "Lezen/schrijven: de omvormer mag worden beschreven. Klik om alleen-lezen in te schakelen.",
    read: "Lezen van omvormer",
    reading: "Lezen van omvormer...",
    readOk: "Gelezen van omvormer",
    calc: "Optimale prijzen berekenen",
    apply: "Naar omvormer schrijven",
    applyOpt: "Schema toepassen",
    applying: "Schrijven naar omvormer...",
    validating: "Valideren op omvormer...",
    removeSchedule: "Verwijder schema",
    notProgrammed: "Niet geprogrammeerd met het optimale schema",
    programmed: "Met het optimale schema geprogrammeerd",
    programmedInfo: "Met het optimale schema geprogrammeerd",
    manualModeAuto: "Automatische herberekening actief",
    calculating: "Berekenen...",
    initializing: "Initialiseren...",
    manualModeAggressive: "Agressieve modus $$: 30% SOC-ondergrens, PV eerst, winstgevend laden/ontladen",
    manualModePermanent: "Handmatige modus: automatische herberekening uit tot je dit weer inschakelt",
    manualModeUntilTomorrow: "Handmatige modus: automatische herberekening uit tot morgen",
    replanFailed: "Automatische herberekening mislukt",
    inverterQueueTitle: "Naar omvormer (volgende 3, elke 15 min gecontroleerd)",
    inverterQueueEmpty: "Geen actieve vensters",
    spread: "min. teruglever-spread",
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
    pause: "standby",
    pauseReasonFallback: "1% laden om de batterij te behouden voor de piektijd; het net levert het huisverbruik.",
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
    compareTitle: "Planning van vandaag",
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
    clickTimeline: "Klik op de tijdlijn om een start te kiezen, daarna + Schema toevoegen",
    addScheme: "Schema toevoegen",
    pastLocked: "Verleden venster is vergrendeld",
    locked: "Vergrendeld",
    currentMode: "Huidige modus",
    autoModeShort: "Automatische modus",
    switchToManual: "Schakel naar handmatig om te wijzigen",
    today: "Vandaag",
    tomorrow: "Morgen",
    clickToChange: "klik om te wijzigen",
    clickToDelete: "Klik om te verwijderen",
    clickToActivate: "Klik om te activeren",
    socAtMidnight: "SOC om middernacht",
    socNow: "SOC nu",
    estimatedSoc: "Geschatte SOC",
    socMidnightEstimate: "Geschatte SOC om middernacht",
    kwhStored: "kWh opgeslagen",
    usableAboveMin: "kWh bruikbaar boven",
    minSoc: "min. SOC",
    priceLabel: "Prijs",
    expectedLabel: "Verwacht",
    expectedCosts: "Verwachte kosten",
    estimatedCost: "Geschatte kosten",
    used: "Verbruikt",
    protectiveCharge: "Beschermingslading",
    predictedCost: "Voorspelde kosten",
    charging: "Laden",
    discharging: "Ontladen",
    holdCharge: "Standby (1% laden)",
    selfConsumptionMode: "Zelfverbruik",
    monthlyFixed: "Vaste maandkosten",
    total: "Totaal",
    todayCostTitle: "Vandaag = elektriciteit (24u, import − export). Vaste maandkosten = netwerk + leverancier (maandbasis, niet per kWh). Totaal = elektriciteit vandaag + vaste maandkosten.",
    tomorrowCostTitle: "Morgen = elektriciteit (24u, import − export). Vaste maandkosten = netwerk + leverancier (maandbasis, niet per kWh). Totaal = elektriciteit morgen + vaste maandkosten.",
    copyTodayTomorrow: "Kopieer vandaag → morgen",
    copyTomorrowToday: "Kopieer morgen → vandaag",
    testButton: "Test",
    testToday: "Test vandaag",
    testTomorrow: "Test morgen",
    testTodayTitle: "Testtemperatuur vandaag",
    testTomorrowTitle: "Testtemperatuur morgen",
    testTempAuto: "auto",
    testTempAutoOption: "Automatisch (normale voorspelling)",
    testTempApply: "Toepassen",
    testPeakTitle: "Piek simulatie",
    testPeakDayLabel: "Datum (dagen vooruit 0–6)",
    testPeakStartLabel: "Piek van (HH:MM)",
    testPeakEndLabel: "Piek tot (HH:MM)",
    testPeakFactorLabel: "Vermenigvuldigingsfactor (-10 tot +10)",
    testPeakHint: "Kies een tijdspanne en factor; iedere datumselectie vermenigvuldigt de prijzen van die tijdspanne op die datum met de factor. Druk weer op Test voor een andere tijdspanne/factor.",
    testPeakClear: "Reset simulatie",
    testPeakNone: "Geen piek simulaties actief",
    testPeakDayShort: "Dag",
    calcNeededTitle: "Er is iets veranderd sinds de laatste berekening — klik om opnieuw te berekenen.",
    calcUpToDateTitle: "Geen wijzigingen sinds de laatste berekening.",
    legendVisiblePanels: "Zichtbare vensters",
    legendVisiblePanelsTitle: "Kies hoeveel dagpanelen zichtbaar zijn: 2 toont vandaag en morgen, de overige panelen blijven verborgen.",
    pvSummary: "PV",
    pvSaved: "bespaart",
    pvForecast: "PV-voorspelling",
    pvSavings: "PV-besparing",
    pvSelfUse: "zelfverbruik",
    pvStored: "in batterij",
    pvExport: "teruglevering",
    actionFailed: "Actie mislukt",
    electricityCosts: "Elektriciteitskosten",
    expected: "Verwacht",
    waitingPrices: "Wachten op prijzen",
    fullDaySchedule: "Volledige dagplanning (incl. ECO)",
    now: "Nu",
    estSoc: "geschatte SOC",
    wiggleRoom: "speelruimte over",
    forecastOnly: "Planningsweergave op basis van de verwachte prijzen — wordt niet naar de omvormer geschreven",
    hintLabel: "Hint",
    chargeWord: "laden",
    dischargeWord: "ontladen",
    nextChargeHint: "Volgende laadhint: {value}",
    moreInfo: "Meer info over planningsbeslissingen",
    loading: "Laden...",
    batteryPower: "Batterijvermogen",
    gridPowerP1: "Netvermogen (P1)",
    forceEcoMode: "Forceer ECO-modus (batterij compenseert het net)",
    manualMode: "Handmatige modus",
    forcedBlockTitle: "Vast BMS-balanceringsblok — sleep om te verschuiven, duur staat vast",
    readWriteStatus: "Lees-/schrijfstatus",
    hold: "Vasthouden",
    durationMinutes: "Duur (minuten)",
    add: "Toevoegen",
    removeSchemaTitle: "Schema verwijderen - kies wat je wilt wissen",
    todaySchemeScreen: "Schema van vandaag (scherm/plan)",
    tomorrowSchemeScreen: "Schema van morgen (scherm/plan)",
    inverterSchemeWrite: "Schema op omvormer (naar omvormer schrijven)",
    remove: "Verwijderen",
    month: "Maand",
    invoiceTitle: "Factuur (uit maandelijkse CSV in /config/goodwe_tou)",
    historyTitle: "Planningsgeschiedenis (alleen-lezen)",
    noHistoryMonth: "Nog geen planningsgeschiedenis voor deze maand. (Wordt opgeslagen wanneer de planning wordt berekend.)",
    historySource: "Alleen-lezen geschiedenis. Bron: maandelijkse plannings-CSV in /config/goodwe_tou/planning_YYYY-MM.csv",
    time: "Tijd",
    importPrice: "Inkoop €/kWh",
    exportPrice: "Verkoop €/kWh",
    mode: "Modus",
    reasonCol: "Reden",
    yesterday: "Gisteren",
    off: "Uit",
    chargeAction: "Laden",
    dischargeAction: "Ontladen",
    historyLoadFailed: (e) => `Geschiedenis laden mislukt: ${e}`,
    period: "Periode",
    source: "Bron",
    variableCosts: "Variabele kosten",
    consumptionCost: (kwh, price) => `Stroomverbruik ${kwh} à ${price}`,
    purchaseFee: (kwh, price) => `Inkoopvergoeding ${kwh} à ${price}`,
    energyTax: (kwh, price) => `Energiebelasting ${kwh} à ${price}`,
    subtotalExclVat: "Subtotaal excl. btw",
    feedInProduction: "Teruglevering (productie)",
    production: (kwh, price) => `Productie ${kwh} à ${price}`,
    salesFee: (kwh, price) => `Verkoopvergoeding ${kwh} à ${price}`,
    fixedCosts: "Vaste kosten",
    systemMgmtCost: (days, rate) => `Systeembeheerkosten ${days} dagen à €${rate}/dag`,
    supplyMonthly: "Vaste leveringskosten 1 maand",
    taxReduction: (days, rate) => `Vermindering energiebelasting ${days} dagen à €${rate}/dag`,
    vat: (pct) => `Btw (${pct}%)`,
    totalInclVat: "Totaal incl. btw",
    invoiceNote: "Berekend uit de eigen maandelijkse CSV in /config/goodwe_tou (P1 kwartiercounter-verschillen × prijs).",
    errorWith: (e) => `Fout: ${e}`,
  },
  en: {
    title: "Charge planning using day-ahead electricity prices",
    titleShort: "Charge planning",
    titleInfo: "Using day-ahead electricity prices",
    autoRecalc: "auto recalc every 15 min",
    paused: "Paused",
    autoRecalcTitle: "Recalculate the cheapest hours every 15 minutes; windows stay as they are",
    autoRecalcOffTitle: "Automatic recalculation is off; click to recalculate every 15 minutes",
    writeBlocked: "Read-only: writing to the inverter is blocked. Click to enable read/write.",
    writeAllowed: "Read/write: writing to the inverter is allowed. Click to enable read-only.",
    read: "Read from inverter",
    reading: "Reading from inverter...",
    readOk: "Read from inverter OK",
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
    calculating: "Calculating...",
    initializing: "Initializing...",
    manualModeAggressive: "Aggressive $$ mode: 30% SOC floor, PV first, profitable charge/discharge",
    manualModePermanent: "Manual mode: automatic recalculation off until re-enabled",
    manualModeUntilTomorrow: "Manual mode: automatic recalculation off until tomorrow",
    replanFailed: "Automatic recalculation failed",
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
    pause: "standby",
    pauseReasonFallback: "1% charge to hold the battery for the peak time; the grid supplies the house load.",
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
    compareTitle: "Todays plan",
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
    clickTimeline: "Click timeline to set start for new scheme, then + Add scheme",
    addScheme: "Add scheme",
    pastLocked: "Past window is locked",
    locked: "Locked",
    currentMode: "Current mode",
    autoModeShort: "Automatic mode",
    switchToManual: "Switch to manual to change",
    today: "Today",
    tomorrow: "Tomorrow",
    clickToChange: "click to change",
    clickToDelete: "Click to delete",
    clickToActivate: "Click to activate",
    socAtMidnight: "SOC at midnight",
    socNow: "SOC now",
    estimatedSoc: "Estimated SOC",
    socMidnightEstimate: "Estimated SOC at midnight",
    kwhStored: "kWh stored",
    usableAboveMin: "kWh usable above",
    minSoc: "min SOC",
    priceLabel: "Price",
    expectedLabel: "Expected",
    expectedCosts: "Expected costs",
    estimatedCost: "Estimated cost",
    used: "Used",
    protectiveCharge: "Protective charge",
    predictedCost: "Predicted cost",
    charging: "Charging",
    discharging: "Discharging",
    holdCharge: "Standby (1% charge)",
    selfConsumptionMode: "Self consumption mode",
    monthlyFixed: "Monthly fixed",
    total: "Total",
    todayCostTitle: "Today = electricity (24h, import − export). Monthly fixed = network + supplier (monthly base, not per kWh). Total = today electricity + monthly fixed.",
    tomorrowCostTitle: "Tomorrow = electricity (24h, import − export). Monthly fixed = network + supplier (monthly base, not per kWh). Total = tomorrow electricity + monthly fixed.",
    copyTodayTomorrow: "Copy today → tomorrow",
    copyTomorrowToday: "Copy tomorrow → today",
    testButton: "Test",
    testToday: "Test today",
    testTomorrow: "Test tomorrow",
    testTodayTitle: "Test temperature today",
    testTomorrowTitle: "Test temperature tomorrow",
    testTempAuto: "auto",
    testTempAutoOption: "Automatic (normal prediction)",
    testTempApply: "Apply",
    testPeakTitle: "Peak simulation",
    testPeakDayLabel: "Date (days ahead 0–6)",
    testPeakStartLabel: "Peak from (HH:MM)",
    testPeakEndLabel: "Peak until (HH:MM)",
    testPeakFactorLabel: "Multiplier factor (-10 to +10)",
    testPeakHint: "Choose a time span and factor; each date selection multiplies the prices in that span on that date by the factor. Press Test again for another time span/factor.",
    testPeakClear: "Reset simulation",
    testPeakNone: "No peak simulations active",
    testPeakDayShort: "Day",
    calcNeededTitle: "Something changed since the last calculation — click to recalculate.",
    calcUpToDateTitle: "No changes since the last calculation.",
    legendVisiblePanels: "Visible panels",
    legendVisiblePanelsTitle: "Choose how many day panels are visible: 2 shows today and tomorrow, the other panels stay hidden.",
    pvSummary: "PV",
    pvSaved: "saves",
    pvForecast: "PV forecast",
    pvSavings: "PV savings",
    pvSelfUse: "self-use",
    pvStored: "to battery",
    pvExport: "export",
    actionFailed: "Action failed",
    electricityCosts: "Electricity costs",
    expected: "Expected",
    waitingPrices: "Waiting for prices",
    fullDaySchedule: "Full day schedule (incl. ECO)",
    now: "Now",
    estSoc: "est. SOC",
    wiggleRoom: "wiggle room left",
    forecastOnly: "Planning view based on forecast prices — not written to the inverter",
    hintLabel: "Hint",
    chargeWord: "charge",
    dischargeWord: "discharge",
    nextChargeHint: "Next charge hint: {value}",
    moreInfo: "More info about planning decisions",
    loading: "Loading...",
    batteryPower: "Battery power",
    gridPowerP1: "Grid power (P1)",
    forceEcoMode: "Force ECO mode (battery compensates grid)",
    manualMode: "Manual mode",
    forcedBlockTitle: "Fixed BMS balancing block — drag to shift, duration fixed",
    readWriteStatus: "Read/write status",
    hold: "Hold",
    durationMinutes: "Duration (minutes)",
    add: "Add",
    removeSchemaTitle: "Remove scheme - select what to clear",
    todaySchemeScreen: "Today's scheme (screen/plan)",
    tomorrowSchemeScreen: "Tomorrow's scheme (screen/plan)",
    inverterSchemeWrite: "Inverter scheme (write to inverter)",
    remove: "Remove",
    month: "Month",
    invoiceTitle: "Invoice (from monthly CSV in /config/goodwe_tou)",
    historyTitle: "Planning history (read-only)",
    noHistoryMonth: "No planning history for this month yet. (Stored when planning is calculated.)",
    historySource: "Read-only history. Source: monthly planning CSV in /config/goodwe_tou/planning_YYYY-MM.csv",
    time: "Time",
    importPrice: "Import €/kWh",
    exportPrice: "Export €/kWh",
    mode: "Mode",
    reasonCol: "Reason",
    yesterday: "Yesterday",
    off: "Off",
    chargeAction: "Charge",
    dischargeAction: "Discharge",
    historyLoadFailed: (e) => `Failed to load history: ${e}`,
    period: "Period",
    source: "Source",
    variableCosts: "Variable costs",
    consumptionCost: (kwh, price) => `Consumption ${kwh} at ${price}`,
    purchaseFee: (kwh, price) => `Purchase fee ${kwh} at ${price}`,
    energyTax: (kwh, price) => `Energy tax ${kwh} at ${price}`,
    subtotalExclVat: "Subtotal excl. VAT",
    feedInProduction: "Feed-in (production)",
    production: (kwh, price) => `Production ${kwh} at ${price}`,
    salesFee: (kwh, price) => `Sales fee ${kwh} at ${price}`,
    fixedCosts: "Fixed costs",
    systemMgmtCost: (days, rate) => `System management costs ${days} days at €${rate}/day`,
    supplyMonthly: "Fixed supply costs 1 month",
    taxReduction: (days, rate) => `Energy tax reduction ${days} days at €${rate}/day`,
    vat: (pct) => `VAT (${pct}%)`,
    totalInclVat: "Total incl. VAT",
    invoiceNote: "Calculated from the integration's own monthly CSV in /config/goodwe_tou (P1 quarter-hour counter deltas × price).",
    errorWith: (e) => `Error: ${e}`,
  },
  de: {
    title: "Ladeplanung mit Day-Ahead-Strompreisen",
    titleShort: "Ladeplanung",
    titleInfo: "Mit Day-Ahead-Strompreisen",
    autoRecalc: "alle 15 Min. neu berechnen",
    paused: "Pausiert",
    autoRecalcTitle: "Alle 15 Minuten die günstigsten Stunden neu berechnen; Fenster bleiben unverändert",
    autoRecalcOffTitle: "Automatische Neuberechnung ist aus; klicken, um alle 15 Minuten neu zu berechnen",
    writeBlocked: "Nur Lesen: Schreiben auf den Wechselrichter ist blockiert. Klicken, um Lesen/Schreiben zu aktivieren.",
    writeAllowed: "Lesen/Schreiben: Schreiben auf den Wechselrichter ist erlaubt. Klicken, um Nur-Lesen zu aktivieren.",
    read: "Vom Wechselrichter lesen",
    reading: "Vom Wechselrichter lesen...",
    readOk: "Vom Wechselrichter gelesen",
    calc: "Günstigste Stunden berechnen",
    apply: "Auf Wechselrichter schreiben",
    applyOpt: "Schema anwenden",
    applying: "Auf Wechselrichter schreiben...",
    validating: "Auf Wechselrichter prüfen...",
    removeSchedule: "Zeitplan entfernen",
    notProgrammed: "Nicht mit dem optimalen Plan programmiert",
    programmed: "Mit dem optimalen Plan programmiert",
    programmedInfo: "Mit dem optimalen Plan programmiert",
    manualModeAuto: "Automatische Neuberechnung aktiv",
    calculating: "Berechnen...",
    initializing: "Initialisieren...",
    manualModeAggressive: "Aggressiver $$-Modus: 30%-SOC-Untergrenze, PV zuerst, profitables Laden/Entladen",
    manualModePermanent: "Manueller Modus: automatische Neuberechnung aus, bis wieder aktiviert",
    manualModeUntilTomorrow: "Manueller Modus: automatische Neuberechnung bis morgen aus",
    replanFailed: "Automatische Neuberechnung fehlgeschlagen",
    inverterQueueTitle: "An Wechselrichter (nächste 3, alle 15 Min. geprüft)",
    inverterQueueEmpty: "Keine aktiven Fenster",
    spread: "min. Spread",
    spreadTitle: "Minimaler Export-Spread über dem Einkaufspreis in Cent pro kWh. Ändern und dann \u201eGünstigste Stunden berechnen\u201c klicken.",
    batteryCost: "Batterieverlust",
    batteryCostTitle: "Batterieverschleißkosten pro kWh in Cent. Werden auf jede geladene oder entladene kWh aufgeschlagen.",
    rte: "RTE",
    rteTitle: "Round-Trip-Wirkungsgrad der Batterie in Prozent. Bei 85% gehen beim Laden und Entladen etwa 15% verloren.",
    maxPower: "max. Laden",
    maxPowerTitle: "Maximale Leistung, die dynamisches Laden anfordern darf, in kW. Der Wechselrichter sättigt bei etwa 7 kW; 70% und 100% liefern dasselbe.",
    dynamicBadge: "dynamisch",
    dynamicTitle: "Dieses Fenster folgt jede Minute dem Zähler: Es lädt mehr bei Einspeisung und weniger bei Bezug. Start, Ende und Tage bilden das Zeitfenster.",
    dayLabels: ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
    dayFull: [
      "Montag",
      "Dienstag",
      "Mittwoch",
      "Donnerstag",
      "Freitag",
      "Samstag",
      "Sonntag",
    ],
    noDays: "keine",
    everyDay: "jeden Tag",
    weekdays: "Mo\u2013Fr",
    weekend: "Sa\u2013So",
    todaySuffix: " (heute)",
    todayColumn: "Heute",
    tomorrowColumn: "Morgen",
    predicted: "prognostizierte Preise",
    hint: "Balken ziehen, um die Zeit zu ändern; Fenster dürfen sich nicht überschneiden.",
    charge: "laden",
    discharge: "entladen",
    extraCharge: "zusätzlich laden",
    pause: "Standby",
    pauseReasonFallback: "1% laden, um die Batterie für die Spitzenzeit zu halten; das Netz liefert den Hausverbrauch.",
    selfConsumption: "Eigenverbrauch",
    generalMode: "Allgemeinmodus",
    windowN: (n) => `Fenster ${n}`,
    notOn: (d) => `nicht am ${d}`,
    inactive: "inaktiv",
    expired: "abgelaufen",
    active: "aktiv",
    activate: "aktivieren",
    notActiveOn: (d) => `nicht aktiv am ${d}`,
    greyGeneral: "Grau = Allgemeinmodus (außerhalb der Fenster)",
    gridCharge: "Laden vom Netz",
    solarCharge: "Laden von Solar",
    noCharge: "Kein Laden",
    markerLegend: "Violett = Netz · grün = Solar",
    nowPrefix: "Jetzt: ",
    price: "Preis",
    whyTimes: "Warum diese Zeiten",
    windowPill: (n) => `Fenster ${n}`,
    planPill: "Plan",
    compareTitle: "Heutiger Plan",
    currentSchedule: "Vom Wechselrichter / manuell bearbeitet",
    optimizedSchedule: "Berechnetes Optimum",
    costEstimate: "Preisschätzung",
    reason: "Grund für die Abweichung vom programmierten Optimum; wir nutzen dies zur Verbesserung des Algorithmus",
    reasonTitle: "Warum weicht dieser Plan vom Optimum ab? Wird mit dem Plan protokolliert.",
    cancel: "Abbrechen",
    saveReason: "Bemerkung speichern",
    calcFirst: "Zuerst das Optimum berechnen.",
    appliedOptimum: "Berechnetes Optimum angewendet",
    costBasis: "Schätzung pro kW Batterieleistung",
    haUnavailable: "Home Assistant ist nicht verfügbar",
    clickTimeline: "Zeitleiste anklicken, um einen Start zu wählen, dann + Schema hinzufügen",
    addScheme: "Schema hinzufügen",
    pastLocked: "Vergangenes Fenster ist gesperrt",
    locked: "Gesperrt",
    currentMode: "Aktueller Modus",
    autoModeShort: "Automatikmodus",
    switchToManual: "Zum Ändern in den manuellen Modus wechseln",
    today: "Heute",
    tomorrow: "Morgen",
    clickToChange: "zum Ändern klicken",
    clickToDelete: "Zum Löschen klicken",
    clickToActivate: "Zum Aktivieren klicken",
    socAtMidnight: "SOC um Mitternacht",
    socNow: "SOC jetzt",
    estimatedSoc: "Geschätzter SOC",
    socMidnightEstimate: "Geschätzter SOC um Mitternacht",
    kwhStored: "kWh gespeichert",
    usableAboveMin: "kWh nutzbar über",
    minSoc: "Min.-SOC",
    priceLabel: "Preis",
    expectedLabel: "Erwartet",
    expectedCosts: "Erwartete Kosten",
    estimatedCost: "Geschätzte Kosten",
    used: "Verbraucht",
    protectiveCharge: "Schutzladen",
    predictedCost: "Prognostizierte Kosten",
    charging: "Laden",
    discharging: "Entladen",
    holdCharge: "Standby (1% laden)",
    selfConsumptionMode: "Eigenverbrauchsmodus",
    monthlyFixed: "Monatliche Fixkosten",
    total: "Gesamt",
    todayCostTitle: "Heute = Strom (24 Std., Import − Export). Monatliche Fixkosten = Netz + Anbieter (Monatsbasis, nicht pro kWh). Gesamt = heutiger Strom + monatliche Fixkosten.",
    tomorrowCostTitle: "Morgen = Strom (24 Std., Import − Export). Monatliche Fixkosten = Netz + Anbieter (Monatsbasis, nicht pro kWh). Gesamt = morgiger Strom + monatliche Fixkosten.",
    copyTodayTomorrow: "Heute nach morgen kopieren",
    copyTomorrowToday: "Morgen nach heute kopieren",
    testButton: "Test",
    testToday: "Heute testen",
    testTomorrow: "Morgen testen",
    testTodayTitle: "Testtemperatur heute",
    testTomorrowTitle: "Testtemperatur morgen",
    testTempAuto: "auto",
    testTempAutoOption: "Automatisch (normale Prognose)",
    testTempApply: "Anwenden",
    testPeakTitle: "Spitzensimulation",
    testPeakDayLabel: "Datum (Tage voraus 0–6)",
    testPeakStartLabel: "Spitze von (HH:MM)",
    testPeakEndLabel: "Spitze bis (HH:MM)",
    testPeakFactorLabel: "Multiplikationsfaktor (-10 bis +10)",
    testPeakHint: "Wähle eine Zeitspanne und einen Faktor; jede Datumsauswahl multipliziert die Preise dieser Zeitspanne an diesem Datum mit dem Faktor. Drücke erneut Test für eine andere Zeitspanne/einen anderen Faktor.",
    testPeakClear: "Simulation zurücksetzen",
    testPeakNone: "Keine Spitzensimulationen aktiv",
    testPeakDayShort: "Tag",
    calcNeededTitle: "Seit der letzten Berechnung hat sich etwas geändert — zum Neuberechnen klicken.",
    calcUpToDateTitle: "Keine Änderungen seit der letzten Berechnung.",
    legendVisiblePanels: "Sichtbare Fenster",
    legendVisiblePanelsTitle: "Wähle, wie viele Tagesfenster sichtbar sind: 2 zeigt heute und morgen, die übrigen Fenster bleiben verborgen.",
    pvSummary: "PV",
    pvSaved: "spart",
    pvForecast: "PV-Prognose",
    pvSavings: "PV-Ersparnis",
    pvSelfUse: "Eigenverbrauch",
    pvStored: "in Batterie",
    pvExport: "Einspeisung",
    actionFailed: "Aktion fehlgeschlagen",
    electricityCosts: "Stromkosten",
    expected: "Erwartet",
    waitingPrices: "Warte auf Preise",
    fullDaySchedule: "Ganztagesplan (inkl. ECO)",
    now: "Jetzt",
    estSoc: "geschätzter SOC",
    wiggleRoom: "Spielraum übrig",
    forecastOnly: "Planungsansicht auf Basis der Prognosepreise — wird nicht auf den Wechselrichter geschrieben",
    hintLabel: "Hinweis",
    chargeWord: "laden",
    dischargeWord: "entladen",
    nextChargeHint: "Nächster Ladehinweis: {value}",
    moreInfo: "Mehr Infos zu Planungsentscheidungen",
    loading: "Laden...",
    batteryPower: "Batterieleistung",
    gridPowerP1: "Netzleistung (P1)",
    forceEcoMode: "ECO-Modus erzwingen (Batterie gleicht Netz aus)",
    manualMode: "Manueller Modus",
    forcedBlockTitle: "Fester BMS-Balancierungsblock — zum Verschieben ziehen, Dauer fest",
    readWriteStatus: "Lese-/Schreibstatus",
    hold: "Halten",
    durationMinutes: "Dauer (Minuten)",
    add: "Hinzufügen",
    removeSchemaTitle: "Schema entfernen - Auswahl löschen",
    todaySchemeScreen: "Heutiges Schema (Anzeige/Plan)",
    tomorrowSchemeScreen: "Morgiges Schema (Anzeige/Plan)",
    inverterSchemeWrite: "Wechselrichterschema (auf Wechselrichter schreiben)",
    remove: "Entfernen",
    month: "Monat",
    invoiceTitle: "Rechnung (aus monatlicher CSV in /config/goodwe_tou)",
    historyTitle: "Planungshistorie (schreibgeschützt)",
    noHistoryMonth: "Noch keine Planungshistorie für diesen Monat. (Wird bei der Planberechnung gespeichert.)",
    historySource: "Schreibgeschützte Historie. Quelle: monatliche Planungs-CSV in /config/goodwe_tou/planning_YYYY-MM.csv",
    time: "Zeit",
    importPrice: "Import €/kWh",
    exportPrice: "Export €/kWh",
    mode: "Modus",
    reasonCol: "Grund",
    yesterday: "Gestern",
    off: "Aus",
    chargeAction: "Laden",
    dischargeAction: "Entladen",
    historyLoadFailed: (e) => `Historie konnte nicht geladen werden: ${e}`,
    period: "Zeitraum",
    source: "Quelle",
    variableCosts: "Variable Kosten",
    consumptionCost: (kwh, price) => `Verbrauch ${kwh} à ${price}`,
    purchaseFee: (kwh, price) => `Bezugsgebühr ${kwh} à ${price}`,
    energyTax: (kwh, price) => `Energiesteuer ${kwh} à ${price}`,
    subtotalExclVat: "Zwischensumme excl. MwSt.",
    feedInProduction: "Einspeisung (Erzeugung)",
    production: (kwh, price) => `Erzeugung ${kwh} à ${price}`,
    salesFee: (kwh, price) => `Verkaufsgebühr ${kwh} à ${price}`,
    fixedCosts: "Fixkosten",
    systemMgmtCost: (days, rate) => `Systemmanagementkosten ${days} Tage à €${rate}/Tag`,
    supplyMonthly: "Feste Lieferkosten 1 Monat",
    taxReduction: (days, rate) => `Energiesteuerermäßigung ${days} Tage à €${rate}/Tag`,
    vat: (pct) => `MwSt. (${pct}%)`,
    totalInclVat: "Gesamt inkl. MwSt.",
    invoiceNote: "Berechnet aus der eigenen monatlichen CSV in /config/goodwe_tou (P1-Viertelstunden-Zählerdifferenzen × Preis).",
    errorWith: (e) => `Fehler: ${e}`,
  },
};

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
  ha-card { position: relative; padding: 16px; user-select: text; -webkit-user-select: text; }
  button, input, select, textarea, .handle, .modebtn, .rw-indicator, .addbtn, .delbtn { user-select: none; -webkit-user-select: none; }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
  .title-block { flex: 1 1 100%; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .title-wrap { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; flex: 1 1 auto; }
  .title { font-size: 1.25rem; font-weight: 700; line-height: 1.2; color: var(--primary-text-color); user-select: text; -webkit-user-select: text; cursor: text; }
  .title-info { display: flex; flex-direction: column; gap: 1px; font-size: .8rem; line-height: 1.35; color: var(--secondary-text-color); user-select: text; -webkit-user-select: text; }
  .title-info-line { white-space: normal; overflow-wrap: anywhere; }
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
  .modebtn.manual.aggressive { background: #2e7d32; border-color: #2e7d32; color: #fff; }
  .modebtn.manual.permanent { background: var(--error-color, #dc2626); border-color: var(--error-color, #dc2626); color: #fff; }
  .modebtn.manual.until_tomorrow { background: #f59e0b; border-color: #f59e0b; color: #111; }
  .calc-toast { position: fixed; left: 50%; top: 20px; transform: translateX(-50%); z-index: 10050; background: #1565c0; color: #fff; padding: 40px 72px; border-radius: 999px; box-shadow: 0 32px 96px rgba(0,0,0,.45); font: 600 3.6rem/1.2 system-ui, sans-serif; pointer-events: none; letter-spacing: .01em; max-width: 92vw; text-align: center; }
  .replan-warn { color: var(--error-color, #dc2626); --mdc-icon-size: 20px; display: inline-flex; align-items: center; justify-content: center; cursor: help; }
  .rw-indicator { width: 32px; height: 32px; padding: 0; border-radius: 50%; border: 1px solid transparent; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; font: inherit; }
  .rw-indicator.ro { background: #e53935; border-color: #e53935; color: #fff; }
  .rw-indicator.rw { background: #43a047; border-color: #43a047; color: #fff; }
  .rw-indicator ha-icon { --mdc-icon-size: 20px; }

  .plans { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .plan { padding: 12px; border: 1px solid var(--divider-color); border-radius: 12px; background: var(--secondary-background-color); }
  .plan.forecast-plan { border-style: dashed; }
  .planhead { margin: 0 0 4px; font-size: .86rem; font-weight: 600; color: var(--primary-text-color); }
  .soc { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; min-height: 22px; height: auto; margin-bottom: 8px; }
  .soc ha-icon { --mdc-icon-size: 20px; color: var(--primary-color); flex: none; }
  .soc .btemp { display:flex; align-items:center; gap:2px; font-size:.72rem; color:var(--secondary-text-color); white-space:nowrap; }
  .soc .btemp .ticon { --mdc-icon-size: 18px; color: var(--primary-text-color, #fff); }
  .soc .btemp.cold, .soc .btemp.cold .ticon { color: #42a5f5; }
  .soc .btemp.hot, .soc .btemp.hot .ticon { color: #ef5350; }
  .soc .btemp .tvals { font-variant-numeric: tabular-nums; }
  .soc .bvolt { display: inline-flex; align-items: center; gap: 5px; font-size: .72rem; color: var(--secondary-text-color); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .soc .bvolt ha-icon { --mdc-icon-size: 17px; color: var(--secondary-text-color); }
  .soc .bvolt .vitem.warn { color: #ef6c00; font-weight: 700; }
  .soc .bvolt .vitem.danger { color: #d32f2f; font-weight: 800; }
  .soc .label { font-size: .72rem; color: var(--secondary-text-color); white-space: nowrap; min-width: 90px; }
  .soc .pct { font-size: 1rem; font-weight: 700; font-variant-numeric: tabular-nums; min-width: 42px; white-space: normal; line-height: 1.25; flex: 1 1 auto; }
  .soc .track { position: relative; flex: 0 0 45%; margin-left: auto; height: 16px; border-radius: 8px; overflow: hidden; background: linear-gradient(90deg, #dc2626 0%, #f59e0b 50%, #16a34a 100%); }
  .soc .tail { position: absolute; top: 0; right: 0; bottom: 0; background: rgba(0, 0, 0, .55); }
  .soc .mark { position: absolute; top: 0; bottom: 0; width: 2px; background: #fff; }
  .soc.battery-status { flex: 0 1 auto; margin: 0; padding: 7px 10px; border: 1px solid var(--divider-color); border-radius: 8px; background: var(--secondary-background-color); align-content: center; }
  .prices.has-socbar { grid-template-columns: 34px 1fr 34px 16px; }
  .prices.no-soc-axis { grid-template-columns: 34px 1fr; }
  .soc-side { position: relative; display: flex; align-items: center; justify-content: center; outline: none; cursor: pointer; }
  .soc-side .vbar { position: relative; width: 10px; height: 100%; max-height: 230px; border-radius: 5px; overflow: hidden; background: linear-gradient(0deg, #dc2626 0%, #f59e0b 50%, #16a34a 100%); box-shadow: inset 0 0 0 1px rgba(0,0,0,.12); }
  .soc-side .vtail { position: absolute; left: 0; right: 0; top: 0; background: rgba(0, 0, 0, .55); }
  .soc-side .vmark { position: absolute; left: 0; right: 0; height: 2px; background: #fff; box-shadow: 0 0 3px rgba(0,0,0,.6); }
  .soc-side .soc-popup { display: none; position: absolute; right: calc(100% + 9px); top: 50%; transform: translateY(-50%); width: 245px; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color, #fff); color: var(--primary-text-color); box-shadow: 0 4px 16px rgba(0,0,0,.3); font-size: .72rem; line-height: 1.45; white-space: pre-line; z-index: 25; pointer-events: none; }
  .soc-side:hover .soc-popup, .soc-side:focus .soc-popup, .soc-side.show .soc-popup { display: block; }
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
  .prices .plot.predicted-prices { background: color-mix(in srgb, var(--secondary-background-color) 80%, #9e9e9e 20%); }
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
  .prices .plot .pv-summary { position: absolute; top: 4px; left: 6px; z-index: 4; pointer-events: none; font-size: .66rem; font-weight: 600; color: #b26a00; background: rgba(255,255,255,.72); border-radius: 5px; padding: 1px 5px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  @media (prefers-color-scheme: dark) { .prices .plot .pv-summary { color: #ffcc66; background: rgba(0,0,0,.42); } }
  .prices .plot .gas-summary { position: absolute; top: 22px; left: 6px; z-index: 4; pointer-events: none; font-size: .66rem; font-weight: 600; color: var(--energy-gas-color, #8E021B); background: rgba(255,255,255,.76); border-radius: 5px; padding: 1px 5px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  @media (prefers-color-scheme: dark) { .prices .plot .gas-summary { color: #ff8a80; background: rgba(0,0,0,.45); } }
  .planner-top { display: flex; flex-wrap: wrap; align-items: stretch; gap: 10px; margin: 8px 0 10px; }
  .planner-top .graph-legend { flex: 1 1 360px; margin: 0; }
  .graph-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 7px 14px; margin: 8px 0 10px; padding: 7px 10px; border: 1px solid var(--divider-color); border-radius: 8px; background: var(--secondary-background-color); font-size: .74rem; color: var(--secondary-text-color); }
  .graph-legend label { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; user-select: none; white-space: nowrap; }
  .graph-legend input { margin: 0; accent-color: var(--primary-color); }
  .graph-legend .lg-swatch { display: inline-block; flex: none; }
  .graph-legend .lg-swatch.price { width: 12px; height: 12px; border-radius: 3px; background: linear-gradient(90deg, #42a5f5, #ef5350); }
  .graph-legend .lg-swatch.house { width: 16px; height: 0; border-top: 2px solid #90a4ae; }
  .graph-legend .lg-swatch.pv { width: 12px; height: 10px; border-radius: 2px; background: var(--energy-solar-color, #ff9800); opacity: .65; }
  .graph-legend .lg-swatch.gas { width: 16px; height: 0; border-top: 3px solid var(--energy-gas-color, #8E021B); }
  .graph-legend .lg-swatch.soc { width: 16px; height: 0; border-top: 2px solid #4fc3f7; }
  .graph-legend .visible-panels-wrap { margin-left: auto; display: inline-flex; align-items: center; gap: 6px; }
  .graph-legend .visible-panels-wrap select { font: inherit; font-size: .74rem; padding: 2px 5px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color, var(--secondary-background-color)); color: var(--primary-text-color); }
  .ruler,
  .band,
  .wtrack { margin-left: 38px; margin-right: 38px; }

  .band { position: relative; height: 28px; border-radius: 6px; background: var(--secondary-background-color); overflow: hidden; margin-bottom: 4px; display:flex; cursor: pointer; user-select:none; }
  .band .slot { flex:1 1 0; height:100%; border-right:1px solid rgba(255,255,255,0.04); box-sizing:border-box; }
  .band .slot.charge { background: linear-gradient(180deg, #ef5350, #b71c1c); }
  .band .slot.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .band .slot.extra_charge { background: linear-gradient(180deg, #ab47bc, #6a1b9a); }
  .band .slot.protective_charge { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .band .slot.pause { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .band .slot.forced { background: #34d5eb !important; }
  .band .slot.off { background: transparent; }
  .band .now { position: absolute; top: -2px; bottom: -2px; width: 2px; background: var(--primary-color); z-index: 2; pointer-events:none; }
  .band .pending { position: absolute; top: -2px; bottom: -2px; width: 3px; background: #ff9800; z-index: 3; pointer-events:none; }
  .bandcap { display: flex; justify-content: space-between; gap: 10px; font-size: .86rem; color: var(--secondary-text-color); margin-bottom: 10px; }
  .bandcap .nowmode { font-weight: 600; color: var(--primary-text-color); }
  .daycost { font-size: .86rem; color: var(--secondary-text-color); margin: -4px 0 8px; min-height: 1em; font-variant-numeric: tabular-nums; }
  .addrow { margin: 4px 0 8px; position: relative; }
  .addbtn { font: inherit; font-size: .78rem; padding: 4px 10px; border-radius: 8px; border: 1px solid #2e7d32; background: #2e7d32; color: #fff; cursor: pointer; }
  .addbtn.calcbtn { margin-left: 8px; background: var(--secondary-background-color); border-color: var(--divider-color); color: var(--primary-text-color); }
  .addbtn.calcbtn.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .addbtn.applybtn { margin-left: 8px; background: var(--secondary-background-color); border-color: var(--divider-color); color: var(--primary-text-color); }
  .addbtn.applybtn.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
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
  .wcost { font-size: .72rem; color: var(--secondary-text-color); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .wcost.gain { color: #4caf50; }
  .wcost.cost { color: #ef5350; }
  .wcost.reason { flex-basis: 100%; white-space: normal; line-height: 1.3; color: var(--secondary-text-color); }
  .spacer { flex: 1 1 auto; }
  .wtag { font-size: .7rem; color: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .wtag.expired { color: var(--warning-color, #ff9800); }
  .wtag.dynamic { color: var(--primary-color, #03a9f4); font-weight: 600; }
  .wtag.forced { color: #34d5eb; font-weight: 700; }
  button.toggle { font: inherit; font-size: .7rem; padding: 2px 9px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--secondary-text-color); cursor: pointer; }
  button.toggle.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.daysbtn { font: inherit; font-size: .7rem; padding: 1px 6px; border-radius: 6px; border: 1px dashed var(--divider-color); background: transparent; color: var(--secondary-text-color); cursor: pointer; }

  .wtrack { position: relative; height: 16px; margin-top: 4px; border-radius: 6px; background: var(--secondary-background-color); overflow: hidden; }
  .wtrack .bar { position: absolute; top: 2px; bottom: 2px; border-radius: 4px; background: var(--disabled-color, #9e9e9e); min-width: 8px; }
  .wtrack .bar.charge { background: linear-gradient(180deg, #ef5350, #b71c1c); }
  .wtrack .bar.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .wtrack .bar.pause { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .wtrack .bar.forced { background: #34d5eb !important; cursor: grab; }
  .wtrack .bar.forced .blabel { color: #102027; text-shadow: none; }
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
  .band .bar.discharge { background: linear-gradient(180deg, #66bb6a, #1b5e20); }
  .band .bar.pause { background: linear-gradient(180deg, #42a5f5, #1565c0); }
  .band .bar.forced { background: #34d5eb !important; cursor: grab; }
  .band .bar.forced .blabel { color: #102027; text-shadow: none; }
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
  .actions button.test-active { background: #6a1b9a; border-color: #6a1b9a; color: #fff; }
  .actions button ha-icon { --mdc-icon-size: 18px; color: var(--primary-color); vertical-align: -3px; margin-right: 4px; }
  .actions button:active { transform: translateY(1px); }
  .actions.test-actions { margin-top: 8px; flex-wrap: nowrap; }
  .actions.test-actions button { flex: 1 1 50%; }
  .apply-checks { min-height: 1em; margin-top: 6px; font-size: .9rem; font-weight: 700; color: var(--success-color, #16a34a); letter-spacing: .18em; }
  .apply-status { display:none; margin-top:6px; padding:8px 10px; border-radius:8px; background: var(--secondary-background-color); color: var(--primary-text-color); font-size:.82rem; }
  .apply-status.show { display:block; }
  .apply-status.wait { font-size:1.1rem; font-weight:700; color:#2196f3; animation: gw-blink 1s linear infinite; }
  @keyframes gw-blink { 0%,100%{opacity:1} 50%{opacity:.25} }
  .programmed-info { margin-top: 4px; font-size: .82rem; color: var(--secondary-text-color); display: none; align-items: center; gap: 6px; }
  .programmed-info.show { display: inline-flex; }
  .programmed-info .info { display:inline-flex; align-items:center; justify-content:center; width:16px; height:16px; border-radius:50%; border:1px solid var(--secondary-text-color); font-size:.72rem; font-weight:700; line-height:1; }
  .inverter-queue { margin-top: 6px; font-size: .78rem; color: var(--secondary-text-color); line-height: 1.4; white-space: pre-line; font-variant-numeric: tabular-nums; user-select: text; -webkit-user-select: text; }
  .inverter-queue::first-line { font-weight: 600; color: var(--primary-text-color); }
  .economics { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 10px; }
  .economics label { flex: 1 1 30%; display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--secondary-text-color); }
  .economics label input { flex: 1 1 auto; min-width: 44px; width: 56px; padding: 6px 4px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color, var(--secondary-background-color)); color: var(--primary-text-color); font: inherit; text-align: right; }
  .error { color: var(--error-color, #d32f2f); font-size: .8rem; margin-top: 8px; min-height: 1em; }
  .reason-modal { display: none; position: absolute; inset: 0; z-index: 10; align-items: center; justify-content: center; background: rgba(0,0,0,.45); }
  .reason-modal.show { display: flex; }
  .reason-modal-box { width: min(420px, 92%); padding: 16px; border-radius: 12px; background: var(--card-background-color); color: var(--primary-text-color); box-shadow: 0 6px 24px rgba(0,0,0,.3); }
  #addSchemeModal { position: fixed; inset: 0; z-index: 10000; background: transparent; align-items: flex-start; justify-content: flex-start; }
  #addSchemeModal.show { display: block; }
  #addSchemeModal .reason-modal-box { position: fixed; width: min(340px, calc(100vw - 16px)); max-height: calc(100vh - 16px); overflow-y: auto; padding: 12px; box-shadow: 0 8px 28px rgba(0,0,0,.38); }
  .reason-modal-box label { display: block; margin-bottom: 8px; font-size: .86rem; }
  .reason-modal-box textarea { width: 100%; box-sizing: border-box; padding: 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; font-size: .9rem; resize: vertical; }
  .reason-modal-box select.templist { width: 100%; box-sizing: border-box; padding: 4px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; font-size: .9rem; }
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
    this._lastHeavySig = null;
    this._lastLiveSig = null;
    this._pendingHeavy = false;
    this._hassSchedule = 0;
    this._dirty = false;
    this._calcDirty = false;
    this._calcBaselineSig = null;
    this._inverterRows = false;
    this._drag = null;
    this._plan = "today";
    this._plans = {};
    for (const key of ["today", "tomorrow", "d2", "d3", "d4", "d5", "d6"]) {
      this._plans[key] = {
        segs: [],
        rows: [],
        day: 0,
        dayOffset: 0,
        order: [],
        orderKey: "",
        panelEl: null,
        socEl: null,
        headEl: null,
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
    this._pricesUsingTomorrowFallback = false;
    this._seriesVisibility = { ...LEGEND_DEFAULT };
    this._loadLegendState();
    try {
      const storedPanels = parseInt(localStorage.getItem(VISIBLE_PANELS_STORAGE_KEY), 10);
      this._visiblePanelCount = Number.isFinite(storedPanels) ? Math.max(1, Math.min(7, storedPanels)) : 7;
    } catch (_) {
      this._visiblePanelCount = 7;
    }
    this._legendEventHandler = (event) => this._applyLegendState(event && event.detail);
    window.addEventListener("goodwe-tou-planner-legend", this._legendEventHandler);
    this._pvForecastCache = null;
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
    this._expectedDayStart = {};
    this._forecastSocPoints = [];
    this._actualSocPoints = [];
    this._forecastSocAt = 0;
    this._pvToday = { at: 0, kwhBySlot: null };
    this._socProfileSeq = 0;
    this._profilePayload = null;
    this._planningHintAt = 0;
    this._planningHintSeq = 0;
    this._planningHintWindows = [];
    this._planningHintDays = {};
    this._testTodayTemp = null;
    this._testTomorrowTemp = null;
    this._testPeaks = [];
    this._testPeakLastDay = 0;
    this._testPeakLastStart = "18:00";
    this._testPeakLastEnd = "22:00";
    this._testPeakLastFactor = 1;
    this._rawPriceSlots = null;
    this._testModalWhich = null;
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
    this._costCurrent = null;
    this._costOptimal = null;
    this._applying = false;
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
      const r = await fetch(`/goodwe_tou/goodwe-tou-planner-card.js?_=${Date.now()}`, { cache: "no-store" });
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
    this._checkVersion();
    this._prefix = this._config.prefix || PREFIX_DEFAULT;
    this._langOverride = this._config.language || null;
    this._title = this._config.title || null;
    this._priceEntity = this._config.price_entity || null;
    this._socEntity = this._config.soc_entity || null;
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
    this._manualOnly = !!this._config.manual_only;
    this._built = false;
    if (this._hass) this._build();
  }

  _socEntityId() {
    if (this._config && this._config.soc_entity) return this._config.soc_entity;
    const planState = this._state ? this._state(this._entity("sensor", "plan")) : null;
    const configured = planState && planState.attributes && planState.attributes.soc_entity;
    if (configured) return configured;
    return this._socEntity || "sensor.goodwe_effective_soc";
  }

  _hassSignatures(hass) {
    const st = (id) => (id && hass && hass.states ? hass.states[id] : undefined);
    const sigOf = (id) => {
      const s = st(id);
      if (!s) return "missing";
      const a = s.attributes || {};
      return `${s.state}|${s.last_updated || ""}|${a.initializing ? 1 : 0}`;
    };
    const ent = (domain, suffix) => `${domain}.${this._prefix}_${suffix}`;
    const planId = ent("sensor", "plan");
    const heavyIds = [
      planId,
      this._priceEntity,
      ent("sensor", "stroomprijzen"),
      this._profileEntityId(),
      "sensor.battery_controller_pv_voorspelling",
      ent("switch", "dynamic_charge"),
      ent("switch", "block_write"),
      ent("switch", "eco_mode"),
      "number.goodwe_depth_of_discharge_on_grid",
      "number.goodwe_time_of_use_battery_capacity_kwh",
      "number.goodwe_time_of_use_battery_count",
      "number.goodwe_time_of_use_battery_cost",
      "number.goodwe_time_of_use_rte",
    ];
    for (let n = 1; n <= MAX_WINDOWS; n++) {
      heavyIds.push(
        ent("time", `window_${n}_start`),
        ent("time", `window_${n}_stop`),
        ent("number", `window_${n}_power`),
        ent("text", `window_${n}_days`)
      );
    }
    const planState = st(planId);
    const pa = (planState && planState.attributes) || {};
    const planExtra = `${pa.planned_at || ""}|${pa.planner_manual_mode || ""}|${
      pa.auto_replan_error ? "err" : ""
    }|${(pa.windows || []).length}|${(pa.tomorrow && pa.tomorrow.windows || []).length}|${
      (pa.rolling_windows || []).length
    }`;
    const heavy = heavyIds.filter(Boolean).map(sigOf).join(";") + "|" + planExtra;
    const liveIds = [
      this._socEntityId(),
      "sensor.battery_state_of_charge",
      "sensor.battery_power",
      "sensor.meter_active_power_total",
      "sensor.p1_meter_power",
      "sensor.pv_power",
      "sensor.pv1_power",
      "sensor.pv2_power",
      "sensor.house_consumption",
      "sensor.battery_min_cell_temperature",
      "sensor.battery_max_cell_temperature",
      "sensor.battery_min_cell_voltage",
      "sensor.battery_max_cell_voltage",
      "sensor.goodwe_time_of_use_laagste_celspanning",
      "sensor.p1_meter_energy_import",
      "sensor.p1_meter_energy_export",
    ];
    const live = Array.from(new Set(liveIds.filter(Boolean))).map(sigOf).join(";");
    return { heavy, live };
  }

  set hass(hass) {
    this._hass = hass;
    const lang = this._resolveLang(hass);
    if (lang !== this._lang) {
      this._lang = lang;
      this._built = false;
      this._lastHeavySig = null;
      this._lastLiveSig = null;
    }
    if (!this._built) this._build();
    if (!this._built) return;
    const sigs = this._hassSignatures(hass);
    const heavyChanged = sigs.heavy !== this._lastHeavySig;
    const liveChanged = sigs.live !== this._lastLiveSig;
    if (!heavyChanged && !liveChanged) return;
    if (heavyChanged) this._pendingHeavy = true;
    if (this._hassSchedule) return;
    this._hassSchedule = setTimeout(() => {
      this._hassSchedule = 0;
      const doHeavy = this._pendingHeavy;
      this._pendingHeavy = false;
      if (!this._built || !this._hass) return;
      const latest = this._hassSignatures(this._hass);
      if (doHeavy && latest.heavy !== this._lastHeavySig) {
        this._lastHeavySig = latest.heavy;
        this._lastLiveSig = latest.live;
        this._applyHass();
      } else if (latest.live !== this._lastLiveSig) {
        this._lastLiveSig = latest.live;
        this._applyLiveHass();
      }
    }, heavyChanged ? 120 : 250);
  }

  _applyLiveHass() {
    if (!this._built) return;
    this._renderModes();
    this._renderPower();
    this._renderGrid();
    this._renderCostChips();
    this._renderSoc();
    this._renderApplyButtons();
    this._renderTestButtons();
    this._syncInitializingToast();
  }

  _applyHass() {
    this._now = new Date();
    this._todayIdx = weekdayIndex(this._now);
    this._loadExpectedSoc();
    this._loadP1Today();
    this._loadPvToday();
    void this._loadGasSeries();

    const priceState = this._priceEntity ? this._state(this._priceEntity) : undefined;
    const integrationPriceState = this._state(this._entity("sensor", "stroomprijzen"));
    const priceSig = `${priceState ? priceState.last_updated : ""}|${integrationPriceState ? integrationPriceState.last_updated : ""}`;
    if (priceSig !== this._priceSig) {
      const hadTomorrowFallback = this._pricesUsingTomorrowFallback === true;
      this._priceSig = priceSig;
      this._planningHintAt = 0;
      this._priceSlots = this._detectPrices();
      if (hadTomorrowFallback && !this._pricesUsingTomorrowFallback) {
        void this._calc();
      }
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
    this._refreshCalcDirty();
    this._renderModes();
    this._renderPower();
    this._renderGrid();
    this._renderCostChips();
    this._renderCompare();
    this._renderReasons();
    this._renderApplyButtons();
    this._renderTestButtons();
    this._renderForecastDays();
    this._syncInitializingToast();
    void this._loadPlanningHints();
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
    if (this._langOverride) return resolveLangCode(this._langOverride);
    if (window.goodweTouLang) return window.goodweTouLang(hass);
    const candidates = hass ? [hass.language, hass.locale && hass.locale.language, hass.user && hass.user.language, hass.selectedLanguage, document?.documentElement?.lang, navigator?.language] : [];
    let userLang = candidates.find(v => v && String(v).toLowerCase().startsWith('nl')) || candidates.find(v => v);
    if (userLang) return resolveLangCode(userLang);
    return "en";
  }

  _tf(key, fallback) {
    const value = this._t(key);
    return !value || value === key ? fallback : value;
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

  _loadLegendState() {
    let stored = {};
    try {
      const raw = localStorage.getItem(LEGEND_STORAGE_KEY);
      if (raw) stored = JSON.parse(raw) || {};
    } catch (_) {
      stored = {};
    }
    this._seriesVisibility = { ...LEGEND_DEFAULT };
    for (const key of Object.keys(LEGEND_DEFAULT)) {
      if (typeof stored[key] === "boolean") this._seriesVisibility[key] = stored[key];
    }
  }

  _seriesVisible(key) {
    return !this._seriesVisibility || this._seriesVisibility[key] !== false;
  }

  _legendHtml() {
    const items = [
      ["price", this._tf("legendPrice", "Price")],
      ["house", this._tf("legendHouse", "House load")],
      ["pv", this._tf("legendPv", "PV forecast")],
      ["gas", this._tf("gasLabel", "Gas")],
      ["soc", this._tf("legendSoc", "SOC")],
    ];
    const panelOptions = Array.from({ length: 7 }, (_, i) => i + 1)
      .map((n) => `<option value="${n}" ${n === Number(this._visiblePanelCount) ? "selected" : ""}>${n}</option>`)
      .join("");
    return `<div class="graph-legend" id="graph_legend">${items
      .map(
        ([key, label]) =>
          `<label><input type="checkbox" data-series="${key}" ${this._seriesVisible(key) ? "checked" : ""}> <span class="lg-swatch ${key}"></span>${escapeHtml(label)}</label>`
      )
      .join("")}<span class="visible-panels-wrap"><label title="${escapeHtml(this._t("legendVisiblePanelsTitle") || "Choose how many day panels are visible: 2 shows today and tomorrow, the other panels stay hidden.")}">${escapeHtml(this._t("legendVisiblePanels") || "Visible panels")} <select id="visible_panel_count">${panelOptions}</select></label></span></div>`;
  }

  _applyLegendState(detail) {
    if (detail && typeof detail === "object") {
      for (const key of Object.keys(LEGEND_DEFAULT)) {
        if (typeof detail[key] === "boolean") this._seriesVisibility[key] = detail[key];
      }
    }
    const root = this.shadowRoot;
    if (root) {
      root.querySelectorAll("#graph_legend input[data-series]").forEach((cb) => {
        cb.checked = this._seriesVisible(cb.dataset.series);
      });
    }
    this._refreshLegendPlots();
  }

  _setSeriesVisible(key, visible) {
    this._seriesVisibility[key] = !!visible;
    try {
      localStorage.setItem(LEGEND_STORAGE_KEY, JSON.stringify(this._seriesVisibility));
    } catch (_) {}
    window.dispatchEvent(
      new CustomEvent("goodwe-tou-planner-legend", {
        detail: { [key]: !!visible },
      })
    );
  }

  _refreshLegendPlots() {
    if (!this._built) return;
    for (const key of this._planKeys()) {
      const plan = this._plans[key];
      if (!plan || !plan.plotEl) continue;
      this._withPlan(key, () => this._renderPrices());
    }
  }

  _entity(domain, suffix) {
    return `${domain}.${this._prefix}_${suffix}`;
  }

  _state(entityId) {
    return this._hass ? this._hass.states[entityId] : undefined;
  }

  _profileEntityId() {
    return this._config?.profile_entity || `sensor.${this._prefix}_verbruiksprofiel`;
  }

  _dateKey(date) {
    const value = date || new Date();
    return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
  }

  _profilePayloadForDisplay() {
    if (this._profilePayload && typeof this._profilePayload === "object") {
      return this._profilePayload;
    }
    const prof = this._state(this._profileEntityId());
    const payload = prof && prof.attributes && prof.attributes.planner_profile;
    return payload && typeof payload === "object" ? payload : null;
  }

  // Effective quarter-hour curves for one calendar day: test override or the
  // planner's normal temperature-matched historical day.
  _profileForDay(dayStart) {
    const prof = this._state(this._profileEntityId());
    const attrs = (prof && prof.attributes) || {};
    const key = this._dateKey(dayStart || this._dayStart());
    const payload = this._profilePayloadForDisplay();
    const days = (payload && payload.days) || {};
    const imports = (payload && payload.imports) || {};
    const exports = (payload && payload.exports) || {};
    const flatLoad = Array.isArray(attrs.load) ? attrs.load : [];
    const hasDayLoad = Array.isArray(days[key]) && days[key].length > 0;
    const load = hasDayLoad ? days[key] : flatLoad;
    const imp =
      Array.isArray(imports[key]) && imports[key].length
        ? imports[key]
        : hasDayLoad
          ? load
          : Array.isArray(attrs.import) && attrs.import.length
            ? attrs.import
            : load;
    const exp =
      Array.isArray(exports[key]) && exports[key].length
        ? exports[key]
        : hasDayLoad
          ? []
          : Array.isArray(attrs.export)
            ? attrs.export
            : [];
    return { key, load, import: imp, export: exp };
  }

  _testParams() {
    const data = {};
    if (Number.isFinite(this._testTodayTemp)) {
      data.test_today_temp = Math.round(this._testTodayTemp);
    }
    if (Number.isFinite(this._testTomorrowTemp)) {
      data.test_tomorrow_temp = Math.round(this._testTomorrowTemp);
    }
    const rules = Array.isArray(this._testPeaks) ? this._testPeaks : [];
    const cleaned = rules
      .map((rule) => ({
        day_offset: Math.max(0, Math.min(6, Math.round(Number(rule.day)))),
        start: String(rule.start || ""),
        end: String(rule.end || ""),
        factor: Number(rule.factor),
      }))
      .filter((rule) => {
        if (!rule.start || !rule.end || rule.start >= rule.end) return false;
        if (!Number.isFinite(rule.factor) || rule.factor < -10 || rule.factor > 10) return false;
        return rule.factor !== 1;
      });
    if (cleaned.length) data.test_peak_simulations = cleaned;
    return data;
  }

  _pvForecastMap() {
    const state = this._state("sensor.battery_controller_pv_voorspelling");
    if (!state || !state.attributes) return null;
    const attrs = state.attributes;
    const seriesLen = Array.isArray(attrs.total_forecast_kw)
      ? attrs.total_forecast_kw.length
      : Array.isArray(attrs.forecast_kw)
        ? attrs.forecast_kw.length
        : 0;
    const sig = `${state.last_updated || ""}|${attrs.forecast_interval_minutes || ""}|${seriesLen}`;
    if (this._pvForecastCache && this._pvForecastCache.sig === sig) {
      return this._pvForecastCache.map;
    }
    let series = attrs.total_forecast_kw;
    if (!Array.isArray(series)) {
      const ac = Array.isArray(attrs.forecast_kw) ? attrs.forecast_kw : [];
      const dc = Array.isArray(attrs.dc_forecast_kw) ? attrs.dc_forecast_kw : [];
      series = ac.map((v, i) => Number(v || 0) + Number(dc[i] || 0));
    }
    if (!Array.isArray(series) || !series.length) return null;
    const interval =
      Number(attrs.forecast_interval_minutes) > 0
        ? Number(attrs.forecast_interval_minutes)
        : 15;
    const slotMinutes = this._slot > 0 ? this._slot : 15;
    let base = state.last_updated ? new Date(state.last_updated) : new Date();
    if (Number.isNaN(base.getTime())) base = new Date();
    const start = new Date(base);
    if (interval < 60) {
      start.setMinutes(Math.floor(start.getMinutes() / interval) * interval, 0, 0);
    } else {
      start.setMinutes(0, 0, 0);
    }
    const map = new Map();
    const subCount = Math.max(1, Math.round(interval / slotMinutes));
    const stepMs = slotMinutes * 60000;
    for (let i = 0; i < series.length; i++) {
      const kw = Math.max(0, Number(series[i]) || 0);
      for (let j = 0; j < subCount; j++) {
        const t = start.getTime() + (i * subCount + j) * stepMs;
        const key = Math.floor(t / stepMs);
        map.set(key, (map.get(key) || 0) + kw);
      }
    }
    this._pvForecastCache = { sig, map };
    return map;
  }

  _pvSlotInfo(slot, dayStart) {
    const day = dayStart || startOfDay(slot.t);
    const idx = Math.floor(
      (slot.t.getHours() * 60 + slot.t.getMinutes()) / 15
    );
    const pvKwh = this._pvKwhAtIndex(day, idx);
    const pvKw = pvKwh * 4;
    const loadArr = this._profileForDay(day).load || [];
    const houseKwh = Math.max(0, Number(loadArr[idx] || 0)) * 0.25;
    const selfKwh = Math.min(pvKwh, houseKwh);
    const surplusKwh = Math.max(0, pvKwh - houseKwh);
    let storedKwh = 0;
    let exportKwh = 0;
    if (surplusKwh > 0) {
      const planState = this._state(this._entity("sensor", "plan"));
      const a = (planState && planState.attributes) || {};
      const capacity = Number(a.capacity_kwh) || 30;
      const maxSoc = Number.isFinite(Number(a.target_soc))
        ? Number(a.target_soc)
        : 100;
      const chargeKw =
        Number(a.charge_kw || 0) ||
        Number(a.max_charge_power || a.power_kw || 7) ||
        7;
      const soc = this._socAtMinutes(
        slot.t.getHours() * 60 + slot.t.getMinutes()
      );
      const roomKwh =
        soc !== null
          ? Math.max(0, ((maxSoc - soc) / 100) * capacity)
          : 0;
      const chargeLimitKwh = Math.max(0, chargeKw) * 0.25;
      storedKwh = Math.min(surplusKwh, roomKwh, chargeLimitKwh);
      exportKwh = Math.max(0, surplusKwh - storedKwh);
    }
    const importPrice = Number(slot.price) || 0;
    const exportPrice = Number(slot.exportPrice ?? slot.price) || 0;
    const savings =
      selfKwh * importPrice +
      storedKwh * importPrice +
      exportKwh * exportPrice;
    return {
      pvKw,
      pvKwh,
      houseKwh,
      selfKwh,
      storedKwh,
      exportKwh,
      savings,
    };
  }

  _pvKwhAtIndex(dayStart, idx) {
    if (!dayStart) return 0;
    const now = this._now || new Date();
    const slotStart = new Date(dayStart.getTime() + idx * 15 * 60000);
    const sameDay = this._dateKey(dayStart) === this._dateKey(now);
    const currentIdx = Math.floor(
      (now.getHours() * 60 + now.getMinutes()) / 15
    );
    if (slotStart <= now) {
      // Current slot uses the live GoodWe PV power; past slots use the
      // measured GoodWe PV history for that quarter hour.
      if (sameDay && idx === currentIdx) {
        const live = this._livePvKw();
        if (live !== null) return live >= 0.05 ? Math.max(0, live) * 0.25 : 0;
      }
      const kwh = this._pvToday?.kwhBySlot;
      if (Array.isArray(kwh)) {
        const value = Math.max(0, Number(kwh[idx] || 0));
        // Ignore tiny sensor-balance noise at night (e.g. 0.01 kWh).
        return value * 4 >= 0.05 ? value : 0;
      }
      return 0;
    }
    const pvMap = this._pvForecastMap();
    if (!pvMap) return 0;
    const stepMs = (this._slot > 0 ? this._slot : 15) * 60000;
    const pvKw = pvMap.get(Math.floor(slotStart.getTime() / stepMs)) || 0;
    // Ignore model noise at night / twilight: below 50 W is not sunlight.
    if (!(pvKw >= 0.05)) return 0;
    return Math.max(0, pvKw) * 0.25;
  }

  _gasSlotInfo(slot, dayStart) {
    const day = dayStart || startOfDay(slot.t);
    const dayKey = this._dateKey(day);
    const gasDay = this._gasSeries?.days?.get(dayKey);
    const m3 = Math.max(0, Number(gasDay?.m3 || 0));
    const kwh = Math.max(0, Number(gasDay?.kwh || 0));
    const cost = Math.max(0, Number(gasDay?.cost || 0));
    const hotwaterM3 = Math.max(0, Number(gasDay?.hotwater_m3 || 0));
    const heatingM3 = Math.max(0, Number(gasDay?.heating_m3 || 0));
    const hotwaterKwh = Math.max(0, Number(gasDay?.hotwater_kwh || 0));
    const heatingKwh = Math.max(0, Number(gasDay?.heating_kwh || 0));
    const waterM3 = Math.max(0, Number(gasDay?.water_m3 || 0));
    const hasGas = !!this._gasSeries?.hasGas && !!gasDay && m3 > 0.005 && kwh > 0.01;
    const idx = Math.floor((slot.t.getHours() * 60 + slot.t.getMinutes()) / 15);
    const slotKwh = hasGas ? (kwh / 96) : 0;
    const slotM3 = hasGas ? (m3 / 96) : 0;
    return { dayKey, m3, kwh, cost, hasGas, slotKwh, slotM3, idx, estimated: !!gasDay?.estimated, hotwaterM3, heatingM3, hotwaterKwh, heatingKwh, waterM3 };
  }

  _gasSplitTitle(gasDay) {
    const hwM3 = Math.max(0, Number(gasDay?.hotwater_m3 || 0));
    const heatM3 = Math.max(0, Number(gasDay?.heating_m3 || 0));
    const hwKwh = Math.max(0, Number(gasDay?.hotwater_kwh || 0));
    const heatKwh = Math.max(0, Number(gasDay?.heating_kwh || 0));
    const waterM3 = Math.max(0, Number(gasDay?.water_m3 || 0));
    if (hwM3 + heatM3 <= 0.0001) return "";
    return `${this._tf("hotWaterLabel", "Warm water")} ${hwM3.toFixed(2)} m³ (${hwKwh.toFixed(2)} kWh) + ${this._tf("heatingLabel", "Verwarming")} ${heatM3.toFixed(2)} m³ (${heatKwh.toFixed(2)} kWh) · ${this._tf("waterLabel", "Water")} ${waterM3.toFixed(2)} m³`;
  }

  _renderGasOverlay(plot, dayStart, visible) {
    if (!this._seriesVisible("gas") || !this._gasSeries?.hasGas) return;
    const gasDay = this._gasSeries?.days?.get(this._dateKey(dayStart));
    if (!gasDay) return;
    const kwh = Math.max(0, Number(gasDay.kwh || 0));
    const m3 = Math.max(0, Number(gasDay.m3 || 0));
    if (m3 <= 0.005 || kwh <= 0.01) return;
    if (!visible.length) return;
    const profile = this._profileForDay(dayStart).load || [];
    const housePeak = profile.reduce((m, v) => Math.max(m, Number(v) || 0), 0);
    const gasKw = kwh / 24;
    const scaleKw = Math.max(0.1, housePeak, gasKw);
    const y = 100 - (gasKw / scaleKw) * 100;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "100%");
    svg.setAttribute("height", "100%");
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.style.cssText = "position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:2";
    const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
    const yPct = Math.max(2, Math.min(98, y));
    line.setAttribute("d", `M 0 ${yPct.toFixed(2)} L 100 ${yPct.toFixed(2)}`);
    line.setAttribute("fill", "none");
    line.setAttribute("stroke", "var(--energy-gas-color, #8E021B)");
    line.setAttribute("stroke-width", "3");
    line.setAttribute("stroke-dasharray", gasDay.estimated ? "5 3" : "");
    line.setAttribute("vector-effect", "non-scaling-stroke");
    line.setAttribute("opacity", "1");
    svg.appendChild(line);
    plot.appendChild(svg);
    const summary = document.createElement("div");
    summary.className = "gas-summary";
    const hwM3 = Math.max(0, Number(gasDay.hotwater_m3 || 0));
    const heatM3 = Math.max(0, Number(gasDay.heating_m3 || 0));
    const splitShort = (hwM3 + heatM3 > 0.0001)
      ? ` · ${this._tf("hotWaterShort", "WW")} ${hwM3.toFixed(2)} + ${this._tf("heatingShort", "CV")} ${heatM3.toFixed(2)} m³`
      : "";
    summary.textContent = `${this._tf("gasLabel", "Gas")} ${kwh.toFixed(1)} kWh (${m3.toFixed(2)} m³${gasDay.estimated ? " " + (this._tf("estimatedShort", "est.")) : ""})${splitShort}`;
    const splitTitle = this._gasSplitTitle(gasDay);
    summary.title = `${this._tf("gasLabel", "Gas")}: ${kwh.toFixed(2)} kWh, ${m3.toFixed(2)} m³, €${Number(gasDay.cost || 0).toFixed(2)} (≈${gasKw.toFixed(2)} kW average)${splitTitle ? " · " + splitTitle : ""}`;
    plot.appendChild(summary);
  }

  _renderPvOverlay(plot, dayStart, visible) {
    const showHouse = this._seriesVisible("house");
    const showPv = this._seriesVisible("pv");
    if (!showHouse && !showPv) return;
    if (!this._pvForecastMap() && !this._pvToday?.kwhBySlot && !showHouse) return;
    const rows = visible.map((slot) => ({
      slot,
      info: this._pvSlotInfo(slot, dayStart),
    }));
    const maxPvKw = rows.reduce((m, row) => Math.max(m, row.info.pvKw), 0);
    const maxHouseKw = rows.reduce(
      (m, row) => Math.max(m, row.info.houseKwh * 4),
      0
    );
    const scaleKw = maxHouseKw > 0 ? maxHouseKw : maxPvKw;
    const totalKwh = rows.reduce((sum, row) => sum + row.info.pvKwh, 0);
    const totalSavings = rows.reduce((sum, row) => sum + row.info.savings, 0);
    if (scaleKw > 0) {
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("width", "100%");
      svg.setAttribute("height", "100%");
      svg.setAttribute("viewBox", "0 0 100 100");
      svg.setAttribute("preserveAspectRatio", "none");
      svg.style.cssText =
        "position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:1";
      // House load curve on the same kW scale as PV, so PV is directly
      // comparable with the predicted house load.
      let housePath = "";
      rows.forEach(({ slot, info }, index) => {
        const minutes = slot.t.getHours() * 60 + slot.t.getMinutes();
        const x = (minutes / DAY_MINUTES) * 100;
        const width = Math.max(0.2, (this._slot / DAY_MINUTES) * 100);
        const houseKw = Math.max(0, info.houseKwh * 4);
        const y = 100 - (houseKw / scaleKw) * 100;
        housePath += `${index ? " L" : "M"}${x.toFixed(3)} ${y.toFixed(2)} L${(x + width).toFixed(3)} ${y.toFixed(2)}`;
      });
      if (housePath && showHouse) {
        const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
        line.setAttribute("d", housePath);
        line.setAttribute("fill", "none");
        line.setAttribute("stroke", "#90a4ae");
        line.setAttribute("stroke-width", "1.4");
        line.setAttribute("vector-effect", "non-scaling-stroke");
        line.setAttribute("opacity", "0.85");
        svg.appendChild(line);
      }
      if (showPv) for (const { slot, info } of rows) {
        if (!(info.pvKw > 0)) continue;
        const minutes = slot.t.getHours() * 60 + slot.t.getMinutes();
        const x = (minutes / DAY_MINUTES) * 100;
        const width = Math.max(0.2, (this._slot / DAY_MINUTES) * 100);
        // PV is drawn relative to the house-load usage curve: the yellow
        // portion never exceeds the house load at that slot. Excess solar
        // above the house load stays visible in the summary and hover export.
        const usedKw = Math.min(info.pvKw, Math.max(0, info.houseKwh * 4));
        if (!(usedKw > 0)) continue;
        const height = (usedKw / scaleKw) * 100;
        const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
        rect.setAttribute("x", x.toFixed(3));
        rect.setAttribute("y", (100 - height).toFixed(2));
        rect.setAttribute("width", width.toFixed(3));
        rect.setAttribute("height", Math.max(0.5, height).toFixed(2));
        rect.setAttribute("fill", "var(--energy-solar-color, #ff9800)");
        rect.setAttribute("opacity", "0.36");
        svg.appendChild(rect);
      }
      plot.appendChild(svg);
    }
    if (!showPv) return;
    const summary = document.createElement("div");
    summary.className = "pv-summary";
    summary.textContent = `${this._t("pvSummary")} ${totalKwh.toFixed(1)} kWh · ${this._t("pvSaved")} €${totalSavings.toFixed(2)}`;
    summary.title = `${this._t("pvForecast")}: ${totalKwh.toFixed(2)} kWh · ${this._t("pvSavings")}: €${totalSavings.toFixed(2)} · past actual / future forecast · excess charges battery before export`;
    plot.appendChild(summary);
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

  _planKeys() {
    return ["today", "tomorrow", "d2", "d3", "d4", "d5", "d6"];
  }

  _forecastPlanKeys() {
    return ["d2", "d3", "d4", "d5", "d6"];
  }

  _offsetForKey(key) {
    if (key === "today") return 0;
    if (key === "tomorrow") return 1;
    const match = /^d(\d+)$/.exec(String(key || ""));
    return match ? Number(match[1]) : 0;
  }

  _keyForOffset(offset) {
    const n = Math.max(0, Number(offset) || 0);
    if (n === 0) return "today";
    if (n === 1) return "tomorrow";
    return `d${n}`;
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
          <div class="title-block">
            <div class="title"></div>
            <div class="title-info" id="title_info"></div>
          </div>
          <div class="title-wrap">
            <div class="pwr-chip" id="pwr_chip" title="${escapeHtml(this._t("batteryPower"))}">
              <ha-icon id="pwr_batt" icon="mdi:battery"></ha-icon>
              <ha-icon id="pwr_icon" icon="mdi:arrow-up-bold"></ha-icon>
              <span class="pwr-val" id="pwr_val">- W</span>
            </div>
            <div class="pwr-chip" id="grid_chip" title="${escapeHtml(this._t("gridPowerP1"))}">
              <ha-icon id="grid_icon" icon="mdi:transmission-tower"></ha-icon>
              <span class="pwr-val" id="grid_val">- W</span>
            </div>
            <button id="force_eco" class="modebtn" type="button" title="${escapeHtml(this._t("forceEcoMode"))}" style="display:none">ECO</button>
            <div class="pwr-chip" id="daycost_chip" title="${escapeHtml(this._t("todayCostTitle"))}">
              <span class="pwr-val" id="daycost_val">${escapeHtml(this._t("today"))}: -</span>
            </div>
          </div>
          <div class="modes">
            <div class="pwr-chip" id="tomorrow_cost_chip" title="${escapeHtml(this._t("tomorrowCostTitle"))}">
              <span class="pwr-val" id="tomorrow_cost_val">${escapeHtml(this._t("tomorrow"))}: -</span>
            </div>
            <button id="rw_indicator" class="rw-indicator" type="button" aria-label="${escapeHtml(this._t("readWriteStatus"))}"></button>
            <button id="manual_mode" class="modebtn manual auto" type="button" title="${escapeHtml(this._t("manualMode"))}"></button>
            <ha-icon id="replan_warn" class="replan-warn" icon="mdi:alert-circle" role="img" style="display:none"></ha-icon>
          </div>
        </div>
        <div class="planner-top">
          ${this._legendHtml()}
          <div class="soc battery-status" id="battery-status-today">
            <span class="btemp" id="btemp-today"><ha-icon class="ticon" icon="mdi:thermometer"></ha-icon><span class="tvals"></span></span>
            <span class="bvolt" id="bvolt-today"><ha-icon icon="mdi:flash-outline"></ha-icon><span class="vitem vmin"></span><span class="vitem vmax"></span></span>
            <span class="protect" id="protect-today" style="display:none"></span>
          </div>
        </div>
        <div class="plans">
          ${this._planKeys()
            .map((key) => {
              const forecastOnly = this._offsetForKey(key) > 1;
              return `
          <div class="plan ${key}${forecastOnly ? " forecast-plan" : ""}" id="panel-${key}">
            <h3 class="planhead" id="head-${key}"></h3>
            <div class="hint" id="hint-${key}"></div>
            <div class="ruler" id="ruler-${key}"></div>
            <div class="prices${key === "today" ? " has-socbar" : (forecastOnly ? " no-soc-axis" : "")}" id="prices-${key}">
              <div class="yaxis" id="yaxis-${key}"></div>
              <div class="plot" id="priceplot-${key}"></div>
              ${forecastOnly ? "" : `<div class="yaxis right" id="yaxis-soc-${key}"></div>`}
              ${key === "today" ? `<div class="soc-side" id="soc-bar-today" tabindex="0" role="button" aria-label="SOC"><div class="vbar"><div class="vtail"></div><div class="vmark"></div></div><div class="soc-popup"></div></div>` : ""}
              <div class="tooltip" id="ptip-${key}"></div>
            </div>
            ${forecastOnly ? "" : `<div class="band" id="band-${key}"></div>
            <div class="bandcap" id="bandcap-${key}"></div>`}
            <div class="daycost" id="daycost-${key}"></div>
            ${forecastOnly ? "" : `<div class="addrow">
              <button class="addbtn" id="add-${key}" type="button">+ ${escapeHtml(this._t("addScheme") || "Add scheme")}</button>
              ${key === "today" ? `<button class="addbtn calcbtn" id="calc" type="button">${escapeHtml(this._t("calc") || "Calculate cheapest hours")}</button><button class="addbtn applybtn" id="apply" type="button">${escapeHtml(this._t("apply"))}</button>` : `<button class="addbtn calcbtn" id="calc-${key}" type="button">${escapeHtml(this._t("calc") || "Calculate cheapest hours")}</button>`}
              ${key === "tomorrow" ? `<button class="addbtn copy-today" id="copy-today-${key}" type="button" style="display:none;margin-left:8px">${this._t('copyTodayTomorrow') || 'Copy today → tomorrow'}</button><button class="addbtn copy-today" id="copy-tomorrow-today" type="button" style="display:none;margin-left:8px">${this._t('copyTomorrowToday') || 'Copy tomorrow → today'}</button>` : ""}
              <div class="addmenu" id="addmenu-${key}"></div>
            </div>
            <div class="rows" id="rows-${key}"></div>`}
          </div>`;
            })
            .join("")}
        </div>
        <div class="compare" id="compare" style="${this._manualOnly ? 'display:none' : ''}">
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
          <button id="more_info" type="button"><ha-icon icon="mdi:information"></ha-icon>${this._t('moreInfo') || 'More info about planning decisions'}</button>
          <button id="remove_schedule" type="button">${this._t("removeSchedule")}</button>
        </div>
        <div class="actions test-actions">
          <button id="test" type="button"></button>
        </div>
        <div class="apply-checks" id="applyChecks" role="status" aria-live="polite"></div>
        <div class="apply-status" id="applyStatus" role="status" aria-live="polite"></div>
        <div class="programmed-info" id="programmedInfo"></div>
        <div class="inverter-queue" id="inverterQueue"></div>
        <div class="error" id="error"></div>
        <div class="reason-modal" id="addSchemeModal">
          <div class="reason-modal-box">
            <label>${escapeHtml(this._t("addScheme") || "Add scheme")} <span id="addSchemeTime"></span></label>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0;">
              <label><input type="radio" name="addSchemeMode" value="charge" checked> ${escapeHtml(this._t("chargeAction"))}</label>
              <label><input type="radio" name="addSchemeMode" value="discharge"> ${escapeHtml(this._t("dischargeAction"))}</label>
              <label><input type="radio" name="addSchemeMode" value="pause"> ${escapeHtml(this._t("hold"))}</label>
              <label><input type="radio" name="addSchemeMode" value="general"> ${escapeHtml(this._t("selfConsumptionMode"))}</label>
            </div>
            <label>${escapeHtml(this._t("durationMinutes"))} <input id="addSchemeDur" type="number" min="15" max="1440" step="15" value="60" style="width:90px"></label>
            <div class="reason-modal-actions">
              <button id="addSchemeCancel" type="button">${this._t("cancel")}</button>
              <button id="addSchemeSave" class="primary" type="button">${escapeHtml(this._t("add"))}</button>
            </div>
          </div>
        </div>
        <div class="reason-modal" id="removeModal">
          <div class="reason-modal-box">
            <label>${escapeHtml(this._t("removeSchemaTitle"))}</label>
            <div style="display:flex;flex-direction:column;gap:8px;margin:10px 0;">
              <label><input type="checkbox" id="removeToday" checked> ${escapeHtml(this._t("todaySchemeScreen"))}</label>
              <label><input type="checkbox" id="removeTomorrow" checked> ${escapeHtml(this._t("tomorrowSchemeScreen"))}</label>
              <label><input type="checkbox" id="removeInverter"> ${escapeHtml(this._t("inverterSchemeWrite"))}</label>
            </div>
            <div class="reason-modal-actions">
              <button id="removeCancel" type="button">${this._t("cancel")}</button>
              <button id="removeConfirm" class="primary" type="button">${escapeHtml(this._t("remove"))}</button>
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
        <div class="reason-modal" id="testTempModal">
          <div class="reason-modal-box">
            <label id="testTempTitle" for="testTempList"></label>
            <select id="testTempList" class="templist" size="10"></select>
            <div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--divider-color);">
              <div style="font-weight:600;margin-bottom:6px;">${escapeHtml(this._t("testPeakTitle") || "Peak simulation")}</div>
              <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
                <label style="display:flex;gap:5px;align-items:center;">${escapeHtml(this._t("testPeakDayLabel") || "Days ahead (0–6)")} <select id="testPeakDay">${[0,1,2,3,4,5,6].map((n) => `<option value="${n}">${n}</option>`).join("")}</select></label>
                <label style="display:flex;gap:5px;align-items:center;">${escapeHtml(this._t("testPeakStartLabel") || "Peak from (HH:MM)")} <input id="testPeakStart" type="time" value="18:00" style="width:92px"></label>
                <label style="display:flex;gap:5px;align-items:center;">${escapeHtml(this._t("testPeakEndLabel") || "Peak until (HH:MM)")} <input id="testPeakEnd" type="time" value="22:00" style="width:92px"></label>
                <label style="display:flex;gap:5px;align-items:center;">${escapeHtml(this._t("testPeakFactorLabel") || "Multiplier factor (-10 to +10)")} <input id="testPeakFactor" type="number" min="-10" max="10" step="0.1" value="1" style="width:75px"></label>
              </div>
              <div style="font-size:.78rem;color:var(--secondary-text-color);margin-top:5px;">${escapeHtml(this._t("testPeakHint") || "All quarter-hour prices inside this time span on the chosen day are multiplied by the factor (negative and 0 allowed).")}</div>
              <div id="testPeakRules" style="font-size:.78rem;margin-top:6px;white-space:pre-line;"></div>
              <button id="testPeakClear" type="button" style="margin-top:6px;">${escapeHtml(this._t("testPeakClear") || "Clear peak simulations")}</button>
            </div>
            <div class="reason-modal-actions">
              <button id="testTempCancel" type="button">${this._t("cancel")}</button>
              <button id="testTempApply" class="primary" type="button">${this._t("testTempApply")}</button>
            </div>
          </div>
        </div>
        <div id="invoice_modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;align-items:center;justify-content:center;">
          <div style="background:var(--card-background-color,#fff);color:var(--primary-text-color,#111);max-width:860px;width:95vw;max-height:90vh;overflow:auto;border-radius:12px;padding:16px;box-shadow:0 8px 30px rgba(0,0,0,.35);font-size:13px;">
            <div style="display:flex;gap:8px;align-items:center;justify-content:space-between;margin-bottom:10px;">
              <div style="font-weight:700;font-size:16px;">${escapeHtml(this._t("invoiceTitle"))}</div>
              <div style="display:flex;gap:8px;align-items:center;">
                <label>${escapeHtml(this._t("month"))} <select id="invoice_month" style="padding:4px;"></select></label>
                <button id="invoice_close" class="modebtn" type="button">${escapeHtml(this._t("close"))}</button>
              </div>
            </div>
            <div id="invoice_body">${escapeHtml(this._t("loading"))}</div>
          </div>
        </div>
        <div id="calc_toast" class="calc-toast" style="display:none;"></div>
      </ha-card>
    `;
    root.querySelector(".title").textContent = normalizeCardTitle(
      this._title || this._t("titleShort") || this._t("title")
    );
    const titleInfo = root.querySelector("#title_info");
    if (titleInfo) {
      const infoLines = [];
      const infoText = this._t("titleInfo");
      if (infoText && infoText !== "titleInfo") infoLines.push(infoText);
      infoLines.push(`(V.${CARD_VERSION})`);
      titleInfo.innerHTML = infoLines
        .map((line) => `<span class="title-info-line">${escapeHtml(line)}</span>`)
        .join("");
    }
    this._cardEl = root.querySelector("ha-card");
    this._calcToastEl = root.querySelector("#calc_toast");
    this._compareEl = root.querySelector("#compare");
    this._currentSchedEl = root.querySelector("#currentSched");
    this._currentCostEl = root.querySelector("#currentCost");
    this._optSchedEl = root.querySelector("#optSched");
    this._optCostEl = root.querySelector("#optCost");
    this._reasonEl = root.querySelector("#reason");
    this._reasonRowEl = root.querySelector("#reasonRow");
    this._reasonModalEl = root.querySelector("#reasonModal");
    this._reasonModalInputEl = root.querySelector("#reasonModalInput");
    this._testTempModalEl = root.querySelector("#testTempModal");
    this._testTempListEl = root.querySelector("#testTempList");
    this._testTempTitleEl = root.querySelector("#testTempTitle");
    this._addSchemeModalEl = root.querySelector("#addSchemeModal");
    this._addSchemeTimeEl = root.querySelector("#addSchemeTime");
    this._addSchemeDurEl = root.querySelector("#addSchemeDur");
    this._removeModalEl = root.querySelector("#removeModal");
    this._removeTodayEl = root.querySelector("#removeToday");
    this._removeTomorrowEl = root.querySelector("#removeTomorrow");
    this._removeInverterEl = root.querySelector("#removeInverter");
    this._reasonsEl = root.querySelector("#reasons");
    this._errorEl = root.querySelector("#error");
    root.addEventListener("copy", (event) => this._handleCopy(event), true);

    for (const key of this._planKeys()) {
      this._plan = key;
      const plan = this._plans[key];
      const forecastOnly = this._offsetForKey(key) > 1;
      plan.panelEl = root.querySelector(`#panel-${key}`);
      plan.headEl = root.querySelector(`#head-${key}`);
      plan.socEl = root.querySelector(`#soc-bar-${key}`) || root.querySelector(`#soc-${key}`);
      plan.hintEl = root.querySelector(`#hint-${key}`);
      plan.rulerEl = root.querySelector(`#ruler-${key}`);
      plan.pricesEl = root.querySelector(`#prices-${key}`);
      plan.axisEl = root.querySelector(`#yaxis-${key}`);
      plan.plotEl = root.querySelector(`#priceplot-${key}`);
      plan.socAxisEl = root.querySelector(`#yaxis-soc-${key}`);
      plan.tipEl = root.querySelector(`#ptip-${key}`);
      plan.daycostEl = root.querySelector(`#daycost-${key}`);
      plan.segs = [];
      if (forecastOnly) {
        plan.bandEl = null;
        plan.bandcapEl = null;
        plan.sharedTrackEl = null;
        plan.sharedEmptyEl = null;
        plan.rowsEl = null;
        plan.addBtn = null;
        plan.addMenu = null;
        plan.rows = [];
        continue;
      }
      plan.bandEl = root.querySelector(`#band-${key}`);
      plan.bandcapEl = root.querySelector(`#bandcap-${key}`);
      plan.sharedTrackEl = plan.bandEl; // single timeline row below graph
      plan.sharedEmptyEl = null;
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
    this._segs = this._plans.today.segs || [];
    root.querySelector("#copy-today-tomorrow")?.addEventListener("click", () =>
      this._copyTodayToTomorrow()
    );
    root.querySelector("#copy-tomorrow-today")?.addEventListener("click", () =>
      this._copyTomorrowToToday()
    );
    root.querySelectorAll("#graph_legend input[data-series]").forEach((cb) => {
      cb.addEventListener("change", () =>
        this._setSeriesVisible(cb.dataset.series, cb.checked)
      );
    });
    root.querySelector("#visible_panel_count")?.addEventListener("change", (event) => {
      const value = parseInt(event.target.value, 10);
      this._visiblePanelCount = Number.isFinite(value) ? Math.max(1, Math.min(7, value)) : 7;
      try {
        localStorage.setItem(VISIBLE_PANELS_STORAGE_KEY, String(this._visiblePanelCount));
      } catch (_) {}
      this._renderBoth();
    });
    const socBar = root.querySelector("#soc-bar-today");
    if (socBar) {
      const toggleSocPopup = (event) => {
        event?.stopPropagation?.();
        socBar.classList.toggle("show");
      };
      socBar.addEventListener("click", toggleSocPopup);
      socBar.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          toggleSocPopup(event);
        }
      });
      root.addEventListener("click", (event) => {
        if (!event.composedPath().includes(socBar)) socBar.classList.remove("show");
      });
    }

    root.querySelector("#see_invoice")?.addEventListener("click", () => this._openInvoice());
    root.querySelector("#see_history")?.addEventListener("click", () => this._openHistory());
    root.querySelector("#invoice_close")?.addEventListener("click", () => this._closeInvoice());
    root.querySelector("#invoice_modal")?.addEventListener("click", (e) => { if (e.target?.id === "invoice_modal") this._closeInvoice(); });
    root.querySelector("#invoice_month")?.addEventListener("change", (e) => this._renderInvoice(e.target.value));
    root.querySelector("#manual_mode").addEventListener("click", () => {
      this._showCalculatingToast();
      this._callService("goodwe_tou", "cycle_planner_manual_mode", {}).catch((err) =>
        this._showError(err)
      );
    });
    root.querySelector("#force_eco").addEventListener("click", () => this._forceEco());
    root.querySelector("#rw_indicator").addEventListener("click", () =>
      this._callService("switch", "toggle", {
        entity_id: this._entity("switch", "block_write"),
      }).catch((err) => this._showError(err))
    );

    root.querySelector("#read").addEventListener("click", () => this._read());
    root.querySelectorAll(".calcbtn").forEach((button) =>
      button.addEventListener("click", () => this._calc())
    );
    root.querySelector("#apply").addEventListener("click", () => this._apply());
    root.querySelector("#test").addEventListener("click", () =>
      this._openTestTempModal()
    );
    root.querySelector("#testTempCancel").addEventListener("click", () =>
      this._closeTestTempModal()
    );
    root.querySelector("#testTempApply").addEventListener("click", () =>
      this._applyTestTempModal()
    );
    root.querySelector("#testPeakClear").addEventListener("click", () => {
      // Reset keeps the configured time spans but sets every multiplier to 1,
      // then rebuilds prices from the untouched original price data.
      this._testPeaks = (Array.isArray(this._testPeaks) ? this._testPeaks : []).map(
        (rule) => ({ ...rule, factor: 1 })
      );
      this._testPeakLastFactor = 1;
      this._testTodayTemp = null;
      this._testTomorrowTemp = null;
      const factorEl = root.querySelector("#testPeakFactor");
      if (factorEl) factorEl.value = "1";
      if (this._rawPriceSlots) {
        this._priceSlots = this._simulatePeakPrices(this._rawPriceSlots);
      }
      this._renderTestPeakRules();
      this._closeTestTempModal();
      this._profilePayload = null;
      this._forecastSocAt = 0;
      this._renderTestButtons();
      this._calcDirty = true;
      this._renderCalcButtons();
      this._calc();
    });
    root.querySelector("#testPeakDay").addEventListener("change", () => {
      this._syncTempListForPeakDay();
      this._applyPeakFields(true);
    });
    const syncSpanFactor = () => this._syncFactorFromSpan();
    root.querySelector("#testPeakStart").addEventListener("change", syncSpanFactor);
    root.querySelector("#testPeakEnd").addEventListener("change", syncSpanFactor);
    root.querySelector("#testTempModal").addEventListener("click", (e) => {
      if (e.target?.id === "testTempModal") this._closeTestTempModal();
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
    root.querySelector("#addSchemeModal").addEventListener("click", (e) => {
      if (e.target?.id === "addSchemeModal") this._closeAddSchemeModal();
    });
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

    // Hover: read the price under the pointer on any price graph.
    for (const key of this._planKeys()) {
      const plot = this._plans[key].plotEl;
      if (!plot) continue;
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
      if (this._offsetForKey(key) <= 1) {
        plot.addEventListener("click", (event) =>
          this._withPlan(key, () => this._onPriceClick(event))
        );
      }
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
    if (this._blockEditIfForced()) return;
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
    if (this._blockEditIfForced()) return;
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
    if (this._blockEditIfForced()) return;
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
    const previousDay = this._day;
    const previousOffset = this._dayOffset;
    const previousSegs = this._segs;
    const offset = this._offsetForKey(plan);
    this._plan = plan;
    this._day = (this._todayIdx + offset) % 7;
    this._dayOffset = offset;
    this._segs = (this._plans[plan] && this._plans[plan].segs) || [];
    try {
      return fn();
    } finally {
      // persist segs back
      if (this._plans[plan]) this._plans[plan].segs = this._segs;
      this._plan = previous;
      this._day = previousDay;
      this._dayOffset = previousOffset;
      this._segs =
        (this._plans[previous] && this._plans[previous].segs) ||
        previousSegs ||
        [];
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
      forced: false,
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
    seg.forced = !!window.forced;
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
    if (this._dirty) return;
    const planState = this._state(this._entity("sensor", "plan"));
    const wins = planState && planState.attributes && Array.isArray(planState.attributes.windows)
      ? planState.attributes.windows
      : null;
    const sig = JSON.stringify(wins || []);
    if (this._inverterRows) {
      if (sig === this._todaySig) return;
      this._inverterRows = false;
    }
    let segs = null;
    if (wins && wins.length && sig !== this._todaySig) {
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

  _applyInverterRows() {
    // The planner rows mirror the actual inverter schedule: read the four
    // window entities, then show each window in the columns whose day mask
    // contains that day (today and/or tomorrow).
    const todayDay = DAY_KEYS[this._todayIdx];
    const tomorrowDay = DAY_KEYS[(this._todayIdx + 1) % 7];
    const windows = [];
    for (let n = 1; n <= MAX_WINDOWS; n++) {
      const seg = this._readWindow(n);
      if (seg.enabled && seg.days.size) windows.push(seg);
    }
    const toSegs = (dayKey) => {
      const out = windows
        .filter((seg) => seg.days.has(dayKey))
        .map((seg, index) => ({
          ...seg,
          n: index + 1,
          days: new Set(seg.days),
          startHM: { ...seg.startHM },
          stopHM: { ...seg.stopHM },
        }));
      while (out.length < MAX_WINDOWS) out.push(this._blankSeg(out.length));
      return out;
    };
    this._plans.today.segs = toSegs(todayDay);
    this._plans.tomorrow.segs = toSegs(tomorrowDay);
    this._segs =
      (this._plans[this._plan] && this._plans[this._plan].segs) ||
      this._plans.today.segs;
    this._inverterRows = true;
    const planState = this._state(this._entity("sensor", "plan"));
    const attrs = (planState && planState.attributes) || {};
    this._todaySig = JSON.stringify(
      Array.isArray(attrs.windows) ? attrs.windows : []
    );
    const staged = attrs.tomorrow || {};
    this._tomorrowSig = JSON.stringify(
      Array.isArray(staged.windows) ? staged.windows : []
    );
    this._forecastSocAt = 0;
    this._renderBoth();
    void this._loadExpectedSoc();
  }

  _pricing() {
    const plan = this._state(this._entity("sensor", "plan"));
    const p = (plan && plan.attributes && plan.attributes.pricing) || {};
    const switchover = String(p.switchover_date || p.saldering_end_date || "2027-01-01");
    const today = this._dateKey(new Date());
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
    const currentYear = Number(p.current_year) || new Date().getFullYear();
    const curMeta = p.current_year_values || null;
    const nextAvailable = p.next_year_available === true;
    const nextMeta = p.next_year_values || null;
    const currentDisplay = curMeta
      ? { ...thisYear, ...curMeta }
      : (today >= switchover ? { ...thisYear, ...nextYear } : { ...thisYear });
    const nextDisplay = nextAvailable
      ? (nextMeta ? { ...nextYear, ...nextMeta } : { ...nextYear })
      : null;
    const nextDisplayDate = nextAvailable
      ? String(p.next_year_switchover || `${currentYear + 1}-01-01`)
      : "";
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
      currentYear,
      currentDisplay,
      nextAvailable,
      nextDisplay,
      nextDisplayDate,
      supplierName: String(p.supplier_name || 'Tibber'),
    };
  }

  _detectPrices() {
    const tryEntity = (id) => {
      const st = id ? this._state(id) : undefined;
      if (!st) return [];
      const a = st.attributes || {};
      let r = [];
      if (Array.isArray(a.prices) && a.prices.length) r = a.prices.slice();
      else r = [].concat(a.prices_today || [], a.prices_tomorrow || [], a.raw_today || [], a.raw_tomorrow || []);
      // Compact 6-day forecast tail exposed by the integration's price sensor.
      if (Array.isArray(a.forecast_prices) && a.forecast_prices_start) {
        const startMs = new Date(a.forecast_prices_start).getTime();
        const stepMs = Math.max(1, Number(a.forecast_interval_minutes) || 15) * 60000;
        if (Number.isFinite(startMs)) {
          a.forecast_prices.forEach((value, index) => {
            if (value === null || value === undefined || value === "") return;
            const price = Number(value);
            if (!Number.isFinite(price)) return;
            const moment = new Date(startMs + index * stepMs);
            r.push({ time: moment.toISOString(), price, predicted: true });
          });
        }
      }
      return r;
    };
    let raw = tryEntity(this._priceEntity);
    const integrationRaw = tryEntity(`sensor.${this._prefix}_stroomprijzen`);
    if (raw.length && integrationRaw.length) {
      // The configured price sensor may only expose today/tomorrow; the
      // integration sensor adds the compact multi-day forecast tail.
      const seen = new Set();
      for (const item of raw) {
        if (!item) continue;
        const moment = item.time !== undefined ? item.time : item.start;
        const t = moment instanceof Date ? moment.getTime() : new Date(moment).getTime();
        if (Number.isFinite(t)) seen.add(t);
      }
      for (const item of integrationRaw) {
        if (!item) continue;
        const moment = item.time !== undefined ? item.time : item.start;
        const t = moment instanceof Date ? moment.getTime() : new Date(moment).getTime();
        if (!Number.isFinite(t) || seen.has(t)) continue;
        raw.push(item);
        seen.add(t);
      }
    } else if (!raw.length && integrationRaw.length) {
      raw = integrationRaw;
    }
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
    const baseDay = startOfDay(this._now || new Date());
    const todayKey = this._dateKey(baseDay);
    const tomorrowKey = this._dateKey(addDays(baseDay, 1));
    const slots = [];
    for (const item of raw) {
      if (!item) continue;
      const rawTime = item.time !== undefined ? item.time : item.start;
      const rawPrice = item.price !== undefined ? item.price : item.value;
      if (rawTime === undefined || rawPrice === undefined) continue;
      const moment = rawTime instanceof Date ? rawTime : new Date(rawTime);
      const price = Number(rawPrice);
      if (Number.isNaN(moment.getTime()) || Number.isNaN(price)) continue;
      const slotDate = this._dateKey(moment);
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
      const predicted = !!item.predicted || slotDate > tomorrowKey;
      slots.push({ t: moment, price: importPrice, exportPrice, predicted });
    }
    slots.sort((a, b) => a.t - b.t);
    // Until tomorrow's real prices are published, mirror today's price curve
    // onto tomorrow so the second graph is populated and plan costs work.
    const hasTomorrow = slots.some((s) => this._dateKey(s.t) === tomorrowKey && !s.predicted);
    this._pricesUsingTomorrowFallback = slots.length > 0 && !hasTomorrow;
    if (this._pricesUsingTomorrowFallback) {
      const todaySlots = slots.filter((s) => this._dateKey(s.t) === todayKey);
      for (const slot of todaySlots) {
        const copied = new Date(slot.t);
        copied.setDate(copied.getDate() + 1);
        slots.push({ t: copied, price: slot.price, exportPrice: slot.exportPrice, predicted: true });
      }
      slots.sort((a, b) => a.t - b.t);
    }
    this._rawPriceSlots = slots.map((slot) => ({ ...slot }));
    return this._simulatePeakPrices(this._rawPriceSlots);
  }

  _simulatePeakPrices(slots) {
    const out = (slots || []).map((slot) => ({ ...slot }));
    if (!out.length) return out;
    const baseDay = startOfDay(this._now || new Date());
    const parseMinutes = (value) => {
      const m = String(value || "").match(/^(\d{1,2}):(\d{2})/);
      if (!m) return NaN;
      const h = Number(m[1]);
      const mi = Number(m[2]);
      if (!Number.isFinite(h) || !Number.isFinite(mi) || h > 23 || mi > 59) return NaN;
      return h * 60 + mi;
    };
    const rules = Array.isArray(this._testPeaks) ? this._testPeaks : [];
    for (const rule of rules) {
      const dayOffset = Math.round(Number(rule.day));
      const start = parseMinutes(rule.start);
      const end = parseMinutes(rule.end);
      const factor = Number(rule.factor);
      if (!Number.isFinite(dayOffset) || dayOffset < 0 || dayOffset > 6) continue;
      if (!Number.isFinite(start) || !Number.isFinite(end) || start >= end) continue;
      if (!Number.isFinite(factor) || factor < -10 || factor > 10 || factor === 1) continue;
      const dayKey = this._dateKey(addDays(baseDay, dayOffset));
      for (const slot of out) {
        if (this._dateKey(slot.t) !== dayKey) continue;
        const t = slot.t instanceof Date ? slot.t : new Date(slot.t);
        const minutes = t.getHours() * 60 + t.getMinutes();
        if (minutes < start || minutes >= end) continue;
        slot.price = (Number(slot.price) || 0) * factor;
        if (Number.isFinite(Number(slot.exportPrice))) {
          slot.exportPrice = Number(slot.exportPrice) * factor;
        }
      }
    }
    return out;
  }

  // Windows that are on, and run on the selected day.
  _activeDayIndices() {
    const key = this._selectedKey();
    const indices = [];
    for (let i = 0; i < MAX_WINDOWS; i++) {
      const seg = this._segs[i];
      if (seg && seg.enabled && seg.days && seg.days.has(key)) indices.push(i);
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

  async _loadGasSeries() {
    const at = Date.now();
    if (this._gasSeries?.at && at - this._gasSeries.at < 5 * 60 * 1000) return;
    this._gasSeries = { at, days: new Map(), hasGas: false };
    try {
      const base = this._now || new Date();
      const start = this._dateKey(base);
      const end = this._dateKey(addDays(base, 6));
      const res = await this._callServiceWithResponse("goodwe_tou", "get_gas_series", { start, end });
      for (const day of (res?.days || [])) {
        if (day?.day) this._gasSeries.days.set(day.day, day);
      }
      this._gasSeries.hasGas = !!res?.has_gas;
      if (this._built) {
        this._renderCostChips();
        this._renderDayCost();
        this._renderPlanHead();
        this._renderPrices();
      }
    } catch (_) {
      // Gas is optional; electricity planning keeps working without it.
    }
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
      if (this._built) {
        this._withPlan("today", () => {
          this._renderPlanHead();
          this._renderDayCost();
        });
        this._renderCostChips();
        this._renderCompare();
      }
    } catch (_e) {
      // keep previous values
    }
  }

  _livePvKw() {
    const read = (id) => {
      const st = this._state(id);
      if (!st) return null;
      const value = Number(st.state);
      return Number.isFinite(value) ? value : null;
    };
    const p1 = read("sensor.pv1_power");
    const p2 = read("sensor.pv2_power");
    let pvStr = null;
    if (p1 !== null || p2 !== null) pvStr = (p1 || 0) + (p2 || 0);
    else {
      const pv = read("sensor.pv_power");
      if (pv !== null) pvStr = pv;
    }
    const house = read("sensor.house_consumption");
    const battery = read("sensor.battery_power");
    let grid = read("sensor.p1_meter_power");
    if (grid === null) {
      const meter = read("sensor.meter_active_power_total");
      if (meter !== null) grid = -meter;
    }
    if (house !== null && battery !== null && grid !== null) {
      // Total PV across all installations:
      // house load = PV + battery discharge + grid import
      const balanceKw = Math.max(0, (house - battery - grid) / 1000);
      const stringKw = pvStr !== null ? Math.max(0, pvStr / 1000) : 0;
      return Math.max(stringKw, balanceKw);
    }
    return pvStr !== null ? Math.max(0, pvStr / 1000) : null;
  }

  async _loadPvToday() {
    const at = Date.now();
    if (this._pvToday?.at && at - this._pvToday.at < 2 * 60 * 1000) return;
    this._pvToday = { ...(this._pvToday || {}), at };
    try {
      const now = this._now || new Date();
      const start = startOfDay(now);
      const houseId = "sensor.house_consumption";
      const batteryId = "sensor.battery_power";
      const gridId = this._state("sensor.p1_meter_power")
        ? "sensor.p1_meter_power"
        : this._state("sensor.meter_active_power_total")
          ? "sensor.meter_active_power_total"
          : null;
      const gridSign = gridId === "sensor.meter_active_power_total" ? -1 : 1;
      const useBalance =
        !!this._state(houseId) &&
        !!this._state(batteryId) &&
        !!gridId;
      let pvEntities = ["sensor.pv1_power", "sensor.pv2_power"].filter(
        (id) => !!this._state(id)
      );
      if (!pvEntities.length && this._state("sensor.pv_power")) {
        pvEntities = ["sensor.pv_power"];
      }
      const entities = Array.from(
        new Set([
          ...(useBalance ? [houseId, batteryId, gridId] : []),
          ...pvEntities,
        ])
      );
      if (!entities.length) return;
      const hist = await this._hass.callWS({
        type: "history/history_during_period",
        start_time: start.toISOString(),
        end_time: now.toISOString(),
        entity_ids: entities,
        minimal_response: true,
        no_attributes: true,
      });
      const parseRows = (rows) =>
        (rows || [])
          .map((r) => {
            let t = null;
            const rawTs = r.lu ?? r.lc ?? null;
            if (rawTs !== null && rawTs !== undefined) {
              const num = Number(rawTs);
              if (Number.isFinite(num)) t = new Date(num * 1000);
            }
            if (!t || Number.isNaN(t.getTime())) {
              if (r.last_updated) t = new Date(r.last_updated);
            }
            const v = Number(r.s ?? r.state);
            return t && Number.isFinite(v) && !Number.isNaN(t.getTime())
              ? { t, v }
              : null;
          })
          .filter(Boolean)
          .sort((a, b) => a.t - b.t);
      const series = {};
      for (const id of entities) series[id] = parseRows(hist && hist[id]);
      const anySeries = Object.values(series).some((pts) => pts.length > 0);
      if (!anySeries) return;
      const times = new Set([start.getTime(), now.getTime()]);
      for (const pts of Object.values(series)) {
        for (const p of pts) {
          const tv = p.t.getTime();
          if (tv >= start.getTime() && tv <= now.getTime()) times.add(tv);
        }
      }
      const sorted = Array.from(times).sort((a, b) => a - b);
      const valueAt = (id, when) => {
        const pts = series[id] || [];
        let value = null;
        for (const p of pts) {
          if (p.t.getTime() <= when) value = p.v;
          else break;
        }
        return value;
      };
      const kwhBySlot = Array(96).fill(0);
      for (let i = 0; i < sorted.length - 1; i++) {
        const a = sorted[i];
        const b = sorted[i + 1];
        if (b <= a) continue;
        const house = useBalance ? valueAt(houseId, a) : null;
        const battery = useBalance ? valueAt(batteryId, a) : null;
        const gridRaw = useBalance ? valueAt(gridId, a) : null;
        let pvStr = 0;
        for (const id of pvEntities) {
          pvStr += Math.max(0, Number(valueAt(id, a) || 0));
        }
        let pvW = pvStr;
        if (
          useBalance &&
          house !== null &&
          battery !== null &&
          gridRaw !== null
        ) {
          const grid = gridRaw * gridSign;
          const balance = Math.max(0, house - battery - grid);
          pvW = Math.max(pvW, balance);
        }
        if (!(pvW > 0)) continue;
        let cur = new Date(a);
        const end = new Date(b);
        while (cur < end) {
          const minutes = cur.getHours() * 60 + cur.getMinutes();
          const idx = Math.floor(minutes / 15);
          const slotStart = new Date(cur);
          slotStart.setMinutes(idx * 15, 0, 0);
          slotStart.setMilliseconds(0);
          const slotEnd = new Date(slotStart.getTime() + 15 * 60000);
          const segEnd = end < slotEnd ? end : slotEnd;
          const hours = (segEnd - cur) / 3600000;
          if (idx >= 0 && idx < 96 && hours > 0) {
            kwhBySlot[idx] += (pvW / 1000) * hours;
          }
          cur = segEnd;
        }
      }
      this._pvToday = { at, kwhBySlot };
      if (this._built) {
        this._renderBoth();
        this._renderCostChips();
        this._renderCompare();
      }
    } catch (_e) {
      // keep previous values
    }
  }

  async _loadExpectedSoc() {
    const at = Date.now();
    if (this._forecastSocAt && at - this._forecastSocAt < 5 * 60 * 1000) return;
    this._forecastSocAt = at;
    const profileSeq = ++this._socProfileSeq;
    let profileUpdated = false;
    try {
      const planState = this._state(this._entity("sensor", "plan"));
      const cfgMinSoc = Number(planState?.attributes?.min_soc);
      const minSoc = Number.isFinite(cfgMinSoc) ? cfgMinSoc : 20;
      const data = { soc_entity: this._socEntityId(), min_soc: minSoc, max_soc: 100 };
      Object.assign(data, this._testParams());
      let wins = [];
      try {
        if (Array.isArray(this._planningHintWindows) && this._planningHintWindows.length) {
          wins = wins.concat(this._planningHintWindows);
        }
        wins = (this._currentBothWindows ? (this._currentBothWindows() || []) : []).concat(wins);
      } catch (_e) {
        wins = wins || [];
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
      const response = await this._callServiceWithResponse(
        "goodwe_tou",
        "forecast_soc",
        data
      );
      const now = this._now || new Date();
      const baseDay = startOfDay(now);
      const points = [];
      for (const point of (response && response.points) || []) {
        const moment = new Date(point.time);
        const value = Number(point.soc);
        if (Number.isNaN(value)) continue;
        points.push({ t: moment, soc: value });
      }
      points.sort((a, b) => a.t - b.t);
      const endByOffset = {};
      for (let offset = 0; offset <= 6; offset++) {
        const boundary = addDays(baseDay, offset + 1);
        let value = null;
        for (const point of points) {
          if (point.t <= boundary) value = point.soc;
          else break;
        }
        endByOffset[offset] = value;
      }
      const dayStart = {};
      for (let offset = 1; offset <= 6; offset++) {
        dayStart[offset] = endByOffset[offset - 1];
      }
      this._expectedDayStart = dayStart;
      this._expectedEndSoc = {
        today: endByOffset[0] ?? null,
        tomorrow: endByOffset[1] ?? null,
      };
      this._forecastSocPoints = points;
      if (
        profileSeq === this._socProfileSeq &&
        response &&
        response.profile &&
        typeof response.profile === "object"
      ) {
        const previous = this._profilePayload;
        const sameProfile =
          previous &&
          JSON.stringify(previous.days || {}) ===
            JSON.stringify(response.profile.days || {}) &&
          JSON.stringify(previous.matches || {}) ===
            JSON.stringify(response.profile.matches || {}) &&
          previous.test_today_temp === response.profile.test_today_temp &&
          previous.test_tomorrow_temp === response.profile.test_tomorrow_temp;
        this._profilePayload = response.profile;
        profileUpdated = !sameProfile;
      }
      try {
        const socEntity = this._socEntityId();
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
      this._expectedDayStart = {};
      this._forecastSocPoints = this._forecastSocPoints || [];
    }
    this._renderSoc();
    this._renderPlanHead();
    for (const key of ["today", "tomorrow"]) {
      this._withPlan(key, () => {
        this._renderPrices();
        this._renderDayCost();
      });
    }
    if (this._built) this._renderForecastDays();
    if (profileUpdated && this._built) {
      this._renderBoth();
      this._renderCostChips();
      this._renderCompare();
      this._renderTestButtons();
    }
  }

  async _loadPlanningHints(force = false) {
    if (!this._built || !this._hass) return;
    const at = Date.now();
    if (!force && this._planningHintAt && at - this._planningHintAt < 5 * 60 * 1000) {
      return;
    }
    this._planningHintAt = at;
    const seq = ++this._planningHintSeq;
    try {
      const planState = this._state(this._entity("sensor", "plan"));
      const cfgMinSoc = Number(planState?.attributes?.min_soc);
      const minSoc = Number.isFinite(cfgMinSoc) ? cfgMinSoc : 20;
      const data = { soc_entity: this._socEntityId(), min_soc: minSoc, max_soc: 100 };
      Object.assign(data, this._testParams());
      let wins = [];
      try {
        wins = this._currentBothWindows ? (this._currentBothWindows() || []) : [];
      } catch (_e) {
        wins = [];
      }
      if (wins.length) data.windows = wins;
      const response = await this._callServiceWithResponse(
        "goodwe_tou",
        "planner_outlook",
        data
      );
      if (seq !== this._planningHintSeq) return;
      const windows = Array.isArray(response && response.windows)
        ? response.windows
        : [];
      const days = Array.isArray(response && response.days)
        ? response.days
        : [];
      this._planningHintWindows = windows;
      this._planningHintDays = {};
      for (const day of days) {
        if (day && day.date) this._planningHintDays[String(day.date)] = day;
      }
      const baseDay = startOfDay(this._now || new Date());
      for (const offset of [2, 3, 4, 5, 6]) {
        const key = this._keyForOffset(offset);
        const plan = this._plans[key];
        if (!plan) continue;
        const dateKey = this._dateKey(addDays(baseDay, offset));
        const entry = this._planningHintDays[dateKey];
        const dayWindows =
          entry && Array.isArray(entry.windows) ? entry.windows : [];
        const segs = dayWindows.map((window, index) =>
          this._segFromWindow(window, index)
        );
        while (segs.length < MAX_WINDOWS) segs.push(this._blankSeg(segs.length));
        plan.segs = segs;
      }
      if (!days.length) {
        // Retry within a minute when prices/hints were not available yet.
        this._planningHintAt = Date.now() - 4 * 60 * 1000;
      }
      this._forecastSocAt = 0;
      this._renderPlanHead();
      this._renderSoc();
      this._renderForecastDays();
      this._withPlan("tomorrow", () => this._renderHint());
      this._renderCostChips();
      void this._loadExpectedSoc();
    } catch (_err) {
      // Planning hints are optional; keep the normal planner view working.
    }
  }

  _planningHintSummary(offset) {
    const dayStart = addDays(startOfDay(this._now || new Date()), offset);
    const entry = this._planningHintDays && this._planningHintDays[this._dateKey(dayStart)];
    if (!entry) return "";
    const windows = (entry.windows || []).filter(
      (w) =>
        w &&
        w.enabled !== false &&
        Math.abs(Number(w.power) || 0) > PAUSE_MAX_PCT
    );
    if (!windows.length) return "";
    const parts = windows.map((w) => {
      const power = Number(w.power) || 0;
      const mode = this._t(power < 0 ? "chargeWord" : "dischargeWord");
      return `${mode} ${String(w.start || "").slice(0, 5)}\u2013${String(w.stop || "").slice(0, 5)}`;
    });
    const label = this._t("hintLabel") || "Hint";
    return `${label}: ${parts.join(" \u00b7 ")}`;
  }

  _nextForecastChargeHint() {
    const baseDay = startOfDay(this._now || new Date());
    for (let offset = 2; offset <= 6; offset++) {
      const dayStart = addDays(baseDay, offset);
      const entry = this._planningHintDays && this._planningHintDays[this._dateKey(dayStart)];
      if (!entry) continue;
      for (const w of entry.windows || []) {
        if (!w || w.enabled === false) continue;
        const power = Number(w.power) || 0;
        if (power >= 0 || Math.abs(power) <= PAUSE_MAX_PCT) continue;
        const dateLabel = `${pad(dayStart.getDate())}-${pad(dayStart.getMonth() + 1)}`;
        const range = `${String(w.start || "").slice(0, 5)}\u2013${String(w.stop || "").slice(0, 5)}`;
        const template = this._t("nextChargeHint") || "Next charge hint: {value}";
        return template.replace("{value}", `${dateLabel} ${range}`);
      }
    }
    return "";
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
    const next = addDays(dayStart, 1);
    const now = this._now || new Date();
    const slots = (this._priceSlots || []).filter((s) => s.t >= dayStart && s.t < next);
    const dayProfile = this._profileForDay(dayStart);
    const loadArr = dayProfile.load;
    const impArr = dayProfile.import;
    const expArr = dayProfile.export;
    const baseDay = startOfDay(now);
    const dayDiff = Math.round(
      (Date.UTC(dayStart.getFullYear(), dayStart.getMonth(), dayStart.getDate()) -
        Date.UTC(baseDay.getFullYear(), baseDay.getMonth(), baseDay.getDate())) /
        86400000
    );
    const isToday = dayDiff === 0;
    const planKey = this._keyForOffset(dayDiff);
    const segs = (this._plans && this._plans[planKey] && this._plans[planKey].segs) || [];
    const dayNameKey = DAY_KEYS[(this._todayIdx + dayDiff + 700) % 7];
    const planState = this._state ? this._state(this._entity("sensor", "plan")) : null;
    const pAttrs = (planState && planState.attributes) || {};
    const maxCharge = Number(pAttrs.max_charge_power || pAttrs.power_kw || 7) || 7;
    const chargeKw = Number(pAttrs.charge_kw || 0) || maxCharge;
    const dischargeKw = Number(pAttrs.discharge_kw || 0) || maxCharge;
    const capacityKwh = Math.max(1, Number(pAttrs.capacity_kwh) || 30);
    const minSoc = Number.isFinite(Number(pAttrs.min_soc)) ? Number(pAttrs.min_soc) : 20;
    const maxSoc = Number.isFinite(Number(pAttrs.target_soc)) ? Number(pAttrs.target_soc) : 100;
    const minKwh = capacityKwh * clamp(minSoc, 0, 100) / 100;
    const maxKwh = capacityKwh * clamp(maxSoc, 0, 100) / 100;
    const rteState = this._state ? this._state("number.goodwe_time_of_use_rte") : null;
    const rteValue = Number(rteState && rteState.state);
    const rte = clamp((Number.isFinite(rteValue) ? rteValue : 95) / 100, 0.1, 1);
    const batteryCostState = this._state ? this._state("number.goodwe_time_of_use_battery_cost") : null;
    const batteryCostValue = Number(batteryCostState && batteryCostState.state);
    const batteryCostPerKwh = (Number.isFinite(batteryCostValue) ? batteryCostValue : 5) / 100;
    const socState = this._state ? this._state(this._socEntityId()) : null;
    const liveSoc = Number(socState && socState.state);
    const forecastStartSoc = Number(
      this._expectedDayStart && this._expectedDayStart[dayDiff]
    );
    const fallbackSoc = typeof this._socAtMinutes === "function"
      ? Number(this._socAtMinutes(now.getHours() * 60 + now.getMinutes()))
      : NaN;
    const startSoc = isToday
      ? (Number.isFinite(liveSoc) ? liveSoc : (Number.isFinite(fallbackSoc) ? fallbackSoc : 50))
      : (Number.isFinite(forecastStartSoc) ? forecastStartSoc : (Number.isFinite(liveSoc) ? liveSoc : 50));
    const batteryStartSoc = clamp(startSoc, minSoc, maxSoc);
    let batteryKwh = capacityKwh * batteryStartSoc / 100;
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
        const houseKwh = Math.max(0, Number(loadArr[idx] || 0)) * 0.25;
        const pvKwh = Math.max(0, this._pvKwhAtIndex(dayStart, idx));
        const houseNeed = Math.max(0, houseKwh - Math.min(houseKwh, pvKwh));
        const pvSurplus = Math.max(0, pvKwh - houseKwh);
        let gridImport = 0;
        let gridExport = 0;
        const isCharge = ["charge", "extra_charge", "protective_charge", "pause"].includes(mode);
        if (mode === "discharge") {
          const wanted = Math.max(0, dischargeKw * pct * 0.25);
          const available = Math.max(0, batteryKwh - minKwh);
          const delivered = Math.min(wanted, available);
          batteryKwh -= delivered;
          const net = houseNeed - delivered;
          if (net >= 0) gridImport += net;
          else gridExport += -net;
          gridExport += pvSurplus;
        } else if (isCharge) {
          // Forced/standby charge: grid supplies the house and the charge power;
          // PV surplus is not counted as extra battery charge in this window.
          const wanted = Math.max(0, chargeKw * pct * 0.25);
          const room = Math.max(0, (maxKwh - batteryKwh) / rte);
          const fromGrid = Math.min(wanted, room);
          batteryKwh = Math.min(maxKwh, batteryKwh + fromGrid * rte);
          gridImport += houseNeed + fromGrid;
          if (mode !== "pause") futureCost += fromGrid * batteryCostPerKwh;
          gridExport += pvSurplus;
        } else {
          // General/self-consumption and ECO: PV offsets house load first, the
          // battery covers the remaining house load down to min SOC, and PV
          // surplus charges the battery before any residual export.
          if (houseNeed > 0) {
            const available = Math.max(0, batteryKwh - minKwh);
            const delivered = Math.min(houseNeed, available);
            batteryKwh -= delivered;
            gridImport += houseNeed - delivered;
          }
          if (pvSurplus > 0) {
            const room = Math.max(0, (maxKwh - batteryKwh) / rte);
            const solarToBattery = Math.min(pvSurplus, room, Math.max(0, chargeKw) * 0.25);
            batteryKwh = Math.min(maxKwh, batteryKwh + solarToBattery * rte);
            gridExport += pvSurplus - solarToBattery;
          }
        }
        futureCost += gridImport * Number(s.price);
        futureExport += gridExport * Number(s.exportPrice ?? s.price);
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
    const gasDay = this._gasSeries?.days?.get(this._dateKey(dayStart));
    const gasCost = gasDay ? Number(gasDay.cost || 0) : 0;
    const gasKwh = gasDay ? Number(gasDay.kwh || 0) : 0;
    const gasM3 = gasDay ? Number(gasDay.m3 || 0) : 0;
    const gasHotwaterM3 = gasDay ? Number(gasDay.hotwater_m3 || 0) : 0;
    const gasHeatingM3 = gasDay ? Number(gasDay.heating_m3 || 0) : 0;
    const gasHotwaterKwh = gasDay ? Number(gasDay.hotwater_kwh || 0) : 0;
    const gasHeatingKwh = gasDay ? Number(gasDay.heating_kwh || 0) : 0;
    const gasWaterM3 = gasDay ? Number(gasDay.water_m3 || 0) : 0;
    const hasGas = Number(this._gasSeries?.hasGas) && (gasM3 > 0.005 || gasCost > 0);
    const electricityKwh = (loadArr || []).reduce((a, v) => a + Math.max(0, Number(v) || 0), 0) * 0.25;
    return {
      cost: x + y,
      electricityCost: x + y,
      electricityKwh,
      gasCost,
      gasKwh,
      gasM3,
      gasHotwaterM3,
      gasHeatingM3,
      gasHotwaterKwh,
      gasHeatingKwh,
      gasWaterM3,
      hasGas,
      used: x,
      expected: y,
      hasPrices: slots.length > 0,
      slots: slots.length,
      rte,
      batteryCostPerKwh,
      batteryStartSoc,
      batteryEndSoc: capacityKwh > 0 ? batteryKwh / capacityKwh * 100 : batteryStartSoc,
    };
  }


  async _loadProfile(kind) {
    const def = kind === 'taxes' ? 'nl_2026.yaml' : 'tibber.yaml';
    const name = window.prompt(`Load ${kind} profile (YAML filename in /config/goodwe_tou_tariffs/${kind}/):`, def);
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
          <h3 style="margin:0">${escapeHtml(this._t("historyTitle"))}</h3>
          <div style="display:flex;gap:8px;align-items:center;"><select id="hist-month"></select><button id="hist-close" class="modebtn">${escapeHtml(this._t("close"))}</button></div>
        </div>
        <div id="hist-body">${escapeHtml(this._t("loading"))}</div>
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
    body.textContent = this._t("loading");
    try {
      const res = await this._hass.callService('goodwe_tou', 'get_plan_history', month ? {month} : {}, undefined, true, true);
      const data = res?.response || res || {};
      const months = (data.months || []).slice().sort().reverse();
      const cur = data.month || month || (months[0]||'');
      if (sel && sel.options.length !== months.length) {
        sel.innerHTML = months.map(m=>`<option value="${m}" ${m===cur?'selected':''}>${m}</option>`).join('');
      }
      if (sel && cur) sel.value = cur;
      const rows = data.rows || [];
      if (!rows.length) { body.innerHTML = `<p>${escapeHtml(this._t("noHistoryMonth"))}</p>`; return; }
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
          <th style="text-align:left;border-bottom:1px solid #ccc;padding:6px 8px;min-width:70px">${escapeHtml(this._t("time"))}</th>
          <th style="text-align:right;border-bottom:1px solid #ccc;padding:6px 8px;min-width:120px">${escapeHtml(this._t("importPrice"))}</th>
          <th style="text-align:right;border-bottom:1px solid #ccc;padding:6px 8px;min-width:120px">${escapeHtml(this._t("exportPrice"))}</th>
          <th style="text-align:left;border-bottom:1px solid #ccc;padding:6px 8px;min-width:110px">${escapeHtml(this._t("mode"))}</th>
          <th style="text-align:left;border-bottom:1px solid #ccc;padding:6px 8px;min-width:220px">${escapeHtml(this._t("reasonCol"))}</th>
        </tr></thead><tbody>`;
      for (const r of items) {
        const t = String(r.tijd||'').slice(11,16);
        const mode = String(r.planned_mode||'');
        const color = mode==='charge'?'#b71c1c':mode==='discharge'?'#1b5e20':mode==='pause'?'#1565c0':'#666';
        table += `<tr>
            <td style="padding:5px 8px;border-bottom:1px solid #eee">${esc(t)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee;text-align:right">${esc(r.import_eur_kwh)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee;text-align:right">${esc(r.export_eur_kwh)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee;color:${color};font-weight:600">${esc(mode)}</td>
            <td style="padding:5px 8px;border-bottom:1px solid #eee">${esc(r.reason||'')}</td>
          </tr>`;
      }
      table += `</tbody></table></div>`;
      body.innerHTML = `<div style="opacity:.75;margin-bottom:8px">${escapeHtml(this._t("historySource"))}</div>
        <div style="display:flex;gap:12px;align-items:flex-start;">
          <div style="width:220px;min-width:180px;max-height:60vh;overflow:auto">${list}</div>
          <div style="flex:1;min-width:0">${table}</div>
        </div>`;
      body.querySelectorAll('[data-day]').forEach(btn => btn.addEventListener('click', () => { this._historyDay = btn.getAttribute('data-day'); this._renderHistory(sel?.value); }));
    } catch (e) {
      body.innerHTML = `<p style="color:#c62828">${escapeHtml(this._t("historyLoadFailed", String(e?.message||e)))}</p>`;
    }
  }

  async _openInvoice() {
    const modal = this.shadowRoot?.querySelector("#invoice_modal");
    if (!modal) return;
    modal.style.display = "flex";
    await this._renderInvoice();
  }

  _closeInvoice() {
    const modal = this.shadowRoot?.querySelector("#invoice_modal");
    if (modal) modal.style.display = "none";
  }

  async _renderInvoice(month) {
    const body = this.shadowRoot?.querySelector("#invoice_body");
    const sel = this.shadowRoot?.querySelector("#invoice_month");
    if (!body) return;
    body.textContent = this._t ? (this._t("loading") || "Loading...") : "Loading...";
    try {
      const res = await this._hass.callService(
        "goodwe_tou", "get_invoice", month ? { month } : {}, undefined, true, true
      );
      const d = (res && res.response !== undefined) ? res.response : (res || {});
      const months = (d.months || []).slice().sort().reverse();
      const cur = d.month || month || months[0] || "";
      if (sel && sel.options.length !== months.length) {
        sel.innerHTML = months.map(m => `<option value="${m}" ${m === cur ? "selected" : ""}>${m}</option>`).join("");
      }
      if (sel && cur) sel.value = cur;
      if (d.error) {
        body.innerHTML = `<p style="color:#c62828">${String(d.error)}</p>`;
        return;
      }
      const imp = Number(d.import_kwh || 0);
      const exp = Number(d.export_kwh || 0);
      const energyImp = Number(d.energy_import_excl_eur_kwh || 0);
      const energyExp = Number(d.energy_export_excl_eur_kwh || 0);
      const rates = d.rates || {};
      const inkoop = Number(rates.inkoop_per_kwh || 0);
      const sell = Number(rates.sell_fee_per_kwh || 0);
      const tax = Number(rates.energy_tax_per_kwh || 0);
      const vatPct = Number(rates.vat_percent ?? 21);
      const days = Number(d.days || 0);
      const sys = Number(rates.systembeheer_per_day || 0);
      const vast = Number(rates.vaste_levering_per_month || 0);
      const verm = Number(rates.verminderling_eb_per_day ?? rates.vermindering_eb_per_day ?? 0);
      const varExcl = Number(d.variable_excl_btw || 0);
      const terExcl = Number(d.export_excl_btw || 0);
      const fixedExcl = Number(d.fixed_excl_btw || 0);
      const btwAmount = Number(d.btw || 0);
      const totalIncl = Number(d.total_incl_btw || 0);
      const fmt = (n) => `€ ${Number(n).toFixed(2)}`;
      const fmtCt = (n) => `${(Number(n) * 100).toFixed(2)} ct/kWh`;
      const fmtKwh = (n) => `${Number(n).toFixed(2)} kWh`;
      const source = d.csv ? `goodwe_tou/${d.csv}` : `goodwe_tou/verbruiksgegevens_${cur}.csv`;
      body.innerHTML = `
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px;">
          <div><b>${escapeHtml(this._t("period"))}:</b> ${escapeHtml(cur || "-")}</div>
          <div><b>${escapeHtml(this._t("source"))}:</b> ${escapeHtml(source)}</div>
        </div>
        <div style="border:1px solid var(--divider-color,#ddd);border-radius:8px;padding:12px;margin-bottom:10px;">
          <div style="font-weight:700;margin-bottom:6px;">${escapeHtml(this._t("variableCosts"))}</div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("consumptionCost", fmtKwh(imp), fmtCt(energyImp)))}</span><span>${fmt(imp * energyImp)}</span></div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("purchaseFee", fmtKwh(imp), fmtCt(inkoop)))}</span><span>${fmt(imp * inkoop)}</span></div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("energyTax", fmtKwh(imp), fmtCt(tax)))}</span><span>${fmt(imp * tax)}</span></div>
          <div style="display:flex;justify-content:space-between;font-weight:700;border-top:1px solid #ddd;margin-top:6px;padding-top:6px;"><span>${escapeHtml(this._t("subtotalExclVat"))}</span><span>${fmt(varExcl)}</span></div>
        </div>
        <div style="border:1px solid var(--divider-color,#ddd);border-radius:8px;padding:12px;margin-bottom:10px;">
          <div style="font-weight:700;margin-bottom:6px;">${escapeHtml(this._t("feedInProduction"))}</div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("production", fmtKwh(exp), fmtCt(-energyExp)))}</span><span>${fmt(-(exp * energyExp))}</span></div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("purchaseFee", fmtKwh(exp), fmtCt(-inkoop)))}</span><span>${fmt(-(exp * inkoop))}</span></div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("salesFee", fmtKwh(exp), fmtCt(sell)))}</span><span>${fmt(exp * sell)}</span></div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("energyTax", fmtKwh(exp), fmtCt(-tax)))}</span><span>${fmt(-(exp * tax))}</span></div>
          <div style="display:flex;justify-content:space-between;font-weight:700;border-top:1px solid #ddd;margin-top:6px;padding-top:6px;"><span>${escapeHtml(this._t("subtotalExclVat"))}</span><span>${fmt(terExcl)}</span></div>
        </div>
        <div style="border:1px solid var(--divider-color,#ddd);border-radius:8px;padding:12px;margin-bottom:10px;">
          <div style="font-weight:700;margin-bottom:6px;">${escapeHtml(this._t("fixedCosts"))}</div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("systemMgmtCost", days, sys.toFixed(2)))}</span><span>${fmt(days * sys)}</span></div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("supplyMonthly"))}</span><span>${fmt(vast)}</span></div>
          <div style="display:flex;justify-content:space-between"><span>${escapeHtml(this._t("taxReduction", days, verm.toFixed(2)))}</span><span>${fmt(days * verm)}</span></div>
          <div style="display:flex;justify-content:space-between;font-weight:700;border-top:1px solid #ddd;margin-top:6px;padding-top:6px;"><span>${escapeHtml(this._t("subtotalExclVat"))}</span><span>${fmt(fixedExcl)}</span></div>
        </div>
        <div style="display:flex;justify-content:space-between;padding:6px 2px;"><span>${escapeHtml(this._t("vat", vatPct))}</span><span>${fmt(btwAmount)}</span></div>
        <div style="display:flex;justify-content:space-between;font-weight:800;font-size:16px;padding:8px 2px;border-top:2px solid #999;"><span>${escapeHtml(this._t("totalInclVat"))}</span><span>${fmt(totalIncl)}</span></div>
        <div style="margin-top:8px;color:var(--secondary-text-color);font-size:11px;">${escapeHtml(this._t("invoiceNote"))}</div>
      `;
    } catch (e) {
      body.textContent = this._t("errorWith", e && e.message ? e.message : e);
    }
  }

  _renderCostChips() {
    const root = this.shadowRoot;
    if (!root || !this._hass) return;
    const todayStart = startOfDay(this._now || new Date());
    const tomorrowStart = addDays(todayStart, 1);

    const today = this._dayCostSummary(todayStart);
    const pr = this._pricing();
    const useNext = new Date().toISOString().slice(0,10) >= String(pr.switchoverDate || "9999-12-31");
    const activeFixed = useNext ? pr.nextYear : pr;
    const monthlyFixed = (Number(activeFixed.networkMonthly) || 0) + (Number(activeFixed.supplierMonthly) || 0);
    const todayGas = today.hasGas ? Number(today.gasCost || 0) : 0;
    const totalWithFixed = (Number(today.cost) || 0) + todayGas + monthlyFixed;
    const todayEl = root.querySelector("#daycost_val");
    const todayChip = root.querySelector("#daycost_chip");
    if (todayEl) todayEl.textContent = today.hasPrices
      ? `${this._t('today') || 'Today'}: €${today.cost.toFixed(2)}${today.hasGas ? ` + ${this._tf('gasLabel', 'Gas')} €${todayGas.toFixed(2)}` : ''} | ${this._t('monthlyFixed') || 'Monthly fixed'}: €${monthlyFixed.toFixed(2)} | ${this._t('total') || 'Total'}: €${totalWithFixed.toFixed(2)}${today.hasGas ? ` · ${today.gasKwh.toFixed(1)} kWh (${today.gasM3.toFixed(2)} m³)` : ''}`
      : `${this._t('today') || 'Today'}: ${this._t('waitingPrices') || 'Waiting for prices'}`;
    if (todayChip) todayChip.title = this._t('todayCostTitle') || "Today = electricity (24h, import − export). Monthly fixed = network + supplier (monthly base, not per kWh). Total = today electricity + monthly fixed.";

    const tomorrow = this._dayCostSummary(tomorrowStart);
    const tomUseNext = addDays(todayStart,1).toISOString().slice(0,10) >= String(pr.switchoverDate || "9999-12-31");
    const tomFixedCfg = tomUseNext ? pr.nextYear : pr;
    const tomMonthlyFixed = (Number(tomFixedCfg.networkMonthly) || 0) + (Number(tomFixedCfg.supplierMonthly) || 0);
    const tomGas = tomorrow.hasGas ? Number(tomorrow.gasCost || 0) : 0;
    const tomTotal = (Number(tomorrow.cost) || 0) + tomGas + tomMonthlyFixed;
    const tomEl = root.querySelector("#tomorrow_cost_val");
    const tomChip = root.querySelector("#tomorrow_cost_chip");
    if (tomEl) tomEl.textContent = tomorrow.hasPrices
      ? `${this._t('tomorrow') || 'Tomorrow'}: €${tomorrow.cost.toFixed(2)}${tomorrow.hasGas ? ` + ${this._tf('gasLabel', 'Gas')} €${tomGas.toFixed(2)}` : ''} | ${this._t('monthlyFixed') || 'Monthly fixed'}: €${tomMonthlyFixed.toFixed(2)} | ${this._t('total') || 'Total'}: €${tomTotal.toFixed(2)}${tomorrow.hasGas ? ` · ${tomorrow.gasKwh.toFixed(1)} kWh (${tomorrow.gasM3.toFixed(2)} m³)` : ''}`
      : `${this._t('tomorrow') || 'Tomorrow'}: ${this._t('waitingPrices') || 'Waiting for prices'}`;
    if (tomChip) tomChip.title = this._t('tomorrowCostTitle') || "Tomorrow = electricity (24h, import − export). Monthly fixed = network + supplier (monthly base, not per kWh). Total = tomorrow electricity + monthly fixed.";
  }

  _calcInputSignature() {
    const priceSig = (this._priceSlots || [])
      .map((slot) => {
        const t = slot.t instanceof Date ? slot.t.getTime() : String(slot.t || "");
        return `${t}:${Number(slot.price) || 0}:${Number(slot.exportPrice) || 0}:${slot.predicted ? 1 : 0}`;
      })
      .join("|");
    const profileId = typeof this._profileEntityId === "function" ? this._profileEntityId() : "";
    const profile = profileId ? this._state(profileId) : null;
    const profileSig = profile
      ? `${profile.state}|${profile.last_updated || profile.last_changed || ""}`
      : "";
    const temp = (v) => (Number.isFinite(v) ? String(Math.round(v)) : "auto");
    return [
      Number(this._spreadCt).toFixed(3),
      Number(this._batteryCostCt).toFixed(3),
      Number(this._rtePct).toFixed(3),
      temp(this._testTodayTemp),
      temp(this._testTomorrowTemp),
      JSON.stringify(this._testPeaks || []),
      priceSig,
      profileSig,
    ].join("~");
  }

  _refreshCalcDirty() {
    const sig = this._calcInputSignature();
    if (this._calcBaselineSig === null) {
      this._calcBaselineSig = sig;
      this._calcDirty = false;
      return;
    }
    if (sig !== this._calcBaselineSig) {
      this._calcDirty = true;
    }
  }

  _markCalculated() {
    this._calcBaselineSig = this._calcInputSignature();
    this._calcDirty = false;
  }

  _renderCalcButtons() {
    const root = this.shadowRoot;
    if (!root) return;
    const need = !!this._calcDirty;
    root.querySelectorAll(".calcbtn").forEach((btn) => {
      btn.classList.toggle("primary", need);
      btn.title = need
        ? (this._t("calcNeededTitle") || "Something changed since the last calculation — click to recalculate.")
        : (this._t("calcUpToDateTitle") || "No changes since the last calculation.");
    });
  }

  _renderApplyButtons() {
    const root = this.shadowRoot;
    this._renderCalcButtons();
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
    const manual = root && root.querySelector("#apply");
    if (manual) {
      manual.textContent = blocked ? "write is blocked" : this._t("apply");
      manual.disabled = blocked || this._applying;
    }
    const remove = root && root.querySelector("#remove_schedule");
    if (remove) remove.disabled = blocked;
    const planState = this._state(this._entity("sensor", "plan"));
    const planAvail = planState && planState.state && !["unknown","unavailable"].includes(planState.state);
    const manualMode = (planState && planState.attributes && planState.attributes.planner_manual_mode) || (planAvail ? "auto" : "unknown");
    const isManual = !["auto", "aggressive"].includes(manualMode);
    const forceEco = root && root.querySelector("#force_eco");
    if (forceEco) {
      forceEco.style.display = isManual ? "" : "none";
      forceEco.textContent = "ECO";
      forceEco.title = this._t("forceEcoMode");
      forceEco.disabled = blocked;
    }
    const differs = !!this._differs;
    if (manual) manual.classList.toggle("primary", !this._applying && (isManual || differs) && !blocked);
    const info = root && root.querySelector("#programmedInfo");
    if (info) {
      const show = !differs && !blocked;
      info.classList.toggle("show", show);
      info.innerHTML = show
        ? `<span class="info">i</span><span>${escapeHtml(this._t("programmedInfo"))}</span>`
        : "";
    }
  }

  _renderTestButtons() {
    const root = this.shadowRoot;
    if (!root) return;
    const btn = root.querySelector("#test");
    if (!btn) return;
    const rules = Array.isArray(this._testPeaks) ? this._testPeaks : [];
    const activeRules = rules.filter((rule) => {
      const factor = Number(rule.factor);
      return Number.isFinite(factor) && factor !== 1 && factor >= -10 && factor <= 10;
    });
    const active =
      Number.isFinite(this._testTodayTemp) ||
      Number.isFinite(this._testTomorrowTemp) ||
      activeRules.length > 0;
    btn.textContent = this._t("testButton") || "Test";
    btn.classList.toggle("test-active", active);
    btn.title = activeRules.length
      ? `${this._t("testPeakTitle") || "Peak simulation"}: ${activeRules.length}`
      : "";
  }

  _spanFactor(start, end) {
    const rules = Array.isArray(this._testPeaks) ? this._testPeaks : [];
    const found = rules.find((rule) => rule.start === start && rule.end === end);
    return found ? Number(found.factor) : null;
  }

  _syncTempListForPeakDay() {
    const root = this.shadowRoot;
    const dayEl = root && root.querySelector("#testPeakDay");
    const day = Math.max(0, Math.min(6, Math.round(Number(dayEl ? dayEl.value : 0))));
    const select = this._testTempListEl;
    if (!select) return;
    const active = day === 0 ? this._testTodayTemp : day === 1 ? this._testTomorrowTemp : null;
    select.value = Number.isFinite(active) ? String(Math.round(active)) : "";
  }

  _syncFactorFromSpan() {
    const root = this.shadowRoot;
    const startEl = root && root.querySelector("#testPeakStart");
    const endEl = root && root.querySelector("#testPeakEnd");
    const factorEl = root && root.querySelector("#testPeakFactor");
    if (!startEl || !endEl || !factorEl) return;
    const start = String(startEl.value || "").slice(0, 5);
    const end = String(endEl.value || "").slice(0, 5);
    const known = this._spanFactor(start, end);
    if (known !== null && Number.isFinite(known)) factorEl.value = String(known);
  }

  _readPeakFields() {
    const root = this.shadowRoot;
    const dayEl = root && root.querySelector("#testPeakDay");
    const startEl = root && root.querySelector("#testPeakStart");
    const endEl = root && root.querySelector("#testPeakEnd");
    const factorEl = root && root.querySelector("#testPeakFactor");
    const day = Math.max(0, Math.min(6, Math.round(Number(dayEl ? dayEl.value : 0))));
    const start = startEl && startEl.value ? String(startEl.value).slice(0, 5) : "18:00";
    const end = endEl && endEl.value ? String(endEl.value).slice(0, 5) : "22:00";
    let factor = factorEl ? Number(factorEl.value) : 1;
    if (!Number.isFinite(factor)) factor = 1;
    factor = Math.max(-10, Math.min(10, factor));
    return { day, start, end, factor };
  }

  _setPeakRule(day, start, end, factor) {
    const rules = Array.isArray(this._testPeaks) ? this._testPeaks : [];
    const sameSpan = rules.filter((rule) => rule.start === start && rule.end === end);
    if (factor === 1) {
      if (sameSpan.length) {
        this._testPeaks = rules.map((rule) =>
          rule.start === start && rule.end === end ? { ...rule, factor: 1 } : rule
        );
      }
      return;
    }
    const days = new Set(sameSpan.map((rule) => Number(rule.day)));
    days.add(Number(day));
    const others = rules.filter((rule) => !(rule.start === start && rule.end === end));
    this._testPeaks = others.concat(
      Array.from(days)
        .sort((a, b) => a - b)
        .map((d) => ({ day: d, start, end, factor }))
    );
  }

  _applyPeakFields(triggerCalc) {
    const fields = this._readPeakFields();
    if (fields.start < fields.end) {
      this._setPeakRule(fields.day, fields.start, fields.end, fields.factor);
      this._testPeakLastDay = fields.day;
      this._testPeakLastStart = fields.start;
      this._testPeakLastEnd = fields.end;
      this._testPeakLastFactor = fields.factor;
    }
    if (this._rawPriceSlots) {
      this._priceSlots = this._simulatePeakPrices(this._rawPriceSlots);
    }
    this._renderTestPeakRules();
    this._forecastSocAt = 0;
    this._calcDirty = true;
    this._renderCalcButtons();
    if (triggerCalc) this._calc();
  }

  _openTestTempModal() {
    const payload = this._profilePayloadForDisplay() || {};
    const rawTemps = Array.isArray(payload.available_temps)
      ? payload.available_temps
      : [];
    const temps = Array.from(
      new Set(
        rawTemps
          .map((v) => Math.round(Number(v)))
          .filter((v) => Number.isFinite(v))
      )
    ).sort((a, b) => a - b);
    const select = this._testTempListEl;
    if (!select) return;
    select.innerHTML = "";
    const autoOpt = document.createElement("option");
    autoOpt.value = "";
    autoOpt.textContent = this._t("testTempAutoOption");
    select.appendChild(autoOpt);
    for (const temp of temps) {
      const opt = document.createElement("option");
      opt.value = String(temp);
      opt.textContent = `${temp}°C`;
      select.appendChild(opt);
    }
    if (this._testTempTitleEl) {
      this._testTempTitleEl.textContent = this._t("testButton") || "Test";
    }
    const root = this.shadowRoot;
    const dayEl = root && root.querySelector("#testPeakDay");
    const startEl = root && root.querySelector("#testPeakStart");
    const endEl = root && root.querySelector("#testPeakEnd");
    const factorEl = root && root.querySelector("#testPeakFactor");
    if (dayEl) dayEl.value = String(this._testPeakLastDay || 0);
    if (startEl) startEl.value = this._testPeakLastStart;
    if (endEl) endEl.value = this._testPeakLastEnd;
    if (factorEl) {
      const known = this._spanFactor(this._testPeakLastStart, this._testPeakLastEnd);
      factorEl.value = String(known !== null ? known : this._testPeakLastFactor);
    }
    this._syncTempListForPeakDay();
    this._renderTestPeakRules();
    this._testModalWhich = "test";
    if (this._testTempModalEl) this._testTempModalEl.classList.add("show");
  }

  _renderTestPeakRules() {
    const el = this.shadowRoot && this.shadowRoot.querySelector("#testPeakRules");
    if (!el) return;
    const rules = Array.isArray(this._testPeaks) ? this._testPeaks : [];
    if (!rules.length) {
      el.textContent = this._t("testPeakNone") || "No peak simulations active";
      return;
    }
    const spans = new Map();
    for (const rule of rules) {
      const key = `${rule.start}|${rule.end}`;
      if (!spans.has(key)) {
        spans.set(key, { start: rule.start, end: rule.end, factor: rule.factor, days: [] });
      }
      spans.get(key).days.push(Number(rule.day));
    }
    const prefix = this._t("testPeakDayShort") || "Day";
    el.textContent = Array.from(spans.values())
      .map(
        (span) =>
          `${span.start}–${span.end} ×${span.factor} · ${prefix} ${span.days
            .sort((a, b) => a - b)
            .join(", ")}`
      )
      .join("\n");
  }

  _closeTestTempModal() {
    this._testModalWhich = null;
    if (this._testTempModalEl) this._testTempModalEl.classList.remove("show");
  }

  _applyTestTempModal() {
    if (!this._testModalWhich) return;
    const root = this.shadowRoot;
    const dayEl = root && root.querySelector("#testPeakDay");
    const day = Math.max(0, Math.min(6, Math.round(Number(dayEl ? dayEl.value : 0))));
    const raw = this._testTempListEl ? this._testTempListEl.value : "";
    const value = raw === "" ? null : Math.round(Number(raw));
    const temp = Number.isFinite(value) ? value : null;
    if (day === 0) this._testTodayTemp = temp;
    else if (day === 1) this._testTomorrowTemp = temp;
    this._applyPeakFields(false);
    this._closeTestTempModal();
    this._profilePayload = null;
    this._forecastSocAt = 0;
    this._renderTestButtons();
    this._calcDirty = true;
    this._renderCalcButtons();
    this._calc();
  }

  _renderSoc() {
    const state = this._state(this._socEntityId());
    const value = state ? Number(state.state) : NaN;
    const current = Number.isFinite(value) ? Math.min(100, Math.max(0, value)) : null;
    const expectedStart = this._expectedDayStart || {};
    for (const key of this._planKeys()) {
      const plan = this._plans[key];
      if (!plan || !plan.socEl) continue;
      const offset = this._offsetForKey(key);
      const soc = offset === 0 ? current : expectedStart[offset];
      this._paintSoc(plan.socEl, Number.isFinite(Number(soc)) ? Number(soc) : null);
    }
    this._renderBattTemp();
    this._renderProtection();
  }

  _renderProtection() {
    const cellState = this._state("sensor.goodwe_time_of_use_laagste_celspanning");
    const ca = (cellState && cellState.attributes) || {};
    let level = String(ca.bms_warning_level || "ok");
    let text = String(ca.warning_text || "");
    if (level === "ok" || !text) {
      const planState = this._state(this._entity("sensor", "plan"));
      const a = (planState && planState.attributes) || {};
      const planText = JSON.stringify([a.summary, a.notes, a.reasons]).toLowerCase();
      const active = planText.includes("critical_cell") || planText.includes("laagste celspanning") || planText.includes("critical cell");
      if (active) {
        level = "critical";
        text = "Battery protection";
      }
    }
    for (const key of ["today", "tomorrow"]) {
      const el = this._root && this._root.querySelector(`#protect-${key}`);
      if (!el) continue;
      const show = level !== "ok" && key === "today";
      el.style.display = show ? "inline-flex" : "none";
      el.style.marginLeft = "6px";
      el.style.padding = "2px 7px";
      el.style.borderRadius = "8px";
      el.style.fontSize = ".68rem";
      el.style.fontWeight = "700";
      el.style.lineHeight = "1.25";
      el.style.whiteSpace = "normal";
      el.style.maxWidth = "100%";
      el.style.color = "#fff";
      el.style.background = level === "critical" ? "#d32f2f" : "#ef6c00";
      el.textContent = show ? `⚠ ${text}` : "";
      el.title = show ? text : "";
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
    // LFP display thresholds: the absolute low danger is 3.00 V. The 3.15 V
    // automation guard is intentionally not used for the indicator, because a
    // cell can momentarily dip there under load while 8+ kWh remains above the
    // minimum SOC.
    const lowDangerV = 3.00;
    const lowWarnV = 3.10;
    const highWarnV = 3.55;   // LFP near-full warning
    const highDangerV = 3.65; // LFP max charge voltage
    const chemState = this._state("select.goodwe_time_of_use_battery_chemistry");
    const chem = String((chemState && chemState.state) || "");
    const isLfp = !chem || /lfp|lithium-ijzer|lithium iron|eisenphosphat/i.test(chem);
    const tempCold = minT != null && minT < 10;
    const tempHot = maxT != null && maxT >= 45;
    const vminState = minV == null ? "" : (isLfp && minV <= lowDangerV ? "danger" : (isLfp && minV <= lowWarnV ? "warn" : ""));
    const vmaxState = maxV == null ? "" : (isLfp && maxV >= highDangerV ? "danger" : (isLfp && maxV >= highWarnV ? "warn" : ""));
    for (const key of ["today"]) {
      const el = this.shadowRoot && this.shadowRoot.querySelector(`#btemp-${key}`);
      if (el) {
        const vals = el.querySelector(".tvals");
        const icon = el.querySelector(".ticon");
        el.classList.toggle("hot", tempHot);
        el.classList.toggle("cold", !tempHot && tempCold);
        if (vals) {
          const tText = (minT == null && maxT == null) ? "—" : `${minT == null ? "—" : minT.toFixed(1)}°/${maxT == null ? "—" : maxT.toFixed(1)}°C`;
          vals.textContent = tText;
        }
        el.title = [
          `Min cell temp: ${minT == null ? "—" : minT.toFixed(1) + "°C"}`,
          `Max cell temp: ${maxT == null ? "—" : maxT.toFixed(1) + "°C"}`,
          `LFP cold warning: < 10°C · hot warning: ≥ 45°C`,
        ].join("\n");
        if (icon) icon.setAttribute("icon", "mdi:thermometer");
      }
      const vEl = this.shadowRoot && this.shadowRoot.querySelector(`#bvolt-${key}`);
      if (vEl) {
        const vminEl = vEl.querySelector(".vmin");
        const vmaxEl = vEl.querySelector(".vmax");
        if (vminEl) {
          vminEl.textContent = minV == null ? "min —" : `min ${minV.toFixed(3)} V`;
          vminEl.className = `vitem vmin${vminState ? " " + vminState : ""}`;
        }
        if (vmaxEl) {
          vmaxEl.textContent = maxV == null ? "max —" : `max ${maxV.toFixed(3)} V`;
          vmaxEl.className = `vitem vmax${vmaxState ? " " + vmaxState : ""}`;
        }
        vEl.title = [
          `Min cell voltage: ${minV == null ? "—" : minV.toFixed(3) + " V"}`,
          `Max cell voltage: ${maxV == null ? "—" : maxV.toFixed(3) + " V"}`,
          `LFP low danger: ≤ ${lowDangerV.toFixed(2)} V (warn ≤ ${lowWarnV.toFixed(2)} V)`,
          `LFP high warn: ≥ ${highWarnV.toFixed(2)} V · danger: ≥ ${highDangerV.toFixed(2)} V`,
        ].join("\n");
      }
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
    const storedKwh = (soc !== null && Number.isFinite(cap) && cap > 0)
      ? soc / 100 * cap
      : null;
    const pctText = soc === null ? "—" : `${Math.round(soc)}%`;
    const minText = `${Math.round(minSoc)}%`;
    const rootId = String(root.id || "");
    const isVerticalBar = rootId.startsWith("soc-bar-");
    const socKey = rootId.replace(/^soc-(?:bar-)?/, "");
    const isEstimated = this._offsetForKey(socKey) > 0;
    let text;
    if (isEstimated) {
      const label = this._t("socMidnightEstimate") || "Estimated SOC at midnight";
      text = `${label}: ${pctText}`;
      if (usableKwh !== null) {
        text += ` · ${usableKwh.toFixed(1)} ${this._t("usableAboveMin") || "kWh usable above"} ${minText} ${this._t("minSoc") || "min SOC"}`;
      }
    } else {
      const label = this._t("socNow") || "SOC now";
      text = `${label}: ${pctText}`;
      if (storedKwh !== null) {
        text += ` · ${storedKwh.toFixed(1)} ${this._t("kwhStored") || "kWh stored"}`;
      }
      if (usableKwh !== null) {
        text += ` · ${usableKwh.toFixed(1)} ${this._t("usableAboveMin") || "kWh usable above"} ${minText} ${this._t("minSoc") || "min SOC"}`;
      }
    }
    if (isVerticalBar) {
      const popup = root.querySelector(".soc-popup");
      const estimatedEnd = Number(this._expectedEndSoc && this._expectedEndSoc.today);
      const lines = [];
      lines.push(`${this._t("socNow") || "SOC now"}: ${pctText}`);
      lines.push(
        `${this._t("estimatedSoc") || "Estimated SOC"}: ${
          Number.isFinite(estimatedEnd) ? `${Math.round(estimatedEnd)}%` : "—"
        }`
      );
      if (storedKwh !== null) {
        lines.push(`${storedKwh.toFixed(1)} ${this._t("kwhStored") || "kWh stored"}`);
      }
      if (usableKwh !== null) {
        lines.push(
          `${usableKwh.toFixed(1)} ${this._t("usableAboveMin") || "kWh usable above"} ${minText} ${this._t("minSoc") || "min SOC"}`
        );
      }
      const popupText = lines.join("\n");
      if (popup) popup.textContent = popupText;
      const tailEl = root.querySelector(".vtail");
      if (tailEl) tailEl.style.height = soc === null ? "100%" : `${100 - soc}%`;
      const markEl = root.querySelector(".vmark");
      if (markEl) markEl.style.bottom = soc === null ? "0%" : `${soc}%`;
      root.title = popupText;
      root.setAttribute("aria-label", popupText);
      return;
    }
    const pctEl = root.querySelector(".pct");
    if (pctEl) pctEl.textContent = text;
    const tailEl = root.querySelector(".tail");
    if (tailEl) tailEl.style.width = soc === null ? "100%" : `${100 - soc}%`;
    const markEl = root.querySelector(".mark");
    if (markEl) markEl.style.left = soc === null ? "-2px" : `calc(${soc}% - 1px)`;
    const iconEl = root.querySelector(":scope > ha-icon") || root.querySelector("ha-icon");
    if (iconEl) iconEl.setAttribute(
      "icon",
      soc === null
        ? "mdi:battery-off-outline"
        : `mdi:battery${soc >= 90 ? "" : soc >= 70 ? "-90" : soc >= 50 ? "-70" : soc >= 30 ? "-50" : soc >= 10 ? "-30" : "-10"}`
    );
  }

  _renderPlanHead() {
    for (const key of this._planKeys()) {
      this._withPlan(key, () => {
    const el = this._plans[this._plan].headEl;
    if (!el) return;
    const dayStart = this._dayStart();
    const summary = this._dayCostSummary(dayStart);
    const x = summary.used;
    const y = summary.expected;
    const z = summary.cost;
    const fmt = (v) => `€${v.toFixed(2)}`;
    const dayName = this._dayFull(this._day);
    const offset = this._offsetForKey(this._plan);
    const prefix =
      offset === 0
        ? `${this._t("todayColumn")} ${dayName}`
        : offset === 1
          ? `${this._t("tomorrowColumn")} ${dayName}`
          : `${dayName} ${pad(dayStart.getDate())}-${pad(dayStart.getMonth() + 1)}`;
    if (!summary.hasPrices) {
      el.textContent = `${prefix} ${this._t('electricityCosts') || 'Electricity costs'}: ${this._t('waitingPrices') || 'Waiting for prices'}`;
      el.title = "Waiting for price data.";
      return;
    }
    const pr = this._pricing();
    const fixed = (Number(pr.networkMonthly) || 0) + (Number(pr.supplierMonthly) || 0);
    const fixedNote = fixed > 0 ? ` (excl. fixed €${fixed.toFixed(2)}/mo)` : "";
    const gasPart = summary.hasGas ? ` + ${this._tf('gasLabel', 'Gas')} ${fmt(summary.gasCost)} (${summary.gasKwh.toFixed(1)} kWh / ${summary.gasM3.toFixed(2)} m³)` : "";
    const totalCost = Number(z) + (summary.hasGas ? Number(summary.gasCost || 0) : 0);
    const baseText = `${prefix} ${this._t('electricityCosts') || 'Electricity costs'}: ${fmt(x)} + ${fmt(y)} (${this._t('expected') || 'Expected'}) = ${fmt(z)}${gasPart} → ${fmt(totalCost)}${fixedNote}`;
    el.innerHTML = escapeHtml(baseText);
    const salder = pr.salderingActive ? `active (until ${pr.switchoverDate || pr.salderingEnd})` : `ended (${pr.switchoverDate || pr.salderingEnd})`;
    const cur = pr.currentDisplay || pr;
    const ny = pr.nextDisplay || {};
    el.title =
      `Used: import cost − export revenue = ${fmt(x)}\n` +
      `Expected: forecast import cost − forecast export revenue, including battery charge/discharge and self-consumption = ${fmt(y)}\n` +
      `Total electricity: ${fmt(x)} + ${fmt(y)} = ${fmt(z)}\n` +
      (summary.hasGas ? `Gas: €${Number(summary.gasCost || 0).toFixed(2)} (${Number(summary.gasKwh || 0).toFixed(1)} kWh, ${Number(summary.gasM3 || 0).toFixed(2)} m³) → total electricity + gas €${totalCost.toFixed(2)}\n` : "") +
      `Today past: actual P1 import/export per slot × slot price. Future: house profile/PV/activity plan with battery SOC simulation between min and target SOC, valued at import/export slot prices.\n` +
      `Battery: ${Number(summary.batteryStartSoc || 0).toFixed(0)}% → ${Number(summary.batteryEndSoc || 0).toFixed(0)}%, RTE ${(Number(summary.rte || 0.95) * 100).toFixed(0)}% (1 kWh stored needs ${(1 / Number(summary.rte || 0.95)).toFixed(3)} kWh grid), charge cost €${Number(summary.batteryCostPerKwh || 0).toFixed(3)}/kWh added on top of import price for grid charging.\n` +
      `This year (${pr.currentYear || new Date().getFullYear()}): import fee €${Number(cur.importFee||0).toFixed(4)}/kWh, sell fee €${Number(cur.sellFee||0).toFixed(4)}/kWh, export adj €${Number(cur.exportFee||0).toFixed(4)}/kWh, tax €${Number(cur.tax||0).toFixed(4)}/kWh, fixed €${(Number(cur.networkMonthly||0)+Number(cur.supplierMonthly||0)).toFixed(2)}/mo.\n` +
      (pr.nextAvailable ? `Next year (from ${pr.nextDisplayDate}): import fee €${Number(ny.importFee||0).toFixed(4)}/kWh, sell fee €${Number(ny.sellFee||0).toFixed(4)}/kWh, export adj €${Number(ny.exportFee||0).toFixed(4)}/kWh, tax €${Number(ny.tax||0).toFixed(4)}/kWh, fixed €${(Number(ny.networkMonthly||0)+Number(ny.supplierMonthly||0)).toFixed(2)}/mo.\n` : "") +
      ((pr.salderingActive || Math.abs(Number(pr.postAdjRaw || 0)) > 1e-9)
        ? `Post-saldering export adj €${pr.postAdj.toFixed(4)}/kWh, saldering ${salder}.`
        : "") +

      (pr.netExporter ? `\nNet exporter 2026 rule active: no energy tax+BTW refund on export surplus (tax ${Number(pr.taxThisYear||0).toFixed(4)} × ${(1+Number(pr.vatPercent||21)/100).toFixed(2)}).` : "");
      });
    }
  }

  _renderHint() {
    const offset = this._offsetForKey(this._plan);
    const label = `${this._dayFull(this._day)}${
      offset === 0 ? this._t("todaySuffix") : ""
    }`;
    this._hintEl.className = "hint";
    if (offset > 1) {
      const note = this._t("forecastOnly") || "Planning view based on forecast prices — not written to the inverter";
      const hint = this._planningHintSummary(offset);
      this._hintEl.textContent = `${label} \u00b7 ${note}${hint ? ` \u00b7 ${hint}` : ""}`;
      return;
    }
    const optimum =
      offset === 1
        ? (this._optimized && this._optimized.tomorrow) || null
        : this._optimized;
    const eco =
      optimum && !(optimum.windows || []).length
        ? " \u00b7 24 hour self consumption mode"
        : "";
    const nextHint = offset === 1 ? this._nextForecastChargeHint() : "";
    this._hintEl.textContent = `${label} \u00b7 ${this._t("hint")}${eco}${nextHint ? ` \u00b7 ${nextHint}` : ""}`;
  }

  _renderDayCost() {
    const el = this._daycostEl;
    if (!el) return;
    const dayStart = this._dayStart();
    const summary = this._dayCostSummary(dayStart);
    if (!summary.hasPrices) { el.textContent = ""; return; }
    const label = this._offsetForKey(this._plan) > 0 ? (this._t("predictedCost") || "Predicted cost") : (this._t("estimatedCost") || "Estimated cost");
    if (summary.hasGas) {
      const gasLabel = this._tf("gasLabel", "Gas");
      const totalKwh = Number(summary.electricityKwh || 0) + Number(summary.gasKwh || 0);
      const hwLabel = this._tf("hotWaterLabel", "Warm water");
      const heatLabel = this._tf("heatingLabel", "Verwarming");
      const split = `: ${hwLabel} ${summary.gasHotwaterM3.toFixed(2)} m³ (${summary.gasHotwaterKwh.toFixed(1)} kWh) + ${heatLabel} ${summary.gasHeatingM3.toFixed(2)} m³ (${summary.gasHeatingKwh.toFixed(1)} kWh) · ${this._tf("waterLabel", "Water")} ${summary.gasWaterM3.toFixed(2)} m³`;
      el.textContent = `${label}: €${summary.cost.toFixed(2)} + ${gasLabel} €${summary.gasCost.toFixed(2)} = €${(summary.cost + summary.gasCost).toFixed(2)} · ${Number(summary.electricityKwh || 0).toFixed(1)} kWh + ${summary.gasKwh.toFixed(1)} kWh (${summary.gasM3.toFixed(2)} m³${split}) = ${totalKwh.toFixed(1)} kWh`;
    } else {
      el.textContent = `${label}: €${summary.cost.toFixed(2)}`;
    }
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
    if (!this._seriesVisible("soc")) return;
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
    if (this._offsetForKey(this._plan) === 0) {
      addHLine(bmsReserve, "#ff9800", "3 2", `BMS ${bmsReserve}%`);
      addHLine(danger, "#f44336", "2 2", `Safety ${danger}%`);
    }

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

    // Fixed scale over last 10 days (when available) so price changes are comparable.
    const t0 = startOfDay(this._now || new Date());
    const t2 = addDays(t0, 7);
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

    const _planState = Object.values(this._hass?.states || {}).find(
      (s) => s.entity_id?.startsWith("sensor.") && s.entity_id?.endsWith("_plan") && s.attributes?.fixed_price !== undefined
    );
    const fixedPriceRaw = Number(_planState?.attributes?.fixed_price);
    const colorThreshold = (Number.isFinite(fixedPriceRaw) ? fixedPriceRaw : 0.50); // EUR/kWh: below = blue/orange, above = orange/red
    const predictedDay = visible.some((slot) => !!slot.predicted);
    const dayPanel = this._plans[this._plan] && this._plans[this._plan].panelEl;
    if (dayPanel) dayPanel.classList.toggle("predicted-prices", predictedDay);
    plot.classList.toggle("predicted-prices", predictedDay);
    if (this._seriesVisible("price")) for (const slot of visible) {
      const minutes = slot.t.getHours() * 60 + slot.t.getMinutes();
      const bar = document.createElement("div");
      bar.className = "pbar";
      bar.style.left = `${(minutes / DAY_MINUTES) * 100}%`;
      bar.style.width = `${Math.max(0.2, (this._slot / DAY_MINUTES) * 100)}%`;
      bar.style.height = `${Math.max(1, yPct(slot.price))}%`;
      const inExportWindow = this._activeDayIndices().some((i) => {
        const seg = this._segs[i];
        if (!seg || !seg.enabled || seg.mode !== "discharge") return false;
        const startMin = minutesOf(seg.startHM);
        const stopMin = minutesOf(seg.stopHM);
        return startMin <= minutes && minutes < stopMin;
      });
      if (predictedDay || slot.predicted) {
        bar.style.background = "var(--disabled-color, #9e9e9e)";
        bar.style.opacity = "0.78";
      } else if (inExportWindow) {
        bar.style.background = "#9c27b0"; // purple: planned discharge/export slot
      } else if (slot.price < colorThreshold) {
        const t = Math.min(1, Math.max(0, (colorThreshold - slot.price) / Math.max(range, colorThreshold * 0.5, 0.01)));
        bar.style.background = `hsl(${205 + t * 25}, ${60 + t * 25}%, ${62 - t * 28}%)`; // blue/orange (cheap)
      } else {
        const t = Math.min(1, Math.max(0, (slot.price - colorThreshold) / Math.max(range, colorThreshold * 0.5, 0.01)));
        bar.style.background = `hsl(${8 - t * 8}, ${70 + t * 20}%, ${58 - t * 20}%)`; // orange/red (expensive)
      }
      bar.title = `${hm(slot.t)} \u00b7 ${slot.price.toFixed(3)}${predictedDay ? " \u00b7 " + this._t("predicted") : ""}${inExportWindow ? " \u00b7 export" : ""}`;
      plot.appendChild(bar);
    }

    // Predicted PV overlay + savings summary inside the graph.
    this._renderPvOverlay(plot, dayStart, visible);

    // Gas usage (m³ converted to kWh) as a red line on the same energy scale.
    this._renderGasOverlay(plot, dayStart, visible);

    // SOC overlay: today (actual+predicted) and tomorrow (predicted) only.
    if (this._offsetForKey(this._plan) <= 1) {
      this._renderSocOverlay(plot, dayStart, next);
    }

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
    const startMin = clamp(minutes, 0, DAY_MINUTES - this._slot);
    if (this._plan === "today" && startMin + this._slot <= this._nowMinutes()) { this._showError("Historic data cannot be modified"); return; }
    this._openAddSchemeModal(this._plan, startMin, event);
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
    const slotIdx = Math.floor(m / 15);
    const dayStart = this._dayStart ? this._dayStart() : null;
    const nextDay = dayStart ? addDays(dayStart, 1) : null;
    const dayProfile = this._profileForDay(dayStart || (this._now || new Date()));
    const loadArr = dayProfile.load;
    const impArr = dayProfile.import;
    const expArr = dayProfile.export;
    const now = this._now || new Date();
    const daySlots = (this._priceSlots || []).filter((s) => dayStart && s.t >= dayStart && s.t < nextDay);
    const isToday = dayStart && dayStart.toDateString() === startOfDay(now).toDateString();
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
      const pvKwh = !past && dayStart ? this._pvKwhAtIndex(dayStart, idx) : 0;
      const base = past ? (imp - exp) : (imp - exp - pvKwh);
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
      const houseKwh = Math.max(0, Number(loadArr[idx] || 0)) * 0.25 - pvKwh;
      if (mode === "discharge") return houseKwh - dischargeKw * pct * 0.25;
      if (["charge", "extra_charge", "protective_charge"].includes(mode)) return houseKwh + chargeKw * pct * 0.25;
      return houseKwh;
    };
    const historic = best.t < now;
    const energyKwh = slotNetKwh(slotIdx, historic, m);
    const slotPrice = energyKwh < 0 ? Number(best.exportPrice ?? best.price) : Number(best.price);
    const slotCost = slotPrice * energyKwh;
    const pvInfo = this._pvSlotInfo(best, dayStart);
    const gasInfo = this._gasSlotInfo(best, dayStart);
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

    tip.textContent =
      `${pad(best.t.getHours())}:${pad(best.t.getMinutes())}\n` +
      `${this._t("price")}  ${slotPrice.toFixed(3)}${unit} × ${energyKwh.toFixed(2)} kWh = €${slotCost.toFixed(3)}` +
      `\n${energyLabel}  ${energyKwh.toFixed(2)} kWh` +
      (pvInfo.pvKwh > 0
        ? `\n${this._t("pvForecast")}  ${pvInfo.pvKwh.toFixed(2)} kWh` +
          `\n${this._t("pvSavings")}  €${pvInfo.savings.toFixed(3)} ` +
          `(${this._t("pvSelfUse")} ${pvInfo.selfKwh.toFixed(2)} kWh, ` +
          `${this._t("pvStored")} ${pvInfo.storedKwh.toFixed(2)} kWh, ` +
          `${this._t("pvExport")} ${pvInfo.exportKwh.toFixed(2)} kWh)`
        : "") +
      (gasInfo.hasGas
        ? `\n${this._tf("gasLabel", "Gas")}  ${gasInfo.slotKwh.toFixed(2)} kWh (${gasInfo.slotM3.toFixed(3)} m³${gasInfo.estimated ? " " + (this._tf("estimatedShort", "est.")) : ""}) · ${gasInfo.kwh.toFixed(1)} kWh (${gasInfo.m3.toFixed(2)} m³) ${this._tf("perDay", "/day")}` +
          `\n${this._tf("hotWaterLabel", "Warm water")} ${gasInfo.hotwaterM3.toFixed(2)} m³ (${gasInfo.hotwaterKwh.toFixed(1)} kWh) + ${this._tf("heatingLabel", "Verwarming")} ${gasInfo.heatingM3.toFixed(2)} m³ (${gasInfo.heatingKwh.toFixed(1)} kWh)`
        : "") +
      `\n${this._t("expectedCosts") || "Expected costs"}  €${cum.toFixed(2)}` +
      (soc != null ? `\nSOC  ${Math.round(soc)}%` : "") +
      (mode ? `\n${mode}` : "");
    const isChargeDischarge = modeLower.includes("discharge") || modeLower.includes("charge");
    if (isChargeDischarge && tip.textContent !== this._lastHoverLog) {
      this._lastHoverLog = tip.textContent;
      console.log("[goodwe-tou hover]", tip.textContent);
    }

    const cx = rect.left - box.left + xRatio * rect.width;
    const cy = rect.top - box.top + (1 - yRatio) * rect.height;
    tip.style.left = `${clamp(cx, 84, Math.max(84, box.width - 84))}px`;
    tip.style.top = `${cy}px`;
    tip.classList.toggle("below", cy < 60);
    tip.classList.add("show");
  }

  _modeText(mode) {
    if (mode === "protective_charge") return this._t("protectiveCharge") || "Protective charge";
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
    const selected = this._selectedKey();
    const forcedRanges = (this._segs || [])
      .filter((seg) => seg && seg.enabled && seg.forced && seg.days.has(selected))
      .map((seg) => [minutesOf(seg.startHM), minutesOf(seg.stopHM)]);
    const slots = [];
    for (let i = 0; i < 96; i++) {
      const mode = this._slotModeFor(dayStart, i);
      const minute = i * 15;
      const forced = forcedRanges.some(([a, b]) => minute >= a && minute < b);
      const el = document.createElement("div");
      el.className = `slot ${mode}${forced ? " forced" : ""}`;
      el.dataset.idx = String(i);
      const t = new Date(dayStart.getTime() + i * 15 * 60000);
      el.title = `${hm(t)} ${forced ? "BMS balancing (fixed)" : mode}`;
      host.appendChild(el);
      slots.push(el);
    }
    if (!host._wired) {
      host._wired = true;
      const planKey = this._plan;
      host.addEventListener("pointerdown", (e) => {
        // Drag window bar handles (or a fixed forced block) if clicked.
        const handle = e.target.closest('.handle');
        const bar = e.target.closest('.bar');
        const segs = (this._plans[planKey] && this._plans[planKey].segs) || this._segs;
        const hitSeg = bar ? segs[Number(bar.dataset.index)] : null;
        if (bar && (handle || (hitSeg && hitSeg.forced))) {
          this._startDragShared(e, planKey);
          return;
        }
        this._withPlan(planKey, () => {
          const slot = e.target.closest(".slot");
          if (!slot) return;
          e.preventDefault();
          const idx = Number(slot.dataset.idx);
          if (planKey === "today" && idx * 15 + 15 <= this._nowMinutes()) { this._showError("Historic data cannot be modified"); return; }
          this._openAddSchemeModal(planKey, idx * 15, e);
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

  _windowReasonText(index) {
    const planState = this._state(this._entity("sensor", "plan"));
    const attrs = (planState && planState.attributes) || {};
    let reasons = [];
    if (this._plan === "tomorrow") {
      reasons =
        (this._reasonsTomorrow && this._reasonsTomorrow.length
          ? this._reasonsTomorrow
          : ((attrs.tomorrow && attrs.tomorrow.reasons) || []));
    } else if (this._plan === "today") {
      reasons =
        (this._reasonsToday && this._reasonsToday.length
          ? this._reasonsToday
          : (attrs.reasons || []));
    } else {
      reasons = this._reasons || attrs.reasons || [];
    }
    const n = index + 1;
    const reason =
      reasons.find((r) => Number(r.window) === n && ["pause", "standby"].includes(String(r.mode))) ||
      reasons.find((r) => Number(r.window) === n);
    return reason && reason.text ? String(reason.text) : "";
  }

  _renderRow(i) {
    const r = this._rows[i];
    const seg = this._segs[i];
    const focused = this.shadowRoot.activeElement;
    const applies = seg.days.has(this._selectedKey());
    const expired = this._isExpired(seg) && !seg.forced;

    r.row.style.display = seg.enabled ? "" : "none";
    r.row.classList.toggle("off", !seg.enabled);
    r.row.classList.toggle("dim", seg.enabled && !applies);
    r.row.classList.toggle("expired", expired);

    const pastLocked = this._plan === "today" && expired; // past windows locked, except currently running (not expired)
    const editable = (seg.enabled || seg.dynamic) && !pastLocked;
    r.modeBtn.textContent = seg.dynamic
      ? this._t("dynamicBadge")
      : this._modeText(seg.mode);
    const forced = !!seg.forced;
    r.modeBtn.className = `mode ${seg.mode}`;
    r.modeBtn.disabled = !editable || seg.dynamic || forced;
    const pctLabel = (seg.mode === "general" || seg.mode === "eco") ? "" : ` ${seg.pct || 100}%`;
    r.modeBtn.title = forced
      ? (this._t("forcedBlockTitle") || "Fixed BMS balancing block — drag to shift, duration fixed")
      : (pastLocked ? (this._t("pastLocked") || "Past window is locked") : (seg.dynamic ? this._t("dynamicTitle") : `${this._modeText(seg.mode)}${pctLabel} (${this._t("clickToChange") || "click to change"})`));

    if (focused !== r.pctInput) {
      r.pctInput.value = String(seg.mode === "general" ? 0 : seg.pct);
    }
    if (focused !== r.startInput) r.startInput.value = fmtHM(seg.startHM);
    if (focused !== r.stopInput) r.stopInput.value = fmtHM(seg.stopHM);
    r.pctInput.disabled = !editable || seg.dynamic || seg.mode === "general" || forced;
    r.startInput.disabled = !editable || forced;
    r.stopInput.disabled = !editable || forced;

    r.tag.className = "wtag";
    if (forced) {
      r.tag.textContent = "BMS · fixed";
      r.tag.classList.add("forced");
      r.tag.title = this._t("forcedBlockTitle") || "Fixed BMS balancing block — drag to shift, duration fixed";
    } else if (seg.dynamic) {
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
    r.toggleBtn.disabled = !!pastLocked || forced;
    r.toggleBtn.style.display = seg.dynamic || forced ? "none" : "";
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
      const chargeMode = ["charge", "extra_charge", "protective_charge"].includes(seg.mode);
      const balancingForced = !!attrs.cell_balance_active && chargeMode && pct >= 50;
      const dayStart = this._dayStart ? this._dayStart() : null;
      const nextDay = dayStart ? addDays(dayStart, 1) : null;
      const dayProfile = this._profileForDay(dayStart || (this._now || new Date()));
      const loadArr = dayProfile.load;
      const impArr = dayProfile.import;
      const expArr = dayProfile.export;
      const slots = (this._priceSlots || []).filter((s) => dayStart && s.t >= dayStart && s.t < nextDay);
      let remainingChargeKwh = null;
      if (balancingForced) {
        const cap = Math.max(1, Number(attrs.capacity_kwh) || 30);
        const targetSoc = Number.isFinite(Number(attrs.target_soc)) ? Number(attrs.target_soc) : 100;
        let startSoc = NaN;
        const dayOffset = this._offsetForKey(this._plan);
        if (dayOffset === 0) {
          const socSt = this._state(this._socEntityId());
          startSoc = Number(socSt && socSt.state);
        } else if (dayOffset === 1) {
          const exp = Number(this._expectedDayStart && this._expectedDayStart[1]);
          if (Number.isFinite(exp)) startSoc = exp;
        }
        if (!Number.isFinite(startSoc)) {
          const socSt = this._state(this._socEntityId());
          startSoc = Number(socSt && socSt.state);
        }
        if (Number.isFinite(startSoc)) {
          const rteState = this._state("number.goodwe_time_of_use_rte");
          const rteValue = Number(rteState && rteState.state);
          const rte = clamp((Number.isFinite(rteValue) ? rteValue : 95) / 100, 0.1, 1);
          const roomKwh = Math.max(0, (targetSoc - startSoc) / 100 * cap);
          remainingChargeKwh = roomKwh / rte;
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
          const houseKwh = Math.max(0, Number(loadArr[idx] || 0)) * 0.25;
          const isPast = isToday && s.t < now;
          let net = 0;
          if (isPast) {
            // past: use profile net scaled? keep simple - use profile net (actual P1 total is handled elsewhere)
            const imp = Math.max(0, Number((impArr[idx] || 0))) * 0.25;
            const exp = Math.max(0, Number((expArr[idx] || 0))) * 0.25;
            net = imp - exp;
          } else {
            const p = (seg.mode === "general" ? 0 : (Number(seg.pct) || 100) / 100);
            const netHouse = houseKwh - (dayStart ? this._pvKwhAtIndex(dayStart, idx) : 0);
            if (seg.mode === "discharge") net = netHouse - dischargeKw * p * 0.25;
            else if (chargeMode) {
              let batteryChargeKwh = chargeKw * p * 0.25;
              if (remainingChargeKwh !== null) {
                batteryChargeKwh = Math.min(batteryChargeKwh, Math.max(0, remainingChargeKwh));
                remainingChargeKwh -= batteryChargeKwh;
              }
              net = netHouse + batteryChargeKwh;
            } else net = netHouse;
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
          } else if (chargeMode) {
            const gridKwh = Math.max(0, totalKwh);
            text = `${gridKwh.toFixed(1)} kWh €${totalCost.toFixed(2)}${balancingForced ? " · Balancing needed, forced charging" : ""}`;
            r.costEl.classList.add("cost");
            r.costEl.title = `Grid ~${gridKwh.toFixed(1)} kWh, cost ~€${totalCost.toFixed(2)} (charge ${chargeKw}kW ${pct}% + house, per-slot prices${balancingForced ? "; battery capacity-capped for BMS balancing" : ""})`;
          }
        }
      }
      if (seg.enabled && seg.mode === "pause") {
        const reason =
          this._windowReasonText(i) ||
          this._t("pauseReasonFallback") ||
          "1% charge to hold the battery for the peak time; the grid supplies the house load.";
        text = reason;
        r.costEl.classList.add("reason");
        r.costEl.title = reason;
      }
      r.costEl.textContent = text;
    }

    this._paintTrack(i);
  }

  _paintTrack(i) {
    const r = this._rows[i];
    const seg = this._segs[i];
    const applies = seg.days.has(this._selectedKey());
    const expired = this._isExpired(seg) && !seg.forced;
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
    bar.className = `bar ${seg.mode}${expired ? " expired" : ""}${seg.forced ? " forced" : ""}`;
    bar.dataset.index = String(i);
    bar.style.left = `${(from / DAY_MINUTES) * 100}%`;
    bar.style.width = `${Math.max(0.5, ((to - from) / DAY_MINUTES) * 100)}%`;
    const reds = ["#ef5350","#e53935","#c62828","#b71c1c","#ff7043","#d32f2f","#ff5252","#ad1457"];
    const greens = ["#66bb6a","#43a047","#2e7d32","#1b5e20","#81c784","#388e3c","#00c853","#558b2f"];
    const blues = ["#42a5f5","#1e88e5","#1565c0","#0d47a1","#64b5f6","#1976d2","#0288d1","#0277bd"];
    const greys = ["#9e9e9e","#757575","#616161","#424242","#bdbdbd","#8d8d8d","#a0a0a0","#707070"];
    let bg = null;
    if (seg.forced) bg = "#34d5eb";
    else if (seg.mode === "charge" || seg.mode === "extra_charge" || seg.mode === "protective_charge") bg = reds[i % reds.length];
    else if (seg.mode === "discharge") bg = greens[i % greens.length];
    else if (seg.mode === "pause") bg = blues[i % greens.length];
    else if (seg.mode === "general") bg = greys[i % greens.length];
    if (bg) bar.style.background = bg;
    else bar.style.background = "";
    bar.querySelector(".blabel").textContent = `#${nLabel} ${fmtHM(seg.startHM)}\u2013${fmtHM(seg.stopHM)}${seg.forced ? " · BMS" : ""}`;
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
      const loadArr = this._profileForDay(dayStart).load;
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
        return `<li><span class="pill ${seg.mode==="discharge"?"discharge":seg.mode==="eco"?"pause":"charge"}">${fmtMin(seg.start)}-${fmtMin(seg.stop)}</span><span class="why">${escapeHtml(modeLabel)} ${pctLabel} · house ${houseKwh.toFixed(1)}kWh · solar ${solarKwh.toFixed(1)}kWh · import ${importKwh.toFixed(1)}kWh · export ${exportKwh.toFixed(1)}kWh · cost €${cost.toFixed(2)} · solar/export rev €${exportRev.toFixed(2)} · net €${netCost.toFixed(2)}</span></li>`;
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
      const mode = reason.mode === "discharge" ? "discharge" : reason.mode === "charge" ? "charge" : "pause";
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
      <h4 style="margin-top:8px;opacity:.7;text-decoration:line-through">${escapeHtml(this._t("yesterday"))} - ${cap(dayName(yesterdayD))} (${escapeHtml(y.date || "")})</h4>
      <div style="text-decoration:line-through;opacity:.7">
        ${yNotes}
        ${yItems ? `<ul>${yItems}</ul>` : ""}
      </div>` : "";
    const todayBlock = (todayItems || todayNotes) ? `
      <div style="height:6px"></div>
      <h4 style="margin-top:8px">${escapeHtml(this._t("today"))} - ${cap(dayName(todayD))}</h4>
      ${todayNotes}
      ${todayItems ? `<ul>${todayItems}</ul>` : ""}` : "";
    const tomorrowBlock = (tomorrowItems || tomorrowNotes) ? `
      <div style="height:6px"></div>
      <h4 style="margin-top:8px">${escapeHtml(this._t("tomorrow"))} - ${cap(dayName(tomorrowD))}</h4>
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
    this._currentSchedEl.textContent = this._formatWindowListFull(current);
    this._optSchedEl.textContent = this._formatWindowListFull(optimized);
    this._currentCostEl.textContent = this._formatCost(this._costCurrent);
    this._optCostEl.textContent = this._formatCost(this._costOptimal);
    this._reasonRowEl.classList.toggle("show", this._differs);
    this._reasonEl.value = this._reason;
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
      const calcDay = slots.length ? startOfDay(slots[0].t) : startOfDay(this._now || new Date());
      const loadArr = this._profileForDay(calcDay).load;
      const start = minutesOf(parseHM(String(w.start||"00:00").slice(0,5)));
      const stop = minutesOf(parseHM(String(w.stop||"00:00").slice(0,5)));
      const pwr = Number(w.power)||0;
      for (const s of slots) {
        const m=s.t.getHours()*60+s.t.getMinutes(); if(m<start||m>=stop) continue;
        const idx=Math.floor(m/15);
        const house=Math.max(0,Number(loadArr[idx]||0))*0.25 - this._pvKwhAtIndex(calcDay, idx);
        houseKwh+=Math.max(0, house);
        const pr=Number(s.price); const ep=Number(s.exportPrice ?? s.price);
        if (pwr < 0) { const net=house + chargeKw*(Math.abs(pwr)/100)*0.25; if(net>=0){importKwh+=net;cost+=net*pr;} else {exportKwh+=-net;rev+=(-net)*ep;} }
        else if (pwr > 0) { const net=house - dischargeKw*(pwr/100)*0.25; if(net>=0){importKwh+=net;cost+=net*pr;} else {exportKwh+=-net;rev+=(-net)*ep;} }
        else { if(house>=0){importKwh+=house;cost+=house*pr;} else {exportKwh+=-house;rev+=(-house)*ep;} }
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
      const mode = p < 0 ? "laden" : "ontladen";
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
      const isManual = !["auto", "aggressive"].includes(manualMode);
      const mode = String(attrs.current_mode || attrs.mode || (ecoOn ? "eco" : "idle")).toLowerCase();
      let bg = "#43a047"; let fg = "#fff"; let label = "ECO";
      if (isManual) {
        if (mode === "charge" || mode === "laden") { bg = "#e53935"; fg = "#fff"; }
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
    if (mbtn) {
      mbtn.classList.remove("auto", "aggressive", "permanent", "until_tomorrow");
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
      } else if (mode === "aggressive") {
        mbtn.textContent = "$$";
        mbtn.title = this._t("manualModeAggressive") || "Aggressive $$ mode";
        mbtn.style.background = "#2e7d32";
        mbtn.style.color = "#fff";
      } else {
        mbtn.textContent = "A";
        mbtn.title = (this._t("manualModeAuto") || "Automatic") + " / " + (this._t("autoRecalcTitle") || "auto recalc every 15 min");
        mbtn.style.background = "#43a047";
        mbtn.style.color = "#fff";
      }
    }
    const warn = this.shadowRoot && this.shadowRoot.querySelector("#replan_warn");
    if (warn) {
      const err = plan && plan.attributes && plan.attributes.auto_replan_error;
      if (err && (err.message || err.time)) {
        let when = "";
        if (err.time) {
          const d = new Date(err.time);
          if (!isNaN(d.getTime())) {
            const loc = this._lang === "en" ? "en-GB" : "nl-NL";
            when = d.toLocaleString(loc, { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
          }
        }
        const label = this._t("replanFailed") || "Automatic recalculation failed";
        const tip = `${label}${when ? " (" + when + ")" : ""}${err.message ? ": " + err.message : ""}`;
        warn.style.display = "";
        warn.title = tip;
        warn.setAttribute("aria-label", tip);
      } else {
        warn.style.display = "none";
        warn.removeAttribute("title");
        warn.removeAttribute("aria-label");
      }
    }
    const copyBtn = this.shadowRoot && this.shadowRoot.querySelector("#copy-today-tomorrow");
    if (copyBtn) copyBtn.style.display = mode !== "auto" ? "" : "none";
    const copyBackBtn = this.shadowRoot && this.shadowRoot.querySelector("#copy-tomorrow-today");
    if (copyBackBtn) copyBackBtn.style.display = mode !== "auto" ? "" : "none";
    this._renderInverterQueue();
  }

  _selectedText() {
    const root = this.shadowRoot;
    let sel = null;
    if (root && typeof root.getSelection === "function") {
      sel = root.getSelection();
    }
    if (!sel && typeof window !== "undefined" && typeof window.getSelection === "function") {
      sel = window.getSelection();
    }
    return sel && typeof sel.toString === "function" ? sel.toString() : "";
  }

  _selectionStartsInQueue(queue) {
    const root = this.shadowRoot;
    let sel = null;
    if (root && typeof root.getSelection === "function") {
      sel = root.getSelection();
    }
    if (!sel && typeof window !== "undefined" && typeof window.getSelection === "function") {
      sel = window.getSelection();
    }
    if (!sel || !sel.rangeCount || sel.isCollapsed) return false;
    const range = sel.getRangeAt(0);
    const node = range && range.commonAncestorContainer;
    const el = node && (node.nodeType === 1 ? node : node.parentNode);
    return !!(el && (el === queue || queue.contains(el)));
  }

  _handleCopy(event) {
    const root = this.shadowRoot;
    const queue = root && root.querySelector("#inverterQueue");
    if (!queue) return;
    const path = event && typeof event.composedPath === "function" ? event.composedPath() : [];
    if (!path.includes(queue) && !this._selectionStartsInQueue(queue)) return;
    const text = this._selectedText().replace(/\r\n?/g, "\n").replace(/^\n+|\n+$/g, "");
    if (!text) return;
    event.preventDefault();
    if (event.clipboardData) event.clipboardData.setData("text/plain", text);
  }

  _renderInverterQueue() {
    const el = this.shadowRoot && this.shadowRoot.querySelector("#inverterQueue");
    if (!el) return;
    const plan = this._state(this._entity("sensor", "plan"));
    const rolling = (plan && plan.attributes && plan.attributes.rolling_windows) || [];
    const rows = rolling.slice(0, 3).map((w, i) => {
      const p = Number(w.power) || 0;
      const mode = p < 0 ? "charge" : p > 0 ? "discharge" : "off";
      const label = mode === "charge" ? this._t("chargeAction") : mode === "discharge" ? this._t("dischargeAction") : this._t("off");
      const t = `${fmtHM(parseHM(w.start))}–${fmtHM(parseHM(w.stop))}`;
      return `${i + 1}. ${t} ${label}${p ? ` ${Math.abs(p)}%` : ""} (${w.days || "all"})`;
    });
    const lines = [this._t("inverterQueueTitle"), ...(rows.length ? rows : [this._t("inverterQueueEmpty")])];
    el.textContent = lines.join("\n");
  }

  // -- editing -----------------------------------------------------------

  _forcedEditBlocked() {
    const plan = this._state(this._entity("sensor", "plan"));
    const attrs = (plan && plan.attributes) || {};
    if (!attrs.cell_balance_active) return false;
    const mode = String(attrs.planner_manual_mode || "auto");
    return !["permanent", "until_tomorrow", "keep_today", "keep_tomorrow"].includes(mode);
  }

  _blockEditIfForced() {
    if (this._forcedEditBlocked()) {
      this._showError(this._t("switchToManual") || "Switch to manual mode (M/M1) to change");
      return true;
    }
    return false;
  }

  _toggleActive(index) {
    const seg = this._segs[index];
    if (!seg || seg.forced) return;
    if (this._blockEditIfForced()) return;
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
    if (!seg || seg.forced || (!seg.enabled && seg.mode !== "general")) return;
    if (this._blockEditIfForced()) return;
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
    if (!seg || !row || seg.forced) return;
    if (this._blockEditIfForced()) return;
    seg.pct = clamp(Math.round(Number(row.pctInput.value)) || 0, 1, 100);
    this._dirty = true;
    this._renderRow(index);
    this._onEdit();
  }

  _setStart(index) {
    const seg = this._segs[index];
    const row = this._rows[index];
    if (!seg || !row || seg.forced) return;
    if (this._blockEditIfForced()) return;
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
    if (!seg || !row || seg.forced) return;
    if (this._blockEditIfForced()) return;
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

  _moveBlockBounds(index, origStartHM, origStopHM) {
    const key = this._selectedKey();
    const start = minutesOf(origStartHM);
    const stop = minutesOf(origStopHM);
    const dur = stop - start;
    let lo = 0;
    let hi = DAY_MINUTES - dur;
    for (let j = 0; j < MAX_WINDOWS; j++) {
      if (j === index) continue;
      const other = this._segs[j];
      if (!other.enabled || !other.days.has(key)) continue;
      const otherStart = minutesOf(other.startHM);
      const otherStop = minutesOf(other.stopHM);
      if (otherStop <= start) lo = Math.max(lo, otherStop);
      if (otherStart >= stop) hi = Math.min(hi, otherStart - dur);
    }
    return { lo, hi: Math.max(lo, hi) };
  }

  _startDragShared(event, planKey) {
    this._withPlan(planKey, () => {
      const handle = event.target.closest('.handle');
      const bar = event.target.closest('.bar');
      if (!bar) return;
      const index = Number(bar.dataset.index);
      if (!Number.isFinite(index)) return;
      const seg = this._segs[index];
      if (!seg || !seg.enabled || !seg.days.has(this._selectedKey())) return;
      if (this._blockEditIfForced()) return;
      if (!seg.forced && !handle) return;
      event.preventDefault();
      const forced = !!seg.forced;
      this._drag = {
        index,
        which: forced ? "move" : (handle.classList.contains('left') ? 'left' : 'right'),
        plan: planKey,
        bar,
        startHM: { ...seg.startHM },
        stopHM: { ...seg.stopHM },
        startRaw: null,
      };
      bar.classList.add('dragging');
      window.addEventListener('pointermove', this._onPointerMove);
      window.addEventListener('pointerup', this._onPointerUp);
      window.addEventListener('pointercancel', this._onPointerUp);
    });
  }

  _startDrag(event, index) {
    const handle = event.target.closest(".handle");
    const seg = this._segs[index];
    if (!seg || !seg.enabled || !seg.days.has(this._selectedKey())) return;
    if (this._blockEditIfForced()) return;
    if (!seg.forced && !handle) return;
    event.preventDefault();
    const forced = !!seg.forced;
    this._drag = {
      index,
      which: forced ? "move" : (handle.classList.contains("left") ? "left" : "right"),
      plan: this._plan,
      startHM: { ...seg.startHM },
      stopHM: { ...seg.stopHM },
      startRaw: null,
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
      if (which === "move") {
        if (this._drag.startRaw === null) this._drag.startRaw = raw;
        const start0 = minutesOf(this._drag.startHM);
        const stop0 = minutesOf(this._drag.stopHM);
        const dur = stop0 - start0;
        const bounds = this._moveBlockBounds(index, this._drag.startHM, this._drag.stopHM);
        const newStart = clamp(start0 + (raw - this._drag.startRaw), bounds.lo, bounds.hi);
        seg.startHM = timeOf(newStart);
        seg.stopHM = timeOf(newStart + dur);
      } else {
        const bounds = this._dragBounds(index);
        const start = minutesOf(seg.startHM);
        const stop = minutesOf(seg.stopHM);
        if (which === "left") {
          seg.startHM = timeOf(clamp(raw, bounds.lo, stop - this._slot));
        } else {
          seg.stopHM = timeOf(clamp(raw, start + this._slot, bounds.hi));
        }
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
          ...(seg.forced ? { forced: true } : {}),
        });
      } else {
        windows.push({ start: "00:00:00", stop: "00:00:00", power: 0, days: "none" });
      }
    }
    return windows;
  }

  async _read() {
    this._dirty = false;
    this._setApplyStatus(this._t("reading"));
    try {
      await this._callService("button", "press", {
        entity_id: this._entity("button", "read_from_inverter"),
      });
      // Give the state updates from the inverter read a moment to arrive.
      await new Promise((resolve) => setTimeout(resolve, 250));
      this._applyInverterRows();
      this._markCalculated();
      this._renderApplyButtons();
      this._setApplyStatus(this._t("readOk"));
      setTimeout(() => this._setApplyStatus(""), 3000);
    } catch (err) {
      this._setApplyStatus("");
      this._showError(err);
    }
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
      if (today || tomorrow) {
        this._calcDirty = true;
        this._renderApplyButtons();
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
    this._calcDirty = true;
    this._renderCalcButtons();
    this._renderCompare();
  }

  _ensureManualForTomorrowEdit() {
    const plan = this._state(this._entity("sensor", "plan"));
    const planAvail2 = plan && plan.state && !["unknown","unavailable"].includes(plan.state);
    const mode = (plan && plan.attributes && plan.attributes.planner_manual_mode) || (planAvail2 ? "auto" : "unknown");
    if (mode === "permanent") return;
    this._callService("goodwe_tou", "set_planner_manual_mode", { mode: "permanent" }).catch((err) => this._showError(err));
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
    if (["auto", "aggressive"].includes(manualMode)) return;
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

  _showBlueToast(text, ms = 0) {
    const el = this._calcToastEl || this.shadowRoot?.querySelector("#calc_toast");
    if (!el) return;
    el.textContent = text;
    el.style.display = "block";
    clearTimeout(this._calcToastTimer);
    if (ms > 0) {
      this._calcToastTimer = setTimeout(() => {
        el.style.display = "none";
        this._toastMode = "";
      }, ms);
    }
  }

  _showCalculatingToast(ms = 2000) {
    this._toastMode = "calc";
    this._showBlueToast(this._t("calculating") || "Calculating...", ms);
  }

  _syncInitializingToast() {
    if (!this._built) return;
    const plan = this._state(this._entity("sensor", "plan"));
    const attrs = (plan && plan.attributes) || {};
    const missing = !plan || ["unknown", "unavailable"].includes(String(plan.state));
    const initializing = attrs.initializing === true || missing;
    if (initializing) {
      if (this._toastMode === "calc") return;
      this._toastMode = "init";
      this._showBlueToast(this._t("initializing") || "Initializing...", 0);
    } else if (this._toastMode === "init") {
      this._toastMode = "";
      clearTimeout(this._calcToastTimer);
      const el = this._calcToastEl || this.shadowRoot?.querySelector("#calc_toast");
      if (el) el.style.display = "none";
    }
  }

  _calc() {
    this._showCalculatingToast(2000);
    const data = {
      export_min_spread: this._spreadCt / 100,
      battery_cost: this._batteryCostCt / 100,
      rte: this._rtePct / 100,
      ...this._testParams(),
    };
    this._callServiceWithResponse("goodwe_tou", "calculate_cheapest_hours", data)
      .then((response) => {
        if (
          response &&
          response.profile &&
          typeof response.profile === "object"
        ) {
          this._profilePayload = response.profile;
        }
        const windows = (response && response.windows) || [];
        const tomorrow = (response && response.tomorrow) || {};
        const tomorrowWindows = tomorrow.windows || [];
        this._reasonsToday = (response && response.reasons) || [];
        this._notesToday = (response && response.notes) || [];
        this._reasonsTomorrow = (tomorrow && tomorrow.reasons) || [];
        this._notesTomorrow = (tomorrow && tomorrow.notes) || [];
        this._reasons = this._plan === 'tomorrow' ? this._reasonsTomorrow : this._reasonsToday;
        this._notes = this._plan === 'tomorrow' ? this._notesTomorrow : this._notesToday;
        this._summary = (response && response.summary) || "";
        this._summaryTomorrow = tomorrow.summary || "";
        this._savePlanSnapshot();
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
        this._renderCostChips();
        this._renderCompare();
        this._renderTestButtons();
        this._markCalculated();
        this._renderApplyButtons();
        this._planningHintAt = 0;
        void this._loadExpectedSoc();
        void this._loadPlanningHints(true);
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
    this._segs = (this._plans[previous] && this._plans[previous].segs) || this._segs;
    if (typeof this._renderForecastDays === "function") this._renderForecastDays();
  }

  _panelVisibleByCount(key) {
    const keys = this._planKeys();
    const idx = keys.indexOf(key);
    const limit = Math.max(1, Math.min(keys.length, Number(this._visiblePanelCount) || keys.length));
    return idx >= 0 && idx < limit;
  }

  _applyPanelVisibility() {
    if (!this._built) return;
    const baseDay = startOfDay(this._now || new Date());
    for (let index = 0; index < this._planKeys().length; index += 1) {
      const key = this._planKeys()[index];
      const plan = this._plans[key];
      if (!plan || !plan.panelEl) continue;
      let show = this._panelVisibleByCount(key);
      if (show && index > 1) {
        const offset = this._offsetForKey(key);
        const dayStart = addDays(baseDay, offset);
        const next = addDays(dayStart, 1);
        show = (this._priceSlots || []).some(
          (slot) => slot.t >= dayStart && slot.t < next
        );
      }
      plan.panelEl.style.display = show ? "" : "none";
    }
  }

  _renderForecastDays() {
    if (!this._built) return;
    const baseDay = startOfDay(this._now || new Date());
    this._applyPanelVisibility();
    const previous = {
      plan: this._plan,
      day: this._day,
      dayOffset: this._dayOffset,
      segs: this._segs,
    };
    for (const offset of [2, 3, 4, 5, 6]) {
      const key = this._keyForOffset(offset);
      const plan = this._plans[key];
      if (!plan || !plan.panelEl) continue;
      const dayStart = addDays(baseDay, offset);
      const next = addDays(dayStart, 1);
      const hasPrices = (this._priceSlots || []).some(
        (slot) => slot.t >= dayStart && slot.t < next
      );
      if (!hasPrices) continue;
      this._plan = key;
      this._day = (this._todayIdx + offset) % 7;
      this._dayOffset = offset;
      this._segs = plan.segs || [];
      try {
        this._renderAxis();
        this._renderPrices();
        this._renderHint();
        this._renderDayCost();
      } finally {
        this._plan = previous.plan;
        this._day = previous.day;
        this._dayOffset = previous.dayOffset;
        this._segs = previous.segs;
      }
    }
  }

  _applyPlan(windows) {
    const dynamicIndex = this._segs.findIndex((seg) => seg.dynamic);
    this._segs.forEach((seg, index) => {
      if (index === dynamicIndex) return;
      seg.enabled = false;
      seg.forced = false;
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
      seg.forced = !!window.forced;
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
    // Calculating/previewing a plan must not stage tomorrow or switch the
    // planner into manual mode; only an explicit user edit does that.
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
    if (this._applying) return;
    if (this._blockEditIfForced()) return;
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
    this._applying = true;
    this._renderApplyButtons();
    this._setApplyStatus(this._t("applying") || "Schrijven naar omvormer...", true);
    (tomorrowWindows.length ? this._callService("goodwe_tou", "stage_tomorrow", { windows: tomorrowWindows, reason: logged }) : Promise.resolve())
      .then(() => this._callService("goodwe_tou", "set_windows", data))
      .then(async () => {
        // The write is confirmed here: the info highlight must drop back to
        // normal immediately, while the remaining read-back still runs.
        this._setApplyStatus(this._t("reading") || "Lezen van omvormer...", false);
        await this._callService("button", "press", {entity_id: this._entity("button", "read_from_inverter")});
        this._currentWindows = windows;
        this._dirty = false;
        this._applying = false;
        this._markCalculated();
        this._renderApplyButtons();
        this._applyChecks("✓ ✓ ✓");
        this._setApplyStatus("OK", false);
        this._forecastSocAt = 0;
        this._planningHintAt = 0;
        void this._loadExpectedSoc();
        void this._loadPlanningHints(true);
        setTimeout(()=>this._setApplyStatus("", false), 3000);
      })
      .catch((err) => {
        this._applying = false;
        this._renderApplyButtons();
        this._applyChecks("");
        this._setApplyStatus("", false);
        this._showError(err);
      });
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

  _openAddSchemeModal(planKey, startMin, pointerEvent = null) {
    if (this._blockEditIfForced()) return;
    if (!this._addSchemeModalEl) return;
    this._addSchemePending = { planKey, startMin };
    if (this._addSchemeTimeEl) this._addSchemeTimeEl.textContent = fmtHM(timeOf(startMin));
    if (this._addSchemeDurEl) this._addSchemeDurEl.value = "60";
    this._addSchemeModalEl.classList.add("show");
    const box = this._addSchemeModalEl.querySelector(".reason-modal-box");
    if (!box) return;
    const margin = 8;
    const vw = window.innerWidth || document.documentElement.clientWidth || 1024;
    const vh = window.innerHeight || document.documentElement.clientHeight || 768;
    const hasPointer = pointerEvent &&
      Number.isFinite(Number(pointerEvent.clientX)) &&
      Number.isFinite(Number(pointerEvent.clientY)) &&
      (pointerEvent.clientX !== 0 || pointerEvent.clientY !== 0);
    const px = hasPointer ? Number(pointerEvent.clientX) : vw / 2;
    const py = hasPointer ? Number(pointerEvent.clientY) : vh / 2;
    const width = box.offsetWidth || 340;
    const height = box.offsetHeight || 220;
    let left = hasPointer ? px + 12 : px - width / 2;
    let top = hasPointer ? py + 12 : py - height / 2;
    if (left + width > vw - margin) left = px - width - 12;
    if (top + height > vh - margin) top = py - height - 12;
    left = Math.max(margin, Math.min(left, Math.max(margin, vw - width - margin)));
    top = Math.max(margin, Math.min(top, Math.max(margin, vh - height - margin)));
    box.style.left = `${Math.round(left)}px`;
    box.style.top = `${Math.round(top)}px`;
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

  _setApplyStatus(text, forceWait = false) {
    const el = this.shadowRoot && this.shadowRoot.querySelector("#applyStatus");
    if (!el) return;
    const legacyWait = typeof text === "string" && text.toLowerCase().includes("wait");
    const wait = forceWait === true || legacyWait;
    el.textContent = legacyWait && !text.includes("(!)") ? `(!) ${text}` : text;
    el.classList.toggle("show", !!text);
    el.classList.toggle("wait", !!wait && !!text);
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

GoodweTouPlannerCard.prototype.getGridOptions = function() {
  return { columns: "full", rows: "auto", min_columns: 6, min_rows: 4 };
};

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
