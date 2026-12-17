# Hardcoded UI text candidates (GoodWe TOU)

Heuristic scan. Includes likely UI-facing hardcoded strings; excludes obvious technical IDs/paths/log-only lines where detectable.

| file | line | lang-guess | text |
|---|---:|---|---|
| custom_components/goodwe_tou/__init__.py | 405 | mixed/unknown | {_URL_PATH}/{name}?v={version} |
| custom_components/goodwe_tou/__init__.py | 414 | nl | Goodwe TOU: optimaliseer kosten van je huisverbruik en je dynamisch stroomcontract (Day ahead) |
| custom_components/goodwe_tou/__init__.py | 431 | en | Goodwe TOU: optimise the cost of your home usage and your dynamic electricity contract (Day ahead) |
| custom_components/goodwe_tou/__init__.py | 462 | mixed/unknown | tou planning: |
| custom_components/goodwe_tou/__init__.py | 462 | mixed/unknown | tou planning |
| custom_components/goodwe_tou/__init__.py | 466 | mixed/unknown | tou status |
| custom_components/goodwe_tou/__init__.py | 500 | mixed/unknown | planning using day ahead |
| custom_components/goodwe_tou/__init__.py | 536 | mixed/unknown | GoodWe TOU |
| custom_components/goodwe_tou/__init__.py | 1097 | en | Profile not found: {name} (looked in config/www/goodwe_tou_tariffs/{kind}/) |
| custom_components/goodwe_tou/__init__.py | 1100 | mixed/unknown | Profile YAML must be a mapping |
| custom_components/goodwe_tou/__init__.py | 1132 | en | No applicable keys found in {path.name} |
| custom_components/goodwe_tou/button.py | 1 | en | Button entities: read from, apply to, and optimise the inverter. |
| custom_components/goodwe_tou/calibration.py | 62 | en | A safe filename keyed by inverter type and serial number. |
| custom_components/goodwe_tou/config_flow.py | 228 | mixed/unknown | Nederlands |
| custom_components/goodwe_tou/config_flow.py | 229 | mixed/unknown | English |
| custom_components/goodwe_tou/config_flow.py | 315 | mixed/unknown | Goodwe Time-Of-Use optimiser ({host}) |
| custom_components/goodwe_tou/config_flow.py | 474 | en | ENTSO-e / price entity |
| custom_components/goodwe_tou/config_flow.py | 474 | mixed/unknown | Tibber |
| custom_components/goodwe_tou/config_flow.py | 474 | en | EnerPrice (nl_day_ahead_prices) |
| custom_components/goodwe_tou/const.py | 13 | mixed/unknown | Goodwe Time-Of-Use optimiser |
| custom_components/goodwe_tou/const.py | 201 | mixed/unknown | Tibber |
| custom_components/goodwe_tou/coordinator.py | 362 | en | {DOMAIN}_prices |
| custom_components/goodwe_tou/coordinator.py | 776 | mixed/unknown | ),  |
| custom_components/goodwe_tou/coordinator.py | 776 | mixed/unknown | : size,  |
| custom_components/goodwe_tou/coordinator.py | 1963 | mixed/unknown | : bool(ok),  |
| custom_components/goodwe_tou/coordinator.py | 1963 | mixed/unknown | : detail,  |
| custom_components/goodwe_tou/coordinator.py | 1963 | mixed/unknown | : required,  |
| custom_components/goodwe_tou/coordinator.py | 1996 | mixed/unknown | Prerequisite check error |
| custom_components/goodwe_tou/coordinator.py | 2066 | nl | verbruiksgegevens_YYYY-MM.csv or verbruiksgegevens.csv |
| custom_components/goodwe_tou/coordinator.py | 3189 | mixed/unknown | Write blocked: nothing sent |
| custom_components/goodwe_tou/coordinator.py | 3378 | en | The window the manual charge/discharge buttons flip. |
| custom_components/goodwe_tou/coordinator.py | 3383 | en | The power percentage the planner and the manual buttons write. |
| custom_components/goodwe_tou/coordinator.py | 4722 | mixed/unknown | 23:59 swap skipped: write is blocked |
| custom_components/goodwe_tou/forecast.py | 92 | en | Accuracy and mean error (%) from ``(error, weight)`` pairs. |
| custom_components/goodwe_tou/goodwe_udp.py | 34 | mixed/unknown | \xaa\x55 |
| custom_components/goodwe_tou/goodwe_udp.py | 38 | mixed/unknown | Base class for GoodWe communication errors. |
| custom_components/goodwe_tou/i18n.py | 63 | nl | Batterijvermogen test uitvoeren |
| custom_components/goodwe_tou/i18n.py | 270 | nl | Er is geen Goodwe Time-Of-Use optimiser-configuratie geladen |
| custom_components/goodwe_tou/i18n.py | 273 | nl | Kon niet naar de omvormer schrijven: {error} |
| custom_components/goodwe_tou/i18n.py | 274 | nl | Schrijven naar de omvormer is geblokkeerd; de test kan niet starten. |
| custom_components/goodwe_tou/i18n.py | 275 | nl | Batterijvermogenssensor {entity} is niet beschikbaar. |
| custom_components/goodwe_tou/i18n.py | 276 | nl | Kon niet van de omvormer lezen: {error} |
| custom_components/goodwe_tou/i18n.py | 277 | nl | Kon de schrijfactie niet controleren: {error} |
| custom_components/goodwe_tou/i18n.py | 278 | nl | Venster {n} is nog niet beschikbaar |
| custom_components/goodwe_tou/i18n.py | 279 | nl | Overlappende vensters: venster {a} en venster {b} op {day}. |
| custom_components/goodwe_tou/i18n.py | 285 | nl | Prijssensor {entity} is niet gevonden |
| custom_components/goodwe_tou/i18n.py | 313 | en | Run battery power test |
| custom_components/goodwe_tou/i18n.py | 512 | en | No Goodwe Time-Of-Use optimiser entry is loaded |
| custom_components/goodwe_tou/i18n.py | 515 | en | Could not write to the inverter: {error} |
| custom_components/goodwe_tou/i18n.py | 516 | en | Writing to the inverter is blocked; the test cannot start. |
| custom_components/goodwe_tou/i18n.py | 517 | en | Battery power sensor {entity} is not available. |
| custom_components/goodwe_tou/i18n.py | 518 | en | Could not read from the inverter: {error} |
| custom_components/goodwe_tou/i18n.py | 519 | en | Could not verify the write: {error} |
| custom_components/goodwe_tou/i18n.py | 520 | en | Window {n} is not available yet |
| custom_components/goodwe_tou/i18n.py | 521 | en | Overlapping windows: window {a} and window {b} on {day}. |
| custom_components/goodwe_tou/i18n.py | 527 | en | Price entity {entity} was not found |
| custom_components/goodwe_tou/i18n.py | 594 | en | The (lower-case where natural) name of weekday ``index`` (Monday = 0). |
| custom_components/goodwe_tou/invoice.py | 17 | mixed/unknown | ]).removesuffix( |
| custom_components/goodwe_tou/invoice.py | 24 | mixed/unknown | .join(c for c in (supplier or  |
| custom_components/goodwe_tou/invoice.py | 24 | mixed/unknown | ).strip() if c.isalnum() or c in ( |
| custom_components/goodwe_tou/invoice.py | 24 | mixed/unknown | )).strip() or  |
| custom_components/goodwe_tou/invoice.py | 51 | mixed/unknown | # One row per quarter-hour. New file per month: <name>_YYYY-MM.csv in /config/www/<Supplier>/. |
| custom_components/goodwe_tou/invoice.py | 200 | en | # - window: window index/label if applicable. |
| custom_components/goodwe_tou/invoice.py | 269 | en | # - active_window: active TOU window number/name. |
| custom_components/goodwe_tou/optimizer.py | 1941 | mixed/unknown | compensation charge |
| custom_components/goodwe_tou/optimizer.py | 1941 | mixed/unknown | compensation discharge |
| custom_components/goodwe_tou/optimizer.py | 1941 | mixed/neutral | %H:%M |
| custom_components/goodwe_tou/prices.py | 30 | mixed/unknown | <home> |
| custom_components/goodwe_tou/registers.py | 152 | mixed/unknown | Format a bitmask as a comma separated list of day names. |
| custom_components/goodwe_tou/registers.py | 155 | mixed/unknown | .join(names) if names else  |
| custom_components/goodwe_tou/sensor.py | 318 | mixed/unknown | {name} \u00b7 {source} |
| custom_components/goodwe_tou/time.py | 41 | en | w{window}_{label} |
| custom_components/goodwe_tou/time.py | 42 | en | entity.window_{label} |
| custom_components/goodwe_tou/time.py | 45 | en | window_{window}_{label} |
| custom_components/goodwe_tou/www/acties.html | 1 | mixed/unknown | ><head><meta charset= |
| custom_components/goodwe_tou/www/acties.html | 1 | mixed/unknown | ><meta name= |
| custom_components/goodwe_tou/www/acties.html | 1 | mixed/unknown |  content= |
| custom_components/goodwe_tou/www/acties.html | 11 | en | loadInvoice |
| custom_components/goodwe_tou/www/acties.html | 12 | en | loadHistory |
| custom_components/goodwe_tou/www/acties.html | 18 | mixed/unknown | ; try{const resp=await fetch( |
| custom_components/goodwe_tou/www/acties.html | 18 | mixed/unknown | ,{method: |
| custom_components/goodwe_tou/www/acties.html | 18 | mixed/unknown | ,credentials: |
| custom_components/goodwe_tou/www/acties.html | 18 | mixed/unknown | ,headers:{ |
| custom_components/goodwe_tou/www/acties.html | 18 | mixed/unknown | })}); if(!resp.ok) return  |
| custom_components/goodwe_tou/www/acties.html | 18 | mixed/unknown | ; const data=await resp.json(); if(data&&data.access_token){try{localStorage.setItem( |
| custom_components/goodwe_tou/www/acties.html | 18 | mixed/unknown | ,JSON.stringify({...t,...data}));}catch(e){} return data.access_token;} }catch(e){} return  |
| custom_components/goodwe_tou/www/acties.html | 21 | mixed/unknown | Content-Type |
| custom_components/goodwe_tou/www/acties.html | 21 | mixed/unknown | Authorization |
| custom_components/goodwe_tou/www/acties.html | 21 | mixed/unknown | Bearer  |
| custom_components/goodwe_tou/www/acties.html | 22 | mixed/unknown | POST |
| custom_components/goodwe_tou/www/acties.html | 30 | en | Loading... |
| custom_components/goodwe_tou/www/acties.html | 33 | mixed/unknown | }>${m}</option>`).join( |
| custom_components/goodwe_tou/www/acties.html | 35 | mixed/unknown | <p>No history data for this month yet. (Stored when planning is calculated.)</p> |
| custom_components/goodwe_tou/www/acties.html | 38 | mixed/unknown | T00:00:00 |
| custom_components/goodwe_tou/www/acties.html | 38 | mixed/unknown | ${esc(day)} |
| custom_components/goodwe_tou/www/acties.html | 38 | mixed/unknown | var(--primary-color,#03a9f4) |
| custom_components/goodwe_tou/www/acties.html | 38 | mixed/unknown | var(--divider-color,#ccc) |
| custom_components/goodwe_tou/www/acties.html | 38 | mixed/unknown | rgba(3,169,244,.12) |
| custom_components/goodwe_tou/www/acties.html | 50 | mixed/unknown | opacity:.75;margin-bottom:8px |
| custom_components/goodwe_tou/www/acties.html | 50 | mixed/unknown | display:flex;gap:12px;align-items:flex-start; |
| custom_components/goodwe_tou/www/acties.html | 50 | mixed/unknown | width:220px;min-width:180px;max-height:60vh;overflow:auto |
| custom_components/goodwe_tou/www/acties.html | 50 | mixed/unknown | flex:1;min-width:0 |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | display:none;position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:9999;align-items:center;justify-content:center; |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | ><div style= |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | ><h3 style= |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | >Planning history (read-only)</h3><div style= |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | ><select id= |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | ></select><button id= |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | >Close</button></div></div><div id= |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | #hist-close |
| custom_components/goodwe_tou/www/acties.html | 55 | mixed/unknown | #hist-month |
| custom_components/goodwe_tou/www/acties.html | 59 | mixed/unknown | Laden factuur... |
| custom_components/goodwe_tou/www/acties.html | 60 | mixed/unknown | Fout:  |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 21 | mixed/unknown |  (Version x.y.z) |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 189 | mixed/unknown | ${wantIcon} |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 317 | mixed/unknown | Read/write status |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 321 | mixed/neutral | socTitle |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 481 | mixed/unknown | haUnavailable |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 503 | mixed/unknown | dayLabels |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 508 | en | wday today |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 521 | mixed/unknown | \u2013 |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 526 | mixed/unknown |  planned |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 527 | en | windowN |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 674 | mixed/unknown | var(--error-color, #d32f2f) |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 723 | en | loadingData |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 725 | mixed/unknown | computingForecast |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 727 | mixed/unknown | noData |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 729 | mixed/unknown | noForecast |
| custom_components/goodwe_tou/www/goodwe-tou-card.js | 894 | mixed/unknown | Goodwe Time-Of-Use optimiser |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 205 | mixed/unknown | ${wantIcon} |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 849 | en | no P1 statistics |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1212 | mixed/unknown | Read/write status |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1222 | mixed/unknown | batLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1229 | mixed/unknown | M22 4 L15 11 L11 40 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1230 | mixed/unknown | M22 4 L29 11 L33 40 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1231 | mixed/unknown | M15 11 H29 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1232 | mixed/unknown | M12 21 H32 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1233 | mixed/unknown | M13 31 H31 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1234 | mixed/unknown | M18 4 H26 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1235 | mixed/unknown | M15.5 21 L28.5 31 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1236 | mixed/unknown | M28.5 21 L15.5 31 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1239 | mixed/unknown | gridLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1245 | mixed/unknown | M11 6h22M11 38h22M13 6c0 8 5 12 9 16-4 4-9 8-9 16M31 6c0 8-5 12-9 16 4 4 9 8 9 16 |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1247 | mixed/unknown | M16 10h12c0 4-2.5 6.5-6 9-3.5-2.5-6-5-6-9z |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1248 | mixed/unknown | M22 25c3.5 2.5 6 5 6 9H16c0-4 2.5-6.5 6-9z |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1255 | mixed/unknown | usedLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1260 | mixed/unknown | totalLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1277 | mixed/unknown | #usedLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1278 | mixed/unknown | #totalLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1279 | mixed/unknown | #batLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1280 | mixed/unknown | #gridLabel |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1328 | mixed/unknown | noData |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1357 | mixed/unknown |  :  |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1362 | mixed/unknown | trendTitle |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1373 | en | inverterUnavailable |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1376 | en | inverterWaiting |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1403 | en | batteryTitle |
| custom_components/goodwe_tou/www/goodwe-tou-cost-card.js | 1414 | mixed/unknown | gridTitle |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 22 | mixed/unknown |  (Version x.y.z) |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 145 | mixed/unknown | ${wantIcon} |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 261 | mixed/unknown | Read/write status |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 355 | en | loadFailed |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 362 | mixed/unknown | haUnavailable |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 411 | mixed/unknown | emptyFiltered |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 427 | mixed/unknown |  : this._t( |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 437 | mixed/unknown | modelWaiting |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 468 | mixed/unknown | noValue |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 491 | mixed/unknown | pvError |
| custom_components/goodwe_tou/www/goodwe-tou-deviation-card.js | 549 | mixed/unknown | Goodwe Time-Of-Use optimiser deviation |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 220 | mixed/unknown | Energy |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 221 | en | bCost |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 221 | mixed/unknown | >€</button><button id= |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 251 | en | no data |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 256 | mixed/unknown | #title |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 260 | mixed/unknown |  —  |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 260 | en | noTomorrowPrices |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 260 | nl | Nog geen nieuwe day-ahead prijzen bekend |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 276 | mixed/unknown | 0 0 1400 350 |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 316 | mixed/unknown | ${(x+6).toFixed(1)} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 316 | mixed/unknown | var(--secondary-text-color) |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 327 | mixed/unknown | ${(nx+3).toFixed(1)} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 327 | mixed/unknown | var(--primary-color,#03a9f4) |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 327 | mixed/unknown | nowLabel |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/unknown | ${xx.toFixed(1)} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/unknown | ${y1.toFixed(1)} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/unknown | ${Math.max(1,sw-0.5).toFixed(1)} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/unknown | ${h.toFixed(1)} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/unknown | +color+ |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/unknown |  stroke-dasharray= |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/unknown | }><title>${r.t.toLocaleString()} ${k}${r.estimated? |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | en | }${v.toFixed(3)}${cost? |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 336 | mixed/neutral |  kWh |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 340 | mixed/unknown | ${y0.toFixed(1)} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 340 | en | } -${cost? |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 356 | mixed/unknown | ${pvStroke} |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 371 | mixed/unknown | ; seg.forEach((p,i)=>{ d += (i? |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 371 | mixed/unknown |  ${dash?`stroke-dasharray= |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 377 | mixed/unknown | #ffffff |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 377 | mixed/unknown |  opacity= |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 387 | mixed/unknown |  font-weight= |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 411 | mixed/unknown | rgba(121,85,72,0.28) |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 414 | mixed/unknown | #4caf50 |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 415 | mixed/unknown | #795548 |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 416 | mixed/unknown | 5 3 |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 433 | mixed/unknown | +t( |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 434 | mixed/unknown | gridLabel |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 434 | mixed/unknown | Grid |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 435 | mixed/unknown | battChargeLabel |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 435 | en | Battery charge |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 437 | mixed/unknown | battDischargeLabel |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 437 | en | Battery discharge |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 438 | mixed/unknown | exportLabel |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 438 | mixed/unknown | Export |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 439 | en | loadLabel |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 439 | en | Load |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 442 | en | priceLabel |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 442 | en | Price |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | actualLegend |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | Actual |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | Net |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | Batt out |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | battKwh |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | Batt in |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | battInKwh |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | Est. |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | gridKwh |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | en | gridCost |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | exportKwh2 |
| custom_components/goodwe_tou/www/goodwe-tou-energy-cost-card.js | 478 | mixed/unknown | exportValue |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 54 | mixed/unknown | autoRecalcOffTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 54 | mixed/unknown | Automatic recalculation is off; click to recalculate every 15 minutes |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 55 | mixed/unknown | autoRecalcTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 55 | en | Recalculate the cheapest hours every 15 minutes; windows stay as they are |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 64 | en | batteryCostTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 64 | en | Battery wear cost per kWh, in cents. Added to every kWh the battery charges or discharges. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 65 | en | batteryTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 65 | en | Battery power: red = charging, green = discharging, grey = idle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 89 | mixed/unknown | columnPv |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 89 | mixed/unknown | PV error (kWh) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 90 | mixed/unknown | compareTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 93 | mixed/unknown | compensateTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 93 | en | Charges battery in a cheap slot to compensate expensive house consumption in another slot (less grid import). |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 114 | mixed/unknown | dayLabels |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 134 | mixed/unknown | dynamicTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 142 | mixed/unknown | Failed |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 148 | mixed/unknown | expectedLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 148 | mixed/unknown | Expected |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 155 | mixed/unknown | battChargeLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 155 | en | Battery charge |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 156 | mixed/unknown | battDischargeLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 156 | en | Battery discharge |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 164 | mixed/unknown | exportLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 164 | mixed/unknown | Export |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 165 | mixed/unknown | gridLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 165 | mixed/unknown | Grid import |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 166 | en | loadLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 166 | en | Load |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 167 | en | priceLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 167 | en | Price |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 187 | mixed/unknown | graphTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 187 | en | Cumulative dynamic energy costs per day |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 194 | mixed/unknown | gridTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 194 | mixed/unknown | Grid power: purple = importing, blue = exporting, grey = idle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 207 | en | inverterQueueTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 207 | en | To inverter (next 3, checked every 15 min) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 227 | mixed/unknown | maxPowerTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 227 | en | Maximum power dynamic charging may ask for, in kW. The inverter saturates around 7 kW, so 70% and 100% deliver the same. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 270 | mixed/unknown | pvError |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 270 | mixed/unknown | PV error |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 276 | mixed/unknown | reasonTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 276 | en | Why does this plan differ from the optimum? Logged with the plan. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 282 | mixed/unknown | rteTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 282 | en | Battery round-trip efficiency in percent. At 85% about 15% is lost charging and discharging. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 293 | mixed/neutral | socTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 293 | en | Battery SOC (48h) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 296 | mixed/unknown | spreadTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 296 | en | Minimum export spread over the purchase price, in cents per kWh. Change it and then click “Calculate cheapest hours”. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 301 | en | Planning using day-ahead electricity prices (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 304 | en | todayCostTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 309 | en | tomorrowCostTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 313 | mixed/unknown | trendTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 313 | en | Effect of the last change to the windows |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 328 | mixed/unknown | planningTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 328 | mixed/unknown | Charge planning (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 368 | mixed/unknown | targetTempPlaceholder |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 368 | mixed/unknown | Target °C |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 374 | en | Goodwe TOU: optimise the cost of your home usage and your dynamic electricity contract |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 375 | mixed/unknown | GoodWe TOU (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 436 | mixed/unknown | UI error |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 467 | en | Dynamic energy costs (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 478 | mixed/unknown | savings_graphTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 503 | mixed/unknown | badgeError |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 503 | mixed/unknown | Error |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 527 | mixed/unknown | nowLabel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 536 | mixed/unknown | savingsTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 536 | en | Savings with battery |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 543 | mixed/unknown | profileTitle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 543 | en | Consumption profile |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 599 | mixed/unknown | Automatische herberekening staat uit; klik om elke 15 minuten opnieuw te berekenen |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 600 | nl | Elke 15 minuten de goedkoopste uren opnieuw berekenen; vensters blijven staan |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 609 | nl | Batterijkosten (slijtage) per kWh, in cent. Telt mee bij elke kWh die de batterij laadt of ontlaadt. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 610 | nl | Batterijvermogen: rood = laden, groen = ontladen, grijs = rust |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 635 | nl | Planning van vandaag |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 638 | nl | Laadt batterij in goedkoop slot om duur huisverbruik in een ander slot te compenseren (minder net-import). |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 687 | mixed/unknown | Mislukt |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 693 | mixed/unknown | Verwacht |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 711 | mixed/unknown | Cumulatieve dynamische energiekosten per dag |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 730 | nl | Batterij laden |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 731 | nl | Batterij ontladen |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 733 | mixed/unknown | Netinvoer |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 734 | nl | Verbruik |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 735 | nl | Prijs |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 743 | mixed/unknown | gridImport |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 744 | mixed/unknown | Netvermogen: paars = afname, blauw = teruglevering, grijs = rust |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 757 | nl | Naar omvormer (volgende 3, elke 15 min gecontroleerd) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 777 | nl | Maximaal vermogen dat het dynamisch laden mag vragen, in kW. De omvormer verzadigt rond 7 kW; 70% en 100% geven hetzelfde. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 819 | mixed/unknown | PV-fout |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 825 | nl | Waarom wijkt deze planning af van het optimum? Dit wordt met het plan gelogd. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 831 | nl | Rendement van de batterij (round-trip efficiency) in procent. Bij 85% gaat er 15% verloren bij laden en ontladen. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 842 | nl | Batterij SOC (48 uur) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 845 | nl | Minimale teruglever-spread boven de inkoopprijs, in cent per kWh. Pas dit aan en klik daarna op “Optimale prijzen berekenen”. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 850 | mixed/unknown | Planning met day-ahead stroomprijzen (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 862 | nl | Effect van de laatste wijziging in de vensters |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 877 | mixed/unknown | Laadplanning (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 917 | mixed/unknown | Doel °C |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 923 | nl | Goodwe TOU: optimialiseer kosten van je huisverbruik en je Dynamisch stroomcontract |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 924 | mixed/unknown | GoodWe TOU (tijd-van-gebruik) (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 985 | mixed/unknown | UI-fout |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1016 | mixed/unknown | Dynamische energiekosten (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1052 | mixed/unknown | Fout |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1084 | nl | Besparing met batterij |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1091 | nl | Verbruiksprofiel |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1147 | mixed/unknown | Automatische Neuberechnung ist aus; klicken für 15-Minuten-Neuberechnung |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1148 | de | Günstigste Stunden alle 15 Minuten neu berechnen; Fenster bleiben bestehen |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1157 | de | Batterieverschleiß pro kWh in Cent. Wird auf jede kWh addiert, die die Batterie lädt/entlädt (Hin+Zurück). |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1158 | de | Batterieleistung: rot = Laden, grün = Entladen, grau = inaktiv |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1186 | de | Lädt die Batterie in einem günstigen Slot, um teuren Hausverbrauch im Netz zu kompensieren. Nur bei dynamischem Vertrag. |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1235 | mixed/unknown | Fehlgeschlagen |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1241 | mixed/unknown | Erwartet |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1259 | mixed/unknown | Kumulierte dynamische Energiekosten pro Tag |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1277 | de | Batterie laden |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1278 | de | Batterie entladen |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1280 | mixed/unknown | Netzbezug |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1281 | de | Verbrauch |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1282 | de | Preis |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1291 | mixed/unknown | Netz power: purple = importing, blue = exporting, grey = idle |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1304 | de | Zum Wechselrichter (nächste 3, alle 15 Min geprüft) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1390 | de | Batterie-SOC (48 Std) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1398 | de | Planung mit Day-Ahead-Strompreisen (Day-Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1425 | mixed/unknown | Ladeplanung (Day-Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1465 | mixed/unknown | Ziel °C |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1519 | mixed/unknown | Automatisch recalculation is off; click to recalculate every 15 minutes |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1568 | en | Dynamisch energy costs (Day Ahead) |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1604 | mixed/unknown | Fehler |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1636 | de | Ersparnis mit Batterie |
| custom_components/goodwe_tou/www/goodwe-tou-i18n.js | 1643 | de | Verbrauchsprofil |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 17 | mixed/unknown |  (Version x.y.z) |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 213 | mixed/unknown | dayLabels |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 264 | mixed/unknown | decisionBtn |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 264 | mixed/unknown |  aria-label= |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 264 | mixed/unknown |  style= |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 264 | mixed/unknown | ><ha-icon icon= |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 264 | mixed/unknown | ></ha-icon><span id= |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 265 | mixed/unknown | invoiceBtn |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 265 | mixed/unknown | Facturen |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 265 | mixed/unknown | width:auto;padding:8px 12px;gap:6px;display:inline-flex;align-items:center |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 265 | mixed/unknown | invoiceBtnLabel |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 266 | en | downloadPdf |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 287 | mixed/unknown | thisWeek |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 295 | mixed/unknown | invoiceTitle |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 296 | mixed/unknown | display:flex;gap:8px;align-items:center; |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 296 | mixed/unknown | width:auto;padding:6px 10px |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 304 | mixed/unknown | decisionTitle |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 306 | nl | Van |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 306 | mixed/unknown | padding:6px 8px;border-radius:6px;border:1px solid var(--divider-color);background:var(--card-background-color);color:inherit |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 307 | mixed/unknown | ) //  |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 307 | mixed/unknown | } <input type= |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 307 | mixed/unknown |  id= |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 309 | mixed/unknown | Sluiten |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 313 | mixed/unknown | border:none;border-top:1px solid var(--divider-color);margin:14px 0 |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 367 | en | allWindows |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 379 | mixed/unknown | #invoiceBtnLabel |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 380 | mixed/unknown | #dlpdfLabel |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 381 | mixed/unknown | #decisionBtnLabel |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 394 | mixed/unknown | #invoiceTitle |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 395 | mixed/unknown | invoicesApprox |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 396 | mixed/unknown | #decisionTitle |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 437 | en | loadFailed |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 459 | mixed/unknown | Laden... |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 476 | mixed/unknown | margin:2px 0;color:var(--secondary-text-color) |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 476 | mixed/unknown | margin:2px 0;color:var(--error-color,#d32f2f) |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 493 | mixed/unknown | cursor:pointer;font-weight:600 |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 501 | mixed/unknown | width:auto;padding:4px 10px |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 502 | mixed/unknown | More |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 509 | mixed/unknown | width:auto;padding:6px 10px;margin-top:8px |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 534 | mixed/unknown | padding:8px 10px;border-radius:8px;background:rgba(220,38,38,.12);color:var(--error-color,#dc2626);margin-bottom:8px |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 534 | mixed/unknown | Weinig schijfruimte |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 534 | mixed/unknown | margin-bottom:8px;color:var(--secondary-text-color) |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 534 | mixed/unknown | Schijfruimte |
| custom_components/goodwe_tou/www/goodwe-tou-log-card.js | 544 | mixed/unknown | }${f.size_bytes!=null?` (${fmtKb(f.size_bytes)})`: |

Total candidates: 781
