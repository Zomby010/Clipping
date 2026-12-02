"""Upgrade phase 3: the shared look (light/dark, channel colours) and the Home screen."""

from __future__ import annotations

import datetime as dt
import gc
import json
import os

import pytest

from clipping.ui import theme

OLD_KEYS = {  # every colour name the three apps used before phase 3
    "bg", "card", "text", "muted", "accent", "accent_dark", "ok", "bad", "warn", "log_bg", "log_fg",
    "player", "lane", "seg", "seg_line", "seg_sel", "react", "react_line",
}


@pytest.fixture(autouse=True)
def look_file(tmp_path, monkeypatch):
    path = tmp_path / "look.json"
    monkeypatch.setenv("CLIPPING_LOOK_FILE", str(path))
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))
    yield path
    theme.use(mode="light", channel="")      # leave the plain look for other tests


# ------------------------------------------------------------------ the look
def test_light_look_keeps_the_old_colours():
    pal = theme.palette()
    assert OLD_KEYS <= set(pal)
    assert pal["bg"] == "#f6f7f9" and pal["card"] == "#ffffff" and pal["text"] == "#1d2330"
    assert pal["accent"] == "#e8590c" and pal["accent_dark"] == "#c2410c"


def test_dark_look_and_channel_colours():
    dark = theme.palette("dark", "Sports")
    assert dark["mode"] == "dark" and dark["bg"] != theme.LIGHT["bg"]
    assert dark["accent"] == theme.CHANNELS["Sports"]["accent"]
    assert dark["accent_fg"] == theme.CHANNELS["Sports"]["light"]      # readable on a dark page
    assert theme.palette("light", "GTA 6")["accent_fg"] == theme.CHANNELS["GTA 6"]["dark"]
    assert theme.palette("light", "Kids")["accent"] != theme.palette("light", "Sports")["accent"]
    assert theme.palette("light", "No such channel")["accent"] == theme.CHANNELS[""]["accent"]
    assert theme.CHANNEL_NAMES == ["Kids", "Sports", "GTA 6"]


def test_look_is_saved_and_bad_values_are_ignored(look_file):
    assert theme.load() == {"mode": "light", "channel": ""}
    theme.save({"mode": "dark", "channel": "Kids"})
    assert theme.load() == {"mode": "dark", "channel": "Kids"}
    look_file.write_text(json.dumps({"mode": "purple", "channel": "Nope"}))
    assert theme.load() == {"mode": "light", "channel": ""}
    look_file.write_text("not json")
    assert theme.load() == {"mode": "light", "channel": ""}


def test_use_fills_an_apps_colours_in_place():
    theme.save({"mode": "dark", "channel": "GTA 6"})
    colors = {"bg": "#000000"}
    same = colors
    theme.use(colors)
    assert same is colors and colors["bg"] == theme.DARK["bg"]
    assert colors["accent"] == theme.CHANNELS["GTA 6"]["accent"]
    assert theme.CURRENT["card"] == theme.DARK["card"]
    theme.use(colors, mode="light", channel="")
    assert colors["card"] == "#ffffff" and theme.CURRENT["card"] == "#ffffff"


# ------------------------------------------------------------------ what Home counts
def test_summary_counts_queue_edits_and_videos_to_post(tmp_path):
    from clipping.downloader import download_queue as Q
    from clipping.downloader import history as H
    from clipping.editor import project as P
    from clipping.gui import home_app as HA

    conn = Q._conn()
    for status in ("waiting", "paused", "failed", "done"):
        conn.execute("INSERT INTO queue (position, url, status, added_at) VALUES (1, 'u', ?, 'x')", (status,))
    conn.commit()
    conn.close()
    video = tmp_path / "a.mp4"
    video.write_bytes(b"x")
    H.record("youtube", "a", title="A video", creator="Someone", path=str(video))
    H.record("youtube", "gone", title="Deleted", path=str(tmp_path / "gone.mp4"))

    edits = tmp_path / "My Edits"
    proj = P.Project(title="Today")
    P.save(proj, str(edits / "today"))
    ready = tmp_path / "Ready to post"
    ready.mkdir()
    (ready / "upload_manifest.json").write_text(json.dumps([{"rank": 1}, {"rank": 2, "youtube_video_id": "x"}]))

    d = HA.summary({"my_edits": str(edits), "ready_to_post": str(ready)})
    assert d["queue_waiting"] == 2 and d["queue_failed"] == 1
    assert d["edits_today"] == 1
    assert d["ready_waiting"] == 1
    assert [e.title for e in d["recent"]] == ["A video"]          # files that are gone are left out


def test_summary_never_fails_on_missing_folders(tmp_path):
    from clipping.gui import home_app as HA
    d = HA.summary({"my_edits": str(tmp_path / "no"), "ready_to_post": str(tmp_path / "no2")})
    assert d == {"queue_waiting": 0, "queue_failed": 0, "edits_today": 0, "ready_waiting": 0, "recent": [],
                 "jobs_now": 0, "jobs_tonight": 0, "jobs_running": 0, "report": None}


