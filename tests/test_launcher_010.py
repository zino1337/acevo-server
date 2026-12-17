"""Parity with the official 0.10 launcher when its local captures are available."""

import csv
import json
import os
import shlex
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from dashboard import config_io, metadata
from scripts import launch_payloads as lp


class WindowsLauncher010Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence_dir = Path(__file__).parent / "fixtures" / "launcher-0.10-local"
        evidence = cls.evidence_dir / "ACEVO-0.10-27201407-Launcher.zip"
        cls.archive = None
        if not evidence.exists():
            return
        cls.archive = zipfile.ZipFile(evidence)
        cls.addClassCleanup(cls.archive.close)
        with (evidence.parent / "vehicle-scores.csv").open(encoding="utf-8") as file:
            cls.scores = list(csv.DictReader(file))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.profile = self.root / "server_launcher.json"
        self.enter_isolated_env = patch.dict(
            os.environ, {"ACEVO_SERVER_INSTALL_DIR": str(self.root), "ACEVO_MODS_DIR": str(self.root / "mods")}
        )
        self.enter_isolated_env.start()
        self.addCleanup(self.enter_isolated_env.stop)

    def capture(self, name):
        if self.archive is None:
            self.skipTest("Requires local Windows launcher captures in tests/fixtures/launcher-0.10-local")
        return self.archive.read(name)

    def reference(self, name):
        return json.loads(self.capture(name).decode("utf-8-sig"))

    def open_profile(self, name):
        self.profile.write_bytes(self.capture("profiles/" + name + ".json"))

    def build(self, **overrides):
        return lp.build_documents(
            ({"SERVER_LAUNCHER_JSON": str(self.profile)} if self.profile.exists() else {}) | overrides
        )

    def assert_sample(self, name, **overrides):
        server, season, warnings = self.build(**overrides)
        self.assertEqual(server, self.reference(f"samples/{name}/serverconfig.json"))
        expected = self.reference(f"samples/{name}/seasondefinition.json")
        # The Windows launcher stores these continuous sliders as single-precision floats.
        for key in ("stability_control", "stability_control_min", "stability_control_max", "damage_rate"):
            self.assertAlmostEqual(season["asssist_preset"].pop(key), expected["asssist_preset"].pop(key), delta=1e-7)
        self.assertEqual(season, expected)
        return warnings

    def test_native_saved_profiles(self):
        for sample in self.reference("index.json")["samples"]:
            if "profile" not in sample:
                continue
            with self.subTest(sample=sample["sample"]):
                self.profile.write_bytes(self.archive.read(sample["profile"]))
                override = {"RACE_MANDATORY_PITSTOP_ENABLED": "true"} if sample["sample"] == "race-pit-1201-on" else {}
                self.assert_sample(sample["sample"], **override)

    def test_combined_eifel_uses_the_named_reference_for_each_field(self):
        self.open_profile("freeroam")
        server, season, warnings = self.build(
            FREEROAM_TRAFFIC_MODE="Realistic",
            FREEROAM_SPAWN="Adenau",
            FREEROAM_HOUR="18",
            FREEROAM_MINUTE="2",
            FREEROAM_TIME_MULTIPLIER="48",
            FREEROAM_TRAFFIC_QUANTITY="Low",
            FREEROAM_ENABLE_TRAFFIC_COLLISIONS="false",
            SERVER_MAX_PLAYERS="25",
        )
        self.assertEqual(server["max_players"], 24)
        cases = {
            "traffic_mode": "freeroam-realistic",
            "spawn_park": "spawn-02",
            "traffic_quantity": "traffic-low",
            "enable_traffic_collisions": "collisions-off",
            "time_of_day": "eifel-clock-confirmed",
        }
        for suffix, name in cases.items():
            key = "freeroam_" + suffix
            self.assertEqual(
                season["game_config"][key], self.reference(f"samples/{name}/seasondefinition.json")["game_config"][key]
            )

    def test_circuit_ignition_against_separate_windows_commands(self):
        for mode in ("practice", "race-time-standing"):
            self.open_profile(mode)
            args = shlex.split((self.evidence_dir / (mode + "-ignition-off.command.txt")).read_text())
            server, season, _ = self.build(EVENT_ASSIST_AUTOMATIC_IGNITION="Off")
            self.assertEqual(server, lp.decode_payload(args[1]))
            self.assertEqual(season, lp.decode_payload(args[3]))

    def test_restrictor_values_round_trip_as_in_the_windows_command(self):
        for value in ("0.1", "1", "10", "17.5"):
            with self.subTest(value=value):
                profile = self.reference("profiles/practice.json")
                for car in profile["Event"]["Cars"]:
                    car["restrictor"] = car["Restrictor"] = float(value)
                self.profile.write_text(json.dumps(profile), encoding="utf-8")
                args = shlex.split((self.evidence_dir / f"practice-restrictor-{value}.command.txt").read_text())
                server, season, _ = self.build()
                self.assertEqual(server, lp.decode_payload(args[1]))
                self.assertEqual(season, lp.decode_payload(args[3]))

    def test_individual_assist_commands_in_capture_order(self):
        keys = {
            "ignition": "automatic_ignition",
            "gearbox": "automatic_gearbox",
            "pit-limiter": "automatic_pit_limiter",
            "clutch": "automatic_clutch",
            "clutch-on-start": "automatic_clutch_on_start",
            "standing-start": "standing_start_assist",
            "blip": "automatic_blip",
            "lights": "automatic_lights",
            "wipers": "automatic_wipers",
        }
        self.open_profile("freeroam")
        settings = {}
        for value in ("off", "on"):
            for name, key in keys.items():
                with self.subTest(value=value, control=name):
                    settings["EVENT_ASSIST_" + key.upper()] = value
                    _, season, _ = self.build(**settings)
                    self.assertEqual(
                        season["asssist_preset"],
                        self.reference(f"samples/assist-{name}-{value}/seasondefinition.json")["asssist_preset"],
                    )

    def test_weather_grip_and_traffic_commands_without_profiles(self):
        self.open_profile("freeroam")
        for sample in self.reference("index.json")["samples"]:
            name = sample["sample"]
            if "profile" in sample or name.startswith("assist-"):
                continue
            if name.startswith("eifel-weather-"):
                overrides = {"EVENT_WEATHER": name.removeprefix("eifel-weather-").replace("-", "_")}
            elif name.startswith("eifel-grip-"):
                overrides = {
                    "EVENT_INITIAL_GRIP": name.removeprefix("eifel-grip-"),
                    "EVENT_WEATHER": "Heavy_Rain",
                    "EVENT_WEATHER_BEHAVIOUR": "Dynamic",
                }
            else:
                self.assertEqual(name, "freeroam-realistic")
                overrides = {"FREEROAM_TRAFFIC_MODE": "Realistic"}
            with self.subTest(sample=name):
                self.assert_sample(name, **overrides)

    def test_event_catalogs_resolve_every_track(self):
        meta = metadata.build_metadata()
        for mode, count in (("practice", 36), ("race_weekend", 35), ("freeroam", 1)):
            events = self.reference(f"catalogs/events_{mode}.json")["events"]
            self.assertEqual(len(events), count)
            self.assertEqual(len(meta["tracks"][mode]), count)
            for event, option in zip(events, meta["tracks"][mode]):
                with self.subTest(mode=mode, event=event["event_name"]):
                    server, season, _ = self.build(
                        EVENT_TYPE="Free_Roam" if mode == "freeroam" else mode,
                        EVENT_TRACK=lp.track_env_token(event),
                        SERVER_MAX_PLAYERS="200",
                    )
                    self.assertEqual(season["event"]["event_name"], event["event_name"])
                    self.assertEqual(option["token"], lp.track_token(event))
                    self.assertEqual(server["max_players"], event["max_pit_slot"])

    def test_catalog_with_or_without_the_installed_file(self):
        expected = {car["name"]: car for car in self.reference("catalogs/cars.json")["cars"]}
        for installed in (False, True):
            if installed:
                (self.root / "cars.json").write_bytes(self.archive.read("catalogs/cars.json"))
            cfg = lp.load_config()
            cars = {r["internal_name"]: r for r in cfg["cars_data"]}
            self.assertEqual(set(cars), set(expected))
            self.assertEqual(len({r["runtime_name"] for r in cars.values()}), 77)
            for score in self.scores:
                ref = expected[score["preset"]]
                car = cars[score["preset"]]
                self.assertEqual(car["runtime_name"], score["runtime_model"])
                # The bundled catalog advances with Steam. Installing the old catalog must restore its exact scores.
                if installed:
                    self.assertEqual(f"{car['performance_indicator']:.1f}", score["score_0_10_1dp"])
                    self.assertEqual(car["performance_indicator"], ref["performance_indicator"])
                for key in ("display_name", "property_1", "property_2", "property_3"):
                    self.assertEqual(car[key], ref[key])
                if score["change"] == "added":
                    selected, _, warnings = self.build(EVENT_CARS=score["event_cars_token"])
                    self.assertEqual(warnings, [])
                    self.assertEqual({c["car_name"] for c in selected["allowed_cars_list_full"]}, {score["preset"]})

    def test_dashboard_round_trip_preserves_native_assists_and_mode_settings(self):
        sample = Path(__file__).parent / "fixtures" / "server_launcher_windows_sample.json"
        profile = json.loads(sample.read_bytes())
        profile["Event"]["IdealLineValue"] = "RacingSetting_ON"
        self.profile.write_text(json.dumps(profile), encoding="utf-8")
        env = {"SERVER_LAUNCHER_JSON": str(self.profile)}
        original = self.build()[1]
        form = config_io.effective_runtime_form(self.profile, env)
        form["server"]["server_name"] = "Dashboard test"
        self.assertEqual(config_io.validate(form, env=env)["warnings"], [])
        self.assertTrue(config_io.save(form, self.profile, env=env)["ok"])
        self.assertEqual(self.build()[1], original)
        config_io.save_profile("drive", form, self.profile)
        reloaded = config_io.load_profile("drive", self.profile)
        self.assertEqual(reloaded["event"]["ideal_line"], "RacingSetting_ON")
        self.assertTrue(config_io.apply(reloaded, self.profile, env=env)["ok"])
        self.assertEqual(self.build()[1], original)

    def test_source_precedence_warnings_and_circuit_weather(self):
        self.open_profile("spawn-05")
        original = self.profile.read_bytes()
        env = {
            "SERVER_LAUNCHER_JSON": str(self.profile),
            "FREEROAM_SPAWN": "Adenau",
            "EVENT_ASSIST_AUTOMATIC_IGNITION": "On",
            "RACE_START_MODE": "RollingStart_Full",
        }
        form = config_io.effective_runtime_form(self.profile, env)
        self.assertEqual(form["sessions"]["freeroam"]["spawn"], "Adenau")
        self.assertEqual(form["event"]["automatic_ignition"], "RacingSetting_ON")
        config_io.set_config_source("dashboard", self.profile, env)
        form = config_io.effective_runtime_form(self.profile, env)
        self.assertEqual(
            form["sessions"]["freeroam"]["spawn"],
            self.reference("profiles/spawn-05.json")["Sessions"]["FreeroamSession"]["SelectedSpawnValue"],
        )
        self.assertEqual(self.profile.read_bytes(), original)
        conflicts = config_io.validate(form, env=env)["env_conflicts"]
        self.assertIn("FREEROAM_SPAWN", conflicts)
        self.assertNotIn("RACE_START_MODE", conflicts)
        config_io.set_config_source("env", self.profile, env)
        _, season, warnings = self.build(
            FREEROAM_SPAWN="Unknown park", FREEROAM_TRAFFIC_MODE="Invalid", EVENT_WEATHER="Damp"
        )
        self.assertEqual(season["game_type"], lp.FREE_ROAM)
        self.assertEqual(season["game_config"]["freeroam_spawn_park"], -1)
        self.assertEqual(season["weather_type"], "GameModeSelectionWeatherType_CLEAR")
        for key in ("FREEROAM_SPAWN", "FREEROAM_TRAFFIC_MODE", "EVENT_WEATHER"):
            self.assertTrue(any(key in w for w in warnings))
        for mode in ("practice", "race-time-standing"):
            original = self.reference("profiles/" + mode + ".json")
            original["Event"]["SelectedWeatherTypeValue"] = "GameModeSelectionWeatherType_DAMP"
            self.profile.write_text(json.dumps(original), encoding="utf-8-sig")
            form = config_io.effective_runtime_form(self.profile, {"SERVER_LAUNCHER_JSON": str(self.profile)})
            self.assertEqual(form["event"]["weather"], "GameModeSelectionWeatherType_DAMP")
            form["server"]["server_name"] = "Circuit"
            config_io.save(form, self.profile, env={})
            self.assertEqual(self.build()[1]["weather_type"], "GameModeSelectionWeatherType_DAMP")
            form = config_io.load_saved(self.profile)
            form["event"]["weather"] = "GameModeSelectionWeatherType_RAIN"
            config_io.save(form, self.profile, env={})
            self.assertEqual(self.build()[1]["weather_type"], "GameModeSelectionWeatherType_RAIN")

    def test_rolling_start_on_an_ineligible_custom_track(self):
        _, season, warnings = self.build(
            EVENT_TYPE="Race_Weekend", EVENT_TRACK="Test|Custom|Race|1000", RACE_START_MODE="RollingStart_Full"
        )
        self.assertEqual(season["game_config"]["race_start_mode"], "Standing_Grid")
        self.assertTrue(any("RACE_START_MODE" in w for w in warnings))

    def test_new_variant_restrictions_and_exclusion(self):
        form = config_io.effective_runtime_form(self.profile, {"EVENT_TYPE": "Free_Roam", "EVENT_CARS": "All"})
        for car in form["cars"]:
            car["is_selected"] = car["name"].startswith("preset_puro_")
            if car["name"] == "preset_puro_mech_2":
                car.update(ballast=13, restrictor=17.5)
        config_io.save(form, self.profile, env={})
        selected = self.build()[0]["allowed_cars_list_full"]
        self.assertEqual({car["car_name"] for car in selected}, {"preset_puro_mech_1", "preset_puro_mech_2"})
        self.assertIn({"car_name": "preset_puro_mech_2", "ballast": 13, "restrictor": 17.5}, selected)
        self.assertEqual(
            self.build(EVENT_BAN_CARS="Ferrari_Purosangue_Standard")[0]["allowed_cars_list_full"], [selected[1]]
        )
