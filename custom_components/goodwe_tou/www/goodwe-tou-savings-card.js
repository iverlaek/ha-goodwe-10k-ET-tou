/*
 * goodwe-tou-savings-card
 *
 * Shows what the battery saves compared with the same house load bought from
 * the grid at Tibber's all-in price. Two rows: today and this month. Four
 * columns: actual net cost (P1 import minus export earnings), cost without a
 * battery (measured house load at the import price), export earnings and the
 * difference. The cost column is import only; savings still include export.
 * In 2026 Tibber pays the all-in price for exported kWh too, minus
 * a €0.0248/kWh sales fee; that fee is what the card deducts from export.
 *
 * All energy comes from Home Assistant recorder statistics, so the numbers
 * survive a browser reload and include the hours before the card was opened.
 *
 *   type: custom:goodwe-tou-savings-card
 *   title: Besparing                          # optional
 *   language: nl                              # optional
 *   import_entity: sensor.p1_meter_energy_import
 *   export_entity: sensor.p1_meter_energy_export
 *   usage_entity: sensor.house_consumption    # power in W
 *   price_entity: sensor.goodwe_time_of_use_stroomprijzen
 *   fallback_price_entity: sensor.akkerv5_electricity_price  # if prices empty
 */

const CARD_VERSION = "2.119.1";

const IMPORT_DEFAULT = "sensor.p1_meter_energy_import";
const EXPORT_DEFAULT = "sensor.p1_meter_energy_export";
const USAGE_DEFAULT = "sensor.house_consumption";
const PRICE_DEFAULT = "sensor.goodwe_time_of_use_stroomprijzen";
const PRICE_FALLBACK_DEFAULT = "sensor.akkerv5_electricity_price";
// 2026 saldering: export is paid the import price minus this Tibber fee.
// shortcut: drops to 0 when net metering ends on 2027-01-01.
const EXPORT_FEE = 0.0248;
const REFRESH_MS = 5 * 60_000;

const LANGS = {
  nl: {
    title: "Besparing met batterij",
    today: "Vandaag",
    month: "Deze maand",
    current: "Huidige kosten",
    without: "Zonder batterij",
    earned: "Verkocht",
    saved: "Bespaard",
    loading: "kosten laden…",
    noData: "geen gegevens",
    detail: "{use} verbruik · {imp} in · {exp} uit · teruglevering −{fee}/kWh",
  },
  en: {
    title: "Battery savings",
    today: "Today",
    month: "This month",
    current: "Current cost",
    without: "Without battery",
    earned: "Export earned",
    saved: "Saved",
    loading: "loading cost…",
    noData: "no data",
    detail: "{use} used · {imp} in · {exp} out · export −{fee}/kWh",
  },
};

const pad = (value) => String(value).padStart(2, "0");
const dateKey = (date) =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
const startOfDay = (date) =>
  new Date(date.getFullYear(), date.getMonth(), date.getDate());
