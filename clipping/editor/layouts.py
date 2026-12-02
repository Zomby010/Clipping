"""
clipping.editor.layouts — How the finished Short is laid out (upgrade phase 5).

Per moment (``Framing.mode``):
  split   two boxes from the video stacked: the gameplay (main box) and the
          streamer's face (face box). The main part takes ``split_share`` of the height.
  pip     the gameplay fills the frame, the face box sits small in a corner.
Boxes are fractions of the video picture: [x, y, w, h], 0..1. They are kept per
creator in the editor's settings, because a streamer's camera stays in one corner.

Per edit (``Project.frame``):
  title bar   a band at the top or bottom with the hook, "Part N" or your own words,
              in the channel's colours (the hook is then not shown again on its own)
  border      a thin frame in the channel's colour round the whole video
Channel looks: Kids soft and rounded colours, Sports a score-bar style, GTA 6 dark
and cinematic. They work with every shape (9:16, 1:1, 4:5, 16:9).
"""

from __future__ import annotations

import os
import re

PIP_CORNERS = ("top-left", "top-right", "bottom-left", "bottom-right")
DEFAULT_MAIN = [0.0, 0.0, 1.0, 1.0]
DEFAULT_FACE = [0.68, 0.62, 0.3, 0.34]       # a webcam in the lower right, the usual spot
TITLE_MODES = ("off", "hook", "part", "text")

# Channel frame looks. Colours are RRGGBB.
FRAME_STYLES = {
    "Kids": {"bar": "FF922B", "bar_text": "FFFFFF", "accent": "FCC419", "border": "FCC419", "border_px": 14,
             "font": "Fredoka", "rounded": True},
    "Sports": {"bar": "0B3D1F", "bar_text": "FFFFFF", "accent": "FFE600", "border": "2B8A3E", "border_px": 10,
               "font": "Anton", "rounded": False},
    "GTA 6": {"bar": "0B0B10", "bar_text": "E599F7", "accent": "9C36B5", "border": "9C36B5", "border_px": 8,
              "font": "Anton", "rounded": False},
    "Other": {"bar": "1D2330", "bar_text": "FFFFFF", "accent": "E8590C", "border": "E8590C", "border_px": 8,
              "font": "Anton", "rounded": False},
}


def _even(n: float) -> int:
    n = int(round(n))
    return max(2, n - (n % 2))


def clean_box(box, fallback=None) -> list[float]:
    """A box inside the picture, at least 5 % each way."""
    try:
        x, y, w, h = (float(v) for v in box)
    except (TypeError, ValueError):
        return list(fallback or DEFAULT_MAIN)
    w, h = min(1.0, max(0.05, w)), min(1.0, max(0.05, h))
    x, y = min(max(0.0, x), 1.0 - w), min(max(0.0, y), 1.0 - h)
    return [round(x, 4), round(y, 4), round(w, 4), round(h, 4)]


def box_px(box, sw: int, sh: int) -> tuple[int, int, int, int]:
    """(w, h, x, y) in pixels, even, inside the picture."""
    x, y, w, h = clean_box(box)
    pw, ph = min(_even(w * sw), sw - sw % 2), min(_even(h * sh), sh - sh % 2)
    px = min(_even(x * sw) if x > 0 else 0, sw - pw)
    py = min(_even(y * sh) if y > 0 else 0, sh - ph)
    return pw, ph, max(0, px), max(0, py)


def fill(aw: int, ah: int) -> str:
    """Scale to cover aw x ah and cut the rest (no stretching)."""
    return f"scale={aw}:{ah}:force_original_aspect_ratio=increase,crop={aw}:{ah}"


def split_heights(H: int, share: float) -> tuple[int, int]:
    main = _even(H * min(0.8, max(0.3, float(share or 0.62))))
    return main, H - main


