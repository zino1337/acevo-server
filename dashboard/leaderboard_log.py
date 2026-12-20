"""Read native Practice verdicts from the dedicated server's existing stdout pipe."""

from collections import deque
import json
import re
import sys

from . import assignments as events
from .live import lap_to_ms

_HEADER = re.compile(r"^(?:\[[\d :.\-]+\] )?\[(\w+)\] \[(\w+)\] (.*)$")
_FIELD = re.compile(r"([a-z_]+): (.+)")
_MAX_BLOCK = 2 * 1024 * 1024
_MAX_PENDING = 512
_RECENT_LAPS = 128


def _verdicts(lines):
    """Read protobuf text by field path. Reject a driver's record on broken nesting."""
    path = []
    results = []
    fields = {}
    for line in lines:
        if line.endswith(" {"):
            name = line[:-2]
            if not name.isidentifier() or (not path and name != "lines"):
                return None
            path.append(name)
            if path == ["lines", "car_state", "best_personal_lap"]:
                fields["best_seen"] = True
        elif line == "}" and path:
            path.pop()
            if not path:
                complete = "lap_ms" in fields or not fields.get("best_data")
                # Protobuf text can omit a zero half of a GUID. Require an exact
                # 128-bit assignment match below, never a partial ID lookup.
                a, b = fields.get("a", 0), fields.get("b", 0)
                if complete and (a or b) and fields.get("best_seen"):
                    results.append((f"{a:016x}{b:016x}", fields.get("lap_ms", 0)))
                fields = {}
        else:
            field = _FIELD.fullmatch(line)
            if not path or not field:
                return None
            name, value = field.groups()
            if path == ["lines", "car_id"] and name in ("a", "b"):
                key = name
            elif path == ["lines", "car_state", "best_personal_lap"]:
                if name != "laptime_ms":
                    fields["best_data"] = True
                    continue
                key = "lap_ms"
            else:
                continue
            if key in fields or not value.isascii() or not value.isdecimal() or len(value) > 20:
                return None
            fields[key] = int(value)
            if fields[key] >= 1 << (63 if key == "lap_ms" else 64):
                return None
    return None if path else results


