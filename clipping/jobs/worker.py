"""
clipping.jobs.worker — Does the jobs on the list, one after another.

    python -m clipping.jobs.worker

Only one worker runs at a time (a lock file next to ``clipping.db``). It runs at low
priority (nice 10, idle disk priority) so the laptop stays usable, picks up "now"
jobs at once and tonight's jobs during the night once "Work tonight" was pressed,
looks in the watch folder, and stops when nothing is left to do. After a night's
work it writes the morning report. The Jobs window starts it for you, wrapped in
``systemd-inhibit`` so the laptop doesn't sleep while it works.
"""

from __future__ import annotations

import datetime as _dt
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback

from clipping.downloader import history as H
from clipping.jobs import runners, store, tonight, watch

POLL_SECONDS = 30


def lock_path() -> str:
    return os.path.join(H.data_dir(), "worker.lock")


def _try_lock():
    """An open, locked file, or None when another worker holds it."""
    f = open(lock_path(), "a+")
    try:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        return None
    except ImportError:          # not Linux: no lock, still works
        pass
    return f


def is_running() -> bool:
    f = _try_lock()
    if f is None:
        return True
    f.close()
    return False


def lower_priority() -> None:
    if os.name != "posix":
        return
    try:
        os.nice(10)
    except OSError:
        pass
    if shutil.which("ionice"):
        subprocess.run(["ionice", "-c", "3", "-p", str(os.getpid())], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_job(job: store.Job, table=None) -> str:
    """Do one job that is already marked running. Returns its final status."""
    table = table or runners.RUNNERS
    stop = threading.Event()
    state = {"fraction": 0.0, "done": False}

    def watch_stop():
        while not state["done"]:
            if store.wants_stop(job.id):
                stop.set()
                return
            time.sleep(1)
    threading.Thread(target=watch_stop, daemon=True).start()

    def progress(fraction, message):
        if fraction is not None:
            state["fraction"] = fraction
        store.progress(job.id, state["fraction"], message)

    os.makedirs(os.path.dirname(job.log_path), exist_ok=True)
    with open(job.log_path, "a", encoding="utf-8") as log:
        log.write(f"--- {store.now_text()} {job.title}\n")
        try:
            message, result = table[job.kind](job.args, progress, stop, log, low_priority=False)
            store.finish(job.id, True, message, result)
        except runners.Stopped:
            store.finish(job.id, False, "Stopped.")
        except Exception as e:  # noqa: BLE001 - written in the log and shown on the job
            log.write(traceback.format_exc())
            store.finish(job.id, False, str(e) or e.__class__.__name__)
        finally:
            state["done"] = True
    return store.get(job.id).status


def run(clock=_dt.datetime.now, sleep=time.sleep, poll: float = POLL_SECONDS, table=None,
        low_priority: bool | None = None, scan=watch.scan) -> dict:
    """Work until nothing is left (now, or tonight once armed). Returns what it did."""
    lock = _try_lock()
    if lock is None:
        return {"already_running": True, "ran": 0}
    ran, night_from, night_ids = 0, None, []
    try:
        s = tonight.load()
        if s["low_priority"] if low_priority is None else low_priority:
            lower_priority()
        store.recover_stale()
        while True:
            s = tonight.load()
            now = clock()
            if s["watch_on"]:
                try:
                    scan(s["watch_folder"], tonight=s["watch_when"] == "tonight", profile=s["watch_profile"])
                except Exception:  # noqa: BLE001 - a bad watch folder must not stop the jobs
                    pass
            night_ok = tonight.tonight_jobs_may_run(now, s)
            job = store.claim_next(night_ok)
            if job is not None:
                if night_ok and night_from is None:
                    night_from = tonight.night_window(now, s)[0]
                if night_from is not None:
                    night_ids.append(job.id)
                run_job(job, table)
                ran += 1
                continue
            counts = store.counts()
            _start, end = tonight.night_window(now, s)
            waiting_for_night = tonight.armed(now, s) and now < end and (counts["tonight"] or s["watch_on"])
            if not waiting_for_night:
                break
            sleep(poll)
        report = tonight.write_report(night_from, clock(), ids=night_ids) if night_from else None
        return {"already_running": False, "ran": ran, "report": report}
    finally:
        lock.close()


def main(argv=None) -> int:
    result = run()
    if result.get("already_running"):
        print("Another worker is already doing the jobs.")
        return 0
    print(f"Finished {result['ran']} job(s)." + (f" Report: {result['report']}" if result.get("report") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
