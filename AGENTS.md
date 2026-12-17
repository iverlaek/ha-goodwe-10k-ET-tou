# Agent notes

- After each modification to HA 20.112 (or 55.112) config/frontend files, **always restart the affected Home Assistant instance** so changes load. Do this even for frontend/JS-only changes: the Android HA app has no Ctrl+Shift+R and often does not pick up pushed card/JS updates until HA is restarted.
- For `goodwe-tou-planner-card.js` frontend changes, also hard-refresh desktop browsers (Ctrl+Shift+R) after restart.
- When changing a Lovelace card JS, bump `CARD_VERSION` and the HA Lovelace resource `?v=` for that card, then restart HA. Keep an in-card version check (fetch JS with `cache: "no-store"`, reload when `CARD_VERSION` differs) so Android/web clients auto-pick up new versions. One-time recovery on a stuck Android client: HA Companion app → Settings → Troubleshooting → **Reset frontend cache**.

## TODO/reminders (tax calculations)
- When touching tax/pricing calculations again: wire automatic periodic CSV export (15-min rows) into coordinator using supplier dir `/config/www/<Supplier>/verbruiksgegevens_YYYY-MM.csv`; currently only naming/lookup/helpers exist, no periodic writer. Confirm P1 field mapping before enabling.
- 2027 Zonneplan-methode is modeled as simple on/off price adjustment (`zonneplan_method`); real correction is supplier settlement based on battery-in/out vs smart meter volumes. Revisit if we get real per-slot battery/grid-origin data.
- Invoice CSV format: keep `#` metadata header + semicolon column header; loader skips `#` lines.

## Versies / HA update (les)
- Houd `custom_components/goodwe_tou/manifest.json` versie gelijk aan de GitHub release/tag die je uitrolt. Bij release: bump manifest versie, commit, tag (`vX.Y.Z`) en push — dan klopt HA/HACS update-check (lokaal = github = geïnstalleerde addon).
- Na handmatige deploy op HA: manifest op HA moet dezelfde versie bevatten als de bedoelde release; anders meldt HA “update beschikbaar/ouder”.

## Vertalingen / publicatie-check (verplicht)
- Taalkeuze is **niet** manueel: UI volgt automatisch het HA-gebruikersprofiel (`hass.locale/language` / HA user language). Geen taal-selector voor eindgebruikers toevoegen.
- **Geen hardcoded UI-teksten.** Alle gebruikerszichtbare teksten moeten via vertaaltabellen lopen (HA: `translations/{en,nl,de}.json` + `translation_key`; backend: `i18n.py`; frontend: `goodwe-tou-i18n.js`). Geen nieuwe strings direct in Python/JS/HTML.
- Vertaalbronnen (beperk tot deze): `custom_components/goodwe_tou/translations/{en,nl,de}.json` (HA config/entities), `custom_components/goodwe_tou/i18n.py` (backend), `custom_components/goodwe_tou/www/goodwe-tou-i18n.js` (frontend cards). Nieuwe taal = deze 3 bestanden uitbreiden.
- Bij omzetten van hardcoded tekst: noteer brontaal in inventaris (`docs/hardcoded-texts-tou.md`) zodat woordvolgorde/nuance per taal correct blijft.
- **Verplicht bij elke iteratie die naar GitHub wordt gepubliceerd:** neem screenshots per taal (nl/de/en) van alle TOU-kaarten/tabs op 20.112, voer OCR + DOM-tekst taalconflict-check uit, en verhelp gemengde teksten vóór tag/push. Bewaar bewijs (PDF/PNG’s) lokaal.
