/*
 * goodwe-tou-log-card
 *
 * A read-only activity log for the Goodwe Time-Of-Use optimiser integration: every
 * modification the integration sent to the inverter, newest first, with the
 * fields that changed, the windows that were written and whether the inverter
 * confirmed it (or why it did not).
 *
 * The log itself lives in the integration (persisted across restarts) and is
 * fetched through the `goodwe_tou.get_activity` service, so the card can show
 * more entries than fit in a state attribute. It refreshes whenever the
 * activity sensor changes.
 *
 * Ships with the integration and is loaded automatically. Configure with:
 *
 *   type: custom:goodwe-tou-log-card
 *   title: Logboek                            # optional; " (Version x.y.z)" is appended
 *   prefix: goodwe_time_of_use                # optional entity-id prefix
 *   sensor: sensor.goodwe_time_of_use_activity_log   # optional, refresh trigger
 *   limit: 200                                # optional, entries fetched
 *   language: en                              # optional, overrides the language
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
const LIMIT_DEFAULT = 200;
// The inverter has no pause mode; a 1% trickle charge stands in for one.
const PAUSE_MAX_PCT = 2;

// Everything the card says, per language. The Dutch table mirrors the original
// card text exactly; the English table is the translation. A value may be a
// function when it takes an argument (a count, a percentage).
const LANGS = {
  nl: {
    title: "Logboek",
    result: "Resultaat",
    nr: "Nr",
    windowWord: "Venster",
    all: "Alles",
    ok: "Gelukt",
    error: "Mislukt",
    allWindows: "Alle",
    changes: (n) => `${n} wijzigingen`,
    changesOf: (shown, total) => `${shown} van ${total} wijzigingen`,
    emptyFiltered: "Geen wijzigingen voor deze filters.",
    emptyNone: "Nog geen wijzigingen naar de omvormer gestuurd.",
    note: (limit) => `Nieuwste ${limit} wijzigingen uit het logboek van de integratie.`,
    changeFallback: "Wijziging",
    badgeOk: (n) => (n > 1 ? `gelukt (${n}x)` : "gelukt"),
    badgeError: (n) => `${n || 1}x mislukt`,
    retrySuffix: (n) => ` \u00b7 herpoging ${n}`,
    retriesNote: (today, total) =>
      `Herpogingen vandaag: ${today} (totaal ${total})`,
    allWindowsOff: "Alle vensters uit",
    loadFailed: "Kon het logboek niet laden",
    haUnavailable: "Home Assistant is niet beschikbaar",
    downloadPdf: "PDF downloaden",
    today: "Vandaag",
    thisWeek: "Deze week",
    range: "Periode",
    cancel: "Annuleren",
    download: "Downloaden",
    charge: "laden",
    discharge: "ontladen",
    pause: "pauze",
    off: "uit",
    powerCharge: (n) => `${n}% laden`,
    powerDischarge: (n) => `+${n}% ontladen`,
    powerPause: (n) => `${Math.abs(n)}% pauze`,
    powerOff: "0% uit",
    ecoMode: "ECO-modus",
    eco: "ECO",
    general: "algemeen",
    dayLabels: {
      mon: "ma",
      tue: "di",
      wed: "wo",
      thu: "do",
      fri: "vr",
      sat: "za",
      sun: "zo",
    },
    noDays: "geen",
    everyDay: "elke dag",
    weekdays: "ma\u2013vr",
    weekend: "za\u2013zo",
    history: "Historie",
    invoice: "Facturen",
    from: "Van",
    to: "Tot",
    close: "Sluiten",
    loading: "Laden...",
    okButton: "OK",
    actions: {
      apply: "Toegepast",
      set_windows: "Plan toegepast",
      cheapest_hours: "Optimale prijzen",
      auto_replan: "Automatisch herberekend",
      window_time: "Tijd gewijzigd",
      window_power: "Vermogen gewijzigd",
      window_days: "Dagen gewijzigd",
      eco: "ECO-modus",
      mode: "Auto/ECO of override",
      manual_mode: "Handmatig laden/ontladen",
      user_override: "Gebruikersopmerking",
      ui_error: "UI-fout",
    },
  },
  en: {
    title: "Log",
    result: "Result",
    nr: "No.",
    windowWord: "Window",
    all: "All",
    ok: "Succeeded",
    error: "Failed",
    allWindows: "All",
    changes: (n) => `${n} changes`,
    changesOf: (shown, total) => `${shown} of ${total} changes`,
    emptyFiltered: "No changes for these filters.",
    emptyNone: "No changes sent to the inverter yet.",
    note: (limit) => `Newest ${limit} changes from the integration's log.`,
    changeFallback: "Change",
    badgeOk: (n) => (n > 1 ? `succeeded (${n}x)` : "succeeded"),
    badgeError: (n) => `${n || 1}x failed`,
    retrySuffix: (n) => ` \u00b7 retry ${n}`,
    retriesNote: (today, total) =>
      `Retries today: ${today} (total ${total})`,
    allWindowsOff: "All windows off",
    loadFailed: "Could not load the log",
    haUnavailable: "Home Assistant is not available",
    downloadPdf: "Download PDF",
    today: "Today",
    thisWeek: "This week",
    range: "Range",
    cancel: "Cancel",
    download: "Download",
    charge: "charge",
    discharge: "discharge",
    pause: "pause",
    off: "off",
    powerCharge: (n) => `${n}% charging`,
    powerDischarge: (n) => `+${n}% discharging`,
    powerPause: (n) => `${Math.abs(n)}% pause`,
    powerOff: "0% off",
    ecoMode: "ECO mode",
    eco: "ECO",
    general: "general",
    dayLabels: {
      mon: "Mon",
      tue: "Tue",
      wed: "Wed",
      thu: "Thu",
      fri: "Fri",
      sat: "Sat",
      sun: "Sun",
    },
    noDays: "none",
    everyDay: "every day",
    weekdays: "Mon\u2013Fri",
    weekend: "Sat\u2013Sun",
    history: "History",
    invoice: "Invoices",
    from: "From",
    to: "To",
    close: "Close",
    loading: "Loading...",
    okButton: "OK",
    actions: {
      apply: "Applied",
      set_windows: "Plan applied",
      cheapest_hours: "Cheapest hours",
      auto_replan: "Automatically re-planned",
      window_time: "Time changed",
      window_power: "Power changed",
      window_days: "Days changed",
      eco: "ECO mode",
      mode: "Auto/ECO or override",
      manual_mode: "Manual charge/discharge",
      user_override: "User remark",
      ui_error: "UI error",
    },
  },
  de: {
    title: "Protokoll",
    result: "Ergebnis",
    nr: "Nr.",
    windowWord: "Fenster",
    all: "Alle",
    ok: "Erfolgreich",
    error: "Fehlgeschlagen",
    allWindows: "Alle",
    changes: (n) => `${n} Änderungen`,
    changesOf: (shown, total) => `${shown} von ${total} Änderungen`,
    emptyFiltered: "Keine Änderungen für diese Filter.",
    emptyNone: "Noch keine Änderungen an den Wechselrichter gesendet.",
    note: (limit) => `Neueste ${limit} Änderungen aus dem Protokoll der Integration.`,
    changeFallback: "Änderung",
    badgeOk: (n) => (n > 1 ? `erfolgreich (${n}x)` : "erfolgreich"),
    badgeError: (n) => `${n || 1}x fehlgeschlagen`,
    retrySuffix: (n) => ` · Wiederholung ${n}`,
    retriesNote: (today, total) =>
      `Wiederholungen heute: ${today} (gesamt ${total})`,
    allWindowsOff: "Alle Fenster aus",
    loadFailed: "Protokoll konnte nicht geladen werden",
    haUnavailable: "Home Assistant ist nicht verfügbar",
    downloadPdf: "PDF herunterladen",
    today: "Heute",
    thisWeek: "Diese Woche",
    range: "Zeitraum",
    cancel: "Abbrechen",
    download: "Herunterladen",
    charge: "laden",
    discharge: "entladen",
    pause: "Standby",
    off: "aus",
    powerCharge: (n) => `${n}% laden`,
    powerDischarge: (n) => `+${n}% entladen`,
    powerPause: (n) => `${Math.abs(n)}% Standby`,
    powerOff: "0% aus",
    ecoMode: "ECO-Modus",
    eco: "ECO",
    general: "Allgemein",
    dayLabels: {
      mon: "Mo",
      tue: "Di",
      wed: "Mi",
      thu: "Do",
      fri: "Fr",
      sat: "Sa",
      sun: "So",
    },
    noDays: "keine",
    everyDay: "jeden Tag",
    weekdays: "Mo\u2013Fr",
    weekend: "Sa\u2013So",
    history: "Verlauf",
    invoice: "Rechnungen",
    from: "Von",
    to: "Bis",
    close: "Schließen",
    loading: "Lädt...",
    okButton: "OK",
    actions: {
      apply: "Angewendet",
      set_windows: "Plan angewendet",
      cheapest_hours: "Günstigste Stunden",
      auto_replan: "Automatisch neu geplant",
      window_time: "Zeit geändert",
      window_power: "Leistung geändert",
      window_days: "Tage geändert",
      eco: "ECO-Modus",
      mode: "Auto/ECO oder Übersteuerung",
      manual_mode: "Manuelles Laden/Entladen",
      user_override: "Benutzerbemerkung",
      ui_error: "UI-Fehler",
    },
  }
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

const pad = (value) => String(value).padStart(2, "0");
const escapeHtml = (value) =>
  String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

const formatTime = (iso, lang = "nl") => {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return String(iso || "");
  const locale = lang === "en" ? "en-GB" : "nl-NL";
  const d = date.toLocaleDateString(locale, {
    weekday: "long", year: "numeric", month: "long", day: "numeric",
  });
  const t = date.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", hour12: false });
  return `${d} ${t}`;
};

const touchesWindow = (entry, number) => {
  const prefix = `window_${number}_`;
  if ((entry.changes || []).some((c) => String(c.field || "").startsWith(prefix))) {
    return true;
  }
  return (entry.windows || []).some((w) => Number(w.n) === number);
};

const STYLES = `
  :host { display: block; user-select: text; -webkit-user-select: text; }
  ha-card { padding: 16px 18px; user-select: text; -webkit-user-select: text; }
  .head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 14px; gap: 8px; }
  .title { font-size: 1.15rem; font-weight: 650; color: var(--primary-text-color); letter-spacing: .01em; }
  .count { font-size: .8rem; color: var(--secondary-text-color); background: var(--secondary-background-color); padding: 2px 10px; border-radius: 999px; }

  .filters { display: flex; flex-wrap: wrap; gap: 12px 18px; margin-bottom: 14px; padding-bottom: 12px; border-bottom: 1px solid var(--divider-color); }
  .filter { display: flex; align-items: center; gap: 8px; }
  .filter .flabel { font-size: .72rem; text-transform: uppercase; letter-spacing: .05em; color: var(--secondary-text-color); font-weight: 600; }
  .seg { display: inline-flex; border: 1px solid var(--divider-color); border-radius: 10px; overflow: hidden; background: var(--card-background-color); }
  .seg button { border: none; background: transparent; color: var(--secondary-text-color); font: inherit; font-size: .8rem; padding: 5px 11px; cursor: pointer; transition: background .15s, color .15s; }
  .seg button + button { border-left: 1px solid var(--divider-color); }
  .seg button:hover { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .seg button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 600; }

  .list { display: flex; flex-direction: column; gap: 10px; max-height: 840px; overflow-y: auto; user-select: text; -webkit-user-select: text; padding-right: 2px; }
  .entry { border: 1px solid var(--divider-color); border-left: 4px solid var(--secondary-text-color); border-radius: 12px; padding: 12px 14px; background: linear-gradient(180deg, color-mix(in srgb, var(--card-background-color) 96%, var(--secondary-background-color)) 0%, var(--card-background-color) 100%); user-select: text; -webkit-user-select: text; cursor: text; box-shadow: 0 1px 2px rgba(0,0,0,.03); }
  .entry.ok { border-left-color: #22a06b; }
  .entry.error { border-left-color: #d64545; }
  .erow { display: flex; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
  .etime { font-variant-numeric: tabular-nums; font-size: .82rem; color: var(--secondary-text-color); flex: 0 0 100%; min-width: 0; padding-top: 0; white-space: normal; }
  .eaction { font-size: 1rem; font-weight: 650; color: var(--primary-text-color); line-height: 1.3; }
  .eretry { font-weight: 500; font-size: .82rem; color: #b26a00; margin-left: 4px; }
  .ebadge { margin-left: auto; font-size: .72rem; font-weight: 600; padding: 3px 10px; border-radius: 999px; user-select: none; white-space: nowrap; letter-spacing: .01em; }
  .ebadge.ok { background: rgba(34,160,107,.14); color: #1a7f55; }
  .ebadge.error { background: rgba(214,69,69,.14); color: #c62828; }
  .changes { margin-top: 8px; display: flex; flex-direction: column; gap: 4px; padding: 8px 10px; background: color-mix(in srgb, var(--secondary-background-color) 55%, transparent); border-radius: 8px; }
  .change { font-size: .88rem; color: var(--secondary-text-color); line-height: 1.45; }
  .change .f { color: var(--primary-text-color); font-weight: 600; }
  .change .act { color: var(--primary-text-color); font-weight: 600; }
  .change .old { text-decoration: line-through; opacity: .65; }
  .change .arrow { margin: 0 5px; color: var(--secondary-text-color); opacity: .8; }
  .change .new { color: var(--primary-color); font-weight: 650; }
  .wins { margin-top: 8px; display: flex; flex-wrap: wrap; gap: 6px; }
  .win { font-size: .82rem; color: var(--primary-text-color); font-variant-numeric: tabular-nums; background: color-mix(in srgb, var(--primary-color) 8%, var(--secondary-background-color)); border: 1px solid color-mix(in srgb, var(--primary-color) 18%, var(--divider-color)); padding: 3px 10px; border-radius: 999px; }
  .win .wlabel { color: var(--primary-text-color); font-weight: 650; }
  .wins.schedule { flex-direction: column; gap: 0; border: 1px solid var(--divider-color); border-radius: 10px; overflow: hidden; background: color-mix(in srgb, var(--secondary-background-color) 35%, transparent); }
  .win.slot { display: grid; grid-template-columns: 110px minmax(120px,1fr) minmax(90px,1fr) auto; gap: 10px; align-items: center; padding: 8px 10px; border-radius: 0; border: none; border-bottom: 1px solid var(--divider-color); background: transparent; font-size: .86rem; }
  .win.slot:last-child { border-bottom: none; }
  .win.slot.off { display: block; color: var(--secondary-text-color); }
  .slot-time { font-weight: 650; font-variant-numeric: tabular-nums; color: var(--primary-text-color); }
  .slot-action { color: var(--primary-text-color); }
  .slot-days { color: var(--secondary-text-color); }
  .slot-n { color: var(--secondary-text-color); font-size: .78rem; text-align: right; }
  .reason { margin-top: 8px; font-size: .92rem; line-height: 1.55; white-space: pre-line; color: var(--primary-text-color); background: color-mix(in srgb, var(--secondary-background-color) 70%, transparent); border-left: 3px solid color-mix(in srgb, var(--primary-color) 35%, var(--divider-color)); border-radius: 0 8px 8px 0; padding: 10px 12px; user-select: text; -webkit-user-select: text; }
  .error-text { margin-top: 8px; font-size: .84rem; color: var(--error-color, #d32f2f); background: rgba(214,69,69,.08); border-radius: 8px; padding: 7px 10px; }
  .empty { font-size: .92rem; color: var(--secondary-text-color); padding: 24px 0; text-align: center; }
  .note { font-size: .8rem; color: var(--secondary-text-color); margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--divider-color); }
  .retry { display: none; margin-bottom: 12px; font-size: .8rem; color: #8a5700; background: rgba(255,152,0,.12); border: 1px solid rgba(255,152,0,.28); border-radius: 10px; padding: 8px 12px; }
  .retry.on { display: block; }
`;

class GoodweTouLogCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = {};
    this._built = false;
    this._entries = [];
    this._signal = undefined;
    this._result = "all";
    this._window = 0;
    this._error = "";
    this._lang = "en";
    this._langOverride = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._prefix = this._config.prefix || PREFIX_DEFAULT;
    this._langOverride = this._config.language || null;
    this._title = this._config.title || null;
    this._sensor = this._config.sensor || `sensor.${this._prefix}_activity_log`;
    this._limit =
      Number(this._config.limit) > 0 ? Number(this._config.limit) : LIMIT_DEFAULT;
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
    this._refreshIfChanged();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 10;
  }

  // -- language ----------------------------------------------------------

  // Card `language:` override, else the language the integration speaks (on the
  // activity sensor), else Home Assistant's own language, else Dutch.
  _resolveLang(hass) {
    if (this._langOverride) return resolveLangCode(this._langOverride);
    const activity = hass && hass.states ? hass.states[this._sensor] : undefined;
    const attr = activity && activity.attributes && activity.attributes.language;
    if (attr) return resolveLangCode(attr);
    const locale = hass && hass.locale && hass.locale.language;
    if (locale) return resolveLangCode(locale);
    return "en";
  }

  _t(key, ...args) {
    const table = LANGS[this._lang] || LANGS.en;
    const value = table[key];
    return typeof value === "function" ? value(...args) : value;
  }

  // -- formatting --------------------------------------------------------

  _formatPower(value) {
    const n = Number(value) || 0;
    if (n < 0 && -n <= PAUSE_MAX_PCT) return this._t("powerPause", n);
    if (n < 0) return this._t("powerCharge", n);
    if (n > 0) return this._t("powerDischarge", n);
    return this._t("powerOff");
  }

  _formatAction(value) {
    const n = Number(value) || 0;
    if (n < 0 && -n <= PAUSE_MAX_PCT) return this._t("pause");
    if (n < 0) return this._t("charge");
    if (n > 0) return this._t("discharge");
    return this._t("off");
  }

  _formatDays(text) {
    const value = String(text || "").toLowerCase().trim();
    if (!value || value === "none" || value === "off") return this._t("noDays");
    if (value.includes("all") || value.includes("every")) return this._t("everyDay");
    if (value.includes("weekday")) return this._t("weekdays");
    if (value.includes("weekend")) return this._t("weekend");
    const labels = this._t("dayLabels");
    const parts = value.split(/[,\s]+/).filter(Boolean);
    if (parts.length && parts.every((part) => labels[part])) {
      return parts.map((part) => labels[part]).join(", ");
    }
    return String(text);
  }

  _fieldLabel(field) {
    if (field === "eco_mode") return this._t("ecoMode");
    return String(field || "");
  }

  _formatValue(field, value) {
    if (value === null || value === undefined) return "\u2013";
    if (/_power$/.test(field)) return this._formatPower(value);
    if (/_days$/.test(field)) return this._formatDays(value);
    if (field === "eco_mode") {
      if (value === "eco") return this._t("eco");
      if (value === "general") return this._t("general");
    }
    return String(value);
  }

  // -- construction ------------------------------------------------------

  _build() {
    if (!this._hass || !this.shadowRoot) return;
    const root = this.shadowRoot;
    root.innerHTML = `
      <style>${STYLES}
  .head-actions { margin-left: auto; display: inline-flex; align-items: center; gap: 8px; }
  .dl-btn { width: 30px; height: 30px; padding: 0; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--secondary-text-color); display: inline-flex; align-items: center; justify-content: center; cursor: pointer; font: inherit; }
  .dl-btn:hover { color: var(--primary-color); border-color: var(--primary-color); background: var(--secondary-background-color); }
  .dl-btn ha-icon { --mdc-icon-size: 18px; }
  .dl-dlg { display:none; position:absolute; right:16px; top:56px; z-index:5; background:var(--card-background-color); border:1px solid var(--divider-color); border-radius:12px; padding:14px; box-shadow:0 8px 24px rgba(0,0,0,.18); min-width:280px; }
  .dl-dlg.on { display:block; }
  .dl-dlg h3 { margin:0 0 10px; font-size:.95rem; color:var(--primary-text-color); }
  .dl-dlg label { display:flex; gap:8px; align-items:center; margin:6px 0; font-size:.9rem; color:var(--primary-text-color); }
  .dl-dlg .range { display:none; gap:8px; margin:8px 0 4px 24px; align-items:center; }
  .dl-dlg .range.on { display:flex; }
  .dl-dlg input[type=date] { font:inherit; font-size:.85rem; padding:4px 6px; border:1px solid var(--divider-color); border-radius:6px; background:var(--card-background-color); color:var(--primary-text-color); }
  .dl-dlg .actions { display:flex; justify-content:flex-end; gap:8px; margin-top:12px; }
  .dl-dlg button { font:inherit; font-size:.85rem; padding:6px 12px; border-radius:8px; border:1px solid var(--divider-color); background:var(--card-background-color); color:var(--primary-text-color); cursor:pointer; }
  .dl-dlg button.primary { background:var(--primary-color); color:var(--text-primary-color,#fff); border-color:var(--primary-color); }
  ha-card { position: relative; }
</style>
      <ha-card>
        <div class="head">
          <div class="title"></div>
          <div class="head-actions">
            <button class="dl-btn" id="decisionBtn" type="button" title="${escapeHtml(this._t("history"))}" aria-label="${escapeHtml(this._t("history"))}" style="width:auto;padding:8px 12px;gap:6px;display:inline-flex;align-items:center"><ha-icon icon="mdi:head-question-outline"></ha-icon><span id="decisionBtnLabel">${escapeHtml(this._t("history"))}</span></button>
            <button class="dl-btn" id="invoiceBtn" type="button" title="${escapeHtml(this._t("invoice"))}" aria-label="${escapeHtml(this._t("invoice"))}" style="width:auto;padding:8px 12px;gap:6px;display:inline-flex;align-items:center"><ha-icon icon="mdi:receipt-text-outline"></ha-icon><span id="invoiceBtnLabel">${escapeHtml(this._t("invoice"))}</span></button>
            <button class="dl-btn" id="dlpdf" type="button" title="${escapeHtml(this._t("downloadPdf"))}" aria-label="${escapeHtml(this._t("downloadPdf"))}" style="width:auto;padding:8px 12px;gap:6px;display:inline-flex;align-items:center"><ha-icon icon="mdi:download"></ha-icon><span id="dlpdfLabel">${escapeHtml(this._t("downloadPdf"))}</span></button>
            <div class="count" id="count"></div>
          </div>
        </div>
        <div class="filters">
          <div class="filter">
            <span class="flabel">${this._t("result")}</span>
            <span class="seg" id="resultseg"></span>
          </div>
          <div class="filter">
            <span class="flabel">${this._t("nr")}</span>
            <span class="seg" id="windowseg"></span>
          </div>
        </div>
        <div class="retry" id="retry"></div>
        <div class="list" id="list"></div>
        <div class="note" id="note"></div>
        <div class="dl-dlg" id="dldlg">
          <h3>${this._t("downloadPdf")}</h3>
          <label><input type="radio" name="dlrange" value="all" checked> ${this._t("all")}</label>
          <label><input type="radio" name="dlrange" value="today"> ${this._t("today")}</label>
          <label><input type="radio" name="dlrange" value="week"> ${this._t("thisWeek")}</label>
          <label><input type="radio" name="dlrange" value="range"> ${this._t("range")}</label>
          <div class="range" id="dlrange"><input type="date" id="dlfrom"><span>–</span><input type="date" id="dlto"></div>
          <div class="actions"><button type="button" id="dlcancel">${this._t("cancel")}</button><button type="button" class="primary" id="dlgo">${this._t("download")}</button></div>
        </div>
        <div id="invoice-modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;align-items:center;justify-content:center;">
          <div style="background:var(--card-background-color,#fff);color:var(--primary-text-color,#111);width:min(1100px,96vw);max-height:92vh;overflow:auto;border-radius:12px;padding:16px;box-shadow:0 8px 30px rgba(0,0,0,.35);font-size:13px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
              <h3 style="margin:0" id="invoiceTitle">${escapeHtml(this._t("invoice"))}</h3>
              <div style="display:flex;gap:8px;align-items:center;"><select id="invoice-month"></select><button id="invoice-close" class="dl-btn" style="width:auto;padding:6px 10px">${this._t("cancel")}</button></div>
            </div>
            <div id="invoice-body">${escapeHtml(this._t("loading"))}</div>
          </div>
        </div>
        <div id="decision-modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;align-items:center;justify-content:center;">
          <div style="background:var(--card-background-color,#fff);color:var(--primary-text-color,#111);width:min(1100px,96vw);max-height:92vh;overflow:auto;border-radius:12px;padding:16px;box-shadow:0 8px 30px rgba(0,0,0,.35);font-size:13px;">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
              <h3 style="margin:0" id="decisionTitle">${escapeHtml(this._t("history"))}</h3>
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <label>${this._t("from")} <input type="date" id="decision-from" style="padding:6px 8px;border-radius:6px;border:1px solid var(--divider-color);background:var(--card-background-color);color:inherit"></label>
                <label>${this._t("to")} <input type="date" id="decision-to" style="padding:6px 8px;border-radius:6px;border:1px solid var(--divider-color);background:var(--card-background-color);color:inherit"></label>
                <button id="decision-refresh" class="dl-btn" style="width:auto;padding:6px 10px">${escapeHtml(this._t("okButton"))}</button>
                <button id="decision-close" class="dl-btn" style="width:auto;padding:6px 10px">${this._t("close")}</button>
              </div>
            </div>
            <div id="disk-body"></div>
            <hr style="border:none;border-top:1px solid var(--divider-color);margin:14px 0">
            <div id="decision-body">${escapeHtml(this._t("loading"))}</div>
          </div>
        </div>
      </ha-card>
    `;
    root.querySelector(".title").textContent = `${
      normalizeCardTitle(this._title || this._t("title"))
    } (V.${CARD_VERSION})`;
    this._countEl = root.querySelector("#count");
    this._listEl = root.querySelector("#list");
    this._noteEl = root.querySelector("#note");
    this._retryEl = root.querySelector("#retry");
    this._dlBtn = root.querySelector("#dlpdf");
    this._dlDlg = root.querySelector("#dldlg");
    this._dlRange = root.querySelector("#dlrange");
    const radios = () => Array.from(root.querySelectorAll('input[name="dlrange"]'));
    const selectedRange = () => { const r = radios().find(x => x.checked); return r ? r.value : 'all'; };
    const syncRange = () => { if (this._dlRange) this._dlRange.classList.toggle('on', selectedRange() === 'range'); };
    radios().forEach(r => r.addEventListener('change', syncRange));
    if (this._dlBtn) this._dlBtn.addEventListener("click", () => { if (this._dlDlg) { this._dlDlg.classList.toggle('on'); syncRange(); } });
    const dlCancel = root.querySelector('#dlcancel');
    if (dlCancel) dlCancel.addEventListener('click', () => { if (this._dlDlg) this._dlDlg.classList.remove('on'); });
    const dlGo = root.querySelector('#dlgo');
    if (dlGo) dlGo.addEventListener('click', () => {
      const mode = selectedRange();
      const from = root.querySelector('#dlfrom')?.value || '';
      const to = root.querySelector('#dlto')?.value || '';
      if (this._dlDlg) this._dlDlg.classList.remove('on');
      this._downloadPdf({ mode, from, to });
    });

    const resultSeg = root.querySelector("#resultseg");
    this._resultBtns = [];
    for (const [value, label] of [
      ["all", this._t("all")],
      ["ok", this._t("ok")],
      ["error", this._t("error")],
    ]) {
      const button = document.createElement("button");
      button.textContent = label;
      button.dataset.value = value;
      button.addEventListener("click", () => {
        this._result = value;
        this._render();
      });
      resultSeg.appendChild(button);
      this._resultBtns.push(button);
    }

    const windowSeg = root.querySelector("#windowseg");
    this._windowBtns = [];
    for (const value of [0, 1, 2, 3, 4]) {
      const button = document.createElement("button");
      button.textContent = value === 0 ? this._t("allWindows") : String(value);
      button.dataset.value = String(value);
      button.addEventListener("click", () => {
        this._window = value;
        this._render();
      });
      windowSeg.appendChild(button);
      this._windowBtns.push(button);
    }

    root.querySelector('#invoiceBtn').addEventListener('click', () => this._showInvoice());
    root.querySelector('#decisionBtn').addEventListener('click', () => this._showDecisions());
    const invLabel = root.querySelector('#invoiceBtnLabel');
    const dlLabel = root.querySelector('#dlpdfLabel');
    const decLabel = root.querySelector('#decisionBtnLabel');
    const invTxt = this._t("invoice");
    const decTxt = this._t("history");
    const dlTxt = this._t("downloadPdf");
    if (invLabel) invLabel.textContent = invTxt;
    if (decLabel) decLabel.textContent = decTxt;
    if (dlLabel) dlLabel.textContent = dlTxt;
    const invBtn = root.querySelector('#invoiceBtn');
    if (invBtn) { invBtn.title = invTxt; invBtn.setAttribute('aria-label', invTxt); }
    const decBtn = root.querySelector('#decisionBtn');
    if (decBtn) { decBtn.title = decTxt; decBtn.setAttribute('aria-label', decTxt); }
    const dlBtn = root.querySelector('#dlpdf');
    if (dlBtn) { dlBtn.title = dlTxt; dlBtn.setAttribute('aria-label', dlTxt); }
    const invTitle = root.querySelector('#invoiceTitle');
    if (invTitle) invTitle.textContent = invTxt;
    const decTitle = root.querySelector('#decisionTitle');
    if (decTitle) decTitle.textContent = decTxt;
    const invModal = root.querySelector('#invoice-modal');
    invModal.addEventListener('click', (e) => { if (e.target === invModal) invModal.style.display = 'none'; });
    root.querySelector('#invoice-close').addEventListener('click', () => { invModal.style.display = 'none'; });
    root.querySelector('#invoice-month').addEventListener('change', (e) => this._renderInvoice(e.target.value));
    const decModal = root.querySelector('#decision-modal');
    decModal.addEventListener('click', (e) => { if (e.target === decModal) decModal.style.display = 'none'; });
    root.querySelector('#decision-close').addEventListener('click', () => { decModal.style.display = 'none'; });
    const decRun = (reset=true) => { if (reset) this._decLimit = 10; this._renderDecisions(root.querySelector('#decision-from').value, root.querySelector('#decision-to').value); };
    root.querySelector('#decision-refresh').addEventListener('click', () => decRun(true));
    root.querySelector('#decision-from').addEventListener('change', () => decRun(true));
    root.querySelector('#decision-to').addEventListener('change', () => decRun(true));

    this._built = true;
    this._render();
  }

  // -- data --------------------------------------------------------------

  _refreshIfChanged() {
    const state = this._hass ? this._hass.states[this._sensor] : undefined;
    const signal = state ? state.last_updated : null;
    if (signal !== this._signal || this._signal === undefined) {
      this._signal = signal;
      this._fetch();
    }
  }

  async _fetch() {
    if (!this._hass) return;
    try {
      const response = await this._callServiceWithResponse(
        "goodwe_tou",
        "get_activity",
        { limit: this._limit }
      );
      this._entries = ((response && response.entries) || [])
        .slice()
        .sort((a, b) => String(b?.time || '').localeCompare(String(a?.time || '')));
      this._error = "";
    } catch (err) {
      this._entries = [];
      this._error = (err && err.message) || this._t("loadFailed");
    }
    this._render();
  }

  async _showDecisions() {
    const root = this.shadowRoot;
    const modal = root.getElementById('decision-modal');
    const from = root.getElementById('decision-from');
    const to = root.getElementById('decision-to');
    const today = new Date().toISOString().slice(0,10);
    if (!to.value) to.value = today;
    if (!from.value) from.value = today;
    this._decLimit = 10;
    modal.style.display = 'flex';
    await this._renderDecisions(from.value, to.value);
    await this._renderDisk();
  }

  async _renderDecisions(fromDay, toDay) {
    const root = this.shadowRoot;
    const body = root.getElementById('decision-body');
    body.textContent = 'Laden...';
    try {
      const from = fromDay || toDay || new Date().toISOString().slice(0,10);
      const to = toDay || fromDay || from;
      const actRes = await this._callServiceWithResponse('goodwe_tou', 'get_activity', { start: from, end: to, limit: 1000 });
      const esc = (v) => String(v ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
      const fmt = (v) => String(v ?? '').trim();
      const sentHtml = (v) => {
        const parts = fmt(v).split(/(?<=\.)\s+(?=[A-ZÀ-ÖØ-Þ(0-9])/).map(s => s.trim()).filter(Boolean);
        if (!parts.length) return '';
        return parts.map(p => `<div style="margin:2px 0">${esc(p)}</div>`).join('');
      };
      const bodyFor = (e) => {
        const notes = (e.notes || []).map(sentHtml).filter(Boolean).join('');
        const reason = sentHtml(e.reason || '');
        const err = sentHtml(e.error || '');
        const showReason = reason && fmt(e.action || '') !== 'plan_reason';
        return `${notes ? `<div style="margin-bottom:8px">${notes}</div>` : ''}${showReason ? `<div style="margin:2px 0;color:var(--secondary-text-color)">${reason}</div>` : ''}${err ? `<div style="margin:2px 0;color:var(--error-color,#d32f2f)">${err}</div>` : ''}`;
      };
      const all = ((actRes && actRes.entries) || [])
        .map((e) => {
          const body = bodyFor(e);
          if (!body) return null;
          const when = esc(String(e.time||'').replace('T',' ').slice(0,19));
          const action = fmt(e.action || '');
          const summary = action === 'plan_reason' ? fmt(e.reason || '') : action;
          return { title: summary ? `${when} — ${esc(summary)}` : when, body };
        })
        .filter(Boolean)
        .slice(0, 100); // hard cap
      const limit = Math.min(100, Math.max(10, Number(this._decLimit || 10)));
      const entries = all.slice(0, limit);
      const decisions = entries.length ? entries.map((it,i)=>`
        <details ${i===0?'open':''} style="margin:8px 0;padding:8px;border:1px solid var(--divider-color);border-radius:8px">
          <summary style="cursor:pointer;font-weight:600">${it.title}</summary>
          <div style="margin-top:8px">${it.body || '-'}</div>
        </details>`).join('') : `<div>${esc(window.goodweTouText ? window.goodweTouText('no_decisions_for_day', this._hass, 'Geen beslissingen opgeslagen voor deze dag.') : 'Geen beslissingen opgeslagen voor deze dag.')}</div>`;

      const atCap = limit >= 100 && all.length >= 100;
      const pager = all.length > 10 ? `
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 8px 0">
          <span style="color:var(--secondary-text-color);font-size:.85rem">${entries.length}/${Math.min(all.length,100)}</span>
          ${limit > 10 ? `<button id="dec-less" class="dl-btn" style="width:auto;padding:4px 10px">-10</button>` : ''}
          ${(all.length > entries.length && limit < 100) ? `<button id="dec-more" class="dl-btn" style="width:auto;padding:4px 10px">${esc(window.goodweTouText?window.goodweTouText('more',this._hass,'More'):'More')} +10</button>` : ''}
          ${atCap ? `<span style="color:var(--secondary-text-color);font-size:.85rem">${esc(window.goodweTouText?window.goodweTouText('more_log_files',this._hass,'More: check log files on disk'):'More: check log files on disk')}</span>` : ''}
        </div>` : '';

      const moreBottom = atCap
        ? `<div style="margin-top:8px;color:var(--secondary-text-color)">${esc(window.goodweTouText?window.goodweTouText('more_log_files',this._hass,'More: check log files on disk'):'More: check log files on disk')}</div>`
        : (all.length > entries.length
          ? `<button id="more-decisions" class="dl-btn" style="width:auto;padding:6px 10px;margin-top:8px">${esc(window.goodweTouText?window.goodweTouText('more',this._hass,'More'):'More')} +10</button>`
          : '');

      body.innerHTML = pager + decisions + moreBottom;
      const rerender = async (newLimit) => { this._decLimit = Math.min(100, Math.max(10, newLimit)); await this._renderDecisions(from, to); };
      const moreDecBtn = body.querySelector('#more-decisions');
      if (moreDecBtn) moreDecBtn.addEventListener('click', () => rerender(limit + 10));
      const topMore = body.querySelector('#dec-more');
      if (topMore) topMore.addEventListener('click', () => rerender(limit + 10));
      const topLess = body.querySelector('#dec-less');
      if (topLess) topLess.addEventListener('click', () => rerender(limit - 10));
    } catch (e) {
      body.textContent = String(e && e.message || e);
    }
  }

  async _renderDisk() {
    const root = this.shadowRoot;
    const box = root.getElementById('disk-body');
    box.textContent = '...';
    try {
      const r = await this._callServiceWithResponse('goodwe_tou', 'get_log_files', {});
      const files = ((r && r.files) || [])
        .slice()
        .sort((a, b) => String(b?.day || b?.name || '').localeCompare(String(a?.day || a?.name || '')));
      const freePct = r ? r.disk_free_pct : null;
      const low = typeof freePct === 'number' && freePct < 20;
      const warn = low ? `<div style="padding:8px 10px;border-radius:8px;background:rgba(220,38,38,.12);color:var(--error-color,#dc2626);margin-bottom:8px"><b>${window.goodweTouText?window.goodweTouText('disk_space_low',this._hass,'Weinig schijfruimte'):'Weinig schijfruimte'}</b>: ${freePct}% vrij (${((r.disk_free_bytes||0)/1073741824).toFixed(2)} GB)</div>` : `<div style="margin-bottom:8px;color:var(--secondary-text-color)">${window.goodweTouText?window.goodweTouText('disk_space',this._hass,'Schijfruimte'):'Schijfruimte'}: ${freePct ?? '?'}% vrij</div>`;
      const options = [
        ['last_week', window.goodweTouText?window.goodweTouText('last_week',this._hass,'Laatste week'):'Laatste week'],
        ['last_month', window.goodweTouText?window.goodweTouText('last_month',this._hass,'Laatste maand'):'Laatste maand'],
        ['last_quarter', window.goodweTouText?window.goodweTouText('last_quarter',this._hass,'Laatste kwartaal'):'Laatste kwartaal'],
        ['last_year', window.goodweTouText?window.goodweTouText('last_year',this._hass,'Laatste jaar'):'Laatste jaar'],
      ];
      const delKb = (r && r.delete_kb) || {};
      const fmtKb = (bytes) => `${(Number(bytes||0)/1024).toFixed(1)} kB`;
      const opts = options.map(([v,l])=>`<option value="${v}">${l} (${window.goodweTouText?window.goodweTouText('deleted',this._hass,'Verwijderd'):'Verwijderd'} ${Number(delKb[v]||0).toFixed(1)} kB)</option>`).join('');
      const deletedList = (this._lastDeletedLogs || []).map(f=>`<li>${f.name || ''}${f.size_bytes!=null?` (${fmtKb(f.size_bytes)})`:''}</li>`).join('');
      const deletedHtml = deletedList ? `<div style="margin-top:8px"><b>${window.goodweTouText?window.goodweTouText('deleted',this._hass,'Verwijderd'):'Verwijderd'}</b><ul style="margin:6px 0 0 18px;padding:0">${deletedList}</ul></div>` : '';
      box.innerHTML = `${warn}
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <label>${window.goodweTouText?window.goodweTouText('keep_last',this._hass,'Bewaar'):'Bewaar'} <select id="keep-logs" style="padding:6px 8px;border-radius:6px">${opts}</select></label>
          <button id="cleanup-logs" style="padding:6px 10px;border-radius:6px;border:1px solid var(--divider-color);background:transparent;color:inherit;cursor:pointer">${window.goodweTouText?window.goodweTouText('delete_old_logs',this._hass,'Oude logbestanden verwijderen'):'Oude logbestanden verwijderen'}</button>
          <span id="cleanup-msg" style="color:var(--secondary-text-color)"></span>
        </div>
        ${deletedHtml}`;
      box.querySelector('#cleanup-logs').addEventListener('click', async () => {
        const keep = box.querySelector('#keep-logs').value;
        const res = await this._callServiceWithResponse('goodwe_tou', 'cleanup_log_files', { keep });
        this._lastDeletedLogs = (res && res.deleted) || [];
        box.querySelector('#cleanup-msg').textContent = `${window.goodweTouText?window.goodweTouText('deleted',this._hass,'Verwijderd'):'Verwijderd'}: ${(res&&res.deleted_count)||0}`;
        await this._renderDisk();
      });
    } catch (e) {
      box.textContent = String(e && e.message || e);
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

  async _showInvoice() {
    const root = this.shadowRoot;
    const modal = root.querySelector('#invoice-modal');
    const title = modal.querySelector('h3');
    if (title) title.textContent = (window.goodweTouText ? window.goodweTouText('invoices_approx', this._hass, 'Invoices (approximation)') : 'Invoices (approximation)');
    modal.style.display = 'flex';
    await this._renderInvoice();
  }

  async _renderInvoice(month) {
    const root = this.shadowRoot;
    const body = root.querySelector('#invoice-body');
    const sel = root.querySelector('#invoice-month');
    body.textContent = 'Loading...';
    try {
      const data = await this._callServiceWithResponse('goodwe_tou', 'get_invoice', month ? {month} : {});
      const d = (data && data.response) ? data.response : (data || {});
      const months = (d.months || []).slice().sort().reverse();
      const cur = d.month || month || (months[0] || '');
      if (sel.options.length !== months.length) {
        sel.innerHTML = months.map(m => `<option value="${m}" ${m===cur?'selected':''}>${m}</option>`).join('');
      }
      if (cur) sel.value = cur;

      const nl = (window.goodweTouLang ? window.goodweTouLang(this._hass) : 'en') === 'nl';
      const t = (k, n, e) => nl ? n : e;
      const fmtE = (v) => { const n = Number(v); return Number.isFinite(n) ? `€ ${n.toFixed(2)}` : (v ?? ''); };
      const fmtP = (v) => { const n = Number(v); return Number.isFinite(n) ? `${(n*100).toFixed(2).replace('.', ',')} ct/kWh` : (v ?? ''); };
      const fmtK = (v) => { const n = Number(v); return Number.isFinite(n) ? `${n.toFixed(2).replace('.', ',')} kWh` : (v ?? ''); };

      if (d.error) { body.innerHTML = `<p>${d.error}</p>`; return; }

      const r = d.rates || {};
      const days = d.days || 30;
      let html = '';
      html += `<div style="margin-bottom:10px;opacity:.8">${t('month','Maand','Month')}: <b>${cur||'-'}</b>${d.csv ? ` &nbsp;·&nbsp; ${d.csv}` : ''}</div>`;

      const section = (title, rows, subtotal) => {
        let h = `<div style="margin-top:14px"><div style="font-weight:700;margin-bottom:6px">${title}</div>`;
        h += `<table style="width:100%;border-collapse:collapse">`;
        for (const [label, amount, detail] of rows) {
          h += `<tr>
            <td style="padding:6px 4px;border-bottom:1px solid var(--divider-color,#ddd)">${label}${detail?`<div style="opacity:.75;font-size:12px">${detail}</div>`:''}</td>
            <td style="padding:6px 4px;border-bottom:1px solid var(--divider-color,#ddd);text-align:right;white-space:nowrap">${amount}</td>
          </tr>`;
        }
        h += `</table>`;
        if (subtotal !== undefined) {
          h += `<div style="display:flex;justify-content:space-between;padding:10px 4px 0;font-weight:700"><span>${t('subtotal','Subtotaal excl. btw','Subtotal excl. VAT')}</span><span>${fmtE(subtotal)}</span></div>`;
        }
        h += `</div>`;
        return h;
      };

      // Variable costs
      html += section(t('var','Variabele kosten','Variable costs'), [
        [t('cons','Stroomverbruik','Electricity consumption'), fmtE((d.import_kwh||0) * (d.energy_import_excl_eur_kwh||0)), `${fmtK(d.import_kwh)} à ${fmtP(d.energy_import_excl_eur_kwh)}`],
        [t('inkoop','Inkoopvergoeding','Purchase fee'), fmtE((d.import_kwh||0) * (r.inkoop_per_kwh||0)), `${fmtK(d.import_kwh)} à ${fmtP(r.inkoop_per_kwh)}`],
        [t('tax','Energiebelasting','Energy tax'), fmtE((d.import_kwh||0) * (r.energy_tax_per_kwh||0)), `${fmtK(d.import_kwh)} à ${fmtP(r.energy_tax_per_kwh)}`],
      ], d.variable_excl_btw);

      // Export
      html += section(t('exp','Teruglevering (productie)','Feed-in (production)'), [
        [t('prod','Productie','Production'), fmtE(- (d.export_kwh||0) * (d.energy_export_excl_eur_kwh||0)), `${fmtK(d.export_kwh)} à ${fmtP(-(d.energy_export_excl_eur_kwh||0))}`],
        [t('inkoop2','Inkoopvergoeding','Purchase fee'), fmtE(- (d.export_kwh||0) * (r.inkoop_per_kwh||0)), `${fmtK(d.export_kwh)} à ${fmtP(-(r.inkoop_per_kwh||0))}`],
        [t('sell','Verkoopvergoeding','Sales fee'), fmtE((d.export_kwh||0) * (r.sell_fee_per_kwh||0)), `${fmtK(d.export_kwh)} à ${fmtP(r.sell_fee_per_kwh)}`],
        [t('tax2','Energiebelasting','Energy tax'), fmtE(- (d.export_kwh||0) * (r.energy_tax_per_kwh||0)), `${fmtK(d.export_kwh)} à ${fmtP(-(r.energy_tax_per_kwh||0))}`],
      ], d.export_excl_btw);

      // Fixed
      html += section(t('fixed','Vaste kosten','Fixed costs'), [
        [t('sys','Systeembeheerkosten','Grid management costs'), fmtE(days * (r.systembeheer_per_day||0)), `${days} ${t('days','dagen','days')} à ${fmtE(r.systembeheer_per_day)}/dag`],
        [t('vast','Vaste leveringskosten','Fixed delivery costs'), fmtE(r.vaste_levering_per_month||0), `${t('permonth','per maand','per month')}`],
        [t('verm','Vermindering energiebelasting','Energy tax reduction'), fmtE(days * (r.vermindering_eb_per_day||0)), `${days} ${t('days','dagen','days')} à ${fmtE(r.vermindering_eb_per_day)}/dag`],
      ], d.fixed_excl_btw);

      // Totals
      html += `<div style="margin-top:16px;border-top:2px solid var(--divider-color,#ccc);padding-top:10px">`;
      html += `<div style="display:flex;justify-content:space-between;padding:4px 0"><span>${t('btw','Btw','VAT')} (${r.vat_percent ?? 21}%)</span><span>${fmtE(d.btw)}</span></div>`;
      html += `<div style="display:flex;justify-content:space-between;padding:8px 0;font-size:1.2rem;font-weight:800"><span>${t('total','Totaal incl. btw','Total incl. VAT')}</span><span>${fmtE(d.total_incl_btw)}</span></div>`;
      html += `</div>`;

      body.innerHTML = html;
    } catch (e) {
      body.textContent = 'Error: ' + (e && e.message ? e.message : e);
    }
  }

  _matches(entry) {
    if (this._result !== "all" && entry.result !== this._result) return false;
    if (this._window && !touchesWindow(entry, this._window)) return false;
    return true;
  }

  // -- rendering ---------------------------------------------------------

  _render() {
    if (!this._built) return;

    for (const button of this._resultBtns) {
      button.classList.toggle("on", button.dataset.value === this._result);
    }
    for (const button of this._windowBtns) {
      button.classList.toggle("on", Number(button.dataset.value) === this._window);
    }

    const entries = this._entries.filter((entry) => this._matches(entry));
    this._countEl.textContent =
      entries.length === this._entries.length
        ? this._t("changes", this._entries.length)
        : this._t("changesOf", entries.length, this._entries.length);

    this._listEl.innerHTML = "";
    if (!entries.length) {
      const empty = document.createElement("div");
      empty.className = "empty";
      if (this._error) {
        empty.textContent = this._error;
      } else if (this._entries.length) {
        empty.textContent = this._t("emptyFiltered");
      } else {
        empty.textContent = this._t("emptyNone");
      }
      this._listEl.appendChild(empty);
    }
    for (const entry of entries) {
      this._listEl.appendChild(this._renderEntry(entry));
    }

    if (this._noteEl) {
      this._noteEl.textContent = this._error ? "" : this._t("note", this._limit);
    }

    if (this._retryEl) {
      const state = this._hass ? this._hass.states[this._sensor] : undefined;
      const retries = (state && state.attributes && state.attributes.retries) || {};
      const today = Number(retries.today) || 0;
      const total = Number(retries.total) || 0;
      this._retryEl.classList.toggle("on", today > 0);
      this._retryEl.textContent = today > 0 ? this._t("retriesNote", today, total) : "";
    }
  }

  _renderEntry(entry) {
    const row = document.createElement("div");
    row.className = `entry ${entry.result === "error" ? "error" : "ok"}`;

    const head = document.createElement("div");
    head.className = "erow";

    const time = document.createElement("span");
    time.className = "etime";
    time.textContent = formatTime(entry.time, this._lang);
    head.appendChild(time);

    const action = document.createElement("span");
    action.className = "eaction";
    action.textContent =
      this._t("actions")[entry.action] || entry.action || this._t("changeFallback");
    if (Number(entry.retry) > 0) {
      const retry = document.createElement("span");
      retry.className = "eretry";
      retry.textContent = this._t("retrySuffix", Number(entry.retry));
      action.appendChild(retry);
    }
    head.appendChild(action);

    const badge = document.createElement("span");
    badge.className = `ebadge ${entry.result === "error" ? "error" : "ok"}`;
    badge.textContent =
      entry.result === "error"
        ? this._t("badgeError", entry.attempts)
        : this._t("badgeOk", entry.attempts);
    head.appendChild(badge);

    row.appendChild(head);

    if (entry.reason) {
      const reason = document.createElement("div");
      reason.className = "reason";
      // Older entries stored every note on one line; break them into paragraphs.
      reason.textContent = entry.reason.replace(/(?<=\.)\s+(?=[A-Z])/g, "\n\n");
      row.appendChild(reason);
    }

    const changes = entry.changes || [];
    if (changes.length) {
      const box = document.createElement("div");
      box.className = "changes";
      for (const line of this._changeLines(changes, entry)) {
        box.appendChild(line);
      }
      row.appendChild(box);
    }

    const windows = entry.windows || [];
    const active = windows.filter((window) => Number(window.power) !== 0);
    if (active.length) {
      const box = document.createElement("div");
      box.className = "wins schedule";
      for (const window of active) {
        const line = document.createElement("div");
        line.className = "win slot";
        const t = document.createElement("span");
        t.className = "slot-time";
        t.textContent = `${window.start}\u2013${window.stop}`;
        const a = document.createElement("span");
        a.className = "slot-action";
        a.textContent = `${this._formatAction(window.power)} ${Number(window.power) < 0 ? Math.abs(Number(window.power)) : Number(window.power)}%`;
        const d = document.createElement("span");
        d.className = "slot-days";
        d.textContent = this._formatDays(window.days);
        const n = document.createElement("span");
        n.className = "slot-n";
        n.textContent = `${this._t("windowWord")} ${window.n}`;
        line.append(t, a, d, n);
        box.appendChild(line);
      }
      row.appendChild(box);
    } else if (windows.length && !changes.length) {
      const box = document.createElement("div");
      box.className = "wins schedule";
      const line = document.createElement("div");
      line.className = "win slot off";
      line.textContent = this._t("allWindowsOff");
      box.appendChild(line);
      row.appendChild(box);
    }

    if (Array.isArray(entry.notes) && entry.notes.length) {
      const notes = document.createElement("div");
      notes.className = "reason";
      notes.innerHTML = entry.notes.filter(Boolean).map((n) => String(n)
        .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
        .replace(/\. (?=[A-ZÀ-ÖØ-Þ(0-9])/g, '.<br>')).join('<br>');
      row.appendChild(notes);
    }

    if (entry.error) {
      const error = document.createElement("div");
      error.className = "error-text";
      error.textContent = entry.error;
      row.appendChild(error);
    }

    return row;
  }

  _changeLines(changes, entry) {
    const windows = entry.windows || [];
    const grouped = new Map();
    const lines = [];
    const plain = [];
    for (const change of changes) {
      const match = /^window_(\d+)_(\w+)$/.exec(String(change.field || ""));
      if (!match) {
        plain.push(change);
        continue;
      }
      const n = Number(match[1]);
      if (!grouped.has(n)) {
        const line = document.createElement("div");
        line.className = "change";
        grouped.set(n, { line, fields: {} });
        lines.push(line);
      }
      grouped.get(n).fields[match[2]] = change;
    }
    for (const [n, group] of grouped) {
      this._fillWindowChange(group.line, n, group.fields, windows);
    }
    for (const change of plain) {
      lines.push(this._renderChange(change));
    }
    return lines;
  }

  _windowStateLabel(start, stop, power, days) {
    const p = Number(power) || 0;
    const d = String(days || "none");
    const off = p === 0 || d === "none" || d === "off";
    if (off) return this._t("off");
    return `${this._formatAction(p)} ${p < 0 ? Math.abs(p) : p}% ${start}\u2013${stop} (${this._formatDays(d)})`;
  }

  _windowChangeText(n, fields, windows) {
    const win = windows.find((window) => Number(window.n) === n) || {};
    const g = (k) => fields[k];
    const newStart = g("start") ? g("start").new : win.start;
    const oldStart = g("start") ? g("start").old : newStart;
    const newStop = g("stop") ? g("stop").new : win.stop;
    const oldStop = g("stop") ? g("stop").old : newStop;
    const newPower = g("power") ? g("power").new : win.power;
    const oldPower = g("power") ? g("power").old : newPower;
    const newDays = g("days") ? g("days").new : win.days;
    const oldDays = g("days") ? g("days").old : newDays;
    return `${this._t("windowWord")} ${n}: ${this._windowStateLabel(oldStart, oldStop, oldPower, oldDays)} → ${this._windowStateLabel(newStart, newStop, newPower, newDays)}`;
  }

  _fillWindowChange(line, n, fields, windows) {
    const win = windows.find((window) => Number(window.n) === n) || {};
    const startC = fields.start;
    const stopC = fields.stop;
    const powerC = fields.power;
    const daysC = fields.days;

    const newStart = startC ? startC.new : win.start;
    const oldStart = startC ? startC.old : newStart;
    const newStop = stopC ? stopC.new : win.stop;
    const oldStop = stopC ? stopC.old : newStop;
    const newPower = powerC ? powerC.new : win.power;
    const oldPower = powerC ? powerC.old : newPower;
    const newDays = daysC ? daysC.new : win.days;
    const oldDays = daysC ? daysC.old : newDays;

    line.appendChild(this._valueSpan("f", `${this._t("windowWord")} ${n}: `));
    line.appendChild(this._valueSpan("old", this._windowStateLabel(oldStart, oldStop, oldPower, oldDays)));
    line.appendChild(this._valueSpan("arrow", " \u2192 "));
    line.appendChild(this._valueSpan("new", this._windowStateLabel(newStart, newStop, newPower, newDays)));
    return line;
  }

  _valueSpan(className, text) {
    const span = document.createElement("span");
    span.className = className;
    span.textContent = text;
    return span;
  }

  _renderChange(change) {
    const line = document.createElement("div");
    line.className = "change";

    const field = document.createElement("span");
    field.className = "f";
    field.textContent = `${this._fieldLabel(change.field)}: `;
    line.appendChild(field);

    const old = document.createElement("span");
    old.className = "old";
    old.textContent = this._formatValue(change.field, change.old);
    line.appendChild(old);

    const arrow = document.createElement("span");
    arrow.className = "arrow";
    arrow.textContent = "\u2192";
    line.appendChild(arrow);

    const next = document.createElement("span");
    next.className = "new";
    next.textContent = this._formatValue(change.field, change.new);
    line.appendChild(next);

    return line;
  }

  _downloadPdf(opts = {}) {
    const mode = opts.mode || "all";
    const now = new Date();
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const startOfWeek = new Date(startOfToday);
    const day = startOfWeek.getDay();
    const diff = (day + 6) % 7; // Monday start
    startOfWeek.setDate(startOfWeek.getDate() - diff);
    const fromDate = opts.from ? new Date(opts.from + "T00:00:00") : null;
    const toDate = opts.to ? new Date(opts.to + "T23:59:59.999") : null;
    const inPeriod = (entry) => {
      const t = new Date(entry.time);
      if (Number.isNaN(t.getTime())) return mode === "all";
      if (mode === "today") return t >= startOfToday;
      if (mode === "week") return t >= startOfWeek;
      if (mode === "range") {
        if (fromDate && t < fromDate) return false;
        if (toDate && t > toDate) return false;
        return true;
      }
      return true;
    };
    const entries = this._entries.filter((entry) => this._matches(entry) && inPeriod(entry));
    const esc = (s) => String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
    const fmtTime = (iso) => {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return esc(iso);
      const locale = this._lang === "en" ? "en-GB" : "nl-NL";
      const day = d.toLocaleDateString(locale, { weekday: "long", year: "numeric", month: "long", day: "numeric" });
      const tm = d.toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit", hour12: false });
      return `${day} ${tm}`;
    };
    const rows = entries.map((e) => {
      const ok = e.result === "ok";
      const badge = ok ? this._t("badgeOk", e.attempts) : this._t("badgeError", e.attempts);
      const retry = Number(e.retry) > 0 ? `<span class="retry">${esc(this._t("retrySuffix", Number(e.retry)))}</span>` : "";
      const reason = e.reason ? `<div class="reason">${esc(e.reason).replace(/\n/g, "<br>")}</div>` : "";
      const grouped = new Map();
      const plainChanges = [];
      for (const c of (e.changes || [])) {
        const m = /^window_(\d+)_(\w+)$/.exec(String(c.field || ""));
        if (!m) { plainChanges.push(c); continue; }
        const n = Number(m[1]);
        if (!grouped.has(n)) grouped.set(n, {});
        grouped.get(n)[m[2]] = c;
      }
      const changeLines = [];
      for (const [n, fields] of grouped) {
        changeLines.push(`<div class="ch"><span class="f">${esc(this._windowChangeText(n, fields, e.windows || []))}</span></div>`);
      }
      for (const c of plainChanges) {
        const f = this._fieldLabel(c.field);
        changeLines.push(`<div class="ch"><span class="f">${esc(f)}</span> <span class="old">${esc(this._formatValue(c.field, c.old))}</span><span class="arr">→</span><span class="new">${esc(this._formatValue(c.field, c.new))}</span></div>`);
      }
      const changes = changeLines.join("");
      const active = (e.windows || []).filter((w) => Number(w.power) !== 0);
      const wins = active.length
        ? `<div class="wins">${active.map((w) => `<div class="win"><span class="wt">${esc(w.start)}–${esc(w.stop)}</span><span>${esc(this._formatAction(w.power))} ${esc(Math.abs(Number(w.power)||0))}%</span><span>${esc(this._formatDays(w.days))}</span><span class="wn">${esc(this._t("windowWord"))} ${esc(w.n)}</span></div>`).join("")}</div>`
        : ((e.windows || []).length && !(e.changes || []).length ? `<div class="wins"><div class="win"><span>${esc(this._t("allWindowsOff"))}</span></div></div>` : "");
      const err = e.error ? `<div class="err">${esc(e.error)}</div>` : "";
      return `<div class="entry ${ok ? "ok" : "err"}"><div class="etop"><span class="etime">${fmtTime(e.time)}</span><span class="eaction">${esc(this._t("actions")[e.action] || e.action || this._t("changeFallback"))}</span>${retry}<span class="badge ${ok ? "ok" : "err"}">${esc(badge)}</span></div>${reason}${changes ? `<div class="changes">${changes}</div>` : ""}${wins}${err}</div>`;
    }).join("");
    const stamp = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
    const title = `${normalizeCardTitle(this._title || this._t("title"))} (V.${CARD_VERSION})`;
    const html = `<!doctype html><html><head><meta charset="utf-8"><title>${esc(title)}</title><style>
@page{size:A4;margin:14mm 12mm 16mm 12mm}body{font-family:Inter,"Segoe UI",Arial,sans-serif;color:#1f2937;font-size:11px;line-height:1.45;margin:0}
h1{font-size:22px;margin:0 0 2px;color:#111827}.sub{color:#6b7280;font-size:11px;margin-bottom:14px}
.entry{border:1px solid #e5e7eb;border-left:4px solid #9ca3af;border-radius:10px;padding:10px 12px;margin-bottom:8px;break-inside:avoid}
.entry.ok{border-left-color:#16a34a}.entry.err{border-left-color:#dc2626}
.etop{display:flex;gap:10px;align-items:center;margin-bottom:4px;flex-wrap:wrap}.etime{width:100%;color:#6b7280;font-variant-numeric:tabular-nums;font-size:10px}
.eaction{font-weight:700;font-size:12px;color:#111827}.retry{color:#b45309;font-size:10px;font-weight:600}
.badge{margin-left:auto;font-size:10px;font-weight:600;padding:2px 8px;border-radius:999px}.badge.ok{background:#dcfce7;color:#166534}.badge.err{background:#fee2e2;color:#991b1b}
.reason{background:#f8fafc;border-left:3px solid #cbd5e1;border-radius:0 8px 8px 0;padding:8px 10px;color:#374151;margin:6px 0;white-space:normal}
.changes{margin:6px 0;display:flex;flex-direction:column;gap:3px}.ch{font-size:10px;color:#374151}.ch .f{font-weight:600;color:#111827}.ch .old{color:#6b7280;text-decoration:line-through}.ch .arr{color:#9ca3af;margin:0 5px}.ch .new{color:#0f766e;font-weight:600}
.wins{margin-top:6px;border:1px solid #e5e7eb;border-radius:8px;overflow:hidden}.win{display:grid;grid-template-columns:110px 140px 1fr auto;gap:8px;padding:6px 8px;border-bottom:1px solid #e5e7eb;font-size:10px;color:#374151;background:#fff}.win:last-child{border-bottom:none}.win .wt{font-weight:700;color:#111827}.win .wn{color:#6b7280}
.err{margin-top:6px;color:#b91c1c;font-size:10px}
</style></head><body><h1>${esc(title)}</h1><div class="sub">Generated ${esc(stamp)} · ${entries.length} ${entries.length === 1 ? "entry" : "entries"}</div>${rows || `<div>${esc(this._t("emptyNone"))}</div>`}</body></html>`;
    const w = window.open("", "_blank");
    if (!w) return;
    w.document.open();
    w.document.write(html);
    w.document.close();
    w.focus();
    setTimeout(() => { w.print(); }, 250);
  }
}

if (!customElements.get("goodwe-tou-log-card")) {
  customElements.define("goodwe-tou-log-card", GoodweTouLogCard);
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "goodwe-tou-log-card",
  name: "Goodwe Time-Of-Use optimiser log",
  description:
    "An activity log of the modifications sent to the inverter, with filters for window and result.",
  preview: false,
});

console.info(`%c GOODWE-TOU-LOG-CARD %c v${CARD_VERSION} `, "background:#2e7d32;color:#fff;font-weight:bold", "background:#333;color:#fff");
