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

const CARD_VERSION = "2.33";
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
  .version { margin-top: 6px; font-size: .7rem; color: var(--secondary-text-color); text-align: right; }
`;

class GoodweTouSocCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._entity = SOC_DEFAULT;
    this._title = "";
    this._built = false;
  }

  setConfig(config) {
    this._entity = (config && config.soc_entity) || SOC_DEFAULT;
    this._title = (config && config.title) || "";
    this._built = false;
    if (this._hass) this._build();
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
        <div class="version">${this._title} · ${CARD_VERSION}</div>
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
