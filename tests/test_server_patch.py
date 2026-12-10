import os
from pathlib import Path
import subprocess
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

    def test_other_build_runs_unchanged_and_drops_the_old_copy(self):
        self.executable.write_bytes(b"next release")
        self.copy.write_bytes(PATCHED)

        selected, _ = server_patch.prepare(self.executable, BUILDS)

        self.assertEqual(selected, self.executable)
        self.assertFalse(self.copy.exists())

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
        result = subprocess.run(
            ["bash", "-c", command, "test", str(RUN_SERVER_SCRIPT), str(script), str(self.executable)],
            env=os.environ | {"ACEVO_TRAFFIC_CRASH_FIX": enabled},
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()

    def test_start_script_uses_the_selected_executable(self):
        self.copy.write_bytes(PATCHED)
        chosen = f"print({str(self.copy)!r})"

        self.assertEqual(self.select(chosen), str(self.copy))
        self.assertEqual(self.select(chosen, enabled="false"), str(self.executable))

    def test_start_script_falls_back_to_the_installed_executable(self):
        for patcher in ("raise SystemExit(1)", "print('/missing.exe')", ""):
            with self.subTest(patcher=patcher):
                self.assertEqual(self.select(patcher), str(self.executable))


if __name__ == "__main__":
    unittest.main()
