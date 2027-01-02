/* goodwe-tou-energy-cost-card – Energy-dashboard style bars, but in €.
 * Values use the same HA Energy/overview theme colors:
 * grid consumption #488fc2, grid return #8353d1, solar #ff9800,
 * battery in #f06292, battery out #4db6ac, gas #8E021B.
 */
const CARD_VERSION = "4.4.63";

const normalizeCardTitle = (value) => {
  let text = String(value || "").replace(/\s+/g, " ").trim();
  // Remove legacy repeated "(Day Ahead)" suffixes; the title already describes
  // the day-ahead planning context.
  text = text.replace(/\s*\(\s*day[- ]ahead\s*\)\s*$/i, "").trim();
  return text;
};
const GRID_IMPORT = ['sensor.p1_meter_energy_import_tariff_1','sensor.p1_meter_energy_import_tariff_2'];
const GRID_EXPORT = ['sensor.p1_meter_energy_export_tariff_1','sensor.p1_meter_energy_export_tariff_2'];
const PV = ['sensor.total_pv_generation','sensor.envoy_122017039973_lifetime_energy_production'];
const BATT_OUT = ['sensor.total_battery_discharge'];
const BATT_IN = ['sensor.total_battery_charge'];
const LOAD = ['sensor.total_load'];
const PRICE = 'sensor.goodwe_time_of_use_stroomprijzen';
const COLORS = {
  grid: 'var(--energy-grid-consumption-color, #488fc2)',
  solar: 'var(--energy-solar-color, #ff9800)',
  battery: 'var(--energy-battery-out-color, #4db6ac)',
  battCharge: 'var(--energy-battery-in-color, #f06292)',
  export: 'var(--energy-grid-return-color, #8353d1)',
  gas: 'var(--energy-gas-color, #8E021B)',
};

const pad=n=>String(n).padStart(2,'0');
const dk=d=>`${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`;
const finite=v=>{ if(v===null||v===undefined||v==='') return null; const n=Number(v); return Number.isFinite(n)?n:null; };

function priceMap(state){ const m=new Map(); const rows=Array.isArray(state?.attributes?.prices)?state.attributes.prices:[]; for(const r of rows){ const p=finite(r?.price); const t=new Date(String(r?.time||'').replace(' ','T')); if(p==null||Number.isNaN(t.getTime())) continue; const h=`${dk(t)}|${t.getHours()}`; if(!m.has(h)) m.set(h,[]); m.get(h).push(p);} const out=new Map(); for(const [k,arr] of m) out.set(k, arr.reduce((a,b)=>a+b,0)/arr.length); return out; }
function priceFor(map,date,hour,fallback){ return map.get(`${dk(date)}|${hour}`) ?? fallback ?? 0; }
function unitFactor(hass, id){ const u = (hass?.states?.[id]?.attributes?.unit_of_measurement||'').toLowerCase(); if(u==='wh') return 0.001; if(u==='mwh') return 1000; return 1; } // -> kWh
function sumChange(res, hass){ const byHour=new Map(); for(const [id, arr] of Object.entries(res||{})){ const f=unitFactor(hass,id); for(const row of (arr||[])){ const t=new Date(row.start); if(Number.isNaN(t.getTime())) continue; const h=t.getHours(); const v=finite(row.change); if(v==null) continue; byHour.set(h,(byHour.get(h)||0)+Math.max(0,v)*f); } } return byHour; }

