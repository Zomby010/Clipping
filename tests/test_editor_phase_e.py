"""Phase E: shapes, stickers, green screen and background removal, caption translation, template gallery."""

import os
import subprocess

import pytest

from clipping.editor import captions as C, cutout as CU, media, overlays as O, placement as PL, project as P
from clipping.editor import render, styles, templates, text_layers as T, translate as TR
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


def _ff(path, *args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args, str(path)], check=True)
    return str(path)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    folder = tmp_path_factory.mktemp("e")
    return _ff(folder / "src.mp4", "-f", "lavfi", "-i", "color=c=blue:s=640x360:d=4:r=30",
               "-f", "lavfi", "-i", "sine=f=440:d=4", "-shortest", "-pix_fmt", "yuv420p")


@pytest.fixture(scope="module")
def greenie(tmp_path_factory):
    """A red square on a green screen."""
    folder = tmp_path_factory.mktemp("g")
    return _ff(folder / "green.mp4", "-f", "lavfi", "-i", "color=c=0x00FF00:s=320x568:d=3:r=30", "-vf",
               "drawbox=x=110:y=234:w=100:h=100:color=red:t=fill", "-pix_fmt", "yuv420p")


def _project(path, ranges=((0, 4),)):
    pr = P.Project()
    src = pr.add_source(media.probe(path))
    for a, b in ranges:
        pr.add_segment(src.id, a, b).framing.mode = "crop"
    return pr


def _pixel(path, t, x=0.5, y=0.5):
    info = media.probe(path)
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf",
                          f"crop=4:4:{int(x * info.width) - 2}:{int(y * info.height) - 2},scale=1:1",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return tuple(out.stdout[:3])


# ------------------------------------------------------------------ shapes
def test_text_scale_is_unchanged_for_tall_videos():
    assert styles.text_scale(1080, 1920) == 1.0 and styles.text_scale(540, 960) == 0.5
    assert styles.text_scale(1920, 1080) == pytest.approx(1.0)


@pytest.mark.parametrize("shape,size", [("1:1", (540, 540)), ("4:5", (540, 674)), ("16:9", (960, 540))])
def test_each_shape_previews_and_exports(clip, tmp_path, shape, size):
    pr = _project(clip)
    pr.shape = shape
    pr.hook = {"text": "Hello", "seconds": 2}
    prev = render.make_preview(pr, str(tmp_path / "edit"))
    info = media.probe(prev)
    assert (info.width, info.height) == size
    rec = render.export(pr, str(tmp_path / "ready"))
    out = media.probe(rec["path"])
    assert (out.width, out.height) == render.SHAPES[shape] and rec["shape"] == shape
    assert os.path.exists(os.path.join(rec["folder"], "cover.jpg"))


def test_old_edits_stay_tall(clip):
    pr = P.Project.from_dict({"segments": [], "sources": []})
    assert pr.shape == "9:16" and render.export_quality(pr) is render.EXPORT and render.preview_quality(pr) is render.PREVIEW


# ------------------------------------------------------------------ stickers
def test_starter_stickers_exist():
    from clipping.editor.gui.extras_panels import sticker_library
    lib = sticker_library()
    assert {"labels", "bubbles", "badges"} <= set(lib) and sum(len(v) for v in lib.values()) >= 15


def test_sticker_renders_follows_and_can_be_placed(clip, tmp_path):
    from PIL import Image
    pic = tmp_path / "s.png"
    Image.new("RGBA", (100, 50), (255, 0, 0, 255)).save(pic)
    pr = _project(clip, ((0, 2), (2, 4)))
    item = O.add_sticker(pr, str(pic), 2.5, x=0.5, y=0.5, size=0.4, length=1.0)
    out = render.make_preview(pr, str(tmp_path / "edit"))
    assert _pixel(out, 3.0)[0] > 200 and _pixel(out, 1.0)[2] > 200          # red sticker over the blue
    pr.move_segment(1, 0)
    O.refresh(pr)
    assert item["start"] == pytest.approx(0.5)
    it = next(i for i in PL.items_at(pr, 0.8, 540, 960) if i.kind == "sticker")
    PL.move(pr, it, 0, 200, 540, 960)
    PL.resize(pr, it, 324, 540, 960)
    assert item["y"] > 0.6 and item["size"] == pytest.approx(0.6)


# ------------------------------------------------------------------ green screen and background removal
def test_green_screen_shows_the_video_behind(clip, greenie, tmp_path):
    pr = _project(clip)
    o = O.add_reaction(pr, greenie, 1.0, "cutaway", 2.0)
    plain = render.make_preview(pr, str(tmp_path / "a"))
    assert _pixel(plain, 1.5, 0.2, 0.2)[1] > 200                             # the green fills the screen
    o["key"] = {"colour": "00ff00", "similarity": 0.3}
    keyed = render.make_preview(pr, str(tmp_path / "b"))
    assert _pixel(keyed, 1.5, 0.2, 0.2)[2] > 200                             # the blue video shows through
    assert _pixel(keyed, 1.5)[0] > 200                                       # the red square stays


def test_green_screen_in_a_corner(clip, greenie, tmp_path):
    pr = _project(clip)
    o = O.add_reaction(pr, greenie, 1.0, "corner", 2.0)
    o["key"] = {"colour": "#00ff00", "similarity": 0.3}
    assert CU.chromakey_filter(o) == "chromakey=0x00FF00:0.300:0.080"
    out = render.make_preview(pr, str(tmp_path / "c"))
    assert media.probe(out).duration == pytest.approx(4.0, abs=0.1)


