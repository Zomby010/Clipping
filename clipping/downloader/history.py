"""What was downloaded before, so the same video is never downloaded twice.

Kept in one SQLite file shared by the apps:
``~/.local/share/clipping/clipping.db`` (or ``$CLIPPING_DATA_DIR/clipping.db``).
"""

from __future__ import annotations

import datetime as _dt
import os
import sqlite3
from dataclasses import dataclass

_SCHEMA = """
CREATE TABLE IF NOT EXISTS downloads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  site TEXT NOT NULL,
  video_id TEXT NOT NULL,
  url TEXT,
  title TEXT,
  creator TEXT,
  path TEXT,
  quality TEXT,
  bytes INTEGER,
  kind TEXT NOT NULL DEFAULT 'download',
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS downloads_video ON downloads(site, video_id);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def data_dir() -> str:
    path = os.environ.get("CLIPPING_DATA_DIR") or os.path.join(
        os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "clipping")
    os.makedirs(path, exist_ok=True)
    return path


def db_path() -> str:
    return os.path.join(data_dir(), "clipping.db")


def connect(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


@dataclass
class Entry:
    id: int
    site: str
    video_id: str
    url: str
    title: str
    creator: str
    path: str
    quality: str
    bytes: int | None
    kind: str
    created_at: str

    @property
    def exists(self) -> bool:
        return bool(self.path) and os.path.exists(self.path)

    @property
    def day(self) -> str:
        try:
            return _dt.datetime.fromisoformat(self.created_at).strftime("%d %b %Y")
        except ValueError:
            return self.created_at[:10]


def _entry(row) -> Entry:
    return Entry(**{k: row[k] for k in row.keys()})


def _now() -> str:
    return _dt.datetime.now().replace(microsecond=0).isoformat()


def record(site: str, video_id: str, *, url: str = "", title: str = "", creator: str = "", path: str = "",
           quality: str = "", size: int | None = None, kind: str = "download") -> Entry:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO downloads (site, video_id, url, title, creator, path, quality, bytes, kind, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (site, str(video_id), url, title, creator, path, quality, size, kind, _now()))
        row = conn.execute("SELECT * FROM downloads WHERE id=?", (cur.lastrowid,)).fetchone()
    return _entry(row)


def find(site: str, video_id: str) -> list[Entry]:
    """Every time this video was downloaded (newest first), plus tracker rows."""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM downloads WHERE site=? AND video_id=? ORDER BY id DESC",
                            (site, str(video_id))).fetchall()
    return [_entry(r) for r in rows]


def recent(limit: int = 200, kind: str = "download") -> list[Entry]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM downloads WHERE kind=? ORDER BY id DESC LIMIT ?",
                            (kind, int(limit))).fetchall()
    return [_entry(r) for r in rows]


def forget(entry_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM downloads WHERE id=?", (int(entry_id),))


def import_tracker(tracker_db: str | None = None) -> int:
    """Copy the videos in youtube_tracker's list in as 'tracker' rows, once. Returns how many."""
    if tracker_db is None:
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        tracker_db = os.path.join(repo, "youtube_tracker", "youtube_tracker.sqlite3")
    if not os.path.exists(tracker_db):
        return 0
    with connect() as conn:
        done = conn.execute("SELECT value FROM meta WHERE key='tracker_imported'").fetchone()
        if done:
            return 0
        try:
            src = sqlite3.connect(f"file:{tracker_db}?mode=ro", uri=True)
            rows = src.execute("SELECT youtube_video_id, title, url, channel_name FROM videos").fetchall()
            src.close()
        except sqlite3.Error:
            return 0
        have = {r[0] for r in conn.execute("SELECT video_id FROM downloads WHERE site='youtube'")}
        n = 0
        for vid, title, url, channel in rows:
            if vid and vid not in have:
                conn.execute(
                    "INSERT INTO downloads (site, video_id, url, title, creator, path, quality, bytes, kind,"
                    " created_at) VALUES ('youtube',?,?,?,?,'','',NULL,'tracker',?)",
                    (vid, url or "", title or "", channel or "", _now()))
                n += 1
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('tracker_imported', ?)", (_now(),))
    return n
