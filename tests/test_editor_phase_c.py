"""Phase C: noise reduction, removing silences, voice effects, beats, sound only."""

import os
import re
import subprocess

import pytest

from clipping.editor import audio_mix as A, beats as B, media, project as P, render, script as S, sound as SD, timeline
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


def _ff(path, *args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args, str(path)], check=True)
    return str(path)


@pytest.fixture(scope="module")
def talky(tmp_path_factory):
    """8 s: tone 0-2, silence 2-4, tone 4-6, silence 6-8, with a little hiss everywhere."""
    folder = tmp_path_factory.mktemp("c")
    return _ff(folder / "talk.mp4", "-f", "lavfi", "-i", "color=c=gray:s=320x568:d=8:r=30",
               "-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t\\,4)\\,2)\\,0.5*sin(2*PI*300*t)\\,0)+0.003*(random(0)-0.5)':d=8:s=48000",
               "-shortest", "-pix_fmt", "yuv420p", "-c:a", "aac")


def _project(path, ranges=((0, 8),)):
    pr = P.Project()
    src = pr.add_source(media.probe(path))
    for a, b in ranges:
        pr.add_segment(src.id, a, b).framing.mode = "crop"
    return pr


def _graph(cmd):
    return cmd[cmd.index("-filter_complex") + 1]


def _mean_db(path, start=0.0, length=None):
    args = ["ffmpeg", "-hide_banner", "-ss", str(start)] + (["-t", str(length)] if length else []) + \
        ["-i", path, "-vn", "-af", "volumedetect", "-f", "null", "-"]
    out = subprocess.run(args, capture_output=True, text=True).stderr
    return float(re.search(r"mean_volume: (-?[\d.]+)", out).group(1))


# ------------------------------------------------------------------ noise reduction
def test_denoise_goes_into_the_moments_sound(talky):
    pr = _project(talky)
    assert "afftdn" not in _graph(render.build_command(pr, "o.mp4"))     # off by default: same as before
    pr.segments[0].denoise = "medium"
    assert "afftdn=nr=18" in _graph(render.build_command(pr, "o.mp4"))


def test_denoise_makes_the_quiet_parts_quieter(talky, tmp_path):
    pr = _project(talky)
    pr.audio = {"loudness": None}
    plain = str(tmp_path / "plain.mp4")
    render.run(render.build_command(pr, plain, render.PREVIEW, voices=[]), pr.total_length)
    pr.segments[0].denoise = "strong"
    clean = str(tmp_path / "clean.mp4")
    render.run(render.build_command(pr, clean, render.PREVIEW, voices=[]), pr.total_length)
    assert _mean_db(clean, 2.3, 1.4) < _mean_db(plain, 2.3, 1.4) - 3      # the hiss went down
    assert abs(_mean_db(clean, 0.2, 1.5) - _mean_db(plain, 0.2, 1.5)) < 3  # the tone stayed


def test_mic_lines_get_noise_reduction_and_effects(tmp_path):
    pr = P.Project()
    pr.voices = {"mic_denoise": "light", "effect": "radio"}
    assert SD.voice_filter(pr, {"recorded": True}).startswith("afftdn=nr=10")
    assert "highpass=f=320" in SD.voice_filter(pr, {"recorded": True})
    assert SD.voice_filter(pr, {}) == SD.VOICE_EFFECTS["radio"]
    assert SD.voice_filter(pr, {"effect": ""}) == ""                      # this line: none
    assert SD.voice_filter(pr, {"effect": "robot"}) == SD.VOICE_EFFECTS["robot"]


# ------------------------------------------------------------------ voice effects in the mix
@pytest.mark.parametrize("effect", ["deep", "high", "robot", "echo", "radio"])
def test_every_voice_effect_renders(tmp_path, effect):
    video = _ff(tmp_path / "v.mp4", "-f", "lavfi", "-i", "color=c=black:s=320x568:d=3:r=30", "-pix_fmt", "yuv420p")
    folder = tmp_path / "edit"
    (folder / "Voice").mkdir(parents=True)
    _ff(folder / "Voice" / "a.mp3", "-f", "lavfi", "-i", "sine=f=500:d=1.5")
    pr = _project(video, ((0, 3),))
    line = S.make_line(pr, pr.segments[0].id, 0.5, "hello")
    line.update(audio="Voice/a.mp3", duration=1.5, effect=effect)
    pr.script_lines.append(line)
    pr.folder = str(folder)
    out = render.make_preview(pr, str(folder))
    assert media.probe(out).duration == pytest.approx(3.0, abs=0.1)
    assert _mean_db(out, 0.7, 1.0) > -40                                  # the voice is still heard


