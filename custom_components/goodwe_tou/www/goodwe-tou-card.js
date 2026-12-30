/*
 * goodwe-tou-card
 *
 * A read-only overview for the Goodwe Time-Of-Use optimiser integration:
 *
 *   - a calendar of the current week (ma .. zo), listing the windows that run on
 *     each day, taken from the four Time-of-Use windows on the inverter;
 *   - below it a battery state-of-charge graph: the measured SoC for the last
 *     `hours_back` hours, continuing with the *forecast* SoC until the end of
 *     tomorrow. The forecast follows the windows that are on the inverter right
 *     now, so it shows what you get if you leave the plan as it is. A vertical
 *     gridline marks every four hours, and hovering the graph shows the time
 *     and state of charge of the nearest point.
 *
 * The card is read-only; editing happens in the planner card
 * (`custom:goodwe-tou-planner-card`).
 *
 * Ships with the integration and is loaded automatically. Configure with:
 *
 *   type: custom:goodwe-tou-card
 *   title: GoodWe Time-of-Use optimalisatie (Day Ahead)  # optional; " (Version x.y.z)" is appended
 *   prefix: goodwe_time_of_use                    # optional entity-id prefix
 *   soc_entity: sensor.battery_state_of_charge    # optional, for the graph
 *   hours_back: 24                                # optional, measured hours shown
 *   language: en                                  # optional, overrides the language
 */

const CARD_VERSION = "4.3.10";
const PREFIX_DEFAULT = "goodwe_time_of_use";
const SOC_DEFAULT = "sensor.battery_state_of_charge";
const HOURS_BACK_DEFAULT = 24;
const WINDOW_COUNT = 4;
// The inverter has no pause mode; a 1% trickle charge stands in for one.
const PAUSE_MAX_PCT = 2;
const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const SVG_NS = "http://www.w3.org/2000/svg";
const CHART_HEIGHT = 190;
// A vertical gridline is drawn at every multiple of this many hours.
const GRID_HOURS = 4;

// Everything the card says, per language. The Dutch table mirrors the original
// card text exactly; the English table is the translation. A value may be a
// function when it takes an argument (a window number, a percentage).
const LANGS = {
  nl: {
    title: "GoodWe Time-of-Use optimalisatie (Day Ahead)",
    socTitle: "Batterij-SoC",
    measured: "gemeten",
    forecast: "voorspeld",
    dayLabels: ["ma", "di", "wo", "do", "vr", "za", "zo"],
    windowN: (n) => `Venster ${n}`,
    powerCharge: (pct) => `${pct}% laden`,
    powerDischarge: (pct) => `${pct}% ontladen`,
    powerPause: (pct) => `${pct}% pauze`,
    planned: "gepland voor morgen",
    today: "vandaag",
    tomorrow: "morgen",
    computing: "wordt berekend \u2026",
    loadingData: "Gegevens laden\u2026",
    computingForecast: "Voorspelling wordt berekend\u2026",
    noData: "Geen SoC-gegevens: controleer soc_entity en de recorder.",
    noForecast: "Voorspelling niet beschikbaar (service goodwe_tou.forecast_soc).",
    haUnavailable: "Home Assistant is niet beschikbaar",
    actionFailed: "Actie mislukt",
    writeBlocked: "Alleen-lezen: schrijven naar de omvormer is geblokkeerd. Klik om lezen/schrijven in te schakelen.",
    writeAllowed: "Lezen/schrijven: de omvormer mag worden beschreven. Klik om alleen-lezen in te schakelen.",
  },
  en: {
    title: "GoodWe Time-of-Use optimisation (Day Ahead)",
    socTitle: "Battery SoC",
    measured: "measured",
    forecast: "forecast",
    dayLabels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    windowN: (n) => `Window ${n}`,
    powerCharge: (pct) => `${pct}% charging`,
    powerDischarge: (pct) => `${pct}% discharging`,
    powerPause: (pct) => `${pct}% pause`,
    planned: "planned for tomorrow",
    today: "today",
    tomorrow: "tomorrow",
    computing: "computing \u2026",
    loadingData: "Loading data\u2026",
    computingForecast: "Computing forecast\u2026",
    noData: "No SoC data: check soc_entity and the recorder.",
    noForecast: "Forecast not available (service goodwe_tou.forecast_soc).",
    haUnavailable: "Home Assistant is not available",
    actionFailed: "Action failed",
    writeBlocked: "Read-only: writing to the inverter is blocked. Click to enable read/write.",
    writeAllowed: "Read/write: writing to the inverter is allowed. Click to enable read-only.",
  },
  de: {
    title: "GoodWe Time-of-Use-Optimierung (Day Ahead)",
    socTitle: "Batterie-SoC",
    measured: "gemessen",
    forecast: "Prognose",
    dayLabels: ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
    windowN: (n) => `Fenster ${n}`,
    powerCharge: (pct) => `${pct}% laden`,
    powerDischarge: (pct) => `${pct}% entladen`,
    powerPause: (pct) => `${pct}% Standby`,
    planned: "für morgen geplant",
    today: "heute",
    tomorrow: "morgen",
    computing: "Berechnung \u2026",
    loadingData: "Daten laden\u2026",
    computingForecast: "Prognose wird berechnet\u2026",
    noData: "Keine SoC-Daten: soc_entity und Recorder prüfen.",
    noForecast: "Prognose nicht verfügbar (Dienst goodwe_tou.forecast_soc).",
    haUnavailable: "Home Assistant ist nicht verfügbar",
    actionFailed: "Aktion fehlgeschlagen",
    writeBlocked: "Nur Lesen: Schreiben auf den Wechselrichter ist blockiert. Klicken, um Lesen/Schreiben zu aktivieren.",
    writeAllowed: "Lesen/Schreiben: Schreiben auf den Wechselrichter ist erlaubt. Klicken, um Nur-Lesen zu aktivieren.",
  }
};

