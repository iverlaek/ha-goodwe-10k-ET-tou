/*
 * goodwe-tou-mode-card
 *
 * The operating-mode selector for the Goodwe Time-Of-Use optimiser integration.
 *
 * The old dashboard tile was an on/off switch ("automatic re-check"). The
 * inverter can do more than two things, so this card drives the six operating
 * modes the integration now offers:
 *
 *   1. TOU automation      - the planner keeps the Time-of-Use windows optimal;
 *   2. Self-consumption    - general mode: the inverter self-consumes;
 *   3. Constant discharge  - discharge at a fixed power for a set time, then
 *                            return to a chosen mode;
 *   4. Constant charge     - the same, but charging;
 *   5. Cost insight        - write nothing, just compare the four strategies.
 *
 * Picking a mode acts immediately: the card calls ``select.select_option`` and
 * the integration sets the work mode, the windows and the re-check to match.
 *
 * Below the buttons the card shows the cost comparison: the predicted cost of
 * the strategy the mode is on (big, coloured by how cheap it is) and all four
 * strategies next to each other, with an arrow on the one the current mode uses.
 *
 * Configure with:
 *
 *   type: custom:goodwe-tou-mode-card
 *   title: Bedrijfsmodus                 # optional
 *   prefix: goodwe_time_of_use           # optional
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

// Scenario keys, in the order the four prices are shown.
const SCENARIO_KEYS = ["windows", "tou", "no_battery", "general"];
// Cheapest first. The rank of a scenario picks its colour.
const RANK_COLOURS = ["#16a34a", "#2563eb", "#ea580c", "#dc2626"];

const LANGS = {
  nl: {
    title: "Bedrijfsmodus",
    loading: "Kosten worden berekend…",
    noData: "Nog geen kosten beschikbaar",
    now: "Kosten nu",
    constantPower: "Vermogen",
    constantHours: "Duur",
    constantReturn: "Daarna",
    hourShort: "uur",
    windows: "Tijdvensters",
    tou: "TOU automatisch",
    no_battery: "Zonder batterij",
    general: "Zelfverbruik",
    smart15: "Slim 15 min",
    writeBlocked: "Alleen-lezen: schrijven naar de omvormer is geblokkeerd. Klik om lezen/schrijven in te schakelen.",
    writeAllowed: "Lezen/schrijven: de omvormer mag worden beschreven. Klik om alleen-lezen in te schakelen.",
  },
  en: {
    title: "Operating mode",
    loading: "Calculating costs…",
    noData: "No costs available yet",
    now: "Cost now",
    constantPower: "Power",
    constantHours: "Duration",
    constantReturn: "Then",
    hourShort: "h",
    windows: "Time windows",
    tou: "TOU automatic",
    no_battery: "No battery",
    general: "Self consumption",
    smart15: "Smart 15 min",
    writeBlocked: "Read-only: writing to the inverter is blocked. Click to enable read/write.",
    writeAllowed: "Read/write: writing to the inverter is allowed. Click to enable read-only.",
  },
  de: {
    title: "Betriebsmodus",
    loading: "Kosten werden berechnet\u2026",
    noData: "Noch keine Kosten verfügbar",
    now: "Kosten jetzt",
    constantPower: "Leistung",
    constantHours: "Dauer",
    constantReturn: "Danach",
    hourShort: "Std",
    windows: "Zeitfenster",
    tou: "TOU automatisch",
    no_battery: "Keine Batterie",
    general: "Eigenverbrauch",
    smart15: "Smart 15 Min.",
    writeBlocked: "Nur Lesen: Schreiben auf den Wechselrichter ist blockiert. Klicken, um Lesen/Schreiben zu aktivieren.",
    writeAllowed: "Lesen/Schreiben: Schreiben auf den Wechselrichter ist erlaubt. Klicken, um Nur-Lesen zu aktivieren.",
  }
};

const resolveLangCode = (value) => {
  const code = String(value || "").toLowerCase().replace('_','-');
  const base = code.split('-')[0];
  return (base === "nl" || base === "de") ? base : "en";
};

const STYLES = `
  :host { display: block; }
  ha-card { padding: 14px 16px 16px; }
  .head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; }
  .title { font-size: 1.05rem; font-weight: 600; color: var(--primary-text-color); }
  .version { font-size: .7rem; color: var(--secondary-text-color); }
  .modes { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 12px; }
  .mode { font: inherit; font-size: .84rem; text-align: left; padding: 9px 11px; border-radius: 10px; border: 1px solid var(--divider-color); background: var(--secondary-background-color); color: var(--secondary-text-color); cursor: pointer; transition: background .12s, border-color .12s, color .12s; }
  .mode:hover { border-color: var(--primary-color); color: var(--primary-text-color); }
  .mode.active { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 600; }
  .mode:disabled { cursor: default; }
  .cost { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--divider-color); }
  .bigrow { display: flex; align-items: baseline; gap: 10px; }
  .big { font-size: 2.6rem; line-height: 1.05; font-weight: 800; font-variant-numeric: tabular-nums; }
  .bigsub { font-size: .8rem; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: .04em; }
  .scenarios { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 12px; }
  .scenario { position: relative; text-align: center; padding: 10px 4px 8px; border-radius: 10px; background: var(--secondary-background-color); }
  .scenario.active { outline: 2px solid var(--primary-color); }
  .arrow { position: absolute; top: -12px; left: 50%; transform: translateX(-50%); font-size: .9rem; line-height: 1; color: var(--primary-color); }
  .slabel { font-size: .68rem; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: .03em; min-height: 2.1em; display: flex; align-items: center; justify-content: center; }
  .svalue { margin-top: 3px; font-size: 1.15rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  .scenario.active .svalue { font-size: 1.3rem; }
  .constant { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 12px; }
  .field { display: flex; flex-direction: column; gap: 3px; }
  .field label { font-size: .68rem; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: .03em; }
  .field input, .field select { font: inherit; font-size: .9rem; padding: 5px 6px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color, var(--secondary-background-color)); color: var(--primary-text-color); }
  @media (max-width: 420px) { .scenarios { grid-template-columns: 1fr 1fr; } }
`;

class GoodweTouModeCard extends HTMLElement {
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
    this._lang = "en";
    this._langOverride = null;
    this._title = null;
    this._prefix = PREFIX_DEFAULT;
    this._signature = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._langOverride = this._config.language || null;
    this._title = this._config.title || null;
    this._prefix = this._config.prefix || PREFIX_DEFAULT;
    // A read-only card shows the modes and the cost comparison but never writes:
    // the passive mirror on the instance that does not drive the inverter.
    this._readOnly = this._config.read_only === true;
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
    try { this._renderRwIndicator(); } catch(_) {}
    this._render();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 6;
  }

  // -- helpers -----------------------------------------------------------

  _resolveLang(hass) {
    if (this._langOverride) return resolveLangCode(this._langOverride);
    const activity = hass && hass.states
      ? hass.states[`sensor.${this._prefix}_activity_log`]
      : undefined;
    const attr = activity && activity.attributes && activity.attributes.language;
    if (attr) return resolveLangCode(attr);
    const locale = hass && hass.locale && hass.locale.language;
    if (locale) return resolveLangCode(locale);
    return "en";
  }

  _t(key) {
    const table = LANGS[this._lang] || LANGS.en;
    return table[key] !== undefined ? table[key] : key;
  }

  _state(entityId) {
    return this._hass && this._hass.states ? this._hass.states[entityId] : undefined;
  }

  _modeEntity() {
    return `select.${this._prefix}_mode`;
  }

  _insightEntity() {
    return `sensor.${this._prefix}_cost_insight`;
  }

  _money(value) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
      return "–";
    }
    return "€" + Number(value).toFixed(2);
  }

  _rankColour(rank) {
    if (rank === null || rank === undefined || rank < 0) return null;
    return RANK_COLOURS[Math.min(rank, RANK_COLOURS.length - 1)];
  }

  // -- build -------------------------------------------------------------

  _build() {
    if (!this._hass) return;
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
          <span class="title"></span><button class="rw-indicator" data-rw-indicator type="button" aria-label="Read/write status"></button>
          <span class="version">V.${CARD_VERSION}</span>
        </div>
        <div class="modes"></div>
        <div class="cost">
          <div class="bigrow">
            <span class="big">–</span>
            <span class="bigsub">${this._t("now")}</span>
          </div>
          <div class="scenarios"></div>
          <div class="constant">
            <div class="field">
              <label>${this._t("constantPower")} (W)</label>
              <input class="constantPower" type="number" min="0" step="100">
            </div>
            <div class="field">
              <label>${this._t("constantHours")} (${this._t("hourShort")})</label>
              <input class="constantHours" type="number" min="0.25" step="0.25">
            </div>
            <div class="field">
              <label>${this._t("constantReturn")}</label>
              <select class="constantReturn"></select>
            </div>
          </div>
        </div>
      </ha-card>
    `;
    root.querySelector(".title").textContent = normalizeCardTitle(this._title || this._t("title"));
    if (this._readOnly) {
      root.querySelector(".constant").style.display = "none";
    }

    root.querySelector(".constantPower").addEventListener("change", (event) => {
      this._callNumber("number", `${this._prefix}_constant_power`, event.target.value);
    });
    root.querySelector(".constantHours").addEventListener("change", (event) => {
      this._callNumber("number", `${this._prefix}_constant_hours`, event.target.value);
    });
    root.querySelector(".constantReturn").addEventListener("change", (event) => {
      this._callSelect(`${this._prefix}_constant_return`, event.target.value);
    });

    this._built = true;
    this._signature = null;
  }

  _callNumber(domain, objectId, value) {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return;
    this._hass.callService(domain, "set_value", {
      entity_id: `${domain}.${objectId}`,
      value: parsed,
    });
  }

  _callSelect(objectId, option) {
    if (!option) return;
    this._hass.callService("select", "select_option", {
      entity_id: `select.${objectId}`,
      option,
    });
  }

  _selectMode(option) {
    this._hass.callService("select", "select_option", {
      entity_id: this._modeEntity(),
      option,
    });
  }

  // -- render ------------------------------------------------------------

  _render() {
    const root = this.shadowRoot;
    if (!root || !this._built) return;

    const modeState = this._state(this._modeEntity());
    const insightState = this._state(this._insightEntity());
    const insight = (insightState && insightState.attributes) || {};
    const scenarios = insight.scenarios || null;
    const order = insight.order || [];
    const active = insight.active || null;
    const labels = insight.labels || {};

    const signature = JSON.stringify([
      this._lang,
      modeState ? modeState.state : null,
      modeState && modeState.attributes ? modeState.attributes.options : null,
      scenarios,
      order,
      active,
    ]);
    if (signature === this._signature) return;
    this._signature = signature;

    this._renderModes(root, modeState);
    this._renderScenarios(root, scenarios, order, active, labels);
    this._renderBig(root, insight, scenarios, active, labels);
    this._renderConstant(root);
  }

  _renderModes(root, modeState) {
    const container = root.querySelector(".modes");
    const options =
      modeState && modeState.attributes && modeState.attributes.options
        ? modeState.attributes.options
        : [];
    const current = modeState ? modeState.state : null;

    if (container.childElementCount !== options.length) {
      container.innerHTML = "";
      options.forEach((option) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "mode";
        if (!this._readOnly) {
          button.addEventListener("click", () => this._selectMode(option));
        } else {
          button.disabled = true;
        }
        container.appendChild(button);
      });
    }
    const optionLabels = {windows:this._t('windows')||'Windows', tou:this._t('tou')||'TOU', no_battery:this._t('no_battery')||'No battery', general:this._t('general')||'General', smart_15:this._t('smart15')||'Smart 15 min'};
    Array.from(container.children).forEach((button, index) => {
      const option = options[index];
      button.textContent = optionLabels[option] || option;
      button.classList.toggle("active", option === current);
    });
  }

  _renderScenarios(root, scenarios, order, active, labels) {
    const container = root.querySelector(".scenarios");
    if (container.childElementCount !== SCENARIO_KEYS.length) {
      container.innerHTML = "";
      SCENARIO_KEYS.forEach(() => {
        const cell = document.createElement("div");
        cell.className = "scenario";
        cell.innerHTML = `<div class="arrow">▲</div><div class="slabel"></div><div class="svalue"></div>`;
        container.appendChild(cell);
      });
    }
    SCENARIO_KEYS.forEach((key, index) => {
      const cell = container.children[index];
      const rank = order.indexOf(key);
      const colour = this._rankColour(rank);
      cell.querySelector(".slabel").textContent = this._t(key) || labels[key] || key;
      const value = scenarios ? scenarios[key] : null;
      const valueEl = cell.querySelector(".svalue");
      valueEl.textContent = this._money(value);
      valueEl.style.color = colour || "";
      cell.classList.toggle("active", key === active);
      cell.querySelector(".arrow").style.display = key === active ? "block" : "none";
    });
  }

  _renderBig(root, insight, scenarios, active, labels) {
    const big = root.querySelector(".big");
    const rank = insight.active_rank;
    const colour = this._rankColour(rank);
    const value =
      insight.active_cost !== undefined
        ? insight.active_cost
        : scenarios && active
        ? scenarios[active]
        : null;
    big.textContent = this._money(value);
    big.style.color = colour || "";
  }

  _renderConstant(root) {
    const power = this._state(`number.${this._prefix}_constant_power`);
    const hours = this._state(`number.${this._prefix}_constant_hours`);
    const ret = this._state(`select.${this._prefix}_constant_return`);
    const powerInput = root.querySelector(".constantPower");
    const hoursInput = root.querySelector(".constantHours");
    const retSelect = root.querySelector(".constantReturn");

    if (power && document.activeElement !== powerInput) {
      powerInput.value = Math.round(Number(power.state));
    }
    if (hours && document.activeElement !== hoursInput) {
      hoursInput.value = Number(hours.state);
    }
    const options =
      ret && ret.attributes && ret.attributes.options ? ret.attributes.options : [];
    if (retSelect.childElementCount !== options.length) {
      retSelect.innerHTML = "";
      options.forEach((option) => {
        const item = document.createElement("option");
        item.value = option;
        item.textContent = option;
        retSelect.appendChild(item);
      });
    }
    if (ret) retSelect.value = ret.state;
  }
}

customElements.define("goodwe-tou-mode-card", GoodweTouModeCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "goodwe-tou-mode-card",
  name: "Goodwe Time-Of-Use optimiser Mode",
  description:
    "Choose one of the operating modes and see the cost of every strategy.",
  preview: false,
});
