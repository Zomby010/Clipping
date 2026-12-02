"""clipping.trends.store — one morning list a day, kept in clipping.db; skips are remembered."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from clipping.downloader import history as H

TZ = ZoneInfo("Africa/Nairobi")
MIGRATION = "trends_v1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS trends_day (day TEXT PRIMARY KEY, data TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS trend_skips (video_id TEXT PRIMARY KEY, at TEXT);
"""


def connect():
    conn = H.connect()
    if not conn.execute("SELECT 1 FROM meta WHERE key=?", (MIGRATION,)).fetchone():
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (MIGRATION, "1"))
        conn.commit()
    return conn


def nairobi(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(TZ) if now.tzinfo else now.replace(tzinfo=TZ)


def today_key(now: datetime | None = None) -> str:
    return nairobi(now).date().isoformat()


def is_due(now: datetime | None = None) -> bool:
    """The first time after 6 AM Nairobi time each day that there is no list yet."""
    n = nairobi(now)
    if n.hour < 6:
        return False
    conn = connect()
    try:
        return conn.execute("SELECT 1 FROM trends_day WHERE day=?", (n.date().isoformat(),)).fetchone() is None
    finally:
        conn.close()


def save(data: dict, now: datetime | None = None) -> None:
    conn = connect()
    try:
        conn.execute("INSERT OR REPLACE INTO trends_day (day, data, at) VALUES (?,?,?)",
                     (today_key(now), json.dumps(data), nairobi(now).isoformat(timespec="seconds")))
        conn.commit()
    finally:
        conn.close()


def latest() -> dict | None:
    conn = connect()
    try:
        row = conn.execute("SELECT day, data, at FROM trends_day ORDER BY day DESC LIMIT 1").fetchone()
    finally:
        conn.close()
    return {**json.loads(row["data"]), "day": row["day"], "at": row["at"]} if row else None


def skip(video_id: str) -> None:
    conn = connect()
    try:
        conn.execute("INSERT OR REPLACE INTO trend_skips (video_id, at) VALUES (?,?)",
                     (video_id, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    finally:
        conn.close()


def skipped() -> set[str]:
    conn = connect()
    try:
        return {r[0] for r in conn.execute("SELECT video_id FROM trend_skips")}
    finally:
        conn.close()
