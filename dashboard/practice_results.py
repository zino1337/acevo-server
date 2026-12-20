"""Resolve confirmed Practice bests against a private, per-process native results directory."""

from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import threading
import time

from . import metadata

# A participant may leave hours before the game writes the session export.
# Start the grace period only after the server announces a session boundary.
_EXPORT_GRACE_SECONDS = 60


def _guid(value):
    """JSON uses decimal strings for unsigned 64-bit halves. Log IDs are hex."""
    parts = [str(value[k]) for k in ("a", "b")]
    if any(not v.isascii() or not v.isdecimal() or len(v) > 20 or int(v) >= 1 << 64 for v in parts):
        raise ValueError("invalid result ID")
    return "".join(f"{int(v):016x}" for v in parts)


def model_lookup(cars):
    presets = {}
    labels = defaultdict(set)
    for car in cars:
        model = car.get("runtime_name") or car["internal_name"]
        presets[car["internal_name"]] = model
        label = car["display_name"].strip().casefold()
        for name in (label, label.partition(" - ")[0]):
            if name:
                labels[name].add(model)

    def lookup(car):
        preset = car.get("model_mechanical_preset")
        matches = labels.get(car.get("model_displayname", "").strip().casefold(), set())
        if preset:
            model = presets.get(preset)
            return model if not matches or model in matches else None
        return next(iter(matches)) if len(matches) == 1 else None

    return lookup


def _standings(result):
    """Only the three parallel standings arrays share a position. Join laps by GUIDs."""
    cars, drivers, times = (result.get(k) for k in ("car_standings", "driver_standings", "time_standings"))
    if not all(isinstance(items, list) for items in (cars, drivers, times)) or not len(cars) == len(drivers) == len(
        times
    ):
        return {}
    bests = {}
    for car, driver, ms in zip(cars, drivers, times):
        if type(ms) is not int or not 0 <= ms < 1 << 63:
            return {}
        key = _guid(car["car_id"]), _guid(driver)
        if key in bests:
            return {}
        bests[key] = ms
    return bests


def confirmed_models(result, lookup, *, require_standing=False):
    """Only return links backed by the same car, player and lap."""
    if result.get("session_type") != "Practice" or result.get("is_completed") is not True:
        return {}
    layout = (result["track_name"], result["track_layout_name"])
    drivers = {_guid(d["guid"]): d["player_id"] for d in result["drivers"]}
    cars = {_guid(c["car_id"]): lookup(c) for c in result["cars"]}
    if len(drivers) != len(result["drivers"]) or len(cars) != len(result["cars"]):
        return {}
    bests = _standings(result) if require_standing else {}
    links = {}
    for lap in result["laps"]:
        cid = _guid(lap["car_key"])
        driver = _guid(lap["driver_key"])
        player = drivers.get(driver)
        if require_standing and (lap.get("flags") != 2 or not lap["time"] or bests.get((cid, driver)) != lap["time"]):
            continue
        if player and cars.get(cid) and type(lap["time"]) is int:
            links[(*layout, cid, player, lap["time"])] = cars[cid]
    return links


@dataclass
class _Pending:
    nick: str
    confirmed_ms: int | None
    model: str | None
    candidates: frozenset[int]
    deadline: float | None = None


class PracticeResults:
    """Consume native exports outside the stdout reader. Never scan an operator's directory."""

    def __init__(self, directory, submit):
        self.directory = Path(directory)
        self.submit = submit
        self.lock = threading.Lock()
        self.pending = {}
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="practice-results", daemon=True)
        self.warned = False

    def defer(self, layout, cid, player, nick, *, confirmed_ms=None, model=None, candidates=frozenset()):
        key = (*layout, cid, player)
        with self.lock:
            if key not in self.pending and len(self.pending) >= 512:
                self.pending.pop(next(iter(self.pending)))
                self._warn()
            self.pending[key] = _Pending(nick, confirmed_ms, model, candidates)

    def end_session(self):
        deadline = time.monotonic() + _EXPORT_GRACE_SECONDS
        with self.lock:
            for entry in self.pending.values():
                if entry.deadline is None:
                    entry.deadline = deadline

    def _warn(self):
        if not self.warned:
            print("WARNING: Practice leaderboard: unresolved native result.", file=sys.stderr)
            self.warned = True

    def collect(self, lookup, *, final=False):
        now = time.monotonic()
        with self.lock:
            for key, entry in list(self.pending.items()):
                if entry.deadline is not None and entry.deadline <= now:
                    del self.pending[key]
                    if entry.confirmed_ms is not None:
                        self._warn()
        for path in self.directory.glob("results_*.json"):
            try:
                # The game may still be writing a result as the session changes.
                age = time.time() - path.stat().st_mtime
                if not final and age < 1:
                    continue
                if path.is_symlink() or path.stat().st_size > 16 * 1024 * 1024:
                    self._warn()
                    continue
                result = json.loads(path.read_bytes())
                links = confirmed_models(result, lookup)
                bests = None
                unmatched = False
                for key, model in links.items():
                    track, layout, cid, player, lap = key
                    assignment = (track, layout, cid, player)
                    with self.lock:
                        entry = self.pending.get(assignment)
                    if entry is None:
                        unmatched = True
                        continue
                    if entry.confirmed_ms != lap:
                        if model != entry.model or lap not in entry.candidates:
                            continue
                        if bests is None:
                            bests = confirmed_models(result, lookup, require_standing=True)
                        if key not in bests:
                            continue
                    with self.lock:
                        if self.pending.get(assignment) is not entry:
                            continue
                        del self.pending[assignment]
                    self.submit("best", (track, layout, player, model, entry.nick, lap))
                # The stdout reader can lag behind the game writing a result.
                if final or not unmatched or age > _EXPORT_GRACE_SECONDS:
                    path.unlink()
            except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
                self._warn()

    def _run(self):
        try:
            lookup = model_lookup(metadata.build_metadata()["cars"])
        except (OSError, ValueError, KeyError, TypeError):
            self._warn()
            return
        while not self.stop.wait(1):
            self.collect(lookup)
        self.collect(lookup, final=True)
        if any(entry.confirmed_ms is not None for entry in self.pending.values()):
            self._warn()

    def close(self):
        self.stop.set()
        self.thread.join()
