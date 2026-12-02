"""Phase D: visual effects, keyframes, speed ramps, reverse, flip, turn, steadying."""

import os
import subprocess

import pytest

from clipping.editor import captions as C, media, motion as M, overlays as O, project as P, render, text_layers as T
from clipping.editor import timeline
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


def _ff(path, *args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args, str(path)], check=True)
    return str(path)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    folder = tmp_path_factory.mktemp("d")
    return _ff(folder / "src.mp4", "-f", "lavfi", "-i",
               "color=c=red:s=320x568:d=2:r=30[a];color=c=green:s=320x568:d=2:r=30[b];"
               "color=c=blue:s=320x568:d=2:r=30[c];[a][b][c]concat=n=3:v=1:a=0",
               "-f", "lavfi", "-i", "sine=f=440:d=6", "-shortest", "-pix_fmt", "yuv420p")


@pytest.fixture(scope="module")
def wide(tmp_path_factory):
    """A wide picture: left half white, right half black (to see zoom, position, flips and turns)."""
    folder = tmp_path_factory.mktemp("w")
    return _ff(folder / "wide.mp4", "-f", "lavfi", "-i",
               "color=c=white:s=320x180:d=3:r=30[l];color=c=black:s=320x180:d=3:r=30[r];[l][r]hstack",
               "-pix_fmt", "yuv420p")


def _project(path, ranges=((0, 2), (2, 4), (4, 6))):
    pr = P.Project()
    src = pr.add_source(media.probe(path))
    for a, b in ranges:
        pr.add_segment(src.id, a, b).framing.mode = "crop"
    return pr


def _pixel(path, t, x=0.5, y=0.5):
    w, h = media.probe(path).width, media.probe(path).height
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                          "-vf", f"crop=4:4:{int(x * w) - 2}:{int(y * h) - 2},scale=1:1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True)
    return tuple(out.stdout[:3])


def _single(pr, path):
    with __import__("tempfile").TemporaryDirectory() as work:
        render.run(render.build_command(pr, path, render.PREVIEW, render.text_layers_for(pr, render.PREVIEW, work),
                                        render.visual_layers_for(pr, render.PREVIEW, work), []), pr.total_length)
    return path


# ------------------------------------------------------------------ old edits
def test_old_edits_get_no_new_filters(clip):
    pr = _project(clip)
    g = " ".join(render.build_command(pr, "o.mp4"))
    for word in ("reverse", "transpose", "hflip", "eval=frame", "vidstab", "gblur", "geq", "split=8"):
        assert word not in g


# ------------------------------------------------------------------ speed ramps and reverse: time maths
def test_ramp_length_and_anchors(clip):
    pr = _project(clip, ((0, 4),))
    seg = pr.segments[0]
    seg.speed, seg.speed_to = 1.0, 2.0
    steps = timeline.ramp_steps(seg)
    assert len(steps) == timeline.RAMP_STEPS and steps[0][2] < steps[-1][2]
    assert seg.length == pytest.approx(sum((b - a) / s for a, b, s in steps)) and 2.0 < seg.length < 4.0
    for src_t in (0.3, 1.7, 3.6):            # source ↔ edit time round trip
        e = timeline.source_to_edit(pr.segments, 0, src_t)
        assert timeline.edit_to_source(pr.segments, e)[1] == pytest.approx(src_t, abs=1e-6)


def test_reverse_maps_time_backwards(clip):
    pr = _project(clip, ((0, 4),))
    pr.segments[0].reverse = True
    assert timeline.edit_to_source(pr.segments, 0.0)[1] == pytest.approx(4.0)
    assert timeline.source_to_edit(pr.segments, 0, 1.0) == pytest.approx(3.0)
    pr.captions = [C.make_caption([{"word": "x", "src_start": 0.5, "src_end": 1.0}], pr.segments[0].id)]
    C.refresh(pr)
    assert pr.captions[0]["start"] == pytest.approx(3.0, abs=0.01)    # the words follow the backwards picture
    long = _project(clip, ((0, 6),))
    long.segments[0].reverse = True
    M.REVERSE_MAX, keep = 5.0, M.REVERSE_MAX
    try:
        assert any("backwards" in p for p in long.problems())
    finally:
        M.REVERSE_MAX = keep


