"""Persist Practice bests in one writer and publish immutable spectator snapshots."""

import hashlib
import json
from os.path import commonprefix
import queue
import re
import sqlite3
import sys
import threading
from concurrent.futures import Future

from . import metadata
from .discord_records import DiscordRecords

_SCHEMA = """
CREATE TABLE IF NOT EXISTS bests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, track TEXT NOT NULL, layout TEXT NOT NULL,
    player_id TEXT NOT NULL, car_model TEXT NOT NULL, nickname TEXT NOT NULL,
    car_name TEXT NOT NULL, is_mod INTEGER NOT NULL, lap_ms INTEGER NOT NULL CHECK(lap_ms > 0),
    UNIQUE(track, layout, player_id, car_model)
)
"""
_UPSERT = """
INSERT INTO bests(track, layout, player_id, car_model, nickname, car_name, is_mod, lap_ms)
VALUES(?,?,?,?,?,?,?,?)
ON CONFLICT(track,layout,player_id,car_model) DO UPDATE SET
    nickname=excluded.nickname,car_name=excluded.car_name,is_mod=excluded.is_mod,lap_ms=excluded.lap_ms
WHERE excluded.lap_ms < bests.lap_ms
"""


class Standings:
    def __init__(self, path, name, moderation):
        self.path = path
        self.name = name
        self.moderation = moderation
        self.layout = None
        self.queue = queue.SimpleQueue()
        self.cars = {}
        self.discord = DiscordRecords()
        self.ready = Future()
        self.thread = threading.Thread(target=self._run, name="leaderboard-writer", daemon=True)
        self.thread.start()
        self.ready.result()

    def submit(self, op, data=None, *, wait=False):
        result = Future() if wait else None
        self.queue.put((op, data, result))
        if result is not None:
            return result.result()

    def close(self):
        self.submit("stop")
        self.thread.join()
        self.discord.close()

    def _car_name(self, model, stored_name=""):
        display = self.cars.get(model, {}).get("display_name")
        for label in (display, stored_name):
            if label and label != model:
                return label.partition(" - ")[0].strip()
        if "_" not in model:
            return model or "Unknown car"
        # A removed or future mod may have only a runtime identifier left.
        words = re.sub(r"_mech_\d+$", "", model.removeprefix("ks_").removeprefix("preset_")).split("_")
        return (
            " ".join(
                word.upper() if any(ch.isdigit() for ch in word) else word[:1].upper() + word[1:]
                for word in words
                if word
            )
            or "Unknown car"
        )

    def _publish(self, db):
        layouts = {self.layout: []} if self.layout else {}
        for track, layout, row_id, nick, model, stored_name, mod, lap in db.execute(
            "SELECT track,layout,id,nickname,car_model,car_name,is_mod,lap_ms FROM bests ORDER BY track,layout,lap_ms,id"
        ):
            car = self._car_name(model, stored_name)
            layouts.setdefault((track, layout), []).append(
                dict(id=row_id, nickname=nick, car=car, is_mod=bool(mod), lap_ms=lap)
            )
        snapshot = dict(
            server_name=self.name,
            moderation=self.moderation,
            current_layout=self.layout,
            layouts=[dict(track=t, layout=l, entries=layouts[t, l]) for t, l in sorted(layouts)],
        )
        body = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).encode()
        self.snapshot = ('"' + hashlib.sha256(body).hexdigest() + '"', body)

    def _apply(self, db, op, data):
        if op == "name":
            changed = self.name != data
            self.name = data
            return changed
        if op == "layout":
            changed = self.layout != data
            self.layout = data
            return changed
        if op == "models":
            cars = metadata.build_metadata()["cars"]
            self.cars = {car["internal_name"]: car for car in cars}
            variants = {}
            for car in cars:
                if car["runtime_name"]:
                    variants.setdefault(car["runtime_name"], []).append(car)
            for runtime, matches in variants.items():
                names = [car["display_name"] for car in matches]
                if len(names) == 1:
                    label = names[0]
                else:
                    bases = {name.split(" - ")[0] for name in names}
                    label = bases.pop() if len(bases) == 1 else commonprefix(names).rstrip(" -–—:")
                self.cars.setdefault(
                    runtime, {"display_name": label or runtime, "is_mod": all(c["is_mod"] for c in matches)}
                )
            return True
        with db:
            if op == "best":
                track, layout, player, model, nick, lap = data
                if not player or not model.strip():
                    return False
                model = self.cars.get(model, {}).get("runtime_name") or model
                car = self.cars.get(model, {})
                cursor = db.execute(
                    _UPSERT,
                    (track, layout, player, model, nick, self._car_name(model), bool(car.get("is_mod")), lap),
                )
            elif op == "remove":
                cursor = db.execute("DELETE FROM bests WHERE id=?", (data,))
            elif op == "reset":
                cursor = db.execute("DELETE FROM bests WHERE track=? AND layout=?", data)
            else:
                raise ValueError(f"Unknown leaderboard operation {op}")
        return bool(cursor.rowcount)

    def _run(self):
        try:
            db = sqlite3.connect(self.path)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(_SCHEMA)
            self.discord.load(db)
            self._apply(db, "models", None)
            self._publish(db)
        except Exception as exc:
            self.ready.set_exception(exc)
            return
        self.ready.set_result(None)
        reported = set()
        try:
            while True:
                op, data, result = self.queue.get()
                if op == "stop":
                    break
                try:
                    if op == "discord":
                        settings = self.discord.configure(db, data)
                        if result is not None:
                            result.set_result(settings)
                        continue
                    url, enabled, first = self.discord.settings
                    announce = False
                    if op == "best" and enabled:
                        previous = db.execute(
                            "SELECT MIN(lap_ms) FROM bests WHERE track=? AND layout=?", data[:2]
                        ).fetchone()[0]
                        announce = first if previous is None else data[-1] < previous
                    changed = self._apply(db, op, data)
                    if changed:
                        self._publish(db)
                        if announce:
                            track, layout, _, model, nick, lap = data
                            self.discord.announce(url, track, layout, nick, self._car_name(model), lap)
                    if op == "layout":
                        reported.clear()
                    elif op == "best" and changed not in reported and data[2] and data[3].strip():
                        outcome = "best saved and published" if changed else "existing best is equal or faster"
                        print(f"Practice leaderboard: {outcome}.", file=sys.stderr)
                        reported.add(changed)
                    if result is not None:
                        result.set_result(None)
                except Exception as exc:
                    print(f"Leaderboard {op} failed: {exc}", file=sys.stderr)
                    if result is not None:
                        result.set_exception(exc)
        finally:
            db.close()