class GoodweTouEnergyCostCard extends HTMLElement {
  constructor(){ super(); this.attachShadow({mode:'open'}); this._hass=null; this._timer=null; this._built=false; this._days=[]; this._mode='cost'; this._langOverride=null; this._title=null; this._renderLang=null; }
  setConfig(c){ this._config=c||{}; const base=String(this._config.language||'').toLowerCase().replace('_','-').split('-')[0]; this._langOverride=(base==='nl'||base==='en'||base==='de')?base:null; this._title=this._config.title||null; }
  connectedCallback(){
    this._render();
    this._timer=setInterval(()=>this._load(),5*60*1000);
    if(this._rows48) this._draw();
    else if(this._hass) this._load();
  }
  disconnectedCallback(){ if(this._timer) clearInterval(this._timer); this._timer=null; }
  _locale(){ return this._hass?.locale?.language || this._hass?.language || undefined; }
  _fmtDate(d, opts){ try{ return new Intl.DateTimeFormat(this._locale(), opts).format(d); } catch(e){ return d.toLocaleDateString(); } }
  _fmtDateTime(d, opts){ try{ return new Intl.DateTimeFormat(this._locale(), opts).format(d); } catch(e){ return d.toLocaleString(); } }
  _fmtRelease(ts){
    const d = ts ? new Date(ts) : null;
    if(!d || isNaN(d.getTime())) return '';
    return this._fmtDateTime(d, {day:'2-digit', month:'2-digit', year:'numeric', hour:'2-digit', minute:'2-digit'});
  }
  _lang(){ if(this._langOverride) return this._langOverride; return window.goodweTouLang?window.goodweTouLang(this._hass):'en'; }
  _t(k, fb){ const lang=this._lang(); const d=(window.GOODWE_TOU_I18N&&(window.GOODWE_TOU_I18N[lang]||window.GOODWE_TOU_I18N.en))||{}; const e=(window.GOODWE_TOU_I18N&&window.GOODWE_TOU_I18N.en)||{}; return d[k]||e[k]||fb||k; }
  set hass(h){
    this._hass=h;
    const lang=this._lang();
    if(this._built && this._renderLang && lang!==this._renderLang){ this._built=false; }
    if(!this._built) this._render();
    const now=Date.now();
    if(!this._lastLoad || (now-this._lastLoad)>5*60*1000) this._load();
    else if(this._rows48 && !this.shadowRoot?.querySelector('svg.chart path,svg.chart rect')) this._draw();
  }
  async _stats(ids,start,end,period='hour'){
    const exist=ids.filter(id=>this._hass?.states?.[id]); if(!exist.length) return {};
    return await this._hass.callWS({type:'recorder/statistics_during_period', start_time:start.toISOString(), end_time:end.toISOString(), statistic_ids:exist, period, types:['change']});
  }
  async _socHistory(entityId,start,end){
    try{
      const hist = await this._hass.callWS({type:'history/history_during_period', start_time:start.toISOString(), end_time:end.toISOString(), entity_ids:[entityId], minimal_response:true, no_attributes:true});
      const rows=(hist&&hist[entityId])||[];
      return rows.map(r=>({t:new Date(r.lu*1000||r.last_updated||r.lc*1000), soc:Number(r.s)})).filter(p=>Number.isFinite(p.soc)&&!Number.isNaN(p.t.getTime()));
    }catch(e){ return []; }
  }
  async _load(){
    if(!this._hass||this._loading) return; this._loading=true;
    try{
      const now=new Date();
      const dayMode = this._config?.day; // 'today' | 'tomorrow' | undefined(rolling)
      let startHour, endHour;
      if(dayMode === 'today' || dayMode === 'tomorrow'){
        startHour = new Date(now.getFullYear(),now.getMonth(),now.getDate(),0,0,0,0);
        if(dayMode==='tomorrow') startHour.setDate(startHour.getDate()+1);
        endHour = new Date(startHour); endHour.setDate(endHour.getDate()+1);
      } else {
        startHour = new Date(now.getFullYear(),now.getMonth(),now.getDate(),0,0,0,0); // today 00:00 (same as TOU planning)
        endHour = new Date(startHour); endHour.setDate(endHour.getDate()+2); endHour.setHours(0,0,0,0); // tomorrow end (48h)
      }
      const start = new Date(startHour); const end = new Date(endHour);
      const [imp,exp,pv,bat,batIn,loadRes] = await Promise.all([
        this._stats(GRID_IMPORT,start,end,'hour'),
        this._stats(GRID_EXPORT,start,end,'hour'),
        this._stats(PV,start,end,'hour'),
        this._stats(BATT_OUT,start,end,'hour'),
        this._stats(BATT_IN,start,end,'hour'),
        this._stats(LOAD,start,end,'5minute'),
      ]);
      // sumChange keyed by hour only loses day info; rebuild with day|hour key
      const sumByKey=(res)=>{ const m=new Map(); for(const [id, arr] of Object.entries(res||{})){ const f=unitFactor(this._hass,id); for(const row of (arr||[])){ const t=new Date(row.start); if(Number.isNaN(t.getTime())) continue; const k=dk(t)+'|'+t.getHours(); const v=finite(row.change); if(v==null) continue; m.set(k,(m.get(k)||0)+Math.max(0,v)*f); } } return m; };
      const imK=sumByKey(imp), exK=sumByKey(exp), pvK=sumByKey(pv), batK=sumByKey(bat), batInK=sumByKey(batIn), loadK=sumByKey(loadRes);
      const has = (k)=> (imK.has(k)||exK.has(k)||pvK.has(k)||batK.has(k)||batInK.has(k));

      // Gas: optional, converted m3 → kWh with the caloric value and added to
      // the cost totals; hidden completely when there is no gas consumption.
      const planStateForGas = Object.values(this._hass?.states || {}).find((st) => st.entity_id?.startsWith('sensor.') && st.entity_id?.endsWith('_plan') && st.attributes?.fixed_price !== undefined);
      const gasPricing = (planStateForGas?.attributes?.pricing) || {};
      let gasEntity = gasPricing.gas_entity || this._config?.gas_entity || '';
      if (!gasEntity || !this._hass.states[gasEntity]) {
        gasEntity = Object.values(this._hass?.states || {}).find((st) => st.entity_id?.startsWith('sensor.') && st.attributes?.device_class === 'gas')?.entity_id || '';
      }
      const gasCal = Number(gasPricing.gas_calorific_kwh_per_m3 ?? this._config?.gas_calorific_kwh_per_m3 ?? 9.8) || 9.8;
      const gasPrice = Number(gasPricing.gas_price_per_m3 ?? this._config?.gas_price_per_m3 ?? 0.65) || 0;
      this._gasCal = gasCal;
      this._gasPrice = gasPrice;
      let gasDays = new Map();
      let gasHourM3 = new Map();
      if (gasEntity) {
        try {
          const fmtDay = (d) => dk(d);
          const sday = new Date(startHour.getFullYear(), startHour.getMonth(), startHour.getDate());
          const eday = new Date(endHour.getFullYear(), endHour.getMonth(), endHour.getDate());
          const gresp = await this._hass.callWS({type:'call_service', domain:'goodwe_tou', service:'get_gas_series', service_data:{start:fmtDay(sday), end:fmtDay(eday)}, return_response:true});
          const gpayload = gresp?.response || gresp || {};
          for (const d of (gpayload.days || [])) gasDays.set(d.day, d);
          const gstats = await this._stats([gasEntity], startHour, end, 'hour');
          const addGasStat = (res, factor=1) => {
            for (const [id, arr] of Object.entries(res || {})) {
              const u = String(this._hass?.states?.[id]?.attributes?.unit_of_measurement || '').toLowerCase();
              const f = (u.includes('ft') || u === 'cft') ? 0.0283168466 : 1;
              for (const row of (arr || [])) {
                const t = new Date(row.start); const v = finite(row.change);
                if (Number.isNaN(t.getTime()) || v == null) continue;
                const k = dk(t) + '|' + t.getHours();
                gasHourM3.set(k, (gasHourM3.get(k) || 0) + Math.max(0, v) * f * factor);
              }
            }
          };
          addGasStat(gstats);
        } catch (e) { gasDays = new Map(); gasHourM3 = new Map(); }
      }

      const pm=priceMap(this._hass.states[PRICE]);
      const fallback=finite(this._hass.states[PRICE]?.state) ?? 0;
      const pRows=Array.isArray(this._hass.states[PRICE]?.attributes?.prices)?this._hass.states[PRICE].attributes.prices:[];
      this._quarterPrices = pRows.map(r=>{ const t=new Date(String(r?.time||'').replace(' ','T')); const p=finite(r?.price); return (p!=null && !Number.isNaN(t.getTime())) ? {t,p} : null; }).filter(Boolean);
      const prof=this._hass.states['sensor.goodwe_time_of_use_verbruiksprofiel'];
      const load=Array.isArray(prof?.attributes?.load) && prof.attributes.load.length===96 ? prof.attributes.load.map(v=>Number(v)||0) : null;
      const pvToday = finite(this._hass.states['sensor.energy_production_today']?.state) ?? 0;
      const pvTomorrow = finite(this._hass.states['sensor.energy_production_tomorrow']?.state) ?? 0;
      const hours=Array.from({length:9},(_,i)=>8+i);
      const weights=hours.map(hh=>Math.max(0,Math.sin(Math.PI*((hh+0.5-8)/9))));
      const sw=weights.reduce((a,b)=>a+b,0)||1;
      const pvByHFor=(total)=>{ const m={}; hours.forEach((hh,i)=>m[hh]=total*weights[i]/sw); return m; };
      const pvTodayH=pvByHFor(pvToday), pvTomH=pvByHFor(pvTomorrow);

      // plan/export config
      const planState = Object.values(this._hass?.states || {}).find((st) => st.entity_id?.startsWith('sensor.') && st.entity_id?.endsWith('_plan') && st.attributes?.fixed_price !== undefined);
      const pa = (planState && planState.attributes) || {};
      const fixedPrice = Number(pa.fixed_price);
      const fixed = (Number.isFinite(fixedPrice) && fixedPrice > 0) ? fixedPrice : 0.5;
      const exportEntity = pa.export_price_entity || this._config?.export_price_entity;
      const exportState = exportEntity ? this._hass.states[exportEntity] : null;
      const exportPrice = finite(exportState?.state);
      const expP = (exportPrice!=null ? exportPrice : 0);
      const battWear = finite(pa.battery_cost_per_kwh ?? pa.battery_cost ?? pa.battery_wear_cost_per_kwh) ?? 0;
      this._battWear = battWear;

      const hoursCount = Math.max(1, Math.round((endHour-startHour)/3600000));
      const rows=[];
      for(let i=0;i<hoursCount;i++){
        const t=new Date(startHour); t.setHours(t.getHours()+i);
        const h=t.getHours(); const dayKey=dk(t); const k=dayKey+'|'+h;
        const p=priceFor(pm,t,h,fallback);
        const isFuture = t > now;
        const actual = has(k);
        const profileLoadKwh=load? (load[h*4]+load[h*4+1]+load[h*4+2]+load[h*4+3]) : 0;
        const loadKwh=(!isFuture && loadK.has(k)) ? loadK.get(k) : profileLoadKwh;
        const dayDate = new Date(t.getFullYear(),t.getMonth(),t.getDate());
        const todayDate = new Date(now.getFullYear(),now.getMonth(),now.getDate());
        const diffDays = Math.round((dayDate-todayDate)/86400000);
        const pvKwhEst = diffDays<=0 ? (pvTodayH[h]||0) : (pvTomH[h]||0);
        const gasDay = gasDays.get(dayKey) || null;
        const dayGasTotal = Number(gasDay?.m3 ?? gasDay?.forecast_m3 ?? 0) || 0;
        const dayGasHwShare = dayGasTotal > 0 ? Math.max(0, Number(gasDay?.hotwater_m3 || 0)) / dayGasTotal : 0;
        if(actual && !isFuture){
          const grid=imK.get(k)||0; const exportKwh=exK.get(k)||0; const pvKwh=pvK.get(k)||0; const batt=batK.get(k)||0; const battIn=batInK.get(k)||0;
          const solarHome=Math.max(0, pvKwh - exportKwh);
          const expP = (exportPrice!=null ? exportPrice : 0);
          const gasM3 = gasHourM3.get(k) || 0;
          const gasHotwaterM3 = gasM3 * dayGasHwShare;
          const gasHeatingM3 = Math.max(0, gasM3 - gasHotwaterM3);
          const gasWaterM3 = Math.max(0, Number(gasDay?.water_m3 || 0)) / 24;
          rows.push({t,h, grid, solarHome, batt, battIn, exportKwh, p, gridCost:grid*p, solarValue:solarHome*p, battCost:batt*battWear, battInCost:0, exportValue:exportKwh*expP, gridKwh:grid, solarKwh:solarHome, battKwh:batt, battInKwh:battIn, exportKwh2:exportKwh, pvTotalKwh:pvKwh, pvTotalValue:pvKwh*p, battWear, estimated:false, loadKwh, gasM3, gasKwh:gasM3*gasCal, gasCost:gasM3*gasPrice, gasEstimated:false, gasHotwaterM3, gasHeatingM3, gasWaterM3});
        } else {
          const pvKwh=pvKwhEst;
          const solarHome=Math.min(pvKwh, loadKwh);
          const grid=Math.max(0, loadKwh - solarHome);
          const exportKwh=Math.max(0, pvKwh - solarHome);
          const expP = (exportPrice!=null ? exportPrice : 0);
          const gasM3 = dayGasTotal / 24;
          const gasHotwaterM3 = Math.max(0, Number(gasDay?.hotwater_m3 ?? gasM3 * 24 * dayGasHwShare)) / 24;
          const gasHeatingM3 = Math.max(0, Number(gasDay?.heating_m3 ?? (gasM3 * 24 - gasHotwaterM3 * 24))) / 24;
          const gasWaterM3 = Math.max(0, Number(gasDay?.water_m3 || 0)) / 24;
          rows.push({t,h, grid, solarHome, batt:0, battIn:0, exportKwh, p, gridCost:grid*p, solarValue:solarHome*p, battCost:0, battInCost:0, exportValue:exportKwh*expP, gridKwh:grid, solarKwh:solarHome, battKwh:0, battInKwh:0, exportKwh2:exportKwh, pvTotalKwh:pvKwh, pvTotalValue:pvKwh*p, battWear, estimated:true, loadKwh, gasM3, gasKwh:gasM3*gasCal, gasCost:gasM3*gasPrice, gasEstimated:true, gasHotwaterM3, gasHeatingM3, gasWaterM3});
        }
      }
      // cumulative per day
      let cumNet=0, cumFixed=0, cumNetKwh=0, cumLoadKwh=0, cumGas=0, cumGasKwh=0, lastDay='';
      let totalGasM3 = 0;
      for(const r of rows){
        const day=dk(r.t);
        if(day!==lastDay){ cumNet=0; cumFixed=0; cumNetKwh=0; cumLoadKwh=0; cumGas=0; cumGasKwh=0; lastDay=day; }
        const net = (r.gridCost||0) - (r.exportValue||0) + (r.gasCost||0);
        const netKwh = (r.gridKwh||0) - (r.exportKwh2||0) + (r.gasKwh||0);
        r.cumNet = cumNet;
        r.cumFixed = cumFixed;
        r.cumNetKwh = cumNetKwh;
        r.cumLoadKwh = cumLoadKwh;
        r.cumGas = cumGas;
        r.cumGasKwh = cumGasKwh;
        cumNet += net;
        cumFixed += (r.loadKwh||0) * fixed;
        cumNetKwh += netKwh;
        cumLoadKwh += (r.loadKwh||0);
        cumGas += (r.gasCost||0);
        cumGasKwh += (r.gasKwh||0);
        totalGasM3 += (r.gasM3||0);
      }
      this._hasGas = totalGasM3 > 0.005;
      this._gasTotalM3 = totalGasM3;
      this._hasGasOnly = this._hasGas;
      this._fixedPrice=fixed;
      // detect missing tomorrow prices / release info
      const tomorrow = new Date(now.getFullYear(),now.getMonth(),now.getDate()+1);
      const tomKey = dk(tomorrow);
      const priceState = this._hass.states[PRICE];
      const hasTomorrowPrices = Array.isArray(priceState?.attributes?.prices)
        && priceState.attributes.prices.some(r => String(r?.time||'').startsWith(tomKey));
      this._tomorrowPricesKnown = hasTomorrowPrices;
      this._priceUpdated = priceState?.attributes?.updated || null;
      const src = this._hass.states['select.goodwe_time_of_use_price_source'];
      this._priceSource = (src?.state && src.state !== 'unknown' && src.state !== 'unavailable') ? src.state : 'Tibber';
      this._rows48=rows; this._startHour=startHour; this._endHour=endHour; this._now=now; this._err=null;

      // SOC lines (real/adjusted actual + predicted)
      try{
        const socEntity = this._hass.states['sensor.battery_state_of_charge'] ? 'sensor.battery_state_of_charge' : 'sensor.goodwe_batterij_soc';
        const adjEntity = this._hass.states['sensor.goodwe_adjusted_soc'] ? 'sensor.goodwe_adjusted_soc' : (this._hass.states['sensor.goodwe_effective_soc'] ? 'sensor.goodwe_effective_soc' : null);
        const [real, adj] = await Promise.all([
          this._socHistory(socEntity, startHour, now),
          adjEntity ? this._socHistory(adjEntity, startHour, now) : Promise.resolve([]),
        ]);
        this._socReal = real;
        this._socAdjusted = adj;
        // predicted forecast
        let pred=[];
        try{
          const planState = Object.values(this._hass?.states || {}).find((st) => st.entity_id?.startsWith('sensor.') && st.entity_id?.endsWith('_plan') && st.attributes?.fixed_price !== undefined);
          const pa = (planState && planState.attributes) || {};
          const socNow = Number(this._hass.states[socEntity]?.state);
          const minSoc = Number(pa.min_soc); const maxSoc = Number(pa.max_soc);
          const prof=this._hass.states['sensor.goodwe_time_of_use_verbruiksprofiel'];
          const loadProfile=Array.isArray(prof?.attributes?.load) && prof.attributes.load.length===96 ? prof.attributes.load.map(v=>Number(v)||0) : undefined;
          const wins = [...(Array.isArray(pa.windows)?pa.windows:[]), ...((pa.tomorrow && Array.isArray(pa.tomorrow.windows))?pa.tomorrow.windows:[])];
          const data={soc_entity:socEntity, min_soc:Number.isFinite(minSoc)?minSoc:20, max_soc:Number.isFinite(maxSoc)?maxSoc:100};
          if(loadProfile) data.load_profile=loadProfile;
          if(wins.length) data.windows=wins;
          const resp = await this._hass.callWS({type:'call_service', domain:'goodwe_tou', service:'forecast_soc', service_data:data, return_response:true});
          const payload = resp?.response || resp || {};
          const toPoints = (arr)=> (arr||[]).map((point)=>{ const t=new Date(point.time); const soc=Number(point.soc); return Number.isNaN(soc)||Number.isNaN(t.getTime())?null:{t,soc}; }).filter(Boolean);
          pred = toPoints(payload.points);
          this._socPredLow = toPoints(payload.points_low);
          this._socPredHigh = toPoints(payload.points_high);
        }catch(e){ this._socPredLow=[]; this._socPredHigh=[]; }
        this._socPred = pred;
      }catch(e){ this._socReal=[]; this._socAdjusted=[]; this._socPred=[]; }
    } catch(e){ console.warn('energy-cost-card',e); this._rows48=[]; this._err=String(e).slice(0,180); }
    this._lastLoad=Date.now();
    this._loading=false; this._draw();
  }
  _render(){
    this._renderLang=this._lang();
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;width:100%;}
        ha-card{ padding:14px 16px; background: rgba(76,175,80,0.10) !important; border: 1px solid rgba(76,175,80,0.35); width:100%; box-sizing:border-box; }
        .head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:8px;flex-wrap:wrap}
        .title{font-size:1.05rem;font-weight:600}
        .subtitle{font-size:.72rem;color:var(--secondary-text-color);margin-top:2px}
        .tog button{font:inherit;font-size:.75rem;padding:4px 8px;border-radius:8px;border:1px solid var(--divider-color);background:transparent;color:var(--primary-text-color);cursor:pointer}
        .tog button.on{background:var(--primary-color);color:var(--text-primary-color,#fff)}
        .legend{display:flex;gap:14px;flex-wrap:wrap;font-size:.78rem;color:var(--secondary-text-color);margin:6px 0 10px}
        .dot{width:11px;height:11px;border-radius:2px;display:inline-block;margin-right:5px;vertical-align:middle}
        .days{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;width:100%}
        @media(max-width:1100px){.days{grid-template-columns:1fr}}
        .day{min-width:0;position:relative}
        .dtitle{font-size:.82rem;font-weight:600;color:var(--secondary-text-color);margin:2px 0 4px}
        svg{width:100%;height:330px;display:block}
        .note{font-size:.72rem;color:var(--secondary-text-color);margin-top:8px;white-space:pre-wrap}
        .tip{position:absolute;pointer-events:none;z-index:5;background:rgba(20,20,20,.92);color:#fff;border:1px solid #555;border-radius:6px;padding:6px 8px;font-size:11px;line-height:1.35;white-space:nowrap;display:none;max-width:320px}
      </style>
      <ha-card>
        <div class="head"><div><div class="title" id="title">${normalizeCardTitle(this._title || this._t('energyCostTitle','Energy costs'))} (V.${CARD_VERSION})</div><div class="subtitle" id="subtitle"></div></div>
          <div class="tog"><button id="bCost" class="on">€</button><button id="bKwh">kWh</button></div>
        </div>
        <div class="legend">
          <span><span class="dot" style="background:${COLORS.grid}"></span>${this._t('gridImport','Grid import')}</span>
          <span><span class="dot" style="background:${COLORS.battCharge}"></span>${this._t('batteryCharge','Battery charge')}</span>
          <span><span class="dot" style="background:${COLORS.solar}"></span>${this._t('solarSelfUse','Solar self-use')}</span>
          <span><span class="dot" style="background:${COLORS.solar};opacity:.45;border:1px solid ${COLORS.solar}"></span>${this._t('solarYieldTotal','Solar yield total (overlay)')}</span>
          <span><span class="dot" style="background:${COLORS.battery}"></span>${this._t('batteryDischarge','Battery discharge')}</span>
          <span><span class="dot" style="background:${COLORS.export}"></span>${this._t('exportBelow','Export')}</span>
          <span id="gasLegend" style="display:none"><span class="dot" style="background:${COLORS.gas}"></span>${this._t('gasLabel','Gas')}</span>
          <span><span class="dot" style="background:#ffffff"></span>${this._t('cumNetDay','Cum. net cost+revenue/day')}</span>
          <span><span class="dot" style="background:#9b59b6"></span>${this._t('cumFixedDay','Cum. load×fixed price/day')}</span>
          <span><span class="dot" style="background:#4caf50"></span>BMS SOC (${this._t('actual','Actual').toLowerCase()})</span>
          <span><span class="dot" style="background:#795548"></span>${this._t('adjusted_soc','Adjusted SOC')}</span>
          <span><span class="dot" style="background:#4caf50;opacity:.7"></span>SOC ${this._t('predicted','Predicted').toLowerCase()}</span>
          <span style="opacity:.7"><span class="dot" style="background:#888;border:1px dashed #aaa"></span>${this._t('estimated','estimated')}</span>
        </div>
        <div class="days" id="days"></div>
        <div class="note" id="note"></div>
      </ha-card>`;
    this._built=true;
    this.shadowRoot.getElementById('bCost').onclick=(e)=>{e.preventDefault();e.stopPropagation();this._mode='cost';this._syncBtns();this._draw();};
    this.shadowRoot.getElementById('bKwh').onclick=(e)=>{e.preventDefault();e.stopPropagation();this._mode='kwh';this._syncBtns();this._draw();};
  }
  _syncBtns(){
    this.shadowRoot.getElementById('bCost').classList.toggle('on', this._mode==='cost');
    this.shadowRoot.getElementById('bKwh').classList.toggle('on', this._mode==='kwh');
  }
  _draw(){
    const host=this.shadowRoot?.querySelector('#days'); if(!host) return;
    const rows=this._rows48||[];
    if(!rows.length){ host.innerHTML=`<div class="note">${this._err||'no data'}</div>`; return; }
    const cost=this._mode==='cost';
    const dayMode = this._config?.day;
    const noTomorrowPrices = dayMode==='tomorrow' && this._tomorrowPricesKnown === false;
    const C = noTomorrowPrices ? {grid:'#9a9a9a',solar:'#bdbdbd',battery:'#a8a8a8',battCharge:'#b0b0b0',export:'#8e8e8e',gas:COLORS.gas} : COLORS;
    const gasLegend = this.shadowRoot?.querySelector('#gasLegend');
    if (gasLegend) gasLegend.style.display = this._hasGas ? '' : 'none';
    const titleEl=this.shadowRoot?.querySelector('#title');
    const subtitleEl=this.shadowRoot?.querySelector('#subtitle');
    if(titleEl){
      titleEl.textContent = `${normalizeCardTitle(this._title || this._t('energyCostTitle','Energy costs'))} (V.${CARD_VERSION})`;
      let subtitle = '';
      if(noTomorrowPrices){
        subtitle = this._t('noTomorrowPrices','Nog geen nieuwe day-ahead prijzen bekend');
      } else {
        const relDate = this._priceUpdated ? new Date(this._priceUpdated) : null;
        let rel = '';
        if(relDate && !isNaN(relDate.getTime())){
          const dayDate = rows[0]?.t ? new Date(rows[0].t) : relDate;
          const shown = new Date(dayDate.getFullYear(), dayDate.getMonth(), dayDate.getDate(), relDate.getHours(), relDate.getMinutes(), 0, 0);
          rel = this._fmtRelease(shown.toISOString());
        }
        const src = this._priceSource || 'Tibber';
        subtitle = rel
          ? `${src} ${this._t('pricesOf','prijzen van')} ${rel}`
          : `${src} ${this._t('pricesWord','prijzen')}`;
      }
      if(subtitleEl){ subtitleEl.textContent = subtitle; subtitleEl.style.display = subtitle ? '' : 'none'; }
      titleEl.title = subtitle;
    }
    host.innerHTML = `<div class="day" id="daywrap" style="grid-column:1/-1"><svg class="chart" viewBox="0 0 1400 350" preserveAspectRatio="none"></svg><div class="tip" id="tip"></div></div>`;
    const svg=host.querySelector('svg.chart');
    const tip=host.querySelector('#tip');
    const wrap=host.querySelector('#daywrap');
    const W=1400,H=350,pL=58,pR=10,pT=18,pB=34;
    // Positive = grid/batt charge (side-by-side). Negative = solar/batt discharge/export (side-by-side)
    let maxPos=0,maxNeg=0;
    for(const r of rows){
      const pvTot = cost?(r.pvTotalValue||0):(r.pvTotalKwh||0);
      const up=Math.max(cost?r.gridCost:r.gridKwh, cost?(r.battInCost||0):(r.battInKwh||0), pvTot);
      const down=Math.max(cost?r.solarValue:r.solarKwh, cost?r.battCost:r.battKwh, cost?r.exportValue:r.exportKwh2);
      if(up>maxPos)maxPos=up; if(down>maxNeg)maxNeg=down;
    }
    maxPos=Math.max(0.1,maxPos); maxNeg=Math.max(0.1,maxNeg);
    const _ss = this._config?.sharedScale;
    const _dayKey = (this._config?.day || '_single') + '|' + this._mode;
    if(_ss){
      const prev=_ss[_dayKey]||{};
      _ss[_dayKey] = {...prev, maxPos, maxNeg};
      let cPos=0,cNeg=0; for(const [k,v] of Object.entries(_ss)){ if(!k.endsWith('|'+this._mode)) continue; if(v&&v.maxPos>cPos) cPos=v.maxPos; if(v&&v.maxNeg>cNeg) cNeg=v.maxNeg; }
      if(cPos>0) maxPos=cPos; if(cNeg>0) maxNeg=cNeg;
    }
    const plotH=H-pT-pB; const negH=Math.min(plotH*0.45, (maxNeg/(maxPos+maxNeg))*plotH); const posH=plotH-negH;
    const y0 = pT + posH;
    const yPos=v=> y0 - (Math.max(0,v)/maxPos)*posH;
    const yNeg=v=> y0 + (Math.max(0,v)/maxNeg)*negH;
    const band=(W-pL-pR)/rows.length;
    let out='';
    for(let g=0;g<=4;g++){ const gv=maxPos*g/4; const yy=yPos(gv); out+=`<line x1="${pL}" y1="${yy.toFixed(1)}" x2="${W-pR}" y2="${yy.toFixed(1)}" stroke="var(--divider-color,#555)" stroke-dasharray="3 3"/>`; out+=`<text x="${pL-4}" y="${(yy+4).toFixed(1)}" text-anchor="end" fill="var(--secondary-text-color)" font-size="10">${cost?'€':''}${gv.toFixed(cost?2:1)}</text>`; }
    for(let g=1;g<=2;g++){ const gv=maxNeg*g/2; const yy=yNeg(gv); out+=`<line x1="${pL}" y1="${yy.toFixed(1)}" x2="${W-pR}" y2="${yy.toFixed(1)}" stroke="var(--divider-color,#555)" stroke-dasharray="3 3" opacity="0.5"/>`; out+=`<text x="${pL-4}" y="${(yy+4).toFixed(1)}" text-anchor="end" fill="var(--secondary-text-color)" font-size="9">-${cost?'€':''}${gv.toFixed(cost?2:1)}</text>`; }
    out+=`<line x1="${pL}" y1="${y0.toFixed(1)}" x2="${W-pR}" y2="${y0.toFixed(1)}" stroke="var(--secondary-text-color,#888)" opacity="0.6"/>`;
    if(noTomorrowPrices){
      out+=`<text x="${(pL+W-pR)/2}" y="${pT+42}" text-anchor="middle" fill="#d0d0d0" font-size="16" font-weight="700">${this._t('noTomorrowPrices','Nog geen nieuwe day ahead prijzen bekend')}</text>`;
    }
    // day boundaries
    rows.forEach((r,i)=>{
      if(i===0 || r.h===0){
        const x=pL+i*band;
        if(i>0) out+=`<line x1="${x.toFixed(1)}" y1="${pT}" x2="${x.toFixed(1)}" y2="${H-pB}" stroke="var(--secondary-text-color,#888)" stroke-dasharray="4 3" opacity="0.6"/>`;
        const label = this._fmtDate(r.t,{weekday:'short', day:'2-digit', month:'2-digit'});
        out+=`<text x="${(x+6).toFixed(1)}" y="${pT-4}" text-anchor="start" fill="var(--secondary-text-color)" font-size="11">${label}</text>`;
      }
    });
    // now marker (behind bars)
    const now=this._now||new Date();
    const start=this._startHour||rows[0].t;
    const nowIdx=(now-start)/3600000;
    let nowMark='';
    if(nowIdx>=0 && nowIdx<=rows.length){
      const nx=pL+nowIdx*band;
      nowMark += `<line x1="${nx.toFixed(1)}" y1="${pT}" x2="${nx.toFixed(1)}" y2="${H-pB}" stroke="var(--primary-color,#03a9f4)" stroke-width="1.5" opacity="0.45"/>`;
      nowMark += `<text x="${(nx+3).toFixed(1)}" y="${H-2}" fill="var(--primary-color,#03a9f4)" font-size="9">${this._t('nowLabel','now')}</text>`;
    }
    out += nowMark;
    rows.forEach((r,i)=>{
      const x=pL+i*band+band*0.1;
      const bw=Math.max(1, band*0.8);
      // above zero: grid + batt charge side by side
      const posSegs=[['grid',cost?r.gridCost:r.gridKwh,C.grid],['batt_charge',cost?(r.battInCost||0):(r.battInKwh||0),C.battCharge]];
      const posN=posSegs.length; const sw=bw/posN;
      posSegs.forEach(([k,v,color],j)=>{ if(v<=0) return; const xx=x+j*sw; const y1=yPos(v); const h=Math.max(0.5,y0-y1); const op=r.estimated?0.35:0.92; out+=`<rect x="${xx.toFixed(1)}" y="${y1.toFixed(1)}" width="${Math.max(1,sw-0.5).toFixed(1)}" height="${h.toFixed(1)}" fill="${color}" opacity="${op}"${r.estimated?' stroke="'+color+'" stroke-dasharray="2 2"':''}><title>${r.t.toLocaleString()} ${k}${r.estimated?' (est)':''} ${cost?'€':''}${v.toFixed(3)}${cost?'':' kWh'} price ${r.p.toFixed(3)}</title></rect>`; });
      // below zero: solar, batt discharge, export side by side
      const negSegs=[['solar',cost?r.solarValue:r.solarKwh,C.solar],['batt_discharge',cost?r.battCost:r.battKwh,C.battery],['export',cost?r.exportValue:r.exportKwh2,C.export]];
      const negN=negSegs.length;
      negSegs.forEach(([k,v,color],j)=>{ if(v<=0) return; const xx=x+j*sw; const y2=yNeg(v); const h=Math.max(0.5,y2-y0); const op=r.estimated?0.35:(k==='export'?0.7:0.92); out+=`<rect x="${xx.toFixed(1)}" y="${y0.toFixed(1)}" width="${Math.max(1,sw-0.5).toFixed(1)}" height="${h.toFixed(1)}" fill="${color}" opacity="${op}"${r.estimated?' stroke="'+color+'" stroke-dasharray="2 2"':''}><title>${r.t.toLocaleString()} ${k}${r.estimated?' (est)':''} -${cost?'€':''}${v.toFixed(3)}${cost?'':' kWh'} price ${r.p.toFixed(3)}</title></rect>`; });
      if(r.h%3===0) out+=`<text x="${(x+bw/2).toFixed(1)}" y="${H-6}" text-anchor="middle" fill="var(--secondary-text-color)" font-size="9">${pad(r.h)}</text>`;
    });
    // Solar yield overlay (bell curve), positive, transparent
    const pvPts = rows.map((r,i)=>({x:pL+i*band+band*0.5, y:yPos(cost?(r.pvTotalValue||0):(r.pvTotalKwh||0)), v:(cost?(r.pvTotalValue||0):(r.pvTotalKwh||0))}));
    if(pvPts.some(p=>p.v>0.001)){
      let d=`M ${pvPts[0].x.toFixed(1)} ${y0.toFixed(1)} L ${pvPts[0].x.toFixed(1)} ${pvPts[0].y.toFixed(1)}`;
      for(let i=1;i<pvPts.length;i++){
        const a=pvPts[i-1], b=pvPts[i];
        const mx=((a.x+b.x)/2).toFixed(1);
        d += ` Q ${a.x.toFixed(1)} ${a.y.toFixed(1)} ${mx} ${((a.y+b.y)/2).toFixed(1)}`;
      }
      const last=pvPts[pvPts.length-1];
      d += ` L ${last.x.toFixed(1)} ${last.y.toFixed(1)} L ${last.x.toFixed(1)} ${y0.toFixed(1)} Z`;
      const pvColor = noTomorrowPrices ? '#b4b4b4' : C.solar;
      out+=`<path d="${d}" fill="${pvColor}" fill-opacity="${noTomorrowPrices ? '0.18' : '0.22'}" stroke="${noTomorrowPrices ? '#b4b4b4' : C.solar}" stroke-opacity="${noTomorrowPrices ? '0.75' : '0.85'}" stroke-width="1.5"/>`;
    }
    // cumulative lines (per day, reset at midnight) on right-side scale
    let cumMax = Math.max(0.1, ...rows.map(r=>Math.max(r.cumNet||0, r.cumFixed||0, cost ? (r.cumGas||0) : (r.cumGasKwh||0))));
    let cumMin = Math.min(0, ...rows.map(r=>Math.min(r.cumNet||0, r.cumFixed||0, cost ? (r.cumGas||0) : (r.cumGasKwh||0))));
    if(_ss){ const prev=_ss[_dayKey]||{}; _ss[_dayKey] = {...prev, cumMax, cumMin}; let cMax=0.1,cMin=0; for(const v of Object.values(_ss)){ if(v&&v.cumMax>cMax) cMax=v.cumMax; if(v&&typeof v.cumMin==='number'&&v.cumMin<cMin) cMin=v.cumMin; } cumMax=cMax; cumMin=cMin; }
    const cumSpan = (cumMax-cumMin) || 1;
    const yCum = v => (pT+plotH) - ((v - cumMin)/cumSpan)*plotH;
    const linePath = (key) => {
      let d=''; let started=false;
      rows.forEach((r,i)=>{ const x=pL+i*band+band*0.5; const y=yCum(r[key]||0); const br = (i>0 && dk(r.t)!==dk(rows[i-1].t)); if(br||!started){ d += `${started?'M':'M'} ${x.toFixed(1)} ${y.toFixed(1)} `; started=true; } else { d += `L ${x.toFixed(1)} ${y.toFixed(1)} `; } });
      return d;
    };
    // draw as segments resetting per day
    const drawCum = (key,color,dash,label) => {
      let seg=[]; const flush=()=>{ if(seg.length<2) { seg=[]; return; } let d=''; seg.forEach((p,i)=>{ d += (i?'L':'M')+` ${p.x.toFixed(1)} ${p.y.toFixed(1)} `; }); out+=`<path d="${d}" fill="none" stroke="${color}" stroke-width="2" ${dash?`stroke-dasharray="${dash}"`:''} opacity="0.9"/>`; seg=[]; };
      rows.forEach((r,i)=>{ if(i>0 && dk(r.t)!==dk(rows[i-1].t)) flush(); const x=pL+i*band+band*0.5; seg.push({x,y:yCum(r[key]||0)}); });
      flush();
    };
    // draw cumNet bold white
    (function(){
      let seg=[]; const flush=()=>{ if(seg.length<2){seg=[];return;} let d=''; seg.forEach((p,i)=>{ d += (i?'L':'M')+` ${p.x.toFixed(1)} ${p.y.toFixed(1)} `; }); out+=`<path d="${d}" fill="none" stroke="#ffffff" stroke-width="3" opacity="1"/>`; seg=[]; };
      rows.forEach((r,i)=>{ if(i>0 && dk(r.t)!==dk(rows[i-1].t)) flush(); const x=pL+i*band+band*0.5; seg.push({x,y:yCum(r.cumNet||0)}); }); flush();
    })();
    drawCum('cumFixed','#9b59b6','5 3','fixed');
    if (this._hasGas) drawCum(cost ? 'cumGas' : 'cumGasKwh', C.gas, '', 'gas');
    // right axis
    out+=`<text x="${W-4}" y="${H-pB-4}" text-anchor="end" fill="#ffffff" font-size="9">€${cumMin.toFixed(2)}</text>`;
    const lastDayKey = dk(rows[rows.length-1].t);
    let finalNetEur=0, finalNetKwh=0, finalElecKwh=0, finalGasKwh=0, finalGasM3=0;
    for(const r of rows){ if(dk(r.t)!==lastDayKey) continue; finalNetEur += (r.gridCost||0)-(r.exportValue||0)+(r.gasCost||0); finalElecKwh += (r.gridKwh||0)-(r.exportKwh2||0); finalGasKwh += (r.gasKwh||0); finalGasM3 += (r.gasM3||0); }
    finalNetKwh = finalElecKwh + finalGasKwh;
    const totalLabel = cost
      ? `Net €${finalNetEur.toFixed(2)}`
      : (this._hasGas
        ? `${finalElecKwh.toFixed(1)} + ${finalGasKwh.toFixed(1)} kWh (${finalGasM3.toFixed(1)} m³) = ${finalNetKwh.toFixed(1)} kWh`
        : `Net ${finalNetKwh.toFixed(2)} kWh`);
    out+=`<text x="${W-8}" y="${pT+22}" text-anchor="end" fill="#ffffff" font-size="${this._hasGas && !cost ? '15' : '24'}" font-weight="700">${totalLabel}</text>`;


    // SOC overlay (0-100%)
    const endWindow = new Date(rows[rows.length-1].t.getTime() + 3600000);
    const ySoc = (v)=> (pT+plotH) - (Math.max(0,Math.min(100,Number(v)||0))/100)*plotH;
    const xForT = (t)=> { const ms=(t - start)/3600000; return pL + ms*band; };
    const socPath = (pts) => {
      const ppts = (pts||[]).filter(p=>p.t>=start && p.t<=endWindow && Number.isFinite(p.soc)).sort((a,b)=>a.t-b.t);
      if(ppts.length<2) return '';
      let d=''; ppts.forEach((p,i)=>{ d += (i?'L':'M')+` ${xForT(p.t).toFixed(1)} ${ySoc(p.soc).toFixed(1)} `; });
      return d;
    };
    const realPts=(this._socReal||[]).filter(p=>p.t>=start && p.t<= (this._now||new Date()));
    const adjPts=(this._socAdjusted||[]).filter(p=>p.t>=start && p.t<= (this._now||new Date()));
    // brown band between real and adjusted
    if(realPts.length>1 && adjPts.length>1){
      // build paired by nearest time
      const adjMap = adjPts.map(p=>({t:p.t.getTime(),soc:p.soc}));
      const pairs = realPts.map(p=>{ let best=null,bd=Infinity; for(const a of adjMap){ const d=Math.abs(a.t-p.t.getTime()); if(d<bd){bd=d; best=a;} } return best && bd<20*60*1000 ? {x:xForT(p.t), y1:ySoc(p.soc), y2:ySoc(best.soc)} : null; }).filter(Boolean);
      if(pairs.length>1){
        let d=`M ${pairs[0].x.toFixed(1)} ${pairs[0].y1.toFixed(1)} `; for(let i=1;i<pairs.length;i++) d+=`L ${pairs[i].x.toFixed(1)} ${pairs[i].y1.toFixed(1)} `;
        for(let i=pairs.length-1;i>=0;i--) d+=`L ${pairs[i].x.toFixed(1)} ${pairs[i].y2.toFixed(1)} `;
        d+='Z';
        out+=`<path d="${d}" fill="rgba(121,85,72,0.28)" stroke="none"/>`;
      }
    }
    const lastSocVal = (pts) => { const arr=(pts||[]).filter(p=>p.t<=(this._now||new Date()) && Number.isFinite(p.soc)).sort((a,b)=>a.t-b.t); return arr.length ? arr[arr.length-1].soc : null; };
    const bmsNowVal = lastSocVal(realPts);
    const adjNowVal = lastSocVal(adjPts);
    const socDelta = (bmsNowVal != null && adjNowVal != null) ? (adjNowVal - bmsNowVal) : null;
    const predPts = (this._socPred||[]).filter(p=>p.t>=start && p.t<=endWindow && Number.isFinite(p.soc)).sort((a,b)=>a.t-b.t);
    const projAdjPts = (socDelta != null) ? predPts.map(p=>({t:p.t, soc:Math.max(0,Math.min(100,p.soc+socDelta))})) : [];
    if (socDelta != null && predPts.length>1 && Math.abs(socDelta)>0.05) {
      let d=`M ${xForT(predPts[0].t).toFixed(1)} ${ySoc(predPts[0].soc).toFixed(1)} `;
      for(let i=1;i<predPts.length;i++) d+=`L ${xForT(predPts[i].t).toFixed(1)} ${ySoc(predPts[i].soc).toFixed(1)} `;
      for(let i=projAdjPts.length-1;i>=0;i--) d+=`L ${xForT(projAdjPts[i].t).toFixed(1)} ${ySoc(projAdjPts[i].soc).toFixed(1)} `;
      d+='Z';
      out+=`<path d="${d}" fill="rgba(121,85,72,0.28)" stroke="none"/>`;
    }
    const realD=socPath(realPts,false); if(realD) out+=`<path d="${realD}" fill="none" stroke="#4caf50" stroke-width="1.8"/>`;
    const adjD=socPath(adjPts,false); if(adjD) out+=`<path d="${adjD}" fill="none" stroke="#795548" stroke-width="1.8"/>`;
    const predD=socPath(predPts,true); if(predD) out+=`<path d="${predD}" fill="none" stroke="#4caf50" stroke-width="1.5" stroke-dasharray="5 3" opacity="0.9"/>`;
    const projAdjD=socPath(projAdjPts,true); if(projAdjD && socDelta != null) out+=`<path d="${projAdjD}" fill="none" stroke="#795548" stroke-width="1.5" stroke-dasharray="5 3" opacity="0.85"/>`;
    // SOC axis labels
    out+=`<text x="${pL+2}" y="${pT+10}" fill="#4caf50" font-size="9">SOC 100%</text>`;
    out+=`<text x="${pL+2}" y="${y0-2}" fill="#4caf50" font-size="9">0%</text>`;
    // quarter-hour price vertical bars
    const plotW = W-pL-pR;
    const qStart = this._startHour || start;
    const qEnd = this._endHour || new Date(qStart.getTime() + rows.length*3600000);
    const qPrices = (this._quarterPrices||[]).filter(x=>x.t>=qStart && x.t<=qEnd);
    const pMax = Math.max(0.01, ...(qPrices.length ? qPrices.map(x=>x.p) : rows.map(r=>Number(r.p)||0)));
    if (qPrices.length) {
      const totalMs = Math.max(1, qEnd - qStart);
      qPrices.forEach(pt=>{
        const x = pL + ((pt.t - qStart)/totalMs) * plotW;
        const h = (Number(pt.p)||0)/pMax * plotH;
        const y = pT + plotH - h;
        out += `<rect x="${(x-0.8).toFixed(1)}" y="${y.toFixed(1)}" width="1.6" height="${Math.max(0.5,h).toFixed(1)}" fill="#ff9800" opacity="0.28"></rect>`;
      });
    } else {
      let pd=''; rows.forEach((r,i)=>{ const x=pL+i*band+band*0.5; const y=pT + (plotH - (Number(r.p)||0)/pMax*plotH); pd += (i?'L':'M')+` ${x.toFixed(1)} ${y.toFixed(1)} `; });
      out+=`<path d="${pd}" fill="none" stroke="#ff9800" stroke-width="1.2" opacity="0.9"/>`;
    }
    out+=`<text x="${W-4}" y="${pT+10}" text-anchor="end" fill="#ff9800" font-size="9">€${pMax.toFixed(2)}/kWh</text>`;
    svg.innerHTML=out;
    // hover tooltip
    const showTip = (evt) => {
      const pt = svg.createSVGPoint(); pt.x = evt.clientX; pt.y = evt.clientY;
      const ctm = svg.getScreenCTM(); if(!ctm) return;
      const p = pt.matrixTransform(ctm.inverse());
      const idx = Math.floor((p.x - pL) / band);
      if(idx < 0 || idx >= rows.length){ tip.style.display='none'; return; }
      const r = rows[idx];
      const fmt = (v)=> cost ? `€${Number(v||0).toFixed(2)}` : `${Number(v||0).toFixed(2)} kWh`;
      const socNear = (arr)=>{ if(!arr||!arr.length) return null; let best=null,bd=Infinity; for(const p of arr){ const d=Math.abs(p.t-r.t); if(d<bd){bd=d; best=p;} } return best&&bd<90*60*1000?best.soc:null; };
      const socR=socNear(this._socReal), socA=socNear(this._socAdjusted), socP=socNear(this._socPred);
      const t = (k,fb)=>this._t(k,fb);
      const price = Number(r.p||0);
      const battWear = Number(r.battWear ?? this._battWear ?? 0);
      const calc = (kwh, p=price)=> `${Number(kwh||0).toFixed(2)} kWh × €${Number(p).toFixed(3)} = €${(Number(kwh||0)*Number(p)).toFixed(3)}`;
      const energyTotal = (Number(r.solarKwh||0) + Number(r.battKwh||0) + Number(r.gridKwh||0));
      const gasKwh = Number(r.gasKwh||0); const gasM3 = Number(r.gasM3||0); const gasCost = Number(r.gasCost||0);
      const gasPrice = Number(this._gasPrice||0); const gasCal = Number(this._gasCal||9.8);
      const gasHotwaterM3 = Number(r.gasHotwaterM3||0); const gasHeatingM3 = Number(r.gasHeatingM3||0); const gasWaterM3 = Number(r.gasWaterM3||0);
      const gasText = (this._hasGas && gasM3 > 0)
        ? `<br>${gasKwh.toFixed(2)} kWh (${gasM3.toFixed(3)} m³) : ${t('gasLabel','Gas')}`
          + `<br>${t('hotWaterLabel','Hot water')}: ${gasHotwaterM3.toFixed(3)} m³ (${(gasHotwaterM3*gasCal).toFixed(2)} kWh) · ${t('heatingLabel','Heating')}: ${gasHeatingM3.toFixed(3)} m³ (${(gasHeatingM3*gasCal).toFixed(2)} kWh)`
          + `<br>${t('waterLabel','Water')}: ${gasWaterM3.toFixed(3)} m³`
        : '';
      const energyTotalLine = this._hasGas
        ? `<br><b>${energyTotal.toFixed(2)} kWh + ${gasKwh.toFixed(2)} kWh (${gasM3.toFixed(3)} m³) = ${(energyTotal+gasKwh).toFixed(2)} kWh : ${t('total','Total')}</b>`
        : `<br><b>${energyTotal.toFixed(2)} kWh : ${t('total','Total')}</b>`;
      const gasCostLine = (this._hasGas && gasM3 > 0)
        ? `<br>${gasM3.toFixed(3)} m³ × €${gasPrice.toFixed(3)}/m³ = €${gasCost.toFixed(2)} : ${t('gasLabel','Gas')}`
        : '';
      const costTotalLine = this._hasGas
        ? `<br><b>€${Number(r.gridCost||0).toFixed(2)} - €${Number(r.exportValue||0).toFixed(2)} + €${gasCost.toFixed(2)} = €${(Number(r.gridCost||0)-Number(r.exportValue||0)+gasCost).toFixed(2)} : ${t('total','Total')}</b>`
        : `<br><b>€${Number(r.gridCost||0).toFixed(2)} - €${Number(r.exportValue||0).toFixed(2)} = €${(Number(r.gridCost||0)-Number(r.exportValue||0)).toFixed(2)} : ${t('total','Total')}</b>`;
      tip.innerHTML = `<b>${this._fmtDateTime(r.t,{weekday:'short', day:'2-digit', month:'2-digit', hour:'2-digit', minute:'2-digit'})}${r.estimated?' ('+t('estimatedShort','est')+')':''}</b>`
        + `<br><br><b>${t('energy','Energy')}</b>`
        + `<br>${(r.loadKwh||0).toFixed(2)} kWh : ${t('loadLabel','House load')}`
        + `<br>${(r.solarKwh||0).toFixed(2)} kWh : ${t('selfUse','Solar self-use')}`
        + `<br>${(r.battKwh||0).toFixed(2)} kWh : ${t('battDischargeLabel','Battery discharge')}`
        + `<br>${(r.battInKwh||0).toFixed(2)} kWh : ${t('battChargeLabel','Battery charge')}`
        + `<br>${(r.gridKwh||0).toFixed(2)} kWh : ${t('gridLabel','Grid import')}`
        + `<br>${(r.exportKwh2||0).toFixed(2)} kWh : ${t('exportLabel','Export')}`
        + `<br>${(r.pvTotalKwh||0).toFixed(2)} kWh : ${t('pvYield','PV yield')}`
        + gasText
        + energyTotalLine
        + `<br><br><b>${t('pricesWord','Prices')}</b>`
        + `<br>€${price.toFixed(3)}/kWh : ${t('priceLabel','Price')}`
        + `<br>${calc(r.solarKwh)} : ${t('selfUse','Solar self-use')}`
        + `<br>${calc(r.battKwh||0, battWear)} : ${t('battDischargeLabel','Battery discharge')} (${t('batteryWearCost','battery wear')})`
        + `<br>${calc(r.gridKwh||0)} : ${t('gridLabel','Grid import')}`
        + `<br>${calc(r.exportKwh2||0)} : ${t('exportLabel','Export')}`
        + gasCostLine
        + costTotalLine
        + `<br><br><b>SOC</b>`
        + `<br>${socR==null?'—':socR.toFixed(1)+'%'} : SOC BMS`
        + `<br>${socA==null?'—':socA.toFixed(1)+'%'} : ${t('adjustedShort','Adjusted')}`
        + `<br>${socP==null?'—':socP.toFixed(1)+'%'} : ${t('predShort','Pred')}`;
      tip.style.display='block';
      const rect = svg.getBoundingClientRect();
      const left = evt.clientX - rect.left + 12;
      const top = evt.clientY - rect.top - 10;
      tip.style.left = Math.min(left, rect.width - 180) + 'px';
      tip.style.top = Math.max(0, top - 40) + 'px';
    };
    let hideTimer=null;
    const hideTip=()=>{ hideTimer=setTimeout(()=>{ tip.style.display='none'; }, 4000); };
    const cancelHide=()=>{ if(hideTimer){ clearTimeout(hideTimer); hideTimer=null; } };
    wrap.onmousemove = (e)=>{ cancelHide(); showTip(e); };
    wrap.onmouseleave = hideTip;
    tip.style.pointerEvents='auto';
    tip.onmouseenter = cancelHide;
    tip.onmouseleave = hideTip;
    // sync shared scale to peer cards
    const peers = this._config?.peerCards;
    if(_ss && peers && !this._redrawingPeer){
      const sig = JSON.stringify(Object.keys(_ss).sort().map(k=>{ const v=_ss[k]||{}; return [k,v.maxPos,v.maxNeg,v.cumMax,v.cumMin]; }));
      if(this._lastScaleSig !== sig){
        this._lastScaleSig = sig;
        for(const [k,peer] of Object.entries(peers)){
          if(peer && peer !== this && peer._rows48 && !peer._redrawingPeer){
            peer._redrawingPeer = true;
            try { peer._draw(); } finally { peer._redrawingPeer = false; }
          }
        }
      }
    }
    const past=rows.filter(r=>!r.estimated); const future=rows.filter(r=>r.estimated);
    const sum=(rr,k,costK)=>rr.reduce((a,r)=>a+((cost?r[costK]:r[k])||0),0);
    const gridCost=sum(past,'gridKwh','gridCost'), exportRev=sum(past,'exportKwh2','exportValue');
    const t = (k,fb)=>this._t(k,fb);
    const gasPast = sum(past,'gasKwh','gasCost');
    const gasFuture = sum(future,'gasKwh','gasCost');
    const gasKwhPast = sum(past,'gasKwh','gasKwh');
    const gasM3Past = sum(past,'gasM3','gasM3');
    const gasHwM3Past = sum(past,'gasHotwaterM3','gasHotwaterM3');
    const gasHeatM3Past = sum(past,'gasHeatingM3','gasHeatingM3');
    const gasWaterM3Past = sum(past,'gasWaterM3','gasWaterM3');
    const gasSplitNote = this._hasGas && gasM3Past > 0.005
      ? ` [${t('hotWaterLabel','Hot water')} ${gasHwM3Past.toFixed(2)} m³ + ${t('heatingLabel','Heating')} ${gasHeatM3Past.toFixed(2)} m³ · ${t('waterLabel','Water')} ${gasWaterM3Past.toFixed(2)} m³]`
      : '';
    const gasNote = this._hasGas && gasPast + gasFuture > 0
      ? ` | ${t('gasLabel','Gas')} €${gasPast.toFixed(2)} (${gasKwhPast.toFixed(1)} kWh / ${gasM3Past.toFixed(1)} m³)${gasSplitNote}${gasFuture > 0 ? `, ${t('estimate','est.')} €${gasFuture.toFixed(2)}` : ''}`
      : '';
    this.shadowRoot.getElementById('note').textContent = `${t('actualLegend','Actual')}: ${t('gridLabel','Grid')} €${gridCost.toFixed(2)} - ${t('exportLabel','Export')} €${exportRev.toFixed(2)}${this._hasGas ? ` + ${t('gasLabel','Gas')} €${gasPast.toFixed(2)}` : ''} = ${t('net','Net')} €${(gridCost-exportRev+gasPast).toFixed(2)}${gasNote} | ${t('battDischargeLabel','Batt out')} ${sum(past,'battKwh','battKwh').toFixed(2)} kWh, ${t('battChargeLabel','Batt in')} ${sum(past,'battInKwh','battInKwh').toFixed(2)} kWh | ${t('estimate','Est.')} ${t('net','net')} €${(sum(future,'gridKwh','gridCost')-sum(future,'exportKwh2','exportValue')+gasFuture).toFixed(2)} | ${this._fmtDateTime(rows[0].t,{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})} → ${this._fmtDateTime(rows[rows.length-1].t,{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})}`;
  }
}
if(!customElements.get('goodwe-tou-energy-cost-card')) customElements.define('goodwe-tou-energy-cost-card', GoodweTouEnergyCostCard);
