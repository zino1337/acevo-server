# Public leaderboard

## Purpose

Let spectators compare valid Practice lap times on a server across sessions and layout changes, using the drivers' in-game names, and see a new personal best while the driver is still on track.

## ADDED Requirements

### Requirement: Record valid Practice personal bests live

The leaderboard SHALL record a time only when the game's own personal best for an attributed driver and car improves during a Practice session. A visible page with a working local connection SHALL show the improvement within two seconds of the lap's finish line, without user action. Times from other session types SHALL NOT be recorded.

#### Scenario: An accepted lap finishes in an ongoing Practice

- **WHEN** the game sets a driver's personal best to 1:02.454 and the driver stays in the same Practice
- **THEN** the open page shows 1:02.454 for that driver and car within two seconds, measured from the game's timestamp on the finish-line lap message to the updated row appearing in the browser, while the driver is still connected

#### Scenario: A faster lap is invalid

- **WHEN** the same driver then crosses the line in 0:56.898 and the game leaves the personal best at 1:02.454
- **THEN** the displayed best stays at 1:02.454

#### Scenario: A message is incomplete, repeated or unattributed

- **WHEN** a leaderboard message is truncated, repeats an unchanged personal best, carries only sector progress, or names a car that is not attributed to a connected driver and model
- **THEN** the stored bests stay unchanged and no duplicate entry appears

#### Scenario: A slower personal best in a later session

- **WHEN** a driver's personal best in a new Practice is slower than the time already stored for that driver, car and layout
- **THEN** the stored time stays

#### Scenario: A Qualifying or Race session

- **WHEN** the game reports a personal best while the active session is not Practice
- **THEN** nothing is recorded

#### Scenario: Practice ends and Qualifying begins

- **WHEN** a weekend moves from Practice to Qualifying on the same layout while drivers stay connected, and a driver improves their personal best in Qualifying
- **THEN** nothing is recorded and the page no longer marks a layout as current

### Requirement: Retain a best for each driver, car and layout

The leaderboard SHALL keep the fastest recorded time per track, layout, player id and car model across sessions, layout changes and container restarts. It SHALL display the nickname from that entry's most recent improvement.

#### Scenario: A driver changes cars or the server rotates layouts

- **WHEN** one driver sets bests in two cars on one layout and later on a different layout
- **THEN** "All cars" shows two entries on the first layout and the other layout has its own standings

#### Scenario: Two drivers share a nickname

- **WHEN** different players set bests under the same nickname in the same car
- **THEN** each player has a separate entry showing that nickname

#### Scenario: A driver changes nickname

- **WHEN** a driver improves their time under a new nickname
- **THEN** their single entry shows the new nickname and the new time

#### Scenario: The container restarts or the server is renamed

- **WHEN** the container restarts on its existing data volume, or the configured server name changes
- **THEN** the previous records remain and the page shows the name of the running server

### Requirement: Provide the compact English view from the mockup

The English page SHALL show the server name, live status, a driver name search with autocomplete, track/layout and car selectors, and one table with position, driver, car, best lap and gap to the leader for the selected layout and car. It SHALL mark mod cars and show the selected track/layout only in the selector. Player ids and session timestamps SHALL never appear. Moderation controls SHALL appear only after admin sign-in.

#### Scenario: Only filters and standings

- **WHEN** a spectator views any layout
- **THEN** Driver appears first, followed by Track and Car in the same visual and keyboard order. No entry or car count appears, and nothing appears below the table

#### Scenario: First visit

- **WHEN** a spectator opens the page without a saved selection
- **THEN** the layout of the running Practice is selected, marked as current, with all cars

#### Scenario: Filter by car

- **WHEN** a spectator selects a car
- **THEN** the page ranks matching entries by ascending time, gives equal times the same position, and calculates gaps against the fastest matching entry to the millisecond

#### Scenario: Find a driver by name

