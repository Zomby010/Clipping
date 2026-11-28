"""
clipping.editor.beats — Phase C: find the music's beats and snap cuts to them.

Simple and local: the track is read as plain numbers through ffmpeg, the
moments where the sound gets suddenly louder are found with numpy (already
installed), the tempo is the most regular gap between them, and the beats sit
on that grid. It works well on songs with a clear drum; on soft music with no
drum it finds fewer, less useful beats.

The beats are saved with the music settings (project.audio["music"]["beats"],
in seconds of the track) and placed in the edit like the music itself: from
"start_at", repeating when the track loops.
"""

from __future__ import annotations

import os
import subprocess

RATE = 11025
WIN, HOP = 1024, 256
TEMPO = (70.0, 180.0)          # beats per minute we look for
SNAP = 0.3                     # seconds a cut may move to land on a beat


def _samples(path: str):
    import numpy as np
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(RATE),
                           "-f", "f32le", "-"], capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError("The music could not be read.")
    return np.frombuffer(proc.stdout, dtype=np.float32)


def onset_strength(x):
    """How much louder each short slice gets compared with the one before (spectral flux)."""
    import numpy as np
    if len(x) < WIN * 4:
        return np.zeros(0)
    frames = 1 + (len(x) - WIN) // HOP
    idx = np.arange(WIN)[None, :] + HOP * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(x[idx] * np.hanning(WIN)[None, :], axis=1))
    logspec = np.log1p(10 * spec)
    flux = np.maximum(0.0, np.diff(logspec, axis=0)).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    flux -= np.convolve(flux, np.ones(16) / 16, mode="same")    # take away the slow swell
    flux = np.maximum(flux, 0.0)
    peak = flux.max() or 1.0
    return flux / peak


def tempo_of(flux) -> float:
    """Beats per minute: the gap that repeats best, leaning towards about 120."""
    import numpy as np
    fps = RATE / HOP
    lo, hi = int(fps * 60 / TEMPO[1]), int(fps * 60 / TEMPO[0])
    f = flux - flux.mean()
    ac = np.correlate(f, f, mode="full")[len(f) - 1:]
    if len(ac) <= hi:
        return 120.0
    lags = np.arange(lo, hi + 1)
    bpm = 60 * fps / lags
    weight = np.exp(-0.5 * (np.log2(bpm / 120.0) / 0.9) ** 2)
    k = int(np.argmax(ac[lo:hi + 1] * weight))
    best = float(lags[k])
    if 0 < k < len(lags) - 1:          # between two lags: fit a curve through the peak
        y0, y1, y2 = ac[lo + k - 1], ac[lo + k], ac[lo + k + 1]
        bend = y0 - 2 * y1 + y2
        if bend < 0:
            best += 0.5 * (y0 - y2) / bend
    return float(60 * fps / best)


def find_beats(path: str) -> dict:
    """{"beats": [seconds of the track], "bpm": tempo, "length": track seconds}."""
    import numpy as np
    x = _samples(path)
    length = len(x) / RATE
    flux = onset_strength(x)
    if len(flux) == 0 or flux.max() <= 0:
        return {"beats": [], "bpm": 0.0, "length": round(length, 3)}
    fps = RATE / HOP
    bpm = tempo_of(flux)
    period = 60 * fps / bpm
    # the grid offset that lands on the most onsets
    best_off, best_score = 0.0, -1.0
    for off in np.arange(0, period, 0.5):
        pos = np.arange(off, len(flux), period).astype(int)
        score = flux[pos].sum()
        if score > best_score:
            best_off, best_score = off, score
    beats = []
    t = best_off
    reach = max(1, int(period * 0.12))
    while t < len(flux):
        c = int(t)
        a, b = max(0, c - reach), min(len(flux), c + reach + 1)
        local = a + int(np.argmax(flux[a:b]))      # nudge each beat onto its own onset
        beats.append(round(local * HOP / RATE + WIN / (2 * RATE), 3))
        t += period
    return {"beats": beats, "bpm": round(bpm, 1), "length": round(length, 3)}


def store(project, info: dict) -> None:
    m = (project.audio or {}).get("music")
    if not m:
        raise ValueError("Pick a music track first.")
    m["beats"] = info["beats"]
    m["bpm"] = info["bpm"]
    m["track_length"] = info["length"]
    m["beats_for"] = os.path.abspath(m["path"])


def edit_beats(project) -> list[float]:
    """Beat times in the finished video (empty without music or found beats)."""
    from clipping.editor import audio_mix as A
    m = A.music(project)
    if not m or m.get("beats_for") != os.path.abspath(m["path"]) or not m.get("beats"):
        return []
    total = project.total_length
    start = float(m.get("start_at", 0.0))
    length = float(m.get("track_length") or 0.0)
    out, shift = [], -start
    while True:
        for b in m["beats"]:
            t = b + shift
            if 0 <= t <= total:
                out.append(round(t, 3))
        if not m.get("loop", True) or length <= 0 or shift + length > total:
            break
        shift += length
    return sorted(set(out))


def snap_cuts(project, tolerance: float = SNAP) -> int:
    """Move each cut between moments onto the nearest beat (within ``tolerance``
    seconds) by trimming the end of the moment before it. Returns how many moved."""
    from clipping.editor import timeline
    beats = edit_beats(project)
    if not beats:
        return 0
    moved = 0
    for i in range(len(project.segments) - 1):
        end = timeline.layout(project.segments)[i].edit_end - timeline.overlap(project.segments, i + 1)
        near, hit = timeline.snap(end, edit_beats(project), tolerance)
        if hit is None or abs(near - end) < 0.02:
            continue
        seg = project.segments[i]
        delta = near - end
        if seg.length + delta < 0.3:
            continue
        before = seg.length
        if seg.freeze or seg.reaction:
            project.trim_to(i, "out", seg.length + delta)
        else:
            project.trim_to(i, "out", seg.source_out + delta * (seg.speed or 1.0))
        if abs(seg.length - before) > 1e-3:
            moved += 1
    return moved
