# Tasks

## 1. Record live Practice bests

- [x] 1.1 Add `-log_debug=gameplay` to the dedicated server launch in `scripts/run_server.sh`. Verify on staging that it emits the complete `[Leaderboard]: lines {` messages; use `-log_trace=gameplay` only if it does not. Record the native session start line that gives the session type, track and layout.
- [x] 1.2 In `_tee_output`, assemble complete leaderboard messages and resolve driver, player id, model and active Practice layout. Remember each player/model's observed session best independently of SQLite and hand genuine improvements to the writer without blocking. Reset session state at the next session or server process.
- [x] 1.3 Drop consumed leaderboard and gameplay debug lines from `server.log` and the container output. Log the single missing-verdict warning after three Practice laps without a readable message.
- [x] 1.4 Add an anonymized regression fixture for the measured two-lap sequence. Assert that 62,454 ms is recorded during Practice and that the faster invalid 56,898 ms never is. Cover repeated, truncated, interleaved and multi-car messages, an unattributed car, a non-Practice session, and that no leaderboard line reaches the log.

## 2. Store records

- [x] 2.1 Implement the single background writer, `bests` table in `/data/leaderboard.sqlite3` and improvement-only upsert. Store car name and mod status from metadata. Test different cars, shared nicknames, renames, slower later bests, layout changes and restart. Hold a write lock, feed an improvement and further game lines, and verify those lines reach the admin log before releasing the lock. After release the improvement appears once.
- [x] 2.2 Publish a complete snapshot and its ETag together at startup, after committed writes and on active session, layout or server name changes. Test rotation to an empty layout with the old ETag (`200`, new current marker), then the new ETag (`304`). Verify a saved filter survives and the public snapshot contains no player ids.

## 3. Serve the page

- [x] 3.1 Add the leaderboard listener on `LEADERBOARD_PORT` (default `8091`) with its own handler: `GET`/`HEAD` plus `POST` on the three admin endpoints, path allowlist, `LEADERBOARD_USER`/`LEADERBOARD_PASSWORD` via `check_basic_auth`, 10-second timeout, 32-connection limit, memory-only responses and the security headers. Test with and without password, `405` for other methods, `404` for dashboard routes and log files, `304` for unchanged data, idle connections beyond the limit, and a failed port bind that leaves the dashboard running.
- [x] 3.2 Build `leaderboard.html`, `leaderboard.css` and `leaderboard.js` from the mockup, with self-hosted Roboto and Roboto Mono plus their license. Poll every second while visible, show the reconnecting state after three seconds, keep the selection in the URL fragment, default to the current layout, and highlight new bests. Verify ties, gaps, mod marker, empty state, mobile layout, both themes and that no request leaves the leaderboard port.
- [x] 3.3 Add moderation to the same page: lock control only when `LEADERBOARD_ADMIN_PASSWORD` is set, sign-in dialog, password kept in memory, `X-Leaderboard-Admin` header on `/api/admin/login`, `/api/admin/remove` and `/api/admin/reset`, one-click remove and one-click "Reset leaderboard" for all cars on the selected track/layout, 1 KiB body limit. Test an empty admin password (no control, `403`), wrong and correct passwords, a missing header, both credentials together on HTTP, sign-out and password field cleanup, reset scope with a car filter active, and that the admin dashboard is unchanged.
- [x] 3.4 Update the Compose examples and README: optional port mapping, `LEADERBOARD_PORT`, `LEADERBOARD_USER`, `LEADERBOARD_PASSWORD`, the difference from `SERVER_SPECTATOR_PASSWORD`, `LEADERBOARD_ADMIN_PASSWORD` for moderation, the database file on the data volume, Practice-only recording, and optional TLS for password transport. Keep the port unpublished by default.
- [x] 3.5 Test remove and leaderboard reset during Practice, including a stale delete after a new insert and an improvement already queued before moderation. After the operation succeeds, replay sector and invalid-lap snapshots carrying the old 62,454 ms best. Records stay absent until a genuine improvement. Verify a fresh best can also be recorded in the next Practice.

## 4. Verify on staging

- [ ] 4.1 With two drivers in one Practice, measure from the native game's timestamp on the finish-line lap message to the first browser frame showing the corresponding improved row on a visible page. Match driver, car and lap time. Record clock offset and uncertainty before and after the test. Verify the two-second bound including uncertainty, the faster invalid lap stays excluded, and the records survive a container restart.
- [x] 4.2 Run a Practice of at least 30 minutes with the chosen log setting. Confirm that `server.log` grows no faster than without it and that the dashboard stays responsive while a client holds idle connections on the leaderboard port.
- [x] 4.3 Verify a Practice-to-Qualifying transition on one layout with a driver connected throughout. Fleet 5134 cleared the current layout marker and excluded a 52,959 ms Qualifying lap that would have beaten the stored 54,723 ms Practice best. See the timestamps in `design.md`.

## 5. Polish the page

- [x] 5.1 Show car names as defined in `design.md` (Readable car names): metadata display name without the variant suffix, derived when publishing, the same label in the table and the car selector. Test an official car, a multi-variant model, a mod car, a row stored as "KTM X-Bow GT2 - GT2" by the first version, and a model missing from the metadata.
- [x] 5.2 Remove the entry and car count from the live page, as in the updated mockup. Verify that nothing appears in the toolbar besides the filters and the admin controls, and nothing below the table.
- [x] 5.3 Add the show/hide password button to the sign-in dialog as in the mockup: an eye icon inside the field's right edge, `aria-pressed` and a matching label, focus returning to the field. Verify mouse and keyboard use, both themes, and that the field is hidden and empty whenever the dialog opens or closes.
- [x] 5.4 Place driver name search first in the leaderboard and mockup. Verify autocomplete for the selected standings, duplicate names, partial matches, ranks and gaps, no results, and saved filters during live updates and reloads.
- [x] 5.5 Extend the README preview to show the dashboard and leaderboard in light and dark mode.
- [x] 5.6 Label the track filter "Track" and show only "Leaderboard is empty." for empty standings. Verify in the browser that one click removes an entry or resets the selected leaderboard for all cars without a dialog.