- **WHEN** a spectator types part of a nickname or picks a suggested name
- **THEN** the page shows matching entries from the selected layout and car regardless of letter case. Each matching row keeps its original position and gap. Suggestions list each distinct nickname once, even when several entries share it.

#### Scenario: No driver matches

- **WHEN** the selected standings contain times but no nickname matches the search
- **THEN** the page shows "No matching drivers." and clearing the search restores the standings

#### Scenario: Selection survives refresh and reload

- **WHEN** the standings refresh or the spectator reloads the page
- **THEN** the selected layout, car and driver search text are preserved, including in a shared link

#### Scenario: A new best arrives while watching

- **WHEN** a displayed entry improves or a new entry appears
- **THEN** the row moves to its new position and is briefly highlighted as a new best

#### Scenario: A layout has no results

- **WHEN** the selected layout has no recorded bests
- **THEN** the table area shows only "Leaderboard is empty." and other leaderboards remain selectable

#### Scenario: The connection is lost

- **WHEN** the page receives no successful refresh for three seconds
- **THEN** it marks the standings as reconnecting, keeps the last known standings, and returns to live when a refresh succeeds

### Requirement: Show readable car names

The page SHALL name each car by its display name from the server's car metadata, without the variant suffix after `" - "`, because the game reports the car model, not the variant. Mod cars SHALL follow the same rule. The selector and the table SHALL use the same name.

#### Scenario: An official car

- **WHEN** a driver records a best in the car whose metadata name is "KTM X-Bow GT2 - GT2"
- **THEN** the row and the car selector show "KTM X-Bow GT2"

#### Scenario: Records stored by an earlier version

- **WHEN** the database already holds a row stored as "KTM X-Bow GT2 - GT2"
- **THEN** the page shows "KTM X-Bow GT2" for that row after the update, with the same row id and time

#### Scenario: A car no longer in the metadata

- **WHEN** a stored row belongs to a mod car that has since been removed from the server
- **THEN** the page shows the stored name without its variant suffix, or the model id if no name was stored

### Requirement: Use the dashboard appearance and local assets

The page SHALL use the dashboard typography and colors from the approved mockup (`docs/leaderboard-mockup.html`), keep the same layout in both themes and load every asset from its own origin.

#### Scenario: No third-party requests

- **WHEN** the page loads in a browser
- **THEN** every request, including fonts, goes to the origin that served the page

### Requirement: Offer independent spectator access

Operators SHALL be able to publish the leaderboard by mapping its own TCP port, `LEADERBOARD_PORT`. The default deployment SHALL leave it unpublished. The port SHALL expose only the page, its assets, the public ranking data and the leaderboard moderation endpoints. Access SHALL be protected by `LEADERBOARD_USER` and `LEADERBOARD_PASSWORD` when a password is set, independent of the admin credentials and of the game's `SERVER_SPECTATOR_PASSWORD`.

#### Scenario: Public viewing

- **WHEN** an operator publishes the leaderboard port with an empty leaderboard password
- **THEN** a visitor can read the standings without signing in and cannot reach dashboard routes, logs or other files through that port

#### Scenario: Password-protected viewing

- **WHEN** a leaderboard password is set
- **THEN** both the page and its data require the leaderboard credentials, which do not grant moderation or dashboard access

#### Scenario: Ranking data

- **WHEN** a visitor reads the ranking data
- **THEN** it contains only row ids, nicknames, car names, mod flags, lap times, layout names, the current layout, the server name and whether moderation is enabled

### Requirement: Isolate the public listener from the game server

Traffic on the leaderboard port SHALL NOT be able to stop, block or slow the admin dashboard or the game server. The listener SHALL limit concurrent connections, time out idle connections, answer from memory, and contain its own failures.

#### Scenario: Slow or idle clients

- **WHEN** more clients than the connection limit open connections and send nothing
- **THEN** excess connections are closed, idle ones time out, and the admin dashboard and game server keep running normally

#### Scenario: Many spectators

- **WHEN** many open pages poll every second with the current ETag
- **THEN** the listener answers `304` from memory while the snapshot is unchanged

