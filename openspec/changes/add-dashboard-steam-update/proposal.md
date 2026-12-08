## Why

After a game patch, admins need to know whether their AC EVO dedicated server is current. Today SteamCMD runs at container startup, and the dashboard's Restart action only restarts the game process.

## What Changes

- Check the installed server against the public Steam build when the admin dashboard opens.
- Show a single button labelled **Update** beside Restart. Enable it only for a newer public build. An available update can be installed from there while the dashboard stays online.

## Capabilities

### New Capabilities

- `steam-server-updates` covers checking and installing game server updates from the admin dashboard.

### Modified Capabilities

None.

## Impact

Uses the existing SteamCMD installation, update script, server controls, status and logs. Docker image releases continue through the existing deployment workflow.

Admins see update progress and can retry a failed installation. The save actions reflect unsaved configuration edits.
