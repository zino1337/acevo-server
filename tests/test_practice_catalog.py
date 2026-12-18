"""Catalog-wide Practice checks. No external calls, Steam installation or real drivers needed for CI."""

from collections import defaultdict
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import urlopen

from dashboard import app, live, metadata, server_control
from dashboard.leaderboard import Standings
from dashboard.leaderboard_http import LeaderboardServer
from dashboard.leaderboard_log import GameLog
from dashboard.practice_results import PracticeResults, model_lookup
from scripts import kspkg
from test_practice_replay import ASSIGN, CURRENT, LEFT, MODEL, SEASON, TEMPLATE, replay

BUNDLED = Path(__file__).resolve().parents[1] / "scripts/mappings/cars.json"


def installed_catalog(directory):
    """Read both sources independently before the runtime merges its fallback data."""
    mapping = defaultdict(set)
    for entry in kspkg.read_entries(directory / "content.kspkg"):
        path = PureWindowsPath(entry.path)
        if (
            path.suffix.lower() == ".mechanicalcarpreset"
            and len(path.parts) > 3
            and tuple(p.lower() for p in path.parts[:2]) == ("content", "cars")
        ):
            mapping[path.stem].add(path.parts[2].lower())
    rows = json.loads((directory / "cars.json").read_bytes())["cars"]
    if not rows:
        raise ValueError("empty installed catalog")
    candidate = {}
    for car in rows:
        preset = car["name"]
        if preset in candidate or not preset or len(mapping[preset]) != 1:
            raise ValueError(f"duplicate, missing or ambiguous runtime for {preset}")
        candidate[preset] = {
            "display_name": car["display_name"],
            "internal_name": preset,
            "runtime_name": next(iter(mapping[preset])),
            **{key: car[key] for key in ("performance_indicator", "property_1", "property_2", "property_3")},
        }
    return list(candidate.values())


def differences(previous, current):
    before = {c["internal_name"]: c for c in previous}
    after = {c["internal_name"]: c for c in current}
    return dict(
        added=sorted(after.keys() - before.keys()),
        removed=sorted(before.keys() - after.keys()),
        changed=sorted(k for k in after.keys() & before.keys() if after[k] != before[k]),
    )


@contextmanager
def serve(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def get(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)


class CatalogTests(unittest.TestCase):
    def test_catalog_changes_and_ambiguous_mappings(self):
        old = json.loads(BUNDLED.read_bytes())[:3]
        new = [dict(old[0], runtime_name="changed"), dict(old[1], internal_name="new")]
        self.assertEqual(
            differences(old, new),
            dict(added=["new"], removed=sorted(c["internal_name"] for c in old[1:]), changed=[old[0]["internal_name"]]),
        )
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            with self.assertRaises(kspkg.KspkgError):
                installed_catalog(directory)
            preset = old[0]["internal_name"]
            (directory / "cars.json").write_text(json.dumps({"cars": [dict(old[0], name=preset)]}))
            entries = [
                kspkg.PackageEntry(f"content/cars/{name}/data/{preset}.mechanicalcarpreset", 0, 0, 0)
                for name in ("model_a", "model_b")
            ]
            for values in ([], entries):
                with patch.object(kspkg, "read_entries", return_value=values), self.assertRaises(ValueError):
                    installed_catalog(directory)
            with patch.object(kspkg, "read_entries", return_value=entries[:1]):
                self.assertEqual(installed_catalog(directory), [dict(old[0], runtime_name="model_a")])
        ambiguous = model_lookup([old[0], dict(old[0], internal_name="other", runtime_name="other-model")])
        self.assertIsNone(ambiguous({"model_displayname": old[0]["display_name"]}))

    def test_every_preset(self):
        source = json.loads(BUNDLED.read_bytes())
        if os.environ.get("ACEVO_LAUNCHER_CASES"):
            installed = installed_catalog(Path(os.environ["ACEVO_SERVER_INSTALL_DIR"]))
            self.assertEqual(differences(source, installed), dict(added=[], removed=[], changed=[]))
            source = installed
        self.check_catalog(source)

    def check_catalog(self, source):
        self.assertTrue(source)
        self.addCleanup(live.reset)
        mod = {
            "internal_name": "preset_example_mod",
            "runtime_name": "example_mod",
            "display_name": "Example Mod - Race",
            "is_mod": True,
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"LEADERBOARD_DISCORD_WEBHOOK_URL": "", "ACEVO_MODS_DIR": tmp}),
            patch("dashboard.discord_records._send") as send,
        ):
            root = Path(tmp)
            cars = metadata.build_metadata()["cars"] + [mod]
            lookup = model_lookup(cars)
            db = root / "times.db"
            with (
                patch.object(metadata, "build_metadata", return_value={"cars": cars}),
                closing(Standings(db, "Test", False)) as board,
                patch.object(server_control, "status", return_value={"running": True}),
                serve(app.make_server(app.DashboardConfig(root / "profile.json", "admin", ""), "127.0.0.1", 0)) as api,
                serve(LeaderboardServer(("127.0.0.1", 0), board, "viewer", "", "")) as public,
            ):
                board.submit(
                    "discord",
                    {"url": "https://discord.com/api/webhooks/123/example", "announce_first": True},
                    wait=True,
                )
                results = PracticeResults(root, board.submit)
                reader = GameLog(board.submit)
                reader.results = results
                expected = []
                for i, car in enumerate([*source, mod]):
                    preset = car["internal_name"]
                    runtime = car["runtime_name"]
                    label = car["display_name"].partition(" - ")[0]
                    self.assertTrue(runtime, preset)
                    self.assertEqual(lookup({"model_mechanical_preset": preset}), runtime, preset)
                    self.assertEqual(lookup({"model_displayname": label}), runtime, preset)
                    # A legacy join identifies its model immediately.
                    live.reset()
                    replay(reader, SEASON + ASSIGN + MODEL.replace(b"ks_ktm_x_bow_gt2", runtime.encode()))
                    (driver,) = get(api + "/api/server/live")["drivers"]
                    self.assertEqual(driver["car"], runtime, preset)
                    replay(reader, LEFT)
                    # Current all-cars sessions supply the matching model at export.
                    ms = 51351 - i
                    player = str(10001 + i)
                    event = (
                        CURRENT.replace(b"51351", str(ms).encode())
                        .replace(b"10001", player.encode())
                        .replace(b"00:51.351", f"00:{ms // 1000:02}.{ms % 1000:03}".encode())
                    )
                    replay(reader, event)
                    data = json.loads(TEMPLATE)
                    data["cars"][0]["model_displayname"] = label
                    data["drivers"][0]["player_id"] = player
                    data["laps"][0]["time"] = ms
                    (root / "results_current.json").write_text(json.dumps(data))
                    results.collect(lookup, final=True)
                    self.assertFalse(results.pending, preset)
                    expected.append((runtime, label, ms))
                board.submit("name", "Test", wait=True)
                board.discord.sender.submit(lambda: None).result()
                with closing(sqlite3.connect(db)) as sql:
                    self.assertEqual(
                        sql.execute("select car_model,car_name,lap_ms from bests order by id").fetchall(), expected
                    )
                rows = get(public + "/api/leaderboard")["layouts"][0]["entries"]
                self.assertEqual(
                    [(r["car"], r["lap_ms"]) for r in rows], [(label, ms) for _, label, ms in reversed(expected)]
                )
                self.assertTrue(rows[0]["is_mod"])
                self.assertEqual(send.call_count, len(expected))
                for call, (_, label, _) in zip(send.call_args_list, expected):
                    self.assertIn(label, call.args[1])
