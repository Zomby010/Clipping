"""Playlists and channels: list their videos and keep the ones that match a filter
("last 7 days", "over 1M views", "shorter than 10 minutes", "title contains",
"newest 10"), and saved Sources you check for new videos."""

from __future__ import annotations

import datetime as _dt
import json
from dataclasses import asdict, dataclass, field

from clipping.downloader import history, sites

LIST_LIMIT = 200          # newest videos read from a list
DETAIL_LIMIT = 60         # most videos whose page is opened to learn a missing date or view count


@dataclass
class ListFilter:
    days: int | None = None          # uploaded in the last N days
    min_views: int | None = None
    min_seconds: int | None = None
    max_seconds: int | None = None
    contains: str = ""               # words in the title (all of them, any case)
    top: int | None = None           # keep the first N that match
    skip_downloaded: bool = True

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str | None) -> "ListFilter":
        try:
            data = json.loads(text or "{}")
            return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
        except (ValueError, TypeError):
            return cls()

    def describe(self) -> str:
        bits = []
        if self.days:
            bits.append(f"last {self.days} days")
        if self.min_views:
            bits.append(f"over {self.min_views:,} views")
        if self.min_seconds:
            bits.append(f"at least {self.min_seconds // 60} min")
        if self.max_seconds:
            bits.append(f"up to {self.max_seconds // 60} min")
        if self.contains:
            bits.append(f"title has '{self.contains}'")
        if self.top:
            bits.append(f"newest {self.top}")
        if self.skip_downloaded:
            bits.append("not downloaded before")
        return ", ".join(bits) or "every video"


@dataclass
class Item:
    id: str
    url: str
    title: str
    duration: float | None = None
    views: int | None = None
    date: str = ""            # YYYY-MM-DD
    site: str = ""
    known: bool = False       # downloaded before (or in the tracker list)
    info: dict = field(default_factory=dict, repr=False)


def _date(e: dict) -> str:
    raw = str(e.get("upload_date") or "")
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
    ts = e.get("timestamp") or e.get("release_timestamp")
    if ts:
        try:
            return _dt.datetime.fromtimestamp(float(ts), _dt.timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):
            pass
    return ""


def entry_url(e: dict, site_key: str) -> str:
    url = str(e.get("webpage_url") or e.get("url") or "")
    if url.startswith("http"):
        return url
    if site_key == "youtube" and e.get("id"):
        return f"https://www.youtube.com/watch?v={e['id']}"
    return url or str(e.get("id") or "")


def _is_tab(e: dict) -> bool:
    return e.get("_type") in ("url", "playlist") and str(e.get("ie_key") or "").lower() == "youtubetab" \
        and "watch?v=" not in str(e.get("url") or "")


def items_from(info: dict, list_fn=None) -> list[Item]:
    """The videos in a playlist or channel, newest first as the site gives them.
    A YouTube channel's tabs (Videos, Shorts) are read too, through ``list_fn(url)``."""
    site = sites.site_for_extractor(info.get("extractor_key"), str(info.get("webpage_url") or ""))
    entries = [e for e in info.get("entries") or [] if e]
    flat: list[dict] = []
    for e in entries:
        if _is_tab(e) and list_fn is not None:
            sub = list_fn(str(e.get("url")))
            flat.extend(x for x in (sub.get("entries") or []) if x and not _is_tab(x))
        elif not _is_tab(e):
            flat.append(e)
    seen, out = set(), []
    for e in flat[:LIST_LIMIT * 2]:
        vid = str(e.get("id") or e.get("url") or "")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        out.append(Item(id=vid, url=entry_url(e, site.key), title=str(e.get("title") or vid),
                        duration=e.get("duration"), views=e.get("view_count"), date=_date(e),
                        site=site.key, info=e))
    if any(i.date for i in out):
        out.sort(key=lambda i: i.date or "", reverse=True)
    return out[:LIST_LIMIT]


def mark_known(items: list[Item]) -> None:
    for it in items:
        it.known = bool(history.find(it.site, it.id))


def apply(items: list[Item], f: ListFilter, details=None, today: _dt.date | None = None) -> list[Item]:
    """Keep the items matching ``f``. ``details(item) -> dict`` fills in a missing date or
    view count by opening the video's page (only when the filter needs it, at most DETAIL_LIMIT)."""
    today = today or _dt.date.today()
    cutoff = (today - _dt.timedelta(days=int(f.days))).isoformat() if f.days else ""
    words = [w.lower() for w in f.contains.split() if w.strip()]
    opened = too_old = 0
    out: list[Item] = []
    for it in items:
        if f.skip_downloaded and it.known:
            continue
        if words and not all(w in it.title.lower() for w in words):
            continue
        need = (cutoff and not it.date) or (f.min_views and it.views is None) or \
               ((f.min_seconds or f.max_seconds) and not it.duration)
        if need and details is not None and opened < DETAIL_LIMIT:
            opened += 1
            try:
                d = details(it) or {}
            except Exception:  # noqa: BLE001  (a video that can't be read is skipped below)
                d = {}
            it.date = it.date or _date(d)
            it.views = it.views if it.views is not None else d.get("view_count")
            it.duration = it.duration or d.get("duration")
            if d:
                it.info = d
        if cutoff:
            if not it.date:
                continue
            if it.date < cutoff:
                # Channels list newest first: after 5 too-old videos in a row, stop opening pages.
                too_old += 1
                if too_old >= 5:
                    break
                continue
            too_old = 0
        if f.min_views and (it.views or 0) < f.min_views:
            continue
        if f.min_seconds and (it.duration or 0) < f.min_seconds:
            continue
        if f.max_seconds and it.duration and it.duration > f.max_seconds:
            continue
        out.append(it)
        if f.top and len(out) >= f.top:
            break
    return out


# ------------------------------------------------------------------ saved sources
_SOURCES = """
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  url TEXT NOT NULL UNIQUE,
  filter TEXT NOT NULL DEFAULT '{}',
  channel TEXT NOT NULL DEFAULT '',
  last_checked TEXT
);
"""


@dataclass
class Source:
    id: int
    name: str
    url: str
    filter: ListFilter
    channel: str = ""
    last_checked: str | None = None


def _conn():
    conn = history.connect()
    conn.executescript(_SOURCES)
    return conn


def save_source(name: str, url: str, f: ListFilter, channel: str = "") -> Source:
    with _conn() as conn:
        conn.execute("INSERT INTO sources (name, url, filter, channel) VALUES (?,?,?,?) "
                     "ON CONFLICT(url) DO UPDATE SET name=excluded.name, filter=excluded.filter, "
                     "channel=excluded.channel", (name, url, f.to_json(), channel))
        row = conn.execute("SELECT * FROM sources WHERE url=?", (url,)).fetchone()
    return _source(row)


def _source(row) -> Source:
    return Source(row["id"], row["name"], row["url"], ListFilter.from_json(row["filter"]), row["channel"],
                  row["last_checked"])


def list_sources() -> list[Source]:
    with _conn() as conn:
        return [_source(r) for r in conn.execute("SELECT * FROM sources ORDER BY name COLLATE NOCASE")]


def delete_source(source_id: int) -> None:
    with _conn() as conn:
        conn.execute("DELETE FROM sources WHERE id=?", (int(source_id),))


def mark_checked(source_id: int) -> None:
    with _conn() as conn:
        conn.execute("UPDATE sources SET last_checked=? WHERE id=?", (history._now(), int(source_id)))