#### Scenario: The active layout changes before the first lap

- **WHEN** Practice rotates to another layout with no recorded laps and a page polls with the previous ETag
- **THEN** the listener returns `200` with a new ETag and the new current layout before a driver sets a time. An explicit spectator filter stays selected.

#### Scenario: Listener failure

- **WHEN** a request handler fails or the leaderboard port cannot be bound
- **THEN** the error is logged and the dashboard and game server keep running

### Requirement: Keep the game output reader responsive

The dashboard SHALL continue consuming game output while a leaderboard write or snapshot rebuild is pending. Spectators SHALL be able to read the last published standings during that time.

#### Scenario: A database write is delayed

- **WHEN** another connection temporarily holds the SQLite write lock, a driver improves a best and the game emits further ordinary log lines
- **THEN** the dashboard processes those lines and serves the previous standings while the lock is held. After release it stores and publishes the improvement once.

### Requirement: Keep server logs at today's size

The diagnostic output enabled for the leaderboard SHALL NOT be written to `server.log` or the container output. If Practice laps complete but no leaderboard message can be read, the dashboard SHALL log one warning per server process.

#### Scenario: A long Practice

- **WHEN** a Practice with several cars runs for an hour
- **THEN** `server.log` and the container output contain no leaderboard messages

#### Scenario: The game changes its log format

- **WHEN** three Practice laps complete in one server process without a readable leaderboard message
- **THEN** one warning appears in the log and no time is recorded from unreadable output

### Requirement: Let an admin moderate on the leaderboard page

Moderation SHALL be enabled only when `LEADERBOARD_ADMIN_PASSWORD` is set. An admin SHALL unlock it on the same page through an unobtrusive control and that password. The server SHALL check the password on every write. Both moderation actions SHALL take effect with one click and no confirmation dialog. Remove deletes one entry. Reset clears the selected leaderboard for all cars.

#### Scenario: Moderation is not configured

- **WHEN** `LEADERBOARD_ADMIN_PASSWORD` is empty
- **THEN** the page shows no admin control and every admin endpoint returns `403` without changing records

#### Scenario: The admin signs in

- **WHEN** the admin opens the control and enters the correct password
- **THEN** each row shows a remove button and the page offers "Reset leaderboard", while other visitors keep the plain view

#### Scenario: Show the password while typing

- **WHEN** the admin clicks the eye button in the sign-in dialog, or activates it with the keyboard
- **THEN** the typed password becomes readable and the button offers to hide it again. The dialog always opens with the password hidden, and closing it hides and clears the field.

#### Scenario: A wrong password

- **WHEN** a wrong password is entered
- **THEN** the page shows an error and stays in the spectator view

#### Scenario: Both passwords are configured

- **WHEN** the viewer and admin passwords are set and a visitor uses plain HTTP
- **THEN** each admin endpoint requires both credentials. Closing the dialog clears its input, and signing out or reloading clears admin access.

#### Scenario: A stale tab removes an already deleted entry

- **WHEN** the original row has been deleted and another driver has since set a best
- **THEN** removing the old ID succeeds without changing the new entry

#### Scenario: Remove an entry

- **WHEN** the signed-in admin clicks remove on a driver's 1:02.454 and the game repeats 1:02.454 in a later sector update in the same Practice
- **THEN** the row disappears without a confirmation dialog and stays absent. A subsequent genuine personal best of 1:02.100 for that driver and car creates a new entry.

#### Scenario: Reset a leaderboard

- **WHEN** the admin clicks "Reset leaderboard" on Suzuka · GP with a car filter active and the game repeats the current drivers' pre-reset personal bests
- **THEN** Suzuka · GP stays empty for all cars until a driver sets a fresh session personal best after the reset. Other tracks and layouts keep their records.

#### Scenario: A write without the admin password

- **WHEN** a moderation request lacks the correct admin password, or any other path receives a write request
- **THEN** it is rejected and no record changes
