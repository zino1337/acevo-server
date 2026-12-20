"""Read Practice verdicts and fallback lap lines from the server's existing stdout pipe."""

import json
import re
import sys

from . import assignments as events
from .live import lap_to_ms

_HEADER = re.compile(r"^\[[\d :.\-]+\] \[(\w+)\] \[(\w+)\] (.*)$")
_FIELD = re.compile(r"([a-z_]+): (.+)")
_RECORD_START = re.compile(
    rb"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?\] \[\w+\] \[\w+\] "
    rb"|(?:\[Leaderboard\]:|Leaderboard:) lap \d+ ms for "
)
_RECORD_PREFIX = re.compile(
    rb"^(?:\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?\] \[\w+\] \[\w+\] |(?:\[Leaderboard\]:|Leaderboard:))"
)
_MAX_BLOCK = 2 * 1024 * 1024
_MAX_PENDING = 512


def record_boundary(data):
    """Find where a new log record was concatenated onto an unterminated line."""
    if not _RECORD_PREFIX.match(data):
        return None
    match = _RECORD_START.search(data, 1)
    return match.start() if match else None


def _verdicts(lines):
    """Read protobuf text by field path. Reject the entire message on broken nesting."""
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
        self.live_bests = {}
        self.named_bests = {}
        self.named_laps = 0
        self.conflicts = set()
        self.diagnostics = {}
        self.readable = False
        self.laps = 0
        self.results = None
        self.restart_layout = None

    def _defer(self, cid):
        self._promote_named()
        self._promote(cid)
        # A session export can arrive after disconnect. Keep only the immutable
        # best, never the active assignment, and require a matching native lap.
        if self.results and self.layout and cid in self.pending and cid in self.drivers and cid not in self.conflicts:
            nick, player = self.drivers[cid]
            self.results.defer(self.layout, cid, player, nick, self.pending[cid])

    def _clear_assignments(self):
        for cid in list(self.pending):
            self._defer(cid)
        self._promote_named()
        for cid in list(self.live_bests):
            self._promote(cid)
        self.drivers.clear()
        self.models.clear()
        self.pending.clear()
        self.live_bests.clear()
        self.named_bests.clear()
        self.named_laps = 0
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
        self.laps = 0
        self.submit("layout", None)

    def _diagnose(self, reason):
        self.diagnostics[reason] = self.diagnostics.get(reason, 0) + 1
        if self.diagnostics[reason] == 1:
            print(f"WARNING: Practice leaderboard: {reason}.", file=sys.stderr)

    def _remove(self, cid):
        self.drivers.pop(cid, None)
        self.models.pop(cid, None)
        self.pending.pop(cid, None)
        self.live_bests.pop(cid, None)
        for name, (owner, _) in list(self.named_bests.items()):
            if owner == cid:
                del self.named_bests[name]
        self.conflicts.discard(cid)

    def _leaderboard_lap(self, name, lap_ms):
        """Remember a direct leaderboard lap until its owner can be trusted."""
        name = name.strip()
        if not name or not lap_ms or not self.layout or self.readable or lap_ms >= 1 << 63:
            return
        previous = self.named_bests.get(name)
        if previous is None or lap_ms < previous[1]:
            self.named_bests[name] = (previous[0] if previous else None, lap_ms)
        self.named_laps += 1
        self._owner_for_named(name)
        if self.named_laps >= 3:
            self._promote_named()

    def _owner_for_named(self, name):
        entry = self.named_bests.get(name)
        if entry is None:
            return None
        _, lap_ms = entry
        matches = [
            cid
            for cid, (nick, _) in self.drivers.items()
            if nick.strip() == name and cid not in self.conflicts
        ]
        if len(matches) != 1:
            return None
        owner = matches[0]
        self.named_bests[name] = (owner, lap_ms)
        return owner

    def _promote_named(self):
        """Publish remembered leaderboard laps only when no verdict was readable."""
        if self.readable:
            return
        for name in list(self.named_bests):
            owner = self._owner_for_named(name)
            if owner is None:
                continue
            _, lap_ms = self.named_bests.pop(name)
            self._live_best(owner, lap_ms)
            self._promote(owner)

    def _live_best(self, cid, lap_ms):
        """Remember a native lap line when the server omits readable verdicts."""
        if not lap_ms or not self.layout:
            return
        previous = self.live_bests.get(cid)
        if previous is None or lap_ms < previous:
            self.live_bests[cid] = lap_ms

    def _promote(self, cid):
        """Fall back to a logged lap once its driver and model are both known.

        Native verdicts stay authoritative: a live lap line carries no validity
        flag, so never promote one for a session that produces readable verdicts.
        """
        lap_ms = self.live_bests.get(cid)
        if self.readable or lap_ms is None or not self.layout or cid in self.conflicts:
            return
        driver, car = self.drivers.get(cid), self.models.get(cid)
        if not driver or not car or driver[1] != car[0]:
            return
        nickname, player = driver
        model = car[1]
        key = player, model
        if lap_ms < self.observed.get(key, float("inf")):
            self.observed[key] = lap_ms
            self.submit("best", (*self.layout, player, model, nickname, lap_ms))

    def _assign(self, cid, name, player):
        previous = self.drivers.get(cid)
        if previous and previous[1] != player:
            self._remove(cid)
        self.drivers[cid] = (name, player)
        self._resolve(cid)
        self._promote(cid)

    def _model(self, cid, player, model):
        if cid in self.models and self.models[cid] != (player, model):
            self.conflicts.add(cid)
        self.models[cid] = (player, model)
        self._resolve(cid)
        self._promote(cid)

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
            if not lap_ms:
                # The game emits empty best_personal_lap blocks before a valid lap.
                continue
            self.readable = True
            self.laps = 0
            self.named_bests.clear()
            self.named_laps = 0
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
            if hit := events.LEADERBOARD_LAP.search(line):
                self._leaderboard_lap(hit[2], int(hit[1]))
                return False
            if self.debug and (not line or line[:1].isspace() or line in ("}", "lines {")):
                if self.block is not None:
                    if not line:
                        self._finish_block()
                    else:
                        self.size += len(line)
                        if self.size <= _MAX_BLOCK:
                            self.block.append(line.strip())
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
        if hit := events.LEADERBOARD_LAP.search(msg):
            self._leaderboard_lap(hit[2], int(hit[1]))
            return False
        self.debug = channel == "gameplay" and level in ("debug", "trace")
        if self.debug:
            if msg == "[Leaderboard]: lines {":
                self.block = ["lines {"]
                self.size = 7
            elif msg.startswith("[Leaderboard]:") and msg.strip() != "[Leaderboard]:" and self.layout:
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
                self._defer(events.key(hit[1]))
                self._remove(events.key(hit[1]))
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
                self.laps += 1
                self._live_best(events.key(hit[1]), lap_to_ms(hit[2]))
                if self.laps >= 3 and not any("verdict" in reason for reason in self.diagnostics):
                    self._diagnose("missing verdict after three laps")
                if self.laps >= 3 and not self.readable:
                    self._promote_named()
                    for cid in list(self.live_bests):
                        self._promote(cid)
        return False