// Map any language tag (nl, nl-NL, en-GB, ...) onto a language we ship.
const resolveLangCode = (value) => {
  const base = String(value || "").toLowerCase().replace('_', '-').split('-')[0];
  if (base === "de") return "de";
  if (base === "en") return "en";
  return "nl";
};

const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const pad = (value) => String(value).padStart(2, "0");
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
const weekdayKey = (date) => DAY_KEYS[(date.getDay() + 6) % 7];
const fmtHM = (time) => `${pad(time.h)}:${pad(time.m)}`;
const fmtClock = (date) => `${pad(date.getHours())}:${pad(date.getMinutes())}`;
const parseHM = (text) => {
  const parts = String(text || "0:0").split(":");
  return {
    h: clamp(Number(parts[0]) || 0, 0, 23),
    m: clamp(Number(parts[1]) || 0, 0, 59),
  };
};
const minutesOf = (time) => time.h * 60 + time.m;
const expandDays = (text) => {
  const set = new Set();
  const value = String(text || "").trim().toLowerCase();
  if (!value || value === "none" || value === "off") return set;
  if (value.includes("all") || value.includes("every") || value.includes("mon-sun")) {
    DAY_KEYS.forEach((key) => set.add(key));
    return set;
  }
  if (value.includes("weekday")) {
    ["mon", "tue", "wed", "thu", "fri"].forEach((key) => set.add(key));
    return set;
  }
  if (value.includes("weekend")) {
    ["sat", "sun"].forEach((key) => set.add(key));
    return set;
  }
  DAY_KEYS.forEach((key) => {
    if (value.includes(key)) set.add(key);
  });
  return set;
};
const svgEl = (tag, attrs) => {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    el.setAttribute(key, String(value));
  }
  return el;
};

