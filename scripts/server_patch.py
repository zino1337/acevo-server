"""Work around the AC EVO 0.10 AI traffic crash (exit code 3, issue #15).

Every AI car stores the first and last index of the path points it has reserved. The
constructor leaves both fields uninitialized. A car that plans a lane change while it
is being spawned therefore uses leftover memory as the last index, walks past the end
of its path and the process dies with an unhandled std::out_of_range.

The installed executable is never modified. A patched copy is written next to it, and
only when the installed file is byte-identical to a build listed in BUILDS. Any other
build runs unchanged. The path of the executable to start is printed to stdout,
messages go to stderr.
"""

import hashlib
import os
from pathlib import Path
import sys
import tempfile
from typing import NamedTuple


class Edit(NamedTuple):
    offset: int
    original: bytes
    patched: bytes


class Build(NamedTuple):
    name: str
    patched_sha256: str
    edits: tuple[Edit, ...]


PATCHED_NAME = "AssettoCorsaEVOServer.issue15.exe"

BUILDS = {
    "e9140b4beedd9353bbe9550041d486e9c3cef1002ee1766f08801b374c7a4390": Build(
        name="0.10.0+release.105",
        patched_sha256="24d839534629cd58a7922c4fec804d3d6aca90d6a61abf5692be9cbf64d07db7",
        edits=(
            # Constructor: clear the reserved index range together with its neighbours.
            Edit(
                0xC6B42F,
                bytes.fromhex("4889bb780100004889bb800100004889bb880100004088bba8010000"),
                bytes.fromhex("c5f9efc0c5fe7f8378010000c5fe7f839c010000c5f8770f1f440000"),
            ),
            # Path trimming: leave the "nothing reserved" marker alone. Subtracting 500
            # from it would wrap around to a huge last index.
            Edit(
                0xC8E9C2,
                bytes.fromhex("3df40100000f8ee4000000488d8ba08c0000483bd90f84bc000000"),
                bytes.fromhex("8d880bfeffff81f9ffffff000f87dd000000488d8ba08c00006690"),
            ),
            # Lane change and car removal: stop at the end of the path instead of throwing.
            Edit(0xCAD1F2, bytes.fromhex("e80bff42ff90"), bytes.fromhex("93e92efeffff")),
            Edit(0xCA844B, bytes.fromhex("764b"), bytes.fromhex("762f")),
        ),
    ),
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def apply_edits(data: bytes, edits: tuple[Edit, ...]) -> bytes:
    result = bytearray(data)
    for edit in edits:
        end = edit.offset + len(edit.original)
        if len(edit.original) != len(edit.patched) or data[edit.offset : end] != edit.original:
            raise ValueError(f"unexpected bytes at file offset {edit.offset:#x}")
        result[edit.offset : end] = edit.patched
    return bytes(result)


def prepare(executable: Path, builds: dict[str, Build] = BUILDS) -> tuple[Path, str]:
    """Return the executable to start and a message for the log."""
    target = executable.with_name(PATCHED_NAME)
    data = executable.read_bytes()
    build = builds.get(sha256(data))
    if build is None:
        target.unlink(missing_ok=True)
        return (
            executable,
            "Traffic crash fix: not needed or not available for this server build, starting it unchanged.",
        )

    if not target.is_file() or sha256(target.read_bytes()) != build.patched_sha256:
        patched = apply_edits(data, build.edits)
        if sha256(patched) != build.patched_sha256:
            raise ValueError("patched executable has an unexpected checksum")
        handle, temporary = tempfile.mkstemp(prefix=f".{PATCHED_NAME}.", dir=executable.parent)
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(patched)
            os.chmod(temporary, 0o755)
            os.replace(temporary, target)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    return target, f"Traffic crash fix: active for server build {build.name}."


def main() -> int:
    executable = Path(sys.argv[1])
    try:
        selected, message = prepare(executable)
    except (OSError, ValueError) as error:
        selected = executable
        message = f"WARNING: Traffic crash fix could not be applied ({error}), starting the original server."
    print(message, file=sys.stderr)
    print(selected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
