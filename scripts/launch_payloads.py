#!/usr/bin/env python3
"""Generate AC EVO launch payload blobs from environment variables."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shlex
import struct
import sys
import unicodedata
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

try:
    from scripts import kspkg, server_patch
except ImportError:  # Direct ``python scripts/launch_payloads.py`` execution.
    import kspkg
    import server_patch

TRUE_VALUES = {"1", "true", "yes", "y", "on"}
FALSE_VALUES = {"0", "false", "no", "n", "off"}
DEFAULT_SERVER_LAUNCHER_JSON = "/data/server_launcher.json"
CONFIG_STATE_FILENAME = "dashboard_config_state.json"
CONFIG_PRIORITIES = {"env", "dashboard"}
# The host publishes these ports, so a set environment value wins over saved files under every priority.
DEPLOYMENT_PORT_KEYS = {"SERVER_TCP_PORT", "SERVER_UDP_PORT"}
CAR_FILTER_KEYS = {
    "EVENT_CARS",
    "EVENT_CAR_CATEGORY",
    "EVENT_BAN_CARS",
    "EVENT_BAN_CAR_CATEGORY",
}
SESSION_PREFIXES = ("PRACTICE", "QUALIFY", "WARMUP", "RACE")
SESSION_NAMES = {
    "PRACTICE": "practice",
    "QUALIFY": "qualify",
    "WARMUP": "warmup",
    "RACE": "race",
}
DEFAULT_SESSION_DATE = {
    "YEAR": 2024,
    "MONTH": 8,
    "DAY": 15,
}
SESSION_DATE_RANGES = {
    "YEAR": (1, 9999),
    "MONTH": (1, 12),
    "DAY": (1, 31),
}
SESSION_FIELDS = (
    "YEAR",
    "MONTH",
    "DAY",
    "DURATION_MINUTES",
    "HOUR",
    "MINUTE",
    "TIME_MULTIPLIER",
    "MAX_WAIT_TO_BOX_SECONDS",
    "OVERTIME_WAITING_NEXT_SESSION_SECONDS",
)
FREE_ROAM = "GameModeType_FREEROAM"
RACE_WEEKEND = "GameModeType_RACE_WEEKEND"
EVENT_CATALOGS = {"GameModeType_PRACTICE": "practice", RACE_WEEKEND: "race_weekend", FREE_ROAM: "freeroam"}
# Stable form/ENV name, Windows profile field and season field.
ASSISTS = {
    "automatic_ignition": ("AutomaticIgnitionValue", "manual_ignition"),
    "automatic_gearbox": ("AutomaticGearboxValue", "automatic_gearbox"),
    "automatic_pit_limiter": ("AutomaticPitLimiterValue", "automatic_pit_limiter"),
    "automatic_clutch": ("AutomaticClutchValue", "automatic_clutch"),
    "automatic_clutch_on_start": ("AutomaticClutchOnStartValue", "automatic_clutch_on_start"),
    "standing_start_assist": ("StandingStartAssistValue", "standing_start_assist"),
    "automatic_blip": ("AutomaticThrottleBlipValue", "automatic_blip"),
    "automatic_lights": ("AutomaticHeadlightsValue", "automatic_lights"),
    "automatic_wipers": ("AutomaticWipersValue", "automatic_wipers"),
    "ideal_line": ("IdealLineValue", "ideal_line"),
}
ASSIST_PREFERENCES = {
    "stability_control_bypass": ("StabilityControlBypass", True),
    "stability_control": ("StabilityControl", 0),
    "damage_rate_bypass": ("DamageRateBypass", True),
    "damage_rate": ("DamageRate", 100),
}
RANDOM_SPAWN = "Random spawn point"
FREEROAM_DEFAULTS = {
    "hour": 16,
    "minute": 0,
    "time_multiplier": 1,
    "traffic_mode": "FreeRoamTrafficMode_Standard",
    "traffic_quantity": "FreeRoamTrafficQuantity_Medium",
    "enable_traffic_collisions": True,
    "spawn": "Touristenfahrten",
}
FREE_FIELDS = {
    "Hour": "HOUR",
    "Minute": "MINUTE",
    "TimeMultiplier": "TIME_MULTIPLIER",
    "SelectedTrafficModeValue": "TRAFFIC_MODE",
    "SelectedTrafficQuantityValue": "TRAFFIC_QUANTITY",
    "EnableTrafficCollisions": "ENABLE_TRAFFIC_COLLISIONS",
    "SelectedSpawnValue": "SPAWN",
}
ENV_BASE_KEYS = (
    "SERVER_LOCAL",
    "SERVER_EXTRA_PARAMETERS",
    "RACE_START_MODE",
    *("FREEROAM_" + key for key in (*FREE_FIELDS.values(), *DEFAULT_SESSION_DATE)),
    *("EVENT_ASSIST_" + key.upper() for key in (*ASSISTS, *ASSIST_PREFERENCES)),
    "SERVER_LAUNCHER_JSON",
    "SERVER_NAME",
    "SERVER_MAX_PLAYERS",
    "SERVER_TCP_PORT",
    "SERVER_UDP_PORT",
    "SERVER_HTTP_PORT",
    "SERVER_TYPE",
    "SERVER_TUNING_TYPE",
    "SERVER_CYCLE_ENABLED",
    "SERVER_DRIVER_PASSWORD",
    "SERVER_SPECTATOR_PASSWORD",
    "SERVER_ADMIN_PASSWORD",
    "SERVER_ENTRY_LIST_URL",
    "SERVER_RESULTS_POST_URL",
    "SERVER_ENTRY_LIST_PATH",
    "SERVER_RESULTS_PATH",
    "EVENT_TYPE",
    "EVENT_INITIAL_GRIP",
    "EVENT_WEATHER_BEHAVIOUR",
    "EVENT_WEATHER",
    "EVENT_TRACK",
    "EVENT_CARS",
    "EVENT_CAR_CATEGORY",
    "EVENT_BAN_CARS",
    "EVENT_BAN_CAR_CATEGORY",
    "RACE_DURATION_TYPE",
    "RACE_DURATION_LAPS",
    "RACE_MIN_WAITING_FOR_PLAYERS_SECONDS",
    "RACE_MAX_WAITING_FOR_PLAYERS_SECONDS",
    "RACE_MANDATORY_PITSTOP_ENABLED",
    "RACE_MANDATORY_PITSTOP_WINDOW_SECONDS",
    "RACE_MANDATORY_PITSTOP_REFUEL",
    "RACE_MANDATORY_PITSTOP_TYRE_CHANGE",
    "ACEVO_SERVER_INSTALL_DIR",
)
STRICT_TOKEN_ENV_KEYS = {
    "EVENT_TYPE",
    "EVENT_INITIAL_GRIP",
    "EVENT_WEATHER_BEHAVIOUR",
    "EVENT_WEATHER",
    "EVENT_TRACK",
    "EVENT_CARS",
    "EVENT_CAR_CATEGORY",
    "EVENT_BAN_CARS",
    "EVENT_BAN_CAR_CATEGORY",
    "SERVER_TYPE",
    "SERVER_TUNING_TYPE",
    "RACE_DURATION_TYPE",
}
ACTIVE_SESSIONS = {
    FREE_ROAM: set(),
    "GameModeType_PRACTICE": {"PRACTICE"},
    "GameModeType_RACE_WEEKEND": {"PRACTICE", "QUALIFY", "WARMUP", "RACE"},
}
RACE_DURATION_TYPE_TIME = "GameModeSelectionDuration_TIME"
RACE_DURATION_TYPE_LAPS = "GameModeSelectionDuration_LAPS"
MANDATORY_PITSTOP_MIN_RACE_SECONDS = 20 * 60

RUNTIME_KEYS = {
    "config_prefixes": ["SERVER_", "EVENT_", "PRACTICE_", "QUALIFY_", "WARMUP_", "RACE_", "FREEROAM_", "ACEVO_"],
    "sensitive_env_keys": [
        "SERVER_EXTRA_PARAMETERS",
        "SERVER_DRIVER_PASSWORD",
        "SERVER_SPECTATOR_PASSWORD",
        "SERVER_ADMIN_PASSWORD",
    ],
    "external_runtime_env": {
        "ACEVO_FORCE_SOFTWARE_RENDERING": {"default": "true", "note": "used by start.sh Proton rendering mode"},
        "ACEVO_TRAFFIC_CRASH_FIX": {"default": "true", "note": "required for every server launch and recovery"},
    },
}

MAPPINGS = {
    "duration_type": {"time": RACE_DURATION_TYPE_TIME, "laps": RACE_DURATION_TYPE_LAPS},
    "event_type": {"practice": "GameModeType_PRACTICE", "race weekend": RACE_WEEKEND, "free roam": FREE_ROAM},
    "start_mode": {
        "standing grid": "Standing_Grid",
        "rollingstart short": "RollingStart_Short",
        "rollingstart full": "RollingStart_Full",
    },
    "traffic_mode": {v.lower(): "FreeRoamTrafficMode_" + v for v in ("Standard", "Realistic")},
    "traffic_quantity": {v.lower(): "FreeRoamTrafficQuantity_" + v for v in ("Off", "Low", "Medium", "High")},
    "assist": {v.lower(): "RacingSetting_" + v for v in ("OFF", "ON", "FREE")},
    "initial_grip": {"green": "InitialGrip_GREEN", "fast": "InitialGrip_FAST", "optimum": "InitialGrip_OPTIMUM"},
    "server_type": {
        "ranked": "MultiplayerServerListSessionType_RANKED",
        "unranked": "MultiplayerServerListSessionType_UNRANKED",
    },
    "tuning_type": {"tuningallowed": "TuningAllowed", "tuningdenied": "TuningDenied"},
    "weather_behaviour": {
        "static": "GameModeSelectionWeatherBehaviour_STATIC",
        "dynamic": "GameModeSelectionWeatherBehaviour_DYNAMIC",
    },
    "weather": {
        "clear": "GameModeSelectionWeatherType_CLEAR",
        "scattered clouds": "GameModeSelectionWeatherType_SCATTERED_CLOUDS",
        "broken clouds": "GameModeSelectionWeatherType_BROKEN_CLOUDS",
        "overcast": "GameModeSelectionWeatherType_OVERCAST",
        "drizzle": "GameModeSelectionWeatherType_DRIZZLE",
        "rain": "GameModeSelectionWeatherType_RAIN",
        "heavy rain": "GameModeSelectionWeatherType_HEAVY_RAIN",
        "damp": "GameModeSelectionWeatherType_DAMP",
    },
}

CAR_TYPES_MAP = {"road": 0, "race": 1, "track": 2}
CAR_ERAS_MAP = {"modern": 0, "vintage": 1, "yt": 2}
CAR_ENGINES_MAP = {"ice": 0, "ev": 1, "hybrid": 2}
CAR_CATEGORY_NAMES = {"all", *CAR_TYPES_MAP, *CAR_ERAS_MAP, *CAR_ENGINES_MAP}


@dataclass
class LauncherImport:
    values: dict[str, object] = field(default_factory=dict)
    car_options: dict[str, dict[str, float]] = field(default_factory=dict)
    duration_seconds: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    path: str = DEFAULT_SERVER_LAUNCHER_JSON
    source: str = "default"
    loaded: bool = False
    note: str = "auto-load if file exists"


def normalize_label(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    text = text.encode("ascii", "ignore").decode("ascii").replace("_", " ")
    return re.sub(r"\s+", " ", text.strip().lower())


def env_token(value: str) -> str:
    text = unicodedata.normalize("NFKD", value)
    text = text.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9]+", "_", text)).strip("_")


def token_has_whitespace(value: str) -> bool:
    return bool(re.search(r"\s", value))


def normalize_enum_map(raw: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for label, enum in raw.items():
        out[normalize_label(label)] = enum
        out[normalize_label(enum)] = enum
    return out


def car_env_token(display_name: str) -> str:
    base_name = display_name.split(" - ", 1)[0]
    base_name = re.sub(r"(?<=\d)\.(?=\d)", "", base_name)
    return env_token(base_name)


def car_variant_env_token(display_name: str) -> str:
    if " - " not in display_name:
        return ""
    return env_token(display_name.split(" - ", 1)[1])


def car_env_tokens(cars_data: list[dict]) -> dict[str, str]:
    base_tokens: dict[str, str] = {}
    groups: dict[str, list[dict]] = defaultdict(list)
    for car in cars_data:
        base_token = car_env_token(car["display_name"])
        base_tokens[car["internal_name"]] = base_token
        groups[base_token].append(car)

    candidates: dict[str, str] = {}
    for car in cars_data:
        internal_name = car["internal_name"]
        base_token = base_tokens[internal_name]
        if len(groups[base_token]) == 1:
            candidates[internal_name] = base_token
            continue

        variant_token = car_variant_env_token(car["display_name"])
        candidates[internal_name] = f"{base_token}_{variant_token}" if variant_token else env_token(internal_name)

    counts = Counter(candidates.values())
    return {
        internal_name: token if counts[token] == 1 else env_token(internal_name)
        for internal_name, token in candidates.items()
    }


def car_env_token_for_car(car: dict, cars_data: list[dict]) -> str:
    return car_env_tokens(cars_data)[car["internal_name"]]


def track_env_token(track: dict) -> str:
    return env_token(f"{track['track']}_{track['layout']}")


def track_token(track: dict) -> str:
    return f"{track['track']}|{track['layout']}|{track['event_name']}|{track['track_length']}"


def parse_track_token(token: str, pit_slot: int = 32) -> dict:
    parts = [p.strip() for p in token.split("|")]
    if len(parts) != 4:
        raise ValueError("invalid track token")
    return {
        "track": parts[0],
        "layout": parts[1],
        "event_name": parts[2],
        "track_length": int(parts[3]),
        "max_pit_slot": pit_slot,
    }


def track_aliases(track: dict) -> tuple[str, ...]:
    km_dot = f"{track['track_length'] / 1000:.2f}"
    km_comma = km_dot.replace(".", ",")
    pit = track["max_pit_slot"]
    return (
        normalize_label(track_env_token(track)),
        normalize_label(f"{track['track']} {track['layout']}"),
        normalize_label(f"{track['track']} {track['layout']} [{km_dot}km] (pit:{pit})"),
        normalize_label(f"{track['track']} {track['layout']} [{km_comma}km] (pit:{pit})"),
        normalize_label(track_token(track)),
    )


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def append_if_present(values: dict[str, object], target: str, source: dict, source_key: str) -> None:
    if source_key in source:
        values[target] = source[source_key]


def compact_ignored_warning(launcher: LauncherImport, ignored: list[str]) -> None:
    if not ignored:
        return
    shown = ", ".join(ignored[:12])
    extra = len(ignored) - 12
    if extra > 0:
        shown = f"{shown}, and {extra} more"
    launcher.warnings.append(f"server_launcher.json: ignored unsupported fields: {shown}.")


def warn_unsupported_launcher_fields(launcher: LauncherImport, document: dict) -> None:
    ignored: list[str] = []
    server = document.get("Server")
    if isinstance(server, dict):
        supported = {
            "SelectedServerTypeValue",
            "SelectedTuningTypeValue",
            "ServerName",
            "MaxPlayers",
            "MaxPlayersLimit",
            "TcpPort",
            "UdpPort",
            "HttpPort",
            "IsCycleEnabled",
            "DriverPassword",
            "SpectatorPassword",
            "AdminPassword",
            "EntryListUrl",
            "ResultsPostUrl",
            "EntryListPath",
            "ResultsPath",
            "IsLocalServer",
            "ExtraParameters",
        }
        ignored.extend(f"Server.{key}" for key in server if key not in supported)

    event = document.get("Event")
    if isinstance(event, dict):
        supported = {
            "SelectedSessionTypeValue",
            "SelectedWeatherTypeValue",
            "SelectedWeatherBehaviorValue",
            "SelectedWeatherBehaviourValue",
            "SelectedInitialGripValue",
            "SelectedTrackValue",
            "Cars",
            *(v[0] for v in ASSISTS.values()),
            *(v[0] for v in ASSIST_PREFERENCES.values()),
            "ShowOnlySelected",
            "ShowOnlyOfficial",
            "SelectOnlyOfficialCarsCommand",
        }
        ignored.extend(f"Event.{key}" for key in event if key not in supported)

    sessions = document.get("Sessions")
    if isinstance(sessions, dict):
        supported = {
            "forceTimeDuration",
            "IsVisible",
            "Name",
            "TimeMultiplier",
            "Duration",
            "Length",
            "Hour",
            "Minute",
            "MaxWaitToBox",
            "OvertimeWaitingNextSession",
            "MinWaitingForPlayers",
            "MaxWaitingForPlayers",
            "WindowTimeMandatoryPitstop",
            "MandatoryPitStopRefuel",
            "MandatoryPitStopTyreChange",
            "MandatoryPitStopEnabled",
            *FREE_FIELDS,
            "SelectedStartModeValue",
            "EnableTraffic",
            "SelectedSpawnValue",
        }
        for session_name, session in sessions.items():
            if isinstance(session, dict):
                ignored.extend(f"Sessions.{session_name}.{key}" for key in session if key not in supported)

    compact_ignored_warning(launcher, ignored)


def bool_from_launcher(value) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in TRUE_VALUES:
            return True
        if lowered in FALSE_VALUES:
            return False
    return None


def float_from_launcher(value, field_name: str, launcher: LauncherImport) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        launcher.warnings.append(f"server_launcher.json: {field_name}: invalid number '{value}', using 0.0.")
        return 0.0


def int_from_launcher(value, field_name: str, launcher: LauncherImport) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        launcher.warnings.append(f"server_launcher.json: {field_name}: invalid integer '{value}', ignoring.")
        return None


def launcher_car_name(car: dict, cfg: dict) -> str | None:
    raw_name = str(car.get("name", "")).strip()
    if raw_name and any(item["internal_name"] == raw_name for item in cfg["cars_data"]):
        return raw_name

    display_name = str(car.get("display_name", "")).strip()
    if display_name:
        normalized = normalize_label(display_name)
        for item in cfg["cars_data"]:
            if normalize_label(item["display_name"]) == normalized:
                return item["internal_name"]

    return None


def map_launcher_cars(launcher: LauncherImport, cfg: dict, event: dict) -> None:
    cars = event.get("Cars")
    if not isinstance(cars, list):
        return

    selected: list[str] = []
    seen: set[str] = set()
    selected_count = 0

    for index, car in enumerate(cars):
        if not isinstance(car, dict):
            launcher.warnings.append(f"server_launcher.json: Event.Cars[{index}] is not an object, ignoring.")
            continue
        is_selected = bool_from_launcher(car.get("IsSelected", car.get("is_selected", False)))
        if not is_selected:
            continue
        selected_count += 1
        car_name = launcher_car_name(car, cfg)
        if car_name is None:
            label = car.get("name") or car.get("display_name") or f"index {index}"
            launcher.warnings.append(f"server_launcher.json: Event.Cars selected car '{label}' is unknown, ignoring.")
            continue
        if car_name not in seen:
            seen.add(car_name)
            selected.append(car_name)
        launcher.car_options[car_name] = {
            "ballast": int_from_launcher(
                car.get("Ballast", car.get("ballast", 0.0)), f"Event.Cars[{index}].Ballast", launcher
            )
            or 0,
            "restrictor": float_from_launcher(
                car.get("Restrictor", car.get("restrictor", 0.0)),
                f"Event.Cars[{index}].Restrictor",
                launcher,
            ),
        }

    if selected:
        launcher.values["EVENT_CARS"] = ",".join(selected)
    elif selected_count:
        launcher.warnings.append("server_launcher.json: no valid selected cars found, using defaults.")


def map_launcher_waiting_for_players(launcher: LauncherImport, sessions: dict) -> None:
    if not isinstance(sessions, dict):
        return

    session = sessions.get("RaceSession")
    if not isinstance(session, dict):
        return

    if "MinWaitingForPlayers" in session:
        minimum = int_from_launcher(
            session.get("MinWaitingForPlayers"),
            "Sessions.RaceSession.MinWaitingForPlayers",
            launcher,
        )
        if minimum is not None:
            launcher.values["RACE_MIN_WAITING_FOR_PLAYERS_SECONDS"] = minimum
    if "MaxWaitingForPlayers" in session:
        maximum = int_from_launcher(
            session.get("MaxWaitingForPlayers"),
            "Sessions.RaceSession.MaxWaitingForPlayers",
            launcher,
        )
        if maximum is not None:
            launcher.values["RACE_MAX_WAITING_FOR_PLAYERS_SECONDS"] = maximum


def map_launcher_sessions(launcher: LauncherImport, sessions: dict) -> None:
    if not isinstance(sessions, dict):
        return

    free = sessions.get("FreeroamSession") or {}
    if isinstance(free, dict):
        for native, suffix in FREE_FIELDS.items():
            append_if_present(launcher.values, "FREEROAM_" + suffix, free, native)
    session_map = {
        "PracticeSession": "PRACTICE",
        "QualifyingSession": "QUALIFY",
        "WarmupSession": "WARMUP",
        "RaceSession": "RACE",
    }

    for session_name, prefix in session_map.items():
        session = sessions.get(session_name)
        if not isinstance(session, dict):
            continue

        field_map = {
            "TimeMultiplier": f"{prefix}_TIME_MULTIPLIER",
            "Hour": f"{prefix}_HOUR",
            "Minute": f"{prefix}_MINUTE",
            "MaxWaitToBox": f"{prefix}_MAX_WAIT_TO_BOX_SECONDS",
            "OvertimeWaitingNextSession": f"{prefix}_OVERTIME_WAITING_NEXT_SESSION_SECONDS",
        }
        for source_key, target_key in field_map.items():
            append_if_present(launcher.values, target_key, session, source_key)

        if prefix == "RACE":
            append_if_present(launcher.values, "RACE_START_MODE", session, "SelectedStartModeValue")

        length = session.get("Length", session.get("Duration"))
        if length is None:
            continue
        length_int = int_from_launcher(length, f"Sessions.{session_name}.Length", launcher)
        if length_int is None:
            continue

        if "forceTimeDuration" in session:
            is_laps = bool_from_launcher(session.get("forceTimeDuration")) is False
        else:
            duration_mode = int_from_launcher(
                session.get("Duration", 0),
                f"Sessions.{session_name}.Duration",
                launcher,
            )
            is_laps = duration_mode == 1
        if prefix == "RACE" and is_laps:
            launcher.values["RACE_DURATION_TYPE"] = "Laps"
            launcher.values["RACE_DURATION_LAPS"] = length_int
        else:
            if prefix == "RACE":
                launcher.values["RACE_DURATION_TYPE"] = "Time"
            launcher.values[f"{prefix}_DURATION_MINUTES"] = length_int / 60
            launcher.duration_seconds[prefix] = length_int

        if prefix != "RACE":
            continue

        if "MandatoryPitStopEnabled" in session:
            launcher.values["RACE_MANDATORY_PITSTOP_ENABLED"] = session["MandatoryPitStopEnabled"]
        elif not is_laps and length_int > MANDATORY_PITSTOP_MIN_RACE_SECONDS:
            launcher.warnings.append(
                "server_launcher.json: the official launcher does not serialize the mandatory pitstop "
                "enabled state; defaulting it to Off."
            )
        append_if_present(
            launcher.values,
            "RACE_MANDATORY_PITSTOP_WINDOW_SECONDS",
            session,
            "WindowTimeMandatoryPitstop",
        )
        append_if_present(
            launcher.values,
            "RACE_MANDATORY_PITSTOP_REFUEL",
            session,
            "MandatoryPitStopRefuel",
        )
        append_if_present(
            launcher.values,
            "RACE_MANDATORY_PITSTOP_TYRE_CHANGE",
            session,
            "MandatoryPitStopTyreChange",
        )


def config_state_path(env: dict[str, str]) -> Path:
    launcher_path = Path(str(env.get("SERVER_LAUNCHER_JSON", "")).strip() or DEFAULT_SERVER_LAUNCHER_JSON)
    return launcher_path.parent / CONFIG_STATE_FILENAME


def requested_config_priority(env: dict[str, str]) -> tuple[str, str]:
    state_path = config_state_path(env)
    try:
        state = _read_json(state_path)
    except FileNotFoundError:
        return "env", "no saved priority; using env"
    except (OSError, ValueError) as exc:
        return "env", f"invalid priority state {state_path}: {exc}; using env"
    source = str(state.get("config_source", "")).strip().lower() if isinstance(state, dict) else ""
    if source not in CONFIG_PRIORITIES:
        return "env", f"invalid priority state {state_path}; using env"
    return source, f"loaded from {state_path}"


def load_server_launcher_json(env: dict[str, str], cfg: dict, priority: str = "env") -> LauncherImport:
    explicit_path = str(env.get("SERVER_LAUNCHER_JSON", "")).strip()
    path = Path(explicit_path or DEFAULT_SERVER_LAUNCHER_JSON)
    launcher = LauncherImport(path=str(path), source="env" if explicit_path else "default")

    if not path.exists():
        launcher.note = "file not found; using ENV/defaults" if explicit_path else "auto-load path not present"
        if explicit_path:
            launcher.warnings.append(f"SERVER_LAUNCHER_JSON: file not found: {path}; using ENV/defaults.")
        return launcher
    if not path.is_file():
        launcher.note = "not a file; using ENV/defaults"
        launcher.warnings.append(f"SERVER_LAUNCHER_JSON: not a file: {path}; using ENV/defaults.")
        return launcher

    try:
        document = _read_json(path)
    except Exception as exc:
        launcher.note = "invalid JSON; using ENV/defaults"
        launcher.warnings.append(f"SERVER_LAUNCHER_JSON: invalid JSON in {path}: {exc}; using ENV/defaults.")
        return launcher

    if not isinstance(document, dict):
        launcher.note = "invalid shape; using ENV/defaults"
        launcher.warnings.append(f"SERVER_LAUNCHER_JSON: root must be an object in {path}; using ENV/defaults.")
        return launcher

    launcher.loaded = True
    launcher.note = "loaded"
    warn_unsupported_launcher_fields(launcher, document)

    server = document.get("Server")
    if isinstance(server, dict):
        mapping = {
            "SelectedServerTypeValue": "SERVER_TYPE",
            "SelectedTuningTypeValue": "SERVER_TUNING_TYPE",
            "ServerName": "SERVER_NAME",
            "MaxPlayers": "SERVER_MAX_PLAYERS",
            "TcpPort": "SERVER_TCP_PORT",
            "UdpPort": "SERVER_UDP_PORT",
            "HttpPort": "SERVER_HTTP_PORT",
            "IsCycleEnabled": "SERVER_CYCLE_ENABLED",
            "DriverPassword": "SERVER_DRIVER_PASSWORD",
            "SpectatorPassword": "SERVER_SPECTATOR_PASSWORD",
            "AdminPassword": "SERVER_ADMIN_PASSWORD",
            "EntryListUrl": "SERVER_ENTRY_LIST_URL",
            "ResultsPostUrl": "SERVER_RESULTS_POST_URL",
            "EntryListPath": "SERVER_ENTRY_LIST_PATH",
            "ResultsPath": "SERVER_RESULTS_PATH",
            "IsLocalServer": "SERVER_LOCAL",
            "ExtraParameters": "SERVER_EXTRA_PARAMETERS",
        }
        for source_key, target_key in mapping.items():
            append_if_present(launcher.values, target_key, server, source_key)

    event = document.get("Event")
    if isinstance(event, dict):
        mapping = {
            "SelectedSessionTypeValue": "EVENT_TYPE",
            "SelectedWeatherTypeValue": "EVENT_WEATHER",
            "SelectedWeatherBehaviorValue": "EVENT_WEATHER_BEHAVIOUR",
            "SelectedWeatherBehaviourValue": "EVENT_WEATHER_BEHAVIOUR",
            "SelectedInitialGripValue": "EVENT_INITIAL_GRIP",
            "SelectedTrackValue": "EVENT_TRACK",
            **{native: "EVENT_ASSIST_" + key.upper() for key, (native, _) in (ASSISTS | ASSIST_PREFERENCES).items()},
        }
        for source_key, target_key in mapping.items():
            append_if_present(launcher.values, target_key, event, source_key)
        if priority == "dashboard" or not any(key in env for key in ("EVENT_CARS", "EVENT_CAR_CATEGORY")):
            map_launcher_cars(launcher, cfg, event)

    sessions = document.get("Sessions")
    map_launcher_sessions(launcher, sessions)
    map_launcher_waiting_for_players(launcher, sessions)
    return launcher


def _normalize_cars(raw) -> list[dict]:
    if isinstance(raw, dict):
        raw = raw.get("cars", [])
    if not isinstance(raw, list):
        return []
    cars: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        internal_name = str(item.get("internal_name") or item.get("name") or "").strip()
        if not internal_name:
            continue
        car = dict(item)
        car["internal_name"] = internal_name
        car["display_name"] = str(item.get("display_name") or internal_name)
        car["is_mod"] = False
        cars.append(car)
    return cars


def _official_cars(bundled: list[dict]) -> list[dict]:
    merged = {car["internal_name"]: dict(car, is_mod=False) for car in bundled}
    order = list(merged)
    install_dir = Path(os.environ.get("ACEVO_SERVER_INSTALL_DIR", "/data/server"))
    try:
        installed = _normalize_cars(_read_json(install_dir / "cars.json"))
    except Exception:
        installed = []
    for car in installed:
        internal_name = car["internal_name"]
        if internal_name not in merged:
            order.append(internal_name)
        merged[internal_name] = {**merged.get(internal_name, {}), **car, "is_mod": False}
    try:
        runtime_names = kspkg.runtime_names_by_preset(install_dir / "content.kspkg")
    except (OSError, kspkg.KspkgError):
        runtime_names = {}
    for internal_name, runtime_name in runtime_names.items():
        if internal_name in merged:
            merged[internal_name]["runtime_name"] = runtime_name
    return [merged[internal_name] for internal_name in order]


@lru_cache(maxsize=1)
def _load_static_config() -> dict:
    scripts_dir = Path(__file__).resolve().parent
    root = scripts_dir.parent / "config"
    runtime = RUNTIME_KEYS
    mappings = {k: normalize_enum_map(v) for k, v in MAPPINGS.items()}

    defaults = _read_json(root / "defaults.json")

    try:
        bundled_cars = _normalize_cars(_read_json(scripts_dir / "mappings" / "cars.json"))
    except Exception:
        bundled_cars = []

    tracks_by_event = {}
    catalogs = {}
    for mode, name in EVENT_CATALOGS.items():
        events = _read_json(scripts_dir / "mappings" / f"events_{name}.json")["events"]
        catalogs[name] = events
        tracks_by_event[mode] = {alias: track for track in events for alias in track_aliases(track)}

    session_defaults = {prefix: defaults.get("sessions", {}).get(prefix.lower(), {}) for prefix in SESSION_PREFIXES}

    session_keys = [f"{p}_{f}" for p in SESSION_PREFIXES for f in SESSION_FIELDS]
    supported_key_order = [*ENV_BASE_KEYS, *runtime["external_runtime_env"].keys(), *session_keys]

    return {
        "server_defaults": defaults.get("server", {}),
        "event_defaults": defaults.get("event", {}),
        "session_defaults": session_defaults,
        "runtime": runtime,
        "mappings": mappings,
        "bundled_cars_data": bundled_cars,
        "tracks_by_event": tracks_by_event,
        "event_catalogs": catalogs,
        "supported_key_order": supported_key_order,
        "supported_keys": set(supported_key_order),
    }


def installed_eifel_limit(install_dir: Path, bundled_limit: int) -> int:
    try:
        events = _read_json(install_dir / "events_freeroam.json")["events"]
    except FileNotFoundError:
        return 24 if (install_dir / "AssettoCorsaEVOServer.exe").is_file() else bundled_limit
    except (OSError, ValueError, KeyError, TypeError):
        return 24
    if isinstance(events, list):
        for event in events:
            if isinstance(event, dict) and event.get("track") == "Eifel" and event.get("layout") == "Freeroam":
                limit = event.get("max_pit_slot")
                if type(limit) is int and limit > 0:
                    return min(limit, bundled_limit)
    return 24


@lru_cache(maxsize=4)
def _random_spawn_available(executable: Path, version: tuple[int, ...]) -> bool:
    # Cache only the launcher capability. The patcher always verifies the files again at launch.
    build = server_patch.BUILDS.get(server_patch.sha256(executable.read_bytes()))
    return bool(build and build.random_spawn)


def freeroam_defaults(install_dir: Path) -> dict:
    executable = install_dir / "AssettoCorsaEVOServer.exe"
    try:
        info = executable.stat()
        enabled = _random_spawn_available(executable, (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
    except FileNotFoundError:
        enabled = True  # Offline preview uses the current launcher.
    except OSError:
        enabled = False
    return {**FREEROAM_DEFAULTS, "spawn": RANDOM_SPAWN if enabled else FREEROAM_DEFAULTS["spawn"]}


def load_config() -> dict:
    """Load static mappings plus the current Steam event limit and car catalogs."""
    cfg = dict(_load_static_config())
    install_dir = Path(os.environ.get("ACEVO_SERVER_INSTALL_DIR", "/data/server"))
    cfg["freeroam_defaults"] = freeroam_defaults(install_dir)
    eifel = cfg["event_catalogs"]["freeroam"][0]
    limit = installed_eifel_limit(install_dir, eifel["max_pit_slot"])
    if limit != eifel["max_pit_slot"]:
        eifel = dict(eifel, max_pit_slot=limit)
        cfg["event_catalogs"] = {**cfg["event_catalogs"], "freeroam": [eifel]}
        cfg["tracks_by_event"] = {**cfg["tracks_by_event"], FREE_ROAM: dict.fromkeys(track_aliases(eifel), eifel)}
    official_cars = _official_cars(cfg["bundled_cars_data"])
    official_ids = {car["internal_name"] for car in official_cars}
    mods_dir = Path(os.environ.get("ACEVO_MODS_DIR", "/data/mods"))
    mod_inventory = kspkg.scan_mods(mods_dir, official_ids)
    cars_data = [dict(car) for car in official_cars]
    car_positions = {car["internal_name"]: index for index, car in enumerate(cars_data)}
    for mod_car in kspkg.mod_car_entries(mod_inventory):
        position = car_positions.get(mod_car["internal_name"])
        if position is None:
            car_positions[mod_car["internal_name"]] = len(cars_data)
            cars_data.append(mod_car)
        else:
            cars_data[position] = mod_car
    cfg.update(
        {
            "official_cars_data": official_cars,
            "mod_inventory": mod_inventory,
            "car_lookup": {normalize_label(item["display_name"]): item["internal_name"] for item in cars_data},
            "cars_data": cars_data,
        }
    )
    return cfg


class EnvState:
    def __init__(
        self,
        env: dict[str, str],
        launcher: LauncherImport,
        sensitive_keys: set[str],
        priority: str = "env",
    ) -> None:
        self.env = env
        self.launcher = launcher
        self.priority = priority
        self.json_values = launcher.values
        self.launcher_car_options = launcher.car_options
        self.launcher_duration_seconds = launcher.duration_seconds
        self.sensitive_keys = sensitive_keys
        self.warnings: list[str] = list(launcher.warnings)
        self.resolved: dict[str, dict] = {}

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def set(self, key: str, value, source: str, note: str = "") -> None:
        if key in self.sensitive_keys and isinstance(value, str):
            value = "***MASKED***" if value else ""
        self.resolved[key] = {"value": value, "source": source, "note": note}

    def source_for(self, key: str) -> str:
        if key in DEPLOYMENT_PORT_KEYS and key in self.env:
            return "env"
        if self.priority == "dashboard" and self.launcher.loaded and key in CAR_FILTER_KEYS:
            return "json" if key == "EVENT_CARS" and key in self.json_values else "default"
        if self.priority == "dashboard" and key in self.json_values:
            return "json"
        if key in self.env:
            return "env"
        if key in self.json_values:
            return "json"
        return "default"

    def has_input(self, key: str) -> bool:
        return key in self.env or key in self.json_values

    def _raw(self, key: str) -> str:
        source = self.source_for(key)
        if source == "env":
            return str(self.env.get(key, ""))
        if source == "json":
            return str(self.json_values.get(key, ""))
        return ""

    def string(self, key: str, default: str, allow_empty: bool = False) -> str:
        raw = self._raw(key)
        source = self.source_for(key)
        if source == "default":
            self.set(key, default, "default")
            return default
        value = raw.strip()
        if not value and not allow_empty:
            self.warn(f"{key}: empty value, using default.")
            self.set(key, default, "fallback", "empty input")
            return default
        self.set(key, value if value or allow_empty else "", source)
        return value

    def integer(self, key: str, default: int) -> int:
        raw = self._raw(key).strip()
        source = self.source_for(key)
        if source == "default" or not raw:
            self.set(key, default, "default")
            return default
        try:
            value = int(float(raw)) if source == "json" else int(raw)
        except (ValueError, OverflowError):
            self.warn(f"{key}: unknown integer '{raw}', using default '{default}'.")
            self.set(key, default, "fallback", f"invalid integer: {raw}")
            return default
        self.set(key, value, source)
        return value

    def integer_in_range(self, key: str, default: int, minimum: int, maximum: int) -> int:
        value = self.integer(key, default)
        if minimum <= value <= maximum:
            return value
        self.warn(f"{key}: integer '{value}' outside {minimum}-{maximum}, using default '{default}'.")
        self.set(key, default, "fallback", f"out of range: {value}")
        return default

    def boolean(self, key: str, default: bool) -> bool:
        raw = self._raw(key).strip().lower()
        source = self.source_for(key)
        if source == "default" or not raw:
            self.set(key, default, "default")
            return default
        if raw in TRUE_VALUES:
            self.set(key, True, source)
            return True
        if raw in FALSE_VALUES:
            self.set(key, False, source)
            return False
        self.warn(f"{key}: unknown boolean '{raw}', using default '{str(default).lower()}'.")
        self.set(key, default, "fallback", f"invalid boolean: {raw}")
        return default

    def enum(self, key: str, mapping: dict[str, str], default: str) -> str:
        raw = self._raw(key).strip()
        source = self.source_for(key)
        if source == "default" or not raw:
            self.set(key, default, "default")
            return default
        if source == "env" and key in STRICT_TOKEN_ENV_KEYS and token_has_whitespace(raw):
            self.warn(f"{key}: spaces are not allowed; use '_' tokens, using default.")
            self.set(key, default, "fallback", f"spaces are not allowed: {raw}")
            return default
        mapped = mapping.get(normalize_label(raw))
        if mapped is None:
            self.warn(f"{key}: unknown value '{raw}', using default.")
            self.set(key, default, "fallback", f"invalid enum: {raw}")
            return default
        self.set(key, mapped, source)
        return mapped


def prepare_state(state: EnvState, cfg: dict) -> None:
    prefixes = tuple(cfg["runtime"]["config_prefixes"])
    for key in sorted(state.env):
        if key not in cfg["supported_keys"] and key.startswith(prefixes):
            state.warn(f"Unknown ENV '{key}' ignored.")

    state.set("SERVER_LAUNCHER_JSON", state.launcher.path, state.launcher.source, state.launcher.note)
    state.string("ACEVO_SERVER_INSTALL_DIR", "/data/server")
    for key, meta in cfg["runtime"]["external_runtime_env"].items():
        state.set(key, state.env.get(key, meta.get("default", "")), "external_runtime", meta.get("note", ""))


def resolve_track(state: EnvState, cfg: dict, event_type: str) -> dict:
    lookup = cfg["tracks_by_event"].get(event_type, {})

    default_track_label = normalize_label(cfg["event_defaults"].get("track", ""))
    fallback = cfg["event_catalogs"]["freeroam"][0] if event_type == FREE_ROAM else lookup.get(default_track_label)

    if fallback is None:
        if event_type == "GameModeType_PRACTICE":
            fallback = parse_track_token("Nurburgring|Touristenfahrten|Touristenfahrten Time Attack|19300", 50)
        else:
            fallback = parse_track_token("Nurburgring|Nordschleife|Nordschleife Race|20832", 22)

    raw = state._raw("EVENT_TRACK").strip()
    source = state.source_for("EVENT_TRACK")
    if not raw:
        state.set("EVENT_TRACK", track_env_token(fallback), "default")
        return fallback

    if source == "env" and token_has_whitespace(raw):
        state.warn(f"EVENT_TRACK: spaces are not allowed; use '_' tokens, using default for event type '{event_type}'.")
        state.set("EVENT_TRACK", track_env_token(fallback), "fallback", f"spaces are not allowed: {raw}")
        return fallback

    track = lookup.get(normalize_label(raw))
    if track is not None:
        state.set("EVENT_TRACK", track_env_token(track), source)
        return track

    if source == "env" and "|" in raw and event_type != FREE_ROAM:
        try:
            custom = parse_track_token(raw, fallback["max_pit_slot"])
            state.set("EVENT_TRACK", track_env_token(custom), source)
            return custom
        except ValueError:
            pass

    state.warn(f"EVENT_TRACK: unknown track '{raw}', using default for event type '{event_type}'.")
    state.set("EVENT_TRACK", track_env_token(fallback), "fallback", f"invalid track: {raw}")
    return fallback


def all_car_names(cfg: dict) -> list[str]:
    return [car["internal_name"] for car in cfg["cars_data"]]


def default_car_names(cfg: dict) -> list[str]:
    return [car["internal_name"] for car in cfg["cars_data"] if not car.get("is_mod")]


def add_unique(target: list[str], seen: set[str], values: list[str]) -> None:
    for value in values:
        if value not in seen:
            seen.add(value)
            target.append(value)


def car_exact_labels(car: dict, token: str) -> set[str]:
    return {
        normalize_label(token),
        normalize_label(car.get("display_name", "")),
        normalize_label(car.get("internal_name", "")),
    }


def car_matches_partial_label(car: dict, token: str, label: str) -> bool:
    display_name = car.get("display_name", "")
    display_label = normalize_label(display_name)
    token_label = normalize_label(token)
    return label in display_label or label in token_label


def matching_cars_for_label(cfg: dict, raw_label: str) -> tuple[list[str], bool]:
    label = normalize_label(raw_label)
    env_tokens = car_env_tokens(cfg["cars_data"])

    exact_matches = [
        car["internal_name"]
        for car in cfg["cars_data"]
        if label in car_exact_labels(car, env_tokens[car["internal_name"]])
    ]
    if exact_matches:
        return exact_matches, False

    partial_matches = [
        car["internal_name"]
        for car in cfg["cars_data"]
        if car_matches_partial_label(car, env_tokens[car["internal_name"]], label)
    ]
    return partial_matches, len(partial_matches) > 1


def resolve_car_filter(
    state: EnvState, cfg: dict, key: str, raw: str, allowed_pool: set[str] | None = None
) -> tuple[list[str], int]:
    if token_has_whitespace(raw):
        state.warn(f"{key}: spaces are not allowed; use '_' tokens, ignoring value.")
        return [], 1

    raw_labels = [item.strip() for item in raw.split(",") if item.strip()]
    if not raw_labels:
        return [], 0

    if any(normalize_label(label) == "all" for label in raw_labels):
        return all_car_names(cfg), 0

    selected: list[str] = []
    seen: set[str] = set()
    invalid = 0

    for raw_label in raw_labels:
        label = normalize_label(raw_label)
        matches, is_ambiguous = matching_cars_for_label(cfg, raw_label)
        if is_ambiguous:
            invalid += 1
            state.warn(f"{key}: ambiguous car token '{label}', ignoring.")
            continue
        if not matches:
            invalid += 1
            state.warn(f"{key}: unknown car '{label}', ignoring.")
            continue
        if allowed_pool is not None:
            matches = [match for match in matches if match in allowed_pool]
            if not matches:
                state.warn(f"{key}: car '{label}' is not in allowed car pool, ignoring.")
                continue
        add_unique(selected, seen, matches)

    return selected, invalid


def category_matches_car(
    car: dict, selected_types: set[int], selected_eras: set[int], selected_engines: set[int]
) -> bool:
    match_type = not selected_types or car.get("property_1") in selected_types
    match_era = not selected_eras or car.get("property_2") in selected_eras
    match_engine = not selected_engines or car.get("property_3") in selected_engines
    return match_type and match_era and match_engine


def resolve_category_filter(state: EnvState, cfg: dict, key: str, raw: str) -> tuple[list[str], int]:
    if token_has_whitespace(raw):
        state.warn(f"{key}: spaces are not allowed; use '_' tokens, ignoring value.")
        return [], 1

    categories = [normalize_label(item) for item in raw.split(",") if item.strip()]
    if not categories:
        return [], 0

    invalid_categories = [category for category in categories if category not in CAR_CATEGORY_NAMES]
    for category in invalid_categories:
        state.warn(f"{key}: unknown category '{category}', ignoring.")

    if "all" in categories:
        return all_car_names(cfg), len(invalid_categories)

    selected_types = {CAR_TYPES_MAP[c] for c in categories if c in CAR_TYPES_MAP}
    selected_eras = {CAR_ERAS_MAP[c] for c in categories if c in CAR_ERAS_MAP}
    selected_engines = {CAR_ENGINES_MAP[c] for c in categories if c in CAR_ENGINES_MAP}

    if not selected_types and not selected_eras and not selected_engines:
        return [], len(invalid_categories)

    selected = [
        car["internal_name"]
        for car in cfg["cars_data"]
        if category_matches_car(car, selected_types, selected_eras, selected_engines)
    ]
    return selected, len(invalid_categories)


def set_filter_state(state: EnvState, key: str, raw: str, invalid_count: int) -> None:
    if not raw.strip():
        state.set(key, "", "default")
        return
    source = state.source_for(key)
    if source == "env" and token_has_whitespace(raw):
        state.set(key, "", "fallback", "spaces are not allowed; use '_' tokens")
        return
    note = "invalid values ignored" if invalid_count else ""
    state.set(key, raw, source, note)


def resolve_cars(state: EnvState, cfg: dict) -> list[str]:
    cars_raw = state._raw("EVENT_CARS").strip()
    category_raw = state._raw("EVENT_CAR_CATEGORY").strip()
    ban_cars_raw = state._raw("EVENT_BAN_CARS").strip()
    ban_category_raw = state._raw("EVENT_BAN_CAR_CATEGORY").strip()

    selected: list[str] = []
    seen: set[str] = set()

    if not cars_raw and not category_raw:
        selected = default_car_names(cfg)
        seen = set(selected)
        state.set("EVENT_CARS", "all", "default", "installed mods require explicit selection")
        state.set("EVENT_CAR_CATEGORY", "all", "default", "installed mods require explicit selection")
    else:
        category_matches, invalid_categories = resolve_category_filter(state, cfg, "EVENT_CAR_CATEGORY", category_raw)
        add_unique(selected, seen, category_matches)
        if category_raw:
            set_filter_state(state, "EVENT_CAR_CATEGORY", category_raw, invalid_categories)

        car_matches, invalid_cars = resolve_car_filter(state, cfg, "EVENT_CARS", cars_raw)
        add_unique(selected, seen, car_matches)
        if cars_raw:
            set_filter_state(state, "EVENT_CARS", cars_raw, invalid_cars)

        if not selected:
            state.warn("EVENT_CARS / EVENT_CAR_CATEGORY: no valid cars found, using all official cars.")
            selected = default_car_names(cfg)
            seen = set(selected)
            state.set("EVENT_CARS", "all", "fallback", "fallback all official cars")
            state.set("EVENT_CAR_CATEGORY", "all", "fallback", "fallback all official cars")

    ban_matches: list[str] = []
    ban_seen: set[str] = set()
    allowed_pool = set(selected)

    category_bans, invalid_ban_categories = resolve_category_filter(
        state, cfg, "EVENT_BAN_CAR_CATEGORY", ban_category_raw
    )
    if ban_category_raw and category_bans and not any(car in allowed_pool for car in category_bans):
        state.warn("EVENT_BAN_CAR_CATEGORY: matched cars are not in allowed car pool, ignoring.")
    add_unique(ban_matches, ban_seen, category_bans)
    set_filter_state(state, "EVENT_BAN_CAR_CATEGORY", ban_category_raw, invalid_ban_categories)

    car_bans, invalid_ban_cars = resolve_car_filter(state, cfg, "EVENT_BAN_CARS", ban_cars_raw, allowed_pool)
    add_unique(ban_matches, ban_seen, car_bans)
    set_filter_state(state, "EVENT_BAN_CARS", ban_cars_raw, invalid_ban_cars)

    if ban_matches:
        banned = set(ban_matches)
        selected = [car for car in selected if car not in banned]

    if not selected:
        state.warn(
            "EVENT_BAN_CARS / EVENT_BAN_CAR_CATEGORY: ban filters removed all allowed cars, using all official cars."
        )
        selected = default_car_names(cfg)
        state.set("EVENT_CARS", "all", "fallback", "fallback all official cars after ban filters")
        state.set("EVENT_CAR_CATEGORY", "all", "fallback", "fallback all official cars after ban filters")

    return selected


def set_conversion_note(state: EnvState, key: str, seconds: int) -> None:
    if key in state.resolved:
        note = f"converted to {seconds} seconds for payload"
        existing = state.resolved[key].get("note", "")
        state.resolved[key]["note"] = f"{existing}; {note}" if existing else note


def race_duration_laps_default(cfg: dict) -> int:
    return int(cfg["session_defaults"]["RACE"].get("duration_laps", 10))


def resolve_sessions(state: EnvState, cfg: dict, event_type: str, race_duration_type: str) -> dict[str, dict]:
    active = ACTIVE_SESSIONS.get(event_type, {"PRACTICE"})
    sessions: dict[str, dict] = {}

    for prefix in SESSION_PREFIXES:
        defaults = cfg["session_defaults"][prefix]
        session: dict[str, object] = {"ACTIVE": prefix in active}
        for field in SESSION_FIELDS:
            key = f"{prefix}_{field}"
            default = defaults.get(field.lower(), DEFAULT_SESSION_DATE.get(field, 0))
            if prefix in active:
                if prefix == "RACE" and field == "DURATION_MINUTES" and race_duration_type == RACE_DURATION_TYPE_LAPS:
                    value = int(default)
                    session[field] = value
                    session["DURATION_SECONDS"] = 0
                    state.set(key, value, "ignored_by_duration_type", "ignored because RACE_DURATION_TYPE=Laps")
                    continue
                if (
                    field == "DURATION_MINUTES"
                    and state.source_for(key) == "json"
                    and prefix in state.launcher_duration_seconds
                ):
                    seconds = state.launcher_duration_seconds[prefix]
                    minutes = seconds / 60
                    session[field] = minutes
                    session["DURATION_SECONDS"] = seconds
                    state.set(key, minutes, "json", f"converted from {seconds} seconds in server_launcher.json")
                    continue
                if field in SESSION_DATE_RANGES:
                    minimum, maximum = SESSION_DATE_RANGES[field]
                    session[field] = state.integer_in_range(key, int(default), minimum, maximum)
                    continue
                value = state.integer(key, int(default))
                session[field] = value
                if field == "DURATION_MINUTES":
                    seconds = value * 60
                    session["DURATION_SECONDS"] = seconds
                    set_conversion_note(state, key, seconds)
                continue
            if field in DEFAULT_SESSION_DATE:
                value = int(default)
            elif field == "TIME_MULTIPLIER":
                value = 1
            else:
                value = 0
            session[field] = value
            if field == "DURATION_MINUTES":
                session["DURATION_SECONDS"] = 0
            state.set(key, value, "ignored_by_event_type", f"ignored because EVENT_TYPE={event_type}")
        sessions[prefix] = session

    return sessions


def session_time(session: dict) -> dict:
    return {
        "year": int(session["YEAR"]),
        "month": int(session["MONTH"]),
        "day": int(session["DAY"]),
        "hour": int(session["HOUR"]),
        "minute": int(session["MINUTE"]),
        "second": 0,
        "time_multiplier": int(session["TIME_MULTIPLIER"]),
    }


def selected_car_payload(state: EnvState, car_name: str) -> dict:
    options = state.launcher_car_options.get(car_name, {})
    use_json_options = state.resolved.get("EVENT_CARS", {}).get("source") == "json"
    return {
        "car_name": car_name,
        "ballast": int(options.get("ballast", 0)) if use_json_options else 0,
        "restrictor": float(options.get("restrictor", 0.0)) if use_json_options else 0.0,
    }


def build_server_doc(state: EnvState, cfg: dict, event_type: str, selected_cars: list[str], track: dict) -> dict:
    defaults = cfg["server_defaults"]

    server_name = state.string("SERVER_NAME", defaults["server_name"])
    server_type = state.enum("SERVER_TYPE", cfg["mappings"]["server_type"], defaults["server_type"])
    tuning_type = state.enum("SERVER_TUNING_TYPE", cfg["mappings"]["tuning_type"], defaults["tuning_type"])
    max_players = state.integer("SERVER_MAX_PLAYERS", int(defaults["max_players"]))
    track_max_players = int(track.get("max_pit_slot") or max_players)
    if track_max_players > 0 and max_players > track_max_players:
        state.warn(
            f"SERVER_MAX_PLAYERS: {max_players} exceeds track maximum {track_max_players}, "
            f"downscaled to {track_max_players}."
        )
        state.set(
            "SERVER_MAX_PLAYERS",
            track_max_players,
            "fallback",
            f"downscaled from {max_players}; track maximum {track_max_players}",
        )
        max_players = track_max_players
    tcp_port = state.integer("SERVER_TCP_PORT", int(defaults["tcp_port"]))
    udp_port = state.integer("SERVER_UDP_PORT", int(defaults["udp_port"]))
    http_port = state.integer("SERVER_HTTP_PORT", int(defaults["http_port"]))
    entry_list_url = state.string("SERVER_ENTRY_LIST_URL", "", allow_empty=True)
    results_post_url = state.string("SERVER_RESULTS_POST_URL", "", allow_empty=True)

    document = {
        "server_tcp_listener_port": tcp_port,
        "server_udp_listener_port": udp_port,
        "server_tcp_internal_port": tcp_port,
        "server_udp_internal_port": udp_port,
        "server_http_port": http_port,
        "server_name": server_name,
        "max_players": max_players,
        "cycle": state.boolean("SERVER_CYCLE_ENABLED", bool(defaults["cycle_enabled"])),
        "allowed_cars_list_full": [selected_car_payload(state, car_name) for car_name in selected_cars],
        "driver_password": state.string("SERVER_DRIVER_PASSWORD", defaults["driver_password"], allow_empty=True),
        "spectator_password": state.string(
            "SERVER_SPECTATOR_PASSWORD",
            defaults["spectator_password"],
            allow_empty=True,
        ),
        "admin_password": state.string("SERVER_ADMIN_PASSWORD", defaults["admin_password"], allow_empty=True),
        "type": server_type,
        "tuning_type": tuning_type,
        "entry_list_path": state.string("SERVER_ENTRY_LIST_PATH", "", allow_empty=True),
        "results_path": state.string("SERVER_RESULTS_PATH", "", allow_empty=True),
    }
    if entry_list_url:
        document["entry_list_server_url"] = entry_list_url
    if results_post_url:
        document["results_post_url"] = results_post_url
    return document


def add_mandatory_pitstop_config(
    state: EnvState,
    cfg: dict,
    sessions: dict[str, dict],
    event_type: str,
    race_duration_type: str,
    game: dict[str, object],
) -> None:
    defaults = cfg["session_defaults"]["RACE"]
    enabled = state.boolean(
        "RACE_MANDATORY_PITSTOP_ENABLED",
        bool(defaults.get("mandatory_pitstop_enabled", False)),
    )
    window = state.integer(
        "RACE_MANDATORY_PITSTOP_WINDOW_SECONDS",
        int(defaults.get("mandatory_pitstop_window_seconds", 600)),
    )
    requires_refuelling = state.boolean(
        "RACE_MANDATORY_PITSTOP_REFUEL",
        bool(defaults.get("mandatory_pitstop_refuel", True)),
    )
    requires_tyre_change = state.boolean(
        "RACE_MANDATORY_PITSTOP_TYRE_CHANGE",
        bool(defaults.get("mandatory_pitstop_tyre_change", True)),
    )

    race_seconds = int(sessions["RACE"]["DURATION_SECONDS"])
    eligible = (
        event_type == "GameModeType_RACE_WEEKEND"
        and race_duration_type == RACE_DURATION_TYPE_TIME
        and race_seconds > MANDATORY_PITSTOP_MIN_RACE_SECONDS
    )
    if not eligible:
        if enabled:
            state.warn(
                "RACE_MANDATORY_PITSTOP_ENABLED: mandatory pitstops require a Race Weekend timed race "
                "longer than 1200 seconds; disabling."
            )
            state.set(
                "RACE_MANDATORY_PITSTOP_ENABLED",
                False,
                "fallback",
                "requires Race Weekend, Time mode, and race duration above 1200 seconds",
            )
        return
    if not enabled:
        return

    bounded_window = min(max(window, 1), race_seconds)
    if bounded_window != window:
        state.warn(f"RACE_MANDATORY_PITSTOP_WINDOW_SECONDS: {window} outside 1-{race_seconds}; using {bounded_window}.")
        state.set(
            "RACE_MANDATORY_PITSTOP_WINDOW_SECONDS",
            bounded_window,
            "fallback",
            f"clamped to 1-{race_seconds}",
        )

    game["mandatory_pit_stop"] = True
    game["pit_window"] = bounded_window
    game["requires_refuelling"] = requires_refuelling
    game["requires_tyre_change"] = requires_tyre_change


def build_freeroam_config(state: EnvState, cfg: dict, track: dict) -> dict:
    parks = {p["name"]: i for i, p in enumerate(track["spawns"])}
    default = cfg["freeroam_defaults"]["spawn"]
    if default == RANDOM_SPAWN:
        parks[RANDOM_SPAWN] = -1
    park = state.enum("FREEROAM_SPAWN", normalize_enum_map({p: p for p in parks}), default)
    clock = {
        key: state.integer_in_range("FREEROAM_" + key, DEFAULT_SESSION_DATE[key], *bounds)
        for key, bounds in SESSION_DATE_RANGES.items()
    }
    for key, default, low, high in (("HOUR", 16, 0, 23), ("MINUTE", 0, 0, 59), ("TIME_MULTIPLIER", 1, 1, 48)):
        clock[key] = state.integer_in_range("FREEROAM_" + key, default, low, high)
    return {
        "freeroam_time_of_day": session_time(clock),
        "freeroam_spawn_park": parks[park],
        "freeroam_traffic_mode": state.enum(
            "FREEROAM_TRAFFIC_MODE", cfg["mappings"]["traffic_mode"], "FreeRoamTrafficMode_Standard"
        ),
        "freeroam_traffic_quantity": state.enum(
            "FREEROAM_TRAFFIC_QUANTITY", cfg["mappings"]["traffic_quantity"], "FreeRoamTrafficQuantity_Medium"
        ),
        "freeroam_enable_traffic_collisions": state.boolean("FREEROAM_ENABLE_TRAFFIC_COLLISIONS", True),
    }


def ignition_setting(value: str) -> str:
    return {"RacingSetting_ON": "RacingSetting_OFF", "RacingSetting_OFF": "RacingSetting_ON"}.get(value, value)


def build_assists(state: EnvState, cfg: dict) -> dict:
    preset = {"type": "AssistPresetListType_CUSTOM"}
    for key, (_, wire) in ASSISTS.items():
        setting = state.enum("EVENT_ASSIST_" + key.upper(), cfg["mappings"]["assist"], "RacingSetting_FREE")
        preset[wire] = ignition_setting(setting) if wire == "manual_ignition" else setting
    bypass = state.boolean("EVENT_ASSIST_STABILITY_CONTROL_BYPASS", True)
    stability = state.integer_in_range("EVENT_ASSIST_STABILITY_CONTROL", 0, 0, 100) / 100
    state.boolean("EVENT_ASSIST_DAMAGE_RATE_BYPASS", True)
    damage = state.integer_in_range("EVENT_ASSIST_DAMAGE_RATE", 100, 0, 100)
    preset.update(
        stability_control_min=0 if bypass else stability,
        stability_control_max=1 if bypass else stability,
        stability_control=0 if bypass else stability,
        damage_rate=damage / 100 - 1,
    )
    return preset


def build_game_config(
    state: EnvState, cfg: dict, sessions: dict[str, dict], event_type: str, race_duration_type: str, track: dict
) -> dict:
    if event_type == FREE_ROAM:
        return build_freeroam_config(state, cfg, track)
    game: dict[str, object] = {}
    for prefix, name in SESSION_NAMES.items():
        session = sessions[prefix]
        if not session["ACTIVE"]:
            continue
        game[f"{name}_duration"] = int(session["DURATION_SECONDS"])
        game[f"{name}_time_of_day"] = session_time(session)
        game[f"{name}_overtime_waiting_next_session"] = int(session["OVERTIME_WAITING_NEXT_SESSION_SECONDS"])
        game[f"{name}_max_wait_to_box"] = int(session["MAX_WAIT_TO_BOX_SECONDS"])

    if event_type != RACE_WEEKEND:
        add_mandatory_pitstop_config(state, cfg, sessions, event_type, race_duration_type, game)
        return game
    start = state.enum("RACE_START_MODE", cfg["mappings"]["start_mode"], "Standing_Grid")
    if start != "Standing_Grid" and not track.get("is_rolling_start_allowed"):
        state.warn("RACE_START_MODE: rolling starts are unavailable on this layout; using Standing Grid.")
        start = "Standing_Grid"
        state.set("RACE_START_MODE", start, "fallback", "layout does not allow rolling starts")
    game["race_start_mode"] = start
    game["race_duration_type"] = race_duration_type
    race_laps_default = race_duration_laps_default(cfg)
    if not sessions["RACE"]["ACTIVE"]:
        state.set("RACE_DURATION_LAPS", 0, "ignored_by_event_type", f"ignored because EVENT_TYPE={event_type}")
    elif race_duration_type == RACE_DURATION_TYPE_LAPS:
        game["race_duration"] = state.integer("RACE_DURATION_LAPS", race_laps_default)
    else:
        state.set(
            "RACE_DURATION_LAPS",
            race_laps_default,
            "ignored_by_duration_type",
            "ignored because RACE_DURATION_TYPE=Time",
        )
    defaults = cfg["session_defaults"]["RACE"]
    min_waiting = state.integer(
        "RACE_MIN_WAITING_FOR_PLAYERS_SECONDS", int(defaults.get("min_waiting_for_players_seconds", 60))
    )
    max_waiting = state.integer(
        "RACE_MAX_WAITING_FOR_PLAYERS_SECONDS", int(defaults.get("max_waiting_for_players_seconds", 60))
    )
    if max_waiting < min_waiting:
        state.warn(
            "RACE_MAX_WAITING_FOR_PLAYERS_SECONDS: "
            f"{max_waiting} is smaller than RACE_MIN_WAITING_FOR_PLAYERS_SECONDS {min_waiting}; using {min_waiting}."
        )
        max_waiting = min_waiting
        state.set(
            "RACE_MAX_WAITING_FOR_PLAYERS_SECONDS",
            max_waiting,
            "fallback",
            f"clamped to RACE_MIN_WAITING_FOR_PLAYERS_SECONDS={min_waiting}",
        )
    game["min_waiting_for_players"] = min_waiting
    game["max_waiting_for_players"] = max_waiting
    add_mandatory_pitstop_config(state, cfg, sessions, event_type, race_duration_type, game)
    return game


def build_season_doc(
    state: EnvState, cfg: dict, event_type: str, track: dict, sessions: dict[str, dict], race_duration_type: str
) -> dict:
    defaults = cfg["event_defaults"]
    mappings = cfg["mappings"]
    event = {
        "track": str(track["track"]),
        "layout": str(track["layout"]),
        "event_name": str(track["event_name"]),
        "track_length": str(track["track_length"]),
    }
    weather_options = mappings["weather"]
    if event_type == FREE_ROAM:
        weather_options = {key: value for key, value in weather_options.items() if value != MAPPINGS["weather"]["damp"]}
    return {
        "game_type": event_type,
        "game_config": build_game_config(state, cfg, sessions, event_type, race_duration_type, track),
        "asssist_preset": build_assists(state, cfg),
        "event": event,
        "weather_type": state.enum("EVENT_WEATHER", weather_options, defaults["weather"]),
        "weather_behaviour": state.enum(
            "EVENT_WEATHER_BEHAVIOUR",
            mappings["weather_behaviour"],
            defaults["weather_behaviour"],
        ),
        "initial_grip": state.enum("EVENT_INITIAL_GRIP", mappings["initial_grip"], defaults["initial_grip"]),
        "export_json": False,
    }


def build_report(cfg: dict, state: EnvState, server_doc: dict, season_doc: dict) -> dict:
    resolved_env = [
        {"key": key, **state.resolved.get(key, {"value": "", "source": "unresolved", "note": ""})}
        for key in cfg["supported_key_order"]
    ]
    game = season_doc["game_config"]
    event = season_doc["event"]

    return {
        "config_priority": state.priority,
        "resolved_env": resolved_env,
        "warnings": list(state.warnings),
        "server_summary": {
            "server_name": server_doc["server_name"],
            "ports": {
                "tcp": server_doc["server_tcp_listener_port"],
                "udp": server_doc["server_udp_listener_port"],
                "http": server_doc["server_http_port"],
            },
            "max_players": server_doc["max_players"],
            "cycle": server_doc["cycle"],
            "launch_path": {
                "GameModeType_PRACTICE": "content\\\\data\\\\practice.seasondefinition",
                "GameModeType_RACE_WEEKEND": "content\\\\data\\\\race_weekend.seasondefinition",
            }.get(season_doc["game_type"], ""),
            "car_count": len(server_doc["allowed_cars_list_full"]),
        },
        "season_summary": {
            "game_type": season_doc["game_type"],
            "track": track_token(event),
            "weather": season_doc["weather_type"],
            "weather_behaviour": season_doc["weather_behaviour"],
            "initial_grip": season_doc["initial_grip"],
            "freeroam": game if season_doc["game_type"] == FREE_ROAM else {},
            "race_start_mode": game.get("race_start_mode"),
            "durations": {
                name: game[f"{name}_duration"] for name in SESSION_NAMES.values() if f"{name}_duration" in game
            },
        },
    }


def resolve_launch_options(state: EnvState) -> dict:
    local = state.boolean("SERVER_LOCAL", False)
    extra = state.string("SERVER_EXTRA_PARAMETERS", "", allow_empty=True)
    try:
        extra_args = shlex.split(extra)
        if any(
            "\x00" in arg or arg.lower().split("=")[0] in {"-serverconfig", "-seasondefinition"} for arg in extra_args
        ):
            raise ValueError("reserved option or invalid argument")
    except ValueError:
        state.warn(
            "SERVER_EXTRA_PARAMETERS: invalid quoting, reserved option or invalid argument; ignoring extra parameters."
        )
        state.set("SERVER_EXTRA_PARAMETERS", "", "fallback", "invalid argument list")
        extra_args = []
    return {"local": local, "extra_parameters": extra, "argv": (["-no_lobby"] if local else []) + extra_args}


def build_documents_with_report(
    env: dict[str, str], config_priority: str | None = None, *, launch_options: dict | None = None
) -> tuple[dict, dict, list[str], dict]:
    cfg = load_config()
    if config_priority in CONFIG_PRIORITIES:
        requested_priority, priority_note = config_priority, "explicit call override"
    else:
        requested_priority, priority_note = requested_config_priority(env)
    launcher = load_server_launcher_json(env, cfg, requested_priority)
    effective_priority = requested_priority if requested_priority != "dashboard" or launcher.loaded else "env"
    state = EnvState(env, launcher, set(cfg["runtime"]["sensitive_env_keys"]), effective_priority)
    if priority_note.startswith("invalid"):
        state.warn(f"Configuration priority: {priority_note}.")
    if requested_priority == "dashboard" and effective_priority == "env":
        state.warn("Configuration priority: Dashboard config is unavailable; using ENV priority.")
    prepare_state(state, cfg)

    event_type = state.enum("EVENT_TYPE", cfg["mappings"]["event_type"], cfg["event_defaults"]["type"])
    race_duration_type = state.enum("RACE_DURATION_TYPE", cfg["mappings"]["duration_type"], RACE_DURATION_TYPE_TIME)
    sessions = resolve_sessions(state, cfg, event_type, race_duration_type)
    selected_cars = resolve_cars(state, cfg)
    track = resolve_track(state, cfg, event_type)

    server_doc = build_server_doc(state, cfg, event_type, selected_cars, track)
    season_doc = build_season_doc(state, cfg, event_type, track, sessions, race_duration_type)
    options = resolve_launch_options(state)
    if launch_options is not None:
        launch_options.update(options)
    for key in cfg["supported_key_order"]:
        prefix = key.split("_", 1)[0]
        if (prefix == "FREEROAM" and event_type != FREE_ROAM) or (
            prefix in SESSION_PREFIXES and prefix not in ACTIVE_SESSIONS[event_type]
        ):
            if state.resolved.get(key, {}).get("source") != "fallback":
                state.set(key, None, "ignored_by_event_type", f"ignored because EVENT_TYPE={event_type}")
    report = build_report(cfg, state, server_doc, season_doc)
    return server_doc, season_doc, state.warnings, report


def build_documents(env: dict[str, str]) -> tuple[dict, dict, list[str]]:
    return build_documents_with_report(env)[:3]


def encode_payload(document: dict) -> str:
    # AC EVO intermittently exits while reading some Huffman-coded
    # payloads. Stored DEFLATE blocks keep the standard zlib envelope while
    # avoiding that data-dependent native decoder path.
    encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
    compressed = zlib.compress(encoded, level=0)
    return base64.b64encode(struct.pack(">I", len(encoded)) + compressed).decode("ascii")


def decode_payload(payload: str) -> dict:
    raw = base64.b64decode(payload)
    if len(raw) < 4:
        raise ValueError("Payload shorter than length prefix.")
    compressed = raw[4:]
    decoded = zlib.decompress(compressed)
    expected_uncompressed = struct.unpack(">I", raw[:4])[0]
    if expected_uncompressed == len(decoded):
        return json.loads(decoded.decode("utf-8"))

    expected_legacy_compressed = struct.unpack("<I", raw[:4])[0]
    if expected_legacy_compressed == len(compressed):
        return json.loads(decoded.decode("utf-8"))

    raise ValueError(
        "Length prefix mismatch: "
        f"0.9 expected {expected_uncompressed} uncompressed bytes, got {len(decoded)}; "
        f"legacy expected {expected_legacy_compressed} compressed bytes, got {len(compressed)}."
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Generate AC EVO launch payloads from ENV values.")
    parser.add_argument("--server-out", default="/tmp/acevo-serverconfig.b64")
    parser.add_argument("--season-out", default="/tmp/acevo-seasondefinition.b64")
    parser.add_argument("--report-out", default="/tmp/acevo-resolved-env.json")
    parser.add_argument("--arguments-out", help="Write additional process arguments as NUL-separated UTF-8")
    parser.add_argument("--print-json", action="store_true")
    parser.add_argument("--print-report", action="store_true")
    args = parser.parse_args(argv)
    options = {}
    server_doc, season_doc, warnings, report = build_documents_with_report(dict(os.environ), launch_options=options)
    results = os.environ.get("_ACEVO_PRACTICE_RESULTS")
    if results and season_doc["game_type"] == "GameModeType_PRACTICE" and not server_doc["results_path"]:
        # Proton maps the Linux filesystem to Z:. The native server concatenates
        # the filename directly, so the trailing slash is required.
        server_doc["results_path"] = "Z:" + Path(results).as_posix().rstrip("/") + "/"
    if args.arguments_out:
        Path(args.arguments_out).write_bytes(b"".join(arg.encode() + b"\0" for arg in options["argv"]))

    for warning in warnings:
        print(f"WARN: {warning}", file=sys.stderr)

    Path(args.server_out).write_text(encode_payload(server_doc), encoding="utf-8")
    Path(args.season_out).write_text(encode_payload(season_doc), encoding="utf-8")
    if args.report_out:
        Path(args.report_out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.print_json:
        print(json.dumps(server_doc, indent=2))
        print(json.dumps(season_doc, indent=2))
    if args.print_report:
        print(json.dumps(report, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
