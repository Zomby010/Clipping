"""The download queue: many videos, one or two at a time, with pause, carry on,
retry, stop, reorder, a speed limit, "only on Wi-Fi", and waiting for the
internet to come back. The queue is kept in the history database, so it is still
there after the Downloader is closed (a download that was running carries on
from where it stopped)."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field

from clipping.downloader import download as DL
from clipping.downloader import history, network, updater

WAITING, DOWNLOADING, PAUSED, DONE, FAILED, STOPPED = "waiting", "downloading", "paused", "done", "failed", "stopped"
WORDS = {WAITING: "Waiting", DOWNLOADING: "Downloading", PAUSED: "Paused", DONE: "Done", FAILED: "Failed",
         STOPPED: "Stopped"}
RETRY_SECONDS = 60
MAX_TRIES = 30

_TABLE = """
CREATE TABLE IF NOT EXISTS queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  position REAL NOT NULL,
  url TEXT NOT NULL,
  title TEXT,
  quality TEXT,
  options TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL,
  error TEXT,
  path TEXT,
  tries INTEGER NOT NULL DEFAULT 0,
  added_at TEXT NOT NULL
);
"""

_NETWORK_WORDS = ("could not reach the site", "timed out", "network", "connection", "temporary failure",
                  "getaddrinfo", "name resolution", "reset by peer")


@dataclass
class Job:
    id: int
    url: str
    title: str
    quality: str
    options: dict
    status: str = WAITING
    error: str = ""
    path: str = ""
    tries: int = 0
    position: float = 0
    added_at: str = ""
    # not saved
    info: dict | None = field(default=None, repr=False)
    done_bytes: int = 0
    total_bytes: int = 0
    speed: float = 0
    eta: float | None = None
    retry_at: float = 0
    note: str = ""            # e.g. "waiting for Wi-Fi"
    broken: bool = False      # the error looks like the site changed: a newer yt-dlp may fix it
    _cancel: threading.Event | None = field(default=None, repr=False)
    _pause: bool = False

    @property
    def percent(self) -> float:
        return min(100.0, self.done_bytes * 100 / self.total_bytes) if self.total_bytes else 0.0


def _conn():
    conn = history.connect()
    conn.executescript(_TABLE)
    return conn


class DownloadQueue:
    def __init__(self, settings: dict, download_fn=None, on_change=None, network_fn=None, clock=time.time):
        self.settings = settings           # read on every start: speed limit, Wi-Fi only, browser, parallel
        self.download_fn = download_fn or DL.download
        self.on_change = on_change or (lambda job=None: None)
        self.network_fn = network_fn or network.allowed
        self.clock = clock
        self.lock = threading.RLock()
        self.jobs: list[Job] = []
        self.held = ""                     # why nothing starts right now
        self.paused_all = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._load()

    # ------------------------------------------------------------------ saving
    def _load(self):
        with _conn() as conn:
            rows = conn.execute("SELECT * FROM queue ORDER BY position, id").fetchall()
        for r in rows:
            status = r["status"]
            if status == DOWNLOADING:
                status = WAITING           # it was running when the app closed: carry on
            self.jobs.append(Job(id=r["id"], url=r["url"], title=r["title"] or r["url"], quality=r["quality"] or "",
                                 options=json.loads(r["options"] or "{}"), status=status, error=r["error"] or "",
                                 path=r["path"] or "", tries=r["tries"], position=r["position"],
                                 added_at=r["added_at"]))

    def _save(self, job: Job):
        with _conn() as conn:
            conn.execute("UPDATE queue SET position=?, title=?, status=?, error=?, path=?, tries=? WHERE id=?",
                         (job.position, job.title, job.status, job.error, job.path, job.tries, job.id))

    # ------------------------------------------------------------------ adding
    def add(self, url: str, quality: str, title: str = "", info: dict | None = None,
            options: dict | None = None) -> Job:
        options = dict(options or {})
        with self.lock:
            pos = max((j.position for j in self.jobs), default=0) + 1
            with _conn() as conn:
                cur = conn.execute(
                    "INSERT INTO queue (position, url, title, quality, options, status, added_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (pos, url, title or url, quality, json.dumps(options), WAITING, history._now()))
                jid = cur.lastrowid
            job = Job(id=jid, url=url, title=title or url, quality=quality, options=options, position=pos,
                      added_at=history._now(), info=info)
            self.jobs.append(job)
        self.on_change(job)
        return job

    def has_url(self, url: str) -> bool:
        with self.lock:
            return any(j.url == url and j.status not in (DONE, STOPPED) for j in self.jobs)

    def get(self, job_id: int) -> Job | None:
        with self.lock:
            return next((j for j in self.jobs if j.id == job_id), None)

    # ------------------------------------------------------------------ controls
    def pause(self, job_id: int):
        job = self.get(job_id)
        if not job:
            return
        with self.lock:
            if job.status == DOWNLOADING and job._cancel is not None:
                job._pause = True
                job._cancel.set()
            elif job.status == WAITING:
                job.status = PAUSED
                self._save(job)
        self.on_change(job)

    def resume(self, job_id: int):
        job = self.get(job_id)
        if job and job.status in (PAUSED, FAILED, STOPPED):
            with self.lock:
                job.status, job.error, job.retry_at, job.note, job.tries = WAITING, "", 0, "", 0
                self._save(job)
            self.on_change(job)

    retry = resume

    def stop(self, job_id: int):
        """Stop and keep it in the list (the part already downloaded stays, so Retry carries on)."""
        job = self.get(job_id)
        if not job:
            return
        with self.lock:
            if job.status == DOWNLOADING and job._cancel is not None:
                job._pause = False
                job._cancel.set()
            elif job.status in (WAITING, PAUSED, FAILED):
                job.status = STOPPED
                self._save(job)
        self.on_change(job)

    def remove(self, job_id: int):
        job = self.get(job_id)
        if not job or job.status == DOWNLOADING:
            return
        with self.lock:
            self.jobs.remove(job)
            with _conn() as conn:
                conn.execute("DELETE FROM queue WHERE id=?", (job.id,))
        self.on_change(None)

    def clear_finished(self):
        with self.lock:
            gone = [j for j in self.jobs if j.status in (DONE, STOPPED)]
            for j in gone:
                self.jobs.remove(j)
            with _conn() as conn:
                conn.executemany("DELETE FROM queue WHERE id=?", [(j.id,) for j in gone])
        self.on_change(None)

    def move(self, job_id: int, step: int):
        """Move up (step -1) or down (+1) among the jobs not yet done."""
        with self.lock:
            order = sorted(self.jobs, key=lambda j: j.position)
            i = next((n for n, j in enumerate(order) if j.id == job_id), None)
            if i is None or not 0 <= i + step < len(order):
                return
            a, b = order[i], order[i + step]
            a.position, b.position = b.position, a.position
            self._save(a)
            self._save(b)
            self.jobs.sort(key=lambda j: j.position)
        self.on_change(None)

    def pause_all(self, on: bool):
        self.paused_all = on
        if on:
            for j in list(self.jobs):
                if j.status == DOWNLOADING:
                    self.pause(j.id)
        self.on_change(None)

    # ------------------------------------------------------------------ running
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def shutdown(self):
        self._stop.set()
        for j in list(self.jobs):
            if j.status == DOWNLOADING and j._cancel is not None:
                j._pause = True
                j._cancel.set()

    def running(self) -> list[Job]:
        with self.lock:
            return [j for j in self.jobs if j.status == DOWNLOADING]

    def tick(self):
        """Start what can start. Called by the loop (and by tests directly)."""
        if self.paused_all:
            return
        parallel = max(1, min(3, int(self.settings.get("parallel") or 1)))
        with self.lock:
            free = parallel - len(self.running())
            ready = [j for j in sorted(self.jobs, key=lambda j: j.position)
                     if j.status == WAITING and j.retry_at <= self.clock()]
        if free <= 0 or not ready:
            return
        ok, why = self.network_fn(bool(self.settings.get("wifi_only")))
        if not ok:
            if why != self.held:
                self.held = why
                self.on_change(None)
            return
        if self.held:
            self.held = ""
            self.on_change(None)
        for job in ready[:free]:
            self._begin(job)

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001  (never let the queue die)
                pass
            self._stop.wait(0.5)

    def _begin(self, job: Job):
        with self.lock:
            job.status, job.error, job.note = DOWNLOADING, "", ""
            job._cancel, job._pause = threading.Event(), False
            job.done_bytes = job.total_bytes = 0
            self._save(job)
        self.on_change(job)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()

    def request(self, job: Job) -> DL.Request:
        s, o = self.settings, job.options
        from clipping.downloader import settings as DS
        return DL.Request(
            url=job.url, quality=job.quality or str(s.get("quality") or "720"), root=DS.root_folder(s),
            subtitles=bool(o.get("subtitles", s.get("subtitles"))), sub_langs=str(o.get("sub_langs", s.get("sub_langs") or "en")),
            auto_subs=bool(o.get("auto_subs", s.get("auto_subs", True))),
            no_watermark=bool(o.get("no_watermark", s.get("no_watermark", True))),
            cookies_browser=str(s.get("cookies_browser") or ""), speed_limit=str(s.get("speed_limit") or ""),
            info=job.info)

    def _run(self, job: Job):
        def progress(d):
            job.done_bytes, job.total_bytes = d.get("done") or 0, d.get("total") or job.total_bytes
            job.speed, job.eta = d.get("speed") or 0, d.get("eta")
            if d.get("stage") == "finished":
                job.note = "Joining sound and picture…"
            self.on_change(job)

        try:
            res = self.download_fn(self.request(job), progress=progress, cancel=job._cancel)
        except DL.Cancelled:
            with self.lock:
                job.status = PAUSED if job._pause else STOPPED
                job.note = ""
                self._save(job)
            self.on_change(job)
            return
        except Exception as e:  # noqa: BLE001
            msg = str(e) or type(e).__name__
            with self.lock:
                job.tries += 1
                if any(w in msg.lower() for w in _NETWORK_WORDS) and job.tries < MAX_TRIES:
                    job.status, job.retry_at = WAITING, self.clock() + RETRY_SECONDS
                    job.note = "No internet: trying again in a minute."
                else:
                    job.status, job.error = FAILED, msg
                    job.broken = updater.looks_broken(msg)
                self._save(job)
            self.on_change(job)
            return
        with self.lock:
            job.status, job.path, job.note = DONE, res.path, ""
            job.done_bytes = job.total_bytes or job.done_bytes
            if res.entry and res.entry.title:
                job.title = res.entry.title
            self._save(job)
        self.on_change(job)
