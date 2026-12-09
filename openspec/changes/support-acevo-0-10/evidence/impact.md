# Release evidence and project impact

Reference date 2026-12-09. Project baseline `staging`, commit `b276ebe`. Windows reference app 4564210, public build 27201407. The attachment is retained in full with normalized whitespace. The capture archive contains 72 original commands, their 144 decoded documents, 45 saved profiles and four official JSON catalogs. Its index pairs each command with the available profile. Archive SHA-256 is `f83b48b9f255a1c664c88d65e92f0ac5dceda80a07911adac75c389b0954091d`.

[Supplied changelog](changelog-0.10.txt) · [Windows capture](ACEVO-0.10-27201407-Launcher.zip) · [Vehicle scores and model identities](vehicle-scores.csv)

The three Windows screenshots show the same Eifel configuration with each Event Settings tab open. Compare them with the [interactive dashboard mockup](../mockups/event-settings.html). [General](windows-general.png) · [Assists](windows-assists.png) · [Cars](windows-cars.png)

## Weather menus on circuits

In both Practice and Race Weekend on Brands Hatch GP with Static weather, the 0.10 Windows launcher listed Clear, Scattered Clouds, Broken Clouds, Overcast, Drizzle, Rain and Heavy Rain in that order. The Eifel archive also contains a command for each of those values. The existing wrapper accepts `GameModeSelectionWeatherType_DAMP` in older circuit configurations. [Practice weather menu](windows-weather-practice.png) · [Race Weekend weather menu](windows-weather-race-weekend.png)

## Free Roam command samples

The combined Eifel acceptance test draws each expected `game_config` field from a separate sample. The original 72-command archive contains zero commands with all five settings together. Each named sample below contains a decoded `samples/<name>/seasondefinition.json`. [Windows capture](ACEVO-0.10-27201407-Launcher.zip)

| Operator setting  | Archive sample          | Expected field and value                                       |
| ----------------- | ----------------------- | -------------------------------------------------------------- |
| Realistic traffic | `freeroam-realistic`    | `freeroam_traffic_mode = FreeRoamTrafficMode_Realistic`        |
| Low traffic       | `traffic-low`           | `freeroam_traffic_quantity = FreeRoamTrafficQuantity_Low`      |
| Collisions off    | `collisions-off`        | `freeroam_enable_traffic_collisions = false`                   |
| Adenau            | `spawn-02`              | `freeroam_spawn_park = 2`                                      |
| 18:02 at ×48      | `eifel-clock-confirmed` | `freeroam_time_of_day` has hour 18, minute 2 and multiplier 48 |

## Assist captures by mode

The comparison uses the full `asssist_preset` object from `freeroam-baseline` as the launcher default. Counts refer to commands, so repeated settings appear more than once.

| Mode         | Commands | Default assist block | Non-default assist block |
| ------------ | -------: | -------------------: | -----------------------: |
| Free Roam    |       62 |                   37 |                       25 |
| Practice     |        1 |                    1 |                        0 |
| Race Weekend |        9 |                    9 |                        0 |

The `assist-ignition-off` command demonstrates the inverted ignition mapping in Free Roam. The original archive establishes the Free Roam override and the circuit defaults. [Windows capture](ACEVO-0.10-27201407-Launcher.zip)

On 2026-12-09 the operator-approved Apply captured two additional commands in a separate instance of the running Windows launcher. Copies of the archived Practice and timed standing Race Weekend profiles had only `AutomaticIgnitionValue` set to `RacingSetting_OFF`. Both decoded documents for each command matched the generator, including `manual_ignition = RacingSetting_ON` and every other assist at its default. [Practice command](practice-ignition-off.command.txt) · [Race Weekend command](race-time-standing-ignition-off.command.txt)

Four further Practice profiles set both case variants of the saved restrictor field to the same value for every preset. The official launcher forwarded each raw value to all 110 selected presets. On Fleet, the native game logged 0, 0.1 and 0.2 as supplied and reduced 0.21, 1 and 17.5 to 0.2. The wrapper already preserves the launcher values. [0.1 command](practice-restrictor-0.1.command.txt) · [1 command](practice-restrictor-1.command.txt) · [10 command](practice-restrictor-10.command.txt) · [17.5 command](practice-restrictor-17.5.command.txt)

## Changelog coverage

