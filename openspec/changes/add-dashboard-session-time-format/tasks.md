## 1. Dashboard

- [x] 1.1 Add the shared format selector, exact session inputs and formatted preview. Verify conversion boundaries and invalid inputs with frontend tests.

## 2. Acceptance

- [x] 2.1 Exercise Practice and Race Weekend in the local dashboard, including saving, profiles, laps, pitstop rules and mobile layout. Run the project tests and strict OpenSpec validation.
- [x] 2.2 Verify the deployed dashboard on Fleet staging 5134 with Firefox, Save & Apply, the generated launcher file, the game's startup arguments and the dedicated server log.

Staging acceptance on 2026-12-09 used build `9c90031` and a temporary copy of the launcher configuration on the same instance. All 15 race-weekend intervals matched the saved file and the decoded season payload. The game reported session durations of 307, 181, 61 and 1501 seconds, player waits of 21 and 91 seconds, and a 601-second pit window. A separate restart confirmed a seven-lap race. After removing the test setup, the full effective configuration matched the baseline and the game reported the original 300-second Practice.
