"""
clipping.jobs.watch — The watch folder: drop a video in it and it becomes a Studio job.

A file is taken once it has stopped growing (the same size on two looks, at least
``settle`` seconds apart), so a video still being copied is left alone. Each file
is taken once (kept in the ``watched`` table of ``clipping.db``), even if it is
renamed back or the job is removed.
"""

from __future__ import annotations

import os
import time

from clipping.jobs import store

VIDEO_EXTS = (".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS watched (
  path TEXT PRIMARY KEY,
  size INTEGER,
  job_id INTEGER,
  seen_at TEXT
);
"""

_sizes: dict[str, tuple[int, float]] = {}     # path -> (size, first seen at that size)


def _conn():
    conn = store.connect()
    conn.executescript(_SCHEMA)
    return conn


def studio_command(video: str, profile: str = "") -> list[str]:
    """The Studio's command for one video, with its saved settings (or a saved profile)."""
    from clipping.gui import settings as S
    fields = S.get_fields()
    data = S.load_settings(fields)
    values = dict(data["values"])
    if profile and profile in data.get("profiles", {}):
        values.update(data["profiles"][profile])
    return S.build_command(fields, values, [video])


def scan(folder: str, tonight: bool = True, profile: str = "", settle: float = 30.0, now=None,
         command=studio_command) -> list[store.Job]:
    """Look in the folder once. Returns the jobs added."""
    if not folder or not os.path.isdir(folder):
        return []
    now = now if now is not None else time.time()
    added = []
    conn = _conn()
    try:
        done = {r["path"] for r in conn.execute("SELECT path FROM watched")}
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if not name.lower().endswith(VIDEO_EXTS) or name.startswith(".") or path in done:
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            seen = _sizes.get(path)
            if seen is None or seen[0] != size:
                _sizes[path] = (size, now)
                continue
            if now - seen[1] < settle or size == 0:
                continue
            job = store.add("studio", f"Make clips: {name}", {"cmd": command(path, profile), "videos": [path],
                                                               "from_watch": True}, tonight=tonight)
            conn.execute("INSERT OR REPLACE INTO watched (path, size, job_id, seen_at) VALUES (?,?,?,?)",
                         (path, size, job.id, store.now_text()))
            conn.commit()
            _sizes.pop(path, None)
            added.append(job)
    finally:
        conn.close()
    return added