const STYLES = `
  :host { display: block; }
  ha-card { padding: 16px; }
  .head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 10px; }
  .title { font-size: 1.1rem; font-weight: 600; color: var(--primary-text-color); }

  .week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
  .wday { min-width: 0; border: 1px solid var(--divider-color); border-radius: 10px; padding: 8px 6px; background: var(--card-background-color); }
  .wday.today { border-color: var(--primary-color); box-shadow: inset 0 0 0 1px var(--primary-color); }
  .wdayname { font-size: .78rem; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: var(--secondary-text-color); margin-bottom: 6px; text-align: center; }
  .wday.today .wdayname { color: var(--primary-color); }
  .witem { display: flex; flex-direction: column; gap: 1px; padding: 5px 6px; border-radius: 8px; margin-bottom: 5px; background: var(--secondary-background-color); }
  .witem:last-child { margin-bottom: 0; }
  .witem.charge { background: rgba(198, 40, 40, .14); }
  .witem.discharge { background: rgba(46, 125, 50, .16); }
  .witem.pause { background: rgba(21, 101, 192, .14); }
  .witem.planned { outline: 1px dashed var(--primary-color); }
  .wtime { font-size: .82rem; font-weight: 600; font-variant-numeric: tabular-nums; color: var(--primary-text-color); }
  .wpow { font-size: .72rem; color: var(--secondary-text-color); }
  .witem.charge .wpow { color: #c62828; }
  .witem.discharge .wpow { color: #2e7d32; }
  .witem.pause .wpow { color: #1565c0; }
  .wempty { font-size: .72rem; color: var(--secondary-text-color); text-align: center; padding: 4px 0; }

  .charthead { display: flex; align-items: baseline; justify-content: space-between; margin: 16px 0 4px; }
  .charttitle { font-size: .92rem; font-weight: 600; color: var(--primary-text-color); }
  .legend { display: flex; gap: 12px; font-size: .74rem; color: var(--secondary-text-color); }
  .legend .swatch { display: inline-block; width: 16px; height: 0; border-top-width: 3px; border-top-style: solid; vertical-align: middle; margin-right: 4px; }
  .legend .measured .swatch { border-top-color: var(--primary-color, #03a9f4); }
  .legend .forecast .swatch { border-top-color: #ff9800; border-top-style: dashed; }

  svg.chart { display: block; width: 100%; overflow: visible; cursor: crosshair; }
  .chartwrap { position: relative; }
  .tooltip {
    position: absolute;
    pointer-events: none;
    transform: translate(-50%, -130%);
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color);
    border: 1px solid var(--divider-color);
    border-radius: 6px;
    padding: 2px 6px;
    font-size: .74rem;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    box-shadow: 0 1px 4px rgba(0, 0, 0, .3);
    opacity: 0;
    transition: opacity .08s linear;
    z-index: 2;
  }
  .tooltip.show { opacity: 1; }
  .note { font-size: .74rem; color: var(--secondary-text-color); margin-top: 4px; }
  .error { color: var(--error-color, #d32f2f); font-size: .8rem; margin-top: 8px; }
`;

class GoodweTouCard extends HTMLElement {
  _rwIndicator() {
    const root = this.shadowRoot;
    if (!root) return null;
    return root.querySelector('[data-rw-indicator]');
  }
  _rwEntity() {
    const h = this._hass;
    if (!h) return 'switch.goodwe_time_of_use_block_write';
    if (h.states['switch.goodwe_time_of_use_block_write']) return 'switch.goodwe_time_of_use_block_write';
    const k = Object.keys(h.states).find((x) => x.startsWith('switch.') && x.endsWith('_block_write'));
    return k || 'switch.goodwe_time_of_use_block_write';
  }
  _renderRwIndicator() {
    const btn = this._rwIndicator();
    if (!btn || !this._hass) return;
    const ent = this._rwEntity();
    const st = this._hass.states[ent];
    const blocked = !!st && st.state === 'on';
    const wantClass = `rw-indicator ${blocked ? 'ro' : 'rw'}`;
    const wantTitle = blocked
      ? this._t("writeBlocked")
      : this._t("writeAllowed");
    const wantIcon = blocked ? 'mdi:lock' : 'mdi:lock-open-variant';
    if (btn.className !== wantClass || btn.title !== wantTitle || btn.dataset.icon !== wantIcon) {
      btn.className = wantClass;
      btn.title = wantTitle;
      btn.setAttribute('aria-label', wantTitle);
      btn.dataset.icon = wantIcon;
      btn.innerHTML = `<ha-icon icon="${wantIcon}"></ha-icon>`;
    }
    if (!btn._rwBound) {
      btn._rwBound = true;
      btn.addEventListener('click', () => {
        const e = this._rwEntity();
        this._hass.callService('switch', 'toggle', { entity_id: e });
      });
    }
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    try { this._renderRwIndicator(); } catch(e) {}
    this._config = {};
    this._built = false;
    this._history = [];
    this._forecast = [];
    this._forecastLoading = false;
    this._lastFetch = 0;
    this._fetching = false;
    this._lang = "nl";
    this._langOverride = null;
    this._hoverPos = null;
    this._geom = null;
    this._hoverPoints = [];
    this._hoverGroup = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._prefix = this._config.prefix || PREFIX_DEFAULT;
    this._langOverride = this._config.language || null;
    this._title = this._config.title || null;
    this._socEntity = this._config.soc_entity || SOC_DEFAULT;
    this._hoursBack =
      Number(this._config.hours_back) > 0
        ? Number(this._config.hours_back)
        : HOURS_BACK_DEFAULT;
    this._built = false;
    if (this._hass) this._build();
  }

