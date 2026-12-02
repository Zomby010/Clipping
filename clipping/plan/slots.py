"""
clipping.plan.slots — the day's slots (upgrade phase 9a).

Three channels (Kids, Sports, GTA 6; "Other" can be switched on) with two slots a
day each. A slot has a time in Nairobi time and may hold one finished Short (the
path of its video in the upload list). Everything is kept in the shared
``clipping.db`` (tables ``plan_slots`` and ``plan_posts``, made once).
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from clipping.downloader import history as H

TZ = "Africa/Nairobi"
CHANNELS = ("Kids", "Sports", "GTA 6")
OTHER = "Other"
SLOTS_PER_DAY = 2
DEFAULT_TIMES = ("12:30", "19:30")
OTHER_ZONES = (("Lagos", "Africa/Lagos"), ("Johannesburg", "Africa/Johannesburg"))
MIGRATION = "plan_v1"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS plan_slots (
  day TEXT NOT NULL,
  channel TEXT NOT NULL,
  slot INTEGER NOT NULL,
  time TEXT,
  video_path TEXT,
  state TEXT NOT NULL DEFAULT 'planned',
  PRIMARY KEY (day, channel, slot)
);
CREATE TABLE IF NOT EXISTS plan_posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  video_path TEXT NOT NULL,
  channel TEXT,
  day TEXT,
  slot INTEGER,
  target TEXT NOT NULL,
  when_iso TEXT,
  result_id TEXT,
  privacy TEXT,
  sent_at TEXT
);
CREATE INDEX IF NOT EXISTS plan_posts_video ON plan_posts(video_path);
"""


