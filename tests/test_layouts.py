"""Upgrade phase 5: split screen, picture in picture, title bar and border."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from clipping.editor import layouts as L
from clipping.editor import media, render
from clipping.editor import project as P
from clipping.editor import text_layers
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")

# A red "gameplay" picture with a blue "webcam" in the usual lower-right spot.
WEBCAM_SRC = "color=c=red:s=320x180:d=3:r=10,drawbox=x=218:y=112:w=96:h=61:color=blue:t=fill"


# ------------------------------------------------------------------ maths
def test_clean_box_keeps_boxes_inside_the_picture():
    assert L.clean_box([0.9, 0.9, 0.5, 0.5]) == [0.5, 0.5, 0.5, 0.5]
    assert L.clean_box([-1, 0, 0.01, 2]) == [0.0, 0.0, 0.05, 1.0]
    assert L.clean_box("nonsense") == L.DEFAULT_MAIN
    assert L.clean_box(None, L.DEFAULT_FACE) == L.DEFAULT_FACE


def test_box_px_is_even_and_inside():
    w, h, x, y = L.box_px([0.68, 0.62, 0.3, 0.34], 1920, 1080)
    assert all(v % 2 == 0 for v in (w, h, x, y))
    assert x + w <= 1920 and y + h <= 1080
    assert L.box_px([0, 0, 1, 1], 1281, 721) == (1280, 720, 0, 0)


def test_split_heights_and_pip_size():
    main, face = L.split_heights(1920, 0.62)
    assert main + face == 1920 and main % 2 == 0 and main > face
    assert L.split_heights(1920, 0.99)[0] == L._even(1920 * 0.8)          # kept sensible
    fr = P.Framing(mode="pip", face_box=[0.7, 0.6, 0.3, 0.4], pip_size=0.34)
    pw, ph = L.pip_size(fr, 1080, 1920, 1920, 1080)
    assert pw == L._even(1080 * 0.34) and ph <= 1920 * 0.45


def test_pip_corner_stays_clear_of_the_platform_buttons():
    x, y = L.pip_xy("bottom-right", 1080, 1920, 300, 200)
    assert x + 300 < 1080 and y + 200 <= 1920 - int(1920 * 0.22)
    x, y = L.pip_xy("top-left", 1080, 1920, 300, 200)
    assert x > 0 and y >= int(1920 * 0.16)
    x, y = L.pip_xy("bottom-left", 1920, 1080, 300, 200)        # wide: plain margins
    assert y + 200 > 1080 * 0.9


def test_creator_key_reads_the_downloader_note(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"")
    src = P.Source(path=str(video), name="clip")
    assert L.creator_key(src) == "clip"
    (tmp_path / "clip.clipping.json").write_text(json.dumps({"uploader": "Some Streamer"}))
    assert L.creator_key(src) == "Some Streamer"


# ------------------------------------------------------------------ title bar
def _pr(channel="Kids", **frame):
    pr = P.Project()
    pr.channel = channel
    pr.frame = frame
    return pr


def test_frame_look_uses_channel_colours_and_own_choices():
    look = L.frame_look(_pr("Sports"))
    assert look["bar"] == "0B3D1F" and look["title"] == "off" and not look["show_border"]
    look = L.frame_look(_pr("GTA 6", bar="#123abc", title="weird", border=True, place="bottom"))
    assert look["bar"] == "123ABC" and look["title"] == "off" and look["show_border"] and look["place"] == "bottom"
    assert L.frame_look(_pr("Nobody"))["bar"] == L.FRAME_STYLES["Other"]["bar"]


def test_title_text_for_each_mode():
    pr = _pr(title="part", part=4)
    assert L.title_text(pr) == "Part 4"
    pr.frame = {"title": "text", "text": "  Big save  "}
    assert L.title_text(pr) == "Big save"
    pr.frame = {"title": "hook"}
    pr.hook = {"text": "Wait for it 😱"}
    assert L.title_text(pr) == "Wait for it" and L.hides_hook(pr)
    pr.frame = {"title": "off"}
    assert L.title_text(pr) == "" and not L.hides_hook(pr) and L.bar_box(pr, 1080, 1920) is None


def test_bar_box_and_frame_filters():
    pr = _pr(title="part", part=2, border=True)
    x, y, w, h = L.bar_box(pr, 1080, 1920)
    assert (x, w) == (0, 1080) and y == int(1920 * 0.06) and h == L.bar_height(1080, 1920)
    pr.frame["place"] = "bottom"
    assert L.bar_box(pr, 1920, 1080)[1] == 1080 - L.bar_height(1920, 1080)
    steps = L.frame_filters(pr, 1080, 1920)
    assert len(steps) == 3 and all(s.startswith("drawbox=") for s in steps)
    assert "0xFF922B" in steps[0] and "t=fill" in steps[0] and "0xFCC419" in steps[2]
    assert L.frame_filters(_pr(), 1080, 1920) == []


def test_title_bar_goes_into_the_captions_file_and_hides_the_hook():
    pr = _pr(title="hook")
    pr.hook = {"text": "Wait for it"}
    ass = text_layers.build_ass(pr, 1080, 1920)
    assert "TitleBar" in ass and "WAIT FOR IT" in ass
    assert ass.count("Wait for it") == 0          # not shown again as the plain hook


def test_fingerprint_changes_with_the_title_bar():
    pr = _pr(title="part", part=1)
    a = render.edit_fingerprint(pr, render.PREVIEW, voices=[])
    pr.frame = {"title": "part", "part": 2}
    assert render.edit_fingerprint(pr, render.PREVIEW, voices=[]) != a


def test_project_keeps_layouts_when_saved():
    pr = _pr(title="part", part=3)
    src = pr.add_source(P.Source(path="v.mp4", duration=10.0))
    seg = pr.add_segment(src.id, 0, 3)
    seg.framing = P.Framing(mode="split", main_box=[0, 0, 0.6, 1], face_box=[0.7, 0.6, 0.3, 0.4],
                            split_share=0.55, face_on_top=True)
    back = P.Project.from_dict(json.loads(json.dumps(pr.to_dict())))
    fr = back.segments[0].framing
    assert (fr.mode, fr.main_box, fr.face_box, fr.split_share, fr.face_on_top) == \
        ("split", [0, 0, 0.6, 1], [0.7, 0.6, 0.3, 0.4], 0.55, True)
    assert back.frame == {"title": "part", "part": 3}
    old = P.Project.from_dict({"segments": [{"source_id": "x", "source_in": 0, "source_out": 1,
                                             "framing": {"mode": "crop"}}]})
    assert old.segments[0].framing.face_box is None and old.frame in ({}, None)


# ------------------------------------------------------------------ real renders
def _video(path, src=WEBCAM_SRC):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", src, "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    return str(path)


def _rgb(video, t=1.0):
    from PIL import Image
    png = video + ".png"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(t), "-i", video, "-frames:v", "1", png],
                   check=True)
    with Image.open(png) as im:
        return im.convert("RGB").copy()


def _is(px, colour):
    r, g, b = px
    return {"red": r > 150 and g < 90 and b < 90, "blue": b > 150 and r < 90 and g < 90}[colour]


def _render(tmp_path, framing, **frame):
    pr = P.Project()
    pr.channel = "Kids"
    pr.frame = frame
    src = pr.add_source(media.probe(_video(tmp_path / "src.mp4")))
    seg = pr.add_segment(src.id, 0, 2)
    seg.framing = framing
    pr.folder = str(tmp_path / "edit")
    out = str(tmp_path / "out.mp4")
    render.run(render.build_command(pr, out, render.PREVIEW, voices=[]), pr.total_length)
    return out


@needs_ffmpeg
def test_split_screen_puts_the_gameplay_on_top_and_the_face_below(tmp_path):
    out = _render(tmp_path, P.Framing(mode="split", main_box=[0, 0, 0.6, 0.6], face_box=[0.68, 0.62, 0.3, 0.34]))
    info = media.probe(out)
    assert (info.width, info.height) == (render.PREVIEW.width, render.PREVIEW.height)
    im = _rgb(out)
    W, H = im.size
    assert _is(im.getpixel((W // 2, int(H * 0.3))), "red")
    assert _is(im.getpixel((W // 2, int(H * 0.85))), "blue")


@needs_ffmpeg
def test_split_screen_can_put_the_face_on_top(tmp_path):
    out = _render(tmp_path, P.Framing(mode="split", main_box=[0, 0, 0.6, 0.6], face_box=[0.68, 0.62, 0.3, 0.34],
                                      face_on_top=True))
    im = _rgb(out)
    W, H = im.size
    assert _is(im.getpixel((W // 2, int(H * 0.15))), "blue")
    assert _is(im.getpixel((W // 2, int(H * 0.7))), "red")


@needs_ffmpeg
def test_picture_in_picture_puts_the_face_in_the_corner(tmp_path):
    fr = P.Framing(mode="pip", main_box=[0, 0, 0.6, 0.6], face_box=[0.68, 0.62, 0.3, 0.34],
                   pip_corner="top-left", pip_size=0.4)
    out = _render(tmp_path, fr)
    im = _rgb(out)
    W, H = im.size
    pw, ph = L.pip_size(fr, W, H, 320, 180)
    x, y = L.pip_xy("top-left", W, H, pw, ph)
    assert _is(im.getpixel((x + pw // 2, y + ph // 2)), "blue")
    assert _is(im.getpixel((W // 2, H // 2)), "red")
    assert _is(im.getpixel((W - 10, H - 10)), "red")


@needs_ffmpeg
def test_title_bar_and_border_are_drawn(tmp_path):
    out = _render(tmp_path, P.Framing(mode="crop"), title="part", part=2, border=True)
    im = _rgb(out)
    W, H = im.size
    _x, y, _w, h = L.bar_box(_pr(title="part", part=2), W, H)
    r, g, b = im.getpixel((W // 20, y + h // 4))                 # the bar's colour, left of the words
    assert r > 200 and 110 < g < 180 and b < 90                    # Kids orange
    r, g, b = im.getpixel((1, H // 2))                           # the border
    assert r > 200 and g > 160 and b < 90                          # Kids yellow


# ------------------------------------------------------------------ in the window
def test_switching_to_split_fills_the_boxes_and_shows_the_options(app, tmp_path):  # noqa: F811
    seg = app.project.add_segment(app.src.id, 1, 4)
    app.commit(keep_selection=seg.id)
    app.root.update()
    app.fr_mode.set("split")
    app._framing_changed()
    app.root.update()
    assert seg.framing.mode == "split" and seg.framing.face_box
    assert app.layout_box.winfo_ismapped() and app.split_opts.winfo_ismapped()
    app.fr_mode.set("pip")
    app._framing_changed()
    app.root.update()
    assert app.pip_opts.winfo_ismapped() and not app.split_opts.winfo_ismapped()
    app.lay_corner.set("Top left")
    app._layout_changed()
    assert app.project.segments[0].framing.pip_corner == "top-left"
    app.fr_mode.set("crop")
    app._framing_changed()
    app.root.update()
    assert not app.layout_box.winfo_ismapped()


def test_box_editor_saves_the_boxes_for_the_creator(app):  # noqa: F811
    from clipping.editor.gui import app as A
    seg = app.project.add_segment(app.src.id, 1, 4)
    app.commit(keep_selection=seg.id)
    app.fr_mode.set("split")
    app._framing_changed()
    win = app.open_box_editor()
    app.root.update()
    ed = app._box_editor
    W, H = ed["size"]
    fx, fy, fw, fh = ed["boxes"]["face"]

    class Ev:
        def __init__(self, x, y):
            self.x, self.y = x, y
    start = Ev((fx + fw / 2) * W, (fy + fh / 2) * H)
    ed["press"](start)
    ed["motion"](Ev(start.x - W * 0.2, start.y - H * 0.2))          # drag the face box up and left
    moved = ed["boxes"]["face"]
    assert moved[0] < fx and moved[1] < fy
    ed["remember"].set(True)
    ed["save"]()
    app.root.update()
    assert not win.winfo_exists()
    assert app.project.segments[0].framing.face_box == moved
    with open(A.SETTINGS_FILE, encoding="utf-8") as f:
        saved = json.load(f)["layout_boxes"]
    key = L.creator_key(app.src)
    assert saved[key]["face"] == moved
    # the next moment from the same creator gets the saved boxes straight away
    seg2 = app.project.add_segment(app.src.id, 5, 8)
    app.commit(keep_selection=seg2.id)
    app.fr_mode.set("pip")
    app._framing_changed()
    assert app.project.segments[1].framing.face_box == moved and "saved" in app.status_var.get()


def test_title_bar_section_sets_the_edit(app):  # noqa: F811
    app.title_mode.set("Part number")
    app.title_part.set("7")
    app.title_border.set(True)
    app._bar_changed()
    assert app.project.frame["title"] == "part" and app.project.frame["part"] == 7 and app.project.frame["border"]
    assert "PART 7" in app.title_info.get()
    app.undo()
    assert L.frame_look(app.project)["title"] == "off"
    assert app.title_mode.get() == "No title bar"


def test_a_title_bar_alone_still_gets_its_words(tmp_path):
    pr = _pr(title="part", part=5)
    layers = render.text_layers_for(pr, render.PREVIEW, str(tmp_path), fonts={})
    assert layers is not None and layers.ass_path
    with open(layers.ass_path, encoding="utf-8") as f:
        assert "PART 5" in f.read()
    assert render.text_layers_for(_pr(), render.PREVIEW, str(tmp_path), fonts={}) is None
