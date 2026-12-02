"""The preview card: what a link is, before any video is downloaded.

Only the page details are fetched (a second or two); sizes are estimates from
the formats the site offers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from clipping.downloader import formats, sites


class ProbeError(Exception):
    """The link could not be read; the message is in plain words."""


class _QuietLog:
    """yt-dlp prints its errors even when quiet; we show our own plain words instead."""

    def debug(self, msg):
        pass

    info = warning = debug

    def error(self, msg):
        pass


def base_options(cookies_browser: str = "", speed_limit: str = "") -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _QuietLog(),
        # YouTube: the JavaScript helper and player choice clipping/engine.py uses.
        "remote_components": ["ejs:github"],
        "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
        "retries": 5,
        "fragment_retries": 5,
        "continuedl": True,
    }
    if cookies_browser:
        from clipping.downloader.signin import cookie_option
        opts["cookiesfrombrowser"] = cookie_option(cookies_browser)
    rate = parse_speed(speed_limit)
    if rate:
        opts["ratelimit"] = rate
    return opts


def parse_speed(text: str | None) -> int | None:
    """'1M', '500K', '1.5 MB/s' -> bytes a second. Empty or 0 -> no limit."""
    text = str(text or "").strip().upper().replace("/S", "").replace("B", "").replace(" ", "")
    if not text:
        return None
    mult = 1
    if text[-1] in "KMG":
        mult = {"K": 1024, "M": 1024 ** 2, "G": 1024 ** 3}[text[-1]]
        text = text[:-1]
    try:
        value = float(text) * mult
    except ValueError:
        return None
    return int(value) if value > 0 else None


@dataclass
class Probe:
    url: str
    info: dict
    site: sites.Site
    sizes: dict = field(default_factory=dict)     # choice key -> {"bytes", "height"}

    @property
    def is_list(self) -> bool:
        return self.info.get("_type") in ("playlist", "multi_video") or "entries" in self.info

    @property
    def entries(self) -> list[dict]:
        return [e for e in (self.info.get("entries") or []) if e]

    @property
    def video_id(self) -> str:
        return str(self.info.get("id") or self.url)

    @property
    def title(self) -> str:
        return str(self.info.get("title") or self.info.get("id") or "Untitled")

    @property
    def creator(self) -> str:
        from clipping.downloader.paths import creator_of
        return creator_of(self.info)

    @property
    def duration(self) -> float | None:
        d = self.info.get("duration")
        return float(d) if d else None

    @property
    def views(self) -> int | None:
        v = self.info.get("view_count")
        return int(v) if v else None

    @property
    def upload_day(self) -> str:
        from clipping.downloader.paths import date_of
        return date_of(self.info) if (self.info.get("upload_date") or self.info.get("timestamp")) else ""

    @property
    def thumbnail(self) -> str:
        if self.info.get("thumbnail"):
            return str(self.info["thumbnail"])
        thumbs = [t for t in self.info.get("thumbnails") or [] if t.get("url")]
        return str(thumbs[-1]["url"]) if thumbs else ""

    @property
    def subtitle_langs(self) -> list[str]:
        return sorted((self.info.get("subtitles") or {}).keys())

    @property
    def auto_subtitle_langs(self) -> list[str]:
        return sorted((self.info.get("automatic_captions") or {}).keys())

    @property
    def has_watermark_choice(self) -> bool:
        return any("watermark" in str(f.get("format_note") or "").lower() for f in self.info.get("formats") or [])


def describe_error(err: Exception, site: sites.Site) -> str:
    text = str(err)
    low = text.lower()
    if "sign in" in low or "login" in low or "log in" in low or "cookies" in low or "not a bot" in low:
        return (f"{site.label} wants you signed in for this video. In Settings, pick the browser where you are "
                f"logged in to {site.label}, then try again.")
    if "private" in low:
        return "This video is private."
    if "unsupported url" in low:
        return "This link is not a video page yt-dlp knows. Check the link."
    if "unable to download" in low or "timed out" in low or "network" in low or "getaddrinfo" in low:
        return "Could not reach the site. Check the internet connection and try again."
    first = text.replace("ERROR: ", "").strip().splitlines()[0] if text.strip() else type(err).__name__
    return f"Could not read this link: {first}"


def probe(url: str, cookies_browser: str = "", ydl_class=None) -> Probe:
    """Read a link's details. Playlists and channels are listed, not expanded."""
    if ydl_class is None:
        from yt_dlp import YoutubeDL as ydl_class
    url = url.strip()
    site = sites.site_for_url(url)
    opts = base_options(cookies_browser)
    opts.update({"skip_download": True, "extract_flat": "in_playlist"})
    try:
        with ydl_class(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            info = ydl.sanitize_info(info) if hasattr(ydl, "sanitize_info") else info
    except Exception as e:   # yt-dlp raises many kinds
        raise ProbeError(describe_error(e, site)) from e
    if not info:
        raise ProbeError("Nothing was found at this link.")
    site = sites.site_for_extractor(info.get("extractor_key") or info.get("ie_key"), url)
    p = Probe(url=url, info=info, site=site)
    if not p.is_list:
        p.sizes = {c.key: formats.estimate(info, c.key) for c in formats.CHOICES}
    return p
