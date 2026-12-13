# Deployment notes (HA custom components)

## SSH-copy deploys and Marketplace update metadata

If you deploy a custom component by copying files over SSH (not via Marketplace/HACS install), HA's Marketplace/HACS update entity may still show the old installed version.

For this repo (`goodwe_tou`, Marketplace repo id `1457838314` on known instances):

1. SSH-copy files to `/config/custom_components/goodwe_tou` and sync `/config/www/goodwe_tou` as usual.
2. Bump Lovelace resource cache-bust URLs (e.g. `?v=...`) if resources are registered.
3. Restart HA.
4. If the **Marketplace** update entity still shows an old `installed_version`:
   - Call WS `marketplace/repository/install` with `{"repository":"1457838314"}` (or use the appropriate Marketplace API), then restart HA if it reports `pending-restart`.
   - If Marketplace storage keeps overwriting, inspect `~/.storage/marketplace.repositories` and consider the install command as the authoritative fix; direct edits may be overwritten.

For other Marketplace-managed integrations, find the repository id via `marketplace/repository/info` lookups and repeat.

## Weather / outdoor temperature (required for TOU profile)

The TOU consumption profile bins load by outdoor temperature. Future installations **must** have a reliable weather/outdoor temperature source with long-term history:

- **Recommended (global, no API key):** Open-Meteo or Met.no (`met`) weather integration. Works in most countries.
- **Netherlands option:** KNMI (via HACS `NL Weather` / `ha-knmi`) for local station data.
- Ensure the outdoor temperature is recorded in HA recorder/statistics long-term. If historic temp data is sparse, the profile falls back to imported/statistic outdoor sensors (`sensor.buiten_temperature_avg`, `sensor.outside_temperature_avg`, `sensor.openweathermap_temperature`) when available.
- When migrating from another HA, import historic outdoor temp statistics via WS `recorder/import_statistics` before expecting full temp-bin coverage.

## Other checks (from project conventions)

- After code updates on `.20.112`, restart HA and verify state.
- Apply pending updates in HA UI where appropriate before declaring done.
- For dashboard edits, prefer WS `lovelace/config/save` with a rollback JSON copy saved locally.
