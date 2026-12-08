## Purpose

Help admins decide whether to restart the game while drivers are connected.

## ADDED Requirements

### Requirement: Show the impact of a game restart

The admin dashboard SHALL check the current driver count once when opening the existing Restart, running-server Update or Save & Apply confirmation. Cancel and confirm SHALL retain their existing effects.

#### Scenario: Drivers are online

- **WHEN** the server is running with one or more connected drivers
- **THEN** the confirmation states how many drivers will be disconnected before the admin can proceed
- **AND** the existing action details remain visible

#### Scenario: Empty or stopped server

- **WHEN** the check reports zero connected drivers or a stopped game
- **THEN** the dialog shows only the action details
- **AND** an update of an already stopped game keeps its existing direct update flow

#### Scenario: Live count unavailable

- **WHEN** the lookup fails or times out
- **THEN** the existing dialog permits confirmation with a generic notice that connected drivers will be disconnected
