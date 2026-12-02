"""clipping.trends.sources_watch — new uploads from the sources you follow (the Downloader's Sources tab)."""

from __future__ import annotations

from clipping.downloader import lists


def new_uploads(sources=None, extract=None, today=None) -> tuple[list[dict], list[str]]:
    """(videos, problems): for each saved source its newest videos, with its filter, skipping what was
    already downloaded. ``extract(url) -> yt-dlp style info dict`` (a flat listing); by default yt-dlp."""
    if extract is None:
        from clipping.downloader import probe

        def extract(url):
            return probe.probe(url).info
    out, problems = [], []
    for s in sources if sources is not None else lists.list_sources():
        try:
            items = lists.items_from(extract(s.url), list_fn=extract)
            lists.mark_known(items)
            keep = lists.apply(items, s.filter, details=None, today=today)
        except Exception as e:  # noqa: BLE001 - one broken source must not stop the morning list
            problems.append(f"{s.name}: {e}")
            continue
        for it in keep:
            out.append({"id": it.id, "title": it.title, "creator": s.name, "views": it.views or 0,
                        "published": it.date, "thumb": "", "url": it.url, "regions": [], "categories": [],
                        "source": "source", "channel_hint": s.channel, "per_hour": 0.0})
        lists.mark_checked(s.id)
    return out, problems
