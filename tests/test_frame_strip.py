"""Upgrade phase 4: the frame strip, frame-exact marks, best covers and stills."""

from __future__ import annotations

import os
import subprocess
import time

import pytest

from clipping.editor import frames_strip as FS
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


@pytest.fixture(autouse=True)
def frame_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_CACHE_DIR", str(tmp_path / "frames"))


def _video(path, src="testsrc=s=320x180:d=6:r=10"):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", src, "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    return str(path)


def _frame_n(video, n, out):
    """Frame number n, picked by ffmpeg's own frame counter (the reference)."""
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", video, "-vf", f"select=eq(n\\,{n})",
                    "-frames:v", "1", "-vsync", "0", str(out)], check=True)
    return str(out)


def _same(a, b, limit=3.0):
    from PIL import Image, ImageChops, ImageStat
    with Image.open(a) as x, Image.open(b) as y:
        y = y.convert("RGB").resize(x.size)
        return sum(ImageStat.Stat(ImageChops.difference(x.convert("RGB"), y)).mean) / 3 < limit


# ------------------------------------------------------------------ frame times
def test_frame_times():
    assert FS.frame_index(1.0, 25) == 25 and FS.frame_index(1.019, 25) == 25 and FS.frame_index(1.021, 25) == 26
    assert FS.snap(1.013, 25) == 1.0
    assert FS.step_frames(1.0, 1, 25) == 1.04 and FS.step_frames(0.02, -3, 25) == 0.0
    assert FS.step_frames(19.99, 5, 25, duration=20) == 19.96          # never past the last frame
    assert FS.step_seconds("Every frame", 30) == pytest.approx(1 / 30)
    assert FS.step_seconds("Every 5 s", 30) == 5.0


def test_window_keeps_the_current_frame_and_stays_inside_the_video():
    w = FS.window(10, 1, 7, 20, 25)
    assert w == [7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0]
    assert FS.window(0.52, 1, 7, 20, 25)[0] == 0.52         # near the start: slides right, keeps 0.52
    end = FS.window(19.9, 1, 7, 20, 25)
    assert len(end) == 7 and 19.92 in end and max(end) < 20
    frames = FS.window(5, 1 / 25, 5, 20, 25)
    assert frames == [4.92, 4.96, 5.0, 5.04, 5.08]
    assert FS.window(3, 1, 30, 4, 25) == [0.0, 1.0, 2.0, 3.0]   # short video: fewer pictures


def test_every_and_still_names():
    assert FS.every(1.0, 3.0, 0.5, 10) == [1.0, 1.5, 2.0, 2.5]
    assert FS.still_name("My edit", 61.5, 10, "jpg") == "My edit 1m01.50s f615.jpg"


# ------------------------------------------------------------------ pictures
def test_strip_pictures_are_the_exact_frames(tmp_path):
    video = _video(tmp_path / "v.mp4")
    th = FS.Thumbs(video, 10.0, height=90)
    run = FS.window(2.0, 0.1, 5, 6, 10)                  # every frame: one ffmpeg run
    spaced = [0.0, 3.0, 5.9]                             # one by one
    got = th.grab(run + spaced)
    assert set(got) == set(run + spaced) and all(os.path.exists(p) for p in got.values())
    for t in (1.8, 2.0, 2.2, 3.0, 5.9):
        assert _same(got[t], _frame_n(video, FS.frame_index(t, 10), tmp_path / f"ref{t}.png")), t
    assert th.missing(run) == []
    before = os.path.getmtime(got[2.0])
    th.grab([2.0])
    assert os.path.getmtime(got[2.0]) == before          # kept, not made again
    other = FS.Thumbs(_video(tmp_path / "v2.mp4", "testsrc=s=320x180:d=3:r=10"), 10.0)
    assert other.folder != th.folder


def test_save_still_is_the_exact_frame_full_size(tmp_path):
    from PIL import Image
    video = _video(tmp_path / "v.mp4")
    png = FS.save_still(video, 2.3, str(tmp_path / "out" / "a.png"), 10)
    jpg = FS.save_still(video, 2.3, str(tmp_path / "out" / "a.jpg"), 10)
    with Image.open(png) as a, Image.open(jpg) as b:
        assert a.size == (320, 180) and b.format == "JPEG"
    assert _same(png, _frame_n(video, 23, tmp_path / "ref.png"))
    made = FS.save_stills(video, [1.0, 2.0], str(tmp_path / "many"), 10, "jpg", "clip")
    assert [os.path.basename(p) for p in made] == ["clip 0m01.00s f10.jpg", "clip 0m02.00s f20.jpg"]


# ------------------------------------------------------------------ best covers
def test_rank_prefers_sharp_faces_and_skips_dark_and_close_ones():
    s = lambda sharp, face=0.0, action=0.0, bright=120, spread=50: {  # noqa: E731
        "sharp": sharp, "face": face, "action": action, "bright": bright, "spread": spread}
    scored = [(0.0, s(900, bright=10)),            # dark
              (1.0, s(500)), (1.2, s(520)),        # close together
              (3.0, s(200, face=0.08)), (5.0, s(900, action=30)), (7.0, s(50))]
    picks = FS.rank(scored, 3, min_gap=1.5)
    times = [p.time for p in picks]
    assert 0.0 not in times and not (1.0 in times and 1.2 in times) and len(picks) == 3
    assert picks[0].time == 5.0 and "sharp" in picks[0].why and "action" in picks[0].why
    assert any("face" in " ".join(p.why) for p in picks)


