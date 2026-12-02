"""Downloader phase 2: the queue, playlists and channels with filters, saved Sources,
sign-in check, Wi-Fi only, and keeping yt-dlp up to date. No test uses the internet."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from clipping.downloader import download as DL
from clipping.downloader import download_queue as Q
from clipping.downloader import history as H
from clipping.downloader import lists as L
from clipping.downloader import network, signin, updater
from clipping.downloader import probe as PR
from clipping.downloader import settings as DS


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))


def fake_result(path="/tmp/x.mp4", title="T"):
    return DL.Result(path=path, cover=None, subtitles=[], notes="",
                     entry=SimpleNamespace(title=title))


def wait(cond, secs=5):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


# ------------------------------------------------------------------ queue
def test_queue_runs_in_order_one_at_a_time_and_survives_a_restart(tmp_path):
    order, gate = [], threading.Event()

    def dl(req, progress=None, cancel=None):
        order.append(req.url)
        progress({"stage": "downloading", "done": 5, "total": 10, "speed": 1, "eta": 3})
        gate.wait(5)
        return fake_result(str(tmp_path / (req.url[-1] + ".mp4")))

    s = {**DS.DEFAULTS, "root": str(tmp_path)}
    q = Q.DownloadQueue(s, download_fn=dl, network_fn=lambda w: (True, ""))
    a, b, c = (q.add(f"https://youtu.be/{x}", "720") for x in "abc")
    q.move(c.id, -1)                                   # c before b
    q.tick()
    wait(lambda: a.status == Q.DOWNLOADING and a.percent == 50)
    q.tick()                                           # one at a time
    assert b.status == c.status == Q.WAITING
    gate.set()
    for _ in range(3):
        wait(lambda: not q.running())
        q.tick()
    wait(lambda: all(j.status == Q.DONE for j in (a, b, c)))
    assert order == ["https://youtu.be/a", "https://youtu.be/c", "https://youtu.be/b"]

    again = Q.DownloadQueue(s, download_fn=dl)
    assert [j.status for j in sorted(again.jobs, key=lambda j: j.position)] == [Q.DONE] * 3
    again.clear_finished()
    assert Q.DownloadQueue(s).jobs == []


def test_two_at_a_time_and_a_running_download_carries_on_after_a_restart(tmp_path):
    started = []

    def dl(req, progress=None, cancel=None):
        started.append(req.url)
        cancel.wait(5)
        raise DL.Cancelled()

    s = {**DS.DEFAULTS, "root": str(tmp_path), "parallel": 2}
    q = Q.DownloadQueue(s, download_fn=dl, network_fn=lambda w: (True, ""))
    jobs = [q.add(f"https://youtu.be/{x}", "720") for x in "abc"]
    q.tick()
    wait(lambda: len(started) == 2)
    assert jobs[2].status == Q.WAITING
    # the app is closed mid-download: next time it waits again (yt-dlp carries on the .part file)
    reopened = Q.DownloadQueue(s)
    assert [j.status for j in reopened.jobs] == [Q.WAITING] * 3
    q.shutdown()


def test_pause_carry_on_stop_and_retry(tmp_path):
    calls = []

    def dl(req, progress=None, cancel=None):
        calls.append(req.url)
        if len(calls) == 1:
            cancel.wait(5)
            raise DL.Cancelled()
        if len(calls) == 2:
            raise DL.DownloadError("Could not read this link: ERROR: Unable to extract nsig function")
        return fake_result()

    q = Q.DownloadQueue({**DS.DEFAULTS, "root": str(tmp_path)}, download_fn=dl, network_fn=lambda w: (True, ""))
    job = q.add("https://youtu.be/a", "720")
    q.tick()
    wait(lambda: job.status == Q.DOWNLOADING)
    q.pause(job.id)
    wait(lambda: job.status == Q.PAUSED)
    q.tick()
    assert len(calls) == 1                     # paused jobs don't start
    q.resume(job.id)
    q.tick()
    wait(lambda: job.status == Q.FAILED)
    assert job.broken and "nsig" in job.error   # a newer yt-dlp may fix it
    q.retry(job.id)
    q.tick()
    wait(lambda: job.status == Q.DONE)
    other = q.add("https://youtu.be/b", "480")
    q.stop(other.id)
    assert other.status == Q.STOPPED and not q.has_url("https://youtu.be/b")
    q.remove(other.id)
    assert q.get(other.id) is None


def test_no_internet_waits_and_tries_again(tmp_path):
    now = [1000.0]
    calls = []

    def dl(req, progress=None, cancel=None):
        calls.append(1)
        if len(calls) == 1:
            raise DL.DownloadError("Could not reach the site. Check the internet connection and try again.")
        return fake_result()

    q = Q.DownloadQueue({**DS.DEFAULTS, "root": str(tmp_path)}, download_fn=dl, network_fn=lambda w: (True, ""),
                        clock=lambda: now[0])
    job = q.add("https://youtu.be/a", "720")
    q.tick()
    wait(lambda: job.status == Q.WAITING and job.retry_at)
    assert "try" in job.note.lower()
    q.tick()
    assert len(calls) == 1                     # not before the minute is up
    now[0] += Q.RETRY_SECONDS + 1
    q.tick()
    wait(lambda: job.status == Q.DONE)


def test_wifi_only_holds_the_queue(tmp_path):
    q = Q.DownloadQueue({**DS.DEFAULTS, "root": str(tmp_path), "wifi_only": True},
                        download_fn=lambda *a, **k: fake_result(),
                        network_fn=lambda wifi_only: (not wifi_only, "On mobile data: waiting for Wi-Fi"))
    job = q.add("https://youtu.be/a", "720")
    q.tick()
    assert job.status == Q.WAITING and "mobile data" in q.held
    q.settings["wifi_only"] = False
    q.tick()
    wait(lambda: job.status == Q.DONE)
    assert q.held == ""


def test_queue_request_uses_settings_and_job_choices(tmp_path):
    s = {**DS.DEFAULTS, "root": str(tmp_path), "speed_limit": "1M", "cookies_browser": "firefox"}
    q = Q.DownloadQueue(s)
    job = q.add("https://youtu.be/a", "480", options={"subtitles": True, "sub_langs": "sw"})
    req = q.request(job)
    assert (req.quality, req.subtitles, req.sub_langs, req.speed_limit, req.cookies_browser) == \
        ("480", True, "sw", "1M", "firefox")


# ------------------------------------------------------------------ network
def nm(stdout, metered=""):
    def run(cmd, **k):
        if "GENERAL.METERED" in cmd:
            return SimpleNamespace(stdout=metered, returncode=0)
        return SimpleNamespace(stdout=stdout, returncode=0)
    return run


def test_wifi_or_mobile_data():
    assert network.connection_kind(nm("wifi:connected:wlp2s0\nethernet:unavailable:eno1\n")) == "wifi"
    assert network.connection_kind(nm("gsm:connected:cdc-wdm0\n")) == "mobile"
    assert network.connection_kind(nm("wifi:disconnected:wlp2s0\n")) == "none"
    assert network.allowed(False, nm("gsm:connected:x\n")) == (True, "")
    assert network.allowed(True, nm("gsm:connected:x\n"))[0] is False
    assert network.allowed(True, nm("wifi:connected:w\n", "GENERAL.METERED:no\n")) == (True, "")
    ok, why = network.allowed(True, nm("wifi:connected:w\n", "GENERAL.METERED:yes (guessed)\n"))
    assert not ok and "metered" in why

    def broken(cmd, **k):
        raise OSError("no nmcli")
    assert network.allowed(True, broken) == (True, "")


# ------------------------------------------------------------------ lists
def entries(n=6):
    today = dt.date(2026, 12, 2)
    return [{"id": f"v{i}", "title": f"GTA 6 heist part {i}" if i % 2 == 0 else f"Football fails {i}",
             "url": f"https://www.youtube.com/watch?v=v{i}", "duration": 60 * (i + 1),
             "view_count": 500_000 * i, "upload_date": (today - dt.timedelta(days=2 * i)).strftime("%Y%m%d")}
            for i in range(n)]


def test_list_filters():
    info = {"_type": "playlist", "extractor_key": "YoutubeTab", "entries": entries()}
    items = L.items_from(info)
    assert [i.id for i in items] == ["v0", "v1", "v2", "v3", "v4", "v5"]
    today = dt.date(2026, 12, 2)
    pick = lambda **k: [i.id for i in L.apply(items, L.ListFilter(**k), today=today)]  # noqa: E731
    assert pick(days=7) == ["v0", "v1", "v2", "v3"]
    assert pick(min_views=1_000_000) == ["v2", "v3", "v4", "v5"]
    assert pick(min_seconds=180, max_seconds=300) == ["v2", "v3", "v4"]
    assert pick(contains="gta heist") == ["v0", "v2", "v4"]
    assert pick(top=2, min_views=1) == ["v1", "v2"]
    H.record("youtube", "v1")
    L.mark_known(items)
    assert pick(top=2, min_views=1) == ["v2", "v3"]
    assert pick(top=2, min_views=1, skip_downloaded=False) == ["v1", "v2"]
    assert L.ListFilter(days=7, min_views=1_000_000, top=10).describe() == \
        "last 7 days, over 1,000,000 views, newest 10, not downloaded before"


def test_missing_dates_are_read_from_each_page_only_when_needed():
    flat = [{k: v for k, v in e.items() if k not in ("upload_date", "view_count")} for e in entries(30)]
    full = {e["id"]: e for e in entries(30)}
    info = {"_type": "playlist", "extractor_key": "YoutubeTab", "entries": flat}
    items = L.items_from(info)
    opened = []

    def details(it):
        opened.append(it.id)
        return full[it.id]
    got = L.apply(items, L.ListFilter(days=7), details=details, today=dt.date(2026, 12, 2))
    assert [i.id for i in got] == ["v0", "v1", "v2", "v3"]
    assert len(opened) < 12                      # stops after a few too-old videos
    opened.clear()
    L.apply(L.items_from(info), L.ListFilter(contains="heist"), details=details)
    assert opened == []                          # title filter needs no pages


def test_channel_tabs_are_read():
    info = {"_type": "playlist", "extractor_key": "YoutubeTab", "webpage_url": "https://www.youtube.com/@x",
            "entries": [{"_type": "url", "ie_key": "YoutubeTab", "url": "https://www.youtube.com/@x/videos"},
                        {"_type": "url", "ie_key": "YoutubeTab", "url": "https://www.youtube.com/@x/shorts"}]}
    tabs = {"https://www.youtube.com/@x/videos": {"entries": entries(2)},
            "https://www.youtube.com/@x/shorts": {"entries": [{"id": "s1", "title": "Short", "url": "u"}]}}
    items = L.items_from(info, list_fn=lambda url: tabs[url])
    assert {i.id for i in items} == {"v0", "v1", "s1"}


def test_saved_sources():
    s = L.save_source("Big GTA creator", "https://www.youtube.com/@x/videos", L.ListFilter(days=7, top=5))
    again = L.save_source("Renamed", "https://www.youtube.com/@x/videos", L.ListFilter(days=3))
    assert again.id == s.id and [x.name for x in L.list_sources()] == ["Renamed"]
    assert L.list_sources()[0].filter.days == 3 and L.list_sources()[0].last_checked is None
    L.mark_checked(s.id)
    assert L.list_sources()[0].last_checked
    L.delete_source(s.id)
    assert L.list_sources() == []
    assert L.ListFilter.from_json("not json") == L.ListFilter()


# ------------------------------------------------------------------ sign-in
def test_where_you_are_logged_in(tmp_path):
    jar = [SimpleNamespace(domain=".instagram.com", name="sessionid"), SimpleNamespace(domain=".x.com", name="guest_id"),
           SimpleNamespace(domain=".youtube.com", name="SAPISID"), SimpleNamespace(domain="example.com", name="sid")]
    res = {r.site: r.logged_in for r in signin.check("firefox", jar=jar)}
    assert res["instagram"] and res["youtube"] and not res["x"] and not res["facebook"]
    (tmp_path / "snap/firefox/common/.mozilla/firefox").mkdir(parents=True)
    (tmp_path / "snap/chromium/common/chromium").mkdir(parents=True)
    assert signin.installed_browsers(home=str(tmp_path)) == ["firefox", "chromium"]
    assert signin.profile_for("chromium", home=str(tmp_path)) == str(tmp_path / "snap/chromium/common/chromium")
    assert signin.profile_for("firefox", home=str(tmp_path)) is None   # yt-dlp finds Snap Firefox itself
    assert signin.cookie_option("") is None and signin.cookie_option("firefox")[0] == "firefox"


# ------------------------------------------------------------------ yt-dlp updates
def test_update_once_a_day_and_go_back():
    ran = []

    def runner(cmd, **k):
        ran.append(cmd[-1])
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    today = dt.date(2026, 12, 2)
    assert updater.due_today(today)
    fetch = lambda url: json.dumps({"info": {"version": "2099.1.1"}}).encode()  # noqa: E731
    msg = updater.update(runner, fetch, today)
    assert "Updated yt-dlp" in msg and ran == ["yt-dlp[default]==2099.1.1"]
    assert not updater.due_today(today) and updater.due_today(today + dt.timedelta(days=1))
    assert updater.previous_version() == updater.installed_version()
    assert "Went back" in updater.go_back(runner)
    assert updater.newer("2026.12.1", "2026.11.23") and not updater.newer("2026.11.23", "2026.11.23")
    same = lambda url: json.dumps({"info": {"version": updater.installed_version()}}).encode()  # noqa: E731
    assert "is the newest" in updater.update(runner, same, today)

    def offline(url):
        raise OSError("no internet")
    assert "Could not check" in updater.update(runner, offline, today)
    assert updater.looks_broken("ERROR: [youtube] x: Unable to extract nsig") and not updater.looks_broken("Private")


# ------------------------------------------------------------------ the window
@pytest.fixture
def window(tmp_path):
    tk = pytest.importorskip("tkinter")
    from clipping.gui import downloader_app as G
    import test_downloader as T
    import gc
    gc.collect()   # Tk objects left by earlier tests must be freed here, not in a download thread
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    T.FakeYDL.calls = []
    T.FakeYDL.info = T.fake_info()
    settings_file = str(tmp_path / "dl.json")
    DS.save({**DS.DEFAULTS, "root": str(tmp_path / "keep")}, settings_file)
    full = {e["id"]: e for e in entries(6)}

    def probe(url, browser=""):
        if "list=" in url or "@" in url:
            info = {"_type": "playlist", "id": "PL", "title": "GTA channel", "extractor_key": "YoutubeTab",
                    "webpage_url": url, "entries": entries(6)}
            return PR.Probe(url=url, info=info, site=PR.sites.site_for_url(url))
        vid = url.rsplit("=", 1)[-1]
        if vid in full:
            return PR.Probe(url=url, info=full[vid], site=PR.sites.site_for_url(url))
        return PR.probe(url, browser, ydl_class=T.FakeYDL)

    started = []

    def download(req, progress=None, cancel=None):
        started.append(req.url)
        T.FakeYDL.info = T.fake_info(id=req.url.rsplit("=", 1)[-1], title="Video " + req.url[-2:])
        return DL.download(req, progress, cancel, ydl_class=T.FakeYDL)

    app = G.DownloaderApp(root, probe_fn=probe, download_fn=download, launch_fn=lambda *a: None,
                          open_fn=lambda p: None, settings_file=settings_file,
                          network_fn=lambda w: (True, ""), auto_update=False,
                          signin_fn=lambda b: signin.check(b, jar=[SimpleNamespace(domain=".x.com", name="auth_token")]))
    app.started = started
    root.geometry("1040x800")
    root.update()
    yield app
    app.dq.shutdown()
    root.destroy()
    import gc
    gc.collect()   # free Tk objects here, on the main thread


def pump(app, cond, limit=400):
    for _ in range(limit):
        app.root.update()
        if cond():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


def test_window_list_filter_download_ticked_and_save_source(window, monkeypatch):
    app = window
    app.link_var.set("https://www.youtube.com/playlist?list=PL")
    app.look_up()
    pump(app, lambda: app.list_frame.winfo_ismapped())
    app.flt["contains"].set("heist")
    app.find_in_list()
    pump(app, lambda: app.list_items)
    assert [i.id for i in app.list_items] == ["v0", "v2", "v4"]
    app._flip("v2")                                    # untick one
    app.download_ticked()
    pump(app, lambda: len(app.started) == 2 and not app.dq.running())
    assert app.started == ["https://www.youtube.com/watch?v=v0", "https://www.youtube.com/watch?v=v4"]
    pump(app, lambda: len(app.entries) == 2)

    monkeypatch.setattr(G_simpledialog(), "askstring", lambda *a, **k: "GTA heists")
    app.save_as_source()
    assert [s.name for s in L.list_sources()] == ["GTA heists"]
    assert L.list_sources()[0].filter.contains == "heist"
    # checking the Source finds only what is new (v2: v0 and v4 were downloaded)
    app.stree.selection_set(app.stree.get_children()[0])
    app.check_source()
    pump(app, lambda: [i.id for i in app.list_items] == ["v2"])
    pump(app, lambda: L.list_sources()[0].last_checked)


def G_simpledialog():
    from clipping.gui import downloader_panels
    return downloader_panels.simpledialog


def test_window_many_links_queue_buttons_and_settings(window):
    app = window
    n = app.add_many(["https://youtu.be/aaa https://youtu.be/bbb", "not a link", "https://youtu.be/aaa"])
    assert n == 2 and "1 line did not look like a link" in app.status_var.get()
    pump(app, lambda: all(j.status == Q.DONE for j in app.dq.jobs))
    app.refresh_queue()
    first = app.qtree.get_children()[0]
    app.qtree.selection_set(first)
    app._queue_buttons()
    assert str(app.qbtn["remove"].cget("state")) == "normal" and str(app.qbtn["pause"].cget("state")) == "disabled"
    app.dq.clear_finished()
    pump(app, lambda: not app.qtree.get_children())

    win = app.many_links()
    app.many_text.insert("1.0", "https://youtu.be/ccc\n")
    win.update()
    assert win.winfo_exists()
    win.destroy()

    sw = app.open_settings()
    app.check_signin("firefox")
    pump(app, lambda: "Logged in: X" in app.signin_result.get())
    sw.destroy()

    app.speed_var.set("fast")
    app._queue_settings_changed()
    assert "should look like 1M" in app.status_var.get()
    app.speed_var.set("1M")
    app.wifi_var.set(True)
    app._queue_settings_changed()
    assert DS.load(app.settings_file)["speed_limit"] == "1M" and DS.load(app.settings_file)["wifi_only"] is True
