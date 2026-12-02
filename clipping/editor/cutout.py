"""
clipping.editor.cutout — Phase E: green screen and background removal for
reactions laid over your video (full screen or in a corner).

  green screen        item["key"] = {"colour": "00ff00", "similarity": 0.3}
                      ffmpeg's chromakey makes that colour see-through
  background removal  item["cutout"] = True: Google's free MediaPipe selfie
                      model (mediapipe is already installed; the 250 KB model is
                      downloaded once into assets/models/, which git ignores)
                      finds the person in every frame. The result is a black and
                      white mask video kept in <edit>/Cutouts/, made once per clip.

The person is laid over the video with that mask in the same ffmpeg pass, so
preview and export match. Edges are softer and rougher than a green screen,
and it is slow on a CPU (about a frame every 20-40 ms at the mask's size).
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import urllib.request

from clipping.editor import overlays as O

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/"
             "float16/latest/selfie_segmenter.tflite")
MODEL_PATH = os.path.join(O.ASSETS_DIR, "models", "selfie_segmenter.tflite")
MASK_W = 256          # the person is found on a small picture; the mask is scaled up when used
FPS = 30
MAX_SECONDS = 10.0


def _hex(colour: str) -> str:
    value = str(colour or "").lstrip("#")
    return value.upper() if re.fullmatch(r"[0-9a-fA-F]{6}", value) else "00FF00"


def chromakey_filter(item: dict) -> str:
    key = item.get("key") or {}
    if not key:
        return ""
    sim = min(0.8, max(0.05, float(key.get("similarity", 0.3))))
    blend = min(0.5, max(0.0, float(key.get("blend", 0.08))))
    return f"chromakey=0x{_hex(key.get('colour'))}:{sim:.3f}:{blend:.3f}"


# ================================================================ background removal
def mask_key(item: dict) -> str:
    path = item.get("path", "")
    stamp = os.path.getmtime(path) if os.path.exists(path) else 0
    length = round(float(item.get("length", 1.2)), 2)
    return hashlib.sha1(f"{os.path.abspath(path)}|{stamp}|{length}".encode()).hexdigest()[:16]


def mask_path(project, item: dict) -> str | None:
    folder = getattr(project, "folder", None)
    if not folder:
        return None
    return os.path.join(folder, "Cutouts", f"{mask_key(item)}.mp4")


def ready_mask(project, item: dict) -> str | None:
    """The mask video for this reaction if it was worked out, else None."""
    if not item.get("cutout"):
        return None
    path = mask_path(project, item)
    return path if path and os.path.exists(path) and os.path.getsize(path) > 0 else None


def model_ready() -> bool:
    return os.path.exists(MODEL_PATH) and os.path.getsize(MODEL_PATH) > 10_000


def download_model(path: str = MODEL_PATH, url: str = MODEL_URL) -> str:
    """Fetch the free selfie model once (about 250 KB)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "clip-editor"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        f.write(r.read())
    if os.path.getsize(tmp) < 10_000:
        os.unlink(tmp)
        raise RuntimeError("The background model did not download properly.")
    os.replace(tmp, path)
    return path


def _segmenter():
    from mediapipe.tasks.python.core.base_options import BaseOptions
    from mediapipe.tasks.python.vision import ImageSegmenter, ImageSegmenterOptions
    from mediapipe.tasks.python.vision.core.vision_task_running_mode import VisionTaskRunningMode
    opts = ImageSegmenterOptions(base_options=BaseOptions(model_asset_path=MODEL_PATH),
                                 running_mode=VisionTaskRunningMode.VIDEO, output_confidence_masks=True)
    return ImageSegmenter.create_from_options(opts)


def make_mask(src_path: str, seconds: float, out_mp4: str, on_progress=None, cancel=None) -> str:
    """A black (background) and white (person) video, FPS frames a second."""
    import mediapipe as mp
    import numpy as np
    from clipping.editor import reactions
    seconds = min(MAX_SECONDS, max(0.2, float(seconds)))
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", src_path], capture_output=True, text=True)
    try:
        sw, sh = (int(v) for v in probe.stdout.strip().split(",")[:2])
    except ValueError:
        sw, sh = 9, 16
    mw = MASK_W
    mh = max(2, int(mw * sh / max(1, sw)) // 2 * 2)
    args = reactions.input_args(src_path, seconds, FPS)
    reader = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", *args, "-vf",
                               f"fps={FPS},scale={mw}:{mh}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                              stdout=subprocess.PIPE)
    tmp = out_mp4 + ".part.mp4"
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    writer = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
                               "-pix_fmt", "gray", "-s", f"{mw}x{mh}", "-r", str(FPS), "-i", "-",
                               "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p", tmp],
                              stdin=subprocess.PIPE)
    total = int(seconds * FPS)
    n = 0
    try:
        with _segmenter() as seg:
            while True:
                if cancel is not None and cancel.is_set():
                    raise RuntimeError("Stopped.")
                raw = reader.stdout.read(mw * mh * 3)
                if len(raw) < mw * mh * 3:
                    break
                frame = np.frombuffer(raw, dtype=np.uint8).reshape(mh, mw, 3)
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(frame))
                result = seg.segment_for_video(image, int(n * 1000 / FPS))
                conf = result.confidence_masks[0].numpy_view()
                mask = np.clip((conf.reshape(mh, mw) - 0.2) / 0.3, 0, 1)    # a soft edge
                writer.stdin.write((mask * 255).astype(np.uint8).tobytes())
                n += 1
                if on_progress and total:
                    on_progress(min(1.0, n / total))
    finally:
        reader.stdout.close()
        reader.wait()
        writer.stdin.close()
        writer.wait()
    if n == 0 or writer.returncode != 0:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise RuntimeError("Could not find the person in that reaction.")
    os.replace(tmp, out_mp4)
    return out_mp4


def ensure_masks(project, on_progress=None, cancel=None) -> list[str]:
    """Work out the masks still missing. Returns warnings."""
    todo = [o for o in project.overlays if o.get("type") == "reaction" and o.get("cutout")
            and not o.get("key") and not ready_mask(project, o)]
    if not todo:
        return []
    if not model_ready():
        return ["Background removal needs its model: press Remove background on the Reactions tab."]
    warnings = []
    for n, o in enumerate(todo):
        path = mask_path(project, o)
        if path is None:
            warnings.append("Save the edit first so the background removal can be kept.")
            continue
        try:
            make_mask(o["path"], float(o.get("length", 1.2)), path,
                      (lambda f, n=n: on_progress((n + f) / len(todo))) if on_progress else None, cancel)
        except Exception as e:
            warnings.append(f"Background removal failed: {e}")
    return warnings
