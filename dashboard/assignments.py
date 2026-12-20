"""Shared dedicated server event formats. Keep player identifiers out of live snapshots."""

import re

CAR_ID = r"([0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12})"
CONNECT = re.compile(r"connecting gamecar " + CAR_ID + r" \((.+) \| (\d+)\)$")
ASSIGNED = re.compile(r"Car \[" + CAR_ID + r"\] #(\d+) for driver (.+?) \[(\d+)\]\s*$")
VEHICLE = re.compile(r"\[C:-?\d+\|G:-?\d+\] \[ServerVehicleSystem\]\[" + CAR_ID + r"\] model=([\w.-]+) user=\[(\d+)\]")
MODEL = re.compile(r"(?:(\d+) )?connected \(true\) on car ([\w.-]+), with new carId " + CAR_ID + "$")
LEFT = re.compile(r"Removing disconnected remote_car " + CAR_ID + r"\b")
DISCONNECT = re.compile(r"\[RemoteGameMode\]\[" + CAR_ID + r"\] disconnectCar\b")
PLAYERS = re.compile(r"Server updated: (\d+) players\b")
LAP = re.compile(r"New lap carId " + CAR_ID + r": (\d+:\d+\.\d+)")
LEADERBOARD_LAP = re.compile(r"(?:\[Leaderboard\]:|Leaderboard:) lap (\d+) ms for (.+?)\s*$")


def key(car_id):
    return car_id.replace("-", "").lower()


def session_start(message):
    return message.startswith("loading season ") or (message.endswith(" created") and "Remote " in message)
