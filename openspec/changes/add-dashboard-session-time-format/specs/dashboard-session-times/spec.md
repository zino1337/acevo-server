## Purpose

Let admins edit a race weekend in their preferred time format while preserving second-level precision in the server configuration.

## ADDED Requirements

### Requirement: Choose one time format for the configuration view

The dashboard SHALL offer one “Session times” selector with `sec` and `min:sec`. It SHALL start in seconds on page load and apply the selection to every session interval and the durations preview.

#### Scenario: Switch formats in a race weekend

- **WHEN** an admin switches to `min:sec` during a race weekend
- **THEN** Practice, Qualify, Warmup and Race show their durations, box waits and next-session waits in minutes and seconds
- **AND** Race uses that format for its player waits and pitstop window, including when the window is disabled
- **AND** clock time, time multiplier and lap counts keep their original units

#### Scenario: Switch without editing

- **WHEN** the admin switches format on a freshly loaded configuration
- **THEN** Save and Save & Apply stay disabled and the duration values keep their exact values

### Requirement: Enter exact session intervals

In `min:sec` mode the dashboard SHALL accept whole minutes or minutes with a two-digit seconds component from 00 to 59. Saved configuration, profiles, ENV settings and pitstop rules SHALL continue using their existing units and limits.

#### Scenario: Enter or load a time

- **WHEN** an admin enters `5` or `5:01` in minutes mode
- **THEN** the respective second values are 300 and 301, including after saving and reloading
- **AND** a pre-existing 10-second wait displays as `0:10`

#### Scenario: Correct an invalid entry

- **WHEN** the admin enters an incomplete time or an invalid value such as `1:60`
- **THEN** the field identifies the error and the admin must correct it before saving the configuration

#### Scenario: Change the race to laps

- **WHEN** the admin selects a lap-based race while using minutes and seconds
- **THEN** both the race field and the preview show a lap count and the existing pitstop eligibility rules apply
