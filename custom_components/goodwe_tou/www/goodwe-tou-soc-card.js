/*
 * goodwe-tou-soc-card
 *
 * One horizontal battery state-of-charge bar, fed by the inverter's reported
 * SOC sensor. The gradient spans 0-100%; the dimmed tail and the marker show
 * where the current value sits. Read-only.
 *
 *   type: custom:goodwe-tou-soc-card
 *   soc_entity: sensor.battery_state_of_charge  # optional
 *   title: Batterij SOC                          # optional
 */

const CARD_VERSION = "4.4.63";

const normalizeCardTitle = (value) => {
  let text = String(value || "").replace(/\s+/g, " ").trim();
  // Remove legacy repeated "(Day Ahead)" suffixes; the title already describes
  // the day-ahead planning context.
  text = text.replace(/\s*\(\s*day[- ]ahead\s*\)\s*$/i, "").trim();
  return text;
};
const SOC_DEFAULT = "sensor.battery_state_of_charge";

const STYLES = `
  :host { display: block; }
  ha-card { padding: 14px 16px 12px; }
  .row { display: flex; align-items: center; gap: 10px; }
  .label { display: flex; align-items: center; gap: 8px; min-width: 104px; }
  .label ha-icon { color: var(--primary-color); --mdc-icon-size: 28px; }
  .value { font-size: 1.6rem; font-weight: 700; font-variant-numeric: tabular-nums; color: var(--primary-text-color); }
  .track { position: relative; flex: 1; height: 34px; border-radius: 17px; overflow: hidden; background: linear-gradient(90deg, #dc2626 0%, #f59e0b 50%, #16a34a 100%); }
  .tail { position: absolute; top: 0; right: 0; bottom: 0; background: rgba(0, 0, 0, .55); border-radius: 0 17px 17px 0; }
  .marker { position: absolute; top: 0; bottom: 0; width: 3px; background: #fff; box-shadow: 0 0 4px rgba(0, 0, 0, .5); }
  .scale { display: flex; justify-content: space-between; margin: 4px 0 0 114px; font-size: .72rem; color: var(--secondary-text-color); }
  .version { margin-top: 6px; font-size: .7rem; color: var(--secondary-text-color); text-align: right; display:flex; justify-content:flex-end; align-items:center; gap:8px; }
  .rw-indicator { width: 28px; height: 28px; padding: 0; border-radius: 50%; border: 1px solid transparent; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; font: inherit; background: transparent; flex: 0 0 auto; }
  .rw-indicator.ro { background: rgba(220,38,38,.12); border-color: var(--error-color,#dc2626); color: var(--error-color,#dc2626); }
  .rw-indicator.rw { background: rgba(22,163,74,.12); border-color: var(--success-color,#16a34a); color: var(--success-color,#16a34a); }
  .rw-indicator ha-icon { --mdc-icon-size: 18px; }
`;

class GoodweTouSocCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._entity = SOC_DEFAULT;
    this._title = "";
    this._langOverride = null;
    this._built = false;
  }

  setConfig(config) {
    this._entity = (config && config.soc_entity) || SOC_DEFAULT;
    this._title = (config && config.title) || "";
    const base = String((config && config.language) || "").toLowerCase().replace("_", "-").split("-")[0];
    this._langOverride = (base === "nl" || base === "en" || base === "de") ? base : null;
    this._built = false;
    if (this._hass) this._build();
  }

  _lang() {
    if (this._langOverride) return this._langOverride;
    return window.goodweTouLang ? window.goodweTouLang(this._hass) : "en";
  }

  _defaultTitle() {
    const lang = this._lang();
    if (lang === "nl") return "Batterij-SOC";
    if (lang === "de") return "Batterie-SoC";
    return "Battery SOC";
  }

  getCardSize() {
    return 2;
  }

  connectedCallback() {
    this._build();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
    try { this._renderRwIndicator(); } catch(e) {}
  }

  _t(key, fallback) {
    const lang = this._lang();
    const dict = (window.GOODWE_TOU_I18N && (window.GOODWE_TOU_I18N[lang] || window.GOODWE_TOU_I18N.en)) || {};
    return dict[key] || fallback || key;
  }

  _rwEntity() {
    const h = this._hass;
    if (!h) return 'switch.goodwe_time_of_use_block_write';
    if (h.states['switch.goodwe_time_of_use_block_write']) return 'switch.goodwe_time_of_use_block_write';
    const k = Object.keys(h.states).find((x) => x.startsWith('switch.') && x.endsWith('_block_write'));
    return k || 'switch.goodwe_time_of_use_block_write';
  }
  _renderRwIndicator() {
    const btn = this.shadowRoot && this.shadowRoot.querySelector('[data-rw-indicator]');
    if (!btn || !this._hass) return;
    const ent = this._rwEntity();
    const st = this._hass.states[ent];
    const blocked = !!st && st.state === 'on';
    btn.className = `rw-indicator ${blocked ? 'ro' : 'rw'}`;
    btn.title = blocked
      ? this._t("writeBlocked", "Read-only: writing to the inverter is blocked. Click to enable read/write.")
      : this._t("writeAllowed", "Read/write: writing to the inverter is allowed. Click to enable read-only.");
    btn.setAttribute('aria-label', btn.title);
    btn.innerHTML = `<ha-icon icon="${blocked ? 'mdi:alert' : 'mdi:check'}"></ha-icon>`;
    if (!btn._rwBound) {
      btn._rwBound = true;
      btn.addEventListener('click', () => this._hass.callService('switch','toggle',{entity_id:this._rwEntity()}));
    }
  }

  _build() {
    if (this._built || !this.shadowRoot) return;
    this.shadowRoot.innerHTML = `
      <style>${STYLES}</style>
      <ha-card>
        <div class="row">
          <div class="label">
            <ha-icon icon="mdi:battery"></ha-icon>
            <span class="value">—</span>
          </div>
          <div class="track">
            <div class="tail"></div>
            <div class="marker"></div>
          </div>
        </div>
        <div class="scale"><span>0%</span><span>100%</span></div>
        <div class="version"><span>${normalizeCardTitle(this._title || this._defaultTitle())} · ${CARD_VERSION}</span><button class="rw-indicator" data-rw-indicator type="button" aria-label="${this._t("rwStatus", "Read/write status")}"></button></div>
      </ha-card>
    `;
    this._built = true;
    this._render();
  }

  _render() {
    if (!this._built || !this.shadowRoot) return;
    const state = this._hass && this._hass.states
      ? this._hass.states[this._entity]
      : null;
    const value = state ? Number(state.state) : NaN;
    const soc = Number.isFinite(value) ? Math.min(100, Math.max(0, value)) : null;
    const root = this.shadowRoot;
    root.querySelector(".value").textContent =
      soc === null ? "—" : `${Math.round(soc)}%`;
    root.querySelector(".tail").style.width =
      soc === null ? "100%" : `${100 - soc}%`;
    root.querySelector(".marker").style.left =
      soc === null ? "-4px" : `calc(${soc}% - 1px)`;
    root.querySelector("ha-icon").setAttribute(
      "icon",
      soc === null
        ? "mdi:battery-off-outline"
        : `mdi:battery${soc >= 90 ? "" : soc >= 70 ? "-90" : soc >= 50 ? "-70" : soc >= 30 ? "-50" : soc >= 10 ? "-30" : "-10"}`
    );
  }
}

if (typeof customElements !== "undefined" && !customElements.get("goodwe-tou-soc-card")) {
  customElements.define("goodwe-tou-soc-card", GoodweTouSocCard);
}
