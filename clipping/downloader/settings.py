"""Your Downloader choices, kept in ``downloader_settings.json`` next to main.py."""

from __future__ import annotations

import json
import os

from clipping.downloader import formats, paths

REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SETTINGS_FILE = os.path.join(REPO_DIR, "downloader_settings.json")

DEFAULTS = {
    "root": paths.DEFAULT_ROOT,       # where videos are kept
    "quality": formats.DEFAULT,
    "subtitles": False,
    "sub_langs": "en",
    "auto_subs": True,                # use automatic subtitles when the creator made none
    "no_watermark": True,
    "price_per_gb": 0.0,              # KSh per GB of data; 0 = don't show a cost
    "cookies_browser": "",            # "" or firefox / chrome / chromium / brave / edge
    "speed_limit": "",                # e.g. "1M" (1 MB/s) or "" for no limit
    "wifi_only": False,               # hold the queue on mobile data
    "parallel": 1,                    # downloads at a time
    "auto_update": True,              # check for a new yt-dlp once a day
}


def load(path: str | None = None) -> dict:
    data = dict(DEFAULTS)
    try:
        with open(path or SETTINGS_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            data.update({k: v for k, v in saved.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return data


def save(data: dict, path: str | None = None) -> None:
    path = path or SETTINGS_FILE
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: data.get(k, v) for k, v in DEFAULTS.items()}, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass


def root_folder(data: dict) -> str:
    return os.path.expanduser(str(data.get("root") or paths.DEFAULT_ROOT))
