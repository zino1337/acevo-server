# Design

## Context

On 2026-12-08, Fleet staging instance 5134 ran AC EVO `0.9.0+release.48` on Suzuka East. One driver stayed connected for both timed laps in the same Practice. We captured the native server output before the session ended. All timestamps below use the game server's UTC clock.

| Lap              | Finish log   | Native leaderboard update | Last lap / flags | Personal best / flags |
| ---------------- | ------------ | ------------------------- | ---------------- | --------------------- |
| Accepted         | 12:47:56.009 | 12:47:56.012              | 62,454 ms / 2    | 62,454 ms / 2         |
| Faster, rejected | 12:48:52.907 | 12:48:52.911              | 56,898 ms / 1    | 62,454 ms / 2         |

The completed report, `results_20261208_124943_practice.json`, recorded both time/flag pairs and the single official best `62454`. It confirms the live verdict; this change does not import reports.

What the measurement does and does not show:

- The 3 ms and 4 ms are the gap between two lines inside the game's own log. They do not include the time until the line reaches the dashboard through Proton and the output pipe, nor the browser refresh. End-to-end latency is an acceptance test (task 4.1).
- The evidence is one driver and two laps. Several cars on track at once have not been measured live.
- The meaning of the `flags` values is inferred from this one sample. The design therefore does not depend on it.

### Staging acceptance on the implemented page

Fleet 5134 served the image built from `c9d3c01` on 2026-12-08. One driver stayed on Suzuka East in the same KTM X-Bow GT2 for four laps. The real output with `-log_debug=gameplay` produced these browser results during Practice.

| Lap        | Native finish (UTC) | Lap time | Visible best | Finish to paint |
| ---------- | ------------------- | -------- | ------------ | --------------- |
| 1          | 14:07:43.620        | 0:57.327 | 0:57.327     | 0.30–0.52 s     |
| 2          | 14:08:39.854        | 0:56.235 | 0:56.235     | 0.06–0.24 s     |
| 3, invalid | 14:09:35.585        | 0:55.731 | 0:56.235     | —               |
| 4          | 14:10:30.308        | 0:54.723 | 0:54.723     | 0.63–0.86 s     |

A visible Chromium page observed each row update between adjacent animation frames. Direct HTTP Date samples before and after each improvement bounded the server-minus-browser clock offset at +3.343 to +3.533 s, +3.336 to +3.488 s and +3.348 to +3.552 s respectively. The latency ranges include that uncertainty. Simultaneous attribution for two real drivers remains open.

The 35-minute Practice configuration served the public page throughout the 30-minute observation. The dashboard's actual `server.log` contained 1,274 lines from 13:49:03.869 through 14:19:19.643 UTC, including the four laps and zero gameplay debug, trace or leaderboard lines. With one idle spectator connection the authenticated admin status returned in 99 ms. An idle spectator socket timed out in about 10 seconds. In a separate replay of the captured 246,500-byte native trace, both the ordinary-log baseline and the new output contained exactly the same 51,458 bytes.

With zero drivers connected, Fleet replaced the container and restored the five-minute Practice setting. The new Practice started at 14:19:57 UTC. The public snapshot retained the same row ID, driver, car and best of 54,723 ms on Suzuka East.

In a second run on Suzuka East, one driver stayed connected through a Practice-to-Qualifying transition in the same KTM X-Bow GT2. The Practice lap was 55,476 ms at 14:52:22.947 UTC. At 14:54:35.264 the game logged `TimeAttackRemote Qualifying created`, and the public snapshot cleared `current_layout`. The Qualifying lap at 14:56:28.003 was 52,959 ms, faster than the stored 54,723 ms. The snapshot still showed 54,723 ms after the finish. This verifies the Practice-only filter. Chat delivery is covered separately below.

## Goals / Non-Goals

Goals: a valid Practice personal best is visible on an open leaderboard page within two seconds of the finish line; bests survive session rotation and container restarts; the public port cannot harm the dashboard or the game server; the code stays small.

Non-goals: importing native result files, Qualifying and Race sessions, separating results by ballast, restrictor or game version, hashing player ids, streaming connections, a separate admin page or changes to the admin dashboard beyond its chat switch.

## Decisions

### Use the game's own personal best from the output stream the dashboard already reads

There is no new connection to the game server. `dashboard/server_control.py` already reads every line of the dedicated server's stdout in `_tee_output` and hands it to `live.consume_line`. A new consumer in the same loop reads the game's per-car leaderboard messages.

Add `-log_debug=gameplay` to the launch in `scripts/run_server.sh`. The staging capture used `-log_trace=gameplay`, where the complete multiline `[Leaderboard]: lines {` messages were labelled `[gameplay] [debug]`. Verify that the debug level emits them; fall back to the trace level only if it does not.

Verdict rule, per complete leaderboard message and per car in it:

1. Parse only complete messages, up to the closing brace. Discard partial or interleaved blocks.
2. Read `car_id.a` and `car_id.b` and `car_state.best_personal_lap.laptime_ms`.
3. During Practice, keep the last observed positive game best in memory for each attributed player and car model on the active layout. Forward the first such best in the session and each strictly faster value. Keep this comparison value across moderation and reconnections within that session. Start fresh for the next game session.

On the rejected staging lap only `last_lap` changed. The rule uses the game's own personal best without interpreting `flags` or `current_flags` (already 2 on the outlap). The admin parser's `New lap carId` line carries no validity. In the captured session, several sector updates repeated the accepted 62,454 ms before the next finish. Remembering the observed best separately from its database row prevents those updates from restoring a moderated record.

Attribution: the native connection car id is two 16-digit hex words. They match the leaderboard's decimal `car_id.a` and `car_id.b`, in that order. Treat them as integers. The connection events also give the nickname, the player id and the car model. Reset these associations on a session change and when a new server process starts. The captured session starts with `[gameplay] [info] TimeAttackRemote Practice created` and `[server] [info] Season Definition`. The latter precedes a multiline JSON document. Select the active event and session with `season_cache.current_event_id` and `current_session_id`. Read the session's name and its scene's `track_content_data.name` and `track_layout_name`. The fixture retains the relevant fields.

### Keep the log volume where it is today

The consumer tells `_tee_output` whether a line belonged to a leaderboard message or to other `[gameplay]` debug output enabled for this feature. Those lines are consumed and then dropped: they are not written to `/data/logs/server.log` or to the container output. `server.log` is only truncated when the server starts, so writing them would grow it without bound during a long-running server. All other lines are written as before.

If a server process completes three Practice laps (`New lap carId`, already parsed by `live.py`) without a single parsable leaderboard message, print one warning line, once per server process, that leaderboard verdicts are missing and the game's log format may have changed. This is the only health signal.

### One SQLite table on the data volume

Use the standard-library `sqlite3` with `/data/leaderboard.sqlite3` in WAL mode and one table:

```sql
CREATE TABLE IF NOT EXISTS bests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  track TEXT NOT NULL,
  layout TEXT NOT NULL,
  player_id TEXT NOT NULL,
  car_model TEXT NOT NULL,
  nickname TEXT NOT NULL,
  car_name TEXT NOT NULL,
  is_mod INTEGER NOT NULL DEFAULT 0,
  lap_ms INTEGER NOT NULL CHECK (lap_ms > 0),
  UNIQUE (track, layout, player_id, car_model)
);
```

The stdout reader hands attributed improvements to a single background writer through a nonblocking handoff. The reader never calls SQLite, rebuilds a snapshot or waits for the writer. The writer owns the SQLite connection and processes improvements, session changes and moderation in order. An upsert replaces an existing row and its nickname only when `excluded.lap_ms < bests.lap_ms`. `car_name` and `is_mod` come from the existing car metadata (`dashboard/metadata.py`).

After committing a change the writer builds the replacement snapshot and publishes it as a whole. Readers can use the previous snapshot throughout a write or rebuild. A successful moderation response acknowledges the committed change and the published snapshot. Earlier queued improvements therefore cannot undo a deletion after acknowledgement.

The player id is stored as the game reports it (the Steam id). It is the stable key that separates two players with the same nickname. It never leaves the database: the public data contains only the row `id`, nickname, car name, mod flag and lap time. The existing `server.log` on the same volume already contains the same ids, so hashing would add code without protecting anything.

### A separate, hardened listener

Start a second `ThreadingHTTPServer` in a daemon thread from `dashboard.app.serve`, on `LEADERBOARD_PORT` (default `8091`). The base Compose files do not publish it. If the port cannot be bound, log a warning and keep the dashboard running.

Its handler class is separate from the admin handler and:

