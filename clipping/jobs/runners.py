"""
clipping.jobs.runners — How each kind of job is done.

  studio    a Clipping Studio run (``python main.py ...``) on links or files;
            args: {"cmd": [...], "videos": [...]}
  command   any other command; args: {"cmd": [...], "cwd": "..."}
  export    a Clip Editor edit exported to Ready to post; args: {"folder", "ready_root"}
  download  one video into the download folder; args: {"url", "quality"?, "root"?}

Each runner gets ``progress(fraction, message)``, a ``stop`` event and a log file,
and returns (message, result) or raises when the job failed.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import threading
import time

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


class Stopped(Exception):
    pass


def low_priority_prefix(enabled: bool = True) -> list[str]:
    """``nice`` and ``ionice`` in front of a command, where the laptop has them."""
    if not enabled or os.name != "posix":
        return []
    out = []
    if shutil.which("nice"):
        out += ["nice", "-n", "10"]
    if shutil.which("ionice"):
        out += ["ionice", "-c", "3"]
    return out


def run_command(cmd: list[str], cwd: str, progress, stop: threading.Event, log, low_priority: bool = True,
                poll: float = 0.5) -> tuple[str, dict]:
    """Run a command, its output into the log. The last line it printed shows as the job's message."""
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(low_priority_prefix(low_priority) + list(cmd), cwd=cwd or REPO_DIR, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=(os.name == "posix"))
    last = {"line": "", "at": 0.0}

    def read():
        for raw in iter(proc.stdout.readline, b""):
            text = raw.decode("utf-8", "replace")
            log.write(text)
            log.flush()
            line = text.strip()
            if line:
                last["line"] = line
    t = threading.Thread(target=read, daemon=True)
    t.start()
    while proc.poll() is None:
        if stop.is_set():
            try:
                os.killpg(proc.pid, signal.SIGTERM) if os.name == "posix" else proc.terminate()
            except (ProcessLookupError, PermissionError):
                pass
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL) if os.name == "posix" else proc.kill()
            raise Stopped()
        if time.monotonic() - last["at"] > 2:
            progress(None, last["line"][-120:])
            last["at"] = time.monotonic()
        time.sleep(poll)
    t.join(5)
    if proc.returncode != 0:
        raise RuntimeError(f"It stopped with an error (code {proc.returncode}). {last['line'][-160:]}".strip())
    return (last["line"][-120:] or "Finished."), {"returncode": 0}


def run_studio(args: dict, progress, stop, log, low_priority=True):
    message, result = run_command(args["cmd"], REPO_DIR, progress, stop, log, low_priority)
    n = len(args.get("videos") or [])
    return (f"Clips made from {n} video(s)." if n else message), result


def run_export(args: dict, progress, stop, log, low_priority=True):
    from clipping.editor import batch
    report = batch.export_many([args["folder"]], args["ready_root"], stop=stop,
                               on_progress=lambda i, n, f: progress((i + f) / max(1, n), None),
                               log=lambda text: (log.write(str(text) + "\n"), log.flush()))
    row = report[0] if report else {"ok": False, "skipped": "Nothing was exported."}
    if stop.is_set() and not row.get("ok"):
        raise Stopped()
    if not row.get("ok"):
        raise RuntimeError(row.get("skipped") or "The export failed.")
    return f"Exported in {row.get('seconds', 0):g} s.", {"path": row.get("path", "")}


def run_download(args: dict, progress, stop, log, low_priority=True):
    from clipping.downloader import download as D
    req = D.Request(url=args["url"], **{k: args[k] for k in ("quality", "root") if args.get(k)})

    def hook(d):
        total = d.get("total") or 0
        progress((d.get("done") or 0) / total if total else None, d.get("stage") or None)
    try:
        res = D.download(req, progress=hook, cancel=stop)
    except D.Cancelled:
        raise Stopped()
    log.write(f"Saved {res.path}\n")
    return f"Saved {os.path.basename(res.path)}.", {"path": res.path}


RUNNERS = {
    "studio": run_studio,
    "command": lambda a, p, s, log, low_priority=True: run_command(a["cmd"], a.get("cwd", ""), p, s, log,
                                                                   low_priority),
    "export": run_export,
    "download": run_download,
}
