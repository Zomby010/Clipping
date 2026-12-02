"""Upgrade phase 7: Ready to post? (hook score, own-work meter, repeat checker)."""

from __future__ import annotations

import json
import math
import os
import subprocess

import pytest

from clipping.editor import media
from clipping.editor import post_checks as PC
from clipping.editor import project as P
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


@pytest.fixture(autouse=True)
def _own_data(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_DATA_DIR", str(tmp_path / "data"))


def _video(path, seconds=20, src="testsrc=s=160x90:r=10", audio="sine=f=440"):
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", src]
    if audio:
        cmd += ["-f", "lavfi", "-i", audio]
    cmd += ["-t", str(seconds), "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True)
    return str(path)


def _project(video, ranges=((0, 20),), channel="GTA 6", title="Heist"):
    pr = P.Project(title=title, channel=channel)
    src = pr.add_source(media.probe(video))
    for a, b in ranges:
        pr.add_segment(src.id, a, b)
    return pr


# ------------------------------------------------------------------ own work
def test_music_needs_steady_sound_without_gaps():
    rate = 8000
    tone = [int(8000 * math.sin(2 * math.pi * 440 * k / rate)) for k in range(rate * 6)]
    talk = [x if (k // 2400) % 2 == 0 else 0 for k, x in enumerate(tone)]   # 0.3 s on, 0.3 s off
    assert PC.music_in(tone) is True
    assert PC.music_in(talk) is False
    assert PC.music_in([0] * rate * 6) is False          # silence
    assert PC.music_in(tone[:rate * 2]) is False         # too short to tell


def test_untouched_source_is_red_with_what_to_change(tmp_path):
    pr = _project(_video(tmp_path / "v.mp4"))
    own = PC.own_work(pr, scan_sound=False)
    assert own.colour == PC.RED and own.voice_share == 0 and own.original_share > 0.95
    assert own.longest_untouched >= 19
    assert any("voice-over" in t for t in own.tips) and len(own.tips) <= 3


def test_voice_over_captions_and_layout_make_it_green(tmp_path, monkeypatch):
    pr = _project(_video(tmp_path / "v.mp4"))
    pr.voices = {"mute_original": True}
    pr.hook = {"text": "He never saw it coming"}
    pr.frame = {"title": "hook"}
    monkeypatch.setattr(PC, "voice_spans", lambda project: [(0.0, 6.0), (7.0, 14.0), (15.0, 19.5)])
    own = PC.own_work(pr, scan_sound=False)
    assert own.colour == PC.GREEN and own.score >= 90, own
    assert own.voice_share > 0.85 and own.original_share == 0 and own.captions
    assert "title bar" in own.layout


def test_music_in_the_kept_sound_costs_points(tmp_path):
    pr = _project(_video(tmp_path / "v.mp4"))
    pr.hook = {"text": "Look at this"}
    pr.frame = {"title": "hook"}
    plain = PC.own_work(pr, scan_sound=False)
    with_music = PC.own_work(pr, scan_sound=True)
    assert with_music.music is True and "music" in with_music.tips[0]
    assert with_music.score == plain.score - 10


# ------------------------------------------------------------------ repeats
def test_source_key_uses_the_downloaders_note(tmp_path):
    video = _video(tmp_path / "clip.mp4", seconds=2)
    pr = _project(video, ((0, 2),))
    assert PC.source_key(pr.sources[0]) == "file:clip.mp4:2"
    (tmp_path / "clip.clipping.json").write_text(json.dumps({"site": "youtube", "id": "abc123"}))
    assert PC.source_key(pr.sources[0]) == "youtube:abc123"


def test_picture_hash_skips_flat_frames(tmp_path):
    busy = _video(tmp_path / "busy.mp4", seconds=2, audio="")
    black = _video(tmp_path / "black.mp4", seconds=2, src="color=c=black:s=160x90:r=10", audio="")
    assert isinstance(PC.picture_hash(busy, 1.0), int)
    assert PC.picture_hash(black, 1.0) is None


def test_the_same_moment_on_another_channel_is_red(tmp_path):
    video = _video(tmp_path / "v.mp4")
    first = _project(video, ((2, 10),), channel="Sports", title="Big goal")
    assert PC.remember_moments(first, str(tmp_path / "edits" / "a")) == 1
    again = _project(video, ((4, 9), (14, 18)))
    reps = PC.find_repeats(again, str(tmp_path / "edits" / "b"), hashes=lambda s, src: [])
    assert [(r.moment, r.kind, r.channel) for r in reps] == [(1, "same", "Sports")]
    assert "Big goal" in reps[0].text
    assert PC.find_repeats(first, str(tmp_path / "edits" / "a")) == []       # its own export isn't a repeat
    PC.remember_moments(first, str(tmp_path / "edits" / "a"))                 # exporting again replaces it
    assert len(PC.find_repeats(again, str(tmp_path / "edits" / "b"), hashes=lambda s, src: [])) == 1


def test_a_look_alike_picture_from_another_file_is_amber(tmp_path):
    a = _video(tmp_path / "a.mp4")
    b = _video(tmp_path / "copy of a.mp4")
    first = _project(a, ((2, 10),))
    PC.remember_moments(first, str(tmp_path / "e1"))
    other = _project(b, ((2, 10),))
    reps = PC.find_repeats(other, str(tmp_path / "e2"))
    assert [r.kind for r in reps] == ["lookalike"]
    ready = PC.panel(other, str(tmp_path / "e2"), scan_sound=False)
    assert ready.rows[2].colour == PC.AMBER


def test_exporting_remembers_the_moments(tmp_path):
    from clipping.editor import batch
    pr = _project(_video(tmp_path / "v.mp4", seconds=4), ((0, 3),))
    record = {"path": str(tmp_path / "out.mp4"), "folder": str(tmp_path / "ready"), "length": 3.0, "at": "now"}
    batch.add_to_manifest(str(tmp_path / "ready"), pr, record, edit_folder=str(tmp_path / "e1"))
    reps = PC.find_repeats(pr, str(tmp_path / "e2"), hashes=lambda s, src: [])
    assert len(reps) == 1 and reps[0].kind == "same"


# ------------------------------------------------------------------ hook score
def test_hook_score_is_saved_logged_and_goes_stale(tmp_path):
    pr = _project(_video(tmp_path / "v.mp4", seconds=5), ((0, 5),))
    pr.hook = {"text": "Watch the car"}
    seen = {}

    def asker(cfg, prompt, schema=None, images=(), label=""):
        seen.update(prompt=prompt, images=list(images), schema=schema)
        return {"score": 8, "fix": "Start on the crash.", "why": "It happens at once."}

    result = PC.score_hook(pr, str(tmp_path / "edit"), asker=asker)
    assert result["score"] == 8 and pr.review["hook"]["score"] == 8
    assert len(seen["images"]) == 3 and all(os.path.exists(p) for p in seen["images"])
    assert "Watch the car" in seen["prompt"] and seen["schema"] is PC.HOOK_SCHEMA
    assert PC.hook_state(pr) == (PC.GREEN, "8/10. Start on the crash.")
    pr.hook = {"text": "Something else"}
    colour, words = PC.hook_state(pr)
    assert colour == PC.NONE and "changed" in words

    PC.note_export(pr, str(tmp_path / "edit"), "/ready/heist.mp4")
    conn = PC._conn()
    row = dict(conn.execute("SELECT * FROM hook_scores").fetchone())
    conn.execute("UPDATE hook_scores SET stayed_pct=62")
    conn.commit()
    conn.close()
    assert row["video_path"] == "/ready/heist.mp4" and row["channel"] == "GTA 6"
    assert "8/10, 62% stayed" in PC.hook_prompt(pr, 3, PC.past_scores("GTA 6"))


def test_hook_score_bad_answer_is_a_review_error(tmp_path):
    from clipping.editor import review as R
    pr = _project(_video(tmp_path / "v.mp4", seconds=3), ((0, 3),))
    with pytest.raises(R.ReviewError):
        PC.score_hook(pr, str(tmp_path / "e"), asker=lambda *a, **k: {"nope": 1})


def test_panel_takes_the_worst_colour(tmp_path):
    pr = _project(_video(tmp_path / "v.mp4"))
    ready = PC.panel(pr, str(tmp_path / "e"), scan_sound=False)
    assert [r.name for r in ready.rows] == ["Hook", "Own work", "Repeats"]
    assert ready.rows[0].colour == PC.NONE and ready.colour == PC.RED
    assert ready.reds() and ready.reds()[0].startswith("Own work:")
    assert PC.worst([PC.NONE, PC.GREEN, PC.AMBER]) == PC.AMBER and PC.worst([PC.NONE]) == PC.NONE


# ------------------------------------------------------------------ the Clip Editor
def test_editor_shows_the_panel_and_asks_before_exporting(app, monkeypatch):  # noqa: F811
    from clipping.editor.gui import review_panels
    seg = app.project.add_segment(app.src.id, 1, 9)
    app.commit(keep_selection=seg.id)
    ready = app.check_ready()
    assert ready.colour == PC.RED and app.ready_head.cget("text") == "Fix before posting"
    assert "Own work" in app.ready_rows["Own work"][1].get()
    asked = []
    monkeypatch.setattr(review_panels.messagebox, "askyesno", lambda *a, **k: asked.append(a[1]) or False)
    assert app.confirm_checks_before_export() is False and "Own work" in asked[0]

    app.save()
    app.project.review = {"suggestions": []}
    monkeypatch.setattr(PC, "score_hook", lambda project, folder, settings=None: {
        "score": 4, "fix": "Open on the jump.", "why": "", "at": "", "fingerprint": PC.hook_fingerprint(project)})
    app.ask_hook_score()
    for _ in range(200):
        app.root.update()
        if not app.busy:
            break
        app.root.after(20)
    app.root.update()
    assert app.project.review["hook"]["score"] == 4 and "suggestions" in app.project.review
    assert app.ready_rows["Hook"][1].get().startswith("Hook: 4/10. Open on the jump.")
