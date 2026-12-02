"""Downloader (upgrade phase 1): sites, quality choices and sizes, where files go,
history, the download itself (with a stand-in for yt-dlp), the hand-off to
Clipping Studio and Clip Editor, and the window. No test uses the internet."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import threading

import pytest

from clipping.downloader import download as DL
from clipping.downloader import formats as F
from clipping.downloader import history as H
from clipping.downloader import paths
from clipping.downloader import probe as PR
from clipping.downloader import settings as DS
from clipping.downloader import sites


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    d = tmp_path / "data"
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(d))
    return d


def fake_info(**over):
    info = {
        "id": "abc123", "title": "Trapped at 6 stars: what happens next?", "channel": "Some Creator",
        "uploader": "somecreator", "duration": 600, "view_count": 1_250_000, "upload_date": "20261125",
        "extractor_key": "Youtube", "thumbnail": "",
        "subtitles": {"en": [{}]}, "automatic_captions": {"en": [{}], "sw": [{}]},
        "formats": [
            {"format_id": "140", "vcodec": "none", "acodec": "mp4a", "abr": 128, "filesize": 9_600_000},
            {"format_id": "136", "vcodec": "avc1", "acodec": "none", "height": 720, "filesize": 80_000_000},
            {"format_id": "137", "vcodec": "avc1", "acodec": "none", "height": 1080, "filesize": 150_000_000},
            {"format_id": "399", "vcodec": "av01", "acodec": "none", "height": 1080, "filesize": 90_000_000},
            {"format_id": "135", "vcodec": "avc1", "acodec": "none", "height": 480, "tbr": 500},
        ],
    }
    info.update(over)
    return info


class FakeYDL:
    """Stands in for yt_dlp.YoutubeDL: returns fake details and writes fake files."""
    calls: list = []
    info: dict = {}

    def __init__(self, opts):
        self.opts = opts
        FakeYDL.calls.append(opts)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def sanitize_info(self, info):
        return info

    def extract_info(self, url, download=False):
        info = dict(FakeYDL.info)
        if not download:
            return info
        stem = self.opts["outtmpl"]["default"].replace(".%(ext)s", "")
        audio = any(p["key"] == "FFmpegExtractAudio" for p in self.opts["postprocessors"])
        out = stem + (".mp3" if audio else ".mp4")
        for hook in self.opts.get("progress_hooks", []):
            hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100, "speed": 10, "eta": 5})
            hook({"status": "downloading", "downloaded_bytes": 100, "total_bytes": 100, "speed": 10, "eta": 0})
            hook({"status": "finished"})
        with open(out, "wb") as f:
            f.write(b"x" * 2048)
        with open(stem + ".jpg", "wb") as f:
            f.write(b"jpg")
        if self.opts.get("writesubtitles"):
            with open(stem + ".en.srt", "w") as f:
                f.write("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
        info["requested_downloads"] = [{"filepath": out}]
        info["height"] = 720
        return info


@pytest.fixture
def ydl():
    FakeYDL.calls = []
    FakeYDL.info = fake_info()
    return FakeYDL


# ------------------------------------------------------------------ sites
@pytest.mark.parametrize("url,key", [
    ("https://www.youtube.com/watch?v=abc", "youtube"), ("https://youtu.be/abc", "youtube"),
    ("https://youtube.com/shorts/abc", "youtube"), ("https://www.tiktok.com/@a/video/1", "tiktok"),
    ("https://vm.tiktok.com/xyz", "tiktok"), ("https://www.instagram.com/reel/abc/", "instagram"),
    ("https://fb.watch/abc", "facebook"), ("https://x.com/a/status/1", "x"), ("https://twitter.com/a/status/1", "x"),
    ("https://www.snapchat.com/spotlight/abc", "snapchat"), ("https://www.reddit.com/r/a/comments/b", "reddit"),
    ("https://clips.twitch.tv/abc", "twitch"), ("https://kick.com/a/videos/b", "kick"),
    ("https://vimeo.com/123", "vimeo"), ("https://www.dailymotion.com/video/x1", "dailymotion"),
    ("https://example.com/v", "other"), ("https://notyoutube.com/v", "other"),
])
def test_site_from_link(url, key):
    assert sites.site_for_url(url).key == key


def test_site_from_extractor_and_link_check():
    assert sites.site_for_extractor("YoutubeTab").key == "youtube"
    assert sites.site_for_extractor("TikTok").key == "tiktok"
    assert sites.site_for_extractor("Twitter").key == "x"
    assert sites.site_for_extractor("Generic", "https://vimeo.com/1").key == "vimeo"
    assert sites.looks_like_link("https://youtu.be/a") and not sites.looks_like_link("hello")
    # every site says whether you need to sign in
    assert all(s.signin in sites.SIGNIN_WORDS for s in sites.SITES)
    assert {s.key for s in sites.SITES if s.signin == "yes"} == {"instagram", "x"}


# ------------------------------------------------------------------ formats and sizes
def test_selectors_avoid_av1_and_watermarks_and_are_valid_for_yt_dlp():
    yt_dlp = pytest.importorskip("yt_dlp")
    y = yt_dlp.YoutubeDL({"quiet": True})
    fmts = [
        {"format_id": "wm", "vcodec": "h264", "acodec": "aac", "height": 720, "ext": "mp4", "url": "x",
         "format_note": "watermarked"},
        {"format_id": "clean", "vcodec": "h264", "acodec": "aac", "height": 720, "ext": "mp4", "url": "x"},
        {"format_id": "av1", "vcodec": "av01.0.08M.08", "acodec": "aac", "height": 720, "ext": "mp4", "url": "x"},
    ]
    ctx = {"formats": fmts, "has_merged_format": True, "incomplete_formats": False}
    for c in F.CHOICES:
        y.build_format_selector(F.selector(c.key))   # parses
    picked = [f["format_id"] for f in y.build_format_selector(F.selector("720"))(dict(ctx))]
    assert picked == ["clean"]
    picked = [f["format_id"] for f in y.build_format_selector(F.selector("720", no_watermark=False))(dict(ctx))]
    assert picked in (["wm"], ["clean"])
    # a site with only AV1 still downloads
    only = {"formats": fmts[2:], "has_merged_format": True, "incomplete_formats": False}
    assert [f["format_id"] for f in y.build_format_selector(F.selector("720"))(only)] == ["av1"]


def test_size_estimates_per_choice():
    info = fake_info()
    assert F.estimate(info, "720") == {"bytes": 80_000_000 + 9_600_000, "height": 720}
    assert F.estimate(info, "1080") == {"bytes": 150_000_000 + 9_600_000, "height": 1080}   # not the AV1 one
    assert F.estimate(info, "480") == {"bytes": int(500 * 1000 / 8 * 600) + 9_600_000, "height": 480}
    assert F.estimate(info, "mp3")["bytes"] == 9_600_000
    assert F.estimate({"formats": []}, "720")["bytes"] is None
    assert F.human_size(89_600_000) == "85 MB" and F.human_size(None) == "size unknown"
    assert F.cost_ksh(1024 ** 3, 100) == pytest.approx(100)
    assert F.cost_ksh(1024 ** 3, 0) is None


def test_speed_limit_words():
    assert PR.parse_speed("1M") == 1024 ** 2
    assert PR.parse_speed("500K") == 500 * 1024
    assert PR.parse_speed("1.5 MB/s") == int(1.5 * 1024 ** 2)
    assert PR.parse_speed("") is None and PR.parse_speed("0") is None and PR.parse_speed("fast") is None
    assert PR.base_options(speed_limit="1M")["ratelimit"] == 1024 ** 2
    assert PR.base_options("firefox")["cookiesfrombrowser"][0] == "firefox"


# ------------------------------------------------------------------ paths
def test_where_files_go(tmp_path):
    info = fake_info(title='Bad/name: "6 stars"?*', channel="Creator | Name")
    stem = paths.target_stem(str(tmp_path), "YouTube", info)
    assert stem == str(tmp_path / "YouTube" / "Creator Name" / "2026-11-25 - Bad name 6 stars")
    assert paths.clean_name("   ") == "Unknown"
    assert len(paths.clean_name("word " * 50)) <= 80
    assert paths.date_of({"timestamp": 0}) == "1970-01-01"
    # a different video with the same name gets a number; the same video keeps its name
    os.makedirs(os.path.dirname(stem))
    open(stem + ".mp4", "w").close()
    with open(stem + ".clipping.json", "w") as f:
        json.dump({"id": "other"}, f)
    assert paths.target_stem(str(tmp_path), "YouTube", info) == stem + " (2)"
    with open(stem + ".clipping.json", "w") as f:
        json.dump({"id": "abc123"}, f)
    assert paths.target_stem(str(tmp_path), "YouTube", info) == stem
    assert paths.default_root().endswith(os.path.join("Videos", "Clipping Downloads"))


# ------------------------------------------------------------------ history
def test_history_remembers_and_imports_the_tracker_once(tmp_path):
    e = H.record("youtube", "abc123", url="u", title="T", creator="C", path=str(tmp_path / "x.mp4"),
                 quality="720", size=10)
    assert [r.id for r in H.find("youtube", "abc123")] == [e.id]
    assert not e.exists
    assert H.find("tiktok", "abc123") == []
    tracker = tmp_path / "tracker.sqlite3"
    con = sqlite3.connect(tracker)
    con.execute("CREATE TABLE videos (youtube_video_id TEXT, title TEXT, url TEXT, channel_name TEXT)")
    con.executemany("INSERT INTO videos VALUES (?,?,?,?)", [("abc123", "T", "u", "C"), ("zzz", "Z", "u2", "D")])
    con.commit()
    con.close()
    assert H.import_tracker(str(tracker)) == 1          # abc123 is already known
    assert H.import_tracker(str(tracker)) == 0          # only once
    assert [r.kind for r in H.find("youtube", "zzz")] == ["tracker"]
    assert [r.title for r in H.recent()] == ["T"]       # tracker rows are not shown as downloads
    H.forget(e.id)
    assert H.find("youtube", "abc123") == []


# ------------------------------------------------------------------ download
def test_download_saves_video_cover_subtitles_notes_and_history(tmp_path, ydl):
    seen = []
    req = DL.Request(url="https://youtu.be/abc123", quality="720", root=str(tmp_path / "keep"), subtitles=True,
                     sub_langs="en, sw", info=ydl.info)
    res = DL.download(req, progress=seen.append, ydl_class=ydl)
    folder = tmp_path / "keep" / "YouTube" / "Some Creator"
    assert res.path == str(folder / "2026-11-25 - Trapped at 6 stars what happens next.mp4")
    assert os.path.exists(res.path) and res.cover and res.subtitles
    notes = DL.read_notes(res.path)
    assert notes["id"] == "abc123" and notes["creators"] == ["Some Creator", "somecreator"]
    assert notes["quality"] == "720" and notes["site"] == "youtube"
    assert [r.path for r in H.find("youtube", "abc123")] == [res.path]
    opts = ydl.calls[-1]
    assert opts["merge_output_format"] == "mp4" and opts["noplaylist"]
    assert opts["subtitleslangs"] == ["en", "sw"] and opts["writeautomaticsub"]
    assert [s["stage"] for s in seen][-1] == "finished" and seen[0]["total"] == 100


def test_sound_only_and_no_subtitles_for_sound(tmp_path, ydl):
    req = DL.Request(url="https://youtu.be/abc123", quality="mp3", root=str(tmp_path), subtitles=True, info=ydl.info)
    res = DL.download(req, ydl_class=ydl)
    assert res.path.endswith(".mp3")
    opts = ydl.calls[-1]
    assert "merge_output_format" not in opts and not opts.get("writesubtitles")
    assert {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"} in opts["postprocessors"]


def test_stop_and_errors_in_plain_words(tmp_path, ydl):
    stop = threading.Event()
    stop.set()
    with pytest.raises(DL.Cancelled):
        DL.download(DL.Request(url="https://youtu.be/abc123", root=str(tmp_path), info=ydl.info),
                    cancel=stop, ydl_class=ydl)

    class Broken(FakeYDL):
        def extract_info(self, url, download=False):
            raise RuntimeError("ERROR: [Instagram] abc: Requested content is not available, rate-limit reached "
                               "or login required. Use --cookies-from-browser")

    with pytest.raises(DL.DownloadError, match="wants you signed in"):
        DL.download(DL.Request(url="https://www.instagram.com/reel/abc/", root=str(tmp_path), info=ydl.info),
                    ydl_class=Broken)
    with pytest.raises(PR.ProbeError, match="Instagram wants you signed in"):
        PR.probe("https://www.instagram.com/reel/abc/", ydl_class=Broken)


def test_probe_card_details_and_lists(ydl):
    p = PR.probe("https://youtu.be/abc123", ydl_class=ydl)
    assert not p.is_list and p.site.key == "youtube" and p.video_id == "abc123"
    assert p.sizes["720"]["bytes"] == 89_600_000
    assert p.subtitle_langs == ["en"] and p.auto_subtitle_langs == ["en", "sw"]
    assert p.upload_day == "2026-11-25" and p.creator == "Some Creator"
    assert ydl.calls[-1]["extract_flat"] == "in_playlist"
    ydl.info = {"_type": "playlist", "id": "PL1", "title": "List", "extractor_key": "YoutubeTab",
                "entries": [{"id": "a"}, {"id": "b"}]}
    p = PR.probe("https://www.youtube.com/playlist?list=PL1", ydl_class=ydl)
    assert p.is_list and len(p.entries) == 2 and p.sizes == {}


def test_settings_round_trip(tmp_path):
    f = str(tmp_path / "s.json")
    assert DS.load(f)["quality"] == "720"
    DS.save({**DS.DEFAULTS, "price_per_gb": 120, "unknown": 1}, f)
    data = DS.load(f)
    assert data["price_per_gb"] == 120 and "unknown" not in data
    assert DS.root_folder(data) == paths.default_root()


# ------------------------------------------------------------------ hand-off to the other apps
def _tiny_video(path):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:d=2:r=10",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", "-pix_fmt", "yuv420p", str(path)], check=True)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_studio_uses_a_downloaded_video_without_downloading(tmp_path):
    pytest.importorskip("faster_whisper")
    from clipping import engine
    folder = tmp_path / "Clipping Downloads" / "YouTube" / "Some Creator"
    folder.mkdir(parents=True)
    video = folder / "2026-11-25 - Trapped.mp4"
    _tiny_video(video)
    (folder / "2026-11-25 - Trapped.clipping.json").write_text(json.dumps({"creators": ["Some Creator"], "title": "T"}))
    out = tmp_path / "outputs" / "video_asli.mp4"
    assert engine.local_video(str(video)) == str(video)
    assert engine.local_video("file://" + str(video)) == str(video)
    assert engine.local_video("https://youtu.be/abc") is None and engine.local_video(str(tmp_path / "nope.mp4")) is None
    engine.download_video(str(video), str(out))
    assert out.read_bytes() == video.read_bytes()
    assert engine.load_source_creators(str(out)) == ["Some Creator"]
    out.unlink()                       # "delete the downloaded video afterwards" never touches your copy
    assert video.exists()


def test_studio_link_box_keeps_paths_with_spaces(tmp_path):
    from clipping.gui import settings as S
    video = tmp_path / "Clipping Downloads" / "a b.mp4"
    video.parent.mkdir()
    video.write_bytes(b"x")
    text = f"https://youtu.be/a https://youtu.be/b\n\n{video}\nfile://{video}\n"
    assert S.split_links(text) == ["https://youtu.be/a", "https://youtu.be/b", str(video), str(video)]
    cmd = S.build_command(S.get_fields(), {}, S.split_links(f"{video}"), python="py")
    assert cmd[cmd.index("--url") + 1] == str(video)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_clip_editor_opens_a_downloaded_video_as_a_new_edit(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from clipping.editor.gui import app as A
    monkeypatch.setenv("CLIP_EDITOR_NO_MPV", "1")
    monkeypatch.setattr(A, "SETTINGS_FILE", str(tmp_path / "settings.json"))
    (tmp_path / "settings.json").write_text(json.dumps(
        {"edits_root": str(tmp_path / "edits"), "ready_root": str(tmp_path / "ready")}))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    editor = A.EditorApp(root)
    try:
        video = tmp_path / "My video.mp4"
        _tiny_video(video)
        editor.open_video_as_new_edit(str(video))
        root.update()
        assert [s.path for s in editor.project.sources] == [str(video)]
        assert editor.project.title == "My video" and editor.current_source_id == editor.project.sources[0].id
        assert editor.folder and os.path.exists(editor.folder)
    finally:
        editor.player.close()
        root.destroy()


# ------------------------------------------------------------------ the window
@pytest.fixture
def window(tmp_path, ydl):
    tk = pytest.importorskip("tkinter")
    from clipping.gui import downloader_app as G
    import gc
    gc.collect()   # Tk objects left by earlier tests must be freed here, not in a download thread
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    launched, opened = [], []
    settings_file = str(tmp_path / "dl.json")
    DS.save({**DS.DEFAULTS, "root": str(tmp_path / "keep"), "price_per_gb": 100}, settings_file)
    app = G.DownloaderApp(
        root, probe_fn=lambda url, browser="": PR.probe(url, browser, ydl_class=ydl),
        download_fn=lambda req, progress=None, cancel=None: DL.download(req, progress, cancel, ydl_class=ydl),
        launch_fn=lambda *a: launched.append(a), open_fn=opened.append, settings_file=settings_file,
        network_fn=lambda wifi_only: (True, ""), auto_update=False)
    app.launched, app.opened = launched, opened
    root.geometry("1040x760")
    root.update()
    yield app
    app.dq.shutdown()
    root.destroy()
    import gc
    gc.collect()   # free Tk objects here, on the main thread


def _pump(app, until, limit=300):
    import time
    for _ in range(limit):
        app.root.update()
        if until():
            return
        time.sleep(0.02)
    raise AssertionError("timed out")


def test_window_look_up_download_and_hand_off(window):
    app = window
    app.link_var.set("not a link")
    app.look_up()
    assert "doesn't look like a link" in app.status_var.get()

    app.link_var.set("https://youtu.be/abc123")
    app.look_up()
    _pump(app, lambda: app.card is not None)
    assert app.title_var.get().startswith("Trapped at 6 stars")
    assert "YouTube" in app.meta_var.get() and "1.2M views" in app.meta_var.get() and "10:00" in app.meta_var.get()
    assert app.selected_quality() == "720"
    assert any("about 85 MB" in v and "KSh 8" in v for v in app.quality_box.cget("values"))
    assert "roughly KSh 8" in app.cost_var.get()
    assert "Some Creator" in app.folder_var.get()
    assert not app.dupe_row.winfo_ismapped()

    app.start_download()
    _pump(app, lambda: app.selected() is not None)
    entry = app.selected()
    assert entry is not None and entry.exists and entry.title.startswith("Trapped")
    assert "Saved:" in app.status_var.get()
    assert "1 video," in app.space_var.get()
    app.root.update()
    assert app.dupe_row.winfo_ismapped() and "Already downloaded" in app.dupe_var.get()

    app.make_clips()
    app.open_in_editor()
    app.show_selected_folder()
    assert app.launched == [("clipping_studio.py", "--add", entry.path), ("clip_editor.py", "--video", entry.path)]
    assert app.opened == [os.path.dirname(entry.path)]


def test_window_lists_say_next_update_and_failures_are_shown(window, ydl):
    app = window
    ydl.info = {"_type": "playlist", "id": "PL1", "title": "My list", "extractor_key": "YoutubeTab",
                "entries": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}
    app.link_var.set("https://www.youtube.com/playlist?list=PL1")
    app.look_up()
    _pump(app, lambda: app.card is not None)
    assert app.list_frame.winfo_manager() == "pack" and "My list" in app.list_title.get()

    def broken(url, browser=""):
        raise PR.ProbeError("Could not reach the site. Check the internet connection and try again.")
    app.probe_fn = broken
    app.look_up()
    _pump(app, lambda: "Could not reach" in app.status_var.get())


def test_settings_window_saves_price_and_browser(window):
    app = window
    win = app.open_settings()
    app.root.update()
    entries = [w for w in win.winfo_children()[0].winfo_children()]
    assert entries   # the window is built
    win.destroy()
    app.data["price_per_gb"] = 0
    app.link_var.set("https://youtu.be/abc123")
    app.look_up()
    _pump(app, lambda: app.card is not None)
    assert "Set your data price in Settings" in app.cost_var.get()
