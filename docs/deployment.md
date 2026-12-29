# Deployment notes (HA custom components)

## Marketplace/HACS releases

Marketplace/HACS updates are driven by **GitHub Releases**, not by pushing a bare
git tag. Pushing a tag such as `v4.2.1` without a published GitHub Release leaves
Marketplace showing the previous release as the latest available version.

This repository publishes a GitHub Release automatically from
`.github/workflows/release.yml` whenever a `v*` tag is pushed. For a normal
release:

1. Keep `custom_components/goodwe_tou/manifest.json` and every bundled card's
   `CARD_VERSION` on the same version as the tag.
2. Commit, tag `vX.Y.Z`, and push both `main` and the tag.
3. Confirm the `Release` workflow created the GitHub Release and that
   Marketplace/HACS sees `vX.Y.Z` as available.
4. Install the update through Marketplace/HACS, restart Home Assistant, and
   hard-refresh desktop browsers (or reset the frontend cache on Android).

## SSH-copy deploys and Marketplace update metadata

If you deploy a custom component by copying files over SSH (not via
Marketplace/HACS install), HA's Marketplace/HACS update entity may still show
the old installed version.

For this repo (`goodwe_tou`, Marketplace repo id `1457838314` on known
instances):

1. SSH-copy files to `/config/custom_components/goodwe_tou` and sync
   `/config/www/goodwe_tou` as usual.
2. Bump Lovelace resource cache-bust URLs (e.g. `?v=...`) if resources are registered.
3. Restart HA.
4. If the **Marketplace** update entity still shows an old `installed_version`,
   prefer installing/updating through the supported Marketplace UI and then
   restarting HA when it reports `pending-restart`. Do not hand-edit Home
   Assistant's internal `.storage` files.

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
