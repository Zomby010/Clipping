"""
clipping.editor.frames_strip — Small pictures of a video for the frame strip,
frame-exact times, the best cover frames, and stills saved as PNG or JPG.

Times are snapped to whole frames: frame ``k`` of a video at ``fps`` starts at
``k / fps``. To grab frame ``k`` ffmpeg is asked for the first picture at or after
a quarter frame before it, so rounding never gives the frame next to it.

Pictures for the strip are kept in ``~/.cache/clipping/frames/<video key>/``
(``$CLIPPING_CACHE_DIR`` moves it), so scrolling back is instant.
"""

from __future__ import annotations

import hashlib
import math
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from clipping.editor import media

# Label -> seconds between pictures (None = every frame)
STEPS = (("Every 5 s", 5.0), ("Every second", 1.0), ("Every ½ s", 0.5), ("Every frame", None))
DEFAULT_STEP = "Every second"
THUMB_HEIGHT = 48
FORMATS = ("png", "jpg")


# ================================================================ frame times
def frame_index(seconds: float, fps: float) -> int:
    return max(0, int(round(max(0.0, seconds) * fps + 1e-6)))


def snap(seconds: float, fps: float) -> float:
    """The start of the frame nearest ``seconds``."""
    return round(frame_index(seconds, fps) / fps, 4)


def step_frames(seconds: float, frames: int, fps: float, duration: float | None = None) -> float:
    """``frames`` frames on (or back) from the frame at ``seconds``."""
    k = frame_index(seconds, fps) + frames
    if duration:
        k = min(k, max(0, int(math.floor(duration * fps - 1e-6))))
    return round(max(0, k) / fps, 4)


def grab_time(index: int, fps: float) -> float:
    """The -ss time that gives exactly frame ``index``."""
    return max(0.0, (index - 0.25) / fps)


def step_seconds(label: str, fps: float) -> float:
    value = dict(STEPS).get(label, 1.0)
    return 1.0 / fps if value is None else value


