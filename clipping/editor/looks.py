"""
clipping.editor.looks — Phase B: colour and filters for a moment.

A moment's ``look`` is a small dict; an empty one means "as filmed" and adds
no filter at all, so older edits render exactly as before.

    {"brightness": 0.05, "contrast": 1.1, "saturation": 1.3, "warmth": 0.4, "preset": "Vivid"}

brightness  -1 .. 1   (0 = as filmed)          ffmpeg eq
contrast     0 .. 2   (1 = as filmed)          ffmpeg eq
saturation   0 .. 3   (1 = as filmed, 0 = black and white)
warmth      -1 .. 1   (0 = as filmed, + = warmer / orange, − = cooler / blue)
                                               ffmpeg colortemperature
"""

from __future__ import annotations

NEUTRAL = {"brightness": 0.0, "contrast": 1.0, "saturation": 1.0, "warmth": 0.0}
RANGES = {"brightness": (-0.5, 0.5), "contrast": (0.5, 1.8), "saturation": (0.0, 2.5), "warmth": (-1.0, 1.0)}
PRESETS = {
    "As filmed": {},
    "Vivid": {"contrast": 1.12, "saturation": 1.45},
    "Warm": {"warmth": 0.5, "saturation": 1.1},
    "Cool": {"warmth": -0.5},
    "Black and white": {"saturation": 0.0, "contrast": 1.15},
    "Faded": {"contrast": 0.85, "brightness": 0.04, "saturation": 0.75},
    "Punchy": {"contrast": 1.25, "saturation": 1.2, "brightness": -0.02},
}
# ffmpeg's colortemperature: 6500 K is neutral; lower looks warmer here, higher cooler.
NEUTRAL_K = 6500
WARMTH_K = 3000


def _num(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".") or "0"


def clean(look: dict | None) -> dict:
    """Only the settings that differ from "as filmed", kept inside their ranges."""
    out = {}
    for key, neutral in NEUTRAL.items():
        try:
            value = float((look or {}).get(key, neutral))
        except (TypeError, ValueError):
            continue
        lo, hi = RANGES[key]
        value = round(min(hi, max(lo, value)), 3)
        if abs(value - neutral) > 1e-3:
            out[key] = value
    preset = (look or {}).get("preset")
    if out and preset in PRESETS:
        out["preset"] = preset
    return out


def from_preset(name: str) -> dict:
    return clean(dict(PRESETS.get(name, {}), preset=name))


def value(look: dict | None, key: str) -> float:
    return float((look or {}).get(key, NEUTRAL[key]))


def filter_chain(look: dict | None) -> str:
    """ffmpeg filters for this look, ending in a comma, or "" for "as filmed"."""
    look = clean(look)
    if not look:
        return ""
    steps = []
    b, c, s = value(look, "brightness"), value(look, "contrast"), value(look, "saturation")
    if any(k in look for k in ("brightness", "contrast", "saturation")):
        steps.append(f"eq=brightness={_num(b)}:contrast={_num(c)}:saturation={_num(s)}")
    if "warmth" in look:
        kelvin = int(NEUTRAL_K - value(look, "warmth") * WARMTH_K)
        steps.append(f"colortemperature=temperature={kelvin}")
    return ",".join(steps) + ","


def describe(look: dict | None) -> str:
    look = clean(look)
    if not look:
        return "As filmed"
    if look.get("preset"):
        return look["preset"]
    return ", ".join(f"{k} {look[k]:+g}" if k in ("brightness", "warmth") else f"{k} {look[k]:g}x"
                     for k in NEUTRAL if k in look)