- answers `GET` and `HEAD` on `/`, `/leaderboard.css`, `/leaderboard.js`, `/fonts/*.woff2` and `/api/leaderboard`, and `POST` only on `/api/admin/login`, `/api/admin/remove`, `/api/admin/reset` and `/api/admin/announce`;
- returns `405` for other methods on those paths and `404` for every other path;
- sets a 10-second socket timeout per connection (`timeout = 10` on the handler);
- handles at most 32 connections at once; further connections are closed immediately;
- serves files from memory (loaded at startup) and the ranking from a cached snapshot, so spectator traffic causes no disk access;
- checks Basic Auth with the existing `check_basic_auth` helper against `LEADERBOARD_USER` (default `viewer`) and `LEADERBOARD_PASSWORD` (empty means public), with its own realm;
- sends `Content-Security-Policy: default-src 'self'`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`;
- catches every exception in the request so that a fault stays inside the listener.

These settings are unrelated to the game's own `SERVER_SPECTATOR_PASSWORD`. Plain HTTP supports both passwords. The README describes an optional TLS reverse proxy in front of the port when `LEADERBOARD_PASSWORD` or `LEADERBOARD_ADMIN_PASSWORD` is set, because passwords sent over plain HTTP are readable on the network.

### Snapshot and page

The versioned JSON snapshot contains the effective server name, the current Practice layout and ranked entries per layout (`id`, `nickname`, `car`, `is_mod`, `lap_ms`), whether moderation is enabled and whether chat announcements are on (`announce`). Publish it at startup and update it on record or moderation changes, announcement switches, active session transitions and effective server name changes. A rotation updates the current marker and includes the new layout even when it has zero rows. Clear the marker when Practice ends. Publish the contents and ETag together. With `Cache-Control: no-cache`, a matching `If-None-Match` receives `304`; an old or absent validator receives the current snapshot.

The page polls the snapshot every second while it is visible and fetches immediately when it becomes visible again. A successful refresh, including a matching `304`, keeps the page live. After three seconds without a successful refresh the page shows the reconnecting state and keeps the last standings.

The page follows the mockup. The selected layout and car are kept in the URL fragment, so they survive polling, a reload and a shared link. Without a fragment, the page selects the current layout and all cars; when no Practice is running, it selects the first layout in the list. It ranks the visible entries by time, gives equal times the same position and computes gaps against the fastest visible entry. When an entry's time drops or a new entry appears between two snapshots, the row is highlighted as a new best for a few seconds.

Fonts: ship Roboto and Roboto Mono (regular and medium, `woff2`) with their license file next to the leaderboard assets. The page makes no requests to other hosts. The admin dashboard keeps its current font loading; that is out of scope.

### Moderation on the same page

There is one page. Moderation is enabled only when `LEADERBOARD_ADMIN_PASSWORD` is set. The snapshot then carries `"moderation": true` and the page shows a small lock button at the end of the top bar: icon only, low emphasis, but reachable by keyboard. Without that password the button is absent and the admin endpoints return `403` before touching any record. The password-protected web dashboard can change only the shared chat setting described below.

The leaderboard has its own admin password instead of reusing `DASHBOARD_PASSWORD`. The page is meant for the internet, often over plain HTTP. A leaked or guessed leaderboard password then only allows deleting times, not controlling the server.

Sign-in and writes:

1. The lock button opens a small dialog with one password field. The page sends `POST /api/admin/login`; the server compares with `hmac.compare_digest` and answers `204` or `403`.
2. On success the page keeps the password in memory only, not in browser storage; closing the dialog clears its password field, and signing out or reloading drops the credential. It switches to the admin view: a remove button per row and "Reset leaderboard" next to the selectors. The lock button then reads "Admin" and signs out when clicked.
3. Every write sends the password in an `X-Leaderboard-Admin` header with a JSON body of at most 1 KiB. The server checks it on each request and keeps no session. The header leaves `Authorization` free for the optional viewer Basic Auth, and it blocks cross-site form posts because the listener sends no CORS headers.
4. When viewer authentication is configured, login, remove and reset require it as well.

Endpoints:

- `POST /api/admin/remove` with `{"id": <row id>}` deletes one row. SQLite never reuses a committed row ID. Removing an already absent ID succeeds without affecting other entries. The page removes it with one click and no confirmation dialog.
- `POST /api/admin/reset` with `{"track": "...", "layout": "..."}` deletes every row of that track/layout, for all cars regardless of the car filter. The page labels it "Reset leaderboard" and asks for one confirmation that names the track/layout and the number of times.
- `POST /api/admin/announce` with `{"enabled": true}` or `{"enabled": false}` switches chat announcements (see below). The admin view shows the switch "Chat announcements" next to "Reset leaderboard", without confirmation.

The writer handles both in order with improvements and answers after commit and snapshot publication. Removing a row or resetting a leaderboard clears stored results and keeps the running session's observed bests. Only a fresh game personal best can reintroduce a row in that session. The first accepted best of a later Practice is eligible normally.

### Readable car names

The game reports the car model (`ks_ktm_x_bow_gt2`), not the variant preset the driver chose. The metadata display name carries the variant after `" - "` ("KTM X-Bow GT2 - GT2", "BMW M2 CS Racing - 450"). The leaderboard cannot know the variant, so the suffix is misleading as well as redundant.

Derive the label when building the snapshot: look up `car_model` in the current metadata and keep the text before the first `" - "`. If several variants share the model, their prefixes already agree. If the model is missing from the metadata, for example a removed mod, strip the suffix from the stored `car_name`, or show `car_model` when nothing is stored. Rows written by the first version therefore change their label without a migration, and keep their id and time. The car selector lists the same labels. No count of entries or cars appears on the page; the mockup is updated accordingly.

### Chat announcements

The writer hands every committed upsert that changed a row (`rowcount` 1) to a separate announcer thread through a nonblocking queue. Removals, resets, unchanged repeats and slower bests produce nothing. The announcer formats one line and sends it through the game's own server chat:

`New best: <nickname> <m:ss.mmm> in <car label> (P<position>)`

The position is the entry's rank among all cars on that track/layout after the commit, with equal times sharing a position. Before sending, the announcer removes control characters from the nickname and shortens it to 32 characters. The rest of the line comes from the metadata and the formatter. A failed or unavailable send is dropped after one attempt, never retried and never blocks the writer or the output reader. Log one warning per server process on the first failure.

State: `LEADERBOARD_ANNOUNCE` (`true` by default; `false`, `0`, `no` and `off` disable it) sets the state when the dashboard starts. `POST /api/admin/announce` changes it in memory until the next restart. The writer publishes the new state in the snapshot, so every open admin view follows. The authenticated web dashboard and leaderboard admin view share this one writer-owned setting and snapshot. The dashboard control and its write route require a configured dashboard password. Keep the leaderboard admin credential on its own port. Both switches depend on successful chat delivery in task 6.1.

Channel: the dashboard has no way to write to the game chat yet. `server_control.py` starts the server with `stdin=subprocess.DEVNULL`, and no repository code sends chat. Strings in `AssettoCorsaEVOServer.exe` `0.9.0+release.48` show server-originated chat (`ChatServerMessage`, `UIServerMessage`, `MultiplayerChatMessage.sender_name`, `SendChat`, `ANNOUNCE`). They also show the in-game admin commands `admin`, `kick`, `mute`, `skip`, `next` and `add_time`, without a broadcast or say command. The supported transport must work on the stock dedicated server. See the staging results below. Task 6.1 must establish a supported channel on staging before any other announcement work, in this order:

1. The server's standard input: start it with a pipe instead of `/dev/null`, then test candidate console lines.
2. Routes on `HttpPort` other than `/entrylist`.
3. Any documented Kunos or ACE Server Manager mechanism.

Do not implement the game network protocol, inject into the process or patch the binary. If none of these delivers a server message to a connected client, stop after 6.1, record the evidence here and leave announcements out of this change.

#### Chat transport investigation on Fleet 5134

On stock EVO `0.9.0+release.48` with a connected driver, the staging launcher explicitly passed a pipe to the Proton command. It wrote 108 bytes consisting of `help`, three fixed chat candidates and a plain line. All 108 bytes were still unread five seconds after the final line, and the driver saw no message in game. The captured executable help lists no server-chat sender.

The game's HTTP root returned client count and version information. The root advertised no send operation, and GET `/entrylist` returned 404 on this instance. The [publisher's setup guide](https://support.505games.com/hc/en/assetto-corsa-evo/articles/assetto-corsa-evo-dedicated-server-setup-23) documents the HTTP port without a chat operation. [ACE Manager's own documentation](https://lateapexgames.com/docs/race-control-admin-connection.html) describes an additional game connection with a Steam ID, allowed car and admin password. Stock EVO displays that sender as `LoadingPlayer`; displaying `Server` uses a modified executable. Neither approach meets this change's constraints.

No stock server-originated message reached the client in this test. Sender limits and message length remain unverified. Keep both proposed switches and the announcement worker out of production until a supported transport passes the client test. The mockup previews the proposed controls only.

## Risks / Trade-offs

- **The game's diagnostic format changes** → Only complete, attributed messages are used; anything else is ignored, never misread. The warning line makes the failure visible. The regression fixture pins the known format.
- **A verdict is missed** (parse failure, crash mid-session) → That best is not recorded. Accepted in exchange for not importing result files.
- **Output pipe latency** → Task 4.1 measures from the game's native timestamp on the finish-line `New lap carId` message to the first painted frame showing that driver's improved row. Correlate the same driver, car and lap time on both ends. Check the clock offset between the game server and browser before and after the run. Include that uncertainty when evaluating the two-second bound. Python receipt and HTTP response times can explain delay but cannot establish a pass.
- **Session change detection** → Recording stops at `loading season …` or a new `<mode>Remote … created` line. It resumes when a `Season Definition` identifies an active Practice and its layout. The Practice-to-Qualifying staging run above verified the transition with a connected driver.
- **Chat noise** → Every first best of a driver, car and layout is announced, so a full grid announces often early in a session. The admin can switch announcements off; there is no throttling.
- **Several cars at once** → Not measured live. Covered by the multi-car fixture and the two-driver acceptance run in task 4.1.
- **Public traffic** → Bounded by the connection limit, socket timeout and memory-only responses. Large audiences belong behind a reverse proxy.
- **Results from different ballast, restrictor or game versions share one table** → Accepted. The admin can reset a leaderboard.
