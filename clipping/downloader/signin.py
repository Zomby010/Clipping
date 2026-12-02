"""Signing in to sites through your browser's cookies.

yt-dlp reads the cookies of a browser you are logged in to (Firefox works best on
Ubuntu; the Snap and Flatpak versions are found too). ``check`` tells you, per
site, whether you look logged in there, without visiting any site. Your cookies
never leave this computer.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

# Cookie names that mean "logged in" on each site.
LOGIN_COOKIES = {
    "youtube": (("youtube.com", ("SAPISID", "__Secure-3PSID", "LOGIN_INFO")),),
    "instagram": (("instagram.com", ("sessionid",)),),
    "x": (("x.com", ("auth_token",)), ("twitter.com", ("auth_token",))),
    "facebook": (("facebook.com", ("c_user",)),),
    "tiktok": (("tiktok.com", ("sessionid", "sid_tt")),),
    "twitch": (("twitch.tv", ("auth-token",)),),
    "reddit": (("reddit.com", ("reddit_session", "token_v2")),),
    "vimeo": (("vimeo.com", ("vimeo",)),),
}

# Where each browser keeps its profile on Linux (Snap/Flatpak included). Firefox's
# places are also known to yt-dlp; Chromium's Snap place is passed as a profile path.
BROWSER_DIRS = {
    "firefox": ("~/.mozilla/firefox", "~/.config/mozilla/firefox", "~/snap/firefox/common/.mozilla/firefox",
                "~/.var/app/org.mozilla.firefox/.mozilla/firefox"),
    "chrome": ("~/.config/google-chrome",),
    "chromium": ("~/.config/chromium", "~/snap/chromium/common/chromium"),
    "brave": ("~/.config/BraveSoftware/Brave-Browser", "~/snap/brave/current/.config/BraveSoftware/Brave-Browser"),
    "edge": ("~/.config/microsoft-edge",),
    "opera": ("~/.config/opera",),
    "vivaldi": ("~/.config/vivaldi",),
}


def installed_browsers(home: str | None = None) -> list[str]:
    """Browsers that have a profile on this computer, Firefox first."""
    out = []
    for name, dirs in BROWSER_DIRS.items():
        for d in dirs:
            path = os.path.expanduser(d) if home is None else os.path.join(home, d[2:])
            if os.path.isdir(path):
                out.append(name)
                break
    return out


def profile_for(browser: str, home: str | None = None) -> str | None:
    """A profile path yt-dlp would not find by itself (Snap Chromium/Brave), else None."""
    for d in BROWSER_DIRS.get(browser, ())[1:]:
        if "snap" not in d or browser == "firefox":
            continue
        path = os.path.expanduser(d) if home is None else os.path.join(home, d[2:])
        if os.path.isdir(path):
            return path
    return None


def cookie_option(browser: str) -> tuple | None:
    """The value for yt-dlp's ``cookiesfrombrowser``."""
    if not browser:
        return None
    return (browser, profile_for(browser), None, None)


@dataclass
class SiteLogin:
    site: str
    logged_in: bool
    cookies: int


class _Quiet:
    def debug(self, *a, **k):
        pass

    info = warning = error = debug


def check(browser: str, jar=None) -> list[SiteLogin]:
    """Whether you look logged in to each site in this browser. ``jar`` is for tests."""
    if jar is None:
        from yt_dlp.cookies import YDLLogger, extract_cookies_from_browser
        opt = cookie_option(browser)
        try:
            jar = extract_cookies_from_browser(opt[0], opt[1], logger=YDLLogger(None))
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"Could not read {browser}'s cookies: {e}. Close {browser} and try again.") from e
    found: dict[str, set[str]] = {}
    counts: dict[str, int] = {}
    for c in jar:
        dom = (getattr(c, "domain", "") or "").lstrip(".").lower()
        for site, rules in LOGIN_COOKIES.items():
            for host, _names in rules:
                if dom == host or dom.endswith("." + host):
                    counts[site] = counts.get(site, 0) + 1
                    found.setdefault(site, set()).add(c.name)
    out = []
    for site, rules in LOGIN_COOKIES.items():
        names = found.get(site, set())
        ok = any(n in names for _h, wanted in rules for n in wanted)
        out.append(SiteLogin(site, ok, counts.get(site, 0)))
    return out
