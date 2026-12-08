import os
import subprocess
import tempfile
import threading
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

from dashboard import server_control as control
from dashboard import steam_update as steam


def keyvalues(keys, fields):
    return "".join(f'"{key}"\n{{\n' for key in keys) + fields + "\n" + "}\n" * len(keys)


class SteamBuildTests(unittest.TestCase):
    def test_only_complete_install_of_this_app_counts(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(steam, "MANIFEST", Path(temp) / "manifest"):
            self.assertIsNone(steam.installed_build())
            for app, flag, expected in [
                (steam.APP_ID, "4", 12),
                (steam.APP_ID, "6", 12),
                (steam.APP_ID, "1026", None),
                ("12", "4", None),
            ]:
                steam.MANIFEST.write_text(
                    keyvalues(["AppState"], f'"appid" "{app}"\n"StateFlags" "{flag}"\n"buildid" "12"')
                )
                self.assertEqual(steam.installed_build(), expected)

    def test_anonymous_login_and_public_branch_are_required(self):
        output = "Connecting anonymously to Steam Public...\x1b[0mOK\n" + keyvalues(
            [steam.APP_ID, "depots", "branches"],
            keyvalues(["beta"], '"buildid" "999"') + keyvalues(["public"], '"buildid" "15"'),
        )
        with patch.object(steam.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, stdout=output)
            self.assertEqual(steam.public_build(), 15)
            self.assertIn("anonymous", run.call_args.args[0])
            self.assertNotEqual(run.call_args.kwargs["env"]["HOME"], os.environ.get("HOME"))
            run.return_value.stdout = output.replace("OK", "FAILED")
            self.assertIsNone(steam.public_build())


class DashboardUpdateTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for name, value in (("_update", {"state": "unknown"}), ("_checked_at", 0), ("_shutting_down", False)):
            stack.enter_context(patch.object(control, name, value))
        temp = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.object(control, "LOG_FILE", Path(temp) / "log"))

    def test_comparison_and_failure(self):
        for local, public, expected in [
            (10, 11, "available"),
            (10, 10, "current"),
            (11, 10, "current"),
            (None, 12, "unknown"),
            (10, None, "unknown"),
        ]:
            with (
                patch.object(steam, "installed_build", return_value=local),
                patch.object(steam, "public_build", return_value=public) as query,
            ):
                control._check_builds()
                self.assertEqual(control._update["state"], expected)
                self.assertEqual(query.called, local is not None)

    def test_concurrent_checks_share_worker_cache_success_and_retry_failure_on_open(self):
        entered, release = threading.Event(), threading.Event()

        def latest():
            entered.set()
            release.wait(5)
            return 15

        with (
            patch.object(steam, "installed_build", return_value=12),
            patch.object(steam, "public_build", side_effect=latest) as query,
        ):
            self.assertEqual(control.check_update()["state"], "checking")
            self.assertTrue(entered.wait(2))
            self.assertEqual(control.check_update()["state"], "checking")
            release.set()
            for t in threading.enumerate():
                if "_check_builds" in t.name:
                    t.join(3)
            self.assertEqual(control.check_update()["state"], "available")
            query.assert_called_once()
            control._update = {"state": "unknown"}
            self.assertEqual(control.check_update()["state"], "checking")
            for t in threading.enumerate():
                if "_check_builds" in t.name:
                    t.join(3)
            self.assertEqual(query.call_count, 2)

    def test_install_checks_manifest_confirmation_and_competing_actions(self):
        control._update = {"state": "available", "installed": 12, "latest": 15}
        with (
            patch.object(steam, "installed_build", return_value=12),
            patch.object(control, "_running_locked", return_value=True),
            patch.object(control.threading, "Thread") as thread,
        ):
            self.assertFalse(control.install_update()["ok"])
            thread.assert_not_called()
            self.assertTrue(control.install_update(True)["ok"])
            thread.assert_called_once()
            self.assertEqual(control.check_update()["state"], "updating")
            for action in (control.start, control.stop, control.restart, control.install_update):
                self.assertFalse(action()["ok"])
            write_config = Mock()
            self.assertFalse(control.apply_configuration(write_config)["ok"])
            write_config.assert_not_called()
        control._update = {"state": "available", "installed": 12, "latest": 15}
        with patch.object(steam, "installed_build", return_value=16):
            self.assertFalse(control.install_update(True)["ok"])
            self.assertEqual(control._update["state"], "current")

    def test_only_resume_a_previously_running_game_after_verified_install(self):
        for running in (True, False):
            with (
                patch.object(steam, "install") as install,
                patch.object(steam, "installed_build", return_value=16),
                patch.object(control, "_stop_locked") as stop,
                patch.object(control, "_start_locked", return_value={"ok": True}) as start,
            ):
                control._install_build(15, running)
                self.assertEqual(control._update, {"state": "current", "installed": 16, "latest": 15})
                self.assertEqual(stop.called, running)
                self.assertEqual(start.called, running)
                install.assert_called_once()

    def test_failures_visible_and_logged(self):
        for installed, failure, error in [
            (15, RuntimeError("SteamCMD failed"), "SteamCMD failed"),
            (12, None, "verified"),
            (15, None, "restart failed"),
        ]:
            with (
                patch.object(steam, "install", side_effect=failure),
                patch.object(steam, "installed_build", return_value=installed),
                patch.object(control, "_stop_locked"),
                patch.object(control, "_start_locked", return_value={"ok": False, "error": "test restart"}) as start,
            ):
                control._install_build(15, True)
                self.assertEqual(control._update["state"], "error")
                self.assertIn(error, control._update["error"])
                self.assertIn(error, control.logs()["lines"])
                self.assertEqual(start.called, error == "restart failed")