def test_ramp_and_reverse_render_preview_and_export_alike(clip, tmp_path):
    pr = _project(clip)
    pr.segments[0].speed, pr.segments[0].speed_to = 1.0, 2.0
    pr.segments[1].reverse = True
    preview = render.make_preview(pr, str(tmp_path / "edit"))
    single = _single(pr, str(tmp_path / "one.mp4"))
    for path in (preview, single):
        assert media.probe(path).duration == pytest.approx(pr.total_length, abs=0.1)
    start2 = timeline.layout(pr.segments)[1].edit_start
    assert _pixel(single, start2 + 0.2)[1] > 100          # moment 2 (green) plays
    for t in (0.5, start2 + 1.0, pr.total_length - 0.3):
        a, b = _pixel(preview, t), _pixel(single, t)
        assert max(abs(x - y) for x, y in zip(a, b)) < 14


# ------------------------------------------------------------------ flip, turn, keyframes
def test_flip_turn_and_zoom_keyframes(wide, tmp_path):
    pr = _project(wide, ((0, 3),))
    pr.segments[0].framing.mode, pr.segments[0].framing.pan_x = "crop", 0.5      # white left, black right
    plain = _single(pr, str(tmp_path / "plain.mp4"))
    assert _pixel(plain, 1.0, x=0.2)[0] > 200 and _pixel(plain, 1.0, x=0.8)[0] < 50
    pr.segments[0].flip = "h"
    flipped = _single(pr, str(tmp_path / "flip.mp4"))
    assert _pixel(flipped, 1.0, x=0.2)[0] < 50 and _pixel(flipped, 1.0, x=0.8)[0] > 200
    pr.segments[0].flip = ""
    pr.segments[0].framing.pan_x = 0.0
    pr.segments[0].rotate = 180
    assert media.probe(_single(pr, str(tmp_path / "turn.mp4"))).width == 540
    pr.segments[0].rotate = 0
    M.set_key(pr.segments[0], 0.0, x=0.0, zoom=1.0)
    M.set_key(pr.segments[0], 2.0, x=1.0, zoom=1.5)
    moving = _single(pr, str(tmp_path / "keys.mp4"))
    assert _pixel(moving, 0.1)[0] > 200 and _pixel(moving, 2.5)[0] < 50          # pans from white to black


def test_piecewise_and_set_key():
    assert M.piecewise([]) == "" and M.piecewise([(1, 2)]) == "2"
    expr = M.piecewise([(0, 1), (2, 3)])
    assert expr.startswith("if(lt(t,0),1,if(lt(t,2),")
    seg = P.Segment(source_id="s", source_in=0, source_out=4)
    M.set_key(seg, 1.0, zoom=1.2)
    M.set_key(seg, 1.02, x=0.3)                       # the same point: merged
    assert seg.keys == [{"t": 1.0, "zoom": 1.2, "x": 0.3}]
    assert M.delete_key(seg, 1.0) and seg.keys == []


def test_volume_keyframes(clip, tmp_path):
    pr = _project(clip, ((0, 4),))
    pr.audio = {"loudness": None}
    M.set_key(pr.segments[0], 0.0, volume=1.0)
    M.set_key(pr.segments[0], 1.0, volume=0.0)
    out = _single(pr, str(tmp_path / "vol.mp4"))

    def level(a, n):
        import re
        o = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(a), "-t", str(n), "-i", out, "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
        return float(re.search(r"mean_volume: (-?[\d.]+)", o).group(1))
    assert level(0.0, 0.4) > level(2.0, 1.0) + 20


