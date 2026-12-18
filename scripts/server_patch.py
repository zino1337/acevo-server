"""Verified server fixes for AI traffic (#15) and vehicle attribution (#19).

Every AI car stores the first and last index of the path points it has reserved. The
constructor leaves both fields uninitialized. A car that plans a lane change while it
is being spawned therefore uses leftover memory as the last index, walks past the end
of its path and the process dies with an unhandled std::out_of_range.

Keep the Steam executable intact. Every launch requires an approved input hash and
a verified patched copy. A new Steam build must be reviewed and tested before it
can run. Only a successful verification prints a path to stdout.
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
    random_spawn: bool = False


PATCHED_NAME = "AssettoCorsaEVOServer.issue15.exe"


def traffic_edits(
    *, constructor: int, trim: int, lane_change: int, original_call: str, removal: int
) -> tuple[Edit, ...]:
    # These builds have the same object layout and branch destinations
    # relative to each edit. Review both before adding another build.
    return (
        # Clear the reserved index range together with its neighbours.
        Edit(
            constructor,
            bytes.fromhex("4889bb780100004889bb800100004889bb880100004088bba8010000"),
            bytes.fromhex("c5f9efc0c5fe7f8378010000c5fe7f839c010000c5f8770f1f440000"),
        ),
        # Leave the "nothing reserved" marker alone when trimming the path.
        Edit(
            trim,
            bytes.fromhex("3df40100000f8ee4000000488d8ba08c0000483bd90f84bc000000"),
            bytes.fromhex("8d880bfeffff81f9ffffff000f87dd000000488d8ba08c00006690"),
        ),
        # Stop at the end of the path during a lane change or car removal.
        Edit(lane_change, bytes.fromhex(original_call), bytes.fromhex("93e92efeffff")),
        Edit(removal, bytes.fromhex("764b"), bytes.fromhex("762f")),
    )


def vehicle_log_122() -> tuple[Edit, ...]:
    # ServerVehicleSystem already resolves the installed CarContentData before
    # creating the results entry. Keep that pointer in the saved register R14
    # instead of RBX (reused before logging). Its old value is dead at this point.
    # Both original string reads still use the same object and offsets.
    return (
        Edit(0xAB189B, bytes.fromhex("488bd8"), bytes.fromhex("4c8bf0")),
        Edit(0xAB190C, bytes.fromhex("488b5368"), bytes.fromhex("498b5668")),
        Edit(0xAB1936, bytes.fromhex("488b5358"), bytes.fromhex("498b5658")),
        # Replace the duplicate first name argument with the content name.
        # The separate "Car [id] #N for driver ..." assignment stays unchanged.
        Edit(0xAB1B09, bytes.fromhex("4d8b7510"), bytes.fromhex("4d8b7640")),
        Edit(
            0x203ED88,
            b"[C:{}|G:{}] [ServerVehicleSystem][{}] Creating Car ({} {}\t{})",
            b"[C:{0}|G:{1}] [ServerVehicleSystem][{2}] model={3} user=[{5}]",
        ),
    )


BUILDS = {
    "e9140b4beedd9353bbe9550041d486e9c3cef1002ee1766f08801b374c7a4390": Build(
        name="0.10.0+release.105",
        patched_sha256="24d839534629cd58a7922c4fec804d3d6aca90d6a61abf5692be9cbf64d07db7",
        edits=traffic_edits(
            constructor=0xC6B42F,
            trim=0xC8E9C2,
            lane_change=0xCAD1F2,
            original_call="e80bff42ff90",
            removal=0xCA844B,
        ),
    ),
    "5b6a347b257bd45d743629e1eefcf7431fa594f48cc3585228fa8e80f7b82c56": Build(
        name="0.10.1+release.112",
        patched_sha256="be31b0ea3ec8c1f06eddc9fdfcd07aec9943827dbee73dbbb0645716d3f0fab0",
        edits=traffic_edits(
            constructor=0xC78D3F,
            trim=0xC9C2D2,
            lane_change=0xCBAB12,
            original_call="e8632b42ff90",
            removal=0xCB5D6B,
        ),
    ),
    "32dd63bc07422ffed83ae62ca6800f7b69cb7fe3d981628a61c0596b9b3cc372": Build(
        name="0.10.2+release.122",
        random_spawn=True,
        patched_sha256="da70db98740bf0da18d615bd2e6bd34bc97cadec8165248d495b2a4684891ae2",
        edits=traffic_edits(
            constructor=0xC8C3CF,
            trim=0xCAF662,
            lane_change=0xCCDCB2,
            original_call="e8de0641ff90",
            removal=0xCC904B,
        )
        + vehicle_log_122(),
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
    digest = sha256(data)
    build = builds.get(digest)
    if build is None:
        raise ValueError(
            f"unsupported server SHA-256 {digest}. Use an image with a verified patch for this Steam build"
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
        if sha256(target.read_bytes()) != build.patched_sha256:
            raise ValueError("the saved patched executable failed verification")
    return target, f"Traffic crash fix: active for server build {build.name}. SHA-256 {build.patched_sha256}"


def main() -> int:
    executable = Path(sys.argv[1])
    try:
        selected, message = prepare(executable)
    except (OSError, ValueError) as error:
        print(f"ERROR: Traffic crash fix required. Game start blocked: {error}", file=sys.stderr)
        return 1
    print(message, file=sys.stderr)
    print(selected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
