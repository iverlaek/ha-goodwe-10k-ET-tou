# Lovelace storage dashboard edits (HA .20.112/.55.112)

## Use HA skills first

- **Load `home-assistant-best-practices` before making HA changes.** In OpenCode: `skill({ id: "home-assistant-best-practices" })`.
- This skill covers HA-safe workflows and anti-patterns, including: **do not edit `.storage/` or other HA internal state directly**; use the HA REST/WebSocket API or UI instead.
- For dashboard/card changes, follow the skill’s dashboard references (`references/dashboard-guide.md`, `references/dashboard-cards.md`) before editing.

## Symptom
You edit `/config/.storage/lovelace.<dashboard>` (or use `scp`/`tee`), hard-refresh the browser, but the UI still shows the old card/config.

## Causes
- **HA caches storage dashboards in memory.** Direct `.storage` edits are not the supported update path and may not be served until Home Assistant Core restarts.
- **Browser/frontend cache** can also mask changes, but a private window/hard refresh rules this out.
- **Wrong dashboard file**: `lovelace.lovelace` is the default Overview dashboard; other storage dashboards are `lovelace.<url_path>` as listed in `.storage/lovelace_dashboards`.

## Safe procedure
1. **Identify the actual dashboard/view/card** before editing.
   - Check `.storage/lovelace_dashboards` for `id/url_path/mode`.
   - Confirm the target is a storage dashboard, not YAML mode.

2. **Prefer the HA Lovelace API/UI for config changes.** Avoid direct `.storage` edits. If you must patch on disk (emergency), treat it as temporary and reload properly.

3. **After a disk edit, force HA to reload it.** For storage dashboards, restart Home Assistant Core:
   ```sh
   # on HA OS host
   ha core restart
   # or via Supervisor API with SUPERVISOR_TOKEN
   ```
   `lovelace.reload_resources` only reloads YAML-configured resources, not storage dashboard config.

4. **Verify the live config, not just the file.**
   - Add a temporary visible marker card/text in the target view, then confirm it appears in the UI.
   - Remove the marker after verification.
   - If the marker does not appear, you are editing the wrong dashboard/view or HA has not reloaded the config.

5. **Keep a backup before patching.**
   ```sh
   cp /config/.storage/lovelace.lovelace /tmp/lovelace.lovelace.bak-$(date +%Y%m%d-%H%M%S)
   ```

6. **Check current entity states when debugging templates.** A color/JS template can be "correct" but look wrong if the referenced entity has unexpected sign/state/availability. Verify with `/api/states/<entity>` or Developer Tools States.

## Battery arrow case (2026-11-28)
- Problem: button-card color template updated in `.storage/lovelace.lovelace`, but UI kept old green logic after hard refresh/private window.
- Root cause: storage file was updated on disk, but HA had not reloaded the cached dashboard config.
- Fix: reapply correct card config, restart HA Core, hard-refresh dashboard; verify with temporary marker before/after.
- Rule: for storage Lovelace edits, **file write != live dashboard** until HA reloads/restarts.