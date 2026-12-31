const CARD_VERSION = "4.4.38";
class GoodweTouOpencodeCard extends HTMLElement {
  setConfig(config) { this._config = config || {}; this._render(); }
  set hass(hass) { this._hass = hass; this._render(); }
  getCardSize() { return 6; }
  _st(id) { return this._hass?.states?.[id]; }
  _render() {
    if (!this._hass) return;
    const prefix = (this._config.entity_prefix || "goodwe_time_of_use").replace(/_+$/,'');
    const ids = [
      `sensor.${prefix}_plan`,
      `sensor.${prefix}_prices`,
      `sensor.${prefix}_verbruiksprofiel`,
      `switch.${prefix}_eco_mode`,
      `switch.${prefix}_block_write`,
      `select.${prefix}_planner_variant`,
    ];
    const now = new Date();
    const lines = [];
    lines.push(`VERSION=${CARD_VERSION}`);
    lines.push(`opencode debug v${CARD_VERSION}`);
    lines.push(`browser_now=${now.toISOString()} local=${now.toLocaleString()} tz=${Intl.DateTimeFormat().resolvedOptions().timeZone}`);
    lines.push(`ha_time=${this._hass?.states?.['sensor.date_time_iso']?.state || ''}`);
    for (const id of ids) {
      const s = this._st(id);
      if (!s) { lines.push(`\n[missing] ${id}`); continue; }
      lines.push(`\n[${id}] state=${s.state}`);
      const a = s.attributes || {};
      const keys = Object.keys(a);
      for (const k of keys) {
        let v = a[k];
        if (Array.isArray(v)) {
          lines.push(`  ${k} (${v.length}) = ${JSON.stringify(v.slice(0,12))}${v.length>12?' ...':''}`);
        } else if (v && typeof v === 'object') {
          lines.push(`  ${k} = ${JSON.stringify(v).slice(0,800)}`);
        } else {
          lines.push(`  ${k} = ${v}`);
        }
      }
    }
    // test: hours in 00:00-06:00 from plan windows
    try {
      const plan = this._st(`sensor.${prefix}_plan`)?.attributes || {};
      const calcHours = (wins) => {
        let m=0;
        for (const w of (wins||[])) {
          if (!w || !w.enabled) continue;
          const mode = (w.mode||'').toLowerCase();
          if (mode === 'off' || mode === 'eco') continue;
          const [sh,sm]=String(w.start||'0:0').split(':').map(Number);
          const [eh,em]=String(w.stop||'0:0').split(':').map(Number);
          let s=sh*60+(sm||0), e=eh*60+(em||0);
          if (e===23*60+59) e=24*60;
          m += Math.max(0, Math.min(e,360)-Math.max(s,0));
        }
        return m/60;
      };
      const todayH = calcHours(plan.windows||[]);
      const tomH = calcHours((plan.tomorrow||{}).windows||[]);
      lines.splice(3,0,`TEST_00_06_today_hours=${todayH.toFixed(2)} tomorrow_hours=${tomH.toFixed(2)} total=${(todayH+tomH).toFixed(2)}`);
    } catch(e) { lines.splice(3,0,`TEST_00_06_error=${e}`); }
    // also show any entity with goodwe_time_of_use and plan/price in id
    const extra = Object.keys(this._hass.states).filter(id => id.includes(prefix) && (id.includes('plan')||id.includes('price')||id.includes('forecast')||id.includes('soc'))).sort();
    for (const id of extra) {
      if (ids.includes(id)) continue;
      const s=this._st(id); if(!s) continue;
      lines.push(`\n[${id}] state=${s.state}`);
      const a=s.attributes||{};
      for (const k of Object.keys(a)) {
        let v=a[k];
        if (Array.isArray(v)) lines.push(`  ${k} (${v.length}) = ${JSON.stringify(v.slice(0,8))}${v.length>8?' ...':''}`);
        else if (v && typeof v === 'object') lines.push(`  ${k} = ${JSON.stringify(v).slice(0,500)}`);
        else lines.push(`  ${k} = ${v}`);
      }
    }
    this.innerHTML = `<ha-card header="opencode (v${CARD_VERSION})"><pre style="padding:12px;margin:0;white-space:pre-wrap;word-break:break-word;font-size:12px;line-height:1.35;max-height:70vh;overflow:auto">${lines.join('\n').replace(/&/g,'&amp;').replace(/</g,'&lt;')}</pre></ha-card>`;
  }
}
if (!customElements.get('goodwe-tou-opencode-card')) customElements.define('goodwe-tou-opencode-card', GoodweTouOpencodeCard);
window.customCards = window.customCards || [];
if (!window.customCards.find(c => c.type === 'goodwe-tou-opencode-card')) {
  window.customCards.push({type:'goodwe-tou-opencode-card', name:'GoodWe TOU OpenCode Debug', description:'Debug text output for planning validation'});
}
