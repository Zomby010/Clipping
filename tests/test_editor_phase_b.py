"""Phase B: freeze frame, transitions between moments, colour and filters."""

import subprocess

import pytest

from clipping.editor import captions as C, looks as L, media, overlays as O, project as P, render, timeline
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    out = tmp_path_factory.mktemp("b") / "src.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:s=320x568:d=2:r=30[a];color=c=green:s=320x568:d=2:r=30[b];"
                    "color=c=blue:s=320x568:d=2:r=30[c];[a][b][c]concat=n=3:v=1:a=0",
                    "-f", "lavfi", "-i", "sine=f=440:d=6", "-shortest", "-pix_fmt", "yuv420p", str(out)], check=True)
    return str(out)


def _project(clip):
    pr = P.Project()
    src = pr.add_source(media.probe(clip))
    for a, b in ((0, 2), (2, 4), (4, 6)):
        pr.add_segment(src.id, a, b).framing.mode = "crop"
    return pr


def _pixel(path, t):
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
                          "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return tuple(out.stdout[:3])


# ------------------------------------------------------------------ old edits
def test_old_edits_render_exactly_as_before(clip):
    pr = _project(clip)
    graph = render.build_command(pr, "o.mp4")[render.build_command(pr, "o.mp4").index("-filter_complex") + 1]
    assert "concat=n=3:v=1:a=1[vcat][acat]" in graph
    assert "xfade" not in graph and "eq=" not in graph and "tpad" not in graph
    old = {"segments": [{"source_id": "s", "source_in": 0, "source_out": 2, "join": "cut"}], "sources": []}
    seg = P.Project.from_dict(old).segments[0]
    assert (seg.freeze, seg.join_seconds, seg.look) == (0.0, 0.5, {})


# ------------------------------------------------------------------ freeze
def test_freeze_splits_the_moment_and_things_follow(clip):
    pr = _project(clip)
    pr.captions = [C.make_caption([{"word": "hi", "src_start": 3.2, "src_end": 3.6}], pr.segments[1].id)]
    O.add_sfx(pr, "/x/boom.wav", 3.5)
    still = P.add_freeze(pr, 3.0, 1.5)
    assert [s.freeze for s in pr.segments] == [0, 0, 1.5, 0, 0] and still.split_here
    assert pr.total_length == pytest.approx(7.5)
    C.refresh(pr)
    O.refresh(pr)
    assert pr.captions[0]["start"] == pytest.approx(4.7)   # after the freeze: 1.5 s later
    assert O.sfx_items(pr)[0]["start"] == pytest.approx(5.0)
    with pytest.raises(ValueError):
        P.add_freeze(pr, 3.5, 1)                            # already a freeze there
    from clipping.editor import reactions as R
    R.remove(pr, still.id)                                  # deleting it joins the halves again
    assert len(pr.segments) == 3 and pr.total_length == pytest.approx(6.0)


def test_freeze_renders_a_still_picture(clip, tmp_path):
    pr = _project(clip)
    P.add_freeze(pr, 3.0, 2.0)
    out = render.make_preview(pr, str(tmp_path / "edit"))
    assert media.probe(out).duration == pytest.approx(8.0, abs=0.1)
    assert _pixel(out, 3.5)[1] > 100 and _pixel(out, 4.8)[1] > 100   # the green frame holds (lavfi green is 0,128,0)
    assert _pixel(out, 6.5)[2] > 150                                # then the video goes on (blue)


def test_freeze_at_the_end_of_a_moment(clip, tmp_path):
    pr = _project(clip)
    P.add_freeze(pr, 5.99, 1.0)
    single = str(tmp_path / "one.mp4")
    render.run(render.build_command(pr, single, render.PREVIEW, voices=[]), pr.total_length)
    assert media.probe(single).duration == pytest.approx(7.0, abs=0.1)
    assert media.probe(render.make_preview(pr, str(tmp_path / "e"))).duration == pytest.approx(7.0, abs=0.1)


