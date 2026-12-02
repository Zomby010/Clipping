"""Quality choices, the yt-dlp format for each, and how big each would be."""

from __future__ import annotations

from dataclasses import dataclass

# AV1 plays badly on a CPU-only laptop (slow to decode in the editor), so it is
# avoided when another codec is offered, as in clipping/engine.py.
NO_AV1 = "[vcodec!*=av01]"
NO_WATERMARK = "[format_note!*=?watermark]"   # "?": formats with no note are kept


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    height: int | None = None   # None = no limit
    audio: str | None = None    # "mp3" | "m4a" for sound only


CHOICES: tuple[Choice, ...] = (
    Choice("best", "Best available"),
    Choice("1080", "1080p", 1080),
    Choice("720", "720p (good for Shorts)", 720),
    Choice("480", "480p (saves data)", 480),
    Choice("mp3", "Sound only (MP3)", audio="mp3"),
    Choice("m4a", "Sound only (M4A)", audio="m4a"),
)
BY_KEY = {c.key: c for c in CHOICES}
DEFAULT = "720"


def choice(key: str) -> Choice:
    return BY_KEY.get(str(key), BY_KEY[DEFAULT])


def selector(key: str, no_watermark: bool = True) -> str:
    """The yt-dlp format string for a choice. Every step has a looser fallback."""
    c = choice(key)
    wm = NO_WATERMARK if no_watermark else ""
    if c.audio:
        return f"bestaudio{wm}/best{wm}/bestaudio/best"
    h = f"[height<=?{c.height}]" if c.height else ""
    return "/".join([
        f"bestvideo{h}{NO_AV1}{wm}+bestaudio",
        f"best{h}{NO_AV1}{wm}",
        f"bestvideo{h}+bestaudio",
        f"best{h}",
        "best",
    ])


# ------------------------------------------------------------------ sizes
def _size(fmt: dict, duration: float | None) -> int | None:
    for k in ("filesize", "filesize_approx"):
        if fmt.get(k):
            return int(fmt[k])
    tbr = fmt.get("tbr") or ((fmt.get("vbr") or 0) + (fmt.get("abr") or 0)) or None
    if tbr and duration:
        return int(tbr * 1000 / 8 * duration)
    return None


def _has_video(f: dict) -> bool:
    return (f.get("vcodec") or "none") != "none" or (bool(f.get("height")) and f.get("vcodec") is None)


def _has_audio(f: dict) -> bool:
    return (f.get("acodec") or "none") != "none"


def _watermarked(f: dict) -> bool:
    return "watermark" in str(f.get("format_note") or "").lower()


def estimate(info: dict, key: str, no_watermark: bool = True) -> dict:
    """
    {"bytes": int | None, "height": int | None} for a choice, worked out from the
    formats the site offers. An estimate: the real file can differ by 10 to 20 %.
    """
    c = choice(key)
    duration = info.get("duration")
    formats = [f for f in info.get("formats") or [] if not (no_watermark and _watermarked(f))]
    formats = [f for f in formats if f.get("protocol") not in ("mhtml",)]
    if not formats:
        return {"bytes": None, "height": info.get("height")}

    audio_only = [f for f in formats if _has_audio(f) and not _has_video(f)]
    best_audio = max(audio_only, key=lambda f: (f.get("abr") or f.get("tbr") or 0), default=None)
    if c.audio:
        pick = best_audio or max((f for f in formats if _has_audio(f)), key=lambda f: f.get("tbr") or 0, default=None)
        if not pick:
            return {"bytes": None, "height": None}
        size = _size(pick, duration)
        if pick is not best_audio and pick.get("abr") and duration:
            size = int(pick["abr"] * 1000 / 8 * duration)
        return {"bytes": size, "height": None}

    videos = [f for f in formats if _has_video(f) and (not c.height or (f.get("height") or 0) <= c.height)]
    if not videos:
        videos = [f for f in formats if _has_video(f)]
    if not videos:
        return {"bytes": None, "height": None}
    prefer = [f for f in videos if "av01" not in str(f.get("vcodec") or "")] or videos
    pick = max(prefer, key=lambda f: ((f.get("height") or 0), f.get("tbr") or 0))
    size = _size(pick, duration)
    if not _has_audio(pick) and best_audio is not None:
        a = _size(best_audio, duration)
        size = (size or 0) + (a or 0) if (size or a) else None
    return {"bytes": size, "height": pick.get("height")}


def human_size(n: int | None) -> str:
    if not n:
        return "size unknown"
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    return f"{max(1, round(n / 1024 ** 2))} MB"


def cost_ksh(n: int | None, price_per_gb: float) -> float | None:
    """What the data costs at your bundle price (KSh per GB)."""
    if not n or not price_per_gb or price_per_gb <= 0:
        return None
    return n / 1024 ** 3 * price_per_gb
