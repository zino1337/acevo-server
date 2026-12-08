## Why

Admins often plan sessions in minutes but need exact seconds for player waits and pit windows. A single format choice makes the whole race weekend easier to edit.

## What Changes

- Add a “Session times” selector beside the Configuration tabs. Start in seconds and offer minutes and seconds for every session interval and the durations preview.
- Accept whole minutes or `m:ss` in the alternate format. Use the existing integer seconds throughout the server.

## Capabilities

### New Capabilities

- `dashboard-session-times` covers entering and displaying session intervals in the admin dashboard.

## Impact

Dashboard frontend and its tests only. Existing ENV units, launcher files, profiles and APIs keep their formats.
