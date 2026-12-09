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


class SteamLoginTests(unittest.TestCase):
    def run_updater(self, exit_code=0, **settings):
        with tempfile.TemporaryDirectory() as temp:
            args = Path(temp) / "args"
            steamcmd = Path(temp) / "steamcmd"
            steamcmd.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$ARGS_FILE"\nexit "$STEAM_EXIT"\n')
            steamcmd.chmod(0o755)
            # The installer uses the container's absolute /data path. Only SteamCMD's arguments matter here.
            result = subprocess.run(
                ["bash", "-c", 'mkdir() { :; }; source "$1"', "test", str(steam.UPDATER)],
                env={"PATH": f"{temp}:{os.defpath}", "ARGS_FILE": str(args), "STEAM_EXIT": str(exit_code), **settings},
                capture_output=True,
                text=True,
            )
            return result, args.read_text().splitlines() if args.exists() else []

    def test_password_and_cached_login_arguments(self):
        cached = ["+@NoPromptForPassword", "1", "+login", "user"]
        password = ["+login", "user", "test pass"]
        for settings, login in [
            ({}, cached),
            ({"STEAM_PASSWORD": "", "STEAM_AUTH_CODE": "old"}, cached),
            ({"STEAM_PASSWORD": "test pass"}, password),
            ({"STEAM_PASSWORD": "test pass", "STEAM_AUTH_CODE": "fresh"}, [*password, "fresh"]),
        ]:
            with self.subTest(settings=settings):
                result, args = self.run_updater(STEAM_USERNAME="user", STEAM_VALIDATE="true", **settings)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    args,
                    ["+@sSteamCmdForcePlatformType", "windows", "+force_install_dir", "/data/server"]
                    + login
                    + ["+app_update", steam.APP_ID, "validate", "+quit"],
                )

    def test_username_required_and_cache_miss_explains_recovery(self):
        result, args = self.run_updater(STEAM_PASSWORD="test")
        self.assertEqual(result.returncode, 2)
        self.assertIn("STEAM_USERNAME", result.stderr)
        self.assertEqual(args, [])

        result, _ = self.run_updater(exit_code=5, STEAM_USERNAME="user")
        self.assertEqual(result.returncode, 5)
        self.assertIn("Set STEAM_PASSWORD", result.stderr)
        self.assertIn("recreate the container", result.stderr)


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

    def test_installer_reports_actionable_failures_without_raw_steam_output(self):
        for password, code, output, hint in [
            ("", 2, b"", "Set STEAM_USERNAME"),
            ("", 5, b"FAILED (No cached credentials and @NoPromptForPassword is set)", "Set STEAM_PASSWORD"),
            ("", 5, b"Account Logon Denied", "recreate the container"),
            ("", 5, b"FAILED (Rate Limit Exceeded)", "limiting sign-ins"),
            ("test", 5, b"FAILED (Invalid Login Auth Code)", "Steam Guard"),
            ("test", 5, b"FAILED", "sign in"),
            ("", 8, b"", "owns"),
            ("", 12, b"", "server logs"),
        ]:
            with (
                self.subTest(code=code, hint=hint),
                patch.dict(os.environ, {"STEAM_PASSWORD": password}),
                patch.object(steam.subprocess, "run") as run,
            ):
                run.return_value = subprocess.CompletedProcess([], code, stdout=output + b" private-account")
                with self.assertRaises(steam.InstallError) as raised:
                    steam.install()
                self.assertIn(hint, str(raised.exception))
                self.assertNotIn("private-account", str(raised.exception))
                self.assertNotIn("exit", str(raised.exception))
                self.assertEqual(raised.exception.exit_code, code)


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

    def test_retry_after_failure_without_reloading_or_submitting_twice(self):
        control._update = {"state": "updating", "installed": 12, "latest": 15}
        with (
            patch.object(steam, "install", side_effect=steam.InstallError("Try again later.", 5)),
            patch.object(steam, "installed_build", return_value=12),
        ):
            control._install_build(15, False)
            self.assertEqual(control.check_update()["state"], "available")
            self.assertEqual(control.status()["update"]["error"], "Try again later.")
            self.assertIn("SteamCMD exit 5", control.logs()["lines"])
            with patch.object(control.threading, "Thread") as thread:
                self.assertTrue(control.install_update()["ok"])
                self.assertFalse(control.install_update()["ok"])
                thread.assert_called_once()

    def test_resume_partial_download_only_after_a_verified_attempt(self):
        with patch.object(steam, "installed_build", return_value=None), patch.object(control.threading, "Thread"):
            control._update = {"state": "available", "installed": 12, "latest": 15}
            self.assertFalse(control.install_update()["ok"])
            control._update = {"state": "updating", "installed": 12, "latest": 15}
            with patch.object(steam, "install", side_effect=RuntimeError("Interrupted")):
                control._install_build(15, False)
            control._check_builds()
            self.assertTrue(control.install_update()["ok"])

    def test_failures_preserve_target_and_log_the_failed_step(self):
        for installed, failure, error in [
            (12, RuntimeError("SteamCMD failed"), "SteamCMD failed"),
            (12, None, "verified"),
            (15, None, "could not restart"),
        ]:
            control._update = {"state": "updating", "installed": 12, "latest": 15}
            with (
                patch.object(steam, "install", side_effect=failure),
                patch.object(steam, "installed_build", return_value=installed),
                patch.object(control, "_stop_locked"),
                patch.object(control, "_start_locked", return_value={"ok": False, "error": "test restart"}) as start,
            ):
                control._install_build(15, True)
                self.assertEqual(control._update["state"], "current" if installed == 15 else "available")
                self.assertIn(error, control._update["error"])
                self.assertIn(error, control.logs()["lines"])
                self.assertEqual(start.called, installed == 15)
                if installed == 15:
                    self.assertFalse(control.install_update()["ok"])
                    self.assertIn("test restart", control.logs()["lines"])
