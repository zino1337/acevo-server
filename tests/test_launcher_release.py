"""Launcher compatibility checks, including optional local captures from the current Steam build."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dashboard import config_io, metadata
from scripts import launch_payloads as lp
from scripts import server_patch


class FreeRoamSpawnTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.profile = self.root / "profile.json"
        self.env = {"EVENT_TYPE": "Free_Roam", "EVENT_TRACK": "Eifel_Freeroam"}
        env = patch.dict(os.environ, {"ACEVO_SERVER_INSTALL_DIR": str(self.root)})
        env.start()
        self.addCleanup(env.stop)

    def test_default_and_all_official_spawn_values(self):
        parks = lp.load_config()["event_catalogs"]["freeroam"][0]["spawns"]
        for name, expected in [(None, -1), ("Random_spawn_point", -1), ("Random spawn point", -1)] + [
            (park["name"], i) for i, park in enumerate(parks)
        ]:
            with self.subTest(name=name):
                env = self.env if name is None else dict(self.env, FREEROAM_SPAWN=name)
                _, season, warnings = lp.build_documents(env)
                self.assertEqual(warnings, [])
                self.assertEqual(season["game_config"]["freeroam_spawn_park"], expected)

    def test_profile_and_dashboard_preserve_named_and_random_spawns(self):
        meta = metadata.build_metadata()
        self.assertEqual(meta["random_spawn"], "Random spawn point")
        self.assertEqual(meta["defaults"]["sessions"]["freeroam"]["spawn"], "Random spawn point")
        for park, index in (("Random spawn point", -1), ("Touristenfahrten", 0), ("Adenau", 2)):
            with self.subTest(park=park):
                form = config_io.effective_runtime_form(self.profile, dict(self.env, FREEROAM_SPAWN=park))
                self.assertEqual(form["sessions"]["freeroam"]["spawn"], park)
                doc = config_io.form_to_launcher(form)
                self.assertEqual(doc["Sessions"]["FreeroamSession"]["SelectedSpawnValue"], park)
                self.assertEqual(config_io.launcher_to_form(doc)["sessions"]["freeroam"]["spawn"], park)
                self.profile.write_text(json.dumps(doc), encoding="utf-8")
                _, season, warnings = lp.build_documents({"SERVER_LAUNCHER_JSON": str(self.profile)})
                self.assertEqual(warnings, [])
                self.assertEqual(season["game_config"]["freeroam_spawn_park"], index)

    def test_capability_refresh_after_update_and_downgrade(self):
        exe = self.root / "AssettoCorsaEVOServer.exe"
        builds = {server_patch.sha256(b.name.encode()): b for b in server_patch.BUILDS.values()}
        with patch.object(server_patch, "BUILDS", builds):
            for version, index in (("0.10.1+release.112", 0), ("0.10.2+release.122", -1), ("0.10.0+release.105", 0)):
                # Replace the installed file even on filesystems with coarse timestamp resolution.
                download = self.root / "download.exe"
                download.write_bytes(version.encode())
                download.replace(exe)
                _, season, warnings = lp.build_documents(self.env)
                self.assertFalse(warnings)
                self.assertEqual(season["game_config"]["freeroam_spawn_park"], index)
                self.assertEqual(bool(metadata.build_metadata()["random_spawn"]), index == -1)
            _, season, warnings = lp.build_documents(dict(self.env, FREEROAM_SPAWN="Random_spawn_point"))
            self.assertTrue(any("FREEROAM_SPAWN" in w for w in warnings))
            self.assertEqual(season["game_config"]["freeroam_spawn_park"], 0)


@unittest.skipUnless(os.environ.get("ACEVO_LAUNCHER_CASES"), "Requires local tools/capture-launcher.ps1 output")
class OfficialLauncherTests(unittest.TestCase):
    def test_current_profiles_and_both_payloads(self):
        root = Path(os.environ["ACEVO_LAUNCHER_CASES"])
        cases = {p.name: p for p in root.iterdir() if p.is_dir()}
        self.assertTrue({"PRACTICE-default", "RACE_WEEKEND-default", "FREEROAM-default"} <= cases.keys())
        for name, case in sorted(cases.items()):
            with self.subTest(case=name):
                env = {"SERVER_LAUNCHER_JSON": str(case / "profile.json")}
                server, season, warnings = lp.build_documents(env)
                self.assertEqual(warnings, [])
                for filename, doc in (("serverconfig", server), ("seasondefinition", season)):
                    expected = json.loads((case / f"{filename}.json").read_bytes())
                    self.assertEqual(lp.decode_payload(lp.encode_payload(doc)), expected, filename)
