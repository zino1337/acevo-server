# Assetto Corsa EVO Dedicated Server

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/zino1337/acevo-server/blob/main/LICENSE)
[![CI](https://github.com/zino1337/acevo-server/actions/workflows/ci.yml/badge.svg)](https://github.com/zino1337/acevo-server/actions/workflows/ci.yml)
[![Docker Pulls](https://img.shields.io/docker/pulls/zino1337/acevo-server?cacheSeconds=3600)](https://hub.docker.com/r/zino1337/acevo-server)
[![Docker Image Size](https://img.shields.io/docker/image-size/zino1337/acevo-server/latest?cacheSeconds=3600)](https://hub.docker.com/r/zino1337/acevo-server)
[![GitHub Repository](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/zino1337/acevo-server)

Highly customizable Assetto Corsa Evo Dedicated Server running on Linux via Proton.<br/>
Configure server and event settings via environment variables, web dashboard or server_launcher.json.<br/>
Copy `.env.example` to `.env` and start with Docker Compose.<br/>
Not affiliated with Kunos Simulazioni or Assetto Corsa.

This Docker Hub README is shortened. Full documentation is available on GitHub.
Full README: https://github.com/zino1337/acevo-server

## Features

- **Eifel Free Roam** with up to 500 experimental slots on AC EVO 0.10.1 and 0.10.2 (`SERVER_MAX_PLAYERS`)
- **Random spawn point** distributes arrivals across Eifel parking areas by default on 0.10.2. Existing named parks remain valid.
- Web dashboard to configure and control the server, including a live driver overview
- Live Practice leaderboard with optional Discord track record announcements
- Mod support
- Environment variables or server_launcher.json for easy server configuration
- SteamCMD auto-update
- Practice and Race Weekend with standing or rolling starts
- Linux server via Proton
- Headless deployment by default - no GPU needed
- Host user/group mapping for volumes

The image requires a verified [AI traffic fix](https://github.com/zino1337/acevo-server#ai-traffic-fix) for builds `0.10.0+release.105`, `0.10.1+release.112` and `0.10.2+release.122`. Unrecognized Steam builds block game startup. Set `AUTO_UPDATE=false` before restarting the container to retain a working installation until a compatible image is available.

## Requirements

- Docker and Docker Compose
- Steam account owning [Assetto Corsa EVO](https://store.steampowered.com/app/3058630/Assetto_Corsa_EVO/)
- Recommended: 2 CPU cores and 4 GiB RAM or more

## Quickstart

```bash
git clone https://github.com/zino1337/acevo-server.git
cd acevo-server
cp .env.example .env
```

Set `STEAM_USERNAME` and `STEAM_PASSWORD` for the first login. Set `STEAM_AUTH_CODE` only if prompted.

```bash
docker compose up -d
```

## Volumes

Keep the Steam volume to update without a password.

| Volume / Path                | Description                                                                 |
| ---------------------------- | --------------------------------------------------------------------------- |
| `/data`                      | Persistent server data, saves, and generated config files                   |
| `/data/mods`                 | Persistent `.kspkg` car mods                                                |
| `/root/.local/share/Steam`   | SteamCMD cache and login state                                              |
| `/data/server_launcher.json` | Optional official Windows launcher config loaded via `SERVER_LAUNCHER_JSON` |

Environment variables have priority by default. Save alone does not change that priority. Save & Apply activates
Dashboard priority, so saved `server_launcher.json` values override conflicting dashboard-managed variables. Operational
settings such as Steam credentials, dashboard auth, update controls, and paths always remain ENV-based. When both sources
exist, the header shows the active priority and lets you switch back without deleting either configuration.

The official AC EVO 0.9 and 0.10 launcher does not store the Mandatory Pitstop main switch in its JSON. An eligible imported
file therefore defaults the switch to Off and shows a Dashboard warning until it is explicitly enabled.

## Ports

`SERVER_TCP_PORT` and `SERVER_UDP_PORT` can be changed, but both must use the same port value or clients cannot connect.
When set, they override the ports in `server_launcher.json` and loaded profiles under both priorities, and the Dashboard
shows them read-only. The supplied Compose files always set both. To keep custom ports from a launcher JSON, set both to
the same number in `.env` and run `docker compose up -d` with the Compose file you started with. Other deployments keep
the JSON value for any port variable they leave unset.

| Port   | Protocol | Default | Purpose              |
| ------ | -------- | ------- | -------------------- |
| `9700` | TCP      | yes     | Server TCP port      |
| `9700` | UDP      | yes     | Server UDP port      |
| `8080` | TCP      | yes     | HTTP/listing port    |
| `8090` | TCP      | yes     | Web dashboard        |
| `8091` | TCP      | no      | Practice leaderboard |

## Web Dashboard

Open `http://<host>:8090` in a browser (change the port with `DASHBOARD_PORT`). Protect it by setting `DASHBOARD_USER` / `DASHBOARD_PASSWORD` (an empty password makes it public).

From the dashboard you can:

- Configure the server name, HTTP port, passwords, cars, track and weather. Hover over the info icon next to either game port to see how to change it.
- Install and remove `.kspkg` car mods from the Mods tab
- Start/Stop/Restart the server
- Click Update to install the latest game server version from Steam
- Watch live logs

> Windows: start the stack with `docker compose -f docker-compose.winvol.yml up -d` instead.

## Practice Leaderboard

Uncomment the leaderboard port in your Compose file and run `docker compose up -d` again. Open `http://<host>:8091` to see
each driver's best valid Practice lap per car. Start typing a driver's name to filter the table, or select a track and car.
New bests appear live and are saved in `/data/leaderboard.sqlite3`.

Viewing is public by default. Set `LEADERBOARD_PASSWORD` to require a login (default username `viewer`). Set `LEADERBOARD_ADMIN_PASSWORD`
to let admins remove a time or reset the selected leaderboard. Open Discord settings in either admin view to connect your channel.

## Mod Support

AC EVO supports modded cars in multiplayer. Every driver needs exactly the same mod file as the server; otherwise, AC
EVO rejects the connection.

1. Open Mods, upload a `.kspkg` file, and click Install. Car variants are detected automatically.
2. Open the Configuration tab, select the newly added car, and click Save & Apply.
3. Every driver must install the exact same `.kspkg` locally at `%USERPROFILE%\Saved Games\ACE\mods` before joining.

If an upload is interrupted, select the same file again within 24 hours and click Install to resume it.

Without the dashboard, stop the server and copy `.kspkg` files to `./volumes/data/mods` (`/data/mods` inside the
container).

Only `.kspkg` car mods are managed. Additional SDK JSON files are not required and remain untouched in the volume. Cars
and variants are identified by their mechanical preset IDs inside the package; invalid packages and conflicting IDs
are not added to the car selector. An explicit `EVENT_CARS=all` also includes all conflict-free installed mods.

## Docker Compose Examples

```bash
# Practice server
docker compose up -d

# Race Weekend server
docker compose -f docker-compose-race.yml up -d
```

## Environment Variables

This section is shortened on Docker Hub. See the full table in the GitHub README: https://github.com/zino1337/acevo-server#environment-variables

| Name                                    | Default                        | Description                                        |
| --------------------------------------- | ------------------------------ | -------------------------------------------------- |
| `STEAM_USERNAME`                        | empty                          | Steam account name, not email.                     |
| `STEAM_PASSWORD`                        | empty                          | Set for first login.                               |
| `STEAM_AUTH_CODE`                       | empty                          | Steam Guard code, if requested.                    |
| `SERVER_LAUNCHER_JSON`                  | `/data/server_launcher.json`   | Optional official tool config loaded as base.      |
| `SERVER_NAME`                           | `AC EVO Nordschleife Trackday` | Public server name.                                |
| `SERVER_TCP_PORT`                       | `9700`                         | TCP listener port. Must match `SERVER_UDP_PORT`.   |
| `SERVER_UDP_PORT`                       | `9700`                         | UDP listener port. Must match `SERVER_TCP_PORT`.   |
| `SERVER_HTTP_PORT`                      | `8080`                         | HTTP/listing port.                                 |
| `SERVER_MAX_PLAYERS`                    | `20`                           | Maximum player slots; downscaled to track max.     |
| `SERVER_TYPE`                           | `Ranked`                       | `Ranked` or `Unranked`.                            |
| `SERVER_TUNING_TYPE`                    | `TuningAllowed`                | `TuningAllowed` or `TuningDenied`.                 |
| `SERVER_ENTRY_LIST_URL`                 | empty                          | Remote entry list URL.                             |
| `SERVER_ENTRY_LIST_PATH`                | empty                          | Local entry list JSON path.                        |
| `SERVER_RESULTS_POST_URL`               | empty                          | Result POST endpoint; put auth in URL query.       |
| `SERVER_RESULTS_PATH`                   | empty                          | Local results save folder.                         |
| `EVENT_TYPE`                            | `Practice`                     | `Practice`, `Race_Weekend` or `Free_Roam`.         |
| `EVENT_TRACK`                           | `Nurburgring_Touristenfahrten` | Track token.                                       |
| `FREEROAM_SPAWN`                        | `Random_spawn_point`           | Random on 0.10.2 or a park name such as `Adenau`.  |
| `EVENT_CARS`                            | `all`                          | Comma-separated car names/substrings, or `all`.    |
| `EVENT_CAR_CATEGORY`                    | `all`                          | Car filters such as `Road`, `Track`, or `EV`.      |
| `EVENT_BAN_CARS`                        | empty                          | Comma-separated car names/substrings to remove.    |
| `EVENT_BAN_CAR_CATEGORY`                | empty                          | Comma-separated category filters to remove.        |
| `PRACTICE_DURATION_MINUTES`             | `180`                          | Practice duration in minutes.                      |
| `QUALIFY_DURATION_MINUTES`              | `10`                           | Qualify duration in minutes for race weekends.     |
| `WARMUP_DURATION_MINUTES`               | `5`                            | Warmup duration in minutes for race weekends.      |
| `RACE_DURATION_MINUTES`                 | `25`                           | Race duration in minutes when type is `Time`.      |
| `RACE_DURATION_LAPS`                    | `10`                           | Race duration in laps when type is `Laps`.         |
| `RACE_DURATION_TYPE`                    | `Time`                         | Race duration mode: `Time` or `Laps`.              |
| `RACE_MIN_WAITING_FOR_PLAYERS_SECONDS`  | `10`                           | The minimum wait to start the race.                |
| `RACE_MAX_WAITING_FOR_PLAYERS_SECONDS`  | `60`                           | The maximum wait to start the race.                |
| `RACE_MANDATORY_PITSTOP_ENABLED`        | `false`                        | Timed Race Weekend >20 min only.                   |
| `RACE_MANDATORY_PITSTOP_WINDOW_SECONDS` | `600`                          | Pit window, clamped to the race duration.          |
| `RACE_MANDATORY_PITSTOP_REFUEL`         | `true`                         | Require refuelling; may be Off with tyre change.   |
| `RACE_MANDATORY_PITSTOP_TYRE_CHANGE`    | `true`                         | Require tyres; may be Off with refuelling.         |
| `AUTO_UPDATE`                           | `true`                         | Container-start update; server restarts skip it.   |
| `AUTO_START_SERVER`                     | `true`                         | Start the server automatically with the container. |
| `ACEVO_FORCE_SOFTWARE_RENDERING`        | `true`                         | Enables default no-GPU host compatibility.         |
| `ACEVO_TRAFFIC_CRASH_FIX`               | `true`                         | Required. False blocks game startup.               |
| `DASHBOARD_PORT`                        | `8090`                         | Web dashboard port.                                |
| `DASHBOARD_USER`                        | `admin`                        | Web dashboard Basic Auth username.                 |
| `DASHBOARD_PASSWORD`                    | empty                          | Web dashboard Basic Auth password; empty = public. |

## Car Categories

This section is shortened on Docker Hub. See the full table in the GitHub README: https://github.com/zino1337/acevo-server#car-categories

Use `EVENT_CAR_CATEGORY` with `all`, type, era, or engine categories.<br/>
You can set multiple car categories separated by commas, like `EVENT_CAR_CATEGORY=Road,Track`.

Examples: `all`, `Road`, `Track`, `Modern`, `Vintage`, `ICE`, `EV`, `Hybrid`.

## Cars

This section is shortened on Docker Hub. See the full table in the GitHub README: https://github.com/zino1337/acevo-server#cars

Use `EVENT_CARS` with `all` or comma-separated car names/substrings.<br/>
Example: `EVENT_CARS=Abarth_695_Biposto,Caterham_Academy`.

## Tracks

This section is shortened on Docker Hub. See the full table in the GitHub README: https://github.com/zino1337/acevo-server#tracks

Use `EVENT_TRACK` with an underscore token.<br/>
Example: `EVENT_TRACK=Nurburgring_Touristenfahrten`.
