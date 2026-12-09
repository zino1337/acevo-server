# AC EVO 0.10 acceptance record

## Local comparison on 2026-12-09

The official Windows reference uses Steam dedicated-server app 4564210, build 27201407. The 72 original commands and the two supplemental circuit ignition captures are described in [the evidence index](impact.md). The automated regressions compare the server and season documents for the stored profiles, the changing assist block for each intermediate assist command and the reference fields for the combined Eifel configuration. The single-precision slider comparison allows a difference of 0.0000001. Numeric catalog PIs are checked at their published precision.

Chromium exercised the real dashboard and its HTTP service on a temporary profile at desktop width and 390 CSS pixels in light and dark mode. Checks included keyboard tabs, all three mode menus, nine assists, runtime-model search, per-variant selection and ballast, named profile save/load, Save & Apply, and a legacy Damp → Rain edit in both circuit modes. The [dashboard image](../../../../docs/dashboard-light-dark.png) shows this candidate.

Five network-isolated containers exercised the normal `run_server.sh` startup with an executable recording the arguments supplied to Proton. Normal, local, empty, quoted and malformed inputs preserved gameplay logging and both decodable native documents. Quoted spaces, an empty argument, a Unicode name, dollar signs and a wildcard retained their literal argument boundaries.

## Fleet Staging

On 2026-12-09 the operator designated the existing STAGING server 5134 in Fleet Production, ACEVO app 680, configuration 525, deployment 1806, binary 1131 in Gravelines. The previous image tag resolved to `sha256:4e65a0d1b7b247af6257759ac4fed340f16fa7d8274c177a2c4d14f95aa83ceb`. At baseline the authenticated dashboard reported a running game in Practice at Suzuka East, ENV priority, one named profile, zero installed mods and zero drivers. Fleet completed mount backup `before-acevo-0-10-20261209` at 13:18:26 UTC.

