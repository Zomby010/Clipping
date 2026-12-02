"""
clipping.editor.motion — Phase D: motion and effects.

  visual effects  project.overlays type "effect" (shake, glitch, blur, flash,
                  zoom punch), anchored to their moment like sound effects:
                  {"id", "type": "effect", "kind": "shake", "length": 0.6,
                   "strength": 1.0, "segment_id", "src_time", "start", "end"}
  keyframes       Segment.keys: zoom, position (x, y) and volume at points in
                  the moment; in between they change in a straight line.
                  Overlay "opacity_keys" fade a pop-up, arrow, circle or the logo.
  speed ramps     Segment.speed_to (timeline.ramp_steps does the time maths)
  reverse, flip, rotate
  stabilise       Segment.stabilise: ffmpeg's vidstab, two passes. The first
                  pass is worked out once per moment and kept in
                  <edit>/Stabilise/<key>.trf.

Everything becomes ffmpeg filters in the one render pass, so the preview and
the export match.
"""

from __future__ import annotations

import hashlib
import os
import uuid

from clipping.editor import overlays as O

EFFECTS = (("shake", "Shake"), ("glitch", "Glitch"), ("blur", "Blur"), ("flash", "Flash"), ("zoom", "Zoom punch"))
EFFECT_LENGTH = (0.2, 3.0)
REVERSE_MAX = 15.0
FLIPS = (("", "No flip"), ("h", "Left ↔ right"), ("v", "Upside down"), ("hv", "Both"))
ROTATIONS = (0, 90, 180, 270)
KEY_FIELDS = ("zoom", "x", "y", "volume")


def _num(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".") or "0"


# ================================================================ visual effects
def add_effect(project, kind: str, edit_time: float, length: float = 0.6, strength: float = 1.0) -> dict:
    if kind not in dict(EFFECTS):
        raise ValueError(kind)
    seg_id, src_time = O.anchor_at(project, edit_time)
    item = {"id": f"fx_{uuid.uuid4().hex[:8]}", "type": "effect", "kind": kind,
            "length": round(min(EFFECT_LENGTH[1], max(EFFECT_LENGTH[0], float(length))), 2),
            "strength": round(min(2.0, max(0.2, float(strength))), 2),
            "segment_id": seg_id, "src_time": src_time}
    project.overlays.append(item)
    O.refresh(project)
    return item


def effects(project) -> list[dict]:
    return [o for o in project.overlays if o.get("type") == "effect" and o.get("visible", True)]


def effect_filters(project, w: int, h: int) -> list[str]:
    """Filters (each one 'filter' step, joined with commas by the caller) that
    draw every visual effect on the joined picture, inside its own time."""
    steps = []
    for e in effects(project):
        a, b = float(e["start"]), float(e["end"])
        if b - a < 0.05:
            continue
        k = float(e.get("strength", 1.0))
        on = f"between(t,{_num(a)},{_num(b)})"
        kind = e.get("kind")
        if kind == "shake":
            z = 1 + 0.06 * k
            steps.append(f"scale=w='trunc(iw*if({on},{_num(z)},1)/2)*2':h='trunc(ih*if({on},{_num(z)},1)/2)*2':eval=frame")
            steps.append(f"crop=w={w}:h={h}:x='(iw-ow)/2+if({on},sin(t*55)*(iw-ow)/2,0)':"
                         f"y='(ih-oh)/2+if({on},cos(t*43)*(ih-oh)/2,0)'")
        elif kind == "zoom":
            # punches in fast, then eases back out over the effect's length
            peak = 0.25 * k
            zexpr = (f"if({on},1+{_num(peak)}*if(lt(t,{_num(a + 0.08)}),(t-{_num(a)})/0.08,"
                     f"max(0,({_num(b)}-t)/{_num(max(0.05, b - a - 0.08))})),1)")
            steps.append(f"scale=w='trunc(iw*({zexpr})/2)*2':h='trunc(ih*({zexpr})/2)*2':eval=frame")
            steps.append(f"crop=w={w}:h={h}:x='(iw-ow)/2':y='(ih-oh)/2'")
        elif kind == "blur":
            steps.append(f"gblur=sigma={_num(10 * k)}:enable='{on}'")
        elif kind == "glitch":
            shift = max(2, int(0.02 * w * k))
            steps.append(f"rgbashift=rh=-{shift}:bh={shift}:gv={max(1, shift // 3)}:enable='{on}*gt(sin(t*37),-0.3)'")
            steps.append(f"noise=alls={int(30 * k)}:allf=t:enable='{on}*gt(sin(t*53),0.2)'")
        elif kind == "flash":
            steps.append(f"eq=brightness='min(1,{_num(0.85 * k)}*max(0,1-(t-{_num(a)})/{_num(b - a)}))':"
                         f"eval=frame:enable='{on}'")
    return steps


# ================================================================ keyframes
def sorted_keys(seg, field: str) -> list[tuple[float, float]]:
    out = [(float(k["t"]), float(k[field])) for k in (seg.keys or []) if field in k and "t" in k]
    return sorted(out)