# ------------------------------------------------------------------ effects
@pytest.mark.parametrize("kind", ["shake", "glitch", "blur", "flash", "zoom"])
def test_each_effect_renders_and_follows_its_moment(clip, tmp_path, kind):
    pr = _project(clip)
    fx = M.add_effect(pr, kind, 2.5, 1.0)
    assert fx["start"] == pytest.approx(2.5) and fx["end"] == pytest.approx(3.5)
    pr.move_segment(1, 0)
    O.refresh(pr)
    assert fx["start"] == pytest.approx(0.5)
    out = render.make_preview(pr, str(tmp_path / "edit"))
    assert media.probe(out).duration == pytest.approx(6.0, abs=0.1)
    if kind == "flash":
        assert sum(_pixel(out, 0.55)) > sum(_pixel(out, 1.8)) + 150             # brighter during the flash


def test_opacity_keyframes_for_popup_and_arrow(clip, tmp_path):
    pr = _project(clip)
    pr.overlays.append({"id": "pop_1", "type": "text", "start": 1, "end": 3, "text": "hey", "position": "middle",
                        "opacity_keys": [{"t": 0, "opacity": 0}, {"t": 1, "opacity": 1}]})
    assert "\\alpha&HFF&\\t(0,1000,\\alpha&H00&)" in T.build_ass(pr, 540, 960)
    arrow = O.add_mark(pr, "arrow", 2.0)
    arrow["opacity_keys"] = [{"t": 0, "opacity": 0.0}, {"t": 1, "opacity": 1.0}]
    out = render.make_preview(pr, str(tmp_path / "e"))
    assert media.probe(out).duration == pytest.approx(6.0, abs=0.1)


# ------------------------------------------------------------------ steadying
def test_stabilise_is_worked_out_once_and_used(tmp_path):
    shaky = _ff(tmp_path / "shaky.mp4", "-f", "lavfi", "-i", "testsrc=s=400x300:d=2:r=30", "-vf",
                "crop=360:270:x='20+18*sin(t*20)':y='15+14*cos(t*17)'", "-pix_fmt", "yuv420p")
    pr = _project(shaky, ((0, 2),))
    pr.folder = str(tmp_path / "edit")
    pr.segments[0].stabilise = True
    assert M.stab_filter(pr, pr.segments[0]) == ""                     # not worked out yet
    out = render.make_preview(pr, str(tmp_path / "edit"))
    path = M.stab_path(pr, pr.segments[0])
    assert os.path.exists(path) and "vidstabtransform" in M.stab_filter(pr, pr.segments[0])
    assert media.probe(out).duration == pytest.approx(2.0, abs=0.1)
    stamp = os.path.getmtime(path)
    render.make_preview(pr, str(tmp_path / "edit"))
    assert os.path.getmtime(path) == stamp                             # kept, not worked out again


# ------------------------------------------------------------------ in the window
def test_motion_panels_in_the_window(app):  # noqa: F811
    app.project.add_segment(app.src.id, 0, 6)
    app.commit(keep_selection=app.project.segments[0].id)
    app.root.update()
    app.ramp_var.set("2x")
    app.reverse_var.set(True)
    app.flip_var.set("Left ↔ right")
    app.turn_var.set("90° right")
    app._motion_changed()
    seg = app.project.segments[0]
    assert (seg.speed_to, seg.reverse, seg.flip, seg.rotate) == (2.0, True, "h", 90)
    app.undo()
    assert app.project.segments[0].speed_to is None
    app._cut_time = lambda: 1.0
    app.fr_zoom.set(1.4)
    app.add_keyframe()
    assert app.project.segments[0].keys[0]["zoom"] == 1.4 and app.key_list.size() == 1
    app.key_list.selection_set(0)
    app.delete_keyframe()
    assert app.project.segments[0].keys == []
    app.fx_kind.set("Glitch")
    app.add_effect_here()
    assert M.effects(app.project)[0]["kind"] == "glitch" and app.fx_list.size() == 1
    app.fx_list.selection_set(0)
    app.delete_effect()
    assert M.effects(app.project) == []
