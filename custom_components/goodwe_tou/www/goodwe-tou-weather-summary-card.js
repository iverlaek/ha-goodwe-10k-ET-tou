const CARD_VERSION = "3.0.166";

class GoodweTouWeatherSummaryCard extends HTMLElement {
  setConfig(config) { this._config = config || {}; this._render(); }
  set hass(hass) { this._hass = hass; this._render(); }
  connectedCallback() { if (!this.shadowRoot) this.attachShadow({mode:'open'}); this._render(); }

  _t(key, fallback) {
    const hass = this._hass;
    const lang = (window.goodweTouLang ? window.goodweTouLang(hass) : 'en');
    const dict = (window.GOODWE_TOU_I18N && (window.GOODWE_TOU_I18N[lang] || window.GOODWE_TOU_I18N.en)) || {};
    const en = (window.GOODWE_TOU_I18N && window.GOODWE_TOU_I18N.en) || {};
    if (dict[key] != null) return dict[key];
    if (en[key] != null) return en[key];
    const central = window.GOODWE_TOU_TEXTS && window.GOODWE_TOU_TEXTS[key];
    if (central && central[lang]) return central[lang];
    if (central && central.en) return central.en;
    return fallback || key;
  }

  _render() {
    if (!this.shadowRoot) return;
    const hass = this._hass;
    const day = this._config.day || 'today';
    const profile = hass?.states?.['sensor.goodwe_time_of_use_verbruiksprofiel'];
    const weather = hass?.states?.['weather.forecast_home'];
    const warn = profile?.attributes?.temp_history_warning;
    const bins = profile?.attributes?.temp_bins || {};
    const days = profile?.attributes?.temp_bin_days || {};
    const searched = profile?.attributes?.window_days;
    const fc = weather?.attributes?.forecast || [];
    const now = new Date();
    const target = new Date(now.getFullYear(), now.getMonth(), now.getDate() + (day === 'tomorrow' ? 1 : 0));
    let t = weather?.attributes?.temperature;
    let tmin = null, tmax = null;
    for (const f of fc) {
      const dt = new Date(f.datetime);
      if (dt.getFullYear()===target.getFullYear() && dt.getMonth()===target.getMonth() && dt.getDate()===target.getDate()) {
        t = f.temperature;
        const lo = f.templow !== undefined ? f.templow : f.temperature;
        const hi = f.temperature;
        if (tmin === null || lo < tmin) tmin = lo;
        if (tmax === null || hi > tmax) tmax = hi;
      }
    }
    let secondary = this._t('temp_slice_unavailable', '(temperature slice unavailable)');
    if (t !== null && t !== undefined && !Number.isNaN(Number(t))) {
      const tr = Math.round(Number(t));
      const keys = Object.keys(bins);
      let best = null;
      for (const k of keys) { const ki = parseInt(k,10); if (best===null || Math.abs(ki-tr) < Math.abs(best-tr)) best = ki; }
      const b = best !== null ? best : tr;
      const n = (days[String(b)] ?? days[b] ?? '?');
      const range = (tmin !== null && tmax !== null) ? `(min ${Math.round(tmin)}°C / max ${Math.round(tmax)}°C)` : `(temp ${Number(t).toFixed(1)}°C)`;
      secondary = `${this._t('weather_word','Weather')} ${Number(t).toFixed(1)}°C ${range} → ${b}°C ${this._t('profile_bin_based_on','profile bin, based on')} ${n} ${this._t('historic_days_of','historic day(s) of')} ${searched ?? '?'} ${this._t('previous_days_searched','previous days searched')}`;
    }
    const primary = day === 'tomorrow'
      ? this._t('tomorrow_predicted_profile','Tomorrow – predicted (temperature-based profile)')
      : this._t('today_predicted_profile','Today – actual (temperature-based profile)');
    let warnText = warn;
    if (typeof warnText === 'string' && warnText.startsWith('used_fallback_temp:')) {
      const src = warnText.split(':').slice(1).join(':');
      warnText = (this._t('used_fallback_temp','Using fallback temperature sensor') + ': ' + src);
    }
    const warnHtml = warnText ? `<div style="color:var(--error-color,#d32f2f);margin-bottom:4px">⚠ ${warnText}</div>` : '';
    this.shadowRoot.innerHTML = `
      <style>:host{display:block} .wrap{padding:8px 4px;font:14px/1.4 var(--primary-font-family,Roboto,sans-serif);color:var(--primary-text-color);user-select:text;-webkit-user-select:text}.primary{font-weight:500}.secondary{color:var(--secondary-text-color);font-size:13px;margin-top:2px}</style>
      <div class="wrap">${warnHtml}<div class="primary">${primary}</div><div class="secondary">${secondary}</div></div>`;
  }
}
if (!customElements.get('goodwe-tou-weather-summary-card')) customElements.define('goodwe-tou-weather-summary-card', GoodweTouWeatherSummaryCard);
