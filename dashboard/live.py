"""Thread-safe live driver state reconstructed from dedicated-server output.

The server does not expose driver timing through a documented API. Its log does,
so ``server_control`` feeds each output line here once as it is written. Unknown
lines are ignored: a game update may reduce available data, but must never affect
the server process.
"""

from __future__ import annotations

import re
import threading

from . import assignments as events

_LAP_TIME = re.compile(r"^(\d+):(\d+)\.(\d+)$")

_lock = threading.Lock()
_drivers: dict[str, dict] = {}
_owners: dict[str, int] = {}
_conflicts: set[str] = set()
_players = 0
_generation = 0


def lap_to_ms(value: str) -> int | None:
    match = _LAP_TIME.match((value or "").strip())
    if not match:
        return None
    minutes, seconds, millis = (int(part) for part in match.groups())
    return minutes * 60000 + seconds * 1000 + millis


def _entry(car_id: str) -> dict:
    return _drivers.setdefault(
        events.key(car_id),
        {
            "car_id": car_id,
            "name": "",
            "car": "",
            "number": None,
            "laps": 0,
            "last_lap_ms": None,
            "last_lap_valid": None,
            "best_lap_ms": None,
        },
    )


def _assignment(car_id, player, *, model_only=False):
    """Keep transient comparisons private. Ignore a late model for a different driver."""
    key = events.key(car_id)
    if player:
        owner = hash(player)
        if key in _owners and _owners[key] != owner:
            if model_only:
                return None
            _drivers.pop(key, None)
            _conflicts.discard(key)
        _owners[key] = owner
    return _entry(car_id)


def _model(car_id, player, model):
    driver = _assignment(car_id, player, model_only=True)
    if driver is None:
        return
    key = events.key(car_id)
    if driver["car"] and driver["car"] != model:
        _conflicts.add(key)
    driver["car"] = "" if key in _conflicts else model


def _clear():
    _drivers.clear()
    _owners.clear()
    _conflicts.clear()


def confirm_lap(cid, ms, valid, best, generation=None):
    """Apply the game's Practice verdict only to the matching active lap."""
    with _lock:
        if generation is not None and generation != _generation:
            return
        driver = _drivers.get(cid)
        if not driver or driver["last_lap_ms"] != ms or cid in _conflicts:
            return
        driver["last_lap_valid"] = valid
        if best and (driver["best_lap_ms"] is None or best < driver["best_lap_ms"]):
            driver["best_lap_ms"] = best


def consume_line(line: bytes | str, generation: int | None = None, *, practice=False) -> None:
    """Consume one complete server-output line without retaining personal IDs."""
    if isinstance(line, bytes):
        line = line.decode("utf-8", errors="replace")
    if not isinstance(line, str):
        return

    global _players
    with _lock:
        if generation is not None and generation != _generation:
            return
        line = line.rstrip("\r\n")
        if line.endswith(
            ("[server] [info] Season Definition", "[server] [info] Restart Season")
        ) or events.session_start(line.partition("[gameplay] [info] ")[2]):
            _clear()
            _players = 0
        elif (hit := events.CONNECT.search(line)) is not None:
            _assignment(hit[1], hit[3])["name"] = hit[2].strip()
            _players = max(_players, sum(bool(driver["name"]) for driver in _drivers.values()))
        elif hit := events.VEHICLE.fullmatch(line.partition("[server] [info] ")[2]):
            _model(hit[1], hit[3], hit[2])
        elif hit := events.MODEL.search(line):
            _model(hit[3], hit[1], hit[2])
        elif (hit := events.ASSIGNED.search(line)) is not None:
            driver = _assignment(hit[1], hit[4])
            driver["number"] = int(hit.group(2))
            if hit.group(3) and not driver["name"]:
                driver["name"] = hit.group(3).strip()
                _players = max(_players, sum(bool(d["name"]) for d in _drivers.values()))
        elif (hit := events.LAP.search(line)) is not None:
            lap_ms = lap_to_ms(hit.group(2))
            if lap_ms is not None:
                driver = _entry(hit.group(1))
                driver["laps"] += 1
                driver["last_lap_ms"] = lap_ms
                driver["last_lap_valid"] = None
                if not practice and (driver["best_lap_ms"] is None or lap_ms < driver["best_lap_ms"]):
                    driver["best_lap_ms"] = lap_ms
        elif (hit := events.LEFT.search(line) or events.DISCONNECT.search(line)) is not None:
            _drivers.pop(events.key(hit.group(1)), None)
            _owners.pop(events.key(hit[1]), None)
            _conflicts.discard(events.key(hit[1]))
            _players = min(_players, len(_drivers))
        elif (hit := events.PLAYERS.search(line)) is not None:
            _players = int(hit.group(1))
            if _players == 0:
                _clear()


def reset() -> int:
    """Clear state and return a token for the next server-output stream."""
    global _generation, _players
    with _lock:
        _clear()
        _players = 0
        _generation += 1
        return _generation


def snapshot() -> dict:
    with _lock:
        # A vehicle event can precede its driver. Keep it private until assigned.
        drivers = [dict(driver) for driver in _drivers.values() if driver["name"] or driver["laps"]]
        players = _players
    drivers.sort(key=lambda driver: (driver["best_lap_ms"] is None, driver["best_lap_ms"] or 0, driver["name"]))
    return {"players": players, "drivers": drivers}
