"""Replay sanitized Practice output and matching native session results without a game client."""

from contextlib import closing, redirect_stderr
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from dashboard import live, metadata, server_control
from dashboard.leaderboard import Standings
from dashboard.leaderboard_log import GameLog
from dashboard.practice_results import PracticeResults, confirmed_models, model_lookup
from scripts import launch_payloads

FIXTURES = Path(__file__).parent / "fixtures"
OLD = (FIXTURES / "leaderboard-practice.txt").read_bytes().replace(b"\r\n", b"\n")
CURRENT = (FIXTURES / "practice-restart.txt").read_bytes().replace(b"\r\n", b"\n")
SEASON = OLD[: OLD.index(b"[2026-12-08 12:45:18.578]")]
ASSIGN, LAP = CURRENT.splitlines(keepends=True)[2:4]
MODEL = next(l for l in OLD.splitlines(keepends=True) if b"connected (true)" in l)
LEFT = next(l for l in CURRENT.splitlines(keepends=True) if b"disconnectCar" in l)
BLOCK = CURRENT[CURRENT.index(b"[2026-12-18 00:42:06.627]") : CURRENT.index(LEFT)]
CID = b"000000000000000a-0000000000000014"
KTM = "ks_ktm_x_bow_gt2"
# Native vehicle event from release.122, with the IDs of the recorded KTM lap.
VEHICLE = (
    b"[2026-12-18 00:39:46.607] [server] [info] [C:2|G:0] [ServerVehicleSystem]["
    + CID
    + b"] model=ks_ktm_x_bow_gt2 user=[10001]\n"
)
NAMED_LAP = b"[2026-12-19 15:04:11.221] [gameplay] [debug] [Leaderboard]: lap 61755 ms for Example Driver\n"
BARE_LAP = b"Leaderboard: lap 61755 ms for Example Driver\n"
REPORTED_CID = b"456ddaf15a63cbc1-1377674a1037af8e"
REPORTED_PLAYER = b"76561198310566161"
REPORTED_VEHICLE = (
    b"[2026-12-19 13:42:06.893] [server] [info] [C:1|G:0] [ServerVehicleSystem]["
    + REPORTED_CID
    + b"] model=ks_porsche_992_gt3_cup user=["
    + REPORTED_PLAYER
    + b"]\n"
)
REPORTED_ASSIGN = (
    b"[2026-12-19 13:42:06.893] [server] [info] Car ["
    + REPORTED_CID
    + b"] #632 for driver Example Driver ["
    + REPORTED_PLAYER
    + b"]\n"
)
REPORTED_LAPS = b"".join(
    b"[2026-12-19 13:43:30.687] [gameplay] [info] New lap carId " + REPORTED_CID + b": " + lap + b"\n"
    for lap in (b"00:59.184", b"01:18.666", b"06:44.133")
)
TEMPLATE = (FIXTURES / "practice-result.json").read_bytes()


def replay(reader, data):
    for line in data.splitlines(keepends=True):
        if not reader.consume(line):
            live.consume_line(line)


