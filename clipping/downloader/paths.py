"""Where a downloaded video is saved:
``<root>/<Site>/<creator>/<YYYY-MM-DD> - <title>.<ext>``."""

from __future__ import annotations

import datetime as _dt
import os
import re
import unicodedata

DEFAULT_ROOT = os.path.join("~", "Videos", "Clipping Downloads")
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]+')


def default_root() -> str:
    return os.path.expanduser(DEFAULT_ROOT)


def clean_name(text: str | None, fallback: str = "Unknown", limit: int = 80) -> str:
    """A safe file or folder name: no slashes or odd characters, not too long."""
    text = unicodedata.normalize("NFC", str(text or ""))
    text = _BAD.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip(" .-_")
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(" .-_") or text[:limit]
    return text or fallback


def creator_of(info: dict) -> str:
    for k in ("channel", "uploader", "creator", "uploader_id", "channel_id"):
        if info.get(k):
            return str(info[k])
    return "Unknown creator"


def date_of(info: dict, today: _dt.date | None = None) -> str:
    raw = str(info.get("upload_date") or "")
    if re.fullmatch(r"\d{8}", raw):
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
    ts = info.get("timestamp")
    if ts is not None:
        try:
            return _dt.datetime.fromtimestamp(float(ts), _dt.timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):
            pass
    return (today or _dt.date.today()).isoformat()


def target_stem(root: str, site_label: str, info: dict) -> str:
    """The path without extension. A number is added when the name is taken by another video."""
    folder = os.path.join(os.path.expanduser(root), clean_name(site_label, "Other site"),
                          clean_name(creator_of(info), "Unknown creator"))
    title = clean_name(info.get("title") or info.get("id"), "Video")
    stem = os.path.join(folder, f"{date_of(info)} - {title}")
    base, n = stem, 2
    while _taken_by_other(stem, info):
        stem = f"{base} ({n})"
        n += 1
    return stem


def _taken_by_other(stem: str, info: dict) -> bool:
    """A file with this name exists and its notes say it is a different video."""
    import glob
    import json
    hits = [p for p in glob.glob(glob.escape(stem) + ".*") if not p.endswith((".part", ".ytdl"))]
    if not hits:
        return False
    try:
        with open(stem + ".clipping.json", encoding="utf-8") as f:
            return json.load(f).get("id") != info.get("id")
    except (OSError, ValueError):
        return True
