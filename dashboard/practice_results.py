"""Resolve confirmed Practice bests against a private, per-process native results directory."""

from collections import defaultdict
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


def confirmed_models(result, lookup):
    """Only return links backed by the same car, player and lap. Array order is irrelevant."""
    if result.get("session_type") != "Practice" or result.get("is_completed") is not True:
        return {}
    layout = (result["track_name"], result["track_layout_name"])
    drivers = {_guid(d["guid"]): d["player_id"] for d in result["drivers"]}
    cars = {_guid(c["car_id"]): lookup(c) for c in result["cars"]}
    if len(drivers) != len(result["drivers"]) or len(cars) != len(result["cars"]):
        return {}
    links = {}
    for lap in result["laps"]:
        cid = _guid(lap["car_key"])
        player = drivers.get(_guid(lap["driver_key"]))
        if player and cars.get(cid) and type(lap["time"]) is int:
            links[(*layout, cid, player, lap["time"])] = cars[cid]
    return links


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

    def defer(self, layout, cid, player, nick, lap):
        with self.lock:
            if len(self.pending) >= 512:
                self.pending.pop(next(iter(self.pending)))
                self._warn()
            self.pending[(*layout, cid, player, lap)] = (nick, None)

    def end_session(self):
        deadline = time.monotonic() + _EXPORT_GRACE_SECONDS
        with self.lock:
            for key, (nick, expires) in self.pending.items():
                if expires is None:
                    self.pending[key] = (nick, deadline)

    def _warn(self):
        if not self.warned:
            print("WARNING: Practice leaderboard: unresolved native result.", file=sys.stderr)
            self.warned = True

    def collect(self, lookup, *, final=False):
        now = time.monotonic()
        with self.lock:
            for key, (_, deadline) in list(self.pending.items()):
                if deadline is not None and deadline <= now:
                    del self.pending[key]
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
                links = confirmed_models(json.loads(path.read_bytes()), lookup)
                unmatched = False
                for key, model in links.items():
                    with self.lock:
                        matched = self.pending.pop(key, None)
                    if matched is not None:
                        nick, _ = matched
                        track, layout, _, player, lap = key
                        self.submit("best", (track, layout, player, model, nick, lap))
                    else:
                        unmatched = True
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
        if self.pending:
            self._warn()

    def close(self):
        self.stop.set()
        self.thread.join()