def split_filter(fr, sw: int, sh: int, W: int, H: int, head: str, tail: str, tag: str) -> str:
    """Gameplay and face stacked into W x H."""
    mh, fh = split_heights(H, getattr(fr, "split_share", 0.62))
    mw_, mh_, mx, my = box_px(fr.main_box or DEFAULT_MAIN, sw, sh)
    fw_, fh_, fx, fy = box_px(fr.face_box or DEFAULT_FACE, sw, sh)
    main = f"[lm_{tag}]crop={mw_}:{mh_}:{mx}:{my},{fill(W, mh)}[lms_{tag}]"
    face = f"[lf_{tag}]crop={fw_}:{fh_}:{fx}:{fy},{fill(W, fh)}[lfs_{tag}]"
    order = f"[lfs_{tag}][lms_{tag}]" if getattr(fr, "face_on_top", False) else f"[lms_{tag}][lfs_{tag}]"
    return f"{head},split=2[lm_{tag}][lf_{tag}];{main};{face};{order}vstack=inputs=2,{tail}"


def pip_size(fr, W: int, H: int, sw: int, sh: int) -> tuple[int, int]:
    fw_, fh_, _x, _y = box_px(fr.face_box or DEFAULT_FACE, sw, sh)
    pw = _even(W * min(0.6, max(0.15, float(getattr(fr, "pip_size", 0.34) or 0.34))))
    ph = _even(pw * fh_ / max(1, fw_))
    if ph > H * 0.45:
        ph = _even(H * 0.45)
        pw = _even(ph * fw_ / max(1, fh_))
    return pw, ph


def pip_xy(corner: str, W: int, H: int, pw: int, ph: int) -> tuple[int, int]:
    m = _even(min(W, H) * 0.04)
    top = int(H * 0.16)                 # clear of the platform top bar and a title bar
    bottom = H - ph - int(H * 0.22)     # clear of the caption and buttons area on tall videos
    if H <= W:                          # wide or square: plain margins
        top, bottom = m, H - ph - m
    x = m if "left" in corner else W - pw - m
    y = top if corner.startswith("top") else bottom
    return x, max(0, y)


def pip_filter(fr, sw: int, sh: int, W: int, H: int, head: str, tail: str, tag: str, main_crop: str) -> str:
    """The main picture fills W x H, the face box sits in a corner with a thin white edge.
    ``main_crop`` is the usual crop for the main picture (used when no main box is set)."""
    pw, ph = pip_size(fr, W, H, sw, sh)
    fw_, fh_, fx, fy = box_px(fr.face_box or DEFAULT_FACE, sw, sh)
    edge = max(2, _even(W * 0.006))
    corner = fr.pip_corner if getattr(fr, "pip_corner", "") in PIP_CORNERS else "bottom-right"
    x, y = pip_xy(corner, W, H, pw + 2 * edge, ph + 2 * edge)
    if fr.main_box:
        mw_, mh_, mx, my = box_px(fr.main_box, sw, sh)
        main = f"crop={mw_}:{mh_}:{mx}:{my},{fill(W, H)}"
    else:
        main = main_crop
    return (f"{head},split=2[pm_{tag}][pf_{tag}];"
            f"[pm_{tag}]{main}[pms_{tag}];"
            f"[pf_{tag}]crop={fw_}:{fh_}:{fx}:{fy},{fill(pw, ph)},"
            f"pad={pw + 2 * edge}:{ph + 2 * edge}:{edge}:{edge}:color=white[pfs_{tag}];"
            f"[pms_{tag}][pfs_{tag}]overlay={x}:{y},{tail}")


