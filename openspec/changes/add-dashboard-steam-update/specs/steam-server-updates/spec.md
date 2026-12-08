## Purpose

Let an admin see whether Steam has a newer AC EVO dedicated server build and install it from the dashboard.

## ADDED Requirements

### Requirement: Check the game server build on opening the dashboard

Opening the admin dashboard SHALL compare the installed build of Steam app `4564210` with its public branch. The check SHALL leave the game running. The update control SHALL always read "Update", appear beside Restart and follow the dashboard's light and dark themes.

#### Scenario: An update is available

- **WHEN** Steam reports a higher public build ID than the installed build ID
- **THEN** the control becomes enabled without waiting for an admin to request a check

#### Scenario: The server is current

- **WHEN** the installed and public build IDs match
- **THEN** the control stays disabled

#### Scenario: A check is inconclusive

- **WHEN** either build ID is unavailable or the public ID is lower than the installed ID
- **THEN** the control stays disabled and the game keeps running. Opening the dashboard again retries a failed check

### Requirement: Install on an explicit admin action

The dashboard SHALL install an available Steam update only after the admin selects the action. It SHALL keep its existing access rules and stay available during installation.

#### Scenario: Update a running server

- **WHEN** the admin selects "Update" while the game is running
- **THEN** the dashboard explains that players will disconnect and offers Cancel or Update. Cancel keeps the game running. Confirming stops the game, updates its files once, verifies the installation and restarts the game.

#### Scenario: Update a stopped server

- **WHEN** the admin selects "Update" while the game is stopped
- **THEN** the dashboard installs the update and leaves the game stopped

#### Scenario: Progress or failure

- **WHEN** an installation is in progress
- **THEN** the Update button is disabled, every open dashboard shows "Updating…" in its server status and competing game starts, restarts or updates cannot run
- **WHEN** the update or restart fails
- **THEN** the dashboard reports the failed step and makes the error available in the server logs. An unsuccessful install leaves the game stopped.

#### Scenario: An update is submitted

- **WHEN** an admin confirms an update or starts one on a stopped game
- **THEN** the Update button immediately shows a busy indicator, retains its label and prevents another submission until the result is known

#### Scenario: Retry a failed install

- **WHEN** installation fails with a newer build still outstanding
- **THEN** the dashboard keeps a readable cause and next step visible and enables Update for a manual retry in the same tab. A retry rechecks the local build and never installs a build that is already current.

### Requirement: Enable save actions for configuration edits

The dashboard SHALL enable Save and Save & Apply only when the configuration differs from the last loaded or successfully saved form. Save & Apply SHALL remain disabled during a game update.

#### Scenario: Edit and revert

- **WHEN** an admin edits a setting and then restores its original value
- **THEN** both actions enable on the edit and disable on the revert. Viewing another tab, filtering or changing theme leaves the save state alone.

#### Scenario: Save an edited form

- **WHEN** a save succeeds
- **THEN** both actions disable unless there are later edits. A failed or cancelled save leaves edits available to save again.
