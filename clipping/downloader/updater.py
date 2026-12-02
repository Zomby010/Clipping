"""Keep yt-dlp up to date, because sites change and break it every few weeks.

Checked once a day; the new version is installed into the app's own Python. The
version before is remembered, so "Go back" is one click if a new one is worse.
"""

from __future__ import annotations

import datetime as _dt
import json
import subprocess
import sys
import urllib.request

from clipping.downloader import history

PYPI = "https://pypi.org/pypi/yt-dlp/json"


def installed_version() -> str:
    try:
        from importlib.metadata import version
        return version("yt-dlp")
    except Exception:  # noqa: BLE001
        try:
            import yt_dlp
            return yt_dlp.version.__version__
        except Exception:  # noqa: BLE001
            return ""


def latest_version(fetch=None) -> str:
    if fetch is None:
        def fetch(url):
            req = urllib.request.Request(url, headers={"User-Agent": "clipping-downloader"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.read()
    return str(json.loads(fetch(PYPI))["info"]["version"])


def _key(v: str) -> tuple:
    out = []
    for part in str(v).split("."):
        out.append(int(part) if part.isdigit() else 0)
    return tuple(out)


def newer(a: str, b: str) -> bool:
    """Is version a newer than b?"""
    return _key(a) > _key(b)


def _meta(key: str, value: str | None = None) -> str | None:
    with history.connect() as conn:
        if value is None:
            row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return row[0] if row else None
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))
        return value


def due_today(today: _dt.date | None = None) -> bool:
    last = _meta("ytdlp_checked")
    return last != (today or _dt.date.today()).isoformat()


def pip_install(spec: str, runner=subprocess.run) -> tuple[bool, str]:
    cmd = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", spec]
    try:
        res = runner(cmd, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return res.returncode == 0, (res.stderr or res.stdout or "").strip()[-400:]


def update(runner=subprocess.run, fetch=None, today: _dt.date | None = None) -> str:
    """Check and update. Returns a plain-words result."""
    _meta("ytdlp_checked", (today or _dt.date.today()).isoformat())
    now = installed_version()
    try:
        latest = latest_version(fetch)
    except Exception:  # noqa: BLE001
        return "Could not check for a new yt-dlp (no internet?)."
    if now and not newer(latest, now):
        return f"yt-dlp {now} is the newest."
    ok, err = pip_install(f"yt-dlp[default]=={latest}", runner)
    if not ok:
        return f"Could not update yt-dlp: {err}"
    if now:
        _meta("ytdlp_previous", now)
    return f"Updated yt-dlp from {now or 'unknown'} to {latest}. Restart the Downloader to use it."


def previous_version() -> str | None:
    return _meta("ytdlp_previous")


def go_back(runner=subprocess.run) -> str:
    prev = previous_version()
    if not prev:
        return "There is no earlier yt-dlp version to go back to."
    now = installed_version()
    ok, err = pip_install(f"yt-dlp[default]=={prev}", runner)
    if not ok:
        return f"Could not go back: {err}"
    _meta("ytdlp_previous", now)
    return f"Went back from yt-dlp {now} to {prev}. Restart the Downloader to use it."


BROKEN_WORDS = ("unable to extract", "please report this issue", "unsupported url", "signature",
                "nsig", "player response", "http error 403", "failed to extract")


def looks_broken(message: str) -> bool:
    """An error that a newer yt-dlp often fixes (the site changed)."""
    low = str(message).lower()
    return any(w in low for w in BROKEN_WORDS)