  set hass(hass) {
    this._rwHass = arguments[0];
    this._hass = hass;
    const lang = this._resolveLang(hass);
    if (lang !== this._lang) {
      this._lang = lang;
      this._built = false;
    }
    if (!this._built) this._build();
    if (!this._built) return;
    this._renderRwIndicator();
    this._renderWeek();
    this._renderChart();
    this._maybeFetch();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 14;
  }

  _entity(domain, suffix) {
    return `${domain}.${this._prefix}_${suffix}`;
  }

  _state(entityId) {
    return this._hass ? this._hass.states[entityId] : undefined;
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

  _normalizeTitle(value) {
    let out = String(value || "").trim();
    out = out.replace(/\s*\((day ahead|day-ahead)\)\s*/ig, " ").replace(/\s{2,}/g, " ").trim();
    out = out.replace(/\bday[- ]ahead\b/ig, " ").replace(/\s{2,}/g, " ").replace(/\s+([:,.])/g, "$1").trim();
    return out ? out + " (day ahead)" : "Goodwe TOU (day ahead)";
  }

  _t(key, ...args) {
    const central = window.GOODWE_TOU_TEXTS && window.GOODWE_TOU_TEXTS[key === "title" ? "main_card_title" : key];
    let out;
    if (central && typeof central === "object") {
      const lang = this._lang === "nl" ? "nl" : "en";
      out = central[lang] || central.original;
    } else {
      const table = LANGS[this._lang] || LANGS.nl;
      const value = table[key];
      out = typeof value === "function" ? value(...args) : value;
    }
    if (key === "title" && typeof out === "string") out = this._normalizeTitle(out);
    return out;
  }

  // -- construction ------------------------------------------------------

  _build() {
    if (!this._hass || !this.shadowRoot) return;
    const root = this.shadowRoot;
    root.innerHTML = `
      <style>${STYLES}
  .rw-indicator { width: 28px; height: 28px; padding: 0; border-radius: 50%; border: 1px solid transparent; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; font: inherit; background: transparent; flex: 0 0 auto; }
  .rw-indicator.ro { background: rgba(220,38,38,.12); border-color: var(--error-color,#dc2626); color: var(--error-color,#dc2626); }
  .rw-indicator.rw { background: rgba(22,163,74,.12); border-color: var(--success-color,#16a34a); color: var(--success-color,#16a34a); }
  .rw-indicator ha-icon { --mdc-icon-size: 18px; }
</style>
      <ha-card>
        <div class="head">
          <div class="title"></div><button class="rw-indicator" data-rw-indicator type="button" aria-label="Read/write status"></button>
        </div>
        <div class="week" id="week"></div>
        <div class="charthead">
          <span class="charttitle">${this._t("socTitle")}</span>
          <span class="legend">
            <span class="measured"><span class="swatch"></span>${this._t("measured")}</span>
            <span class="forecast"><span class="swatch"></span>${this._t("forecast")}</span>
          </span>
        </div>
        <div class="chartwrap" id="chartwrap">
          <svg class="chart" id="chart" preserveAspectRatio="none"></svg>
          <div class="tooltip" id="tooltip"></div>
        </div>
        <div class="note" id="note"></div>
        <div class="error" id="error"></div>
      </ha-card>
    `;
    const rawTitle = this._title || this._t("title");
    const title = this._normalizeTitle(rawTitle);
    root.querySelector(".title").textContent = `${title} (V.${CARD_VERSION})`;
    this._weekEl = root.querySelector("#week");
    this._chartEl = root.querySelector("#chart");
    this._tooltipEl = root.querySelector("#tooltip");
    this._noteEl = root.querySelector("#note");
    this._errorEl = root.querySelector("#error");
    this._built = true;

    // Hover: map the pointer onto the chart and show the nearest value.
    this._chartEl.addEventListener("mousemove", (event) => this._onChartMove(event));
    this._chartEl.addEventListener("mouseleave", () => this._onChartLeave());
    this._chartEl.addEventListener(
      "touchmove",
      (event) => this._onChartMove(event.touches && event.touches[0]),
      { passive: true }
    );
    this._chartEl.addEventListener("touchend", () => this._onChartLeave());

    if (typeof ResizeObserver === "function") {
      this._resizeObserver = new ResizeObserver(() => this._renderChart());
      this._resizeObserver.observe(this._chartEl);
    }
    requestAnimationFrame(() => this._renderChart());
  }

  // -- data --------------------------------------------------------------

  _readWindows() {
    const windows = [];
    for (let n = 1; n <= WINDOW_COUNT; n++) {
      const startState = this._state(this._entity("time", `window_${n}_start`));
      const stopState = this._state(this._entity("time", `window_${n}_stop`));
      const powerState = this._state(this._entity("number", `window_${n}_power`));
      const daysState = this._state(this._entity("text", `window_${n}_days`));
      if (!startState || !stopState || !powerState) continue;
      const signed = Number(powerState.state) || 0;
      if (signed === 0) continue;
      let mode = "discharge";
      if (signed < 0) mode = -signed <= PAUSE_MAX_PCT ? "pause" : "charge";
      const startHM = parseHM(startState.state);
      let stopHM = parseHM(stopState.state);
      if (minutesOf(stopHM) <= minutesOf(startHM)) continue;
      windows.push({
        n,
        mode,
        pct: clamp(Math.round(Math.abs(signed)), 1, 100),
        startHM,
        stopHM,
        days: expandDays(daysState ? daysState.state : "all"),
      });
    }
    // Tomorrow's optimum is staged until the 23:59 swap, so the inverter
    // entities alone would show an empty calendar for tomorrow.
    const plan = this._state(this._entity("sensor", "plan"));
    const staged = (plan && plan.attributes && plan.attributes.tomorrow) || {};
    const tomorrowKey = weekdayKey(addDays(new Date(), 1));
    for (const item of staged.windows || []) {
      const startHM = parseHM(item.start);
      const stopHM = parseHM(item.stop);
      const signed = Number(item.power) || 0;
      if (!signed || minutesOf(stopHM) <= minutesOf(startHM)) continue;
      const mode = signed < 0 ? (Math.abs(signed) <= PAUSE_MAX_PCT ? "pause" : "charge") : "discharge";
      const pct = clamp(Math.round(Math.abs(signed)), 1, 100);
      const duplicate = windows.some(
        (w) =>
          w.days.has(tomorrowKey) &&
          minutesOf(w.startHM) === minutesOf(startHM) &&
          minutesOf(w.stopHM) === minutesOf(stopHM) &&
          w.mode === mode
      );
      if (duplicate) continue;
      windows.push({
        n: 0,
        mode,
        pct,
        startHM,
        stopHM,
        days: new Set([tomorrowKey]),
        planned: true,
      });
    }
    return windows;
  }

  _maybeFetch() {
    if (this._fetching) return;
    const now = Date.now();
    if (this._lastFetch && now - this._lastFetch < 5 * 60 * 1000) return;
    this._lastFetch = now;
    this._fetching = true;
    // The SoC forecast service can take a while; show that it is being computed.
    this._forecastLoading = true;
    this._renderChart();
    Promise.all([this._loadHistory(), this._loadForecast()]).finally(() => {
      this._fetching = false;
      this._forecastLoading = false;
      this._renderChart();
    });
  }

  async _loadHistory() {
    const hass = this._hass;
    if (!hass || typeof hass.callApi !== "function") return;
    const now = new Date();
    const from = new Date(now.getTime() - this._hoursBack * 3600000);
    const path =
      `history/period/${from.toISOString()}` +
      `?filter_entity_id=${this._socEntity}` +
      `&end_time=${now.toISOString()}&minimal_response&no_attributes`;
    try {
      const result = await hass.callApi("GET", path);
      const series = Array.isArray(result) ? result[0] : result;
      this._history = (series || [])
        .map((entry) => ({
          t: new Date(entry.last_changed || entry.last_updated),
          v: Number(entry.state),
        }))
        .filter((point) => !Number.isNaN(point.t.getTime()) && Number.isFinite(point.v))
        .sort((a, b) => a.t - b.t);
    } catch (err) {
      this._history = [];
    }
  }

  async _loadForecast() {
    if (!this._hass) return;
    try {
      const response = await this._callServiceWithResponse(
        "goodwe_tou",
        "forecast_soc",
        {}
      );
      const points = (response && response.points) || [];
      this._forecast = points
        .map((point) => ({ t: new Date(point.time), v: Number(point.soc) }))
        .filter((point) => !Number.isNaN(point.t.getTime()) && Number.isFinite(point.v))
        .sort((a, b) => a.t - b.t);
    } catch (err) {
      this._forecast = [];
    }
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

  // -- rendering ---------------------------------------------------------

  _renderWeek() {
    const host = this._weekEl;
    if (!host) return;
    host.innerHTML = "";
    const windows = this._readWindows();
    const labels = this._t("dayLabels");
    const todayKey = weekdayKey(new Date());
    for (let d = 0; d < DAY_KEYS.length; d++) {
      const key = DAY_KEYS[d];
      const day = document.createElement("div");
      day.className = key === todayKey ? "wday today" : "wday";

      const head = document.createElement("div");
      head.className = "wdayname";
      head.textContent = labels[d];
      day.appendChild(head);

      const items = windows
        .filter((window) => window.days.has(key))
        .sort((a, b) => minutesOf(a.startHM) - minutesOf(b.startHM));
      if (!items.length) {
        const empty = document.createElement("div");
        empty.className = "wempty";
        empty.textContent = "\u2013";
        day.appendChild(empty);
      }
      for (const window of items) {
        const item = document.createElement("div");
        item.className = `witem ${window.mode}${window.planned ? " planned" : ""}`;
        item.title = window.planned ? this._t("planned") : this._t("windowN", window.n);
        const time = document.createElement("span");
        time.className = "wtime";
        time.textContent = `${fmtHM(window.startHM)}\u2013${fmtHM(window.stopHM)}`;
        const power = document.createElement("span");
        power.className = "wpow";
        power.textContent =
          window.mode === "pause"
            ? this._t("powerPause", window.pct)
            : window.mode === "charge"
              ? this._t("powerCharge", window.pct)
              : this._t("powerDischarge", window.pct);
        item.appendChild(time);
        item.appendChild(power);
        day.appendChild(item);
      }
      host.appendChild(day);
    }
  }

  _renderChart() {
    const host = this._chartEl;
    if (!host) return;
    host.innerHTML = "";

    const width = Math.max(
      240,
      Math.round(host.clientWidth || host.getBoundingClientRect().width || 600)
    );
    host.setAttribute("viewBox", `0 0 ${width} ${CHART_HEIGHT}`);

    const padL = 30;
    const padR = 12;
    const padT = 12;
    const padB = 26;
    const plotW = width - padL - padR;
    const plotH = CHART_HEIGHT - padT - padB;

    const now = new Date();
    const t0 = new Date(now.getTime() - this._hoursBack * 3600000);
    const t1 = startOfDay(addDays(now, 2));
    const span = Math.max(1, t1.getTime() - t0.getTime());
    const x = (moment) => padL + ((moment.getTime() - t0.getTime()) / span) * plotW;
    const y = (value) => padT + (1 - clamp(value, 0, 100) / 100) * plotH;

    // Shade the forecast part (now -> end of tomorrow).
    host.appendChild(
      svgEl("rect", {
        x: x(now),
        y: padT,
        width: Math.max(0, padL + plotW - x(now)),
        height: plotH,
        fill: "var(--secondary-background-color)",
        opacity: 0.45,
      })
    );

    // Horizontal grid + y labels.
    for (const value of [0, 25, 50, 75, 100]) {
      const strong = value % 50 === 0;
      host.appendChild(
        svgEl("line", {
          x1: padL,
          y1: y(value),
          x2: padL + plotW,
          y2: y(value),
          stroke: "var(--divider-color)",
          "stroke-width": strong ? 1 : 0.5,
          opacity: strong ? 0.9 : 0.5,
        })
      );
      const label = svgEl("text", {
        x: padL - 6,
        y: y(value) + 4,
        "text-anchor": "end",
        "font-size": "10",
        fill: "var(--secondary-text-color)",
      });
      label.textContent = String(value);
      host.appendChild(label);
    }

    // Vertical grid every GRID_HOURS hours, with a small time label. The
    // midnight line already carries a day label ("vandaag"/"morgen"), so its
    // tick label is skipped to keep the two from overlapping.
    for (const [moment, isDayBoundary] of this._gridMoments(t0, t1)) {
      const px = x(moment);
      if (px < padL - 0.5 || px > padL + plotW + 0.5) continue;
      host.appendChild(
        svgEl("line", {
          x1: px,
          y1: padT,
          x2: px,
          y2: padT + plotH,
          stroke: "var(--divider-color)",
          "stroke-width": 0.5,
          opacity: 0.6,
        })
      );
      if (isDayBoundary) continue;
      if (px < padL + 14 || px > padL + plotW - 14) continue;
      const label = svgEl("text", {
        x: px,
        y: padT + plotH + 11,
        "text-anchor": "middle",
        "font-size": "9",
        fill: "var(--secondary-text-color)",
      });
      label.textContent = `${pad(moment.getHours())}:00`;
      host.appendChild(label);
    }

    // Day boundaries.
    for (const [moment, name] of [
      [startOfDay(now), this._t("today")],
      [startOfDay(addDays(now, 1)), this._t("tomorrow")],
    ]) {
      const px = x(moment);
      if (px < padL || px > padL + plotW) continue;
      host.appendChild(
        svgEl("line", {
          x1: px,
          y1: padT,
          x2: px,
          y2: padT + plotH,
          stroke: "var(--divider-color)",
          "stroke-dasharray": "3 3",
        })
      );
      const label = svgEl("text", {
        x: px + 3,
        y: CHART_HEIGHT - 8,
        "font-size": "10",
        fill: "var(--secondary-text-color)",
      });
      label.textContent = name;
      host.appendChild(label);
    }

    // "Now" marker.
    const nowX = x(now);
    host.appendChild(
      svgEl("line", {
        x1: nowX,
        y1: padT,
        x2: nowX,
        y2: padT + plotH,
        stroke: "var(--error-color, #d32f2f)",
        "stroke-width": 1,
        opacity: 0.55,
      })
    );

    const history = this._history.filter((point) => point.t >= t0 && point.t <= now);
    const forecast = this._forecast.filter((point) => point.t >= now && point.t <= t1);
    this._drawSeries(
      host,
      history,
      x,
      y,
      "var(--primary-color, #03a9f4)",
      false
    );
    this._drawSeries(host, forecast, x, y, "#ff9800", true);

    // Points the hover readout can snap to.
    this._hoverPoints = [...history, ...forecast].sort((a, b) => a.t - b.t);

    // While the forecast is still being computed, mark that part in orange.
    if (this._forecastLoading && !this._forecast.length) {
      const fx = x(now);
      const fw = Math.max(0, padL + plotW - fx);
      host.appendChild(
        svgEl("rect", {
          x: fx,
          y: padT,
          width: fw,
          height: plotH,
          fill: "#ff9800",
          opacity: 0.18,
        })
      );
      const loading = svgEl("text", {
        x: fx + fw / 2,
        y: padT + plotH / 2,
        "text-anchor": "middle",
        "font-size": "12",
        "font-weight": "600",
        fill: "#ff9800",
      });
      loading.textContent = this._t("computing");
      host.appendChild(loading);
    }

    if (this._noteEl) {
      if (!this._lastFetch) {
        this._noteEl.textContent = this._t("loadingData");
      } else if (this._forecastLoading) {
        this._noteEl.textContent = this._t("computingForecast");
      } else if (!this._history.length && !this._forecast.length) {
        this._noteEl.textContent = this._t("noData");
      } else if (!this._forecast.length) {
        this._noteEl.textContent = this._t("noForecast");
      } else {
        this._noteEl.textContent = "";
      }
    }

    // Remember the geometry so the hover handler can map the pointer back to a
    // time and value, then re-apply (or clear) the readout. The crosshair group
    // goes on top of everything else in the chart.
    this._hoverGroup = svgEl("g", {});
    host.appendChild(this._hoverGroup);
    this._geom = { width, padL, padR, padT, padB, plotW, plotH, t0, t1, span, x, y };
    if (this._hoverPos) this._updateHover();
    else this._hideHover();
  }

  // The moments (local) at which a vertical gridline is drawn: every
  // GRID_HOURS hours between t0 and t1. Each is paired with whether it is also
  // a day boundary (midnight), where the day label already covers the tick.
  _gridMoments(t0, t1) {
    const moments = [];
    const start = startOfDay(t0);
    const dayBoundaries = [startOfDay(new Date()), startOfDay(addDays(new Date(), 1))];
    const isBoundary = (moment) =>
      dayBoundaries.some((day) => day.getTime() === moment.getTime());
    for (let day = 0; day < 31; day++) {
      const base = addDays(start, day);
      if (base.getTime() > t1.getTime()) break;
      for (let hour = 0; hour < 24; hour += GRID_HOURS) {
        const moment = new Date(base);
        moment.setHours(hour, 0, 0, 0);
        if (moment.getTime() < t0.getTime() || moment.getTime() > t1.getTime()) continue;
        moments.push([moment, isBoundary(moment)]);
      }
    }
    return moments;
  }

  _onChartMove(event) {
    if (!event) return;
    this._hoverPos = { clientX: event.clientX, clientY: event.clientY };
    this._updateHover();
  }

  _onChartLeave() {
    this._hoverPos = null;
    this._hideHover();
  }

  // Snap the pointer to the nearest measured/forecast point and show its time
  // and state of charge in the tooltip.
  _updateHover() {
    const geom = this._geom;
    const host = this._chartEl;
    const tooltip = this._tooltipEl;
    const points = this._hoverPoints;
    if (!geom || !host || !tooltip || !this._hoverPos) return;
    if (!points || !points.length) return;
    const rect = host.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const vx = ((this._hoverPos.clientX - rect.left) / rect.width) * geom.width;
    const clamped = clamp(vx, geom.padL, geom.padL + geom.plotW);
    const target =
      geom.t0.getTime() + ((clamped - geom.padL) / geom.plotW) * geom.span;

    let best = points[0];
    let bestDelta = Infinity;
    for (const point of points) {
      const delta = Math.abs(point.t.getTime() - target);
      if (delta < bestDelta) {
        bestDelta = delta;
        best = point;
      }
    }

    const px = geom.x(best.t);
    const py = geom.y(best.v);
    const group = this._hoverGroup;
    if (group) {
      group.replaceChildren();
      group.appendChild(
        svgEl("line", {
          x1: px,
          y1: geom.padT,
          x2: px,
          y2: geom.padT + geom.plotH,
          stroke: "var(--primary-text-color)",
          "stroke-width": 1,
          opacity: 0.5,
        })
      );
      group.appendChild(
        svgEl("circle", {
          cx: px,
          cy: py,
          r: 3.5,
          fill: best.t > new Date() ? "#ff9800" : "var(--primary-color, #03a9f4)",
          stroke: "var(--card-background-color, #fff)",
          "stroke-width": 1.5,
        })
      );
    }

    tooltip.textContent = `${fmtClock(best.t)}  ${Math.round(best.v)}%`;
    const left = clamp((px / geom.width) * rect.width, 30, rect.width - 30);
    const top = (py / CHART_HEIGHT) * rect.height;
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
    tooltip.classList.add("show");
  }

  _hideHover() {
    if (this._hoverGroup) this._hoverGroup.replaceChildren();
    if (this._tooltipEl) this._tooltipEl.classList.remove("show");
  }

  _drawSeries(host, points, x, y, color, dashed) {
    if (!points.length) return;
    if (points.length === 1) {
      host.appendChild(
        svgEl("circle", { cx: x(points[0].t), cy: y(points[0].v), r: 2.5, fill: color })
      );
      return;
    }
    const coords = points
      .map((point) => `${x(point.t).toFixed(1)},${y(point.v).toFixed(1)}`)
      .join(" ");
    const attrs = {
      points: coords,
      fill: "none",
      stroke: color,
      "stroke-width": 2,
      "stroke-linejoin": "round",
      "stroke-linecap": "round",
    };
    if (dashed) attrs["stroke-dasharray"] = "5 4";
    host.appendChild(svgEl("polyline", attrs));
  }

  _showError(err) {
    if (!this._errorEl) return;
    const msg = (err && err.message) || this._t("actionFailed");
    this._errorEl.textContent = msg;
    clearTimeout(this._errorTimer);
    this._errorTimer = setTimeout(() => {
      this._errorEl.textContent = "";
    }, 6000);
    if (this._hass) {
      this._hass.callService("goodwe_tou", "log_reason", {
        reason: msg,
        action: "ui_error",
        result: "error",
      }).catch(() => {});
    }
  }
}

if (!customElements.get("goodwe-tou-card")) {
  customElements.define("goodwe-tou-card", GoodweTouCard);
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "goodwe-tou-card",
  name: "Goodwe Time-Of-Use optimiser",
  description:
    "A read-only calendar of this week's Time-of-Use windows with a battery state-of-charge graph (measured + forecast).",
  preview: false,
});

console.info(`%c GOODWE-TOU-CARD %c v${CARD_VERSION} `, "background:#2e7d32;color:#fff;font-weight:bold", "background:#333;color:#fff");