const startOfMonth = (date) => new Date(date.getFullYear(), date.getMonth(), 1);
const finite = (value) => {
  if (value === null || value === undefined || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
};

// A price list may use "2026-11-29T00:00:00+01:00" or the space-separated
// variant Home Assistant's Tibber sensor uses.
const parseTime = (value) => new Date(String(value || "").replace(" ", "T"));

function priceMap(state, fallback) {
  const bySlot = new Map();
  const byDay = new Map();
  const slotCounts = new Map();
  const counts = new Map();
  const rows = Array.isArray(state && state.attributes && state.attributes.prices)
    ? state.attributes.prices
    : [];
  for (const row of rows) {
    const price = finite(row && row.price);
    const at = parseTime(row && row.time);
    if (price === null || Number.isNaN(at.getTime())) continue;
    const hour = `${dateKey(at)}|${at.getHours()}`;
    bySlot.set(hour, (bySlot.get(hour) || 0) + price);
    slotCounts.set(hour, (slotCounts.get(hour) || 0) + 1);
    const key = dateKey(at);
    byDay.set(key, (byDay.get(key) || 0) + price);
    counts.set(key, (counts.get(key) || 0) + 1);
  }
  for (const [hour, total] of bySlot)
    bySlot.set(hour, total / slotCounts.get(hour));
  for (const [key, total] of byDay) byDay.set(key, total / counts.get(key));
  return { bySlot, byDay, fallback: fallback ?? 0 };
}

function meanByDay(rows) {
  const result = new Map();
  for (const row of Array.isArray(rows) ? rows : []) {
    const mean = finite(row && row.mean);
    const at = new Date(Number(row && row.start));
    if (mean === null || Number.isNaN(at.getTime())) continue;
    result.set(dateKey(at), mean);
  }
  return result;
}

function priceFor(info, stats, row, period) {
  const at = new Date(Number(row && row.start));
  if (Number.isNaN(at.getTime())) return info.fallback;
  const key = dateKey(at);
  if (period === "hour") {
    return info.bySlot.get(`${key}|${at.getHours()}`) ?? info.fallback;
  }
  return info.byDay.get(key) ?? stats.get(key) ?? info.fallback;
}

function rowHours(row, now) {
  const start = Number(row && row.start);
  const end = Number(row && row.end);
  if (!Number.isFinite(start) || !Number.isFinite(end)) return 0;
  return Math.max(0, (Math.min(end, now.getTime()) - start) / 3_600_000);
}

function computeSummary(result, period, now, config, importPrice, exportFee) {
  const importStats = meanByDay(result && result[config.importEntity]);
  let importCost = 0;
  let baseline = 0;
  let earned = 0;
  let imported = 0;
  let exported = 0;
  let used = 0;
  let found = false;

  for (const row of (result && result[config.importEntity]) || []) {
    const kwh = finite(row && row.change);
    if (kwh === null) continue;
    imported += kwh;
    importCost += kwh * priceFor(importPrice, importStats, row, period);
    found = true;
  }
  for (const row of (result && result[config.exportEntity]) || []) {
    const kwh = finite(row && row.change);
    if (kwh === null) continue;
    exported += kwh;
    earned += kwh * (priceFor(importPrice, importStats, row, period) - exportFee);
    found = true;
  }
  for (const row of (result && result[config.usageEntity]) || []) {
    const watts = finite(row && row.mean);
    if (watts === null) continue;
    const kwh = (watts * rowHours(row, now)) / 1000;
    used += kwh;
    baseline += kwh * priceFor(importPrice, importStats, row, period);
    found = true;
  }

  const actual = importCost - earned;
  if (!found) return null;
  return {
    importCost,
    baseline,
    earned,
    saved: baseline - actual,
    imported,
    exported,
    used,
  };
}

if (typeof globalThis !== "undefined") {
  globalThis.__goodweSavings = {
    computeSummary,
    priceMap,
    meanByDay,
    dateKey,
    startOfDay,
    startOfMonth,
  };
}

const STYLES = `
  :host { display: block; }
  ha-card { padding: 12px 16px 14px; }
  .head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
  .title { font-size: 1.05rem; font-weight: 600; color: var(--primary-text-color); }
  .version { font-size: .7rem; color: var(--secondary-text-color); }
  table { width: 100%; border-collapse: collapse; margin-top: 10px; }
  th, td { padding: 7px 6px; text-align: right; font-variant-numeric: tabular-nums; }
  th:first-child, td:first-child { text-align: left; }
  thead th { font-size: .72rem; text-transform: uppercase; letter-spacing: .03em; color: var(--secondary-text-color); border-bottom: 1px solid var(--divider-color); }
  tbody th { font-size: .88rem; font-weight: 600; color: var(--primary-text-color); }
  tbody td { font-size: 1rem; color: var(--primary-text-color); }
  tbody tr + tr th, tbody tr + tr td { border-top: 1px solid var(--divider-color); }
  td.saved { font-weight: 700; }
  td.saved.good { color: #16a34a; }
  td.saved.bad { color: #dc2626; }
  .detail { margin-top: 8px; font-size: .75rem; color: var(--secondary-text-color); }
`;

class GoodweTouSavingsCard extends HTMLElement {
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
    btn.className = `rw-indicator ${blocked ? 'ro' : 'rw'}`;
    btn.title = blocked
      ? 'Read-only: writing to the inverter is blocked. Click to enable read/write.'
      : 'Read/write: writing to the inverter is allowed. Click to enable read-only.';
    btn.setAttribute('aria-label', btn.title);
    btn.innerHTML = `<ha-icon icon="${blocked ? 'mdi:alert' : 'mdi:check'}"></ha-icon>`;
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
    this._lang = "nl";
    this._title = null;
    this._importEntity = IMPORT_DEFAULT;
    this._exportEntity = EXPORT_DEFAULT;
    this._usageEntity = USAGE_DEFAULT;
    this._priceEntity = PRICE_DEFAULT;
    this._fallbackPriceEntity = PRICE_FALLBACK_DEFAULT;
    this._today = null;
    this._month = null;
    this._lastRefresh = 0;
    this._timer = null;
  }

  setConfig(config) {
    this._config = config || {};
    const code = String(this._config.language || "").toLowerCase();
    this._lang = code.startsWith("en") ? "en" : "nl";
    this._title = this._config.title || null;
    this._importEntity = this._config.import_entity || IMPORT_DEFAULT;
    this._exportEntity = this._config.export_entity || EXPORT_DEFAULT;
    this._usageEntity = this._config.usage_entity || USAGE_DEFAULT;
    this._priceEntity = this._config.price_entity || PRICE_DEFAULT;
    this._fallbackPriceEntity =
      this._config.fallback_price_entity || PRICE_FALLBACK_DEFAULT;
    this._built = false;
    if (this._hass) {
      this._build();
      this._refresh(true);
    }
  }

  connectedCallback() {
    this._build();
    this._timer = setInterval(() => this._refresh(), REFRESH_MS);
  }

  disconnectedCallback() {
    if (this._timer) clearInterval(this._timer);
    this._timer = null;
  }

  set hass(hass) {
    this._rwHass = arguments[0];
    this._hass = hass;
    if (!this._built) this._build();
    this._refresh();
  }

  get hass() {
    return this._hass;
  }

  _t(key, ...args) {
    let text = LANGS[this._lang][key] || key;
    args.forEach((value, index) => {
      text = text.replace(`{${["use", "imp", "exp", "fee"][index]}}`, value);
    });
    return text;
  }

  _state(entity) {
    return this._hass && this._hass.states ? this._hass.states[entity] : null;
  }

  _number(entity) {
    const state = this._state(entity);
    return state ? finite(state.state) : null;
  }

  _build() {
    if (this._built || !this.shadowRoot) return;
    this.shadowRoot.innerHTML = `
      <style>${STYLES}
  .rw-indicator { width: 28px; height: 28px; padding: 0; border-radius: 50%; border: 1px solid transparent; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; font: inherit; background: transparent; flex: 0 0 auto; }
  .rw-indicator.ro { background: rgba(220,38,38,.12); border-color: var(--error-color,#dc2626); color: var(--error-color,#dc2626); }
  .rw-indicator.rw { background: rgba(22,163,74,.12); border-color: var(--success-color,#16a34a); color: var(--success-color,#16a34a); }
  .rw-indicator ha-icon { --mdc-icon-size: 18px; }
</style>
      <ha-card>
        <div class="head">
          <span class="title"></span><button class="rw-indicator" data-rw-indicator type="button" aria-label="Read/write status"></button>
          <span class="version">${CARD_VERSION}</span>
        </div>
        <table>
          <thead><tr>
            <th></th>
            <th class="current"></th>
            <th class="without"></th>
            <th class="earned"></th>
            <th class="saved"></th>
          </tr></thead>
          <tbody>
            <tr class="today"><th></th><td class="actual">—</td><td class="baseline">—</td><td class="earned">—</td><td class="delta">—</td></tr>
            <tr class="month"><th></th><td class="actual">—</td><td class="baseline">—</td><td class="earned">—</td><td class="delta">—</td></tr>
          </tbody>
        </table>
        <div class="detail"></div>
      </ha-card>`;
    const root = this.shadowRoot;
    root.querySelector(".title").textContent = this._title || this._t("title");
    root.querySelector("th.current").textContent = this._t("current");
    root.querySelector("th.without").textContent = this._t("without");
    root.querySelector("th.earned").textContent = this._t("earned");
    root.querySelector("th.saved").textContent = this._t("saved");
    root.querySelector("tr.today th").textContent = this._t("today");
    root.querySelector("tr.month th").textContent = this._t("month");
    this._built = true;
    this._render();
  }

  _refresh(force = false) {
    if (!this._hass || typeof this._hass.callWS !== "function") return;
    const now = new Date();
    if (!force && now.getTime() - this._lastRefresh < 60_000) return;
    this._lastRefresh = now.getTime();

    const importPrice = priceMap(
      this._state(this._priceEntity),
      this._number(this._priceEntity) ?? this._number(this._fallbackPriceEntity)
    );
    const statisticIds = [
      this._importEntity,
      this._exportEntity,
      this._usageEntity,
      this._priceEntity,
    ];
    const config = {
      importEntity: this._importEntity,
      exportEntity: this._exportEntity,
      usageEntity: this._usageEntity,
    };

    const query = (period, start) =>
      this._hass.callWS({
        type: "recorder/statistics_during_period",
        start_time: start.toISOString(),
        end_time: now.toISOString(),
        statistic_ids: statisticIds,
        period,
        types: ["change", "mean"],
      });

    Promise.all([query("hour", startOfDay(now)), query("day", startOfMonth(now))])
      .then(([hour, day]) => {
        this._today = computeSummary(
          hour,
          "hour",
          now,
          config,
          importPrice,
          EXPORT_FEE
        );
        this._month = computeSummary(
          day,
          "day",
          now,
          config,
          importPrice,
          EXPORT_FEE
        );
      })
      .catch(() => {
        this._today = null;
        this._month = null;
      })
      .finally(() => this._render());
  }

  _euro(value) {
    if (value === null || value === undefined) return "—";
    return new Intl.NumberFormat(this._lang === "nl" ? "nl-NL" : "en-GB", {
      style: "currency",
      currency: "EUR",
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(value);
  }

  _kwh(value) {
    return `${Number(value || 0).toFixed(1)} kWh`;
  }

  _render() {
    if (!this._built || !this.shadowRoot) return;
    const root = this.shadowRoot;
    const pending = !this._today && !this._month && !this._lastRefresh;
    for (const [name, data] of [
      ["today", this._today],
      ["month", this._month],
    ]) {
      const row = root.querySelector(`tr.${name}`);
      const cells = row.querySelectorAll("td");
      if (!data) {
        cells[0].textContent = pending ? this._t("loading") : this._t("noData");
        for (let i = 1; i < cells.length; i++) cells[i].textContent = "—";
        continue;
      }
      cells[0].textContent = this._euro(data.importCost);
      cells[1].textContent = this._euro(data.baseline);
      cells[2].textContent = this._euro(data.earned);
      cells[3].textContent = this._euro(data.saved);
      cells[3].classList.toggle("good", data.saved > 0.005);
      cells[3].classList.toggle("bad", data.saved < -0.005);
    }
    const detail = this._today
      ? this._t(
          "detail",
          this._kwh(this._today.used),
          this._kwh(this._today.imported),
          this._kwh(this._today.exported),
          `€ ${EXPORT_FEE.toFixed(4)}`
        )
      : "";
    root.querySelector(".detail").textContent = detail;
  }
}

if (typeof customElements !== "undefined" && !customElements.get("goodwe-tou-savings-card")) {
  customElements.define("goodwe-tou-savings-card", GoodweTouSavingsCard);
}
