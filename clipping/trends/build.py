"""clipping.trends.build — make the morning list: popular videos, new uploads from your sources, rising searches, Claude's top 10."""

from __future__ import annotations

from datetime import datetime

from clipping.trends import pick, sources_watch, store, youtube_popular


def rising_searches(fetch=None) -> tuple[list[str], str]:
    """(searches, note). Optional: pytrends is unofficial and breaks often."""
    try:
        if fetch is None:
            from pytrends.request import TrendReq
            fetch = lambda: list(TrendReq(hl="en-US", tz=-180).trending_searches(pn="kenya")[0])[:10]  # noqa: E731
        return list(fetch()), ""
    except Exception:  # noqa: BLE001
        return [], "Rising searches not available today."


def build(key: str | None = None, get=None, extract=None, settings=None, asker=None, rising=None, sources=None,
          now: datetime | None = None) -> dict:
    """Make and keep today's list. Never raises for a part that fails: it is named in ``problems``."""
    problems: list[str] = []
    videos: list[dict] = []
    try:
        pop, p = youtube_popular.fetch(key, get)
        videos += pop
        problems += p
    except youtube_popular.TrendError as e:
        problems.append(str(e))
    try:
        new, p = sources_watch.new_uploads(sources, extract)
        have = {v["id"] for v in videos}
        videos += [v for v in new if v["id"] not in have]
        problems += p
    except Exception as e:  # noqa: BLE001
        problems.append(f"Your sources: {e}")
    searches, rising_note = rising_searches(rising)
    picks, note = pick.top10(videos, settings, asker)
    data = {"videos": videos, "picks": picks, "rising": searches, "rising_note": rising_note,
            "pick_note": note, "problems": problems}
    store.save(data, now)
    return data