class GameLog:
    def __init__(self, submit):
        self.submit = submit
        self.definition = None
        self.debug = False
        self.block = None
        self.size = 0
        self.layout = None
        self.drivers = {}
        self.models = {}
        self.observed = {}
        self.pending = {}
        self.candidates = {}
        self.conflicts = set()
        self.diagnostics = {}
        self.readable = False
        self.awaiting_verdict = {}
        self.results = None
        self.restart_layout = None

    def _defer(self, cid):
        if not self.results or not self.layout or cid not in self.drivers or cid in self.conflicts:
            return
        nick, player = self.drivers[cid]
        if cid in self.pending:
            # The live verdict is authoritative, only the model is missing.
            self.results.defer(self.layout, cid, player, nick, confirmed_ms=self.pending[cid])
        elif cid in self.candidates and cid in self.models:
            # A raw lap only identifies a possible match for the final standings.
            model = self.models[cid][1]
            best = self.observed.get((player, model), float("inf"))
            times = frozenset(ms for ms in self.candidates[cid] if ms < best)
            if times:
                self.results.defer(self.layout, cid, player, nick, model=model, candidates=times)

    def _clear_assignments(self):
        for cid in self.pending.keys() | self.candidates.keys():
            self._defer(cid)
        self.drivers.clear()
        self.models.clear()
        self.pending.clear()
        self.candidates.clear()
        self.awaiting_verdict.clear()
        self.conflicts.clear()

    def reset_session(self):
        self._clear_assignments()
        if self.results and self.layout:
            self.results.end_session()
        self.layout = None
        self.restart_layout = None
        self.observed.clear()
        self.diagnostics.clear()
        self.readable = False
        self.submit("layout", None)

    def _diagnose(self, reason):
        self.diagnostics[reason] = self.diagnostics.get(reason, 0) + 1
        if self.diagnostics[reason] == 1:
            print(f"WARNING: Practice leaderboard: {reason}.", file=sys.stderr)

    def _remove(self, cid):
        self.drivers.pop(cid, None)
        self.models.pop(cid, None)
        self.pending.pop(cid, None)
        self.candidates.pop(cid, None)
        self.awaiting_verdict.pop(cid, None)
        self.conflicts.discard(cid)

    def _assign(self, cid, name, player):
        previous = self.drivers.get(cid)
        if previous and previous[1] != player:
            self._remove(cid)
        self.drivers[cid] = (name, player)
        self._resolve(cid)

    def _model(self, cid, player, model):
        if cid in self.models and self.models[cid] != (player, model):
            self.conflicts.add(cid)
        self.models[cid] = (player, model)
        self._resolve(cid)

    def _resolve(self, cid):
        driver, car = self.drivers.get(cid), self.models.get(cid)
        if driver and car and driver[1] != car[0]:
            self.conflicts.add(cid)
        if cid in self.conflicts:
            self.pending.pop(cid, None)
            self._diagnose("conflicting assignment")
            return
        if cid not in self.pending or not driver or not car:
            return
        lap_ms = self.pending.pop(cid)
        nickname, player = driver
        model = car[1]
        key = player, model
        if lap_ms < self.observed.get(key, float("inf")):
            self.observed[key] = lap_ms
            self.submit("best", (*self.layout, player, model, nickname, lap_ms))

    def finish(self):
        self._finish_block()
        self.reset_session()
        if self.results:
            self.results.close()

    def _finish_block(self):
        block, self.block = self.block, None
        if not block or not self.layout:
            return
        verdicts = _verdicts(block)
        if verdicts is None:
            self._diagnose("malformed verdict")
            return
        if not verdicts:
            self._diagnose("incomplete verdict")
            return
        for cid, lap_ms in verdicts:
            self.awaiting_verdict.pop(cid, None)
            if not lap_ms:
                # The game emits empty best_personal_lap blocks before a valid lap.
                continue
            self.readable = True
            if cid not in self.drivers and cid not in self.models:
                self._diagnose("missing driver")
                continue
            if cid not in self.pending and len(self.pending) >= _MAX_PENDING:
                self._diagnose("pending assignment limit")
                continue
            self.pending[cid] = min(self.pending.get(cid, lap_ms), lap_ms)
            if cid not in self.drivers:
                self._diagnose("missing driver")
            elif cid not in self.models and not self.results:
                self._diagnose("missing model")
            self._resolve(cid)

    def _season(self, msg):
        if msg == "Season Definition":
            self.reset_session()
            self.definition = []
            self.size = 0
        elif self.definition is not None:
            self.size += len(msg)
            if self.size > _MAX_BLOCK:
                self.definition = None
                return
            self.definition.append(msg)
            if msg != "}":
                return
            lines, self.definition = self.definition, None
            try:
                season = json.loads("\n".join(lines))
                cache = season["season_cache"]
                event = season["event_map"][str(cache["current_event_id"])]
                session = event["session_map"][str(cache["current_session_id"])]
                if season.get("gamemode_type") == "GameModeType_PRACTICE" and session["name"].casefold() == "practice":
                    scene = session["scene"]
                    layout = (scene["track_content_data"]["name"], scene["track_layout_name"])
                    if all(isinstance(part, str) and part for part in layout):
                        self.layout = layout
                        self.submit("layout", layout)
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                return

    def consume(self, raw):
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        header = _HEADER.match(line)
        if not header:
            if self.debug and (not line or line[:1].isspace() or line in ("}", "lines {")):
                if self.block is not None:
                    if not line:
                        self._finish_block()
                    else:
                        if line == "lines {" and self.block:
                            self._finish_block()
                            self.block = []
                        self.size += len(line)
                        if self.size <= _MAX_BLOCK:
                            self.block.append(line.strip())
                            # The native printer indents nested braces. Publish each
                            # complete top-level driver without waiting for more stdout.
                            if line == "}":
                                self._finish_block()
                                self.block = []
                        else:
                            self._diagnose("oversized verdict")
                            self.block = None
                return True
            if self.block:
                self._diagnose("malformed verdict")
            self.block = None
            self.debug = False
            return False

        self._finish_block()
        channel, level, msg = header.groups()
        self.debug = channel == "gameplay" and level in ("debug", "trace")
        if self.debug:
            if msg.startswith("[Leaderboard]:"):
                first = msg.removeprefix("[Leaderboard]:").strip()
                if first in ("", "lines {"):
                    self.block = [first] if first else []
                    self.size = len(msg)
                elif self.layout:
                    self._diagnose("unrecognized verdict")
            return True
        if level != "info":
            return False

        if channel == "server":
            self._season(msg)
            if msg == "Restart Season":
                layout = self.layout
                self.reset_session()
                self.restart_layout = layout
            elif msg.startswith("Start Server "):
                self.submit("name", msg[len("Start Server ") :])
            elif hit := events.CONNECT.fullmatch(msg):
                self._assign(events.key(hit[1]), hit[2], hit[3])
            elif hit := events.ASSIGNED.fullmatch(msg):
                self._assign(events.key(hit[1]), hit[3], hit[4])
            elif hit := events.VEHICLE.fullmatch(msg):
                self._model(events.key(hit[1]), hit[3], hit[2])
            elif hit := events.LEFT.match(msg) or events.DISCONNECT.search(msg):
                cid = events.key(hit[1])
                if cid in self.awaiting_verdict:
                    self._diagnose("no live verdict before disconnect")
                self._defer(cid)
                self._remove(cid)
            elif msg == "Server updated: 0 players":
                self._clear_assignments()
        elif channel == "gameplay":
            if events.session_start(msg):
                layout = self.restart_layout if msg == "TimeAttackRemote Practice created" else None
                self.reset_session()
                if layout:
                    self.layout = layout
                    self.submit("layout", layout)
            elif (hit := events.MODEL.fullmatch(msg)) and hit[1]:
                self._model(events.key(hit[3]), hit[1], hit[2])
            elif self.layout and (hit := events.LAP.match(msg)):
                cid = events.key(hit[1])
                if cid not in self.drivers:
                    self._diagnose("missing driver")
                    return False
                if self.results and cid not in self.conflicts:
                    ms = lap_to_ms(hit[2])
                    if ms and 0 < ms < 1 << 63:
                        self.candidates.setdefault(cid, deque(maxlen=_RECENT_LAPS)).append(ms)
                self.awaiting_verdict[cid] = self.awaiting_verdict.get(cid, 0) + 1
                if self.awaiting_verdict[cid] == 3:
                    self._diagnose("missing verdict after three laps")
        return False