def piecewise(points: list[tuple[float, float]], var: str = "t") -> str:
    """An ffmpeg expression that goes through ``points`` in straight lines and
    holds the first and last value outside them."""
    if not points:
        return ""
    if len(points) == 1:
        return _num(points[0][1])
    expr = _num(points[-1][1])
    for (t0, v0), (t1, v1) in reversed(list(zip(points, points[1:]))):
        span = max(1e-3, t1 - t0)
        line = f"({_num(v0)}+({_num(v1 - v0)})*({var}-{_num(t0)})/{_num(span)})"
        expr = f"if(lt({var},{_num(t1)}),{line},{expr})"
    return f"if(lt({var},{_num(points[0][0])}),{_num(points[0][1])},{expr})"


def has_motion_keys(seg) -> bool:
    return any(f in k for k in (seg.keys or []) for f in ("zoom", "x", "y"))


def set_key(seg, t: float, **values) -> dict:
    """Add or change the keyframe at ``t`` seconds into the moment."""
    t = round(min(max(0.0, t), seg.length), 2)
    keys = list(seg.keys or [])
    found = next((k for k in keys if abs(float(k["t"]) - t) < 0.05), None)
    if found is None:
        found = {"t": t}
        keys.append(found)
    for k, v in values.items():
        if k in KEY_FIELDS and v is not None:
            found[k] = round(float(v), 3)
    seg.keys = sorted(keys, key=lambda k: k["t"])
    return found


def delete_key(seg, t: float) -> bool:
    before = len(seg.keys or [])
    seg.keys = [k for k in (seg.keys or []) if abs(float(k["t"]) - t) >= 0.05]
    return len(seg.keys) != before


def opacity_expression(item: dict) -> str:
    """Alpha multiplier for an overlay over its own time (T = seconds since it showed)."""
    pts = sorted((float(k["t"]), min(1.0, max(0.0, float(k["opacity"])))) for k in item.get("opacity_keys") or [])
    return piecewise(pts, "T") if pts else ""


# ================================================================ stabilise
def stab_key(src_path: str, seg) -> str:
    raw = f"{os.path.abspath(src_path)}|{os.path.getmtime(src_path) if os.path.exists(src_path) else 0}|" \
          f"{seg.source_in:.3f}|{seg.source_out:.3f}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def stab_path(project, seg) -> str | None:
    folder = getattr(project, "folder", None)
    src = project.source(seg.source_id)
    if not folder or src is None:
        return None
    return os.path.join(folder, "Stabilise", f"{stab_key(src.path, seg)}.trf")


def stab_detect_command(src_path: str, seg, out_trf: str) -> list[str]:
    from clipping.editor.render import _filter_path
    return ["ffmpeg", "-hide_banner", "-y", "-ss", _num(seg.source_in), "-t", _num(seg.source_out - seg.source_in),
            "-i", src_path, "-vf", f"vidstabdetect=shakiness=6:accuracy=12:result={_filter_path(out_trf)}",
            "-f", "null", "-"]


def ensure_stabilised(project, on_progress=None, cancel=None, log=None) -> list[str]:
    """Work out the first stabilising pass for every moment that needs it.
    Returns warnings (for moments that could not be done)."""
    from clipping.editor import render
    todo = [s for s in project.segments if s.stabilise and not (s.freeze or s.reaction)]
    warnings = []
    for n, seg in enumerate(todo, start=1):
        path = stab_path(project, seg)
        if path is None:
            warnings.append("Save the edit first so the stabilising can be kept.")
            continue
        if os.path.exists(path) and os.path.getsize(path) > 0:
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        src = project.source(seg.source_id)
        tmp = path + ".part"
        cmd = stab_detect_command(src.path, seg, tmp)
        try:
            render.run(cmd, seg.source_out - seg.source_in,
                       (lambda f, n=n: on_progress((n - 1 + f) / len(todo))) if on_progress else None, cancel, log)
        except render.RenderError as e:
            warnings.append(f"Could not steady a moment: {e}")
            continue
        os.replace(tmp, path)
    return warnings


def stab_filter(project, seg) -> str:
    """The second pass (applied when the moment is cut), or "" when not ready."""
    if not seg.stabilise or seg.freeze or seg.reaction:
        return ""
    path = stab_path(project, seg)
    if not path or not os.path.exists(path):
        return ""
    from clipping.editor.render import _filter_path
    return f"vidstabtransform=input={_filter_path(path)}:smoothing=15:zoom=2:optzoom=0,"


def problems(project) -> list[str]:
    out = []
    for i, seg in enumerate(project.segments, start=1):
        if seg.reverse and seg.source_out - seg.source_in > REVERSE_MAX + 0.05:
            out.append(f"Moment {i}: plays backwards only up to {REVERSE_MAX:g} s. Shorten it or untick Reverse.")
        if seg.speed_to is not None and not (0.25 <= seg.speed_to <= 4.0):
            out.append(f"Moment {i}: the ramp's end speed must be between 0.25x and 4x.")
    return out

