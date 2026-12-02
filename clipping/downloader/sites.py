"""Which site a link is from, and whether downloading it needs you signed in.

``signin`` is what we expect from yt-dlp today:
  "no"         public videos download without signing in
  "sometimes"  most work; some (age-limited, private, members-only) need it
  "yes"        in practice you need to be signed in (cookies from your browser)
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class Site:
    key: str              # folder name and history key
    label: str
    hosts: tuple[str, ...]
    signin: str           # "no" | "sometimes" | "yes"
    note: str = ""
    extractors: tuple[str, ...] = ()   # yt-dlp extractor keys (lower case, prefix match)


SITES: tuple[Site, ...] = (
    Site("youtube", "YouTube", ("youtube.com", "youtu.be", "youtube-nocookie.com"), "sometimes",
         "Age-limited or members-only videos, or a 'confirm you're not a bot' message, need you signed in.",
         ("youtube",)),
    Site("tiktok", "TikTok", ("tiktok.com",), "no", "Usually downloads without the watermark.", ("tiktok",)),
    Site("instagram", "Instagram", ("instagram.com", "instagr.am"), "yes",
         "Without signing in it fails often. Use a spare account if you can.", ("instagram",)),
    Site("facebook", "Facebook", ("facebook.com", "fb.watch", "fb.com"), "sometimes",
         "Public videos and Reels work; groups and friends-only need you signed in.", ("facebook",)),
    Site("x", "X (Twitter)", ("x.com", "twitter.com", "t.co"), "yes",
         "Most posts need you signed in now. Use a spare account if you can.", ("twitter",)),
    Site("snapchat", "Snapchat", ("snapchat.com",), "no", "Spotlight videos.", ("snapchat",)),
    Site("reddit", "Reddit", ("reddit.com", "redd.it"), "no", "Sound is joined in automatically.", ("reddit",)),
    Site("twitch", "Twitch", ("twitch.tv",), "sometimes", "Clips and past streams; subscriber-only ones need you signed in.",
         ("twitch",)),
    Site("kick", "Kick", ("kick.com",), "no",
         "If Kick refuses, install the browser imitation extra: pip install curl_cffi", ("kick",)),
    Site("vimeo", "Vimeo", ("vimeo.com",), "no", "Private videos need their password.", ("vimeo",)),
    Site("dailymotion", "Dailymotion", ("dailymotion.com", "dai.ly"), "no", "", ("dailymotion",)),
)

OTHER = Site("other", "Other site", (), "sometimes", "yt-dlp knows over 1,000 sites; this one is tried automatically.")

SIGNIN_WORDS = {
    "no": "No sign-in needed",
    "sometimes": "Sign-in sometimes needed",
    "yes": "Sign-in needed",
}


def _host(url: str) -> str:
    try:
        host = (urlparse(url.strip()).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def site_for_url(url: str) -> Site:
    host = _host(url)
    for site in SITES:
        if any(host == h or host.endswith("." + h) for h in site.hosts):
            return site
    return OTHER


def site_for_extractor(extractor_key: str | None, url: str = "") -> Site:
    """The site from yt-dlp's extractor name (e.g. 'YoutubeTab', 'TikTok'), else from the link."""
    key = (extractor_key or "").lower()
    for site in SITES:
        if any(key.startswith(e) for e in site.extractors):
            return site
    return site_for_url(url)


def looks_like_link(text: str) -> bool:
    text = text.strip()
    return text.startswith(("http://", "https://")) and bool(_host(text))
