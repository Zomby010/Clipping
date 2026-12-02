"""
clipping.jobs.tonight — Work tonight: when the night starts and ends, the worker
started in the background, and the morning report.

Settings live in ``jobs_settings.json`` next to ``clipping.db``:

  start, end       the night, "23:00" to "07:00" (Nairobi time, the laptop's clock)
  armed_for        the date "Work tonight" was pressed for; tonight's jobs only run then
  stay_awake       keep the laptop from sleeping while jobs run (systemd-inhibit)
  low_priority     run jobs with nice / ionice so the laptop stays usable
  watch_folder, watch_on, watch_when ("tonight" or "now"), watch_profile
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
import subprocess
import sys

from clipping.downloader import history as H
from clipping.jobs import store

DEFAULTS = {"start": "23:00", "end": "07:00", "armed_for": "", "stay_awake": True, "low_priority": True,
            "watch_folder": os.path.expanduser("~/Videos/Clipping Watch"), "watch_on": False,
            "watch_when": "tonight", "watch_profile": ""}


def settings_path() -> str:
    return os.path.join(H.data_dir(), "jobs_settings.json")


def load() -> dict:
    try:
        with open(settings_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (data if isinstance(data, dict) else {}).items() if k in DEFAULTS})
    for key in ("start", "end"):
        if _hm(out[key]) is None:
            out[key] = DEFAULTS[key]
    return out


def save(values: dict) -> dict:
    data = load()
    data.update({k: v for k, v in values.items() if k in DEFAULTS})
    tmp = settings_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, settings_path())
    return data


def _hm(text: str):
    try:
        h, m = (int(x) for x in str(text).split(":"))
        if 0 <= h < 24 and 0 <= m < 60:
            return _dt.time(h, m)
    except (TypeError, ValueError):
        pass
    return None


# ================================================================ the night
def night_window(now: _dt.datetime, s: dict | None = None) -> tuple[_dt.datetime, _dt.datetime]:
    """The night that is running now, or the next one: (start, end)."""
    s = s or load()
    start_t, end_t = _hm(s["start"]), _hm(s["end"])
    start = _dt.datetime.combine(now.date(), start_t)
    end = _dt.datetime.combine(now.date(), end_t)
    if end <= start:                       # runs past midnight
        if now < end:                      # early morning: the night began yesterday
            start -= _dt.timedelta(days=1)
        else:
            end += _dt.timedelta(days=1)
    elif now >= end:                       # today's is over: the next one
        start += _dt.timedelta(days=1)
        end += _dt.timedelta(days=1)
    return start, end


def night_key(now: _dt.datetime, s: dict | None = None) -> str:
    """The night is named by the date it starts on."""
    return night_window(now, s)[0].date().isoformat()


def is_night(now: _dt.datetime, s: dict | None = None) -> bool:
    start, end = night_window(now, s)
    return start <= now < end


def armed(now: _dt.datetime, s: dict | None = None) -> bool:
    s = s or load()
    return s.get("armed_for") == night_key(now, s)


def tonight_jobs_may_run(now: _dt.datetime, s: dict | None = None) -> bool:
    s = s or load()
    return armed(now, s) and is_night(now, s)


def arm(now: _dt.datetime | None = None) -> str:
    """Work tonight: tonight's jobs run when the night starts. Returns when, in words."""
    now = now or _dt.datetime.now()
    s = load()
    save({"armed_for": night_key(now, s)})
    start, end = night_window(now, s)
    if start <= now:
        return f"Working now, until {end:%H:%M}."
    day = "tonight" if start.date() == now.date() else start.strftime("%A")
    return f"Starts {day} at {start:%H:%M} and stops starting new jobs at {end:%H:%M}."


def disarm() -> None:
    save({"armed_for": ""})


# ================================================================ the worker in the background
def worker_command(s: dict | None = None) -> list[str]:
    s = s or load()
    cmd = [sys.executable, "-m", "clipping.jobs.worker"]
    if s.get("stay_awake") and shutil.which("systemd-inhibit"):
        cmd = ["systemd-inhibit", "--what=sleep:idle", "--who=Clipping", "--why=Working on your jobs",
               "--mode=block"] + cmd
    return cmd


def start_worker(popen=None) -> bool:
    """Start the worker in the background (it carries on when the app is closed).
    False when one is already running."""
    from clipping.jobs import worker
    if worker.is_running():
        return False
    popen = popen or subprocess.Popen
    log = open(os.path.join(store.logs_dir(), "worker.log"), "ab")
    repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    popen(worker_command(), cwd=repo, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
          start_new_session=(os.name == "posix"))
    return True


# ================================================================ the morning report
def reports_dir() -> str:
    path = os.path.join(H.data_dir(), "reports")
    os.makedirs(path, exist_ok=True)
    return path


def write_report(start: _dt.datetime, end: _dt.datetime, ids: list[int] | None = None) -> str | None:
    """What the jobs did between start and end (or, given ``ids``, what those jobs did).
    None when nothing ran."""
    if ids is not None:
        jobs = [j for j in (store.get(i) for i in ids) if j is not None and j.finished_at]
    else:
        jobs = store.finished_between(store.now_text(start), store.now_text(end))
    if not jobs:
        return None
    data = {"from": store.now_text(start), "to": store.now_text(end), "seen": False,
            "jobs": [{"id": j.id, "kind": j.kind, "title": j.title, "status": j.status, "message": j.message,
                      "result": j.result, "log": j.log_path, "started": j.started_at, "finished": j.finished_at}
                     for j in jobs]}
    path = os.path.join(reports_dir(), f"{start:%Y-%m-%d %H%M}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return path


def latest_report(unseen_only: bool = True) -> tuple[str, dict] | None:
    folder = reports_dir()
    for name in sorted(os.listdir(folder), reverse=True):
        if not name.endswith(".json"):
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if unseen_only and data.get("seen"):
            return None
        return path, data
    return None


def mark_seen(path: str) -> None:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["seen"] = True
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except (OSError, ValueError):
        pass


KIND_WORDS = {"studio": ("clip run", "clip runs"), "export": ("export", "exports"),
              "download": ("download", "downloads"), "command": ("job", "jobs")}


def summary_line(report: dict) -> str:
    jobs = report.get("jobs") or []
    done = [j for j in jobs if j["status"] == store.DONE]
    failed = [j for j in jobs if j["status"] == store.FAILED]
    parts = []
    for kind, (one, many) in KIND_WORDS.items():
        n = sum(1 for j in done if j["kind"] == kind)
        if n:
            parts.append(f"{n} {one if n == 1 else many}")
    text = "While you slept: " + (", ".join(parts) + " done" if parts else "nothing finished")
    if failed:
        text += f", {len(failed)} failed"
    return text + "."


def report_text(report: dict) -> str:
    lines = [summary_line(report), ""]
    for j in report.get("jobs") or []:
        mark = {"done": "Done", "failed": "FAILED", "stopped": "Stopped"}.get(j["status"], j["status"])
        when = (j.get("finished") or "")[11:16]
        lines.append(f"{when}  {mark:7} {j['title']}")
        if j.get("message"):
            lines.append(f"        {j['message']}")
        if (j.get("result") or {}).get("path"):
            lines.append(f"        {j['result']['path']}")
    return "\n".join(lines)
