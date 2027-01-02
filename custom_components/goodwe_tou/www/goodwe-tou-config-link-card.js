/*
 * goodwe-tou-config-link-card
 *
 * A small multilingual link card to the GoodWe TOU integration settings.
 * Settings are edited in Home Assistant's native integration options flow, so
 * all field labels and help texts follow Home Assistant's language.
 *
 *   type: custom:goodwe-tou-config-link-card
 *   title: GoodWe TOU-instellingen                       # optional
 *   target: /config/integrations/integration/goodwe_tou  # optional
 *   language: nl                                         # optional override
 */

const CARD_VERSION = "4.4.62";

const normalizeCardTitle = (value) => {
  let text = String(value || "").replace(/\s+/g, " ").trim();
  // Remove legacy repeated "(Day Ahead)" suffixes; the title already describes
  // the day-ahead planning context.
  text = text.replace(/\s*\(\s*day[- ]ahead\s*\)\s*$/i, "").trim();
  return text;
};

const LANGS = {
  nl: {
    title: "GoodWe TOU-instellingen",
    description: "Open de integratie-instellingen voor systeem, batterij, prijzen en tarieven.",
    action: "Instellingen openen",
  },
  en: {
    title: "GoodWe TOU settings",
    description: "Open the integration settings for system, battery, prices and tariffs.",
    action: "Open settings",
  },
  de: {
    title: "GoodWe TOU-Einstellungen",
    description: "Öffne die Integrations-Einstellungen für System, Batterie, Preise und Tarife.",
    action: "Einstellungen öffnen",
  },
};

const resolveLang = (value) => {
  const base = String(value || "").toLowerCase().replace("_", "-").split("-")[0];
  return base === "nl" || base === "de" || base === "en" ? base : null;
};

const STYLES = `
  :host { display: block; }
  ha-card { padding: 0; overflow: hidden; }
  button.link {
    width: 100%; display: flex; align-items: center; gap: 14px; padding: 16px;
    border: 0; background: transparent; color: inherit; font: inherit; text-align: left;
    cursor: pointer;
  }
  button.link:hover { background: var(--secondary-background-color); }
  .icon {
    flex: none; width: 42px; height: 42px; border-radius: 12px; display: flex;
    align-items: center; justify-content: center; background: rgba(3, 169, 244, .14);
    color: var(--primary-color);
  }
  .icon ha-icon { --mdc-icon-size: 26px; }
  .body { flex: 1 1 auto; min-width: 0; }
  .title { font-size: 1.02rem; font-weight: 650; color: var(--primary-text-color); }
  .desc { margin-top: 3px; font-size: .78rem; line-height: 1.35; color: var(--secondary-text-color); }
  .action { margin-top: 6px; font-size: .75rem; font-weight: 600; color: var(--primary-color); display: inline-flex; align-items: center; gap: 3px; }
  .action ha-icon { --mdc-icon-size: 16px; }
  .version { position: absolute; right: 12px; bottom: 8px; font-size: .65rem; color: var(--secondary-text-color); opacity: .8; }
  ha-card { position: relative; }
`;

class GoodweTouConfigLinkCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._prefix = "goodwe_time_of_use";
    this._langOverride = null;
    this._lang = "en";
    this._title = null;
    this._target = "/config/integrations/integration/goodwe_tou";
    this._built = false;
  }

  setConfig(config) {
    this._config = config || {};
    this._prefix = this._config.prefix || "goodwe_time_of_use";
    this._langOverride = resolveLang(this._config.language);
    this._title = this._config.title || null;
    this._target = this._config.target || "/config/integrations/integration/goodwe_tou";
    this._built = false;
    if (this._hass) this._build();
  }

  connectedCallback() {
    this._build();
  }

  set hass(hass) {
    this._hass = hass;
    this._lang = this._resolveLang(hass);
    if (!this._built) this._build();
    else this._render();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 2;
  }

  _resolveLang(hass) {
    if (this._langOverride) return this._langOverride;
    const activity = hass && hass.states
      ? hass.states[`sensor.${this._prefix}_activity_log`]
      : null;
    const attr = activity && activity.attributes && activity.attributes.language;
    let lang = resolveLang(attr);
    if (lang) return lang;
    lang = resolveLang(hass && hass.locale && hass.locale.language);
    if (lang) return lang;
    lang = resolveLang(hass && hass.language);
    if (lang) return lang;
    return "en";
  }

  _t(key) {
    return (LANGS[this._lang] && LANGS[this._lang][key]) || LANGS.en[key] || key;
  }

  _build() {
    if (!this.shadowRoot) return;
    this.shadowRoot.innerHTML = `
      <style>${STYLES}</style>
      <ha-card>
        <button class="link" type="button">
          <span class="icon"><ha-icon icon="mdi:cog"></ha-icon></span>
          <span class="body">
            <span class="title"></span>
            <div class="desc"></div>
            <span class="action"><span class="action-text"></span><ha-icon icon="mdi:chevron-right"></ha-icon></span>
          </span>
        </button>
        <span class="version">V.${CARD_VERSION}</span>
      </ha-card>`;
    this.shadowRoot.querySelector("button.link").addEventListener("click", () => this._open());
    this._built = true;
    this._render();
  }

  _render() {
    if (!this._built || !this.shadowRoot) return;
    const root = this.shadowRoot;
    const cardTitle = normalizeCardTitle(this._title || this._t("title"));
    root.querySelector(".title").textContent = cardTitle;
    root.querySelector(".desc").textContent = this._t("description");
    root.querySelector(".action-text").textContent = this._t("action");
    root.querySelector("button.link").setAttribute("aria-label", `${cardTitle}: ${this._t("action")}`);
  }

  _open() {
    const target = this._target || "/config/integrations/integration/goodwe_tou";
    history.pushState(null, "", target);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }
}

if (!customElements.get("goodwe-tou-config-link-card")) {
  customElements.define("goodwe-tou-config-link-card", GoodweTouConfigLinkCard);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "goodwe-tou-config-link-card",
  name: "GoodWe TOU settings link",
  description: "Link card to the GoodWe TOU integration settings.",
});
