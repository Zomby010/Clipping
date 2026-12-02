"""
clipping.analytics.titles — title and cover tests (upgrade phase 10).

At export Claude writes 3 titles and the 3 best covers (phase 4) are kept. The first title and
cover go out. After 24 hours, and again at 48, the Short's views are compared with that
channel's usual views at the same age (the median of its last 20 Shorts). If it is below, the
next title is swapped in (``videos.update``) and the next cover (``thumbnails.set``; if YouTube
refuses a cover on a Short, only the title is swapped).

The first swap on each channel needs your OK, unless "Swap titles by itself" is ticked.
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
from datetime import datetime, timedelta

from clipping.analytics import money

CHECK_HOURS = (24, 48)
USUAL_SHORTS = 20
TITLE_SCHEMA = {"type": "object", "properties": {"titles": {"type": "array", "items": {"type": "string"},
                                                              "minItems": 3, "maxItems": 3}},
                "required": ["titles"], "additionalProperties": False}


# ================================================================ at export
def options_for(project, settings=None, asker=None, limit: int = 100) -> list[str]:
    """3 titles for the Short; the first is the one already in the edit. Without Claude, just that one."""
    from clipping.editor import publish, review
    first = publish.upload_item(project)["youtube_title_final"]
    prompt = (f"Write 3 different YouTube Shorts titles (under {limit} characters each) for this Short. "
              f"Vary the style: one question, one statement, one curiosity gap. No clickbait lies, no hashtags.\n"
              f"Channel: {project.channel}\nCurrent title: {first}\nHook: {(project.hook or {}).get('text', '')}\n"
              "Return JSON with \"titles\".")
    try:
        got = (review._ask(prompt, TITLE_SCHEMA, settings, asker) or {}).get("titles") or []
    except Exception:  # noqa: BLE001 - no Claude: the first title alone is fine
        got = []
    out = [first]
    for t in got:
        t = " ".join(str(t).split())[:limit]
        if t and t.lower() not in (x.lower() for x in out):
            out.append(t)
    return out[:3]


def cover_options(video_path: str, folder: str, count: int = 3, best=None) -> list[str]:
    """The best covers of the exported video as pictures next to it. Never raises."""
    try:
        from clipping.editor import frames_strip
        picks = (best or frames_strip.best_frames)(video_path, count=count)
        out = []
        for i, pk in enumerate(picks[:count]):
            target = os.path.join(folder, f"cover_option_{i + 1}.jpg")
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{pk.time:.3f}", "-i", video_path,
                            "-frames:v", "1", "-q:v", "2", target], check=True, capture_output=True, timeout=60)
            out.append(target)
        return out
    except Exception:  # noqa: BLE001
        return []


# ================================================================ the tests
def start(video_id: str, channel: str, titles: list[str], covers: list[str], started: datetime | str) -> bool:
    """Begin a test for a Short that was sent to YouTube. Needs at least 2 titles to be worth testing."""
    if len(titles) < 2:
        return False
    started = started.isoformat() if isinstance(started, datetime) else str(started)
    conn = money.connect()
    try:
        conn.execute("INSERT OR IGNORE INTO title_tests (video_id, channel, titles, covers, started) VALUES (?,?,?,?,?)",
                     (video_id, channel, json.dumps(titles), json.dumps(covers), started))
        conn.commit()
    finally:
        conn.close()
    return True


def approved(channel: str) -> bool:
    conn = money.connect()
    try:
        return bool(conn.execute("SELECT 1 FROM meta WHERE key=?", (f"titles_ok_{channel}",)).fetchone())
    finally:
        conn.close()


def approve(channel: str) -> None:
    conn = money.connect()
    try:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, 'yes')", (f"titles_ok_{channel}",))
        conn.commit()
    finally:
        conn.close()


def auto_swap() -> bool:
    conn = money.connect()
    try:
        return bool(conn.execute("SELECT 1 FROM meta WHERE key='titles_auto' AND value='yes'").fetchone())
    finally:
        conn.close()


def set_auto_swap(on: bool) -> None:
    conn = money.connect()
    try:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('titles_auto', ?)", ("yes" if on else "no",))
        conn.commit()
    finally:
        conn.close()


def views_by_age(conn, video_id: str, published: str, hours: float) -> int | None:
    """Views in the first ``hours`` hours, counted by whole days (the API has no finer cut)."""
    days = max(1, int(hours // 24))
    start = datetime.fromisoformat(published).date()
    rows = conn.execute("SELECT SUM(views) v, COUNT(*) n FROM analytics_daily WHERE video_id=? AND day>=? AND day<?",
                        (video_id, start.isoformat(), (start + timedelta(days=days)).isoformat())).fetchone()
    return int(rows["v"] or 0) if rows and rows["n"] else None


def usual_views(conn, channel: str, video_id: str, hours: float, before: str) -> float | None:
    """The median of the channel's last 20 Shorts at the same age (not counting this one)."""
    vids = conn.execute("SELECT video_id, published FROM analytics_videos WHERE channel=? AND video_id!=? AND "
                        "published != '' AND published < ? ORDER BY published DESC LIMIT ?",
                        (channel, video_id, before[:10], USUAL_SHORTS)).fetchall()
    vals = [v for v in (views_by_age(conn, r["video_id"], r["published"], hours) for r in vids) if v is not None]
    return statistics.median(vals) if vals else None


