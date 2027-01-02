/*
 * goodwe-tou-savings-card
 * Dynamic electricity cost from P1 import/export and dynamic prices.
 */
const CARD_VERSION = "4.4.62";

const normalizeCardTitle = (value) => {
  let text = String(value || "").replace(/\s+/g, " ").trim();
  // Remove legacy repeated "(Day Ahead)" suffixes; the title already describes
  // the day-ahead planning context.
  text = text.replace(/\s*\(\s*day[- ]ahead\s*\)\s*$/i, "").trim();
  return text;
};

const IMPORT_DEFAULT = "sensor.p1_meter_energy_import";
const EXPORT_DEFAULT = "sensor.p1_meter_energy_export";
const PRICE_DEFAULT = "sensor.goodwe_time_of_use_stroomprijzen";
const PRICE_FALLBACK_DEFAULT = "sensor.akkerv5_electricity_price";
const EXPORT_FEE = 0.0; // dynamic: same import/export price
const REFRESH_MS = 5 * 60_000;

const LANGS = {
  nl: { title:"Dynamische energiekosten", today:"Vandaag", selectedPeriod:"Geselecteerde periode", dynamicActual:"Netto dynamisch", importCost:"Import", exportValue:"Export", loading:"kosten laden…", noData:"geen gegevens",
    detail:"{use} in · {imp} uit · dynamisch: zelfde in/uit prijs", fixedCosts:"Vaste kosten", netCost:"Netto", gas:"Gas", hotWater:"Warm water", heating:"Verwarming", water:"Water",
    graphTitle:"Cumulatieve dynamische energiekosten per dag", graphDynamic:"Netto dynamisch", graphDynImport:"Import", graphDynExport:"Export", periodWeek:"Week", periodMonth:"Maand", periodYear:"Jaar", periodNow:"Nu" },
  en: { title:"Dynamic energy costs", today:"Today", selectedPeriod:"Selected period", dynamicActual:"Net dynamic", importCost:"Import", exportValue:"Export", loading:"loading cost…", noData:"no data",
    detail:"{use} in · {imp} out · dynamic: same import/export price", fixedCosts:"Fixed costs", netCost:"Net", gas:"Gas", hotWater:"Hot water", heating:"Heating", water:"Water",
    graphTitle:"Cumulative dynamic energy costs per day", graphDynamic:"Net dynamic", graphDynImport:"Import", graphDynExport:"Export", periodWeek:"Week", periodMonth:"Month", periodYear:"Year", periodNow:"Now" },
  de: { title:"Dynamische Energiekosten", today:"Heute", selectedPeriod:"Ausgewählter Zeitraum", dynamicActual:"Netto dynamisch", importCost:"Import", exportValue:"Export", loading:"Kosten werden geladen…", noData:"keine Daten",
    detail:"{use} bezogen · {imp} eingespeist · dynamisch: gleicher Import-/Exportpreis", fixedCosts:"Fixkosten", netCost:"Netto", gas:"Gas", hotWater:"Warmwasser", heating:"Heizung", water:"Wasser",
    graphTitle:"Kumulative dynamische Energiekosten pro Tag", graphDynamic:"Netto dynamisch", graphDynImport:"Import", graphDynExport:"Export", periodWeek:"Woche", periodMonth:"Monat", periodYear:"Jahr", periodNow:"Jetzt" },
};

