"""
clipping.analytics.youtube — what each Short earned (upgrade phase 10).

Once a day (when Home opens and the last fetch is over 20 hours old, or as an overnight
job) the YouTube Analytics API v2 is asked, per video and per day, for views, watch time,
average view duration, subscribers gained and estimated revenue. YouTube's numbers are 2 to
3 days behind. A channel that is not in the Partner Programme has no revenue: it shows
"Not earning yet", never KSh 0.

Needs one read-only Google sign-in per channel:
    python youtube_uploader/generate_youtube_token.py --channel "GTA 6"
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta

from clipping.analytics import money
from clipping.plan import calendar as CAL

METRICS = "views,estimatedMinutesWatched,averageViewDuration,subscribersGained"
REVENUE = "estimatedRevenue"
STALE_HOURS = 20
HISTORY_DAYS = 35
LAG_NOTE = "YouTube's numbers are 2 to 3 days behind, so the newest days look small."


# ================================================================ which videos
def creator_of(edit_folder: str | None) -> str:
    """Whose video the Short was cut from (the Downloader's note next to the source)."""
    try:
        from clipping.editor import layouts, project as P
        project, _ = P.load(edit_folder or "")
        for src in project.footage():
            name = layouts.creator_key(src)
            if name and name != getattr(src, "name", ""):
                return name
    except Exception:  # noqa: BLE001
        pass
    return ""


def register_videos(ready_root: str | None = None) -> int:
    """Remember every Short that went to YouTube (from the plan's record and the upload list)."""
    from clipping.editor import batch
    from clipping.plan import slots as SL
    root = ready_root or CAL.ready_root()
    rows = {r.get("video_path"): r for r in batch.load_manifest(root)}
    found: dict[str, dict] = {}
    for r in rows.values():
        if r.get("youtube_video_id"):
            found[r["youtube_video_id"]] = {"channel": r.get("channel") or "", "title": r.get("youtube_title_final") or "",
                                            "edit_folder": r.get("edit_folder") or "", "video_path": r["video_path"],
                                            "published": (r.get("youtube_scheduled_publish_utc") or
                                                          r.get("youtube_uploaded_at_utc") or "")[:10]}
    conn = SL.connect()
    try:
        posts = [dict(p) for p in conn.execute(
            "SELECT * FROM plan_posts WHERE target='youtube' AND result_id != '' AND privacy != 'test'")]
    finally:
        conn.close()
    for p in posts:
        r = rows.get(p["video_path"], {})
        found.setdefault(p["result_id"], {"channel": p["channel"] or "", "title": r.get("youtube_title_final") or "",
                                           "edit_folder": r.get("edit_folder") or "", "video_path": p["video_path"],
                                           "published": (p["when_iso"] or "")[:10]})
    n = 0
    conn = money.connect()
    try:
        for vid, v in found.items():
            if conn.execute("SELECT 1 FROM analytics_videos WHERE video_id=?", (vid,)).fetchone():
                continue
            conn.execute("INSERT INTO analytics_videos (video_id, channel, title, edit_folder, video_path, published,"
                         " creator) VALUES (?,?,?,?,?,?,?)",
                         (vid, v["channel"], v["title"], v["edit_folder"], v["video_path"], v["published"],
                          creator_of(v["edit_folder"])))
            n += 1
        conn.commit()
    finally:
        conn.close()
    return n


# ================================================================ fetching
def analytics_service(channel: str, repo: str | None = None):
    """The Analytics API for one channel. Needs that channel's own token."""
    path = CAL.token_file(channel, repo)
    if os.path.basename(path) == "youtube_token.json":
        raise FileNotFoundError(f"No sign-in for {channel} yet. Run: python youtube_uploader/generate_youtube_token.py "
                                f'--channel "{channel}"')
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(path)
    if not creds.valid and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(path, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return build("youtubeAnalytics", "v2", credentials=creds, cache_discovery=False)


def _query(service, video_id: str, start: str, end: str, revenue: bool) -> list[list]:
    resp = service.reports().query(
        ids="channel==MINE", startDate=start, endDate=end, dimensions="day", sort="day",
        metrics=METRICS + ("," + REVENUE if revenue else ""), filters=f"video=={video_id}").execute()
    names = [h["name"] for h in resp.get("columnHeaders", [])]
    out = []
    for row in resp.get("rows") or []:
        d = dict(zip(names, row))
        out.append([d.get("day"), d.get("views"), d.get("estimatedMinutesWatched"), d.get("averageViewDuration"),
                    d.get("subscribersGained"), d.get(REVENUE)])
    return out


def fetch_channel(channel: str, service, today: date | None = None) -> dict:
    """Fetch every registered video of the channel and keep the days. Returns {"videos", "monetized"}."""
    today = today or date.today()
    conn = money.connect()
    monetized, error, n = True, "", 0
    try:
        vids = [dict(r) for r in conn.execute("SELECT * FROM analytics_videos WHERE channel=?", (channel,))]
        for v in vids:
            start = v["published"] or (today - timedelta(days=HISTORY_DAYS)).isoformat()
            start = max(start, (today - timedelta(days=HISTORY_DAYS * 3)).isoformat())
            try:
                try:
                    rows = _query(service, v["video_id"], start, today.isoformat(), monetized)
                except Exception as e:  # noqa: BLE001 - no revenue permission or not in the Partner Programme
                    if not monetized or not _is_http(e, (400, 401, 403)):
                        raise
                    monetized = False
                    rows = _query(service, v["video_id"], start, today.isoformat(), False)
            except Exception as e:  # noqa: BLE001 - keep what we have; say what went wrong
                error = f"{type(e).__name__}: {e}"[:300]
                continue
            for day, views, mins, avg, subs, rev in rows:
                conn.execute("INSERT OR REPLACE INTO analytics_daily (video_id, day, views, minutes, avg_seconds, subs,"
                             " revenue_usd) VALUES (?,?,?,?,?,?,?)", (v["video_id"], day, views, mins, avg, subs, rev))
            n += 1
        conn.execute("INSERT OR REPLACE INTO analytics_fetch (channel, at, monetized, error) VALUES (?,?,?,?)",
                     (channel, datetime.now().isoformat(timespec="seconds"), int(monetized), error))
        conn.commit()
    finally:
        conn.close()
    return {"videos": n, "monetized": monetized, "error": error}


def _is_http(e: Exception, codes) -> bool:
    status = getattr(getattr(e, "resp", None), "status", None)
    return status in codes


def last_fetch(channel: str | None = None) -> datetime | None:
    conn = money.connect()
    try:
        row = (conn.execute("SELECT MAX(at) a FROM analytics_fetch WHERE channel=?", (channel,)) if channel
               else conn.execute("SELECT MAX(at) a FROM analytics_fetch")).fetchone()
    finally:
        conn.close()
    return datetime.fromisoformat(row["a"]) if row and row["a"] else None


def is_due(now: datetime | None = None, hours: float = STALE_HOURS) -> bool:
    last = last_fetch()
    return last is None or (now or datetime.now()) - last > timedelta(hours=hours)


def fetch_all(ready_root: str | None = None, service_factory=None, today: date | None = None, log=print) -> dict:
    """Fetch every channel that has a sign-in. Channels without one are listed, not an error."""
    register_videos(ready_root)
    conn = money.connect()
    try:
        channels = [r[0] for r in conn.execute("SELECT DISTINCT channel FROM analytics_videos WHERE channel != ''")]
    finally:
        conn.close()
    out = {}
    for ch in channels:
        try:
            out[ch] = fetch_channel(ch, (service_factory or analytics_service)(ch), today)
        except FileNotFoundError as e:
            out[ch] = {"videos": 0, "monetized": None, "error": str(e), "needs_signin": True}
        except Exception as e:  # noqa: BLE001
            out[ch] = {"videos": 0, "monetized": None, "error": str(e)}
            log(f"Could not fetch {ch}: {e}")
    return out


# ================================================================ what the screen shows
def _monetized(conn, channel: str) -> bool:
    row = conn.execute("SELECT monetized FROM analytics_fetch WHERE channel=?", (channel,)).fetchone()
    return bool(row and row["monetized"])


def _periods(today: date) -> dict[str, tuple[str, str]]:
    return {"today": (today.isoformat(),) * 2,
            "week": ((today - timedelta(days=6)).isoformat(), today.isoformat()),
            "month": (today.replace(day=1).isoformat(), today.isoformat())}


def summary(channel: str | None = None, today: date | None = None, fetch=None) -> dict:
    """{"today"|"week"|"month": {views, minutes, ksh (None = not earning yet), rate_source}}."""
    today = today or date.today()
    conn = money.connect()
    out = {}
    try:
        for name, (a, b) in _periods(today).items():
            q = ("SELECT d.day, d.views, d.minutes, d.revenue_usd, v.channel FROM analytics_daily d "
                 "JOIN analytics_videos v ON v.video_id=d.video_id WHERE d.day BETWEEN ? AND ?")
            args = [a, b]
            if channel:
                q, args = q + " AND v.channel=?", args + [channel]
            views = minutes = 0
            ksh, earning, source = 0.0, False, ""
            for r in conn.execute(q, args):
                views += r["views"] or 0
                minutes += r["minutes"] or 0
                if r["revenue_usd"] is not None and _monetized(conn, r["channel"]):
                    value, source = money.to_ksh(r["revenue_usd"], r["day"], fetch)
                    ksh, earning = ksh + value, True
            out[name] = {"views": views, "minutes": round(minutes), "ksh": ksh if earning else None,
                         "rate_source": source}
    finally:
        conn.close()
    return out


def best_ten(by: str = "ksh", days: int = 7, today: date | None = None, fetch=None) -> list[dict]:
    today = today or date.today()
    start = (today - timedelta(days=days - 1)).isoformat()
    conn = money.connect()
    try:
        rows = conn.execute(
            "SELECT v.video_id, v.title, v.channel, SUM(d.views) views, SUM(d.revenue_usd) usd FROM analytics_daily d "
            "JOIN analytics_videos v ON v.video_id=d.video_id WHERE d.day BETWEEN ? AND ? GROUP BY v.video_id",
            (start, today.isoformat())).fetchall()
        out = []
        for r in rows:
            monet = _monetized(conn, r["channel"]) and r["usd"] is not None
            ksh = money.to_ksh(r["usd"], today, fetch)[0] if monet else None
            out.append({"video_id": r["video_id"], "title": r["title"], "channel": r["channel"],
                        "views": r["views"] or 0, "ksh": ksh})
    finally:
        conn.close()
    key = (lambda x: (x["ksh"] or 0, x["views"])) if by == "ksh" else (lambda x: (x["views"], x["ksh"] or 0))
    return sorted(out, key=key, reverse=True)[:10]


def creators(today: date | None = None, fetch=None) -> list[dict]:
    """Source creators ranked by KSh per Short (those with no earnings come after, by views)."""
    today = today or date.today()
    conn = money.connect()
    try:
        rows = conn.execute(
            "SELECT v.video_id, v.creator, v.channel, SUM(d.views) views, SUM(d.revenue_usd) usd FROM analytics_videos v "
            "LEFT JOIN analytics_daily d ON d.video_id=v.video_id WHERE v.creator != '' GROUP BY v.video_id").fetchall()
        groups: dict[str, dict] = {}
        for r in rows:
            g = groups.setdefault(r["creator"], {"creator": r["creator"], "shorts": 0, "views": 0, "ksh": None})
            g["shorts"] += 1
            g["views"] += r["views"] or 0
            if r["usd"] is not None and _monetized(conn, r["channel"]):
                g["ksh"] = (g["ksh"] or 0) + money.to_ksh(r["usd"], today, fetch)[0]
    finally:
        conn.close()
    for g in groups.values():
        g["per_short"] = g["ksh"] / g["shorts"] if g["ksh"] is not None else None
    return sorted(groups.values(), key=lambda g: ((g["per_short"] or 0), g["views"] / max(1, g["shorts"])), reverse=True)


# ================================================================ best times, learned from my own posts
MIN_WEEKS = 4
MIN_POSTS = 8
MIN_GAIN = 0.2


def first_48h_views(conn, video_id: str, published: str) -> int | None:
    if not published:
        return None
    end = (date.fromisoformat(published) + timedelta(days=2)).isoformat()
    row = conn.execute("SELECT SUM(views) v, COUNT(*) n FROM analytics_daily WHERE video_id=? AND day>=? AND day<?",
                       (video_id, published, end)).fetchone()
    return int(row["v"]) if row and row["n"] else None


def slot_performance(channel: str) -> dict[str, dict]:
    """{"12:30": {"posts", "avg_views"}} from this channel's own posts (views in the first 48 hours)."""
    from clipping.plan import slots as SL
    conn = SL.connect()
    try:
        posts = [dict(r) for r in conn.execute(
            "SELECT * FROM plan_posts WHERE target='youtube' AND channel=? AND result_id != '' AND privacy != 'test'",
            (channel,))]
    finally:
        conn.close()
    out: dict[str, list] = {}
    conn = money.connect()
    try:
        for p in posts:
            try:
                when = datetime.fromisoformat(p["when_iso"])
            except (TypeError, ValueError):
                continue
            views = first_48h_views(conn, p["result_id"], when.date().isoformat())
            if views is not None:
                out.setdefault(when.strftime("%H:%M"), []).append((when, views))
    finally:
        conn.close()
    return {t: {"posts": len(v), "avg_views": sum(x[1] for x in v) / len(v), "first": min(x[0] for x in v)}
            for t, v in out.items()}


def suggest_slot_move(channel: str, now: datetime | None = None) -> dict | None:
    """After 4 weeks of posts: move the weakest slot an hour toward the strongest hour. Never applied by itself."""
    now = now or datetime.now()
    perf = slot_performance(channel)
    total = sum(p["posts"] for p in perf.values())
    if len(perf) < 2 or total < MIN_POSTS:
        return None
    if min(p["first"].replace(tzinfo=None) for p in perf.values()) > now - timedelta(weeks=MIN_WEEKS):
        return None
    best = max(perf, key=lambda t: perf[t]["avg_views"])
    worst = min(perf, key=lambda t: perf[t]["avg_views"])
    if perf[worst]["avg_views"] <= 0 or perf[best]["avg_views"] < perf[worst]["avg_views"] * (1 + MIN_GAIN):
        return None
    h_from, h_best = int(worst[:2]), int(best[:2])
    step = 1 if h_best > h_from else -1
    new = f"{h_from + step:02d}{worst[2:]}"
    gain = round(100 * (perf[best]["avg_views"] / perf[worst]["avg_views"] - 1))
    return {"channel": channel, "from": worst, "to": new, "best": best, "gain_pct": gain,
            "text": f"{channel}: posts at {best} get {gain}% more views in the first 48 hours than posts at {worst}. "
                    f"Move the {worst} slot to {new}?"}


def apply_suggestion(s: dict) -> None:
    """Move the slot (only called after you say yes)."""
    from clipping.plan import slots as SL
    cur = SL.settings()["times"][s["channel"]]
    SL.save_settings(times={s["channel"]: [s["to"] if t == s["from"] else t for t in cur]})
