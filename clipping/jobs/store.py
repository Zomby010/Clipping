"""
clipping.jobs.store — The job list, kept in ``clipping.db`` next to the download history.

A job is one slow piece of work: ``kind`` says which (see runners.py), ``args``
holds what it needs. Jobs marked ``tonight`` wait for the night's start time;
the others run as soon as a worker is free. Statuses:

  waiting -> running -> done | failed | stopped
  running -> stopping (Stop pressed) -> stopped
"""

from __future__ import annotations

import datetime as _dt
import json
import os
from dataclasses import dataclass, field

from clipping.downloader import history as H

WAITING, RUNNING, STOPPING, DONE, FAILED, STOPPED = "waiting", "running", "stopping", "done", "failed", "stopped"
OPEN = (WAITING, RUNNING, STOPPING)
KINDS = ("studio", "export", "download", "command")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  args TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'waiting',
  tonight INTEGER NOT NULL DEFAULT 0,
  position REAL NOT NULL DEFAULT 0,
  progress REAL NOT NULL DEFAULT 0,
  message TEXT NOT NULL DEFAULT '',
  result TEXT NOT NULL DEFAULT '{}',
  log_path TEXT NOT NULL DEFAULT '',
  pid INTEGER,
  added_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status);
"""


def now_text(now: _dt.datetime | None = None) -> str:
    return (now or _dt.datetime.now()).isoformat(timespec="seconds")


def connect():
    conn = H.connect()
    conn.executescript(_SCHEMA)
    return conn


def logs_dir() -> str:
    path = os.path.join(H.data_dir(), "job logs")
    os.makedirs(path, exist_ok=True)
    return path


@dataclass
class Job:
    id: int
    kind: str
    title: str
    args: dict = field(default_factory=dict)
    status: str = WAITING
    tonight: bool = False
    position: float = 0
    progress: float = 0
    message: str = ""
    result: dict = field(default_factory=dict)
    log_path: str = ""
    pid: int | None = None
    added_at: str = ""
    started_at: str | None = None
    finished_at: str | None = None

    @property
    def is_open(self) -> bool:
        return self.status in OPEN

    @property
    def when(self) -> str:
        return "Tonight" if self.tonight and self.status == WAITING else "Now" if self.status == WAITING else ""

    def describe(self) -> str:
        if self.status == RUNNING:
            return f"Working… {int(self.progress * 100)} %" + (f" · {self.message}" if self.message else "")
        if self.status == WAITING:
            return "Waiting for tonight" if self.tonight else "Waiting"
        if self.status == STOPPING:
            return "Stopping…"
        if self.status == DONE:
            return "Done" + (f" · {self.message}" if self.message else "")
        if self.status == FAILED:
            return "Failed: " + (self.message or "see the log")
        return "Stopped"


def _row(r) -> Job:
    return Job(id=r["id"], kind=r["kind"], title=r["title"], args=json.loads(r["args"] or "{}"),
               status=r["status"], tonight=bool(r["tonight"]), position=r["position"], progress=r["progress"],
               message=r["message"], result=json.loads(r["result"] or "{}"), log_path=r["log_path"], pid=r["pid"],
               added_at=r["added_at"], started_at=r["started_at"], finished_at=r["finished_at"])


# ================================================================ adding and listing
def add(kind: str, title: str, args: dict, tonight: bool = False) -> Job:
    if kind not in KINDS:
        raise ValueError(f"Unknown kind of job: {kind}")
    conn = connect()
    try:
        pos = (conn.execute("SELECT MAX(position) FROM jobs").fetchone()[0] or 0) + 1
        cur = conn.execute("INSERT INTO jobs (kind, title, args, tonight, position, added_at) VALUES (?,?,?,?,?,?)",
                           (kind, title, json.dumps(args), int(tonight), pos, now_text()))
        conn.commit()
        return get(cur.lastrowid, conn)
    finally:
        conn.close()


def get(job_id: int, conn=None) -> Job | None:
    own = conn is None
    conn = conn or connect()
    try:
        r = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return _row(r) if r else None
    finally:
        if own:
            conn.close()


def all_jobs(limit: int = 200) -> list[Job]:
    """Open jobs first (in the order they will run), then the finished ones, newest first."""
    conn = connect()
    try:
        open_ = [_row(r) for r in conn.execute(
            "SELECT * FROM jobs WHERE status IN (?,?,?) ORDER BY status='waiting', tonight, position", OPEN)]
        rest = [_row(r) for r in conn.execute(
            "SELECT * FROM jobs WHERE status NOT IN (?,?,?) ORDER BY finished_at DESC, id DESC LIMIT ?",
            (*OPEN, limit))]
        return open_ + rest
    finally:
        conn.close()


def counts() -> dict:
    out = {"now": 0, "tonight": 0, "running": 0, "failed_today": 0}
    conn = connect()
    try:
        for r in conn.execute("SELECT status, tonight, COUNT(*) n FROM jobs WHERE status IN (?,?,?) "
                              "GROUP BY status, tonight", OPEN):
            if r["status"] == WAITING:
                out["tonight" if r["tonight"] else "now"] += r["n"]
            else:
                out["running"] += r["n"]
        today = _dt.date.today().isoformat()
        out["failed_today"] = conn.execute("SELECT COUNT(*) FROM jobs WHERE status=? AND finished_at >= ?",
                                           (FAILED, today)).fetchone()[0]
        return out
    finally:
        conn.close()


# ================================================================ changing
def _set(job_id: int, **values) -> None:
    if "args" in values:
        values["args"] = json.dumps(values["args"])
    if "result" in values:
        values["result"] = json.dumps(values["result"])
    if "tonight" in values:
        values["tonight"] = int(values["tonight"])
    conn = connect()
    try:
        conn.execute(f"UPDATE jobs SET {', '.join(k + '=?' for k in values)} WHERE id=?", (*values.values(), job_id))
        conn.commit()
    finally:
        conn.close()


def claim_next(night: bool) -> Job | None:
    """The next job to run (and mark it running). ``night`` = tonight's jobs may run too."""
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        sql = "SELECT * FROM jobs WHERE status=?" + ("" if night else " AND tonight=0") + \
              " ORDER BY tonight, position LIMIT 1"
        r = conn.execute(sql, (WAITING,)).fetchone()
        if not r:
            conn.execute("COMMIT")
            return None
        log = os.path.join(logs_dir(), f"job {r['id']}.log")
        conn.execute("UPDATE jobs SET status=?, started_at=?, progress=0, message='', log_path=?, pid=? WHERE id=?",
                     (RUNNING, now_text(), log, os.getpid(), r["id"]))
        conn.execute("COMMIT")
        return get(r["id"], conn)
    finally:
        conn.close()


