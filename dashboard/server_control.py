"""Supervise the AC EVO server **process** from inside the container.

The dashboard is the container's main process and stays up regardless of the server. It starts
the server by spawning ``scripts/run_server.sh`` in its own process group (so the whole Proton
tree can be signalled), streams its output to a log file, and exposes start/stop/restart/status/
logs. "Apply config" = restart the process, which regenerates the payload from
``server_launcher.json`` and relaunches Proton. No Docker, compose, or socket involved.
"""

from __future__ import annotations

import os
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import live, steam_update
from .leaderboard_log import GameLog, record_boundary
from .practice_results import PracticeResults

REPO_ROOT = Path(__file__).resolve().parent.parent
RUN_SERVER_SCRIPT = Path(os.environ.get("ACEVO_RUN_SERVER", str(REPO_ROOT / "scripts" / "run_server.sh")))
LOG_FILE = Path(os.environ.get("ACEVO_SERVER_LOG", "/data/logs/server.log"))
_TERM_TIMEOUT = 15.0
_GROUP_EXIT_TIMEOUT = 5.0
_RESTART_SETTLE_SECONDS = 1.0
_MAX_LOG_READ = 256 * 1024
_READ_CHUNK = 64 * 1024
_PARTIAL_FLUSH_SECONDS = 0.25
_KILL_SIGNAL = getattr(signal, "SIGKILL", signal.SIGTERM)

_lock = threading.RLock()
_update = {"state": "unknown"}
_checked_at = 0.0
_shutting_down = False
_proc: subprocess.Popen | None = None
_last_exit: int | None = None
_log_thread: threading.Thread | None = None
standings = None
_active_reader = None
_reader_lock = threading.Lock()


def _new_reader(directory=None):
    global _active_reader

    def submit(op, data):
        with _reader_lock:
            if standings is not None and _active_reader is reader:
                standings.submit(op, data)

    reader = GameLog(submit)
    with _reader_lock:
        _active_reader = reader
        if standings is not None:
            standings.submit("layout", None)
            standings.submit("models")
    if directory is not None:
        reader.results = PracticeResults(directory.name, submit)
        reader.results.thread.start()
    return reader


def _write_stdout(data: bytes) -> None:
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is not None:
        buffer.write(data)
        buffer.flush()
        return
    sys.stdout.write(data.decode("utf-8", errors="replace"))
    sys.stdout.flush()


def _read_output(stream):
    """Read whatever is available, without waiting for a trailing newline."""
    try:
        fd = stream.fileno()
    except (AttributeError, OSError, ValueError):
        fd = None
    if fd is not None:
        while True:
            try:
                readable, _, _ = select.select([fd], [], [], _PARTIAL_FLUSH_SECONDS)
                break
            except InterruptedError:
                continue
        if not readable:
            return None  # idle partial line: let the caller flush it
        try:
            return os.read(fd, _READ_CHUNK)
        except OSError:
            return b""
    read1 = getattr(stream, "read1", None) or stream.read
    return read1(_READ_CHUNK)


def _tee_output(
    proc: subprocess.Popen, log_file: Path, generation: int | None = None, reader=None, directory=None
) -> None:
    if proc.stdout is None:
        return
    reader = reader or _new_reader()
    try:
        with open(log_file, "ab", buffering=0) as log_fh:

            def emit(chunk):
                try:
                    if reader.consume(chunk):
                        return
                except (ValueError, TypeError, RecursionError):
                    pass
                log_fh.write(chunk)
                try:
                    live.consume_line(chunk, generation)
                except Exception:  # noqa: BLE001 - live data must never affect the server process
                    pass
                _write_stdout(chunk)

            pending = bytearray()
            while True:
                chunk = _read_output(proc.stdout)
                if chunk is None:
                    if pending:
                        emit(bytes(pending) + b"\n")
                        pending.clear()
                    poll = getattr(proc, "poll", None)
                    if poll is not None and poll() is not None:
                        break
                    continue
                if not chunk:
                    if pending:
                        emit(bytes(pending) + b"\n")
                    break
                if isinstance(chunk, str):
                    chunk = chunk.encode("utf-8", errors="replace")
                pending.extend(chunk)
                while pending:
                    end = pending.find(b"\n")
                    # The game sometimes writes a line without its newline. If the
                    # next record starts right after it, keep both lines intact.
                    prefix = bytes(pending[:end]) if end >= 0 else bytes(pending)
                    split = record_boundary(prefix)
                    if split is not None:
                        emit(bytes(pending[:split]) + b"\n")
                        del pending[:split]
                        continue
                    if end < 0:
                        break
                    emit(bytes(pending[: end + 1]))
                    del pending[: end + 1]
    finally:
        reader.finish()
        if directory is not None:
            directory.cleanup()
        try:
            proc.stdout.close()
        except (AttributeError, OSError):
            pass


