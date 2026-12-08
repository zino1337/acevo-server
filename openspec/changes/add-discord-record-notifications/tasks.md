# Tasks

## 1. Record delivery

- [x] 1.1 Add optional Discord settings and background delivery to the leaderboard writer. Test strict per-layout records, first laps, duplicates, disabled delivery, database commits and failed delivery.
- [x] 1.2 Resolve readable car names for the table, filter and Discord. Verify the bundled catalog, installed mod metadata and pre-existing records without a running game.

## 2. Admin configuration

- [x] 2.1 Add the shared settings to the server dashboard and leaderboard admin controls. Test authentication, secret handling, persistence and toggling from both views.
- [x] 2.2 Document the optional environment variable and the dashboard setup in the README and environment example. Verify the labels against the UI.

## 3. Acceptance

- [x] 3.1 Run the existing test suites and open both local interfaces. Exercise the configuration flow in a browser and inspect mobile, light and dark views.
- [x] 3.2 Use an isolated local leaderboard to replay Practice input through the real parser. Verify that exactly one new record message arrives in the operator's Discord channel and record the outcome without its webhook token.

- [x] 3.3 Deploy staging, verify the first-record switch, reset Suzuka East, and match a real driver’s Practice lap to the posted Discord message.

## Local verification

The full project check passed (203 Python tests and 20 JavaScript tests). Firefox verified both admin interfaces at 375 px and 1280 px in both themes. The game package confirmed all 100 bundled presets across 71 models. An isolated Practice replay produced one Discord message. The final two-line text and car name were verified by reading the same message back from Discord.

## Fleet staging verification

Build `2273ecf` passed 204 Python tests and 20 JavaScript tests, including both first-record settings after a reset. On Fleet 5134, the shared Discord settings were checked in both admin views. Suzuka East was reset and confirmed empty with first-record announcements enabled. A driver joined Practice from the AC EVO client. Their first valid lap appeared as 0:53.307 in the KTM X-Bow GT2. The delivered Discord message was read back and matched the live leaderboard's driver, track, car and time. The operator also confirmed receipt in the channel.
