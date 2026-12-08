"""Optional Discord announcements for committed Practice records."""

import http.client
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

_WEBHOOK = re.compile(r"https://discord\.com/api/webhooks/[0-9]+/[A-Za-z0-9_.-]+")


def record_message(track, layout, nickname, car, lap):
    seconds, millis = divmod(lap, 1000)
    minutes, seconds = divmod(seconds, 60)
    location = " ".join((track, layout)).strip()
    return f"New track record by {nickname}!\n{minutes}:{seconds:02}.{millis:03} at {location} in the {car}."


def _send(url, message):
    connection = http.client.HTTPSConnection("discord.com", timeout=5)
    try:
        body = json.dumps({"content": message, "allowed_mentions": {"parse": []}})
        path = url.removeprefix("https://discord.com") + "?wait=true"
        connection.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status == 200:
            receipt = json.load(response)
            if isinstance(receipt, dict) and str(receipt.get("id", "")).isdigit():
                print(f"Discord record message {receipt['id']} delivered.", flush=True)
        elif not 200 <= response.status < 300:
            print(f"Discord record notification failed (HTTP {response.status}).", file=sys.stderr)
    except (OSError, ValueError, http.client.HTTPException):
        print("Discord record notification could not be delivered.", file=sys.stderr)
    finally:
        connection.close()


class DiscordRecords:
    def __init__(self):
        self.settings = ("", False, True)
        self.sender = ThreadPoolExecutor(max_workers=1, thread_name_prefix="discord-records")

    def load(self, db):
        db.execute("CREATE TABLE IF NOT EXISTS discord_settings (id INTEGER PRIMARY KEY, url TEXT, enabled INTEGER)")
        if "announce_first" not in {row[1] for row in db.execute("PRAGMA table_info(discord_settings)")}:
            db.execute("ALTER TABLE discord_settings ADD COLUMN announce_first INTEGER NOT NULL DEFAULT 1")
        saved = db.execute("SELECT url,enabled,announce_first FROM discord_settings WHERE id=1").fetchone()
        self._default = os.environ.get("LEADERBOARD_DISCORD_WEBHOOK_URL", "").strip()
        if self._default and not _WEBHOOK.fullmatch(self._default):
            print("Invalid LEADERBOARD_DISCORD_WEBHOOK_URL.", file=sys.stderr)
            self._default = ""
        self.override, enabled, first = saved if saved else (None, True, True)
        url = self._default if self.override is None else self.override
        self.settings = (url, bool(url and enabled), bool(first))

    def status(self):
        url, enabled, first = self.settings
        return {"configured": bool(url), "enabled": enabled, "announce_first": first}

    def configure(self, db, changes):
        if not isinstance(changes, dict) or set(changes) - {"url", "enabled", "announce_first"}:
            raise ValueError("Invalid Discord settings.")
        if not changes:
            return self.status()
        override = changes.get("url", self.override)
        if "url" in changes and (not isinstance(override, str) or not _WEBHOOK.fullmatch(override)):
            raise ValueError("Enter a Discord webhook URL.")
        url = self._default if override is None else override
        current_url, current_enabled, current_first = self.settings
        enabled = changes.get("enabled", current_enabled if current_url else bool(url))
        if type(enabled) is not bool or (enabled and not url):
            raise ValueError("Set a webhook URL before enabling announcements.")
        first = changes.get("announce_first", current_first)
        if type(first) is not bool:
            raise ValueError("Invalid first-record setting.")
        with db:
            db.execute("INSERT OR REPLACE INTO discord_settings VALUES(1,?,?,?)", (override, enabled, first))
        self.override = override
        self.settings = (url, enabled, first)
        return self.status()

    def announce(self, url, track, layout, nickname, car, lap):
        message = record_message(track, layout, nickname, car, lap)
        self.sender.submit(_send, url, message[:2000])

    def close(self):
        self.sender.shutdown(wait=False, cancel_futures=True)