def connect():
    """clipping.db with the plan's tables (a small migration that runs once)."""
    conn = H.connect()
    done = conn.execute("SELECT value FROM meta WHERE key=?", (MIGRATION,)).fetchone()
    if not done:
        conn.executescript(_SCHEMA)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                     (MIGRATION, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    return conn


# ------------------------------------------------------------------ settings
def settings() -> dict:
    """{"other": bool, "times": {channel: [t1, t2]}, "targets": {place: on}} with the defaults filled in."""
    conn = connect()
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='plan_settings'").fetchone()
    finally:
        conn.close()
    try:
        data = json.loads(row["value"]) if row else {}
    except ValueError:
        data = {}
    data = data if isinstance(data, dict) else {}
    times = data.get("times") if isinstance(data.get("times"), dict) else {}
    out = {name: [_hhmm(t, DEFAULT_TIMES[i]) for i, t in
                  enumerate((list(times.get(name) or []) + list(DEFAULT_TIMES))[:SLOTS_PER_DAY])]
           for name in (*CHANNELS, OTHER)}
    tg = data.get("targets") if isinstance(data.get("targets"), dict) else {}
    return {"other": bool(data.get("other")), "times": out,
            "targets": {t: bool(tg.get(t, True)) for t in ("youtube", "tiktok", "instagram", "facebook")}}


def save_settings(other: bool | None = None, times: dict | None = None, targets: dict | None = None) -> dict:
    cur = settings()
    for t, on in (targets or {}).items():
        if t in cur["targets"]:
            cur["targets"][t] = bool(on)
    if other is not None:
        cur["other"] = bool(other)
    for name, pair in (times or {}).items():
        if name in cur["times"]:
            cur["times"][name] = [_hhmm(t, DEFAULT_TIMES[i]) for i, t in enumerate(list(pair)[:SLOTS_PER_DAY])]
    conn = connect()
    try:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('plan_settings', ?)", (json.dumps(cur),))
        conn.commit()
    finally:
        conn.close()
    return cur


def _hhmm(text, fallback: str) -> str:
    """"7:5" is not a time; "07:05" is. Anything unreadable becomes the fallback."""
    try:
        h, m = str(text).strip().split(":")
        h, m = int(h), int(m)
        if 0 <= h < 24 and 0 <= m < 60:
            return f"{h:02d}:{m:02d}"
    except ValueError:
        pass
    return fallback


def channels() -> list[str]:
    return [*CHANNELS, *([OTHER] if settings()["other"] else [])]


# ------------------------------------------------------------------ times
def day_key(d: date | str) -> str:
    return d if isinstance(d, str) else d.isoformat()


def slot_datetime(day: date | str, hhmm: str) -> datetime:
    d = date.fromisoformat(day_key(day))
    h, m = (int(x) for x in _hhmm(hhmm, DEFAULT_TIMES[0]).split(":"))
    return datetime(d.year, d.month, d.day, h, m, tzinfo=ZoneInfo(TZ))


def other_times(day: date | str, hhmm: str) -> str:
    """"Lagos 10:30 · Johannesburg 11:30" for a Nairobi time."""
    when = slot_datetime(day, hhmm)
    return " · ".join(f"{name} {when.astimezone(ZoneInfo(zone)).strftime('%H:%M')}" for name, zone in OTHER_ZONES)


# ------------------------------------------------------------------ slots
def get_day(day: date | str) -> dict:
    """{channel: [slot dict, slot dict]} for the day, empty slots included."""
    key = day_key(day)
    cfg = settings()
    conn = connect()
    try:
        rows = {(r["channel"], r["slot"]): dict(r)
                for r in conn.execute("SELECT * FROM plan_slots WHERE day=?", (key,))}
    finally:
        conn.close()
    out = {}
    for ch in channels():
        out[ch] = []
        for i in range(SLOTS_PER_DAY):
            r = rows.get((ch, i)) or {}
            out[ch].append({"day": key, "channel": ch, "slot": i,
                            "time": _hhmm(r.get("time"), cfg["times"][ch][i]),
                            "video_path": r.get("video_path") or "", "state": r.get("state") or "planned"})
    return out


def get_slot(day, channel: str, slot: int) -> dict:
    return get_day(day)[channel][slot] if channel in channels() else {}


def _put(conn, day: str, channel: str, slot: int, **fields):
    conn.execute("INSERT OR IGNORE INTO plan_slots (day, channel, slot) VALUES (?,?,?)", (day, channel, slot))
    for k, v in fields.items():
        conn.execute(f"UPDATE plan_slots SET {k}=? WHERE day=? AND channel=? AND slot=?", (v, day, channel, slot))


def set_time(day, channel: str, slot: int, hhmm: str) -> None:
    conn = connect()
    try:
        _put(conn, day_key(day), channel, slot, time=_hhmm(hhmm, DEFAULT_TIMES[slot]))
        conn.commit()
    finally:
        conn.close()


def put_video(day, channel: str, slot: int, video_path: str) -> None:
    """Put a Short in a slot (an empty path empties it). A Short is only ever in one slot."""
    key = day_key(day)
    conn = connect()
    try:
        if video_path:
            conn.execute("UPDATE plan_slots SET video_path='', state='planned' WHERE video_path=? AND state='planned'",
                         (video_path,))
        _put(conn, key, channel, slot, video_path=video_path or "", state="planned")
        conn.commit()
    finally:
        conn.close()


def move(day_from, channel_from: str, slot_from: int, day_to, channel_to: str, slot_to: int) -> bool:
    """Drag a Short from one slot to another (swapping with what is there). A scheduled
    slot can't be moved. Returns False when nothing was moved."""
    a, b = get_slot(day_from, channel_from, slot_from), get_slot(day_to, channel_to, slot_to)
    if not a or not b or not a["video_path"] or a["state"] != "planned" or b["state"] != "planned":
        return False
    conn = connect()
    try:
        _put(conn, a["day"], a["channel"], a["slot"], video_path=b["video_path"])
        _put(conn, b["day"], b["channel"], b["slot"], video_path=a["video_path"])
        conn.commit()
    finally:
        conn.close()
    return True


def mark(day, channel: str, slot: int, state: str) -> None:
    conn = connect()
    try:
        _put(conn, day_key(day), channel, slot, state=state)
        conn.commit()
    finally:
        conn.close()


def week(start: date | str) -> list[tuple[str, dict]]:
    """7 days from ``start``: [(day, get_day(day))]."""
    d0 = date.fromisoformat(day_key(start))
    return [((d0 + timedelta(days=i)).isoformat(), get_day(d0 + timedelta(days=i))) for i in range(7)]


def planned_videos() -> set[str]:
    conn = connect()
    try:
        return {r[0] for r in conn.execute("SELECT video_path FROM plan_slots WHERE video_path != ''")}
    finally:
        conn.close()


# ------------------------------------------------------------------ posts
def record_post(video_path: str, channel: str, day: str, slot: int, target: str, when_iso: str,
                result_id: str = "", privacy: str = "") -> None:
    conn = connect()
    try:
        conn.execute("INSERT INTO plan_posts (video_path, channel, day, slot, target, when_iso, result_id, privacy,"
                     " sent_at) VALUES (?,?,?,?,?,?,?,?,?)",
                     (video_path, channel, day, slot, target, when_iso, result_id, privacy,
                      datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    finally:
        conn.close()


def posts_for(video_path: str) -> list[dict]:
    conn = connect()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM plan_posts WHERE video_path=? ORDER BY id", (video_path,))]
    finally:
        conn.close()