# ------------------------------------------------------------------ transitions
def test_transitions_overlap_and_shorten_the_video(clip):
    pr = _project(clip)
    pr.segments[1].join, pr.segments[1].join_seconds = "dissolve", 0.5
    pr.segments[2].join, pr.segments[2].join_seconds = "slide", 0.8
    starts = [round(p.edit_start, 2) for p in timeline.layout(pr.segments)]
    assert starts == [0.0, 1.5, 2.7] and pr.total_length == pytest.approx(4.7)
    assert timeline.transitions_time(pr.segments) == pytest.approx(1.3)
    pr.segments[1].join_seconds = 9                       # never more than half a moment
    assert timeline.overlap(pr.segments, 1) <= 1.0
    O.add_sfx(pr, "/x/boom.wav", 3.5)                     # anchored in moment 3...
    sfx = O.sfx_items(pr)[0]
    before = sfx["src_time"]
    pr.segments[1].join = "cut"
    O.refresh(pr)                                         # ...it moves with it when a transition changes
    assert sfx["src_time"] == before and sfx["start"] == pytest.approx(timeline.source_to_edit(pr.segments, 2, before))


@pytest.mark.parametrize("kind", ["fade", "dissolve", "slide", "zoom"])
def test_each_transition_renders_preview_and_export_alike(clip, tmp_path, kind):
    pr = _project(clip)
    for seg in pr.segments[1:]:
        seg.join, seg.join_seconds = kind, 0.5
    preview = render.make_preview(pr, str(tmp_path / "edit"))
    single = str(tmp_path / "single.mp4")
    render.run(render.build_command(pr, single, render.PREVIEW, voices=[]), pr.total_length)
    for path in (preview, single):
        assert media.probe(path).duration == pytest.approx(5.0, abs=0.1)
    for t in (0.8, 2.5, 4.5):
        a, b = _pixel(preview, t), _pixel(single, t)
        assert max(abs(x - y) for x, y in zip(a, b)) < 14, (kind, t, a, b)
    assert _pixel(single, 0.5)[0] > 200 and _pixel(single, 4.6)[2] > 200


# ------------------------------------------------------------------ colour
def test_looks_make_filters_and_change_the_picture(clip, tmp_path):
    assert L.filter_chain({}) == "" and L.clean({"contrast": 1.0}) == {}
    assert L.filter_chain(L.from_preset("Black and white")).startswith("eq=brightness=0:contrast=1.15:saturation=0")
    assert "colortemperature=temperature=5000" in L.filter_chain({"warmth": 0.5})
    pr = _project(clip)
    pr.segments[0].look = L.from_preset("Black and white")
    pr.segments[2].look = {"brightness": -0.4}
    out = render.make_preview(pr, str(tmp_path / "edit"))
    r, g, b = _pixel(out, 1.0)
    assert abs(r - g) < 25 and abs(g - b) < 25                          # red became grey
    assert _pixel(out, 5.0)[2] < 235                                     # the blue moment is darker
    assert _pixel(out, 3.0)[1] > 100 and _pixel(out, 3.0)[0] < 30        # the middle one is as filmed


def test_for_all_moments_also_sets_new_ones(clip):
    pr = _project(clip)
    pr.defaults = {"look": {"saturation": 1.4}}
    seg = pr.add_segment(pr.sources[0].id, 1, 2)
    assert seg.look == {"saturation": 1.4}


# ------------------------------------------------------------------ in the window
def test_framing_tab_freeze_transition_colour(app):  # noqa: F811
    for a, b in ((0, 3), (4, 7)):
        app.project.add_segment(app.src.id, a, b)
    app.commit(keep_selection=app.project.segments[1].id)
    app.root.update()
    app.join_kind.set("Dissolve")
    app.join_secs.set("0.5")
    app._join_changed()
    assert app.project.segments[1].join == "dissolve" and app.project.total_length == pytest.approx(5.5)
    assert "Transitions take off 0.5 s" in app.total_var.get()
    app.undo()
    assert app.project.segments[1].join == "cut"
    app.look_preset.set("Warm")
    app._preset_picked()
    assert app.project.segments[1].look.get("preset") == "Warm"
    app.look_to_all()
    assert app.project.segments[0].look == app.project.segments[1].look
    app.look_reset()
    assert app.project.segments[1].look == {}
    app._cut_time = lambda: 1.5
    app.preview_stale = False
    app.freeze_secs.set("2")
    app.freeze_here()
    assert [s.freeze for s in app.project.segments] == [0, 2.0, 0, 0]
    assert app.tree.item(app.project.segments[1].id)["values"][1] == "freeze"
    app.freeze_secs.set("3")
    app._freeze_length_changed()
    assert app.project.segments[1].freeze == 3.0
    app.delete_selected()
    assert len(app.project.segments) == 2                  # its halves joined again