def test_greeting_and_plural():
    from clipping.gui import home_app as HA
    assert HA.greeting(dt.datetime(2026, 12, 2, 8)) == "Good morning"
    assert HA.greeting(dt.datetime(2026, 12, 2, 14)) == "Good afternoon"
    assert HA.greeting(dt.datetime(2026, 12, 2, 21)) == "Good evening"
    assert HA.plural(1, "edit") == "1 edit" and HA.plural(3, "edit") == "3 edits"


# ------------------------------------------------------------------ the Home window
@pytest.fixture
def home(tmp_path):
    tk = pytest.importorskip("tkinter")
    from clipping.downloader.history import Entry
    from clipping.gui import home_app as HA
    gc.collect()
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    entry = Entry(1, "youtube", "a", "u", "Heist goes wrong", "Some Creator", str(video), "720", 1, "download",
                  "2026-12-02T08:00:00")
    data = {"queue_waiting": 2, "queue_failed": 1, "edits_today": 0, "ready_waiting": 3, "recent": [entry]}
    launched, opened = [], []
    app = HA.HomeApp(root, launch_fn=lambda *a: launched.append(a), open_fn=opened.append,
                     summary_fn=lambda: data, now_fn=lambda: dt.datetime(2026, 12, 2, 9, 0))
    app.launched, app.opened, app.data_in, app.video = launched, opened, data, str(video)
    root.update()
    yield app
    root.destroy()
    gc.collect()


def _buttons(widget):
    from tkinter import ttk
    out = []
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button):
            out.append(child)
        out += _buttons(child)
    return out


def _press(root, text):
    for b in _buttons(root):
        if b.cget("text") == text:
            b.invoke()
            return
    raise AssertionError(f"no button {text!r}")


def test_home_tiles_open_the_apps(home):
    for key in ("download", "clips", "edit"):
        home.tile_buttons[key].invoke()
    assert home.launched == [("clipping_downloader.py",), ("clipping_studio.py",), ("clip_editor.py",)]
    assert "Good morning" in home.hello_var.get()


def test_home_shows_what_is_waiting_and_latest_downloads(home):
    assert home.waiting_lines == ["2 downloads in the queue, 1 failed", "3 videos ready, not posted yet"]
    assert home.recent_rows == [home.video]
    _press(home.root, "Make clips")
    _press(home.root, "Edit")
    assert home.launched[-2:] == [("clipping_studio.py", "--add", home.video),
                                  ("clip_editor.py", "--video", home.video)]
    _press(home.root, "Open folder")
    assert len(home.opened) == 1


def test_home_with_nothing_waiting(home):
    home.data_in.update(queue_waiting=0, queue_failed=0, ready_waiting=0, recent=[])
    home.refresh()
    assert home.waiting_lines == [] and home.recent_rows == []


def test_home_changes_and_keeps_the_look(home, look_file):
    from clipping.gui import home_app as HA
    home.set_look(channel="Sports")
    home.set_look(mode="dark")
    assert json.loads(look_file.read_text()) == {"mode": "dark", "channel": "Sports"}
    assert HA.COLORS["accent"] == theme.CHANNELS["Sports"]["accent"] and HA.COLORS["bg"] == theme.DARK["bg"]
    assert str(home.root.cget("background")) == theme.DARK["bg"]
    assert "next time" in home.look_note.get()
    home.set_look(channel=HA.ALL_CHANNELS)
    assert theme.load()["channel"] == ""


# ------------------------------------------------------------------ the other apps take the look
def test_studio_and_downloader_open_in_the_dark_look(tmp_path):
    tk = pytest.importorskip("tkinter")
    theme.save({"mode": "dark", "channel": "Kids"})
    gc.collect()
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        from clipping.gui import app as studio
        studio.StudioApp(root)
        root.update()
        assert studio.COLORS["bg"] == theme.DARK["bg"]
        assert studio.COLORS["accent"] == theme.CHANNELS["Kids"]["accent"]
        assert str(root.cget("background")) == theme.DARK["bg"]
    finally:
        root.destroy()
    root = tk.Tk()
    try:
        from clipping.gui import downloader_app as G
        app = G.DownloaderApp(root, probe_fn=lambda *a, **k: None, settings_file=str(tmp_path / "d.json"),
                              network_fn=lambda wifi_only: (True, ""), auto_update=False)
        root.update()
        assert G.COLORS["card"] == theme.DARK["card"]
        app.dq.shutdown()
    finally:
        root.destroy()
        gc.collect()


def test_home_script_exists():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.isfile(os.path.join(here, "clipping_home.py"))
    assert os.path.isfile(os.path.join(here, "assets", "app", "home.png"))
    with open(os.path.join(here, "scripts", "install_desktop_app.sh"), encoding="utf-8") as f:
        script = f.read()
    assert "clipping_home.py assets/app/home.png ClippingHome yes" in script
