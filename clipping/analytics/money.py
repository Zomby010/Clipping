"""
clipping.analytics.money — dollars to KSh (upgrade phase 10).

The rate of the day comes from a free service that needs no key
(open.er-api.com/v6/latest/USD), fetched once a day and kept in ``clipping.db``.
When the fetch fails, the manual rate from Settings is used, and the screen says which.
"""

from __future__ import annotations

from datetime import date, datetime

from clipping.downloader import history as H

URL = "https://open.er-api.com/v6/latest/USD"
DEFAULT_MANUAL = 129.0
MIGRATION = "analytics_v1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS analytics_videos (
  video_id TEXT PRIMARY KEY, channel TEXT, title TEXT, edit_folder TEXT, video_path TEXT,
  published TEXT, creator TEXT
);
CREATE TABLE IF NOT EXISTS analytics_daily (
  video_id TEXT NOT NULL, day TEXT NOT NULL, views INTEGER, minutes REAL, avg_seconds REAL,
  subs INTEGER, revenue_usd REAL, PRIMARY KEY (video_id, day)
);
CREATE TABLE IF NOT EXISTS analytics_fetch (
  channel TEXT PRIMARY KEY, at TEXT, monetized INTEGER, error TEXT
);
CREATE TABLE IF NOT EXISTS fx_rates (day TEXT PRIMARY KEY, usd_ksh REAL, source TEXT);
CREATE TABLE IF NOT EXISTS title_tests (
  video_id TEXT PRIMARY KEY, channel TEXT, titles TEXT, covers TEXT, current INTEGER DEFAULT 0,
  started TEXT, checked TEXT, status TEXT DEFAULT 'running', winner TEXT, note TEXT
);
"""


def connect():
    """clipping.db with the analytics tables (made once)."""
    conn = H.connect()
    if not conn.execute("SELECT 1 FROM meta WHERE key=?", (MIGRATION,)).fetchone():
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                     (MIGRATION, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    return conn


def manual_rate() -> float:
    conn = connect()
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='ksh_manual'").fetchone()
    finally:
        conn.close()
    try:
        return float(row["value"]) if row else DEFAULT_MANUAL
    except ValueError:
        return DEFAULT_MANUAL


def set_manual_rate(rate: float) -> None:
    if rate <= 0:
        raise ValueError("The rate must be more than 0.")
    conn = connect()
    try:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('ksh_manual', ?)", (str(float(rate)),))
        conn.commit()
    finally:
        conn.close()


def _fetch_online() -> float:
    import requests
    r = requests.get(URL, timeout=15)
    r.raise_for_status()
    return float(r.json()["rates"]["KES"])


def rate_for(day: date | str | None = None, fetch=None) -> tuple[float, str]:
    """(KSh per dollar, where it came from) for a day. A day that was fetched is kept for good.
    Past days without a kept rate use the nearest older one; with no rate at all, the manual rate."""
    day = (day or date.today()).isoformat() if not isinstance(day, str) else day
    conn = connect()
    try:
        row = conn.execute("SELECT usd_ksh, source FROM fx_rates WHERE day=?", (day,)).fetchone()
        if row:
            return row["usd_ksh"], row["source"]
        if day == date.today().isoformat():
            try:
                rate = (fetch or _fetch_online)()
                conn.execute("INSERT OR REPLACE INTO fx_rates (day, usd_ksh, source) VALUES (?,?,?)",
                             (day, rate, "today's market rate"))
                conn.commit()
                return rate, "today's market rate"
            except Exception:  # noqa: BLE001 - offline, service down, odd answer
                pass
        older = conn.execute("SELECT usd_ksh FROM fx_rates WHERE day<=? ORDER BY day DESC LIMIT 1", (day,)).fetchone()
        if older and day != date.today().isoformat():
            return older["usd_ksh"], "the nearest saved market rate"
    finally:
        conn.close()
    return manual_rate(), "your own rate from Settings (the market rate could not be fetched)"


def to_ksh(usd: float | None, day: date | str | None = None, fetch=None) -> tuple[float | None, str]:
    if usd is None:
        return None, ""
    rate, source = rate_for(day, fetch)
    return usd * rate, source


def format_ksh(amount: float | None) -> str:
    return "Not earning yet" if amount is None else f"KSh {amount:,.0f}"
