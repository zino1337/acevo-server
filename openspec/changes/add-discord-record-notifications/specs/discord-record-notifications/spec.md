# Discord record notifications

## Purpose

Let a server community follow new overall Practice records for each track and layout in its Discord channel.

## ADDED Requirements

### Requirement: Announce a new Practice record

When enabled, the server SHALL attempt one Discord message after it commits a valid Practice lap that sets the overall best on the same track and layout across all drivers and cars. Both admin views SHALL provide the same persistent “Announce first record” switch, enabled by default. After the first entry, only strictly faster times qualify. The message SHALL include the driver, car, track, layout and lap time. Driver names SHALL NOT trigger Discord mentions.

#### Scenario: An existing record falls

- **WHEN** a driver beats the previous Suzuka East record of 1:02.454 with 0:58.809
- **THEN** the leaderboard shows the new time and Discord receives one message for Suzuka East with the new time, driver and car

The message uses two lines, for example:

```text
New track record by Alex!
0:58.809 at Suzuka East in the KTM X-Bow GT2.
```

#### Scenario: First valid lap after a reset

- **WHEN** a driver sets the first valid time on an empty leaderboard, including after a reset
- **THEN** the lap appears and the server sends exactly one message if “Announce first record” is on, or none if it is off

#### Scenario: A tie or personal improvement

- **WHEN** a driver matches the record or improves a personal best behind first place
- **THEN** the leaderboard stores the result under its usual rules and sends no message

#### Scenario: An unrelated change

- **WHEN** the server reads a duplicate, an invalid lap or a Qualifying lap, restarts, or an admin deletes or resets standings
- **THEN** the change produces no notification

#### Scenario: Discord is unavailable

- **WHEN** Discord responds slowly or rejects a message
- **THEN** leaderboard updates continue, the result stays saved and a failed delivery is logged without its webhook URL

#### Scenario: Consistent readable car names

- **WHEN** a record carries a runtime model identifier such as `ks_ktm_x_bow_gt2`
- **THEN** the Discord message, leaderboard table and filter show the same readable model name, such as “KTM X-Bow GT2”, including existing rows after restart. Installed mod names come from their package. If a package and saved name are unavailable, the identifier is rendered as words.

### Requirement: Configure one Discord destination per server

The dashboard SHALL accept a Discord webhook URL and allow the operator to enable or pause record announcements immediately. It SHALL retain settings across restarts. The optional `LEADERBOARD_DISCORD_WEBHOOK_URL` supplies the destination when there is no dashboard override. A configured destination SHALL be represented by its status, without returning the secret. An installation with no destination SHALL send nothing.

#### Scenario: An operator connects a channel

- **WHEN** an operator saves a valid Discord webhook under Configuration
- **THEN** the dashboard shows that the channel is configured, announcements are enabled on first setup, and the game continues its session

#### Scenario: An invalid replacement

- **WHEN** the operator tries to save an invalid URL
- **THEN** the dashboard explains the error and keeps the previous setting

### Requirement: Control announcements from the leaderboard

A signed-in leaderboard admin SHALL be able to set or replace the destination and pause or resume announcements, with the same effect as using the server dashboard. Spectators SHALL have no Discord controls or access to the settings endpoint. The control SHALL use the existing admin password and work in both themes.

#### Scenario: Replace the destination from the leaderboard

- **WHEN** a signed-in admin opens Discord settings and saves a different webhook
- **THEN** the next qualifying record uses the replacement, the old URL is never displayed, and the dashboard reads the same configuration

#### Scenario: Pause from either interface

- **WHEN** an admin pauses announcements in either interface and reopens the other
- **THEN** both show the paused state, subsequent records stay on the leaderboard, and resuming uses the saved destination

#### Scenario: Sign out

- **WHEN** a leaderboard admin signs out or reloads the page
- **THEN** the page hides the Discord controls and requires the admin password again to change them
