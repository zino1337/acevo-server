"""Public leaderboard regressions using the anonymized Suzuka capture."""

import base64
import contextlib
import http.client
import io
import json
import socket
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import app, live, server_control
from dashboard.leaderboard import Standings
from dashboard.leaderboard_http import LeaderboardServer
from dashboard.leaderboard_log import GameLog

TRACE = (Path(__file__).parent / "fixtures/leaderboard-practice.txt").read_bytes().replace(b"\r\n", b"\n")
PREFIX, FIRST = TRACE.split(b"[2026-12-08 12:47:56.012]", 1)
FIRST = b"[2026-12-08 12:47:56.012]" + FIRST.split(b"\n\n")[0] + b"\n\n"
ID = b"000000000000000a-0000000000000014"
LAYOUT = ("Suzuka", "East")
ASSIGNMENT = b"[2026-12-08 12:45:18.578] [server] [info] Car [" + ID + b"] #17 for driver Example Driver [10001]\n"
SEASON = PREFIX[: PREFIX.index(b"[2026-12-08 12:45:18.578]")]
LAP = PREFIX.splitlines(keepends=True)[-1]


def feed(reader, raw):
    for line in raw.splitlines(keepends=True):
        reader.consume(line)


class PracticeLogTests(unittest.TestCase):
    def setUp(self):
        self.bests = []
        self.reader = GameLog(lambda op, data: self.bests.append(data) if op == "best" else None)

    def test_capture_filters_repeats_and_faster_invalid(self):
        feed(self.reader, TRACE)
        self.reader.finish()
        self.assertEqual(self.bests, [(*LAYOUT, "10001", "ks_ktm_x_bow_gt2", "Example Driver", 62454)])

    def test_assignment_alone_cannot_establish_a_model_or_validity(self):
        self.assertEqual(FIRST.count(b"[Leaderboard]"), 1)
        for eol in (b"\n", b"\r\n"):
            for block, readable in [
                (FIRST, True),
                (b"", False),
                (FIRST.replace(b"car_state {", b"car_state ?"), False),
            ]:
                with self.subTest(eol=eol, block=len(block)):
                    reader = GameLog(lambda op, data: self.bests.append(data) if op == "best" else None)
                    live.reset()
                    with contextlib.redirect_stderr(io.StringIO()):
                        for line in (SEASON + ASSIGNMENT + (LAP + block) * 3).replace(b"\n", eol).splitlines(True):
                            if not reader.consume(line):
                                live.consume_line(line)
                    (driver,) = live.snapshot()["drivers"]
                    self.assertEqual((driver["name"], driver["car"], driver["laps"]), ("Example Driver", "", 3))
                    self.assertEqual(reader.readable, readable)
                    self.assertFalse(self.bests)
                    live.reset()

    def test_qualifying_start_clears_practice_before_next_season_definition(self):
        events = []
        reader = GameLog(lambda op, data: events.append((op, data)))
        feed(reader, PREFIX + FIRST)
        self.assertIn(("layout", LAYOUT), events)
        self.assertEqual(events[-1][0], "best")
        events.clear()
        feed(reader, b"[2026-12-08 14:54:35.264] [gameplay] [info] TimeAttackRemote Qualifying created\n")
        # A connected driver may be attributed again after the session changes.
        for line in PREFIX.splitlines(keepends=True):
            if ID in line:
                reader.consume(line)
        feed(reader, FIRST.replace(b"62454", b"52959"))
        self.assertEqual(events, [("layout", None)])

    def test_only_complete_attributed_practice_verdicts(self):
        feed(self.reader, TRACE.replace(b'"name": "Practice"', b'"name": "Qualifying"'))
        feed(self.reader, PREFIX)
        feed(self.reader, FIRST[:-8] + b"\n[2026-12-08 12:50:01.100] [server] [info] interrupted\n")
        feed(self.reader, FIRST.replace(b"b: 20", b"b: 21"))
        self.assertFalse(self.bests)

    def test_multi_car_message_and_disconnect(self):
        feed(self.reader, PREFIX)
        second = b"000000000000000b-0000000000000015"
        connections = b"\n".join(line for line in PREFIX.splitlines() if ID in line)
        feed(self.reader, connections.replace(ID, second).replace(b"10001", b"10002"))
        body = FIRST[FIRST.index(b"lines {") :].replace(b"a: 10", b"a: 11").replace(b"b: 20", b"b: 21")
        feed(self.reader, FIRST.rstrip() + b"\n" + body)
        self.assertEqual([row[2] for row in self.bests], ["10001", "10002"])
        feed(self.reader, b"[2026-12-08 12:50:01.100] [server] [info] Server updated: 0 players\n")
        feed(self.reader, FIRST.replace(b"62454", b"61111"))
        self.assertEqual(len(self.bests), 2)

    def test_missing_verdict_warning_once(self):
        laps = PREFIX.splitlines(keepends=True)[-1]
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            feed(self.reader, PREFIX + laps * 4)
        self.assertEqual(errors.getvalue().count("WARNING:"), 1)


class RecordsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "leaderboard.sqlite3"
        self.board = Standings(self.db, "Test", True)
        self.addCleanup(lambda: self.board.close())
        self.board.submit("layout", LAYOUT, wait=True)

    def snapshot(self):
        return json.loads(self.board.snapshot[1])

    def test_writer_reports_outcomes_once_without_driver_details(self):
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            for ms in (62454, 63000, 62454, 61000):
                self.board.submit("best", (*LAYOUT, "10001", "GT2", "Example Driver", ms), wait=True)
        self.assertEqual(errors.getvalue().count("best saved and published"), 1)
        self.assertEqual(errors.getvalue().count("existing best is equal or faster"), 1)
        self.assertNotIn("10001", errors.getvalue())
        self.assertNotIn("Example Driver", errors.getvalue())

    def test_discord_only_announces_a_committed_overall_record(self):
        hook = "https://discord.com/api/webhooks/123/example"
        self.board.submit("discord", {"url": hook, "announce_first": False}, wait=True)
        with patch("dashboard.discord_records._send") as send:
            for layout, driver, lap in [
                (LAYOUT, "A", 62454),
                (("Suzuka", "GP"), "B", 30000),
                (LAYOUT, "B", 64000),
                (LAYOUT, "B", 62454),
                (LAYOUT, "B", 58809),
                (LAYOUT, "B", 58809),
            ]:
                self.board.submit("best", (*layout, driver, "GT2", driver, lap), wait=True)
            self.board.submit("discord", {"enabled": False}, wait=True)
            self.board.submit("best", (*LAYOUT, "B", "GT2", "B", 58000), wait=True)
            self.board.submit("reset", LAYOUT, wait=True)
            self.board.discord.sender.submit(lambda: None).result()
            send.assert_called_once_with(hook, "New track record by B!\n0:58.809 at Suzuka East in the GT2.")
        self.assertNotIn(hook.encode(), self.board.snapshot[1])
        reopened = Standings(self.db, "Test", True)
        try:
            self.assertEqual(reopened.discord.status(), {"configured": True, "enabled": False, "announce_first": False})
        finally:
            reopened.close()

    def test_first_record_setting_after_reset(self):
        self.board.submit("discord", {"url": "https://discord.com/api/webhooks/123/example"}, wait=True)
        with patch("dashboard.discord_records._send") as send:
            for first in (True, False):
                self.board.submit("discord", {"announce_first": first}, wait=True)
                self.board.submit("reset", LAYOUT, wait=True)
                for lap in (62000, 62000, 61000):
                    self.board.submit("best", (*LAYOUT, "A", "GT2", "A", lap), wait=True)
                self.board.discord.sender.submit(lambda: None).result()
                self.assertEqual(send.call_count, 2 if first else 1)
                send.reset_mock()

    def test_discord_failure_isolated_from_standings(self):
        hook = "https://discord.com/api/webhooks/123/example"
        self.board.submit("discord", {"url": hook}, wait=True)
        gate, entered = threading.Event(), threading.Event()

        def delayed(*args, **kwargs):
            entered.set()
            gate.wait(3)
            raise TimeoutError()

        with patch("dashboard.discord_records.http.client.HTTPSConnection") as conn:
            conn.return_value.request.side_effect = delayed
            with contextlib.redirect_stderr(io.StringIO()) as errors:
                for lap in (61000, 60000):
                    self.board.submit("best", (*LAYOUT, "A", "GT2", "A", lap), wait=True)
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.snapshot()["layouts"][0]["entries"][0]["lap_ms"], 60000)
                self.board.submit("discord", {"enabled": False}, wait=True)
                gate.set()
                self.board.discord.sender.submit(lambda: None).result()
            self.assertIn("could not be delivered", errors.getvalue())
            self.assertNotIn(hook, errors.getvalue())

    def test_storage_and_snapshot(self):
        self.board.cars = {"a": {"display_name": "Example car", "is_mod": True}}
        for player, model, nick, ms in [
            ("P1", "a", "Same", 70),
            ("P2", "a", "Same", 90),
            ("P1", "b", "Same", 87),
            ("P1", "a", "Slower", 82),
            ("P1", "a", "Renamed", 60),
        ]:
            self.board.submit("best", (*LAYOUT, player, model, nick, ms), wait=True)
        rows = self.snapshot()["layouts"][0]["entries"]
        self.assertEqual([(r["nickname"], r["lap_ms"]) for r in rows], [("Renamed", 60), ("Same", 87), ("Same", 90)])
        self.assertTrue(rows[0]["is_mod"])
        self.assertEqual(rows[0]["car"], "Example car")
        self.assertNotIn(b"P1", self.board.snapshot[1])
        old = self.board.snapshot[0]
        self.board.submit("layout", ("Suzuka", "GP"), wait=True)
        self.assertNotEqual(old, self.board.snapshot[0])
        self.assertEqual(self.snapshot()["layouts"][1]["entries"], [])
        self.board.close()
        self.board = Standings(self.db, "New name", False)
        self.assertEqual(self.snapshot()["layouts"][0]["entries"], rows)
        self.assertEqual(self.snapshot()["server_name"], "New name")
        self.assertIsNone(self.snapshot()["current_layout"])

    def test_existing_runtime_ids_and_uninstalled_mods_have_readable_labels_on_startup(self):
        names = {
            "ks_ktm_x_bow_gt2": "KTM X-Bow GT2",
            "ks_alfa_romeo_75_turbo_evo": "Alfa Romeo 75 Turbo Evoluzione",
            "ks_audi_r8_lms_gt3_evo_2": "Audi R8 LMS GT3 Evo II",
            "custom_club_gt4": "Custom Club GT4",
        }
        with contextlib.closing(sqlite3.connect(self.db)) as db, db:
            for model in names:
                db.execute(
                    "INSERT INTO bests(track,layout,player_id,car_model,nickname,car_name,is_mod,lap_ms) "
                    "VALUES('Track','East','A',?,'Driver',?,0,60000)",
                    (model, model),
                )
        restarted = Standings(self.db, "Test", True)
        try:
            rows = json.loads(restarted.snapshot[1])["layouts"][0]["entries"]
            self.assertCountEqual([row["car"] for row in rows], names.values())
        finally:
            restarted.close()

    def test_refresh_display_names_of_existing_rows_without_changing_records(self):
        for model, old_name in [
            ("ktm", "KTM X-Bow GT2 - GT2"),
            ("bmw", "BMW M2 - 450"),
            ("mod", "Old mod"),
            ("removed", "Former car - Special"),
            ("unknown", ""),
        ]:
            self.board.cars[model] = {"display_name": old_name}
            self.board.submit("best", (*LAYOUT, "P", model, model, 60000), wait=True)
        original = self.snapshot()["layouts"][0]["entries"]
        self.assertEqual(original[0]["car"], "KTM X-Bow GT2")
        metadata_cars = [
            {"internal_name": preset, "runtime_name": model, "display_name": name, "is_mod": model == "mod"}
            for preset, model, name in [
                ("official", "ktm", "KTM X-Bow GT2 - GT2"),
                ("low", "bmw", "BMW M2 - 365"),
                ("high", "bmw", "BMW M2 - 450"),
                ("new", "mod", "Example GT3 - Variant 2"),
            ]
        ]
        with patch("dashboard.metadata.build_metadata", return_value={"cars": metadata_cars}):
            self.board.submit("models", wait=True)
        updated = self.snapshot()["layouts"][0]["entries"]
        self.assertEqual(
            [r["car"] for r in updated], ["KTM X-Bow GT2", "BMW M2", "Example GT3", "Former car", "unknown"]
        )
        self.assertEqual([(r["id"], r["lap_ms"]) for r in original], [(r["id"], r["lap_ms"]) for r in updated])

    def test_moderation_during_practice(self):
        r = GameLog(self.board.submit)
        feed(r, PREFIX + FIRST)
        self.board.submit("name", "Test", wait=True)
        original = self.snapshot()["layouts"][0]["entries"][0]["id"]
        self.board.submit("reset", LAYOUT, wait=True)
        feed(r, TRACE[TRACE.index(b"[2026-12-08 12:48:09.355]") :] + b"\n")
        self.board.submit("name", "Test", wait=True)
        self.assertEqual(self.snapshot()["layouts"][0]["entries"], [])
        feed(r, FIRST.replace(b"62454", b"61000"))
        self.board.submit("remove", original, wait=True)
        newer = self.snapshot()["layouts"][0]["entries"][0]
        self.assertGreater(newer["id"], original)
        self.board.submit("remove", newer["id"], wait=True)
        feed(r, FIRST.replace(b"62454", b"61000"))
        self.board.submit("name", "Test", wait=True)
        self.assertEqual(self.snapshot()["layouts"][0]["entries"], [])
        feed(r, PREFIX + FIRST)
        self.board.submit("name", "Test", wait=True)
        self.assertEqual(self.snapshot()["layouts"][0]["entries"][0]["lap_ms"], 62454)

    def test_blocked_db_does_not_block_stdout_or_publish_partial_snapshot(self):
        class Process:
            stdout = io.BytesIO(TRACE)

        log = Path(self.tmp.name) / "server.log"
        with (
            contextlib.closing(sqlite3.connect(self.db)) as other,
            other,
            patch.object(server_control, "standings", self.board),
            patch.object(server_control, "_write_stdout") as output,
        ):
            other.execute("BEGIN IMMEDIATE")
            thread = threading.Thread(target=server_control._tee_output, args=(Process(), log))
            thread.start()
            thread.join(1)
            self.assertFalse(thread.is_alive())
            self.assertIn(b"00:56.898", log.read_bytes())
            self.assertNotIn(b"Leaderboard", log.read_bytes())
            self.assertNotIn(b"laptime_ms", b"".join(call.args[0] for call in output.call_args_list))
            self.assertFalse(any(l["entries"] for l in json.loads(self.board.snapshot[1])["layouts"]))
        self.board.submit("name", "Test", wait=True)
        self.assertEqual(self.snapshot()["layouts"][0]["entries"][0]["lap_ms"], 62454)
        live.reset()


class ListenerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.board = Standings(Path(tmp.name) / "times.db", "Server", True)
        self.addCleanup(self.board.close)
        self.server = LeaderboardServer(("127.0.0.1", 0), self.board, "viewer", "view", "admin")
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.basic = {"Authorization": "Basic " + base64.b64encode(b"viewer:view").decode()}
        self.both = {**self.basic, "X-Leaderboard-Admin": "admin"}

    def request(self, method, path, headers=None, body=None):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=2)
        try:
            conn.request(method, path, body=json.dumps(body) if body is not None else None, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_independent_credentials_and_stable_ids(self):
        for route, body in [("login", {}), ("remove", {"id": 1}), ("reset", {"track": "Suzuka", "layout": "East"})]:
            path = "/api/admin/" + route
            self.assertEqual(self.request("POST", path, {"X-Leaderboard-Admin": "admin"}, body)[0], 401)
            self.assertEqual(self.request("POST", path, self.basic, body)[0], 403)
            self.assertEqual(self.request("POST", path, {**self.basic, "X-Leaderboard-Admin": "wrong"}, body)[0], 403)
            self.assertEqual(self.request("POST", path, self.both, body)[0], 204)
            self.server.admin = ""
            self.assertEqual(self.request("POST", path, self.both, body)[0], 403)
            self.server.admin = "admin"

    def test_discord_settings_require_admin_and_never_serve_a_saved_url(self):
        path = "/api/admin/discord"
        hook = "https://discord.com/api/webhooks/123/example"
        self.assertEqual(self.request("POST", path, self.basic, {"url": hook})[0], 403)
        status, _, body = self.request("POST", path, self.both, {"url": hook})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"configured": True, "enabled": True, "announce_first": True})
        self.assertEqual(self.request("POST", path, self.both, {"url": "https://example.org"})[0], 400)
        self.assertEqual(self.request("POST", path, self.both, {})[2], body)
        self.assertNotIn(hook.encode(), self.request("GET", "/api/leaderboard", self.basic)[2])

    def test_assets_and_cache(self):
        self.assertEqual(self.request("GET", "/")[0], 401)
        self.server.password = ""
        self.assertEqual(self.request("HEAD", "/")[2], b"")
        for path in ["/", "/fonts/roboto.woff2", "/leaderboard.js", "/leaderboard.css"]:
            status, headers, body = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertTrue(body)
            self.assertIn("Content-Security-Policy", headers)
        self.assertEqual(self.request("POST", "/")[0], 405)
        self.assertEqual(self.request("GET", "/api/server/logs")[0], 404)
        status, headers, body = self.request("GET", "/api/leaderboard")
        self.assertEqual(status, 200)
        cached = {"If-None-Match": headers["ETag"]}
        self.assertEqual(self.request("GET", "/api/leaderboard", cached)[0], 304)
        self.board.submit("layout", LAYOUT, wait=True)
        self.assertEqual(self.request("GET", "/api/leaderboard", cached)[0], 200)

    def test_connection_limit_and_independent_admin_listener(self):
        # Occupy the existing connection budget without opening 32 idle threads in CI.
        for _ in range(32):
            self.assertTrue(self.server.slots.acquire(blocking=False))
        with socket.create_connection(self.server.server_address, timeout=2) as extra:
            self.assertEqual(extra.recv(1), b"")
        with app.make_server(app.DashboardConfig(Path("unused"), "", ""), "127.0.0.1", 0) as admin:
            with self.assertRaises(OSError):
                LeaderboardServer(admin.server_address, self.board, "", "", "")
            worker = threading.Thread(target=admin.handle_request)
            worker.start()
            conn = http.client.HTTPConnection(*admin.server_address, timeout=2)
            try:
                conn.request("GET", "/api/server/status")
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
            finally:
                conn.close()
                worker.join(2)
        for _ in range(32):
            self.server.slots.release()
        self.assertEqual(self.request("GET", "/", self.basic)[0], 200)

    def test_reset_scope(self):
        for track, layout, car in [("Suzuka", "GP", "a"), ("Suzuka", "GP", "b"), ("Suzuka", "East", "a")]:
            self.board.submit("best", (track, layout, "P", car, "Driver", 60))
        self.assertEqual(
            self.request("POST", "/api/admin/reset", self.both, {"track": "Suzuka", "layout": "GP"})[0], 204
        )
        self.assertEqual([l["layout"] for l in json.loads(self.board.snapshot[1])["layouts"]], ["East"])
