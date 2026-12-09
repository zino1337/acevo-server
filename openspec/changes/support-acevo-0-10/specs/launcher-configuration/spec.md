# Launcher configuration

## Purpose

Carry an operator's 0.10 choices from configuration and profiles to the actual dedicated-server process with predictable compatibility.

## ADDED Requirements

### Requirement: Use the same configuration through each supported entry point

The dashboard, supported ENV values and native launcher file SHALL resolve equivalent inputs into equivalent game settings and arguments. Effective configuration, validation, previews, Save, Save & Apply, named profile save/load and restart SHALL agree on the active mode, track, cars, clock, traffic, assists and start settings. Existing ENV and Dashboard priority choices SHALL apply to new settings, keeping Steam credentials, update controls and other operational settings ENV-managed.

#### Scenario: An operator edits an imported Windows profile

- **WHEN** an Eifel profile with a named spawn, traffic settings and assist constraints is opened, one setting edited, saved as a named profile, reloaded and applied
- **THEN** the untouched 0.10 settings survive the full round-trip, including native fields with no visible control
- **AND** the effective preview, saved configuration and decoded start arguments agree with the selected source. Starting the saved profile launches Free Roam

#### Scenario: Configuration source conflicts

- **WHEN** file and ENV disagree on an active 0.10 setting
- **THEN** the current configuration-priority rules select the effective value and the dashboard identifies the relevant conflicting ENV key
- **AND** inactive settings from a different event are excluded from conflict reporting and from the active game configuration

#### Scenario: Older configuration and invalid inputs

- **WHEN** an older native file or saved dashboard profile omits the new fields
- **THEN** it loads with the existing server identity and track selection plus the documented defaults for missing fields
- **WHEN** an unsupported traffic value, spawn or start setting is supplied
- **THEN** the existing validation/warning flow names the affected field and its mode-appropriate fallback. A recognized Free Roam event stays Free Roam

#### Scenario: Session editing and previews

- **WHEN** the operator switches between Practice, Race Weekend and Free Roam on desktop or mobile
- **THEN** the editor, metadata, effective source and preview reflect the chosen mode and its eligible tracks
- **AND** switching the existing seconds/minutes display affects interval units only. The Free Roam clock, multiplier, race lap count and saved seconds retain their meaning

### Requirement: Match the approved Event Settings layout

Within the existing Configuration view, Event Settings SHALL have the three Windows-launcher tabs **General**, **Assists** and **Cars**, in that order. Server Info and Advanced settings, mode-specific session cards, Preview & Validation, main navigation, source priority, game controls, session-time format and theme controls SHALL remain accessible. The operator-approved HTML mockup SHALL be the visual reference for Apply.

#### Scenario: Review and switch tabs

- **WHEN** the operator opens Configuration and switches between the three Event Settings tabs with a mouse or keyboard
- **THEN** General exposes mode, grip, weather behavior, weather and track. Assists groups the nine visible choices with stability, bypass and damage. Cars contains the existing search, categories, PI filter, bulk and individual selection, ballast and restrictor
- **AND** switching tabs keeps unsaved values, the active session panel and the current mode. Tab navigation alone does not mark the form dirty

#### Scenario: Desktop and narrow screens

- **WHEN** an operator views the approved layout on desktop
- **THEN** Server Info is left, Event Settings is central and sessions are to the right, with dashboard-only settings and preview accessible in their corresponding areas
- **WHEN** the same settings are opened on a narrow screen or in dark mode
- **THEN** tabs, controls and session settings remain readable and keyboard accessible, with any wide car table scrolling inside its panel

### Requirement: Deliver local mode and extra parameters to the executable

The dedicated server SHALL accept the launcher's local-server setting and extra parameters through normal configuration flows. It SHALL preserve the generated server and season arguments and existing gameplay logging. Additional arguments SHALL be passed as literal executable arguments with their supported quoting and grouping, without executing shell syntax.

#### Scenario: Local and advertised server

- **WHEN** `Server.IsLocalServer` is enabled
- **THEN** the actual dedicated-server invocation includes `-no_lobby` as a separate argument, as in the Windows local-server sample
- **WHEN** it is disabled and no extra argument requests local mode
- **THEN** the executable receives the standard advertised-server invocation

#### Scenario: Additional arguments

- **WHEN** a saved configuration supplies the observed `-log_debug=gameplay` option or an additional option with a quoted value containing spaces
- **THEN** the configured options are delivered to the game with the intended argument boundaries and gameplay logging stays available for timing
- **AND** an empty extra field keeps the original startup behavior. Malformed quoting is reported through the existing configuration validation flow

### Requirement: Keep existing operational and timing behavior on the new build

Updating the game SHALL retain server settings, saved profiles, mod storage and historical Practice results. The dashboard SHALL report human drivers through the existing live view and restart confirmation. The public leaderboard and Discord SHALL continue to use their existing Practice-only eligibility and persisted identities across mode changes.

#### Scenario: Steam update on a persistent installation

- **WHEN** an operator installs an available Steam build through the existing update control
- **THEN** a previously running game resumes after successful installation, a stopped game stays stopped, and the dashboard compares the installed dedicated-server manifest with the public branch
- **AND** restarting just the game still uses the saved settings and the operator can reopen the existing profiles and records

#### Scenario: Free Roam follows a Practice session

- **WHEN** a driver leaves Practice, joins Eifel, changes cars, teleports or takes part in an Eifel activity
- **THEN** the previous Practice stops being current, traffic vehicles are excluded from connected-driver counts, and these activities create no Practice personal best or Discord track-record announcement
- **WHEN** a later Practice session reports a valid attributed improvement
- **THEN** the existing leaderboard and Discord eligibility rules apply, including the Practice phase of a Race Weekend

### Requirement: Accept the release candidate on Fleet Staging

The candidate SHALL undergo [live acceptance](../../tasks.md#6-fleet-staging-live-acceptance) on ACEVO STAGING in Fleet Production with one driver and one game client. Each result SHALL identify the revision, game build and observed behavior. For 1.3.0 the operator approved release after the Eifel driver count passed. Outstanding checks remain in the [acceptance record](../../evidence/acceptance.md#main-release-check).

#### Scenario: Exercise the deployed system

- **WHEN** the candidate is deployed on Fleet Staging with persistent server data
- **THEN** the operator exercises the real Steam update, dashboard configuration, catalog, profiles and process controls and verifies the effective settings on the running dedicated server
- **AND** the same driver joins Practice, Race Weekend and Eifel in turn. The operator verifies in-game behavior, human counts of zero before joining, one while connected and zero after leaving, Practice results and staging Discord delivery

#### Scenario: Check Eifel Sprint with one driver

- **WHEN** the sole connected driver opens the Eifel world map and checks the Sprint activity
- **THEN** if the game permits a solo start, the driver completes the Sprint and records the result
- **AND** if the game requires an opponent, the driver records the native eligibility or waiting state, leaves the activity or map, and verifies that Free Roam remains playable. That observed outcome satisfies the solo Sprint check
- **AND** neither outcome creates a Practice record or a staging Discord record announcement. A client error or unexplained missing activity fails the check

#### Scenario: Account for the outcome of every live check

- **WHEN** a live case runs, fails, or lacks a required client, Steam login or staging destination
- **THEN** the acceptance record identifies the case, expected and observed behavior, evidence and its passed, failed or blocked status
- **AND** failed or blocked cases stay open until rerun successfully on the release candidate. Fleet Staging acceptance is complete when every required live case has passed