def _running_locked() -> bool:
    """Caller holds ``_lock``. Reaps a finished child and records its exit code."""
    global _proc, _last_exit, _log_thread
    if _proc is None:
        return False
    if _proc.poll() is None:
        return True
    _last_exit = _proc.returncode
    if _log_thread is not None:
        _log_thread.join(timeout=0.2)
        _log_thread = None
    _proc = None
    live.reset()
    return False


def _signal_group(pid: int, sig: int) -> None:
    try:
        os.killpg(pid, sig)  # pid == process-group id (start_new_session)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            os.kill(pid, sig)
        except OSError:
            pass


def _process_group_exists(pid: int) -> bool:
    try:
        os.killpg(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _wait_process_group_exit(pid: int) -> None:
    deadline = time.monotonic() + _GROUP_EXIT_TIMEOUT
    while _process_group_exists(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    if _process_group_exists(pid):
        _signal_group(pid, _KILL_SIGNAL)
        kill_deadline = time.monotonic() + 1.0
        while _process_group_exists(pid) and time.monotonic() < kill_deadline:
            time.sleep(0.05)


def start() -> dict:
    with _lock:
        if _update["state"] == "updating":
            return {"ok": False, "error": "Game server update in progress."}
        result = _start_locked()
        if result["ok"] and _update["state"] == "current":
            _update.pop("error", None)
        return result


def _start_locked():
    global _proc, _last_exit, _log_thread
    if _running_locked():
        return {"ok": True, "running": True, "message": "server already running"}
    if not RUN_SERVER_SCRIPT.exists():
        return {"ok": False, "error": f"run script not found: {RUN_SERVER_SCRIPT}"}
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "wb", buffering=0):
            pass  # fresh log per server run
        generation = live.reset()
    except OSError as exc:
        return {"ok": False, "error": f"cannot open log file {LOG_FILE}: {exc}"}
    directory = None
    try:
        env = os.environ.copy()
        if standings is not None:
            directory = tempfile.TemporaryDirectory(prefix="acevo-practice-")
            env["_ACEVO_PRACTICE_RESULTS"] = directory.name
        _proc = subprocess.Popen(  # noqa: S603 - fixed script path, no shell
            ["/usr/bin/env", "bash", str(RUN_SERVER_SCRIPT)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            cwd=str(REPO_ROOT),
            env=env,
            start_new_session=True,  # own process group so we can signal the whole Proton tree
        )
    except OSError as exc:
        if directory is not None:
            directory.cleanup()
        return {"ok": False, "error": str(exc)}
    _log_thread = threading.Thread(
        target=_tee_output, args=(_proc, LOG_FILE, generation, _new_reader(directory), directory), daemon=True
    )
    _log_thread.start()
    _last_exit = None
    return {"ok": True, "running": True, "pid": _proc.pid}


def stop() -> dict:
    with _lock:
        if _update["state"] == "updating":
            return {"ok": False, "error": "Game server update in progress."}
        return _stop_locked()


def _stop_locked():
    global _proc, _last_exit, _log_thread
    if not _running_locked():
        live.reset()
        return {"ok": True, "running": False, "message": "server not running"}
    pid = _proc.pid
    _signal_group(pid, signal.SIGTERM)
    deadline = time.monotonic() + _TERM_TIMEOUT
    while time.monotonic() < deadline and _proc.poll() is None:
        time.sleep(0.3)
    if _proc.poll() is None:
        _signal_group(pid, _KILL_SIGNAL)
    try:
        _last_exit = _proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        _last_exit = None
    _wait_process_group_exit(pid)
    if _log_thread is not None:
        _log_thread.join(timeout=2)
    _log_thread = None
    _proc = None
    live.reset()
    return {"ok": True, "running": False}


def restart() -> dict:
    """Apply config: stop the server, then start it (regenerates payload from server_launcher.json)."""
    with _lock:
        if _update["state"] == "updating":
            return {"ok": False, "error": "Game server update in progress."}
        stop()
        time.sleep(_RESTART_SETTLE_SECONDS)
        return start()


def status() -> dict:
    with _lock:
        running = _running_locked()
        return {
            "running": running,
            "state": "running" if running else "stopped",
            "pid": _proc.pid if running and _proc is not None else None,
            "last_exit_code": _last_exit,
            "update": _update.copy(),
        }


def logs(tail: int = 200) -> dict:
    try:
        if not LOG_FILE.exists():
            return {"ok": True, "lines": "", "message": "no server log yet — start the server"}
        size = LOG_FILE.stat().st_size
        with open(LOG_FILE, "rb") as handle:
            if size > _MAX_LOG_READ:
                handle.seek(size - _MAX_LOG_READ)
            data = handle.read()
        text = data.decode("utf-8", errors="replace")
        lines = text.splitlines()[-int(tail) :]
        return {"ok": True, "lines": "\n".join(lines)}
    except OSError as exc:
        return {"ok": False, "error": str(exc), "lines": ""}


def apply_configuration(write_config, *args, **kwargs):
    with _lock:
        if _update["state"] == "updating":
            return {"ok": False, "error": "Game server update in progress."}
        result = write_config(*args, **kwargs)
        if result.get("ok"):
            result["restarted"] = status()["running"]
            if result["restarted"]:
                result["server"] = restart()
                if not result["server"].get("ok"):
                    result.update(ok=False, error=result["server"].get("error", "Server restart failed."))
        return result


def check_update():
    global _update
    with _lock:
        state = _update["state"]
        if state in ("checking", "updating") or (
            state in ("available", "current") and time.monotonic() - _checked_at < 300
        ):
            return _update.copy()
        _update = {**_update, "state": "checking"}
        threading.Thread(target=_check_builds, daemon=True).start()
        return _update.copy()


def _check_builds():
    global _update, _checked_at
    installed = steam_update.installed_build()
    try:
        latest = steam_update.public_build() if installed else None
    except (OSError, subprocess.SubprocessError):
        latest = None
    with _lock:
        previous = _update
        retry = previous.get("error") and previous.get("installed") and previous["installed"] < previous["latest"]
        if retry:
            installed = installed or previous["installed"]
            latest = latest or previous["latest"]
        state = "unknown"
        if installed and latest:
            state = "available" if latest > installed else "current"
        _update = {"state": state, "installed": installed, "latest": latest}
        if retry and state == "available":
            _update["error"] = previous["error"]
        _checked_at = time.monotonic()


def install_update(allow_stop=False):
    global _update
    with _lock:
        if _update["state"] != "available" or _shutting_down:
            return {"ok": False, "error": "No verified update available."}
        installed = steam_update.installed_build()
        target = _update["latest"]
        # A failed download can leave a partial manifest. SteamCMD can resume the verified update.
        if installed is None and _update.get("error"):
            installed = _update["installed"]
        if not installed or installed >= target:
            _update = {"state": "current" if installed else "unknown", "installed": installed, "latest": target}
            return {"ok": False, "error": "No verified update available."}
        running = _running_locked()
        if running and not allow_stop:
            return {"ok": False, "error": "The server is running. Confirm the update to disconnect players."}
        _update = {"state": "updating", "installed": installed, "latest": target}
        threading.Thread(target=_install_build, args=(target, running), daemon=True).start()
        return {"ok": True}


def _install_build(target, resume):
    global _update, _checked_at
    detail = ""
    try:
        if resume:
            with _lock:
                _stop_locked()
        steam_update.install()
        installed = steam_update.installed_build()
        if not installed or installed < target:
            raise RuntimeError("The installed build could not be verified. Select Update to try again.")
        with _lock:
            if resume and not _shutting_down:
                started = _start_locked()
                if not started["ok"]:
                    detail = started["error"]
                    raise RuntimeError("The game was updated but could not restart. Select Start to try again.")
            _update = {"state": "current", "installed": installed, "latest": target}
            _checked_at = time.monotonic()
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        message = str(exc)
        with _lock:
            installed = steam_update.installed_build() or _update.get("installed")
            _update = {
                "state": "current" if installed and installed >= target else "available",
                "installed": installed,
                "latest": target,
                "error": message,
            }
            _checked_at = time.monotonic()
        if isinstance(exc, steam_update.InstallError):
            detail = f"SteamCMD exit {exc.exit_code}"
        diagnostic = f"{message} ({detail})" if detail else message
        print(diagnostic, file=sys.stderr, flush=True)
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as log:
                log.write(diagnostic + "\n")
        except OSError:
            pass


def shutdown():
    global _shutting_down
    with _lock:
        _shutting_down = True
        _stop_locked()
