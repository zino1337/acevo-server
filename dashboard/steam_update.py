"""Read the installed and public dedicated-server builds and run the existing installer."""

import os
import re
import subprocess
import tempfile
from pathlib import Path

APP_ID = "4564210"
MANIFEST = Path(f"/data/server/steamapps/appmanifest_{APP_ID}.acf")
UPDATER = Path(__file__).resolve().parents[1] / "scripts" / "update.sh"
_check_home = None


def _fields(text, path):
    """Read direct scalar fields of one Steam KeyValues block."""
    stack = []
    section = None
    fields = {}
    for line in text.splitlines():
        line = line.strip()
        if line == "{":
            stack.append(section)
        elif line == "}" and stack:
            stack.pop()
        elif key := re.fullmatch(r'"([^"]+)"', line):
            section = key[1]
        elif stack == path and (pair := re.fullmatch(r'"([^"]+)"\s+"([^"]*)"', line)):
            fields[pair[1]] = pair[2]
    return fields


def _build(fields):
    value = fields.get("buildid", "")
    return int(value) if re.fullmatch(r"[1-9][0-9]{0,18}", value) else None


def installed_build():
    try:
        fields = _fields(MANIFEST.read_text(encoding="utf-8", errors="replace"), ["AppState"])
    except OSError:
        return None
    # Steam can mark a fully installed build (4) as needing an update (4 | 2).
    if fields.get("appid") == APP_ID and fields.get("StateFlags") in ("4", "6"):
        return _build(fields)
    return None


def public_build():
    global _check_home
    if _check_home is None:
        _check_home = tempfile.TemporaryDirectory(prefix="acevo-steam-check-")
    env = {**os.environ, "HOME": _check_home.name, "XDG_DATA_HOME": str(Path(_check_home.name) / ".local/share")}
    result = subprocess.run(
        [
            "timeout",
            "-k",
            "5",
            "120",
            "steamcmd",
            "+login",
            "anonymous",
            "+app_info_update",
            "1",
            "+app_info_print",
            APP_ID,
            "+quit",
        ],
        cwd=_check_home.name,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    output = re.sub(r"\x1b\[[0-9;]*m", "", result.stdout)
    if result.returncode or not re.search(r"Connecting anonymously to Steam Public\.\.\.\s*OK", output):
        return None
    return _build(_fields(output, [APP_ID, "depots", "branches", "public"]))


class InstallError(RuntimeError):
    def __init__(self, message, exit_code):
        super().__init__(message)
        self.exit_code = exit_code


def install():
    # Steam output may identify the account. Only fixed messages leave this function.
    result = subprocess.run(
        ["bash", str(UPDATER)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    if result.returncode:
        output = result.stdout.lower()
        if b"rate limit exceeded" in output or b"too many login" in output:
            message = "Steam is limiting sign-ins. Wait a while, then select Update again."
        elif result.returncode == 5 and not os.environ.get("STEAM_PASSWORD"):
            message = (
                "Steam could not use the saved login. Set STEAM_PASSWORD, add a fresh STEAM_AUTH_CODE "
                "if requested, and recreate the container."
            )
        elif b"invalid login auth code" in output or b"account logon denied" in output or b"two-factor code" in output:
            message = "Steam needs a valid Steam Guard code. Set STEAM_AUTH_CODE and try again."
        else:
            message = {
                2: "Set STEAM_USERNAME to your Steam account name and recreate the container.",
                5: "Steam could not sign in. Check the configured Steam login and try again.",
                8: "Check that the configured Steam account owns the dedicated server, then try again.",
            }.get(result.returncode, "The game update failed. Check the server logs and try again.")
        raise InstallError(message, result.returncode)