def window(centre: float, step: float, count: int, duration: float, fps: float) -> list[float]:
    """``count`` frame times ``step`` apart around ``centre``, inside the video.
    The frame at ``centre`` is always one of them."""
    count = max(1, count)
    every = max(1, int(round(step * fps)))
    last = max(0, int(math.floor(duration * fps - 1e-6))) if duration else None
    here = frame_index(centre, fps)
    if last is not None:
        here = min(here, last)
    first_on_grid = here - (here // every) * every        # the lowest index on this grid
    lo = max(first_on_grid, here - (count // 2) * every)
    hi = lo + (count - 1) * every
    if last is not None and hi > last:                    # near the end: slide back
        lo = max(first_on_grid, lo - math.ceil((hi - last) / every) * every)
    idx = [lo + i * every for i in range(count)]
    if last is not None:
        idx = [i for i in idx if i <= last]
    return [round(i / fps, 4) for i in idx]


# ================================================================ pictures for the strip
def cache_root() -> str:
    return os.environ.get("CLIPPING_CACHE_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "clipping", "frames")


def video_key(path: str) -> str:
    try:
        st = os.stat(path)
        raw = f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        raw = os.path.abspath(path)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class Thumbs:
    """The strip's pictures of one video."""
    path: str
    fps: float
    height: int = THUMB_HEIGHT
    folder: str = field(default="")

    def __post_init__(self):
        if not self.folder:
            self.folder = os.path.join(cache_root(), video_key(self.path))
        os.makedirs(self.folder, exist_ok=True)

    def file_for(self, seconds: float) -> str:
        return os.path.join(self.folder, f"h{self.height}_{frame_index(seconds, self.fps):08d}.png")

    def have(self, seconds: float) -> bool:
        return os.path.exists(self.file_for(seconds))

    def missing(self, times) -> list[float]:
        return [t for t in times if not self.have(t)]

    def grab(self, times, cancel=None) -> dict[float, str]:
        """Make the pictures that aren't there yet. Frames next to each other are
        made in one ffmpeg run (one decode); the others one by one."""
        todo = sorted({frame_index(t, self.fps) for t in self.missing(times)})
        for run in _runs(todo):
            if cancel is not None and cancel.is_set():
                break
            try:
                if len(run) > 1:
                    self._grab_run(run[0], len(run))
                else:
                    self._grab_one(run[0])
            except (subprocess.SubprocessError, OSError, media.MediaError):
                continue
        return {t: self.file_for(t) for t in times if self.have(t)}

    def _grab_one(self, index: int):
        out = os.path.join(self.folder, f"h{self.height}_{index:08d}.png")
        tmp = out + ".part.png"
        _ffmpeg(["-ss", f"{grab_time(index, self.fps):.4f}", "-i", self.path, "-frames:v", "1",
                 "-vf", f"scale=-2:{self.height}", tmp])
        if os.path.exists(tmp):
            os.replace(tmp, out)

    def _grab_run(self, first: int, count: int):
        with tempfile.TemporaryDirectory(prefix="clip-strip-", dir=self.folder) as tmp:
            _ffmpeg(["-ss", f"{grab_time(first, self.fps):.4f}", "-i", self.path, "-frames:v", str(count),
                     "-vf", f"scale=-2:{self.height}", "-vsync", "0",
                     os.path.join(tmp, "%05d.png")])
            for n in range(count):
                made = os.path.join(tmp, f"{n + 1:05d}.png")
                if os.path.exists(made):
                    os.replace(made, os.path.join(self.folder, f"h{self.height}_{first + n:08d}.png"))


def _runs(indexes: list[int]) -> list[list[int]]:
    runs: list[list[int]] = []
    for i in indexes:
        if runs and i == runs[-1][-1] + 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    return runs


def _ffmpeg(args: list[str], timeout: int = 60):
    media.require_ffmpeg()
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                   capture_output=True, timeout=timeout, check=True)


def clear_cache() -> None:
    shutil.rmtree(cache_root(), ignore_errors=True)


# ================================================================ stills
def save_still(video: str, seconds: float, out_path: str, fps: float) -> str:
    """The exact frame at ``seconds``, full size, as PNG or JPG (from the file name)."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    args = ["-ss", f"{grab_time(frame_index(seconds, fps), fps):.4f}", "-i", video, "-frames:v", "1"]
    if out_path.lower().endswith((".jpg", ".jpeg")):
        args += ["-q:v", "2"]
    _ffmpeg(args + [out_path])
    if not os.path.exists(out_path):
        raise media.MediaError("Could not save that frame.")
    return out_path


def still_name(stem: str, seconds: float, fps: float, fmt: str = "png") -> str:
    """'<stem> 0m41.13s f1234.png' — sorts in time order and says where it came from."""
    m, s = divmod(max(0.0, seconds), 60)
    return f"{stem} {int(m)}m{s:05.2f}s f{frame_index(seconds, fps)}.{fmt}"


def save_stills(video: str, times, folder: str, fps: float, fmt: str = "png", stem: str = "still",
                cancel=None) -> list[str]:
    fmt = fmt if fmt in FORMATS else "png"
    out = []
    for t in times:
        if cancel is not None and cancel.is_set():
            break
        out.append(save_still(video, t, os.path.join(folder, still_name(stem, t, fps, fmt)), fps))
    return out


def every(start: float, end: float, seconds: float, fps: float) -> list[float]:
    """Frame times from ``start`` to ``end`` (inclusive of the start), ``seconds`` apart."""
    seconds = max(1.0 / fps, seconds)
    times, t = [], start
    while t < end - 1e-6:
        times.append(snap(t, fps))
        t += seconds
    return sorted(set(times))


# ================================================================ best cover frames
@dataclass
class Pick:
    time: float
    score: float
    why: list[str]

    def describe(self) -> str:
        return ", ".join(self.why) if self.why else "clear picture"


def _face_detector():
    try:
        import cv2
    except ImportError:
        return None
    det = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
    return None if det.empty() else det


def sample_frames(video: str, start: float, end: float, every_s: float, height: int = 240):
    """(time, grey picture as a numpy array) every ``every_s`` seconds, read in one ffmpeg run."""
    import numpy as np
    media.require_ffmpeg()
    src = media.probe(video)
    if not src.height:
        return
    w = int(round(src.width * height / src.height / 2)) * 2 or height
    span = max(0.0, end - start)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{span:.3f}",
           "-i", video, "-vf", f"fps=1/{every_s},scale={w}:{height}", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = w * height
    n = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if not buf or len(buf) < size:
                break
            yield start + n * every_s, np.frombuffer(buf, dtype=np.uint8).reshape(height, w)
            n += 1
    finally:
        proc.stdout.close()
        proc.wait(timeout=30)


def score_frames(frames) -> list[tuple[float, dict]]:
    """Raw scores per picture: sharpness, face size, movement since the last one, brightness."""
    import numpy as np
    det = _face_detector()
    out, prev = [], None
    for t, grey in frames:
        g = grey.astype(np.float32)
        # sharpness: variance of a simple Laplacian
        lap = (-4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:])
        sharp = float(lap.var())
        face = 0.0
        if det is not None:
            faces = det.detectMultiScale(grey, scaleFactor=1.15, minNeighbors=5, minSize=(20, 20))
            if len(faces):
                face = max(float(fw * fh) for (_x, _y, fw, fh) in faces) / float(grey.size)
        action = float(np.abs(g - prev).mean()) if prev is not None and prev.shape == g.shape else 0.0
        out.append((t, {"sharp": sharp, "face": face, "action": action, "bright": float(g.mean()),
                        "spread": float(g.std())}))
        prev = g
    return out


def rank(scored: list[tuple[float, dict]], count: int = 3, min_gap: float = 1.5) -> list[Pick]:
    """The ``count`` best pictures, at least ``min_gap`` seconds apart.
    Sharp counts most, then a face, then action; dark, washed-out or flat pictures lose."""
    if not scored:
        return []
    top = {k: max(s[k] for _, s in scored) or 1.0 for k in ("sharp", "face", "action")}
    picks = []
    for t, s in scored:
        sharp, face, action = (s["sharp"] / top["sharp"], s["face"] / top["face"], s["action"] / top["action"])
        score = 0.45 * math.sqrt(sharp) + 0.35 * min(1.0, face * 1.5) + 0.20 * math.sqrt(action)
        if s["bright"] < 35 or s["bright"] > 225 or s["spread"] < 12:
            score *= 0.3
        why = []
        if sharp >= 0.6:
            why.append("sharp")
        if s["face"] > 0:
            why.append("a face" if face < 0.5 else "a big face")
        if action >= 0.5:
            why.append("action")
        picks.append(Pick(round(t, 3), round(score, 4), why))
    picks.sort(key=lambda p: -p.score)
    chosen: list[Pick] = []
    for p in picks:
        if all(abs(p.time - c.time) >= min_gap for c in chosen):
            chosen.append(p)
        if len(chosen) == count:
            break
    return chosen


def best_frames(video: str, start: float = 0.0, end: float | None = None, count: int = 3,
                every_s: float = 0.5, fps: float | None = None, cancel=None) -> list[Pick]:
    """The best-looking frames for a cover: sharp, with a face, with something happening."""
    src = media.probe(video)
    end = src.duration if end is None else min(end, src.duration)
    fps = fps or src.fps or 30.0
    frames = sample_frames(video, start, max(start, end - 0.05), every_s)
    scored = []
    for item in score_frames(frames):
        if cancel is not None and cancel.is_set():
            break
        scored.append(item)
    span = max(0.0, end - start)
    picks = rank(scored, count, min_gap=min(1.5, span / (count + 1)) if span else 0.0)
    for p in picks:
        p.time = snap(p.time, fps)
    return picks
