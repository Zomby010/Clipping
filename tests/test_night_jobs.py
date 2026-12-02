"""Upgrade phase 6: one job list, Work tonight, the watch folder and the morning report."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import threading
import time

import pytest

from clipping.jobs import runners, store, tonight, watch, worker
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))
    watch._sizes.clear()


def _fake_table(calls, fail=(), wait_for_stop=()):
    def run(args, progress, stop, log, low_priority=True):
        calls.append(args["name"])
        progress(0.5, "half way")
        if args["name"] in wait_for_stop:
            while not stop.is_set():
                time.sleep(0.05)
            raise runners.Stopped()
        if args["name"] in fail:
            raise RuntimeError("it broke")
        return f"made {args['name']}", {"path": f"/x/{args['name']}.mp4"}
    return {k: run for k in store.KINDS}


# ------------------------------------------------------------------ the list
def test_jobs_run_in_order_and_tonights_wait():
    a = store.add("command", "A", {"name": "a"})
    b = store.add("command", "B", {"name": "b"}, tonight=True)
    c = store.add("command", "C", {"name": "c"})
    store.move(c.id, -1)
    assert [j.id for j in store.all_jobs()] == [c.id, a.id, b.id]
    assert store.counts() == {"now": 2, "tonight": 1, "running": 0, "failed_today": 0}
    assert store.claim_next(night=False).id == c.id
    assert store.claim_next(night=False).id == a.id
    assert store.claim_next(night=False) is None          # B waits for the night
    assert store.claim_next(night=True).id == b.id
    assert store.get(b.id).status == store.RUNNING and store.get(b.id).log_path.endswith(f"job {b.id}.log")


def test_stop_retry_remove_and_recover():
    a = store.add("command", "A", {"name": "a"})
    store.stop(a.id)
    assert store.get(a.id).status == store.STOPPED
    store.retry(a.id, tonight=True)
    assert store.get(a.id).status == store.WAITING and store.get(a.id).tonight
    run = store.claim_next(night=True)
    store.stop(run.id)
    assert store.get(run.id).status == store.STOPPING and store.wants_stop(run.id)
    store.remove(run.id)                                   # a running job can't be removed
    assert store.get(run.id) is not None
    store.finish(run.id, False, "Stopped.")
    assert store.get(run.id).status == store.STOPPED
    b = store.add("command", "B", {"name": "b"})
    store.claim_next(night=False)
    assert store.recover_stale(alive=lambda pid: False) == 1   # the laptop was switched off mid-job
    assert store.get(b.id).status == store.WAITING and "again" in store.get(b.id).message
    store.remove(a.id)
    assert store.get(a.id) is None


# ------------------------------------------------------------------ the night
def test_night_window_runs_past_midnight():
    s = dict(tonight.DEFAULTS, start="23:00", end="07:00")
    evening = dt.datetime(2026, 12, 2, 21, 0)
    assert tonight.night_window(evening, s) == (dt.datetime(2026, 12, 2, 23), dt.datetime(2026, 12, 3, 7))
    small_hours = dt.datetime(2026, 12, 3, 2, 30)
    assert tonight.night_window(small_hours, s) == (dt.datetime(2026, 12, 2, 23), dt.datetime(2026, 12, 3, 7))
    assert not tonight.is_night(evening, s) and tonight.is_night(small_hours, s)
    assert tonight.night_key(evening, s) == tonight.night_key(small_hours, s) == "2026-12-02"
    morning = dt.datetime(2026, 12, 3, 9, 0)
    assert tonight.night_key(morning, s) == "2026-12-03"
    day = dict(s, start="13:00", end="15:00")              # a "night" that doesn't cross midnight
    assert tonight.night_window(dt.datetime(2026, 12, 2, 16), day)[0] == dt.datetime(2026, 12, 3, 13)


def test_work_tonight_arms_only_that_night():
    tonight.save({"start": "23:00", "end": "07:00"})
    assert "tonight at 23:00" in tonight.arm(dt.datetime(2026, 12, 2, 21, 0))
    assert tonight.tonight_jobs_may_run(dt.datetime(2026, 12, 3, 1, 0))
    assert not tonight.tonight_jobs_may_run(dt.datetime(2026, 12, 2, 22, 0))     # not started yet
    assert not tonight.armed(dt.datetime(2026, 12, 3, 23, 30))                  # the next night isn't
    tonight.save({"start": "25:99"})
    assert tonight.load()["start"] == "23:00"                                    # a bad time is ignored


# ------------------------------------------------------------------ the worker
def test_worker_runs_now_jobs_and_leaves_tonights():
    calls = []
    store.add("command", "A", {"name": "a"})
    store.add("command", "B", {"name": "b"}, tonight=True)
    store.add("command", "C", {"name": "c"})
    out = worker.run(clock=lambda: dt.datetime(2026, 12, 2, 12), table=_fake_table(calls, fail=("c",)),
                     low_priority=False)
    assert out["ran"] == 2 and calls == ["a", "c"] and out["report"] is None
    jobs = {j.title: j for j in store.all_jobs()}
    assert jobs["A"].status == store.DONE and jobs["A"].result == {"path": "/x/a.mp4"} and jobs["A"].message == "made a"
    assert jobs["C"].status == store.FAILED and jobs["C"].message == "it broke"
    assert "it broke" in open(jobs["C"].log_path, encoding="utf-8").read()
    assert jobs["B"].status == store.WAITING


def test_worker_waits_for_the_night_then_writes_the_morning_report():
    calls = []
    tonight.save({"start": "23:00", "end": "07:00"})
    tonight.arm(dt.datetime(2026, 12, 2, 22, 0))
    store.add("export", "Export: Heist", {"name": "heist"}, tonight=True)
    store.add("studio", "Make clips: match", {"name": "match"}, tonight=True)
    times = iter([dt.datetime(2026, 12, 2, 22, 0), dt.datetime(2026, 12, 2, 22, 30)]
                 + [dt.datetime(2026, 12, 2, 23, 5)] * 20)
    slept = []
    out = worker.run(clock=lambda: next(times), sleep=slept.append, table=_fake_table(calls), low_priority=False)
    assert slept and calls == ["heist", "match"] and out["report"]
    path, rep = tonight.latest_report()
    assert tonight.summary_line(rep) == "While you slept: 1 clip run, 1 export done."
    assert "Export: Heist" in tonight.report_text(rep) and "/x/heist.mp4" in tonight.report_text(rep)
    tonight.mark_seen(path)
    assert tonight.latest_report() is None


def test_stop_reaches_a_running_job():
    calls = []
    job = store.add("command", "Long", {"name": "long"})
    t = threading.Thread(target=worker.run, kwargs={"table": _fake_table(calls, wait_for_stop=("long",)),
                                                     "low_priority": False})
    t.start()
    for _ in range(100):
        if store.get(job.id).status == store.RUNNING:
            break
        time.sleep(0.05)
    store.stop(job.id)
    t.join(10)
    assert store.get(job.id).status == store.STOPPED


def test_only_one_worker_at_a_time():
    held = worker._try_lock()
    try:
        assert worker.is_running()
        assert worker.run(table={}, low_priority=False) == {"already_running": True, "ran": 0}
        launched = []
        assert tonight.start_worker(popen=lambda *a, **k: launched.append(a)) is False and not launched
    finally:
        held.close()
    assert not worker.is_running()
    launched = []
    assert tonight.start_worker(popen=lambda cmd, **k: launched.append(cmd))
    assert launched[0][-2:] == ["-m", "clipping.jobs.worker"]


# ------------------------------------------------------------------ real runners
def test_command_runner_logs_stops_and_fails(tmp_path):
    seen = []
    with open(tmp_path / "log.txt", "w", encoding="utf-8") as log:
        msg, _ = runners.run_command([sys.executable, "-c", "print('first'); print('All done')"], "",
                                     lambda f, m: seen.append(m), threading.Event(), log)
        assert msg == "All done"
        with pytest.raises(RuntimeError, match="code 3"):
            runners.run_command([sys.executable, "-c", "import sys; sys.exit(3)"], "", lambda f, m: None,
                                threading.Event(), log, low_priority=False)
        stop = threading.Event()
        threading.Timer(0.5, stop.set).start()
        started = time.monotonic()
        with pytest.raises(runners.Stopped):
            runners.run_command([sys.executable, "-c", "import time; time.sleep(30)"], "", lambda f, m: None,
                                stop, log)
        assert time.monotonic() - started < 10
    assert "first" in (tmp_path / "log.txt").read_text()


def test_export_runner_exports_an_edit(tmp_path):
    import subprocess
    from clipping.editor import media
    from clipping.editor import project as P
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:d=3:r=10",
                    "-f", "lavfi", "-i", "sine=d=3", "-shortest", "-pix_fmt", "yuv420p", str(video)], check=True)
    pr = P.Project(title="Night export")
    src = pr.add_source(media.probe(str(video)))
    pr.add_segment(src.id, 0, 2)
    folder = str(tmp_path / "edit")
    P.save(pr, folder)
    job = store.add("export", "Export: Night export", {"folder": folder, "ready_root": str(tmp_path / "ready")})
    worker.run_job(store.claim_next(False))
    done = store.get(job.id)
    assert done.status == store.DONE, done.message
    assert os.path.exists(done.result["path"])
    assert len(json.load(open(tmp_path / "ready" / "upload_manifest.json"))) == 1


# ------------------------------------------------------------------ the watch folder
def test_watch_folder_takes_each_finished_video_once(tmp_path):
    folder = tmp_path / "watch"
    folder.mkdir()
    (folder / "a.mp4").write_bytes(b"x" * 10)
    (folder / "notes.txt").write_text("not a video")
    cmd = lambda path, profile: ["echo", path, profile]  # noqa: E731
    assert watch.scan(str(folder), now=0, command=cmd) == []                # first look: is it still copying?
    (folder / "b.mp4").write_bytes(b"y" * 5)
    assert watch.scan(str(folder), now=10, command=cmd) == []               # a: same size but not long enough
    (folder / "b.mp4").write_bytes(b"y" * 50)                               # b is still growing
    added = watch.scan(str(folder), now=40, command=cmd, profile="GTA 6")
    assert [j.title for j in added] == ["Make clips: a.mp4"]
    assert added[0].tonight and added[0].args["cmd"] == ["echo", str(folder / "a.mp4"), "GTA 6"]
    assert [j.title for j in watch.scan(str(folder), now=80, command=cmd, tonight=False)] == ["Make clips: b.mp4"]
    assert not store.get(added[0].id + 1).tonight
    assert watch.scan(str(folder), now=200, command=cmd) == []              # never twice
    assert watch.scan(str(tmp_path / "missing"), now=0, command=cmd) == []


def test_watch_folder_command_uses_the_studio_settings(tmp_path, monkeypatch):
    from clipping.gui import settings as S
    monkeypatch.setattr(S, "SETTINGS_FILE", str(tmp_path / "studio_settings.json"))
    S.save_settings({"values": {"clips": 2}, "profiles": {"Kids": {"clips": 5}}, "last_profile": ""})
    cmd = watch.studio_command("/v/a.mp4", "Kids")
    assert "/v/a.mp4" in cmd and cmd[cmd.index("--clips") + 1] == "5"


# ------------------------------------------------------------------ in the windows
def test_jobs_window_lists_runs_and_arms_tonight(app):  # noqa: F811
    from clipping.gui import jobs_window as JW
    started = []
    job = JW.export_tonight("/edits/a", "/ready", "Heist")
    w = JW.JobsWindow(app.root, start_worker=lambda: started.append(1),
                      clock=lambda: dt.datetime(2026, 12, 2, 20, 0), opener=lambda p: None)
    app.root.update()
    assert w.tree.get_children() == (str(job.id),)
    assert w.tree.item(str(job.id))["values"][2] == "Tonight"
    w.tree.selection_set(str(job.id))
    app.root.update()
    assert str(w.b["now"].cget("state")) == "normal" and str(w.b["retry"].cget("state")) == "disabled"
    w.run_now()
    assert not store.get(job.id).tonight and started == [1]
    w.start_var.set("22:30")
    w.work_tonight()
    assert tonight.load()["start"] == "22:30" and tonight.armed(dt.datetime(2026, 12, 2, 20, 0))
    assert "On for" in w.night_var.get() and len(started) == 2
    w.close()


def test_morning_report_shows_on_home_and_in_the_window(app):  # noqa: F811
    from clipping.gui import home_app as HA
    from clipping.gui import jobs_window as JW
    j = store.add("export", "Export: Heist", {})
    store.claim_next(False)
    store.finish(j.id, True, "Exported in 30 s.", {"path": "/r/heist.mp4"})
    tonight.write_report(dt.datetime(2000, 1, 1), dt.datetime(2100, 1, 1))
    d = HA.summary()
    assert d["report"] == "While you slept: 1 export done."
    w = JW.JobsWindow(app.root, start_worker=lambda: None, opener=lambda p: None)
    app.root.update()
    assert w.report_row.winfo_ismapped()
    w.show_report()
    assert tonight.latest_report() is None and not w.report_row.winfo_ismapped()
    w.close()


def test_editor_export_tonight_adds_a_job(app, monkeypatch):  # noqa: F811
    from clipping.editor.gui import review_panels
    asked = []
    monkeypatch.setattr(review_panels.messagebox, "askyesno", lambda *a, **k: asked.append(a) or True)
    seg = app.project.add_segment(app.src.id, 1, 3)
    app.commit(keep_selection=seg.id)
    app.export_tonight()                                   # (upgrade phase 7 checks it first; "Export anyway")
    jobs = store.all_jobs()
    assert len(jobs) == 1 and jobs[0].kind == "export" and jobs[0].tonight
    assert jobs[0].args["folder"] == app.project.folder and "tonight" in app.status_var.get()


def test_studio_do_it_tonight_adds_a_job(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from clipping.gui import settings as S
    monkeypatch.setattr(S, "SETTINGS_FILE", str(tmp_path / "studio_settings.json"))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        from clipping.gui import app as studio
        a = studio.StudioApp(root)
        a.links.delete("1.0", "end")
        a.links.insert("1.0", "https://www.youtube.com/watch?v=abc123")
        job = a.start_tonight()
        assert job.kind == "studio" and job.tonight and "main.py" in " ".join(job.args["cmd"])
        assert job.args["videos"] == ["https://www.youtube.com/watch?v=abc123"]
    finally:
        root.destroy()
