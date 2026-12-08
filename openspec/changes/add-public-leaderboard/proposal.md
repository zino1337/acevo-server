# Proposal

## Why

Drivers want to see a valid new personal best as soon as they cross the line during an ongoing Practice, and find it again after they leave. A spectator needs a small, read-only page that remembers the fastest valid Practice time for each driver and car on each layout.

## What Changes

- Record valid Practice bests at the finish line from the game's own per-car leaderboard update, which the dashboard already receives on the server's output stream. Staging confirmed that the game excluded a faster invalid lap immediately.
- Keep bests across sessions, layout changes and restarts in one SQLite file on the existing data volume.
- Serve the leaderboard page on its own port, unpublished by default, with an optional `LEADERBOARD_PASSWORD`. Plain HTTP works with either password, and operators can add TLS at their proxy. The listener is hardened so that public traffic cannot affect the dashboard or the game server.
- Follow the [HTML mockup](../../../docs/leaderboard-mockup.html): server name, live status, layout and car selectors, one standings table with position, driver, car (marked when it is a mod), best lap and gap. Cars appear by name without the variant suffix, and no counts appear. Dashboard typography with self-hosted fonts, the same layout in both themes.
- Let an admin unlock moderation on the same page with `LEADERBOARD_ADMIN_PASSWORD`, then remove an entry or reset a track/layout's leaderboard. Repeated game snapshots preserve that decision during the running Practice.
- Announce each new or faster stored best in the game chat, on by default, controlled by `LEADERBOARD_ANNOUNCE` and by the same setting in the leaderboard admin view and the password-protected web dashboard. This depends on finding a supported way to send server chat first.

Out of scope for this change: importing native result files, Qualifying and Race sessions, separating results by ballast, restrictor or game version, and other changes to the admin dashboard.

## Capabilities

### New Capabilities

- `public-leaderboard` covers recording, retaining, moderating and displaying valid Practice personal bests.

### Modified Capabilities

## Impact

The change touches the dedicated server launch arguments, the server output reader in the dashboard process, possibly the server's standard input for chat, persistent storage under `/data`, and deployment documentation. The existing admin Live view keeps its behavior. The leaderboard uses the Python standard library and local files only.
