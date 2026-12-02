"""Upgrade phase 5b: a brand kit per channel, used by the Clip Editor and the Studio."""

from __future__ import annotations

import json
import os
import subprocess

import pytest

from clipping import brand_kits as B
from clipping.editor import layouts as L
from clipping.editor import media, render, styles
from clipping.editor import project as P
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


@pytest.fixture(autouse=True)
def kits_file(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_BRAND_KITS", str(tmp_path / "kits" / "brand_kits.json"))


def _video(path, src="testsrc=s=320x180:r=10", seconds=3):
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", src, "-t", str(seconds)]
    subprocess.run(cmd + ["-pix_fmt", "yuv420p", str(path)], check=True)
    return str(path)


def _logo(path):
    from PIL import Image
    Image.new("RGBA", (64, 64), (255, 0, 0, 255)).save(path)
    return str(path)


# ------------------------------------------------------------------ the kit itself
def test_starting_kit_is_the_look_the_apps_already_had():
    kit = B.get("Kids")
    assert kit["caption_font"] == styles.CHANNEL_STYLES["Kids"].font
    assert kit["bar"] == L.FRAME_STYLES["Kids"]["bar"] and kit["layout"] == "fit_blur"
    assert not B.has_kit("Kids") and kit["intro"] == "" and kit["studio_style"] == "STORYTELLER"
    assert B.get("Nobody")["bar"] == L.FRAME_STYLES["Other"]["bar"]


def test_clean_throws_out_odd_values():
    kit = B.clean({"bar": "#12ab34", "border": "red", "caption_font": "Comic Sans", "layout": "sideways",
                   "logo_size": 9, "title": "text", "pip_corner": "middle"}, "Sports")
    start = B.starting_kit("Sports")
    assert kit["bar"] == "12AB34" and kit["border"] == start["border"]
    assert kit["caption_font"] == start["caption_font"] and kit["layout"] == start["layout"]
    assert kit["logo_size"] == 0.4 and kit["title"] == "off" and kit["pip_corner"] == "bottom-right"


def test_save_copies_files_into_the_kits_folder_and_forget_goes_back(tmp_path):
    logo = _logo(tmp_path / "my logo.png")
    intro = _video(tmp_path / "hello.mp4", seconds=1)
    kit = B.save("GTA 6", {**B.get("GTA 6"), "logo": logo, "intro": intro, "voice": "en-US-GuyNeural"})
    assert B.has_kit("GTA 6")
    folder = B.files_dir("GTA 6")
    assert kit["logo"] == os.path.join(folder, "logo.png") and os.path.exists(kit["logo"])
    assert kit["intro"] == os.path.join(folder, "intro.mp4")
    os.unlink(logo)                                    # the original can go: the kit keeps its copy
    assert os.path.exists(B.get("GTA 6")["logo"]) and B.get("GTA 6")["voice"] == "en-US-GuyNeural"
    with open(B.kits_file(), encoding="utf-8") as f:
        assert json.load(f)["GTA 6"]["voice"] == "en-US-GuyNeural"
    B.forget("GTA 6")
    assert not B.has_kit("GTA 6") and B.get("GTA 6")["logo"] == ""


def test_studio_values_from_a_kit(tmp_path):
    kit = B.clean({"voice": "en-KE-AsiliaNeural", "studio_style": "HORMOZI"}, "Sports")
    assert B.studio_values(kit) == {"voiceover_voice": "en-KE-AsiliaNeural", "font_style": "HORMOZI",
                                   "voiceover_lang": "en"}      # upgrade phase 8: the language too
    kit["logo"] = _logo(tmp_path / "l.png")
    kit.update(logo_corner="top-middle", logo_opacity=0.5, logo_size=0.2)
    v = B.studio_values(kit)
    assert v["watermark"] is True and v["image"] == kit["logo"] and v["position"] == "top-center"
    assert v["opacity"] == "50" and v["watermark_scale"] == "20"


# ------------------------------------------------------------------ on an edit
def _edit(tmp_path, channel="GTA 6"):
    pr = P.Project(channel=channel)
    src = pr.add_source(media.probe(_video(tmp_path / "game.mp4", seconds=6)))
    pr.add_segment(src.id, 0, 2)
    pr.add_segment(src.id, 3, 5)
    return pr, src


def test_apply_sets_captions_frame_logo_voice_and_layout(tmp_path):
    pr, _src = _edit(tmp_path)
    kit = B.clean({"caption_font": "Anton", "caption_colour": "00FF00", "bar": "112233", "border": "445566",
                   "title_font": "Fredoka", "title": "part", "show_border": True, "logo": _logo(tmp_path / "l.png"),
                   "logo_corner": "top-left", "voice": "en-NG-AbeoNeural", "voice_effect": "deep",
                   "layout": "split", "face_on_top": True}, "GTA 6")
    assert B.apply_to_project(pr, kit, boxes_for=lambda s: {"main": None, "face": [0.1, 0.1, 0.3, 0.3]}) == []
    st = styles.caption_style(pr.channel, pr.caption_style)
    assert (st.font, st.colour, st.highlight) == ("Anton", "00FF00", styles.CHANNEL_STYLES["GTA 6"].highlight)
    look = L.frame_look(pr)
    assert (look["bar"], look["border"], look["font"], look["title"], look["show_border"]) == \
        ("112233", "445566", "Fredoka", "part", True)
    assert pr.logo["path"] == kit["logo"] and pr.logo["corner"] == "top-left"
    assert pr.voices["default"] == "en-NG-AbeoNeural" and pr.voices["effect"] == "deep"
    assert all(s.framing.mode == "split" and s.framing.face_on_top for s in pr.segments)
    assert pr.segments[0].framing.face_box == [0.1, 0.1, 0.3, 0.3]
    new = pr.add_segment(pr.sources[0].id, 5, 6)        # later moments start in the kit's layout
    assert new.framing.mode == "split" and new.framing.face_on_top


def test_apply_keeps_the_edits_own_words_and_kids_rainbow(tmp_path):
    pr, _src = _edit(tmp_path, "Kids")
    pr.hook = {"text": "Wait for it"}
    pr.frame = {"title": "text", "text": "My words"}
    B.apply_to_project(pr, B.get("Kids"))
    assert pr.hook == {"text": "Wait for it"} and L.title_text(pr) == "My words"
    assert styles.caption_style("Kids", pr.caption_style).highlight_cycle   # not replaced by one colour


def test_intro_and_outro_go_first_and_last_and_stay_there(tmp_path):
    pr, src = _edit(tmp_path)
    intro = _video(tmp_path / "in.mp4", "color=c=red:s=320x180:r=10", seconds=9)
    outro = _video(tmp_path / "out.mp4", "color=c=blue:s=320x180:r=10", seconds=1)
    B.apply_to_project(pr, B.clean({"intro": intro, "outro": outro}, "GTA 6"))
    parts = [B.brand_part(pr, s) for s in pr.segments]
    assert parts == ["intro", "", "", "outro"]
    assert pr.segments[0].length == pytest.approx(B.STING_MAX)      # a long sting is cut to 6 s
    assert pr.segments[0].original_level == 1.0 and pr.segments[0].framing.mode == "fit_blur"
    assert len(pr.footage()) == 3 and {s.kind for s in pr.sources} == {"", "brand-intro", "brand-outro"}
    pr.add_segment(src.id, 5, 6)                                    # added after the outro...
    assert B.pin_stings(pr) and B.brand_part(pr, pr.segments[-1]) == "outro"   # ...the outro moves back last
    B.apply_to_project(pr, B.clean({"intro": intro, "outro": outro}, "GTA 6"))  # again: not doubled
    assert [B.brand_part(pr, s) for s in pr.segments].count("intro") == 1
    B.apply_to_project(pr, B.clean({}, "GTA 6"))                    # a kit with no stings takes them out
    assert not any(B.brand_part(pr, s) for s in pr.segments) and len(pr.sources) == 1


def test_stings_wait_for_the_first_moment_and_a_deleted_one_stays_deleted(tmp_path):
    intro = _video(tmp_path / "in.mp4", seconds=1)
    pr = P.Project(channel="Sports")
    B.apply_to_project(pr, B.clean({"intro": intro}, "Sports"))
    assert pr.segments == [] and pr.defaults["stings_pending"] == {"intro": intro}
    src = pr.add_source(media.probe(_video(tmp_path / "match.mp4", seconds=4)))
    pr.add_segment(src.id, 0, 2)
    assert B.pin_stings(pr)
    assert [B.brand_part(pr, s) for s in pr.segments] == ["intro", ""] and "stings_pending" not in pr.defaults
    pr.segments.pop(0)
    assert not B.pin_stings(pr) and len(pr.segments) == 1


def test_from_project_takes_the_edits_look(tmp_path):
    pr, _src = _edit(tmp_path)
    pr.caption_style = {"font": "Fredoka", "position": "top"}
    pr.frame = {"bar": "ABCDEF", "title": "hook", "border": True}
    pr.voices = {"default": "en-US-AriaNeural"}
    for s in pr.segments:
        s.framing.mode = "pip"
        s.framing.pip_corner = "top-left"
    kit = B.from_project(pr)
    assert (kit["caption_font"], kit["caption_position"], kit["bar"], kit["title"], kit["show_border"]) == \
        ("Fredoka", "top", "ABCDEF", "hook", True)
    assert (kit["voice"], kit["layout"], kit["pip_corner"]) == ("en-US-AriaNeural", "pip", "top-left")


def test_old_edits_render_exactly_as_before(tmp_path):
    """Nothing about an edit without a kit changes: same project file, same ffmpeg command."""
    pr, _src = _edit(tmp_path)
    pr.folder = str(tmp_path / "edit")
    before = render.build_command(pr, str(tmp_path / "a.mp4"), render.PREVIEW, voices=[])
    again = P.Project.from_dict(json.loads(json.dumps(pr.to_dict())))
    again.folder = pr.folder
    assert render.build_command(again, str(tmp_path / "a.mp4"), render.PREVIEW, voices=[]) == before
    assert not B.pin_stings(again)


def test_an_edit_with_stings_renders(tmp_path):
    pr, _src = _edit(tmp_path)
    intro = _video(tmp_path / "in.mp4", "color=c=red:s=320x180:r=10", seconds=1)
    B.apply_to_project(pr, B.clean({"intro": intro, "layout": "split"}, "GTA 6"))
    pr.folder = str(tmp_path / "edit")
    out = str(tmp_path / "o.mp4")
    render.run(render.build_command(pr, out, render.PREVIEW, voices=[]), pr.total_length)
    assert media.probe(out).duration == pytest.approx(pr.total_length, abs=0.2)


# ------------------------------------------------------------------ in the Clip Editor
def test_brand_kit_window_saves_and_uses_the_kit(app, tmp_path):  # noqa: F811
    seg = app.project.add_segment(app.src.id, 1, 4)
    app.commit(keep_selection=seg.id)
    assert app.brand_btn.cget("text") == "Brand kit…"
    app.open_brand_kit()
    w = app._brand_window
    w["vars"]["caption_font"].set("Anton")
    w["vars"]["bar"].set("123456")
    w["vars"]["layout"].set("Picture in picture: face in a corner")
    w["vars"]["intro"].set(_video(tmp_path / "in.mp4", seconds=1))
    w["save"](True)
    app.root.update()
    assert not w["win"].winfo_exists() and B.has_kit(app.project.channel)
    assert app.brand_btn.cget("text") == "Brand kit ✓"
    assert B.brand_part(app.project, app.project.segments[0]) == "intro"
    assert app.project.segments[1].framing.mode == "pip" and L.frame_look(app.project)["bar"] == "123456"
    assert "brand kit" in app.status_var.get()
    app.undo()                                         # one Undo step takes it all back
    assert len(app.project.segments) == 1 and app.project.segments[0].framing.mode != "pip"


def test_new_edit_of_a_channel_with_a_kit_starts_in_its_look(app, tmp_path, monkeypatch):  # noqa: F811
    from clipping.editor.gui import app as A
    B.save(app.project.channel, {**B.get(app.project.channel), "bar": "0F0F0F", "layout": "fit_blur",
                                 "outro": _video(tmp_path / "out.mp4", seconds=1)})
    monkeypatch.setattr(A.simpledialog, "askstring", lambda *a, **k: "Kit test")
    app.new_project()
    assert L.frame_look(app.project)["bar"] == "0F0F0F"
    src = app.project.add_source(media.probe(_video(tmp_path / "g.mp4", seconds=4)))
    app.project.add_segment(src.id, 0, 2)
    app.commit()
    assert [B.brand_part(app.project, s) for s in app.project.segments] == ["", "outro"]
    assert app.project.segments[0].framing.mode == "fit_blur"


def test_take_from_this_edit_fills_the_window(app):  # noqa: F811
    app.project.voices = {"default": "en-US-AriaNeural"}
    app.open_brand_kit()
    w = app._brand_window
    w["from_edit"]()
    assert w["vars"]["voice"].get() == "en-US-AriaNeural"
    w["win"].destroy()


# ------------------------------------------------------------------ in the Studio
def test_studio_brand_kit_picker_fills_voice_style_and_logo(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    from clipping.gui import settings as S
    monkeypatch.setattr(S, "SETTINGS_FILE", str(tmp_path / "studio_settings.json"))
    B.save("Sports", {**B.get("Sports"), "voice": "en-ZA-LukeNeural", "studio_style": "CINEMATIC",
                      "logo": _logo(tmp_path / "l.png")})
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    try:
        from clipping.gui import app as studio
        a = studio.StudioApp(root)
        root.update()
        a.kit_var.set("Sports")
        a.use_brand_kit()
        assert a.vars["voiceover_voice"].get() == "en-ZA-LukeNeural"
        assert a.vars["font_style"].get() == "CINEMATIC"
        assert a.vars["watermark"].get() is True and a.vars["image"].get().endswith("logo.png")
    finally:
        root.destroy()
