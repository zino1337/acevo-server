"""Independent expectations for log consumers. Also used for private release captures."""

from collections import Counter
import contextlib
import io
import re
import unittest

from dashboard import assignments as events
from dashboard.leaderboard_log import GameLog

# Event, producer, accepted format. Keep the samples independent of parser constants.
EVENTS = {
    "start": ("server", r"Start Server .+"),
    "season": ("server", r"Season Definition"),
    "mode": ("gameplay", r"TimeAttackRemote Practice created"),
    "restart": ("server", r"Restart Season"),
    "mode_exit": ("server", r"OnExitGamemode"),
    "driver": ("server", events.CONNECT),
    "assignment": ("server", events.ASSIGNED),
    "vehicle": ("server", events.VEHICLE),
    "model": ("gameplay", events.MODEL),
    "count": ("server", events.PLAYERS),
    "legacy_left": ("server", events.LEFT),
    "disconnect": ("server", r"(?:\[C:-?\d+\|G:\d+\] )?" + events.DISCONNECT.pattern),
    "lap": ("gameplay", events.LAP),
    "tcp": ("server", r"Listening to TCP \d+"),
    "udp": ("server", r"Listening to UDP \d+"),
}
HEADER = re.compile(rb"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}\] \[(\w+)\] \[(\w+)\] (.*)$")


def event_name(raw):
    match = HEADER.fullmatch(raw.rstrip(b"\r\n"))
    if not match:
        return None
    source, level, msg = (s.decode(errors="replace") for s in match.groups())
    if source == "gameplay" and level in ("debug", "trace") and msg == "[Leaderboard]: lines {":
        return "verdict"
    if level == "info":
        for key, (expected, pattern) in EVENTS.items():
            if source == expected and re.fullmatch(pattern, msg):
                return key
    return None


def inspect_events(raw):
    observed = Counter()
    diagnostics = Counter()
    reader = GameLog(lambda op, data: None)
    with contextlib.redirect_stderr(io.StringIO()):
        for line in raw.splitlines(keepends=True):
            if name := event_name(line):
                observed[name] += 1
            reader.consume(line)
            if reader.layout:
                observed["layout_parsed"] = 1
            if reader.readable:
                observed["valid_best"] = 1
            diagnostics.update({k: 1 for k in reader.diagnostics.keys() - diagnostics.keys()})
        reader.finish()
    return observed, sorted(diagnostics)


class LogFormatTests(unittest.TestCase):
    def test_consumed_events_require_a_matching_channel_and_message(self):
        cid = "000000000000000a-0000000000000014"
        samples = {
            "start": "Start Server Test",
            "season": "Season Definition",
            "mode": "TimeAttackRemote Practice created",
            "restart": "Restart Season",
            "mode_exit": "OnExitGamemode",
            "driver": f"connecting gamecar {cid} (Driver | 42)",
            "assignment": f"Car [{cid}] #17 for driver Driver [42]",
            "vehicle": f"[C:2|G:0] [ServerVehicleSystem][{cid}] model=ks_car user=[42]",
            "model": f"42 connected (true) on car ks_car, with new carId {cid}",
            "count": "Server updated: 1 players",
            "legacy_left": f"Removing disconnected remote_car {cid}",
            "disconnect": f"[C:2|G:0] [RemoteGameMode][{cid}] disconnectCar",
            "lap": f"New lap carId {cid}: 00:51.351",
            "tcp": "Listening to TCP 9700",
            "udp": "Listening to UDP 9700",
            "verdict": "[Leaderboard]: lines {",
        }
        self.assertEqual(set(samples), set(EVENTS) | {"verdict"})
        for key, sample in samples.items():
            channel = EVENTS.get(key, ("gameplay",))[0]
            level = "debug" if key == "verdict" else "info"
            line = f"[2026-01-01 01:02:03.456] [{channel}] [{level}] {sample}".encode()
            with self.subTest(key=key):
                self.assertEqual(event_name(line), key)
                self.assertEqual(event_name(line.replace(b"2026", b"2030")), key)
                self.assertIsNone(event_name(line.replace(b"2026-", b"")))
                self.assertIsNone(event_name(line.replace(channel.encode(), b"other")))
                self.assertIsNone(event_name(line.replace(level.encode(), b"error")))
                self.assertIsNone(event_name(line.replace(sample.encode(), b"changed")))

    def test_connected_practice_cycle_reannounces_the_car_without_restarting_the_season(self):
        from test_practice_replay import TRANSITION

        counts, problems = inspect_events(TRANSITION)
        self.assertFalse(problems)
        self.assertEqual((counts["season"], counts["restart"], counts["mode_exit"], counts["mode"]), (1, 0, 1, 2))
        self.assertEqual((counts["vehicle"], counts["assignment"], counts["disconnect"]), (2, 2, 1))
        self.assertEqual((counts["lap"], counts["verdict"]), (3, 3))

    def test_legacy_and_current_trace_and_incompatible_verdict(self):
        from test_practice_replay import OLD, CURRENT, SEASON

        for trace in (OLD, SEASON + CURRENT):
            counts, problems = inspect_events(trace)
            self.assertTrue(counts["layout_parsed"] and counts["valid_best"])
            self.assertTrue(counts["lap"] and counts["verdict"])
            self.assertFalse(set(problems) - {"missing model"})
            counts, problems = inspect_events(trace.replace(b"best_personal_lap", b"new_field"))
            self.assertFalse(counts["valid_best"])
            self.assertIn("incomplete verdict", problems)
            counts, _ = inspect_events(trace.replace(b"car_state {", b"car_state {\n    harmless: 1"))
            self.assertTrue(counts["valid_best"])
            counts, problems = inspect_events(trace.replace(b"laptime_ms:", b"time:"))
            self.assertFalse(counts["valid_best"])
            self.assertIn("incomplete verdict", problems)
            counts, _ = inspect_events(trace.replace(b"GameModeType_PRACTICE", b"GameModeType_RACE"))
            self.assertFalse(counts["layout_parsed"] or counts["valid_best"])
