#!/usr/bin/env node
/**
 * Mandatory pre-publish i18n check.
 * Takes screenshots per language (nl/de/en) on HA 20.112 and fails on obvious mixed-language text.
 * Requires: /tmp/opencode with playwright installed, HA creds in ~/.secrets/homeassistant.env
 * and user tokens in /tmp/opencode/ha_users.json (opencode-nl/de/en users).
 */
import fs from 'fs';
import path from 'path';
import { chromium } from '/tmp/opencode/node_modules/playwright/index.mjs';

const base = process.env.HA_URL || 'http://192.168.20.112:8123';
const store = JSON.parse(fs.readFileSync('/tmp/opencode/ha_users.json','utf8'));
const outBase = '/tmp/opencode/shots';
const paths = [
  {name:'tou', url:'/goodwe-tou/tou'},
  {name:'instellingen', url:'/goodwe-tou/instellingen'},
  {name:'weer-radar', url:'/goodwe-tou/weer-radar'},
];
const bad = {
  nl: [/\bHeute\b/i,/\bMorgenpreis\b/i,/\bLeistung\b/i,/\bStromkosten\b/i,/\bEinstellungen\b/i,/\bEntladen\b(?!ing)/i,/\bSonnig\b/i,/\bKumuliert\b/i,/\bSpeicher\b/i,/\bErsparnis\b/i,/\bGeplant\b/i,/\bErwartung\b/i,/\bWetterdiagramm\b/i,/\bLogbuch\b/i,/\bZuverlässigkeit\b/i,/\bPreis\b/i,/\bKosten pro\b/i,/\bKeine Daten\b/i,/\bAktuell\b/i],
  de: [/\bVandaag\b/i,/\bInstellingen\b/i,/\bLaadvermogen\b/i,/\bOntlaad/i,/\bBatterijkoppeling\b/i,/\bBruikbaar\b/i,/\bTeruglever/i,/\bZonnig\b/i,/\bBesparing\b/i,/\bOpbrengst\b/i,/\bHuisverbruik\b/i,/\bToon\b/i,/\bGepland\b/i,/\bVandaag\b/i,/\bMorgen\b(?!preis)/i,/\bKosten\b/i,/\bgeen gegevens\b/i,/\bActueel\b/i,/\bZonvoorspelling\b/i,/\bvertrouwen\b/i,/\bWeer\b/i,/\bPrijzen\b/i],
  en: [/\bVandaag\b/i,/\bInstellingen\b/i,/\bVerbruik\b/i,/\bBatterij\b/i,/\bBesparing\b/i,/\bZonnig\b/i,/\bToon\b/i,/\bLogbuch\b/i,/\bGeplant\b/i,/\bKosten\b/i,/\bErsparnis\b/i,/\bStromkosten\b/i,/\bErwartung\b/i,/\bWetterdiagramm\b/i,/\bZonvoorspelling\b/i,/\bvertrouwen\b/i,/\bWeer\b/i,/\bPrijzen\b/i,/\bHeute\b/i,/\bMorgen\b(?!\s)/i,/\bLaden\b/i,/\bEntladen\b/i,/\bKeine\b/i,/\bAktuell\b/i,/\bKumulativ/i,/\bPrognos/i,/\bGerapporteerde\b/i,/\bEffectieve\b/i]
};
function hassTokens(tok){ return {hassUrl:base,access_token:tok.access_token,refresh_token:tok.refresh_token,token_type:tok.token_type||'Bearer',expires_in:tok.expires_in||1800,expires:Date.now()+(tok.expires_in||1800)*1000,clientId:base+'/',ha_auth_provider:'homeassistant'}; }

let total=0;
for (const lang of ['nl','de','en']){
  const dir = path.join(outBase, lang); fs.mkdirSync(dir,{recursive:true});
  const browser = await chromium.launch({executablePath:'/usr/bin/chromium', headless:true});
  const context = await browser.newContext({viewport:{width:1400,height:2000}, locale: lang==='nl'?'nl-NL':lang==='de'?'de-DE':'en-GB'});
  await context.addInitScript((tokens)=>{ localStorage.setItem('hassTokens',JSON.stringify(tokens)); }, hassTokens(store[lang+'_tok']));
  const page = await context.newPage();
  for (const p of paths){
    await page.goto(base+p.url,{waitUntil:'domcontentloaded',timeout:60000});
    await page.waitForTimeout(6000);
    await page.screenshot({path:path.join(dir,`${p.name}-full.png`), fullPage:true});
    const cards = await page.locator('ha-card, goodwe-tou-card, goodwe-tou-planner-card, goodwe-tou-soc-card, goodwe-tou-cost-card, goodwe-tou-savings-card, goodwe-tou-profile-card, goodwe-tou-log-card, goodwe-tou-mode-card, goodwe-tou-power-card, goodwe-tou-deviation-card, goodwe-tou-weather-summary-card').elementHandles();
    let i=0; for (const card of cards){ const box=await card.boundingBox(); if(!box||box.height<20||box.width<20) continue; const name=await card.evaluate(el=>el.tagName.toLowerCase()); i++; await card.screenshot({path:path.join(dir,`${p.name}-${String(i).padStart(2,'0')}-${name}.png`)}); }
    const texts = await page.evaluate(()=>{ const cards=[...document.querySelectorAll('ha-card, goodwe-tou-card, goodwe-tou-planner-card, goodwe-tou-soc-card, goodwe-tou-cost-card, goodwe-tou-savings-card, goodwe-tou-profile-card, goodwe-tou-log-card, goodwe-tou-mode-card, goodwe-tou-power-card, goodwe-tou-deviation-card, goodwe-tou-weather-summary-card')]; return cards.map((el)=>({tag:el.tagName.toLowerCase(), text:(el.innerText||'').replace(/\s+/g,' ').trim().slice(0,500)})); });
    for(const t of texts){ const hits=(bad[lang]||[]).filter(re=>re.test(t.text)).map(re=>String(re)); if(hits.length){ total++; console.log('MIXED', lang, p.name, t.tag, hits.join('|')); console.log('  ', t.text.slice(0,200)); } }
    console.log('ok', lang, p.name, 'cards', i);
  }
  await browser.close();
}
if(total>0){ console.error(`FAILED: ${total} mixed-language findings`); process.exit(1); }
console.log('PASSED: no mixed-language findings');