The [staging CI run](https://github.com/zino1337/acevo-server/actions/runs/48310819969) published revision `a9025337944ec76e370734319ce07fa470a781eb` as `zino1337/acevo-server:staging`, image index `sha256:572bc7e3b4e476db96e914431d3b3814f17b0da03c04b73a61c6cbe383e07523`. Its Linux/amd64 manifest is `sha256:a8858d55ad8118bf4dea21dd5cbb1fd984de77b9dec93db33d03a43f1621e73e`. Fleet refreshed binary 1131. The dashboard served the candidate's three mode menus and the game log confirmed the Proton launch. The operator copy of `volumes/data/launcher-references/acceptance-5134-0.10/deployment.json` records the published endpoints, game ports, prior settings and verified catalog counts. The same directory contains deployed dashboard screenshots.

| Case | Expected observation                                                                                        | Actual observation                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | Status  |
| ---- | ----------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- |
| 6.1  | Restore point, candidate image, manifest, endpoints, running Proton server                                  | Backup complete. Dashboard and Proton launch verified on 5134. Game TCP/UDP 30023, HTTP 33319                                                                                                                                                                                                                                                                                                                                                                                                                                                            | Passed  |
| 6.2  | Authenticated update from an older install, preserving both running/stopped states and persisted data       | In the stopped-game case the dashboard actually invoked Steam at build 24944328. Steam Guard rejected the initial login and the game stayed stopped. After the operator supplied authorization, the container-start updater installed 27201407. The dashboard reports installed = public = 27201407 and the game is running. The Eifel process identified itself as `0.10.0+release.105` and reported successful lobby backend heartbeats. Successful manual updates in both original states remain open                                                 | Partial |
| 6.3  | Operator can edit, preview, switch priority, save/apply and control the deployed server                     | Chromium checked desktop/mobile, both themes, keyboard tabs, mode menus, race duration units and navigation. A temporary named profile round-tripped hidden ideal line and quoted parameters. Invalid spawn and both legacy Damp circuit profiles were verified. The deployed dashboard applied the combined Eifel profile and activated Dashboard priority. One-driver restart warning and cancellation passed at 14:52 UTC. At 15:01 UTC the operator confirmed a restart with one driver connected and the new game process started with zero drivers | Partial |
| 6.4  | Client accepts included variants and rejects exclusions, catalogs match installed build                     | On 24944328, the deployed candidate read 100 older PIs. After Steam installed 27201407, all 110 mechanical IDs, raw PIs and displayed scores matched. Menus exposed 36/35/1 tracks. All ten new variants round-tripped individually in deployed named profiles with ballast 7 and restrictor 2.5. The real TC1000 mod passed the installation and server-selection checks below. Client selection and exclusions remain open                                                                                                                             | Partial |
| 6.5  | One driver joins Eifel, exercises traffic, parks, Time Attack, solo Sprint eligibility and lobby visibility | Thirteen native Eifel boots confirmed all park indices, the seven weather values and eight traffic behavior/quantity combinations. Running Eifel configuration selects Adenau (2), 18:02 ×48, Realistic, Low, collisions off. Native log at 13:50:49 UTC confirmed spawn 2, the clock, multiplier, traffic mode, quantity and collision flag. The driver found STAGING in the client’s Free Roam tab and confirmed spawning in Adenau in a KTM GT2                                                                                                       | Partial |
| 6.6  | One driver completes Practice and six race starts with the expected finish and pit-stop rules               | All six start/duration combinations started under Proton on Brands Hatch Indy. The native process listened on UDP and reported the selected standing, short rolling or full rolling start in every case. Driver observations remain open                                                                                                                                                                                                                                                                                                                 | Partial |
| 6.7  | A valid improvement reaches the leaderboard and staging Discord, ineligible activity is excluded            | Public leaderboard returned existing standings. Staging reports Discord configured and enabled, including first records. No delivery recorded yet                                                                                                                                                                                                                                                                                                                                                                                                        | Partial |
| 6.8  | Each case links its time, revision, build, evidence and result. Prior state restored                        | Awaiting driving and remaining live checks                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               | Open    |

During Eifel startup, the native process logged `WeatherService detected recalc_interval_seconds 0` and selected a ten-second fallback. It also logged a missing `WeatherNoiseData` handler. The server continued to send successful backend heartbeats. The effect on in-game weather remains a client observation for case 6.5.

From 13:46:29 to 13:50:02 UTC the operator uploaded the 505,413,632-byte TC1000 package through the deployed dashboard. The inventory reported it ready and the dashboard exposed its mod car. The saved Eifel configuration selected `preset_modded_car_mech_1` with ballast 7 and restrictor 2.5. The running game logged the preset. The operator removed the test package and restored public Eifel with the previous car selection. No driver was connected during this case.

Between 13:51:33 and 13:52:58 UTC, the six Race Weekend boots also reported manual ignition On for the launcher setting Automatic Ignition Off. The three timed cases reported 1,200,000 or 1,201,000 ms as configured. The checks ended before driving or a pit stop.

Between 13:54:14 and 13:57:57 UTC, the operator booted each Eifel park on 5134. Every run reached UDP listen. The native logs agreed with the requested park index, weather, traffic behavior, quantity and collision flag for all 13 cases. The operator export `volumes/data/launcher-references/acceptance-5134-0.10/runtime-cases.json` contains each timestamp, requested configuration and observed fields. STAGING returned to public Eifel at Adenau for the driver.

At 14:03:38 UTC, a native car-list comparison on 5134 returned the requested restrictors 0, 0.1 and 0.2, and returned 0.2 for inputs 0.21, 1 and 17.5. At 14:03:57 UTC, the public Eifel configuration logged 109 allowed presets. Ferrari Purosangue Standard had ballast 5 and restrictor 0.1, and its Design variant was absent from the native list. The corresponding official Practice commands are in the [evidence index](impact.md).

At 14:16 UTC the operator opened the hosted dashboard in a visible desktop browser. General, Assists, Cars, Live, Logs, Mods and Profiles opened successfully. A temporary Eifel profile was saved, loaded and deleted with the UI controls. Canceling the restart dialog kept the server running. At 14:20 UTC, with zero drivers, the dashboard Stop and Start buttons produced the expected states. Confirming Restart launched a new native Eifel process that listened on UDP. A comparison of the saved forms before and after the sequence found no differences. The operator export includes `visible-live-dashboard.png`, `visible-live-checks.json` and `server-controls-ui.json`. The connected-driver check below used the same dashboard.

The driver used a laptop while the desktop installation of game-client app 3058630 updated from build 25170311 toward public build 27201243. The laptop client listed other NOLIMIT servers in the circuit browser. The driver found STAGING in the separate Free Roam tab, joined and confirmed starting in Adenau in a KTM GT2. The native process accepted the connection at 14:48:16 UTC, assigned the driver's car at 14:48:43 and reported one traffic viewer joining at 14:50:00. The laptop build number was not independently read.

At 14:52:25 UTC, with the driver still in Eifel, the hosted dashboard displayed “1 driver will be disconnected. Restart the server?” Cancel kept the game running with the same driver row. The `/api/server/live` response returned `players: 0` alongside that row, which contained the car number but lacked the driver name and model. The visible counter and confirmation both use the higher of `players` and the row count. The native 0.10 Eifel log reported a human car assignment without the older `connecting gamecar` line. The operator export includes `connected-restart-cancel.json`. A local replay of those native lines against the corrected parser went from zero drivers to one named driver at the car assignment. The native assignment carried a number and no model. At 14:55 UTC the public leaderboard had no active Practice layout and its existing standings still matched the baseline.

At 15:01:20 UTC the operator confirmed the one-driver Restart dialog in the deployed dashboard. The native process ID changed, the game returned to Running and the live endpoint returned zero players and zero driver rows. The operator export includes `connected-restart-confirmed.json`. This was a process restart. A normal client departure on the corrected build is a separate check.

### Eifel driver count on the corrected staging build

[Staging CI](https://github.com/zino1337/acevo-server/actions/runs/48330366193) published revision `0aa152b3f89cdd2953d2743fa9544352558109b1`. The Docker index was `sha256:f72b1db3fb1c76897eafd3a5e6dc5242c324db60796e8ea6a2b1831817ee29ce` and the Linux/amd64 manifest was `sha256:ed7726a671ef3752d3b4fdf2ce81d355badb6dc4d8e0b6b63635821f81bce5d8`. Fleet refreshed binary 1131, exclusively used by configuration 525 and server 5134. At 15:04:28 UTC the new Eifel process listened on UDP. At 15:04:56 UTC the hosted dashboard reported dedicated build 27201407, public Eifel at Adenau and zero players and driver rows.

At 15:05 UTC two browser sessions exercised the updated dashboard. Checks passed for all three event modes and their tabs, keyboard navigation, desktop and 390-pixel layouts, both themes, time units, race start selection and the existing Live, Logs, Mods and Profiles views. The browser reported no severe JavaScript errors. An operator saved, loaded and deleted a temporary named Eifel profile and canceled a restart. The operator export contains `driver-fix-dashboard-checks.json`, `driver-fix-dashboard.png` and six viewport captures in `driver-fix-browser/`.

At 15:06:28 UTC a driver received a car. The corrected endpoint returned one player and one named driver row. At 15:06:45 UTC the restart dialog warned about one connected driver, and cancel left that driver connected. At 15:07:38 UTC the game logged the car-specific `[RemoteGameMode][<car-id>] disconnectCar` event and zero remaining connections. The deployed endpoint kept one stale row. Revision `0aa152b` therefore failed the departure check. Replaying the same native session locally with the departure fix produced counts and row counts of 0, 1 and 0. The operator export includes `driver-fix-connected-restart-cancel.json` and `native-driver-join-leave-replay.json`.

At 15:07 UTC the saved Eifel form, its priority, named profile inventory, mod count and existing public standings matched the pre-deployment snapshots. The leaderboard showed no active Practice layout.

[Staging CI attempt 3](https://github.com/zino1337/acevo-server/actions/runs/48332797726) published the departure fix from revision `2ea6d9e66d257e0b59c1c837460b47a0b29088ba`. The first two image builds encountered Ubuntu package indexes with mismatched lengths. The code checks passed. The published image index was `sha256:d7f159e7499c11ddfa7ef6792bb23bf42601f5a7957ad3067f295258cf88a79a` and Linux/amd64 manifest was `sha256:695222849c8f722e863a0c2fa5cc7d04b2d837f1d0415aabb3452b3184374b33`. Fleet refreshed binary 1131 and the new game process listened on UDP at 15:21:41 UTC. The dashboard confirmed build 27201407, Eifel at Adenau and zero players and rows before the laptop test. The browser checks passed on this revision for all three event modes and their tabs, keyboard navigation, the 390-pixel viewport, both themes, session time controls and existing navigation. The operator export includes `departure-fix-start.json` and `departure-fix-browser/`.

The same laptop driver joined the corrected build. At 15:33:16 UTC the dedicated process assigned the car. At 15:33:18 UTC the deployed endpoint reported exactly one player and one named driver row. The traffic viewer joined at 15:33:44 UTC. The dashboard displayed the one-driver Restart warning and Cancel preserved the connection. At 15:35:24 UTC the server logged `disconnectCar` and zero remaining connections. At 15:35:26 UTC the endpoint returned zero players and an empty driver list. The process ID stayed the same throughout. The Eifel connected-driver count passed **0 → 1 → 0** after a normal departure on `2ea6d9e`. See the operator exports `departure-fix-laptop-verified.json` and `departure-fix-connected-restart-cancel.json`.

### Native process observations on 2026-12-09

All 19 runs reached UDP listen without a connected driver.

| UTC      | Eifel park       | Index | Weather  | Traffic   | Quantity | Collisions |
| -------- | ---------------- | ----- | -------- | --------- | -------- | ---------- |
| 13:54:14 | Touristenfahrten | 0     | CLEAR    | Standard  | Off      | false      |
| 13:54:32 | Welcherath       | 1     | CLOUDS   | Standard  | Low      | true       |
| 13:54:50 | Adenau           | 2     | CLOUDS   | Standard  | Medium   | false      |
| 13:55:09 | Wirft            | 3     | OVERCAST | Standard  | High     | true       |
| 13:55:28 | Wimbach          | 4     | DRIZZLE  | Realistic | Off      | false      |
| 13:55:46 | Herschbroich     | 5     | RAIN     | Realistic | Low      | true       |
| 13:56:05 | Kottenborn       | 6     | RAIN     | Realistic | Medium   | false      |
| 13:56:24 | Barweiler        | 7     | CLEAR    | Realistic | High     | true       |
| 13:56:42 | Bundesstraße     | 8     | CLOUDS   | Standard  | Off      | false      |
| 13:57:00 | Quiddelbach      | 9     | CLOUDS   | Standard  | Low      | true       |
| 13:57:19 | Müllenbach       | 10    | OVERCAST | Standard  | Medium   | false      |
| 13:57:38 | Drees            | 11    | DRIZZLE  | Standard  | High     | true       |
| 13:57:57 | Honerath         | 12    | RAIN     | Realistic | Off      | false      |

| UTC      | Requested race | Requested stop | Logged start       | Logged manual ignition |
| -------- | -------------- | -------------- | ------------------ | ---------------------- |
| 13:51:33 | 1200 s         | On             | Standing_Grid      | ON                     |
| 13:51:50 | 1201 s         | On             | RollingStart_Short | ON                     |
| 13:52:07 | 1201 s         | Off            | RollingStart_Full  | ON                     |
| 13:52:24 | 2 laps         | Off            | Standing_Grid      | ON                     |
| 13:52:41 | 2 laps         | Off            | RollingStart_Short | ON                     |
| 13:52:58 | 2 laps         | Off            | RollingStart_Full  | ON                     |

### Main release check

On 2026-12-09, an isolated merge of staging `f369a2c` into main `78a238c` completed without conflicts. Dashboard, server scripts and catalogs matched the tested staging tree. The merged `VERSION` was 1.2.0, already published on main. The release workflow requires an increase when the Docker image changes. [Staging CI](https://github.com/zino1337/acevo-server/actions/runs/48322828270)

On 2026-12-09 the operator approved publishing wrapper 1.3.0 to main after the one-driver Eifel count passed on Fleet. The operator ended further driving tests for this release. Full Steam updates through the dashboard in both initial states, the client vehicle-exclusion check, the remaining Eifel activities, race finishes and pit stops, and the Practice record through Discord remain open. The merge check against main `78a238c` found no differences between the merged runtime files and the Fleet candidate `2ea6d9e`.

The [main release workflow](https://github.com/zino1337/acevo-server/actions/runs/48338900092) passed on `b12bd05` and published wrapper 1.3.0. Docker Hub served the Free Roam introduction and both `1.3.0` and `latest` resolved to image index `sha256:e3eddc864b68acc54e7a78464a280b106d5cc3df15787d81512a74b45ca99f43`. The previous `1.2.0` tag remained available at `sha256:f49f8b4f870b93513c6fa89402c895d3ec3626706a6202ed997b6f2d5360edd3`. The pre-update Fleet mount backup and configuration are recorded above.

The operator chose public Eifel Free Roam with 24 slots and the Adenau spawn for STAGING after the tests. At 15:44:00 UTC on 2026-12-09 the native server listened on UDP with Free Roam and park index 2 after the temporary Steam Guard code was cleared.

### Coverage by specification scenario

| Specification                                                     | Scenario                                          | Fleet case |
| ----------------------------------------------------------------- | ------------------------------------------------- | ---------- |
| [event-configuration](../specs/event-configuration/spec.md)       | An existing server upgrades                       | 6.2, 6.6   |
| [event-configuration](../specs/event-configuration/spec.md)       | Match the native Practice payload                 | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | Start or switch to Free Roam                      | 6.5        |
| [event-configuration](../specs/event-configuration/spec.md)       | Combine independently captured Free Roam settings | 6.5        |
| [event-configuration](../specs/event-configuration/spec.md)       | Preserve park names and distinguish capacities    | 6.4, 6.5   |
| [event-configuration](../specs/event-configuration/spec.md)       | Configure a new event                             | 6.3        |
| [event-configuration](../specs/event-configuration/spec.md)       | Preserve observed Eifel weather and grip settings | 6.5        |
| [event-configuration](../specs/event-configuration/spec.md)       | Edit a circuit profile with legacy Damp weather   | 6.3        |
| [event-configuration](../specs/event-configuration/spec.md)       | Each supported combination reaches the race       | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | Mandatory pit stop remains independent            | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | All three assist choices round-trip               | 6.3, 6.6   |
| [event-configuration](../specs/event-configuration/spec.md)       | Verify a non-default assist in each circuit mode  | 6.6        |
| [event-configuration](../specs/event-configuration/spec.md)       | Stability, damage and imported ideal line         | 6.3, 6.6   |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | An operator edits an imported Windows profile     | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Configuration source conflicts                    | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Older configuration and invalid inputs            | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Session editing and previews                      | 6.3, 6.6   |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Review and switch tabs                            | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Desktop and narrow screens                        | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Local and advertised server                       | 6.5        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Additional arguments                              | 6.3        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Steam update on a persistent installation         | 6.2        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Free Roam follows a Practice session              | 6.5, 6.7   |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Exercise the deployed system                      | 6.1–6.8    |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Check Eifel Sprint with one driver                | 6.5        |
| [launcher-configuration](../specs/launcher-configuration/spec.md) | Account for the outcome of every live check       | 6.8        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Clean installation and offline configuration      | 6.1, 6.4   |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Updated score reaches the operator                | 6.4        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Filter and select a variant near a PI boundary    | 6.4        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Two trims share a runtime model                   | 6.4        |
| [vehicle-catalog](../specs/vehicle-catalog/spec.md)               | Existing mod alongside new official cars          | 6.4        |
