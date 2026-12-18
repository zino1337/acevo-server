# Assetto Corsa EVO Dedicated Server

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/zino1337/acevo-server/blob/main/LICENSE)
[![CI](https://github.com/zino1337/acevo-server/actions/workflows/ci.yml/badge.svg)](https://github.com/zino1337/acevo-server/actions/workflows/ci.yml)
[![Docker Pulls](https://img.shields.io/docker/pulls/zino1337/acevo-server?cacheSeconds=3600)](https://hub.docker.com/r/zino1337/acevo-server)
[![Docker Image Size](https://img.shields.io/docker/image-size/zino1337/acevo-server/latest?cacheSeconds=3600)](https://hub.docker.com/r/zino1337/acevo-server)
[![GitHub Repository](https://img.shields.io/badge/GitHub-Repository-181717?logo=github)](https://github.com/zino1337/acevo-server)

Run Assetto Corsa EVO on Linux with Docker and Proton. No GPU required. Independent of Kunos Simulazioni and Assetto Corsa.

[Quickstart](#quickstart) · [Ports](#ports) · [Full reference on GitHub](https://github.com/zino1337/acevo-server#environment-variables)

## Features

- Eifel Free Roam with AI traffic and up to 500 slots.
- Practice with live leaderboard and Discord alerts.
- Race Weekend with standing or rolling starts.
- Web Dashboard with server controls, live driver list and logs.
- Configuration via dashboard, environment variables or `server_launcher.json`.
- Car mod support with automatic detection.
- Automatic updates via SteamCMD.

## Requirements

- Docker with Compose
- A Steam account that owns [Assetto Corsa EVO](https://store.steampowered.com/app/3058630/Assetto_Corsa_EVO/)
- 2 CPU cores and 4 GiB RAM (recommended minimum)

## Quickstart

```bash
git clone https://github.com/zino1337/acevo-server.git
cd acevo-server
cp .env.example .env
```

Edit `.env`.

- Set `STEAM_USERNAME` and `STEAM_PASSWORD` for the first login. Add `STEAM_AUTH_CODE` only if prompted.
- Change `DASHBOARD_PASSWORD`. An empty password makes the dashboard **public**.

```bash
docker compose up -d
```

On Windows, use `docker compose -f docker-compose.winvol.yml up -d` instead.

Sign in at `http://<host>:8090` with `DASHBOARD_USER` and `DASHBOARD_PASSWORD`.

## Volumes

Keep the Steam volume to reuse your login.

| Volume / Path                | Description                                                       |
| ---------------------------- | ----------------------------------------------------------------- |
| `/data`                      | Server files, saves and configuration                             |
| `/data/mods`                 | `.kspkg` car mods                                                 |
| `/root/.local/share/Steam`   | SteamCMD cache and saved login                                    |
| `/data/server_launcher.json` | Windows launcher config (`SERVER_LAUNCHER_JSON`)                  |
| `/data/leaderboard.sqlite3`  | Best Practice laps by driver, track and car. Persists in `/data`. |

In the dashboard, Save writes `server_launcher.json`, while Save & Apply also overrides matching `.env` game settings and **restarts a running server**.

## Ports

Set `SERVER_TCP_PORT` and `SERVER_UDP_PORT` to the **same port number** in `.env`.

| Port   | Protocol | Default | Purpose              |
| ------ | -------- | ------- | -------------------- |
| `9700` | TCP      | yes     | Game server          |
| `9700` | UDP      | yes     | Game server          |
| `8080` | TCP      | yes     | HTTP listing         |
| `8090` | TCP      | yes     | Web dashboard        |
| `8091` | TCP      | no      | Practice leaderboard |

## Web Dashboard

- Server - Check status, start, stop, restart or update.
- Header - Switch between ENV and dashboard settings. Toggle light or dark mode.
- Configuration - Set server name, passwords, slots and HTTP port. Preview and validate changes.
- Events - Configure sessions, track, weather, assists and race rules.
- Cars - Filter by name, category or performance. Adjust ballast and restrictors.
- Free Roam - Set traffic, collisions and spawn points.
- Advanced - Configure entry lists, results and Discord alerts.
- Profiles - Save, load and delete configurations.
- Mods - Install and remove `.kspkg` cars.
- Live - View drivers, slot count, lap times and available car models.
- Logs - View, copy or download server logs.

## Practice Leaderboard

Uncomment port `8091` in Compose and run `docker compose up -d`.
Open `http://<host>:8091` to filter best laps by driver, track or car.

- Practice saves confirmed personal bests as soon as the driver and car are identified. Leave `SERVER_RESULTS_PATH` empty to recover missing car details from the session results.
- Access is public by default. Set `LEADERBOARD_PASSWORD` to require login (default user `viewer`).
- Admins need `LEADERBOARD_ADMIN_PASSWORD` to delete times or reset a leaderboard.
- Discord alerts - Set a webhook URL in Dashboard → Advanced → Discord settings.

## Mod Support

1. Go to Mods, upload a `.kspkg` file and click Install.
2. Select the car under Configuration and click Save & Apply.
3. Drivers must install the same file in `%USERPROFILE%\Saved Games\ACE\mods`.

Resume interrupted uploads with the same file within 24 hours.

For manual installs, stop the server and copy files to `/data/mods` (`./volumes/data/mods` in the default setup).
Set `EVENT_CARS=all` to include all valid mods.

## Docker Compose Examples

```bash
# Practice server
docker compose up -d

# Race Weekend server
docker compose -f docker-compose-race.yml up -d
```

## Environment Variables

[All environment variables](https://github.com/zino1337/acevo-server#environment-variables)

`QUALIFY_*`, `WARMUP_*` and `RACE_*` apply only to `Race_Weekend`.

| Name                                    | Default                        | Description                                      |
| --------------------------------------- | ------------------------------ | ------------------------------------------------ |
| `STEAM_USERNAME`                        | empty                          | Steam account name (required).                   |
| `STEAM_PASSWORD`                        | empty                          | First login password.                            |
| `STEAM_AUTH_CODE`                       | empty                          | Steam Guard code if prompted.                    |
| `SERVER_LAUNCHER_JSON`                  | `/data/server_launcher.json`   | Launcher config. ENV wins by default.            |
| `SERVER_NAME`                           | `AC EVO Nordschleife Trackday` | Public server name.                              |
| `SERVER_TCP_PORT`                       | `9700`                         | TCP game port.                                   |
| `SERVER_UDP_PORT`                       | `9700`                         | UDP game port.                                   |
| `SERVER_HTTP_PORT`                      | `8080`                         | HTTP listing port.                               |
| `SERVER_MAX_PLAYERS`                    | `20`                           | Slots capped at track limit.                     |
| `SERVER_TYPE`                           | `Ranked`                       | `Ranked` or `Unranked`.                          |
| `SERVER_TUNING_TYPE`                    | `TuningAllowed`                | `TuningAllowed` or `TuningDenied`.               |
| `SERVER_ENTRY_LIST_URL`                 | empty                          | Remote entry list (JSON).                        |
| `SERVER_ENTRY_LIST_PATH`                | empty                          | Local entry list (JSON).                         |
| `SERVER_RESULTS_POST_URL`               | empty                          | Results endpoint (HTTP POST).                    |
| `SERVER_RESULTS_PATH`                   | empty                          | Local results folder.                            |
| `EVENT_TYPE`                            | `Practice`                     | `Practice`, `Race_Weekend` or `Free_Roam`.       |
| `EVENT_TRACK`                           | `Nurburgring_Touristenfahrten` | Track name with underscores.                     |
| `FREEROAM_SPAWN`                        | `Random_spawn_point`           | Random or fixed parking area, e.g. `Adenau`.     |
| `EVENT_CARS`                            | `all`                          | Full or partial car names, or `all`.             |
| `EVENT_CAR_CATEGORY`                    | `all`                          | `all` or categories like `Road`, `Track`, `EV`.  |
| `EVENT_BAN_CARS`                        | empty                          | Exclude full or partial car names.               |
| `EVENT_BAN_CAR_CATEGORY`                | empty                          | Exclude car categories.                          |
| `PRACTICE_DURATION_MINUTES`             | `180`                          | Practice duration (minutes).                     |
| `QUALIFY_DURATION_MINUTES`              | `10`                           | Qualifying duration (minutes).                   |
| `WARMUP_DURATION_MINUTES`               | `5`                            | Warmup duration (minutes).                       |
| `RACE_DURATION_MINUTES`                 | `25`                           | Minutes for `Time` races.                        |
| `RACE_DURATION_LAPS`                    | `10`                           | Lap count for `Laps` races.                      |
| `RACE_DURATION_TYPE`                    | `Time`                         | `Time` or `Laps`.                                |
| `RACE_MIN_WAITING_FOR_PLAYERS_SECONDS`  | `10`                           | Minimum pre-race wait.                           |
| `RACE_MAX_WAITING_FOR_PLAYERS_SECONDS`  | `60`                           | Maximum pre-race wait.                           |
| `RACE_MANDATORY_PITSTOP_ENABLED`        | `false`                        | Timed races over 20 minutes only.                |
| `RACE_MANDATORY_PITSTOP_WINDOW_SECONDS` | `600`                          | Pit window (1 second to race duration).          |
| `RACE_MANDATORY_PITSTOP_REFUEL`         | `true`                         | Require refuelling.                              |
| `RACE_MANDATORY_PITSTOP_TYRE_CHANGE`    | `true`                         | Require a tyre change. Both services may be off. |
| `AUTO_UPDATE`                           | `true`                         | Update on container startup.                     |
| `AUTO_START_SERVER`                     | `true`                         | Start with the container.                        |
| `ACEVO_FORCE_SOFTWARE_RENDERING`        | `true`                         | Render without a GPU.                            |
| `DASHBOARD_PORT`                        | `8090`                         | Dashboard port.                                  |
| `DASHBOARD_USER`                        | `admin`                        | Basic Auth username.                             |
| `DASHBOARD_PASSWORD`                    | empty                          | Password. Empty allows public access.            |

## Car Categories

Combine [categories](https://github.com/zino1337/acevo-server#car-categories) with commas, e.g. `EVENT_CAR_CATEGORY=Road,Track`. Use `all` for every category.

## Cars

Use `all` or comma-separated [car names](https://github.com/zino1337/acevo-server#cars), e.g. `EVENT_CARS=Abarth_695_Biposto,Caterham_Academy`. Partial names work.

## Tracks

Use a [track name](https://github.com/zino1337/acevo-server#tracks), e.g. `EVENT_TRACK=Nurburgring_Touristenfahrten`.