# ------------------------------------------------------------------ silences
def test_find_and_cut_silences(talky):
    pr = _project(talky)
    pr.captions = []
    found = SD.find_silences(pr)
    spans = [(round(s.src_start, 1), round(s.src_end, 1)) for s in found]
    assert spans == [(2.1, 3.9), (6.1, 8.0)]                              # padding kept, the end trimmed whole
    assert SD.cut_silences(pr, found) == 2
    assert [(round(s.source_in, 1), round(s.source_out, 1)) for s in pr.segments] == [(0, 2.1), (3.9, 6.1)]
    assert pr.total_length == pytest.approx(4.4, abs=0.05)


def test_silences_warn_about_captions_inside(talky):
    from clipping.editor import captions as C
    pr = _project(talky)
    pr.captions = [C.make_caption([{"word": "shh", "src_start": 2.5, "src_end": 3.0}], pr.segments[0].id)]
    C.refresh(pr)
    found = SD.find_silences(pr)
    assert any("caption" in w for w in SD.what_is_inside(pr, found))


def test_keep_some_silences(talky):
    pr = _project(talky)
    found = SD.find_silences(pr)
    SD.cut_silences(pr, found[1:])                                        # untick the first
    assert pr.total_length == pytest.approx(6.1, abs=0.05)


# ------------------------------------------------------------------ beats
@pytest.fixture(scope="module")
def clicks(tmp_path_factory):
    out = tmp_path_factory.mktemp("beats") / "clicks.wav"
    return _ff(out, "-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t\\,0.5)\\,0.03)\\,sin(2*PI*1000*t)\\,0)':d=12")


def test_find_beats_on_a_click_track(clicks):
    info = B.find_beats(clicks)
    assert info["bpm"] == pytest.approx(120, abs=2)
    gaps = [b - a for a, b in zip(info["beats"], info["beats"][1:])]
    assert all(abs(g - 0.5) < 0.04 for g in gaps)


def test_beats_in_edit_time_and_snapping_cuts(clicks, talky):
    pr = _project(talky, ((0, 1.85), (4, 5.2), (5.2, 7)))
    A.set_music(pr, clicks, "test", start_at=0.25, loop=True)
    B.store(pr, B.find_beats(clicks))
    beats = B.edit_beats(pr)
    assert beats and beats[0] == pytest.approx(0.25, abs=0.05)            # 0.5 s into the track, minus 0.25
    moved = B.snap_cuts(pr)
    assert moved >= 1
    for p in timeline.layout(pr.segments)[:-1]:
        gap = min(abs(p.edit_end - b) for b in B.edit_beats(pr))
        assert gap < 0.05 or gap > B.SNAP - 0.05
    A.set_music(pr, None)
    assert B.edit_beats(pr) == []


# ------------------------------------------------------------------ sound only
@pytest.mark.parametrize("ext", ["mp3", "wav"])
def test_save_sound_only(talky, tmp_path, ext):
    pr = _project(talky, ((0, 3), (4, 6)))
    out = SD.export_audio(pr, str(tmp_path / f"sound.{ext}"))
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
                           "-of", "csv=p=0", out], capture_output=True, text=True).stdout.split()
    assert info == [("mp3" if ext == "mp3" else "pcm_s16le") + ",audio"]
    length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                   out], capture_output=True, text=True).stdout)
    assert length == pytest.approx(5.0, abs=0.15)


# ------------------------------------------------------------------ in the window
def test_sound_panels_in_the_window(app, monkeypatch):  # noqa: F811
    app.project.add_segment(app.src.id, 0, 6)
    app.commit(keep_selection=app.project.segments[0].id)
    app.root.update()
    app.denoise_var.set("Medium")
    app._denoise_changed()
    assert app.project.segments[0].denoise == "medium"
    app.undo()
    assert app.project.segments[0].denoise == ""
    app.mic_denoise_var.set("Strong")
    app._mic_denoise_changed()
    app.effect_all_var.set("Echo")
    app._all_effect_changed()
    assert app.project.voices["mic_denoise"] == "strong" and app.project.voices["effect"] == "echo"
    assert "Pick a music track" in app.beat_info.get()
    app.find_beats()
    assert "Pick a music track" in app.status_var.get()
