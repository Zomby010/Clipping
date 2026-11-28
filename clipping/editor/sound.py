"""
clipping.editor.sound — Phase C: cleaning up and shaping the sound.

  noise reduction   Segment.denoise ("", "light", "medium", "strong") for a
                    moment's own sound, and voices["mic_denoise"] for lines you
                    recorded with the mic. ffmpeg's afftdn (built in, no download).
  silences          find_silences() lists quiet parts of your moments;
                    cut_silences() takes the ones you tick out (one Undo step).
  voice effects     a script line's "effect" (or voices["effect"] for every
                    line): deep, high, robot, echo, radio.
  sound only        export_audio() saves the exact export mix as MP3 or WAV.

Everything is mixed in the same single ffmpeg pass as the video, so the
preview and the export sound the same.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass

from clipping.editor import timeline

DENOISE = {
    "": "",
    "light": "afftdn=nr=10:nf=-45",
    "medium": "afftdn=nr=18:nf=-40",
    "strong": "afftdn=nr=28:nf=-35,highpass=f=70",
}
DENOISE_NAMES = (("", "Off"), ("light", "Light"), ("medium", "Medium"), ("strong", "Strong"))

VOICE_EFFECTS = {
    "": "",
    "deep": "rubberband=pitch=0.78:formant=preserved",
    "high": "rubberband=pitch=1.3:formant=preserved",
    "robot": "afftfilt=real='hypot(re,im)*sin(0)':imag='hypot(re,im)*cos(0)':win_size=512:overlap=0.75,volume=1.4",
    "echo": "aecho=0.8:0.7:110|230:0.35|0.18",
    "radio": "highpass=f=320,lowpass=f=3300,acompressor=threshold=0.08:ratio=6:attack=5:release=80,volume=1.8",
}
EFFECT_NAMES = (("", "None"), ("deep", "Deep"), ("high", "High"), ("robot", "Robot"), ("echo", "Echo"),
                ("radio", "Radio"))

SILENCE_DB = -35        # quieter than this counts as silence
SILENCE_MIN = 0.6       # seconds; shorter pauses are kept
SILENCE_PAD = 0.12      # seconds of quiet kept on each side so speech isn't clipped


def denoise_filter(level: str | None) -> str:
    return DENOISE.get(level or "", "")


def voice_filter(project, line: dict) -> str:
    """The filters for one voice line: its effect (or the one for every line),
    and noise reduction when you recorded it with the mic."""
    voices = project.voices or {}
    steps = []
    if line.get("recorded"):
        mic = denoise_filter(voices.get("mic_denoise"))
        if mic:
            steps.append(mic)
    effect = line.get("effect")
    if effect is None:
        effect = voices.get("effect", "")
    if VOICE_EFFECTS.get(effect or ""):
        steps.append(VOICE_EFFECTS[effect])
    return ",".join(steps)


# ================================================================ silences
@dataclass
class Silence:
    segment_id: str
    src_start: float      # in the moment's video
    src_end: float
    edit_start: float     # where it is in your cut now
    edit_end: float

    @property
    def length(self) -> float:
        return round(self.edit_end - self.edit_start, 2)


_START = re.compile(r"silence_start: (-?[\d.]+)")
_END = re.compile(r"silence_end: (-?[\d.]+)")


def detect(path: str, start: float, length: float, noise_db: float = SILENCE_DB,
           min_len: float = SILENCE_MIN) -> list[tuple[float, float]]:
    """Quiet stretches (seconds from ``start``) in that part of a file."""
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-t", f"{length:.3f}",
                           "-i", path, "-vn", "-af", f"silencedetect=noise={noise_db}dB:d={min_len}",
                           "-f", "null", "-"], capture_output=True, text=True)
    starts = [float(m) for m in _START.findall(proc.stderr)]
    ends = [float(m) for m in _END.findall(proc.stderr)]
    out = []
    for i, a in enumerate(starts):
        b = ends[i] if i < len(ends) else length
        out.append((max(0.0, a), min(length, b)))
    return out


def find_silences(project, on_progress=None, cancel=None, noise_db: float = SILENCE_DB,
                  min_len: float = SILENCE_MIN) -> list[Silence]:
    """Quiet parts of your moments (not reactions or freeze frames) worth cutting."""
    found = []
    todo = [(i, s) for i, s in enumerate(project.segments) if not (s.reaction or s.freeze)]
    for n, (i, seg) in enumerate(todo, start=1):
        if cancel is not None and cancel.is_set():
            from clipping.editor.render import Cancelled
            raise Cancelled("Stopped.")
        src = project.source(seg.source_id)
        if src is None or not src.has_audio or not os.path.exists(src.path):
            continue
        for a, b in detect(src.path, seg.source_in, seg.source_out - seg.source_in, noise_db, min_len):
            sa, sb = seg.source_in + a, seg.source_in + b
            at_start, at_end = a <= 0.05, sb >= seg.source_out - 0.05
            lo = sa if at_start else sa + SILENCE_PAD
            hi = sb if at_end else sb - SILENCE_PAD
            if hi - lo < 0.3:
                continue
            found.append(Silence(seg.id, round(lo, 3), round(hi, 3),
                                 round(timeline.source_to_edit(project.segments, i, lo), 3),
                                 round(timeline.source_to_edit(project.segments, i, hi), 3)))
        if on_progress:
            on_progress(n / len(todo))
    return found


def what_is_inside(project, silences: list[Silence]) -> list[str]:
    """Captions or voice lines that sit in a part about to be cut (a warning)."""
    from clipping.editor import captions as C
    from clipping.editor import script as S
    out = []
    for s in silences:
        for cap in C.visible(project):
            if cap["start"] < s.edit_end and cap["end"] > s.edit_start:
                out.append(f"caption \"{cap['text'][:30]}\" at {timeline.format_time(cap['start'], True)}")
        for ln in S.visible(project):
            if ln["start"] < s.edit_end and ln.get("end", ln["start"]) > s.edit_start:
                out.append(f"voice line \"{ln.get('text', '')[:30]}\" at {timeline.format_time(ln['start'], True)}")
    return out


def cut_silences(project, silences: list[Silence]) -> int:
    """Take these quiet parts out of their moments. Returns how many were cut."""
    done = 0
    for s in sorted(silences, key=lambda x: -x.src_start):   # last first: earlier ones keep their place
        own = next((seg for seg in project.segments if seg.id == s.segment_id), None)
        if own is None:
            continue
        index = next((i for i, seg in enumerate(project.segments)
                      if seg.source_id == own.source_id and not (seg.freeze or seg.reaction)
                      and seg.source_in - 1e-3 <= s.src_start and s.src_end <= seg.source_out + 1e-3), None)
        if index is None:
            continue
        seg = project.segments[index]
        starts_it = s.src_start <= seg.source_in + 0.05
        ends_it = s.src_end >= seg.source_out - 0.05
        if starts_it and ends_it:
            continue                                  # a moment that is all silence: leave it to you
        if starts_it:
            seg.source_in = round(s.src_end, 3)
        elif ends_it:
            seg.source_out = round(s.src_start, 3)
        else:
            project.split_segment(index, s.src_start)
            project.split_segment(index + 1, s.src_end)
            del project.segments[index + 1]
        seg.whole_clip = False
        done += 1
    return done


# ================================================================ sound only
AUDIO_FORMATS = {"mp3": ["-c:a", "libmp3lame", "-b:a", "192k"], "wav": ["-c:a", "pcm_s16le"]}


def audio_command(video_cmd: list[str], out_path: str) -> list[str]:
    """Turn the export's ffmpeg command into one that only writes the sound."""
    cmd = list(video_cmd[:-1])
    i = cmd.index("-filter_complex")
    graph = cmd[i + 1]
    head, sep, rest = graph.rpartition("null[vout]")
    if not sep:
        raise ValueError("Unexpected export command.")
    cmd[i + 1] = head + "nullsink" + rest          # the picture is made but not kept
    j = cmd.index("-map")
    out = cmd[:j] + ["-map", "[aout]", "-vn", "-ar", "48000"]
    fmt = os.path.splitext(out_path)[1].lower().lstrip(".")
    out += AUDIO_FORMATS.get(fmt, AUDIO_FORMATS["wav"]) + [out_path]
    return out


def export_audio(project, out_path: str, on_progress=None, cancel=None, log=None, fonts=None) -> str:
    """Save the sound of the finished video (the same mix as Export) as MP3 or WAV."""
    import tempfile
    from clipping.editor import render
    if os.path.splitext(out_path)[1].lower() not in (".mp3", ".wav"):
        out_path += ".mp3"
    tmp = out_path + ".part" + os.path.splitext(out_path)[1]
    with tempfile.TemporaryDirectory(prefix="clipedit_") as work:
        visuals = render.visual_layers_for(project, render.PREVIEW, work, log)
        cmd = render.build_command(project, tmp, render.PREVIEW, None, visuals, render._voices(project))
        render.run(audio_command(cmd, tmp), project.total_length, on_progress, cancel, log)
    os.replace(tmp, out_path)
    return out_path
