# Support Assetto Corsa EVO 0.10 dedicated servers

## Why

The current wrapper turns an official Eifel profile into Practice and drops start modes and driving assists. Windows build 27201407 also ships ten new mechanical presets and revised performance indicators for all 100 returning presets.

## What Changes

- Host Eifel Free Roam with the official track, clock, weather, traffic, collisions and spawn selection. Configure standing, short rolling and full rolling starts for timed and lap races.
- Mirror the Windows Event Settings tabs General, Assists and Cars inside the existing dashboard. Review the [standalone HTML mockup](mockups/event-settings.html) with the operator before implementing the visual change.
- Carry 0.10 assists, local-server mode and extra arguments through ENV, Windows launcher imports, dashboard editing, profiles and the Proton invocation. Keep existing Practice and Race Weekend configurations usable.
- Refresh the bundled vehicle and event catalogs, the public car/category/track lists, scores and filter bounds. Keep official variants, runtime models and installed mods distinguishable.
- Require end-to-end acceptance of the release candidate on the ACEVO STAGING instance in Fleet Production before release. Exercise the deployed dashboard, Steam updater, Linux/Proton server and public leaderboard with one driver using one matching 0.10 game client. Verify Practice, Race Weekend, Eifel Free Roam, the Sprint controls available to the solo driver, and record delivery to a staging Discord destination. [Fleet Staging acceptance checklist](tasks.md#6-fleet-staging-live-acceptance)
- Keep the supplied changelog, original Windows reference package, vehicle score comparison and project impact assessment with this change.

## Capabilities

### New Capabilities

- `vehicle-catalog` covers selectable official presets, performance scores and their representation across configuration, documentation and timing.
- `event-configuration` covers event-specific session settings, track selection, start modes and driving assists.
- `launcher-configuration` covers operator inputs, saved profiles, validation, previews and the executable arguments that reach the dedicated server.

### Modified Capabilities

None. The existing Practice leaderboard, Discord, session-time, restart confirmation and Steam update changes keep their current contracts.

## Impact

The implementation touches `config/`, `scripts/launch_payloads.py`, bundled mappings, the dedicated launch invocation, dashboard metadata/configuration/frontend, examples, documentation and regression fixtures. Steam app 4564210 supplies the game binary. Linux image release and verification continue through the existing staging/main workflow. The captured build anchors comparisons. Steam continues to follow the public branch.