def swap(service, video_id: str, title: str, cover_path: str | None) -> dict:
    """videos.update for the title, then thumbnails.set for the cover. A refused cover is only noted."""
    res = {"title": False, "cover": None, "note": ""}
    body = service.videos().list(part="snippet", id=video_id).execute()["items"][0]
    body["snippet"]["title"] = title[:100]
    service.videos().update(part="snippet", body={"id": video_id, "snippet": body["snippet"]}).execute()
    res["title"] = True
    if cover_path and os.path.isfile(cover_path):
        try:
            from googleapiclient.http import MediaFileUpload
            service.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(cover_path)).execute()
            res["cover"] = True
        except Exception as e:  # noqa: BLE001 - YouTube may refuse covers on Shorts
            res["cover"], res["note"] = False, f"YouTube did not take the cover ({e}); only the title was swapped."
    return res


def check_due(now: datetime | None = None, service_factory=None) -> list[dict]:
    """Look at every running test. Returns what happened (and what needs your OK):
    [{"video_id", "channel", "action": "kept"|"swapped"|"needs_ok"|"too_early"|"no_data"|"done", "text"}]."""
    now = now or datetime.now()
    conn = money.connect()
    out = []
    try:
        tests = [dict(r) for r in conn.execute("SELECT * FROM title_tests WHERE status='running'")]
        for t in tests:
            started = datetime.fromisoformat(t["started"]).replace(tzinfo=None)
            age = (now - started).total_seconds() / 3600
            stage = sum(1 for h in CHECK_HOURS if age >= h)
            done = len(json.loads(t["checked"] or "[]"))
            if stage <= done:
                out.append({"video_id": t["video_id"], "channel": t["channel"], "action": "too_early",
                            "text": "Not due yet."})
                continue
            titles, covers = json.loads(t["titles"]), json.loads(t["covers"] or "[]")
            hours = CHECK_HOURS[stage - 1]
            mine = views_by_age(conn, t["video_id"], t["started"], hours)
            usual = usual_views(conn, t["channel"], t["video_id"], hours, t["started"])
            if mine is None or usual is None:
                out.append({"video_id": t["video_id"], "channel": t["channel"], "action": "no_data",
                            "text": "Not enough numbers yet to compare."})
                continue
            checked = json.loads(t["checked"] or "[]") + [{"hours": hours, "views": mine, "usual": usual}]
            nxt = t["current"] + 1
            below = mine < usual
            if below and nxt < len(titles):
                if not (approved(t["channel"]) or auto_swap()):
                    out.append({"video_id": t["video_id"], "channel": t["channel"], "action": "needs_ok",
                                "title": titles[nxt], "text": f"{mine} views at {hours} h against a usual {usual:.0f}. "
                                                              f"Swap the title to \"{titles[nxt]}\"?"})
                    continue
                try:
                    res = swap((service_factory or _service)(t["channel"]), t["video_id"], titles[nxt],
                               covers[nxt] if nxt < len(covers) else None)
                except Exception as e:  # noqa: BLE001
                    out.append({"video_id": t["video_id"], "channel": t["channel"], "action": "failed",
                                "text": f"Could not swap: {e}"})
                    continue
                conn.execute("UPDATE title_tests SET current=?, checked=?, note=? WHERE video_id=?",
                             (nxt, json.dumps(checked), res["note"], t["video_id"]))
                out.append({"video_id": t["video_id"], "channel": t["channel"], "action": "swapped",
                            "text": f"Title swapped to \"{titles[nxt]}\". {res['note']}".strip()})
            else:
                conn.execute("UPDATE title_tests SET checked=? WHERE video_id=?", (json.dumps(checked), t["video_id"]))
                out.append({"video_id": t["video_id"], "channel": t["channel"], "action": "kept",
                            "text": f"{mine} views at {hours} h (usual {usual:.0f}): the title stays."})
            if stage >= len(CHECK_HOURS):          # the second check is the last: whatever is up now won
                cur = conn.execute("SELECT current FROM title_tests WHERE video_id=?", (t["video_id"],)).fetchone()[0]
                conn.execute("UPDATE title_tests SET status='done', winner=? WHERE video_id=?", (titles[cur], t["video_id"]))
        conn.commit()
    finally:
        conn.close()
    return out


def _service(channel: str):
    from clipping.plan import calendar as CAL
    from youtube_uploader import uploader as YU
    return YU.get_youtube_service(CAL.token_file(channel))


def decide(video_id: str, yes: bool, service_factory=None) -> list[dict]:
    """Your answer to a "needs OK" question: yes approves the channel and checks again."""
    if yes:
        conn = money.connect()
        try:
            row = conn.execute("SELECT channel FROM title_tests WHERE video_id=?", (video_id,)).fetchone()
        finally:
            conn.close()
        if row:
            approve(row["channel"])
        return [r for r in check_due(service_factory=service_factory) if r["video_id"] == video_id]
    return []


def summary_text() -> str:
    """"questions beat statements on Sports, 7 tests" style lines from finished tests."""
    conn = money.connect()
    try:
        rows = [dict(r) for r in conn.execute("SELECT channel, titles, current, winner FROM title_tests "
                                              "WHERE status='done' AND winner IS NOT NULL")]
    finally:
        conn.close()
    by: dict[str, list[bool]] = {}
    for r in rows:
        by.setdefault(r["channel"], []).append(r["winner"].strip().endswith("?"))
    if not by:
        return "No title test has finished yet."
    lines = []
    for ch, wins in by.items():
        q, n = sum(wins), len(wins)
        what = ("questions beat statements" if q * 2 > n else "statements beat questions" if q * 2 < n
                else "questions and statements tie")
        lines.append(f"{what} on {ch}, {n} test{'s' if n != 1 else ''}")
    return "; ".join(lines)