def progress(job_id: int, fraction: float, message: str | None = None) -> None:
    values = {"progress": round(min(1.0, max(0.0, fraction)), 3)}
    if message is not None:
        values["message"] = message[:200]
    _set(job_id, **values)


def finish(job_id: int, ok: bool, message: str = "", result: dict | None = None) -> None:
    job = get(job_id)
    status = DONE if ok else STOPPED if job and job.status == STOPPING else FAILED
    _set(job_id, status=status, message=message[:300], result=result or {}, finished_at=now_text(),
         progress=1.0 if ok else (job.progress if job else 0), pid=None)


def stop(job_id: int) -> None:
    """Stop: a waiting job is stopped at once, a running one when its worker sees it."""
    job = get(job_id)
    if not job:
        return
    if job.status == WAITING:
        _set(job_id, status=STOPPED, finished_at=now_text())
    elif job.status == RUNNING:
        _set(job_id, status=STOPPING)


def wants_stop(job_id: int) -> bool:
    job = get(job_id)
    return bool(job and job.status == STOPPING)


def retry(job_id: int, tonight: bool | None = None) -> None:
    job = get(job_id)
    if job and not job.is_open:
        conn = connect()
        try:
            pos = (conn.execute("SELECT MAX(position) FROM jobs").fetchone()[0] or 0) + 1
        finally:
            conn.close()
        _set(job_id, status=WAITING, progress=0, message="", finished_at=None, started_at=None, position=pos,
             tonight=job.tonight if tonight is None else tonight)


def set_tonight(job_id: int, tonight: bool) -> None:
    job = get(job_id)
    if job and job.status == WAITING:
        _set(job_id, tonight=tonight)


def move(job_id: int, step: int) -> None:
    """Move a waiting job up (-1) or down (+1) the list."""
    waiting = [j for j in all_jobs() if j.status == WAITING]
    ids = [j.id for j in waiting]
    if job_id not in ids:
        return
    i = ids.index(job_id)
    k = min(len(ids) - 1, max(0, i + step))
    if k == i:
        return
    a, b = waiting[i], waiting[k]
    _set(a.id, position=b.position)
    _set(b.id, position=a.position)


def remove(job_id: int) -> None:
    job = get(job_id)
    if job and job.status != RUNNING and job.status != STOPPING:
        conn = connect()
        try:
            conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
            conn.commit()
        finally:
            conn.close()


def forget_finished(older_than_days: int = 14) -> int:
    cutoff = (_dt.datetime.now() - _dt.timedelta(days=older_than_days)).isoformat(timespec="seconds")
    conn = connect()
    try:
        n = conn.execute("DELETE FROM jobs WHERE status NOT IN (?,?,?) AND finished_at < ?", (*OPEN, cutoff)).rowcount
        conn.commit()
        return n
    finally:
        conn.close()


def recover_stale(alive=None) -> int:
    """Jobs left 'running' by a worker that died (power cut, laptop shut) go back to waiting."""
    alive = alive or _pid_alive
    n = 0
    for job in [j for j in all_jobs() if j.status in (RUNNING, STOPPING)]:
        if not job.pid or not alive(job.pid):
            if job.status == STOPPING:
                _set(job.id, status=STOPPED, finished_at=now_text(), pid=None)
            else:
                _set(job.id, status=WAITING, pid=None, message="Started again after the laptop stopped.")
            n += 1
    return n


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def finished_between(start: str, end: str) -> list[Job]:
    conn = connect()
    try:
        return [_row(r) for r in conn.execute(
            "SELECT * FROM jobs WHERE finished_at >= ? AND finished_at <= ? ORDER BY finished_at", (start, end))]
    finally:
        conn.close()
