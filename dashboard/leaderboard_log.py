"""Read native Practice verdicts from the dedicated server's existing stdout pipe."""

import json
import re
import sys

_HEADER = re.compile(r"^\[[\d :.\-]+\] \[(\w+)\] \[(\w+)\] (.*)$")
_CAR_ID = r"([0-9a-fA-F]{16})-?([0-9a-fA-F]{16})"
_DRIVER = re.compile(r"connecting gamecar " + _CAR_ID + r" \((.+) \| (\d+)\)$")
_MODEL = re.compile(r"(\d+) connected \(true\) on car ([\w.-]+), with new carId " + _CAR_ID)
_LEFT = re.compile(r"Removing disconnected remote_car " + _CAR_ID)
_FIELD = re.compile(r"([a-z_]+): (.+)")
_MAX_BLOCK = 2 * 1024 * 1024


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
        elif line == "}" and path:
            path.pop()
            if not path:
                if "a" in fields and "b" in fields and fields.get("lap_ms", 0) > 0:
                    results.append(((fields["a"], fields["b"]), fields["lap_ms"]))
                fields = {}
        else:
            field = _FIELD.fullmatch(line)
            if not path or not field:
                return None
            name, value = field.groups()
            if path == ["lines", "car_id"] and name in ("a", "b"):
                key = name
            elif path == ["lines", "car_state", "best_personal_lap"] and name == "laptime_ms":
                key = "lap_ms"
            else:
                continue
            if key in fields or not value.isascii() or not value.isdecimal() or len(value) > 20:
                return None
            fields[key] = int(value)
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
        self.readable = False
        self.laps = 0
        self.warned = False

    def reset_session(self):
        self.layout = None
        self.drivers.clear()
        self.models.clear()
        self.observed.clear()
        self.submit("layout", None)

    def finish(self):
        self._finish_block()
        self.reset_session()

    def _finish_block(self):
        block, self.block = self.block, None
        if not block or not self.layout:
            return
        verdicts = _verdicts(block)
        if verdicts is None:
            return
        self.readable = True
        for cid, lap_ms in verdicts:
            driver, car = self.drivers.get(cid), self.models.get(cid)
            if not driver or not car or driver[1] != car[0]:
                continue
            nickname, player = driver
            model = car[1]
            key = player, model
            if lap_ms >= self.observed.get(key, float("inf")):
                continue
            self.observed[key] = lap_ms
            self.submit("best", (*self.layout, player, model, nickname, lap_ms))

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
                if session["name"].casefold() == "practice":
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
                        self.size += len(line)
                        if self.size <= _MAX_BLOCK:
                            self.block.append(line.strip())
                        else:
                            self.block = None
                return True
            self.block = None
            self.debug = False
            return False

        self._finish_block()
        channel, level, msg = header.groups()
        self.debug = channel == "gameplay" and level in ("debug", "trace")
        if self.debug:
            if msg == "[Leaderboard]: lines {":
                self.block = ["lines {"]
                self.size = 7
            return True
        if level != "info":
            return False

        if channel == "server":
            self._season(msg)
            if msg.startswith("Start Server "):
                self.submit("name", msg[len("Start Server ") :])
            elif hit := _DRIVER.fullmatch(msg):
                self.drivers[(int(hit[1], 16), int(hit[2], 16))] = (hit[3], hit[4])
            elif hit := _LEFT.match(msg):
                cid = int(hit[1], 16), int(hit[2], 16)
                self.drivers.pop(cid, None)
                self.models.pop(cid, None)
            elif msg == "Server updated: 0 players":
                self.drivers.clear()
                self.models.clear()
        elif channel == "gameplay":
            if msg.startswith("loading season ") or msg.endswith(" created") and "Remote " in msg:
                self.reset_session()
            elif hit := _MODEL.fullmatch(msg):
                self.models[(int(hit[3], 16), int(hit[4], 16))] = (hit[1], hit[2])
            elif self.layout and msg.startswith("New lap carId ") and not self.readable:
                self.laps += 1
                if self.laps >= 3 and not self.warned:
                    print("WARNING: No readable leaderboard verdict after three Practice laps.", file=sys.stderr)
                    self.warned = True
        return False
