import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts import server_patch


ROOT = Path(__file__).resolve().parents[1]
RUN_SERVER_SCRIPT = ROOT / "scripts" / "run_server.sh"
ORIGINAL = b"head" + b"\x01\x02\x03" + b"tail"
PATCHED = b"head" + b"\x09\x08\x07" + b"tail"
EDITS = (server_patch.Edit(4, b"\x01\x02\x03", b"\x09\x08\x07"),)
BUILDS = {
    server_patch.sha256(ORIGINAL): server_patch.Build("test", server_patch.sha256(PATCHED), EDITS),
}


class ServerPatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.executable = Path(directory.name) / "AssettoCorsaEVOServer.exe"
        self.copy = self.executable.with_name(server_patch.PATCHED_NAME)

    def test_known_build_starts_a_patched_copy(self):
        self.executable.write_bytes(ORIGINAL)

        for _ in range(2):
            selected, message = server_patch.prepare(self.executable, BUILDS)
            self.assertEqual(selected, self.copy)
            self.assertIn("active", message)
            self.assertEqual(self.copy.read_bytes(), PATCHED)
            self.assertEqual(self.executable.read_bytes(), ORIGINAL)
        self.assertEqual(len(list(self.executable.parent.iterdir())), 2)

    def test_damaged_copy_is_replaced(self):
        self.executable.write_bytes(ORIGINAL)
        self.copy.write_bytes(b"damaged")

        server_patch.prepare(self.executable, BUILDS)

        self.assertEqual(self.copy.read_bytes(), PATCHED)

    def test_unknown_build_cannot_use_the_original_or_a_previous_copy(self):
        self.executable.write_bytes(b"next release")
        self.copy.write_bytes(PATCHED)

        with self.assertRaisesRegex(ValueError, "unsupported server SHA-256"):
            server_patch.prepare(self.executable, BUILDS)

        result = subprocess.run(
            [sys.executable, server_patch.__file__, self.executable], capture_output=True, text=True
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("Game start blocked", result.stderr)
        self.assertEqual(self.executable.read_bytes(), b"next release")

    def test_wrong_output_digest_cannot_install_a_copy(self):
        self.executable.write_bytes(ORIGINAL)
        build = server_patch.Build("test", "0" * 64, EDITS)
        with self.assertRaisesRegex(ValueError, "unexpected checksum"):
            server_patch.prepare(self.executable, {server_patch.sha256(ORIGINAL): build})
        self.assertFalse(self.copy.exists())
        self.assertEqual(self.executable.read_bytes(), ORIGINAL)

    def test_supported_steam_releases_have_verified_copies(self):
        known = {
            "e9140b4beedd9353bbe9550041d486e9c3cef1002ee1766f08801b374c7a4390": (
                "0.10.0+release.105",
                "24d839534629cd58a7922c4fec804d3d6aca90d6a61abf5692be9cbf64d07db7",
            ),
            "5b6a347b257bd45d743629e1eefcf7431fa594f48cc3585228fa8e80f7b82c56": (
                "0.10.1+release.112",
                "be31b0ea3ec8c1f06eddc9fdfcd07aec9943827dbee73dbbb0645716d3f0fab0",
            ),
            "32dd63bc07422ffed83ae62ca6800f7b69cb7fe3d981628a61c0596b9b3cc372": (
                "0.10.2+release.122",
                "da70db98740bf0da18d615bd2e6bd34bc97cadec8165248d495b2a4684891ae2",
            ),
        }
        self.assertEqual(known.keys(), server_patch.BUILDS.keys())
        for digest, expected in known.items():
            build = server_patch.BUILDS[digest]
            self.assertEqual((build.name, build.patched_sha256), expected)
            self.assertEqual(len(build.edits), 9 if build.name == "0.10.2+release.122" else 4)

    def test_release_122_branches_rejoin_the_reviewed_cleanup_paths(self):
        build = server_patch.BUILDS["32dd63bc07422ffed83ae62ca6800f7b69cb7fe3d981628a61c0596b9b3cc372"]
        constructor, trim, lane, removal = build.edits[:4]
        self.assertEqual(constructor.offset + len(constructor.patched), 0xC8C3EB)
        self.assertEqual(trim.offset + 18 + int.from_bytes(trim.patched[14:18], "little", signed=True), 0xCAF751)
        self.assertEqual(lane.offset + 6 + int.from_bytes(lane.patched[2:], "little", signed=True), 0xCCDAE6)
        self.assertEqual(removal.offset + 2 + int.from_bytes(removal.patched[1:], "little", signed=True), 0xCC907C)

    def test_unexpected_bytes_are_rejected(self):
        with self.assertRaises(ValueError):
            server_patch.apply_edits(b"something else", EDITS)

    def test_published_edits_keep_the_code_size(self):
        for build in server_patch.BUILDS.values():
            self.assertRegex(build.patched_sha256, r"\A[0-9a-f]{64}\Z")
            for edit in build.edits:
                self.assertEqual(len(edit.original), len(edit.patched))
                self.assertNotEqual(edit.original, edit.patched)

    def select(self, patcher: str, enabled: str = "true"):
        self.executable.write_bytes(ORIGINAL)
        script = self.executable.with_name("patcher.py")
        script.write_text(patcher)
        command = 'source "$1"; SERVER_PATCHER="$2"; select_dedicated_exe "$3"'
        return subprocess.run(
            ["bash", "-c", command, "test", str(RUN_SERVER_SCRIPT), str(script), str(self.executable)],
            env=os.environ | {"ACEVO_TRAFFIC_CRASH_FIX": enabled},
            capture_output=True,
            text=True,
        )

    def test_start_script_uses_the_selected_executable(self):
        self.copy.write_bytes(PATCHED)
        chosen = f"print({str(self.copy)!r})"

        result = self.select(chosen)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.copy))
        disabled = self.select(chosen, enabled="false")
        self.assertNotEqual(disabled.returncode, 0)
        self.assertEqual(disabled.stdout, "")
        self.assertIn("required", disabled.stderr)

    def test_start_script_blocks_missing_invalid_and_failed_patch_results(self):
        chosen = f"print({str(self.copy)!r})"
        for patcher in ("raise SystemExit(1)", "print('/missing.exe')", "", f"print({str(self.executable)!r})", chosen):
            with self.subTest(patcher=patcher):
                result = self.select(patcher)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
        self.copy.write_bytes(PATCHED)
        self.assertNotEqual(self.select(chosen + "\nraise SystemExit(1)").returncode, 0)

    def test_recovery_stops_when_verification_fails_on_retry(self):
        supervisor = """
source "$1"
SERVER_PAYLOAD=test SEASON_PAYLOAD=test SERVER_RETRY_DELAY_SECONDS=0
EXTRA_ARGS=()
select_dedicated_exe() { [[ "$retry" == 0 ]] || return 1; echo /test/patched.exe; }
run_gracefully() { echo launch; return 3; }
cleanup_runtime() { retry=1; }
start_xvfb() { :; }
retry=0
set +e
run_dedicated_server . test.exe
"""
        result = subprocess.run(
            ["bash", "-c", supervisor, "test", str(RUN_SERVER_SCRIPT)], capture_output=True, text=True, timeout=5
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout.splitlines().count("launch"), 1)


if __name__ == "__main__":
    unittest.main()