# ================================================================ face box
def find_face_box(path: str, start: float, end: float, samples: int = 8) -> list[float] | None:
    """A box round the biggest face found in the moment, with room for the
    head and shoulders, as fractions. None when no face is found."""
    try:
        import cv2
    except ImportError:
        return None
    det = cv2.CascadeClassifier(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
    if det.empty():
        return None
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return None
    found = []
    try:
        span = max(0.1, end - start)
        for i in range(samples):
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + span * (i + 0.5) / samples) * 1000)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            h, w = frame.shape[:2]
            scale = 480 / h if h > 480 else 1.0
            small = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale != 1.0 else frame
            grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            sh_, sw_ = grey.shape[:2]
            for (x, y, fw, fh) in det.detectMultiScale(grey, scaleFactor=1.12, minNeighbors=5, minSize=(20, 20)):
                found.append((fw * fh, x / sw_, y / sh_, fw / sw_, fh / sh_))
    finally:
        cap.release()
    if not found:
        return None
    found.sort(reverse=True)
    _a, x, y, w, h = found[len(found) // 2] if len(found) > 2 else found[0]   # a typical one, not a fluke
    cx, cy = x + w / 2, y + h / 2
    bw, bh = w * 2.6, h * 2.4                       # head and shoulders
    return clean_box([cx - bw / 2, cy - bh * 0.42, bw, bh])


def creator_key(source) -> str:
    """Whose video it is (from the Downloader's note), else the file's name."""
    note = os.path.splitext(getattr(source, "path", "") or "")[0] + ".clipping.json"
    try:
        import json
        with open(note, encoding="utf-8") as f:
            data = json.load(f)
        creator = (data.get("creator") or data.get("uploader") or "").strip()
        if creator:
            return creator
    except (OSError, ValueError, AttributeError):
        pass
    return getattr(source, "name", "") or ""


# ================================================================ title bar and border
def frame_look(project) -> dict:
    """The channel's frame look with this edit's choices on top."""
    base = dict(FRAME_STYLES.get(project.channel, FRAME_STYLES["Other"]))
    own = project.frame if isinstance(getattr(project, "frame", None), dict) else {}
    for key, own_key in (("bar", "bar"), ("bar_text", "bar_text"), ("accent", "accent"),
                         ("border", "border_colour")):        # "border" itself is the on/off tick
        value = str(own.get(own_key) or "").lstrip("#")
        if re.fullmatch(r"[0-9a-fA-F]{6}", value):
            base[key] = value.upper()
    from clipping.editor.styles import FONTS
    if own.get("font") in FONTS:                               # phase 5b: the brand kit's font
        base["font"] = own["font"]
    base.update({
        "title": own.get("title") if own.get("title") in TITLE_MODES else "off",
        "text": str(own.get("text") or ""),
        "part": int(own.get("part") or 1),
        "place": "bottom" if own.get("place") == "bottom" else "top",
        "show_border": bool(own.get("border")),
    })
    return base


def title_text(project) -> str:
    look = frame_look(project)
    if look["title"] == "hook":
        from clipping.editor.text_layers import split_emoji
        return split_emoji((project.hook or {}).get("text", ""))[0].strip()
    if look["title"] == "part":
        return f"Part {look['part']}"
    if look["title"] == "text":
        return look["text"].strip()
    return ""


def bar_height(W: int, H: int) -> int:
    return _even(min(W, H) * 0.15 if H > W else H * 0.12)


def bar_box(project, W: int, H: int) -> tuple[int, int, int, int] | None:
    """(x, y, w, h) of the title bar, or None without one."""
    if not title_text(project):
        return None
    bh = bar_height(W, H)
    look = frame_look(project)
    if H > W:   # tall: below the platform's top bar / above the buttons area
        y = int(H * 0.06) if look["place"] == "top" else H - bh - int(H * 0.25)
    else:
        y = 0 if look["place"] == "top" else H - bh
    return 0, y, W, bh


def frame_filters(project, W: int, H: int) -> list[str]:
    """drawbox steps for the title bar band and the border."""
    look = frame_look(project)
    out = []
    box = bar_box(project, W, H)
    if box:
        x, y, w, h = box
        out.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=0x{look['bar']}@0.92:t=fill")
        line = max(2, _even(h * 0.06))
        edge_y = y + h - line if look["place"] == "top" else y
        out.append(f"drawbox=x={x}:y={edge_y}:w={w}:h={line}:color=0x{look['accent']}:t=fill")
    if look["show_border"]:
        px = max(2, _even(look["border_px"] * min(W, H) / 1080))
        out.append(f"drawbox=x=0:y=0:w={W}:h={H}:color=0x{look['border']}:t={px}")
    return out


def hides_hook(project) -> bool:
    """The hook is shown in the title bar, so not again on its own."""
    return frame_look(project)["title"] == "hook" and bool(title_text(project))


def fingerprint_data(project) -> dict:
    return {"frame": frame_look(project), "title": title_text(project)}