| Supplied lines | Upstream changes                                                                                                                               | Project consequence                                                                                                                                                                                                                                  |
| -------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1–8            | Six vehicles and Eifel                                                                                                                         | Update presets, PI, categories, runtime model names and event catalogs. Expose eligible modes/tracks in ENV, dashboard, profiles and docs.                                                                                                           |
| 10–29          | Network projection, connection changes, ballast admin reply, Time Attack reset, Hotstint/internal leaderboard, ghost/livery/replay/wiper fixes | Delivered by the dedicated server or client. Verify a client join/leave, vehicle selection, ballast/restrictor forwarding, driver counts and Practice verdicts on staging. The wrapper has no ballast admin-command response parser.                 |
| 30–40          | Full/short rolling procedure, lap races and revised DRS                                                                                        | Configure eligible race starts. The game controls formation, green light, weather/zone/lap DRS rules and the client's automatic DRS aid. The nine visible server assist controls and imported ideal line are evidenced separately.                   |
| 42–55          | POIs, navigation, teleport, Time Attack, MP sprint, traffic, traffic AI and performance                                                        | Host the Eifel event and expose documented session settings. Time Attack and Sprint are in-world activities. Verify traffic is excluded from human counts and activity times do not enter Practice standings.                                        |
| 57–147         | Rendering, upscaling, VR, UI/display, cameras, audio loading, memory and performance                                                           | Client features or engine binaries. Exercise the existing headless Proton/Xvfb startup on the new build. Change resource guidance only from actual server observations.                                                                              |
| 148–235        | Tyres, terrain, collision damage, FFB, setups and per-car physics                                                                              | Consume empirical catalog scores. Preserve existing car restrictions, records and packages. Flag the upstream BMW M4 GT3 setup incompatibility in release notes for users who supply their own setups. The dashboard does not migrate tuning setups. |
| 236–250        | Environmental, mechanical, impact and audio FFB changes                                                                                        | Game/client audio. No dedicated launcher fields in the captures.                                                                                                                                                                                     |
| 251–260        | SDK editor and revised AI drivers/behavior                                                                                                     | Existing package reader/inventory still needs a 0.10 mod regression. Free Roam traffic settings use the launcher enums. The single-player AI sliders are outside the server UI.                                                                      |
| 262–281        | In-game menus, rolling-start HUD, lobby ping, jump-start/reset feedback, render options and electronics                                        | Exercise server discovery and the local-server exception from a client. Use the Windows launcher screenshots for dashboard layout. In-game HUD, MFD and render controls ship with the client.                                                        |

## Catalog comparison

The score CSV joins by mechanical preset ID. Exact previous scores come from the installed dedicated-server `cars.json` for build 24944328. The separate repository column comes from the bundled mapping at the project baseline. New values and three category properties come from build 27201407. Runtime names were read from the matching Windows `content.kspkg` mechanical-preset file table using the project's mapping convention. All 110 IDs were matched, covering 77 runtime models. All 100 previous runtime mappings still match. The existing display names and classification properties for the returning 100 are identical. All 100 raw PIs differ between the two official builds. At one decimal place 85 change and 15 retain their displayed score.

| New model                  | Official presets in the 0.10 launcher | Displayed PI in the same order |
| -------------------------- | ------------------------------------- | ------------------------------ |
| Ferrari Purosangue         | Standard, Design                      | 11.9, 11.9                     |
| Lamborghini Temerario      | Standard, Alleggerita                 | 15.1, 15.6                     |
| Mercedes-AMG A45 S 4MATIC+ | Aero Pack                             | 10.6                           |
| Mercedes-AMG G 63          | Standard                              | 9.1                            |
| Mercedes-AMG GT 63         | Standard, Aerodynamic                 | 11.4, 11.5                     |
| Morgan Super 3             | Standard, Special                     | 7.3, 7.3                       |

In the event catalogs the 36 existing Practice entries and 35 existing Race Weekend entries keep their names, layouts, lengths and track slot counts. All gain `spawns` and `is_rolling_start_allowed`. All 35 Race Weekend entries allow rolling starts. The new Eifel entry contains 13 parks, 24 track slots and length zero.

## Repository audit

| Surface                                                                                                   | Evidence and impact                                                                                                                                                                                                                                                                                                                                                                                                              |
| --------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `config/defaults.json`, `.env.example`, three Compose files                                               | Existing defaults start a Nordschleife Practice trackday. Add mode-scoped options and examples without changing that default. Keep the Windows named volume and ports.                                                                                                                                                                                                                                                           |
| `scripts/launch_payloads.py`, `scripts/mappings/`, `scripts/run_server.sh`                                | Car loader already merges installed data. Track maps, session builder, validation report and process argv need the 0.10 modes/fields. A native Practice example currently emits 15 extra inactive session/wait keys. The new Free Roam profile resolves to Practice. The native Race example loses `race_start_mode`. All three lack the assist block. With the new catalog, their serverconfig documents already match Windows. |
| `dashboard/config_io.py`, `metadata.py`, `app.py`                                                         | Both directions of form conversion, effective runtime reconstruction, metadata, ENV conflicts, save/apply and named profiles reach the same settings. Existing FreeRoamSession placeholder is currently marked invisible.                                                                                                                                                                                                        |
| `dashboard/static/`, `docs/dashboard-light-dark.png`                                                      | Configuration layout, mode/track switching, session panels, summary, timers, car filters, dark/mobile views. Approval applies to the HTML mockup under this change. Refresh the published screenshot after implementation.                                                                                                                                                                                                       |
| `scripts/kspkg.py`, `dashboard/mods.py`, `live.py`, `leaderboard*.py`, public JS and `discord_records.py` | Model vs. variant names, official-preset overlays, unscored mods, public labels and Practice-only verdict handling. Regression checks use actual 0.10 logs where the wire samples cannot prove behavior.                                                                                                                                                                                                                         |
| `scripts/{start,update}.sh`, `dashboard/{server_control,steam_update}.py`, Dockerfile                     | Continue using the public Steam branch, manifest, current Proton and existing updater. Verify update/resume, no-lobby invocation and a real client connection. Fleet staging 5134's previous authenticated update acceptance is still open.                                                                                                                                                                                      |
| READMEs, `VERSION`, CI, tests                                                                             | README Score and category tables, track list, environment reference, Docker Hub summary, launch examples, fixture expectations, Linux and Windows-volume guidance, existing stage/main image publishing. Keep package version independent from AC EVO version.                                                                                                                                                                   |

The archive proves launcher output. Linux runtime behavior, changed log formats and multiplayer acceptance are tracked as open implementation tasks.