class PracticeReplayTests(unittest.TestCase):
    def setUp(self):
        live.reset()
        self.addCleanup(live.reset)
        self.errors = io.StringIO()
        stderr = redirect_stderr(self.errors)
        stderr.__enter__()
        self.addCleanup(stderr.__exit__, None, None, None)
        self.saved = []
        self.reader = GameLog(lambda op, data: self.saved.append(data) if op == "best" else None)

    def test_assignment_deferred_model_and_duplicate_best(self):
        replay(self.reader, SEASON + ASSIGN + LAP + BLOCK + BLOCK)
        self.assertFalse(self.saved)
        self.assertEqual(self.reader.diagnostics, {"missing model": 2})
        replay(self.reader, MODEL + MODEL + BLOCK)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])
        self.assertEqual(live.snapshot()["drivers"][0]["car"], KTM)
        self.assertNotIn("10001", json.dumps(live.snapshot()))

    def test_issue_19_live_before_lap_and_record_before_disconnect(self):
        replay(self.reader, SEASON + b"".join(CURRENT.splitlines(True)[:2]) + VEHICLE)
        self.assertEqual(live.snapshot(), {"players": 0, "drivers": []})
        replay(self.reader, ASSIGN + LAP)
        (driver,) = live.snapshot()["drivers"]
        self.assertEqual((driver["car"], driver["last_lap_ms"]), (KTM, 51351))
        self.assertNotIn("10001", json.dumps(driver))
        self.assertFalse(self.saved)
        replay(self.reader, BLOCK + VEHICLE + BLOCK)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])
        self.assertFalse(self.reader.pending)
        replay(self.reader, LEFT)
        self.assertEqual(live.snapshot(), {"players": 0, "drivers": []})

    def test_live_lap_fallback_without_verdicts(self):
        replay(self.reader, SEASON + (VEHICLE + ASSIGN + LAP) * 3)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])
        self.assertFalse(self.reader.pending)
        self.assertIn("missing verdict after three laps", self.reader.diagnostics)

    def test_live_lap_fallback_on_disconnect(self):
        replay(self.reader, SEASON + VEHICLE + ASSIGN + LAP)
        self.assertFalse(self.saved)
        replay(self.reader, LEFT)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])
        self.assertFalse(self.reader.live_bests)

    def test_live_lap_fallback_uses_the_fastest_lap(self):
        slow = LAP.replace(b"00:51.351", b"01:43.407")
        fast = LAP.replace(b"00:51.351", b"00:49.100")
        replay(self.reader, SEASON + VEHICLE + ASSIGN + slow + LAP + fast + LAP)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 49100)])

    def test_reported_session_has_valid_attribution_and_fallback_best(self):
        lines = (
            REPORTED_VEHICLE
            + REPORTED_ASSIGN
            + b"[2026-12-19 13:42:31.507] [gameplay] [error] Couldn't create lap from opensplits (carId "
            + REPORTED_CID
            + b"): Splitcollection 1/3, split times: 2, \n"
            + REPORTED_LAPS
        )
        replay(self.reader, SEASON + lines)
        self.assertEqual(
            self.saved,
            [
                (
                    "Suzuka",
                    "East",
                    REPORTED_PLAYER.decode(),
                    "ks_porsche_992_gt3_cup",
                    "Example Driver",
                    59184,
                )
            ],
        )

    def test_named_leaderboard_lap_is_published_on_disconnect(self):
        driver = b"Example Driver"
        assignment = ASSIGN.replace(b"Example Driver", driver)
        lap = NAMED_LAP.replace(b"Example Driver", driver)
        replay(self.reader, SEASON + VEHICLE + assignment + lap)
        self.assertFalse(self.saved)
        replay(self.reader, LEFT)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, driver.decode(), 61755)])
        self.assertFalse(self.reader.named_bests)

    def test_named_leaderboard_lap_before_assignment_is_deferred(self):
        replay(self.reader, SEASON + NAMED_LAP + VEHICLE + ASSIGN)
        self.assertFalse(self.saved)
        replay(self.reader, LEFT)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 61755)])

    def test_bare_leaderboard_lap_line_is_parsed(self):
        replay(self.reader, SEASON + VEHICLE + ASSIGN + BARE_LAP + LEFT)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 61755)])

    def test_three_named_leaderboard_laps_trigger_fallback(self):
        replay(self.reader, SEASON + VEHICLE + ASSIGN + NAMED_LAP * 3)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 61755)])

    def test_readable_verdict_beats_named_leaderboard_lap(self):
        replay(self.reader, SEASON + VEHICLE + ASSIGN + NAMED_LAP + BLOCK)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])

    def test_named_leaderboard_lap_needs_a_unique_driver(self):
        other = ASSIGN.replace(CID, b"000000000000000b-0000000000000015")
        replay(self.reader, SEASON + VEHICLE + ASSIGN + other + NAMED_LAP * 3 + LEFT)
        self.assertFalse(self.saved)

    def test_named_leaderboard_lap_rechecks_unique_driver_before_publish(self):
        other = ASSIGN.replace(CID, b"000000000000000b-0000000000000015").replace(b"10001", b"10002")
        replay(self.reader, SEASON + VEHICLE + ASSIGN + NAMED_LAP + other)
        replay(self.reader, LEFT)
        self.assertFalse(self.saved)

    def test_live_lap_fallback_needs_both_driver_and_model(self):
        for join in (VEHICLE, ASSIGN):
            with self.subTest(join=join):
                reader = GameLog(lambda op, data: self.saved.append(data) if op == "best" else None)
                replay(reader, SEASON + join + LAP * 3)
                self.assertFalse(self.saved)

    def test_live_lap_fallback_rejects_conflicting_attribution(self):
        changed = VEHICLE.replace(b"10001", b"10002")
        replay(self.reader, SEASON + VEHICLE + ASSIGN + LAP + changed + LAP * 2)
        self.assertFalse(self.saved)

    def test_readable_verdict_keeps_live_laps_out(self):
        replay(self.reader, SEASON + VEHICLE + ASSIGN + LAP + BLOCK + LAP * 2)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])

    def test_live_lap_fallback_reaches_the_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "test.sqlite3"
            with closing(Standings(db, "Test", False)) as board, patch.object(server_control, "standings", board):
                with (
                    patch.object(server_control, "_active_reader", None),
                    patch.object(server_control, "_write_stdout"),
                ):
                    reader = server_control._new_reader()
                    proc = type("Process", (), {"stdout": io.BytesIO(SEASON + (VEHICLE + ASSIGN + LAP) * 3)})()
                    server_control._tee_output(proc, root / "log", reader=reader)
                    board.submit("name", "Test", wait=True)
                with closing(sqlite3.connect(db)) as sql:
                    self.assertEqual(sql.execute("select car_model,lap_ms from bests").fetchall(), [(KTM, 51351)])

    def test_reported_session_fallback_reaches_the_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "test.sqlite3"
            with closing(Standings(db, "Test", False)) as board, patch.object(server_control, "standings", board):
                with (
                    patch.object(server_control, "_active_reader", None),
                    patch.object(server_control, "_write_stdout"),
                ):
                    reader = server_control._new_reader()
                    output = SEASON + REPORTED_VEHICLE + REPORTED_ASSIGN + REPORTED_LAPS
                    proc = type("Process", (), {"stdout": io.BytesIO(output)})()
                    server_control._tee_output(proc, root / "log", reader=reader)
                    board.submit("name", "Test", wait=True)
                with closing(sqlite3.connect(db)) as sql:
                    self.assertEqual(
                        sql.execute("select player_id,car_model,lap_ms from bests").fetchall(),
                        [(REPORTED_PLAYER.decode(), "ks_porsche_992_gt3_cup", 59184)],
                    )

    def test_named_leaderboard_lap_reaches_the_log_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "server.log"
            proc = type("Process", (), {"stdout": io.BytesIO(SEASON + VEHICLE + ASSIGN + NAMED_LAP)})()
            with patch.object(server_control, "_write_stdout"):
                server_control._tee_output(proc, log, reader=self.reader)
            self.assertIn(b"lap 61755 ms for Example Driver", log.read_bytes())

    def test_reported_docker_tail_reaches_the_server_log(self):
        tail = (
            b"[2026-12-19 13:35:38.464] [gameplay] [info] New lap carId "
            b"456ddaf15a63cbc1-1377674a1037af8e: 00:57.336\n\n"
            b"[2026-12-19 13:36:47.848] [gameplay] [info] On Split end with all splits, id 2, 409730685488627712\n\n"
            b"[2026-12-19 13:36:47.848] [gameplay] [info] New lap carId "
            b"456ddaf15a63cbc1-1377674a1037af8e: 01:09.384\n\n"
            b"Leaderboard: lap 69384 ms for Example Driver\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "server.log"
            proc = type("Process", (), {"stdout": io.BytesIO(tail)})()
            with patch.object(server_control, "_write_stdout"):
                server_control._tee_output(proc, log, reader=self.reader)
            self.assertIn(b"Leaderboard: lap 69384 ms for Example Driver", log.read_bytes())

    def test_unterminated_leaderboard_lap_is_logged_at_eof(self):
        line = b"Leaderboard: lap 52614 ms for Example Driver"
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "server.log"
            proc = type("Process", (), {"stdout": io.BytesIO(line)})()
            with patch.object(server_control, "_write_stdout"):
                server_control._tee_output(proc, log, reader=self.reader)
            self.assertEqual(log.read_bytes(), line + b"\n")

    def test_unterminated_leaderboard_lap_before_next_record_is_split(self):
        bare = b"Leaderboard: lap 52614 ms for Example Driver"
        output = SEASON + REPORTED_VEHICLE + REPORTED_ASSIGN + bare + REPORTED_LAPS
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "server.log"
            proc = type("Process", (), {"stdout": io.BytesIO(output)})()
            with patch.object(server_control, "_write_stdout"):
                server_control._tee_output(proc, log, reader=self.reader)
            text = log.read_bytes()
        self.assertIn(bare + b"\n", text)
        self.assertIn(b"New lap carId " + REPORTED_CID + b": 00:59.184\n", text)
        self.assertEqual(
            self.saved,
            [
                (
                    "Suzuka",
                    "East",
                    REPORTED_PLAYER.decode(),
                    "ks_porsche_992_gt3_cup",
                    "Example Driver",
                    52614,
                )
            ],
        )

    def test_unterminated_leaderboard_lap_is_flushed_while_running(self):
        line = b"Leaderboard: lap 52614 ms for Example Driver"
        read_fd, write_fd = os.pipe()
        stream = os.fdopen(read_fd, "rb", buffering=0)
        proc = type("Process", (), {"stdout": stream})()

        def write_late():
            try:
                os.write(write_fd, line)
                threading.Event().wait(0.05)
            finally:
                os.close(write_fd)

        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "server.log"
            writer = threading.Thread(target=write_late)
            writer.start()
            try:
                with (
                    patch.object(server_control, "_PARTIAL_FLUSH_SECONDS", 0.01),
                    patch.object(server_control, "_write_stdout"),
                ):
                    server_control._tee_output(proc, log, reader=self.reader)
                writer.join(1)
                self.assertEqual(log.read_bytes(), line + b"\n")
            finally:
                stream.close()
                writer.join(1)

    def test_vehicle_matches_only_the_current_car_and_player(self):
        other = b"000000000000000b-0000000000000015"
        second = ASSIGN.replace(CID, other).replace(b"10001", b"10002")
        model = (
            VEHICLE.replace(CID, other.replace(b"-", b""))
            .replace(b"10001", b"10002")
            .replace(KTM.encode(), b"ks_abarth_695_biposto")
        )
        replay(self.reader, SEASON + VEHICLE + second + ASSIGN + LAP + BLOCK)
        verdict = BLOCK.replace(b"a: 10", b"a: 11").replace(b"b: 20", b"b: 21")
        replay(self.reader, verdict + model)
        self.assertEqual(
            {d["car_id"]: d["car"] for d in live.snapshot()["drivers"]},
            {CID.decode(): KTM, other.decode(): "ks_abarth_695_biposto"},
        )
        self.assertEqual([row[2:4] for row in self.saved], [("10001", KTM), ("10002", "ks_abarth_695_biposto")])
        replay(self.reader, LEFT + ASSIGN.replace(b"10001", b"10003") + VEHICLE + BLOCK)
        self.assertEqual(len(self.saved), 2)
        self.assertEqual([d["car"] for d in live.snapshot()["drivers"] if d["car_id"] == CID.decode()], [""])

    def test_vehicle_conflict_and_unrecognized_events_cannot_publish(self):
        for event in (
            VEHICLE + VEHICLE.replace(KTM.encode(), b"ks_other"),
            VEHICLE.replace(b"[server]", b"[network]"),
            VEHICLE.replace(b"[info]", b"[trace]"),
            VEHICLE.replace(b"model=", b"other="),
            VEHICLE.replace(b"user=[10001]", b"user=[]"),
            VEHICLE.replace(KTM.encode(), b""),
        ):
            with self.subTest(event=event):
                replay(self.reader, SEASON + ASSIGN + event + LAP + BLOCK)
                self.assertFalse(self.saved)
                self.assertEqual(live.snapshot()["drivers"][0]["car"], "")

    def test_zero_guid_half_requires_an_exact_match(self):
        # A local KTM client received PGUID { b: 207 } from the game.
        cid = b"0000000000000000-00000000000000cf"
        block = BLOCK.replace(b"    a: 10\n", b"").replace(b"b: 20", b"b: 207")
        for other in (CID, b"000000000000000a-00000000000000cf"):
            replay(self.reader, SEASON + (VEHICLE + ASSIGN + LAP).replace(CID, other) + block)
            self.assertFalse(self.saved)
        replay(self.reader, SEASON + (VEHICLE + ASSIGN + LAP).replace(CID, cid) + block)
        self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])

    def test_disconnect_zero_players_and_reused_id_invalidate_pending(self):
        for end in (
            LEFT,
            b"[2026-12-18 00:42:27.534] [server] [info] Server updated: 0 players\n",
            ASSIGN.replace(b"10001", b"20002"),
            CURRENT.splitlines(True)[0],
        ):
            with self.subTest(end=end):
                replay(self.reader, SEASON + ASSIGN + LAP + BLOCK + end + MODEL + ASSIGN)
                self.assertFalse(self.saved)
                self.assertIsNone(live.snapshot()["drivers"][0]["last_lap_ms"])

    def test_conflict_and_reconnect(self):
        replay(self.reader, SEASON + ASSIGN + MODEL.replace(b"10001", b"20002") + BLOCK)
        self.assertFalse(self.saved)
        self.assertEqual(live.snapshot()["drivers"][0]["car"], "")
        replay(self.reader, LEFT + ASSIGN + MODEL.replace(KTM.encode(), b"ks_other") + BLOCK)
        self.assertEqual([row[3] for row in self.saved], ["ks_other"])

    def test_distinct_diagnostics_are_private_bounded_and_reset(self):
        for data, reason in [
            (LAP * 6, "missing verdict after three laps"),
            (BLOCK.replace(b"car_state {", b"car_state ?"), "malformed verdict"),
            (BLOCK.replace(b"best_personal_lap", b"other"), "incomplete verdict"),
            (BLOCK, "missing model"),
            (BLOCK.replace(b"b: 20", b"b: 21"), "missing driver"),
        ]:
            with self.subTest(reason=reason):
                replay(self.reader, SEASON + ASSIGN + data * 2)
                self.assertIn(reason, self.reader.diagnostics)
                self.assertEqual(self.errors.getvalue().count(reason), 1)
                self.assertFalse(self.saved)
                replay(self.reader, SEASON)
                self.assertEqual(self.reader.diagnostics, {})
                self.assertFalse(self.reader.readable)
        for private in ("10001", "Example Driver", CID.decode()):
            self.assertNotIn(private, self.errors.getvalue())

    def test_lobby_and_out_lap_do_not_generate_diagnostics(self):
        empty = BLOCK[: BLOCK.index(b"    best_personal_lap {")] + b"    best_personal_lap {\n    }\n  }\n}\n\n"
        replay(
            self.reader,
            SEASON + ASSIGN + empty + LEFT + b"[2026-12-18 00:42:28.579] [gameplay] [debug] [Leaderboard]: \n",
        )
        self.assertFalse(self.saved)
        self.assertFalse(self.reader.diagnostics)

    def test_missing_or_changed_native_fields_never_create_a_link(self):
        lookup = model_lookup(metadata.build_metadata()["cars"])
        for section, key, changed in [
            ("cars", "car_id", {"a": "10", "b": "21"}),
            ("cars", "model_displayname", "unknown"),
            ("cars", "model_mechanical_preset", "unrelated"),
            ("drivers", "guid", {"a": "30", "b": "41"}),
            ("laps", "time", 0),
            ("laps", "time", 1234),
        ]:
            data = json.loads(TEMPLATE)
            data[section][0][key] = changed
            self.assertNotIn(
                ("Suzuka", "East", CID.decode().replace("-", ""), "10001", 51351), confirmed_models(data, lookup)
            )
        for key, value in [("session_type", "Qualifying"), ("is_completed", False)]:
            self.assertFalse(confirmed_models(dict(json.loads(TEMPLATE), **{key: value}), lookup))

    def test_only_default_practice_exports_use_private_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "server.b64"
            args = ["--server-out", str(path), "--season-out", str(path.with_suffix(".season")), "--report-out", ""]
            for mode, configured, expected in [
                ("Practice", "", "Z:/tmp/acevo-test/"),
                ("Practice", "operator/", "operator/"),
                ("Race_Weekend", "", ""),
            ]:
                env = {
                    "EVENT_TYPE": mode,
                    "SERVER_RESULTS_PATH": configured,
                    "SERVER_RESULTS_POST_URL": "http://127.0.0.1:8080/results",
                    "_ACEVO_PRACTICE_RESULTS": "/tmp/acevo-test",
                    "ACEVO_SERVER_INSTALL_DIR": tmp,
                    "ACEVO_MODS_DIR": tmp,
                }
                with self.subTest(mode=mode, path=configured), patch.dict(os.environ, env, clear=True):
                    self.assertEqual(launch_payloads.main(args), 0)
                    actual = launch_payloads.decode_payload(path.read_text())
                    self.assertEqual(actual["results_path"], expected)
                    self.assertEqual(actual["results_post_url"], env["SERVER_RESULTS_POST_URL"])

    def test_export_expires_and_cannot_repopulate_later_sessions(self):
        lookup = model_lookup(metadata.build_metadata()["cars"])
        with tempfile.TemporaryDirectory() as tmp:
            results = PracticeResults(tmp, self.reader.submit)
            self.reader.results = results
            with patch("dashboard.practice_results.time.monotonic", return_value=0):
                replay(self.reader, SEASON + CURRENT)
            self.assertEqual(len(results.pending), 1)
            (Path(tmp) / "results_old.json").write_bytes(TEMPLATE)
            with patch("dashboard.practice_results.time.monotonic", return_value=120):
                results.collect(lookup, final=True)
            self.assertFalse(results.pending)
            self.assertFalse(self.saved)
            self.assertIn("unresolved native result", self.errors.getvalue())

    def test_duplicate_exports_and_different_player_do_not_submit_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = PracticeResults(tmp, self.reader.submit)
            self.reader.results = results
            replay(self.reader, SEASON + CURRENT)
            for index in range(2):
                (Path(tmp) / f"results_{index}.json").write_bytes(TEMPLATE)
            (Path(tmp) / "results_other.json").write_bytes(TEMPLATE.replace(b"10001", b"20002"))
            results.collect(model_lookup(metadata.build_metadata()["cars"]), final=True)
            self.assertEqual(self.saved, [("Suzuka", "East", "10001", KTM, "Example Driver", 51351)])

    def test_delayed_result_after_practice_restart(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"LEADERBOARD_DISCORD_WEBHOOK_URL": ""}),
            patch("dashboard.discord_records._send") as send,
        ):
            root = Path(tmp)
            db = root / "test.sqlite3"
            with closing(Standings(db, "Test", False)) as board, patch.object(server_control, "standings", board):
                board.submit(
                    "discord",
                    {"url": "https://discord.com/api/webhooks/123/example", "announce_first": True},
                    wait=True,
                )
                with tempfile.TemporaryDirectory(dir=root) as results:
                    with (
                        patch.object(server_control, "_active_reader", None),
                        patch.object(server_control, "_write_stdout"),
                    ):
                        reader = server_control._new_reader()
                        reader.results = PracticeResults(results, reader.submit)
                        reader.results.thread.start()
                        (Path(results) / "results_current.json").write_bytes(TEMPLATE)
                        proc = type("Process", (), {"stdout": io.BytesIO(SEASON + CURRENT)})()
                        server_control._tee_output(proc, root / "log", reader=reader)
                        self.assertFalse(reader.results.pending)
                        board.submit("name", "Test", wait=True)
                        board.discord.sender.submit(lambda: None).result()
                        send.assert_called_once()
                        self.assertIn("KTM X-Bow GT2", send.call_args.args[1])
                        self.assertNotIn("10001", send.call_args.args[1])
                        with closing(sqlite3.connect(db)) as con:
                            self.assertEqual(
                                con.execute("select car_model,lap_ms from bests").fetchall(), [(KTM, 51351)]
                            )
            with closing(Standings(db, "Test", False)) as restored:
                (entry,) = json.loads(restored.snapshot[1])["layouts"][0]["entries"]
                self.assertEqual((entry["car"], entry["lap_ms"]), ("KTM X-Bow GT2", 51351))