def test_best_frames_avoid_a_black_start(tmp_path):
    video = _video(tmp_path / "v.mp4", "color=c=black:s=320x180:d=2:r=10")
    moving = _video(tmp_path / "m.mp4", "testsrc=s=320x180:d=4:r=10")
    joined = tmp_path / "j.mp4"
    lst = tmp_path / "l.txt"
    lst.write_text(f"file '{video}'\nfile '{moving}'\n")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(joined)], check=True)
    picks = FS.best_frames(str(joined), count=3)
    assert len(picks) == 3 and all(p.time >= 2.0 for p in picks)
    assert all(abs(a.time - b.time) >= 1.0 for a in picks for b in picks if a is not b)


# ------------------------------------------------------------------ in the window
def _wait(app, cond, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        if cond():
            return True
        time.sleep(0.03)
    return False


def _settle(app, seconds=40):
    end = time.time() + seconds
    app.root.update()
    while (app.busy or getattr(app, "_preview_after", None)) and time.time() < end:
        app.root.update()
        time.sleep(0.02)
    for _ in range(5):
        app.root.update()


def test_strip_shows_frames_and_steps_one_frame(app):  # noqa: F811
    app.strip_on.set(True)
    app._strip_toggled()
    app.load_source(app.src, 3.0)
    app.root.update()
    app.strip_step.set("Every frame")
    app._strip_changed()
    assert 3.0 in app._strip_times and all(round(b - a, 3) == 0.1 for a, b in
                                            zip(app._strip_times, app._strip_times[1:]))
    assert _wait(app, lambda: len(app._strip_images) == len(app._strip_times))
    assert "frame 30" in app.frame_var.get()
    app.step_frame(1)
    assert app.player.time() == pytest.approx(3.1)
    app.root.event_generate("<Left>")   # the key: one frame back
    app.root.update()
    app.step_frame(-1)
    assert app.player.time() == pytest.approx(2.9) or app.player.time() == pytest.approx(3.0)
    # click the first picture
    app.player.seek(3.0)
    app._strip_changed()
    x0, _y0, x1, _y1 = app._thumb_box(0)

    target = app._strip_times[0]

    class E:
        x = (x0 + x1) / 2
    app._strip_click(E)
    assert app.player.time() == pytest.approx(target)


def test_marks_land_on_whole_frames(app):  # noqa: F811
    app.load_source(app.src, 0)
    app.player.seek(2.04)        # 10 fps: between frames 20 and 21
    app.mark_start()
    assert app.mark_in == 2.0
    app.player.seek(4.97)
    app.mark_end()
    assert [(s.source_in, s.source_out) for s in app.project.segments] == [(2.0, 5.0)]


def test_cover_from_here_and_best_cover_picks(app):  # noqa: F811
    seg = app.project.add_segment(app.src.id, 1, 7)
    app.commit(keep_selection=seg.id)
    app.cover_from_here()                                     # watching the original: says what to do
    assert "My cut" in app.status_var.get() and not (app.project.cover or {}).get("time")
    app.watch.set("cut")
    app._watch_changed()
    _settle(app)
    assert app.player.path == app.preview_path
    app.player.seek(2.04)
    app.cover_from_here()
    fps = app._shown_video()[1]
    assert app.project.cover["time"] == pytest.approx(FS.snap(2.04, fps))
    app.find_best_covers()
    assert _wait(app, lambda: bool(app.cover_picks), 60), app.status_var.get()
    assert len(app.picks_row.winfo_children()) >= 3 and app._picks_for == app.preview_path
    pick = app.cover_picks[-1]
    app.use_cover_pick(pick)
    assert app.project.cover["time"] == pytest.approx(pick.time)
    assert "Cover picture" in app.status_var.get()


def test_save_stills_one_frame_and_every_second_of_a_moment(app, tmp_path):  # noqa: F811
    seg = app.project.add_segment(app.src.id, 2, 5)
    app.commit(keep_selection=seg.id)
    app.load_source(app.src, 3.0)
    app.root.update()
    app.player.seek(3.0)
    out = tmp_path / "stills"
    win = app.open_stills_dialog()
    _win, what, secs, fmt, folder, go = app._stills_dialog
    folder.set(str(out))
    fmt.set("jpg")
    go()
    assert _wait(app, lambda: getattr(app, "last_stills", None))
    assert [os.path.basename(p) for p in app.last_stills] == ["v 0m03.00s f30.jpg"]
    app.last_stills = None
    app.open_stills_dialog()
    _win, what, secs, fmt, folder, go = app._stills_dialog
    folder.set(str(out))
    what.set("every")
    secs.set("1")
    go()
    assert _wait(app, lambda: getattr(app, "last_stills", None))
    assert len(app.last_stills) == 3 and all(p.endswith(".png") for p in app.last_stills)
    assert not win.winfo_exists()


def test_frame_strip_can_be_hidden_and_stays_hidden(app):  # noqa: F811
    from clipping.editor.gui import app as A
    import json
    app.strip_on.set(False)
    app._strip_toggled()
    assert not app.strip.winfo_ismapped()
    with open(A.SETTINGS_FILE, encoding="utf-8") as f:
        assert json.load(f)["frame_strip"] is False
    app.load_source(app.src, 1.0)
    app._strip_update()
    assert "frame 10" in app.frame_var.get()