@pytest.mark.skipif(not CU.model_ready(), reason="the background model is not downloaded")
def test_background_removal_mask_and_render(clip, tmp_path):
    person = _ff(tmp_path / "p.mp4", "-f", "lavfi", "-i", "color=c=gray:s=320x568:d=1:r=30", "-pix_fmt", "yuv420p")
    pr = _project(clip)
    pr.folder = str(tmp_path / "edit")
    o = O.add_reaction(pr, person, 1.0, "cutaway", 1.0)
    o["cutout"] = True
    assert CU.ready_mask(pr, o) is None
    out = render.make_preview(pr, str(tmp_path / "edit"))
    assert CU.ready_mask(pr, o) and media.probe(out).duration == pytest.approx(4.0, abs=0.1)


# ------------------------------------------------------------------ translation
def _fake_claude(lang_text):
    def ask(settings, prompt, schema=None, label=""):
        lines = [ln.split("\t") for ln in prompt.split("\n\n", 1)[1].splitlines()]
        return [{"id": i, "text": f"{lang_text} {t}"} for i, t in lines]
    return ask


def test_translate_keeps_the_original_and_shows_both(clip):
    pr = _project(clip)
    pr.captions = [C.make_caption([{"word": "hello", "src_start": 0.5, "src_end": 1.0},
                                   {"word": "friend", "src_start": 1.0, "src_end": 1.5}], pr.segments[0].id)]
    C.refresh(pr)
    assert TR.translate_captions(pr, "Swahili", asker=_fake_claude("SW")) == 1
    cap = pr.captions[0]
    assert cap["text"] == "hello friend" and TR.current(cap) == "SW hello friend"
    ass = T.build_ass(pr, 540, 960)
    assert "SW" not in ass                                         # default: original only, as before
    pr.caption_style = {"show": "both"}
    assert "\\N{\\fscx72" in T.build_ass(pr, 540, 960)
    pr.caption_style = {"show": "translation"}
    assert "SW" in T.build_ass(pr, 540, 960).upper()
    C.set_text(cap, "hello there")
    assert TR.current(cap) == "" and TR.stale(pr) == 1             # out of date after the words changed
    assert TR.srt_lines(pr) == []


def test_export_writes_the_translated_srt(clip, tmp_path):
    pr = _project(clip)
    pr.captions = [C.make_caption([{"word": "hi", "src_start": 0.5, "src_end": 1.0}], pr.segments[0].id)]
    C.refresh(pr)
    TR.translate_captions(pr, "French", asker=_fake_claude("FR"))
    rec = render.export(pr, str(tmp_path / "ready"))
    assert "captions.French.srt" in rec["files"] and "captions.srt" in rec["files"]


# ------------------------------------------------------------------ template gallery
def test_gallery_save_list_apply_delete(clip, tmp_path):
    pr = _project(clip, ((0, 2), (2, 4)))
    pr.shape = "1:1"
    pr.segments[0].look = {"saturation": 1.4}
    pr.segments[1].join, pr.segments[1].join_seconds = "dissolve", 0.5
    pr.voices = {"effect": "radio"}
    pic = render.clean_frame(pr, 1.0, str(tmp_path / "pic.png"))
    path = templates.save_named(pr, str(tmp_path), "Bold look", pic)
    items = templates.gallery(str(tmp_path))
    assert [i["name"] for i in items] == ["Bold look"] and items[0]["picture"]
    other = _project(clip, ((0, 1), (1, 3)))
    templates.apply_full(other, items[0]["data"])
    assert other.shape == "1:1" and other.segments[0].look == {"saturation": 1.4}
    assert other.segments[1].join == "dissolve" and other.voices["effect"] == "radio"
    templates.delete_named(path)
    assert templates.gallery(str(tmp_path)) == []


# ------------------------------------------------------------------ in the window
def test_phase_e_panels_in_the_window(app, tmp_path):  # noqa: F811
    app.project.add_segment(app.src.id, 0, 6)
    app.commit(keep_selection=app.project.segments[0].id)
    app.root.update()
    app.shape_var.set("16:9 wide (YouTube)")
    app._shape_changed()
    assert app.project.shape == "16:9"
    app.undo()
    assert app.project.shape == "9:16"
    app.project.captions = [C.make_caption([{"word": "yo", "src_start": 1, "src_end": 2}], app.project.segments[0].id)]
    app.commit()
    app.tr_lang.set("Swahili")
    app.translate_captions(asker=_fake_claude("SW"))
    assert TR.current(app.project.captions[0]) == "SW yo" and app.project.caption_style["show"] == "both"
    assert "1 caption(s) translated" in app.tr_info.get()
    app._cut_time = lambda: 2.0
    app._pick_sticker(next(iter(app.stk_lib.values()))[0])
    app.add_sticker_here()
    assert app.stk_list.size() == 1
    app.stk_list.selection_set(0)
    app.delete_sticker()
    assert O.anchored(app.project, "sticker") == []
    app.edits_root = str(tmp_path / "edits")
    app.save_named_template("Mine")
    assert [i["name"] for i in templates.gallery(app.edits_root)] == ["Mine"]