const pad = (v) => String(v).padStart(2, "0");
const dateKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const startOfDay = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const startOfMonth = (d) => new Date(d.getFullYear(), d.getMonth(), 1);
const finite = (v) => { if (v === null || v === undefined || v === "") return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
const parseTime = (v) => new Date(String(v || "").replace(" ", "T"));

function priceMap(state, fallback) {
  const bySlot = new Map(); const byDay = new Map(); const slotCounts = new Map(); const counts = new Map();
  const rows = Array.isArray(state?.attributes?.prices) ? state.attributes.prices : [];
  for (const row of rows) {
    const price = finite(row?.price); const at = parseTime(row?.time);
    if (price === null || Number.isNaN(at.getTime())) continue;
    const hour = `${dateKey(at)}|${at.getHours()}`;
    bySlot.set(hour, (bySlot.get(hour) || 0) + price); slotCounts.set(hour, (slotCounts.get(hour) || 0) + 1);
    const key = dateKey(at); byDay.set(key, (byDay.get(key) || 0) + price); counts.set(key, (counts.get(key) || 0) + 1);
  }
  for (const [k,t] of bySlot) bySlot.set(k, t / slotCounts.get(k));
  for (const [k,t] of byDay) byDay.set(k, t / counts.get(k));
  return { bySlot, byDay, fallback: fallback ?? 0 };
}

function priceFor(info, row, period) {
  const at = new Date(Number(row && row.start));
  if (Number.isNaN(at.getTime())) return info.fallback;
  const key = dateKey(at);
  if (period === "hour") return info.bySlot.get(`${key}|${at.getHours()}`) ?? info.fallback;
  return info.byDay.get(key) ?? info.fallback;
}

function computeSummary(result, period, now, config, importPrice, exportFee) {
  let importCost = 0, earned = 0, imported = 0, exported = 0, found = false;
  const byDay = new Map();
  function dayRow(row) {
    const at = new Date(Number(row && row.start)); if (Number.isNaN(at.getTime())) return null;
    const k = period === 'hour' ? `${dateKey(at)} ${pad(at.getHours())}:00` : (period === 'month' ? `${at.getFullYear()}-${pad(at.getMonth()+1)}` : dateKey(at));
    if (!byDay.has(k)) byDay.set(k, {day:k, actual:0, actualImport:0, actualExport:0});
    return byDay.get(k);
  }
  for (const row of (result && result[config.importEntity]) || []) {
    const kwh = finite(row?.change); if (kwh === null || kwh < 0) continue;
    imported += kwh; const c = kwh * priceFor(importPrice, row, period); importCost += c;
    const dr = dayRow(row); if (dr) { dr.actual += c; dr.actualImport += c; } found = true;
  }
  for (const row of (result && result[config.exportEntity]) || []) {
    const kwh = finite(row?.change); if (kwh === null || kwh < 0) continue;
    exported += kwh; const e = kwh * (priceFor(importPrice, row, period) - exportFee); earned += e;
    const dr = dayRow(row); if (dr) { dr.actual -= e; dr.actualExport -= e; } found = true;
  }
  if (!found) return null;
  const daily = Array.from(byDay.values()).sort((a,b)=>a.day.localeCompare(b.day));
  let ca=0,cai=0,cae=0; for (const d of daily){ ca+=d.actual; cai+=d.actualImport; cae+=d.actualExport; d.cumActual=ca; d.cumActualImport=cai; d.cumActualExport=cae; }
  return { importCost, earned, actual: importCost-earned, imported, exported, daily };
}

const STYLES = `
  :host{display:block} ha-card{padding:12px 16px 14px}
  .head{display:flex;align-items:baseline;justify-content:space-between;gap:10px}
  .title{font-size:1.05rem;font-weight:600;color:var(--primary-text-color)}
  .version{font-size:.7rem;color:var(--secondary-text-color)}
  table{width:100%;border-collapse:collapse;margin-top:10px}
  th,td{padding:7px 6px;text-align:right;font-variant-numeric:tabular-nums}
  th:first-child,td:first-child{text-align:left}
  thead th{font-size:.72rem;text-transform:uppercase;letter-spacing:.03em;color:var(--secondary-text-color);border-bottom:1px solid var(--divider-color)}
  tbody th{font-size:.88rem;font-weight:600;color:var(--primary-text-color)}
  tbody td{font-size:1rem;color:var(--primary-text-color)}
  tbody tr+tr th,tbody tr+tr td{border-top:1px solid var(--divider-color)}
  .detail{margin-top:8px;font-size:.75rem;color:var(--secondary-text-color)}
  .graph{margin-top:14px}
  .graph-title{font-size:.85rem;font-weight:600;color:var(--primary-text-color);margin-bottom:6px}
  .legend{display:flex;gap:10px 14px;flex-wrap:wrap;font-size:.75rem;color:var(--secondary-text-color);margin-top:6px}
  .legend label{display:inline-flex;align-items:center;gap:4px;cursor:pointer;user-select:none}
  .legend input{margin:0}
  .dot{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px;vertical-align:middle}
  svg.cost-chart{width:100%;height:220px;display:block}
  .controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px}
  .controls button,.controls input{font:inherit;font-size:13px;padding:6px 10px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color,#fff);color:var(--primary-text-color)}
  .controls button.active{background:var(--primary-color);color:#fff;border-color:var(--primary-color)}
  .period-label{margin-left:auto;font-size:12px;color:var(--secondary-text-color)}
`;

class GoodweTouSavingsCard extends HTMLElement {
  constructor() {
    super(); this.attachShadow({mode:'open'});
    this._hass=null; this._config={}; this._built=false; this._lang='en';
    this._title=null; this._importEntity=IMPORT_DEFAULT; this._exportEntity=EXPORT_DEFAULT;
    this._priceEntity=PRICE_DEFAULT; this._fallbackPriceEntity=PRICE_FALLBACK_DEFAULT;
    this._today=null; this._periodData=null; this._daily=[]; this._lastRefresh=0; this._timer=null;
    this._period='week'; this._refDate=new Date();
  }
  setConfig(config) {
    this._config=config||{}; const base=String(this._config.language||'').toLowerCase().replace('_','-').split('-')[0]; this._langOverride=(base==='de'||base==='en'||base==='nl')?base:null; this._lang=this._langOverride||this._lang||'nl';
    this._title=this._config.title||null;
    this._importEntity=this._config.import_entity||IMPORT_DEFAULT;
    this._exportEntity=this._config.export_entity||EXPORT_DEFAULT;
    this._priceEntity=this._config.price_entity||PRICE_DEFAULT;
    this._fallbackPriceEntity=this._config.fallback_price_entity||PRICE_FALLBACK_DEFAULT;
    this._built=false; if(this._hass){this._build(); this._refresh(true);}
  }
  connectedCallback(){ this._build(); this._timer=setInterval(()=>this._refresh(), REFRESH_MS); }
  disconnectedCallback(){ if(this._timer) clearInterval(this._timer); this._timer=null; }
  set hass(hass){
    this._hass=hass;
    const lang=this._langOverride||(window.goodweTouLang?window.goodweTouLang(hass):this._lang)||this._lang;
    if(this._built && lang!==this._lang){ this._lang=lang; this._built=false; }
    if(!this._built) this._build();
    this._refresh();
  }
  get hass(){ return this._hass; }

  _t(key,...args){
    const lang=this._langOverride||(window.goodweTouLang?window.goodweTouLang(this._hass):this._lang)||this._lang;
    this._lang=lang;
    const central=window.GOODWE_TOU_TEXTS && window.GOODWE_TOU_TEXTS['savings_'+key];
    let text=(central && central[lang]) || (LANGS[lang] && LANGS[lang][key]) || (central && central.en) || key;
    const names=["use","imp","exp","fee","fixed"]; args.forEach((v,i)=>{ if(names[i]) text=text.replaceAll(`{${names[i]}}`,v); });
    return text;
  }
  _state(e){ return this._hass?.states?.[e]; }
  _number(e){ const st=this._state(e); return st?finite(st.state):null; }
  _euro(v){ if(v===null||v===undefined) return '—'; const locale=this._lang==='nl'?'nl-NL':this._lang==='de'?'de-DE':'en-GB'; return new Intl.NumberFormat(locale,{style:'currency',currency:'EUR',minimumFractionDigits:2,maximumFractionDigits:2}).format(v); }
  _kwh(v){ return `${Number(v||0).toFixed(1)} kWh`; }

  _build(){
    if(this._built||!this.shadowRoot) return;
    this.shadowRoot.innerHTML = `
      <style>${STYLES}</style>
      <ha-card>
        <div class="head"><span class="title"></span><span class="version">${CARD_VERSION}</span></div>
        <div class="controls">
          <button data-period="week" class="active"></button>
          <button data-period="month"></button>
          <button data-period="year"></button>
          <button data-period="now"></button>
          <button data-nav="prev">◀</button>
          <button data-nav="next">▶</button>
          <input type="date" class="range-start" />
          <input type="date" class="range-end" />
          <span class="period-label"></span>
        </div>
        <table>
          <thead><tr><th></th><th class="actual"></th><th class="imp"></th><th class="exp"></th></tr></thead>
          <tbody>
            <tr class="period"><th></th><td class="actual">—</td><td class="imp">—</td><td class="exp">—</td></tr>
            <tr class="today"><th></th><td class="actual">—</td><td class="imp">—</td><td class="exp">—</td></tr>
          </tbody>
        </table>
        <div class="detail"></div>
        <div class="graph">
          <div class="graph-title"></div>
          <div style="position:relative">
            <svg class="cost-chart" viewBox="0 0 600 220" preserveAspectRatio="none"></svg>
            <div class="chart-tip" style="display:none;position:absolute;pointer-events:none;background:var(--card-background-color,#fff);color:var(--primary-text-color);border:1px solid var(--divider-color);border-radius:6px;padding:6px 8px;font-size:12px;box-shadow:0 2px 6px rgba(0,0,0,.2);white-space:nowrap;z-index:5"></div>
          </div>
          <div class="legend" id="cost-legend">
            <label><input type="checkbox" data-series="import_cost" checked> <span class="dot" style="background:var(--energy-grid-consumption-color,#488fc2)"></span><span class="lg-imp"></span></label>
            <label><input type="checkbox" data-series="fixed" checked> <span class="dot" style="background:#ffb74d"></span><span class="lg-fixed"></span></label>
            <label><input type="checkbox" data-series="export_value" checked> <span class="dot" style="background:var(--energy-grid-return-color,#8353d1)"></span><span class="lg-exp"></span></label>
            <label id="gasLegend" style="display:none"><input type="checkbox" data-series="gas" checked> <span class="dot" style="background:var(--energy-gas-color,#8E021B)"></span><span class="lg-gas"></span></label>
            <label><input type="checkbox" data-series="net" checked> <span class="dot" style="background:var(--primary-color,#03a9f4)"></span><span class="lg-net"></span></label>
          </div>
        </div>
      </ha-card>`;
    const root=this.shadowRoot;
    root.querySelector('.title').textContent=normalizeCardTitle(this._title||this._t('title'));
    root.querySelector('th.actual').textContent=this._t('dynamicActual');
    root.querySelector('th.imp').textContent=this._t('importCost');
    root.querySelector('th.exp').textContent=this._t('exportValue');
    root.querySelector('tr.today th').textContent=this._t('today');
    root.querySelector('tr.period th').textContent=this._t('selectedPeriod');
    root.querySelector('.graph-title').textContent=this._t('graphTitle');
    root.querySelector('.lg-imp').textContent=this._t('importCost');
    root.querySelector('.lg-fixed').textContent=this._t('fixedCosts');
    root.querySelector('.lg-exp').textContent=this._t('exportValue');
    root.querySelector('.lg-gas').textContent=this._t('gas')||'Gas';
    root.querySelector('.lg-net').textContent=this._t('netCost');
    const labels={week:this._t('periodWeek'),month:this._t('periodMonth'),year:this._t('periodYear'),now:this._t('periodNow')};
    root.querySelectorAll('[data-period]').forEach(btn=>{ btn.textContent=labels[btn.dataset.period]||btn.dataset.period; btn.addEventListener('click',()=>{ if(btn.dataset.period==='now'){ this._period='week'; this._refDate=new Date(); } else { this._period=btn.dataset.period; } root.querySelectorAll('[data-period]').forEach(b=>b.classList.toggle('active', (btn.dataset.period==='now' ? b.dataset.period==='week' : b.dataset.period===this._period))); this._syncRangeInputs(); this._refresh(true); }); });
    root.querySelector('[data-nav="prev"]').addEventListener('click',()=>this._shiftPeriod(-1));
    root.querySelector('[data-nav="next"]').addEventListener('click',()=>this._shiftPeriod(1));
    const rs=root.querySelector('.range-start'); const re=root.querySelector('.range-end');
    const onRange=()=>{ const a=rs.value?new Date(rs.value+'T00:00:00'):null; const b=re.value?new Date(re.value+'T23:59:59'):null; if(a&&b&&!isNaN(a)&&!isNaN(b)&&a<=b){ this._period='custom'; root.querySelectorAll('[data-period]').forEach(b=>b.classList.remove('active')); this._customStart=a; this._customEnd=b; this._refresh(true);} };
    rs.addEventListener('change',onRange); re.addEventListener('change',onRange);
    root.querySelectorAll('#cost-legend input[data-series]').forEach(cb=>cb.addEventListener('change',()=>this._renderGraph()));
    this._syncRangeInputs(); this._built=true; this._render();
  }

  _periodRange(){
    const ref=new Date(this._refDate); let start,end;
    if(this._period==='day'){ start=startOfDay(ref); end=new Date(start); end.setDate(end.getDate()+1); }
    else if(this._period==='week'){ const day=startOfDay(ref); const dow=(day.getDay()+6)%7; start=new Date(day); start.setDate(start.getDate()-dow); end=new Date(start); end.setDate(end.getDate()+7); }
    else if(this._period==='year'){ start=new Date(ref.getFullYear(),0,1); end=new Date(ref.getFullYear()+1,0,1); }
    else if(this._period==='custom' && this._customStart && this._customEnd){ start=new Date(this._customStart); end=new Date(this._customEnd); end.setHours(23,59,59,999); return {start,end}; }
    else { start=startOfMonth(ref); end=new Date(ref.getFullYear(), ref.getMonth()+1, 1); }
    const now=new Date(); if(start>now){ start=startOfMonth(now); end=new Date(now.getFullYear(), now.getMonth()+1, 1); }
    if(end>now) end=now; return {start,end};
  }
  _shiftPeriod(dir){ const d=new Date(this._refDate); if(this._period==='day') d.setDate(d.getDate()+dir); else if(this._period==='week') d.setDate(d.getDate()+dir*7); else if(this._period==='year') d.setFullYear(d.getFullYear()+dir); else d.setMonth(d.getMonth()+dir); this._refDate=d; this._syncRangeInputs(); this._refresh(true); }
  _syncRangeInputs(){ const root=this.shadowRoot; if(!root) return; const {start,end}=this._periodRange(); const rs=root.querySelector('.range-start'); const re=root.querySelector('.range-end'); if(rs) rs.value=dateKey(start); if(re) re.value=dateKey(end); const lbl=root.querySelector('.period-label'); if(lbl) lbl.textContent=`${dateKey(start)} → ${dateKey(end)}`; }

  async _refresh(force=false){
    if(!this._hass || typeof this._hass.callWS!=='function') return;
    const now=new Date(); if(!force && now.getTime()-this._lastRefresh<60000) return; this._lastRefresh=now.getTime();
    const {start,end}=this._periodRange();
    const fmt=(d)=>dateKey(d);
    const callSeries = async (s,e) => {
      const resp = await this._hass.callWS({type:'call_service', domain:'goodwe_tou', service:'get_cost_series', target:{}, service_data:{start:fmt(s), end:fmt(e)}, return_response:true});
      return (resp && resp.response) ? resp.response : resp;
    };
    try {
      const [todayRes, rangeRes] = await Promise.all([
        callSeries(startOfDay(now), now),
        callSeries(start, end),
      ]);
      const toSummary = (r) => {
        if (!r || !r.series) return null;
        let importCost=0, earned=0, actual=0, imported=0, exported=0, gasCost=0, gasKwh=0, gasM3=0, gasHotwaterM3=0, gasHeatingM3=0, gasWaterM3=0;
        const daily = r.series.map(d => {
          importCost += Number(d.import_cost||0);
          earned += Number(d.export_value||0);
          actual += Number(d.net||0);
          imported += Number(d.import_kwh||0);
          exported += Number(d.export_kwh||0);
          gasCost += Number(d.gas_cost||0);
          gasKwh += Number(d.gas_kwh||0);
          gasM3 += Number(d.gas_m3||0);
          gasHotwaterM3 += Number(d.gas_hotwater_m3||0);
          gasHeatingM3 += Number(d.gas_heating_m3||0);
          gasWaterM3 += Number(d.gas_water_m3||0);
          return {...d, actual: Number(d.net||0), actualImport: Number(d.import_cost||0), actualExport: -Number(d.export_value||0), gasCost: Number(d.gas_cost||0), gasKwh: Number(d.gas_kwh||0), gasM3: Number(d.gas_m3||0), gasHotwaterM3: Number(d.gas_hotwater_m3||0), gasHeatingM3: Number(d.gas_heating_m3||0), gasWaterM3: Number(d.gas_water_m3||0)};
        });
        let ca=0,cai=0,cae=0,cg=0; for(const d of daily){ ca+=d.actual; cai+=d.actualImport; cae+=d.actualExport; cg+=d.gasCost; d.cumActual=+ca.toFixed(4); d.cumActualImport=+cai.toFixed(4); d.cumActualExport=+cae.toFixed(4); d.cumGas=+cg.toFixed(4); }
        const gas = r.gas || {};
        const hasGas = (gasM3 > 0.005) || (Number(gas.total_m3||0) > 0.005);
        return {importCost, earned, actual, imported, exported, gasCost, gasKwh, gasM3, gasHotwaterM3, gasHeatingM3, gasWaterM3, hasGas, gas, daily};
      };
      this._today = toSummary(todayRes);
      this._periodData = toSummary(rangeRes);
      this._daily = (this._periodData && this._periodData.daily) || [];
    } catch(e) { this._today=null; this._periodData=null; this._daily=[]; }
    this._render();
  }

  _render(){
    if(!this._built||!this.shadowRoot) return;
    const root=this.shadowRoot; const pending=!this._today&&!this._periodData&&!this._lastRefresh;
    for(const [name,data] of [["period",this._periodData],["today",this._today]]){
      const row=root.querySelector(`tr.${name}`); const cells=row.querySelectorAll('td');
      if(!data){ cells[0].textContent=pending?this._t('loading'):this._t('noData'); for(let i=1;i<cells.length;i++) cells[i].textContent='—'; continue; }
      cells[0].textContent=this._euro(data.actual);
      cells[1].textContent=this._euro(data.importCost);
      cells[2].textContent=this._euro(-data.earned);
    }
    const d=this._periodData||this._today;
    let detail = d ? this._t('detail', this._kwh(d.imported), this._kwh(d.exported), `€ ${EXPORT_FEE.toFixed(4)}`) : '';
    if (d && d.hasGas) {
      detail += ` · ${this._t('gas')||'Gas'}: ${Number(d.gasKwh||0).toFixed(1)} kWh (${Number(d.gasM3||0).toFixed(1)} m³), ${this._euro(d.gasCost)}`;
      detail += ` [${this._t('hotWater')||'Warm water'} ${Number(d.gasHotwaterM3||0).toFixed(2)} m³ + ${this._t('heating')||'Verwarming'} ${Number(d.gasHeatingM3||0).toFixed(2)} m³ · ${this._t('water')||'Water'} ${Number(d.gasWaterM3||0).toFixed(2)} m³]`;
    }
    root.querySelector('.detail').textContent = detail;
    this._renderGraph();
  }

  _renderGraph(){
    const svg=this.shadowRoot?.querySelector('.cost-chart'); if(!svg) return;
    const data=this._daily||[]; if(!data.length){ const nd=this._t('noData'); svg.innerHTML=`<text x="300" y="110" text-anchor="middle" fill="var(--secondary-text-color)" font-size="12">${nd}</text>`; return; }
    const W=600,H=220,padL=45,padR=10,padT=10,padB=28;
    const hasGas = !!((this._periodData&&this._periodData.hasGas)||(this._today&&this._today.hasGas));
    const gasLegend = this.shadowRoot?.querySelector('#gasLegend');
    if (gasLegend) gasLegend.style.display = hasGas ? '' : 'none';
    const enabled=new Set(); this.shadowRoot.querySelectorAll('#cost-legend input[data-series]').forEach(cb=>{ if(cb.checked && (cb.dataset.series!=='gas' || hasGas)) enabled.add(cb.dataset.series); });
    // stacked bars: import_cost + fixed on positive side, export_value on negative side
    const showImp=enabled.has('import_cost'), showFix=enabled.has('fixed'), showExp=enabled.has('export_value'), showNet=enabled.has('net'), showGas=hasGas && enabled.has('gas');
    let maxY=0, minY=0;
    for(const d of data){
      const pos=(showImp?Number(d.import_cost||0):0)+(showFix?Number(d.fixed||0):0);
      const neg= showExp ? -Number(d.export_value||0) : 0;
      const net=Number(d.actual||0);
      const gas= showGas ? Number(d.gasCost||0) : 0;
      if(pos>maxY) maxY=pos; if(neg<minY) minY=neg;
      if(showNet){ if(net>maxY) maxY=net; if(net<minY) minY=net; }
      if(showGas){ if(gas>maxY) maxY=gas; if(gas<minY) minY=gas; }
    }
    if(maxY===0 && minY===0) maxY=1;
    const rangeY=Math.max(1, maxY-minY);
    const y=(v)=>H-padB-((v-minY)/rangeY)*(H-padT-padB);
    const n=data.length; const band=(W-padL-padR)/Math.max(1,n); const barW=Math.max(2, Math.min(40, band*0.7));
    const xCenter=(i)=>padL + i*band + band/2;

    let grid='';
    for(let g=0;g<=4;g++){ const gv=minY+rangeY*g/4; const gy=y(gv); grid+=`<line x1="${padL}" y1="${gy}" x2="${W-padR}" y2="${gy}" stroke="var(--divider-color,#555)" stroke-dasharray="3 3"/>`; grid+=`<text x="${padL-4}" y="${gy+4}" text-anchor="end" fill="var(--secondary-text-color)" font-size="10">€${gv.toFixed(0)}</text>`; }
    if(minY<0 && maxY>0){ const zy=y(0); grid+=`<line x1="${padL}" y1="${zy}" x2="${W-padR}" y2="${zy}" stroke="var(--secondary-text-color,#888)" stroke-dasharray="2 2"/>`; }

    let bars='';
    for(let i=0;i<n;i++){
      const d=data[i]; const xc=xCenter(i); const left=xc-barW/2;
      let posBase=0;
      if(showImp){ const v=Number(d.import_cost||0); const y0=y(posBase), y1=y(posBase+v); bars+=`<rect x="${left}" y="${Math.min(y0,y1)}" width="${barW}" height="${Math.abs(y0-y1)}" fill="var(--energy-grid-consumption-color,#488fc2)" opacity="0.9"><title>${d.day} import €${v.toFixed(2)}</title></rect>`; posBase+=v; }
      if(showFix){ const v=Number(d.fixed||0); const y0=y(posBase), y1=y(posBase+v); bars+=`<rect x="${left}" y="${Math.min(y0,y1)}" width="${barW}" height="${Math.abs(y0-y1)}" fill="#ffb74d" opacity="0.9"><title>${d.day} fixed €${v.toFixed(2)}</title></rect>`; posBase+=v; }
      if(showExp){ const v=-Number(d.export_value||0); const y0=y(0), y1=y(v); bars+=`<rect x="${left}" y="${Math.min(y0,y1)}" width="${barW}" height="${Math.abs(y0-y1)}" fill="var(--energy-grid-return-color,#8353d1)" opacity="0.9"><title>${d.day} export €${(-v).toFixed(2)}</title></rect>`; }
    }
    // gas cost red line (only when gas was actually consumed)
    let gasPath='';
    if(showGas && n>0){
      const pts=data.map((d,i)=>`${xCenter(i).toFixed(1)},${y(Number(d.gasCost||0)).toFixed(1)}`).join(' ');
      gasPath = `<polyline fill="none" stroke="var(--energy-gas-color,#8E021B)" stroke-width="2.2" points="${pts}" />`;
    }
    // net line overlay
    let netPath='';
    if(showNet && n>0){ netPath = `<polyline fill="none" stroke="var(--primary-color,#03a9f4)" stroke-width="2" points="${data.map((d,i)=>`${xCenter(i).toFixed(1)},${y(Number(d.actual||0)).toFixed(1)}`).join(' ')}" />`; }

    let labels=''; for(let i=0;i<n;i+=Math.max(1,Math.ceil(n/8))){ const d=data[i].day; let lbl=d; if(d.includes(' ')) lbl=d.slice(11,16); else if(d.length===10) lbl=d.slice(5); else if(d.length===7) lbl=d.slice(2); labels+=`<text x="${xCenter(i).toFixed(1)}" y="${H-6}" text-anchor="middle" fill="var(--secondary-text-color)" font-size="10">${lbl}</text>`; }
    // invisible hit areas
    let hits=''; for(let i=0;i<n;i++){ const xc=xCenter(i); hits+=`<rect class="hit" data-i="${i}" x="${(xc-band/2).toFixed(1)}" y="${padT}" width="${band.toFixed(1)}" height="${(H-padT-padB).toFixed(1)}" fill="transparent"></rect>`; }
    svg.innerHTML = grid + bars + gasPath + netPath + labels + hits;
    const tip = this.shadowRoot.querySelector('.chart-tip');
    const showTip = (ev, idx) => {
      const d=data[idx]; if(!d||!tip) return;
      const imp=Number(d.import_cost||0), fix=Number(d.fixed||0), exp=Number(d.export_value||0), net=Number(d.actual||0);
      const gasLine = hasGas ? `<br>${this._t('gas')||'Gas'}: €${Number(d.gasCost||0).toFixed(2)} (${Number(d.gasKwh||0).toFixed(1)} kWh / ${Number(d.gasM3||0).toFixed(2)} m³)` + `<br>${this._t('hotWater')||'Warm water'} ${Number(d.gasHotwaterM3||0).toFixed(2)} m³ + ${this._t('heating')||'Verwarming'} ${Number(d.gasHeatingM3||0).toFixed(2)} m³ · ${this._t('water')||'Water'} ${Number(d.gasWaterM3||0).toFixed(2)} m³` : '';
      tip.innerHTML = `<b>${d.day}</b><br>Import: €${imp.toFixed(2)}<br>${this._t('fixedCosts')}: €${fix.toFixed(2)}<br>Export: €${exp.toFixed(2)}${gasLine}<br>${this._t('netCost')}: €${net.toFixed(2)}`;
      tip.style.display='block';
      const r = svg.getBoundingClientRect();
      const x = (ev.clientX - r.left); const y = (ev.clientY - r.top);
      tip.style.left = Math.min(x+10, r.width-160) + 'px';
      tip.style.top = Math.max(0, y-10) + 'px';
    };
    svg.querySelectorAll('.hit').forEach(el=>{
      el.addEventListener('mousemove',(ev)=>showTip(ev, Number(el.dataset.i)));
      el.addEventListener('mouseleave',()=>{ if(tip) tip.style.display='none'; });
      el.addEventListener('mouseenter',(ev)=>showTip(ev, Number(el.dataset.i)));
    });
  }
}

if (typeof customElements !== "undefined" && !customElements.get("goodwe-tou-savings-card")) {
  customElements.define("goodwe-tou-savings-card", GoodweTouSavingsCard);
}
