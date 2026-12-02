"""
clipping.trends.youtube_popular — what is popular in Kenya, Nigeria and South Africa.

YouTube Data API v3 ``videos.list`` with ``chart=mostPopular`` and a ``regionCode``, overall and for
Gaming (category 20) and Sports (17). Each call costs 1 unit of the free 10,000 a day, so the whole
morning list is 9 units. The key is ``YOUTUBE_API_KEY`` in ``.env`` (or the environment).
"""

from __future__ import annotations

import os
from datetime import datetime, timezone

from clipping.integrations.postiz import ENV_FILE, _env_file_values

URL = "https://www.googleapis.com/youtube/v3/videos"
REGIONS = {"KE": "🇰🇪 Kenya", "NG": "🇳🇬 Nigeria", "ZA": "🇿🇦 South Africa"}
CATEGORIES = {None: "all", "20": "gaming", "17": "sports"}


class TrendError(Exception):
    pass


def api_key(env_file: str = ENV_FILE) -> str:
    key = os.environ.get("YOUTUBE_API_KEY") or _env_file_values(env_file).get("YOUTUBE_API_KEY", "")
    return "" if key.startswith("your-") else key


def _hours_old(published: str, now: datetime) -> float:
    try:
        when = datetime.fromisoformat(published.replace("Z", "+00:00"))
        return max(1.0, (now - when).total_seconds() / 3600)
    except ValueError:
        return 24.0


def fetch(key: str | None = None, get=None, now: datetime | None = None, max_results: int = 25) -> tuple[list[dict], list[str]]:
    """(videos, problems). A region or category YouTube doesn't have a chart for is skipped and noted;
    a wrong key or no quota left stops with TrendError."""
    key = key or api_key()
    if not key:
        raise TrendError("No YouTube API key. Add YOUTUBE_API_KEY to .env (Google Cloud > APIs > YouTube Data API v3 > Credentials).")
    if get is None:
        import requests
        get = requests.get
    now = now or datetime.now(timezone.utc)
    found: dict[str, dict] = {}
    problems: list[str] = []
    for region, flag in REGIONS.items():
        for cat, cat_name in CATEGORIES.items():
            params = {"part": "snippet,statistics", "chart": "mostPopular", "regionCode": region,
                      "maxResults": max_results, "key": key}
            if cat:
                params["videoCategoryId"] = cat
            try:
                r = get(URL, params=params, timeout=15)
            except Exception as e:  # noqa: BLE001 - no internet
                raise TrendError(f"Can't reach YouTube: {e}") from e
            if r.status_code in (400, 403) and "quota" in r.text.lower():
                raise TrendError("The YouTube API quota for today is used up. Try again tomorrow.")
            if r.status_code in (400, 401, 403) and "key" in r.text.lower():
                raise TrendError("YouTube did not accept the API key. Check YOUTUBE_API_KEY.")
            if r.status_code >= 400:
                problems.append(f"{flag} {cat_name}: YouTube answered {r.status_code}.")
                continue
            for item in (r.json().get("items") or []):
                sn, st = item.get("snippet", {}), item.get("statistics", {})
                v = found.setdefault(item["id"], {
                    "id": item["id"], "title": sn.get("title", ""), "creator": sn.get("channelTitle", ""),
                    "views": int(st.get("viewCount") or 0), "published": sn.get("publishedAt", ""),
                    "thumb": ((sn.get("thumbnails") or {}).get("medium") or {}).get("url", ""),
                    "url": f"https://www.youtube.com/watch?v={item['id']}", "regions": [], "categories": [],
                    "source": "popular"})
                if region not in v["regions"]:
                    v["regions"].append(region)
                if cat_name != "all" and cat_name not in v["categories"]:
                    v["categories"].append(cat_name)
    for v in found.values():
        v["per_hour"] = v["views"] / _hours_old(v["published"], now)
    return list(found.values()), problems
