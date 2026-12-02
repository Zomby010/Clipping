"""
clipping.plan.calendar — fill the day and schedule it (upgrade phase 9a).

The plan reads the finished Shorts from ``Ready to post/upload_manifest.json``.

* ``fill_day`` puts unposted Shorts of the right channel into the empty slots,
  oldest first, never the same source moment twice in a day.
* ``dry_run`` says exactly what would go where and when. Nothing is sent.
* ``schedule`` sends it: YouTube straight away as *private with a publish time*
  (``youtube_uploader``), and TikTok, Reels and Facebook through Postiz.

A Short is never sent to YouTube twice: the upload list, the plan's own record and
the results files of ``run_upload.py`` / ``run_fb_upload.py`` are all checked first.
Kids Shorts are marked "made for kids" on YouTube.
"""

from __future__ import annotations

import glob
import json
import os
from datetime import date, datetime, timezone
from typing import Callable
from zoneinfo import ZoneInfo

from clipping.plan import slots as SL

REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TARGETS = ("youtube", "tiktok", "instagram", "facebook")
TARGET_NAMES = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Reels", "facebook": "Facebook"}
TEST_TIKTOK_PRIVACY = "SELF_ONLY"
GREEN, AMBER, RED, NONE = "green", "amber", "red", "none"


class PlanError(Exception):
    pass


# ================================================================ the upload list
def ready_root() -> str:
    """The Clip Editor's Ready to post folder (its own setting wins)."""
    from clipping.gui.home_app import _editor_folders
    try:
        return _editor_folders()["ready_to_post"]
    except Exception:  # noqa: BLE001
        return os.path.join(REPO_DIR, "Ready to post")


def load_rows(root: str) -> list[dict]:
    from clipping.editor import batch
    return [r for r in batch.load_manifest(root)
            if r.get("status") == "success" and r.get("video_path") and os.path.isfile(r["video_path"])]


def channel_of(row: dict) -> str:
    name = (row.get("channel") or "").strip().lower()
    for ch in SL.CHANNELS:
        if name == ch.lower():
            return ch
    return SL.OTHER


def title_of(row: dict) -> str:
    return row.get("youtube_title_final") or os.path.splitext(os.path.basename(row.get("video_path", "")))[0]


def by_path(rows: list[dict], path: str) -> dict | None:
    return next((r for r in rows if r.get("video_path") == path), None)


# ================================================================ was it already sent?
def _json(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _results_files(repo: str, kind: str) -> list[str]:
    pats = {"youtube": ("youtube_upload_results*.json", "render_manifest_uploaded*.json"),
            "facebook": ("fb_upload_results*.json", "render_manifest_fb_uploaded*.json")}[kind]
    out = []
    for folder in (os.path.join(repo, "outputs"), repo):
        for pat in pats:
            out += glob.glob(os.path.join(folder, pat))
    return sorted(set(out))


def sent_by_results_files(row: dict, kind: str, repo: str | None = None) -> bool:
    """Is this Short in a results file of run_upload.py (kind "youtube") or run_fb_upload.py ("facebook")?"""
    repo = repo or REPO_DIR
    path, title = row.get("video_path"), title_of(row)
    id_keys = ("youtube_video_id", "video_id") if kind == "youtube" else ("fb_video_id", "fb_post_id", "video_id")
    for f in _results_files(repo, kind):
        data = _json(f)
        for r in data if isinstance(data, list) else []:
            if not isinstance(r, dict):
                continue
            has_id = any(r.get(k) for k in id_keys)
            if r.get("video_path") == path and has_id:
                return True
            if has_id and r.get("status") == "uploaded" and title and r.get("uploaded_title") == title:
                return True
    return False


def sent_to_youtube(row: dict, repo: str | None = None) -> bool:
    if row.get("youtube_video_id") or row.get("youtube_upload_status") == "uploaded":
        return True
    if any(p["target"] == "youtube" and p["privacy"] != "test" for p in SL.posts_for(row["video_path"])):
        return True
    return sent_by_results_files(row, "youtube", repo)


def sent_to_facebook(row: dict, repo: str | None = None) -> bool:
    if row.get("fb_video_id") or row.get("fb_post_id"):
        return True
    return sent_by_results_files(row, "facebook", repo)


def is_posted(row: dict) -> bool:
    """Gone out (or scheduled) anywhere: it won't be offered for a slot."""
    from clipping.editor import batch
    return batch.is_uploaded(row) or sent_to_youtube(row)


# ================================================================ moments
def moments(row: dict) -> list[tuple[str, float, float]]:
    """(source, start, end) of the Short's moments, from what the export remembered."""
    folder = os.path.normpath(row.get("edit_folder") or "")
    out = []
    if folder != ".":
        from clipping.editor import post_checks as PC
        conn = PC._conn()
        try:
            out = [(r["source_key"], r["start"] or 0.0, r["end"] or 0.0)
                   for r in conn.execute("SELECT * FROM posted_moments WHERE edit_folder=?", (folder,))]
        finally:
            conn.close()
    return out or [(f"edit:{row.get('edit_id') or row.get('video_path')}", 0.0, 1e9)]


def same_moment(a: list, b: list) -> bool:
    for ka, sa, ea in a:
        for kb, sb, eb in b:
            if ka == kb and min(ea, eb) - max(sa, sb) > 0:
                return True
    return False


# ================================================================ the green / amber / red check
_check_cache: dict = {}


def check_for(row: dict) -> tuple[str, str]:
    """The phase 7 check of the Short's edit, as (colour, reason). Quick: no sound scan, no
    picture hashing. "none" when the edit isn't there to check."""
    folder = row.get("edit_folder") or ""
    pj = os.path.join(folder, "project.json")
    if not folder or not os.path.isfile(pj):
        return NONE, "The edit for this video isn't there, so it can't be checked."
    key = (pj, os.path.getmtime(pj))
    if key in _check_cache:
        return _check_cache[key]
    try:
        from clipping.editor import post_checks as PC, project as P
        project, _ = P.load(folder)
        pan = PC.panel(project, folder, scan_sound=False, hashes=lambda seg, src: [])
        bad = [f"{r.name}: {r.text}" for r in pan.rows if r.colour in (RED, AMBER)]
        result = (pan.colour, "\n".join(bad) or "Hook, own work and repeats look fine.")
    except Exception as e:  # noqa: BLE001 - a bad edit must not break the plan
        result = (NONE, f"Could not check this edit: {e}")
    _check_cache[key] = result
    return result


# ================================================================ filling the day
def candidates(rows: list[dict], channel: str, skip: set[str] | None = None) -> list[dict]:
    """Unposted Shorts of the channel, oldest first, not already in a slot."""
    taken = SL.planned_videos() | (skip or set())
    got = [r for r in rows if channel_of(r) == channel and r["video_path"] not in taken and not is_posted(r)]
    return sorted(got, key=lambda r: (r.get("exported_at") or "", r.get("rank") or 0))


def _part_order(row: dict):
    from clipping.plan import series as SR
    s = SR.series_of(row)
    return (row.get("exported_at") or "", s[1] if s else 0, row.get("rank") or 0)


def planned_days() -> dict[str, str]:
    """{video_path: day} for every Short in a slot."""
    conn = SL.connect()
    try:
        return {r["video_path"]: r["day"] for r in conn.execute("SELECT day, video_path FROM plan_slots WHERE video_path != ''")}
    finally:
        conn.close()


def series_warnings(rows: list[dict]) -> list[str]:
    """Parts planned out of order, across every day in the plan."""
    from clipping.plan import series as SR
    conn = SL.connect()
    try:
        slots = [dict(r) for r in conn.execute("SELECT * FROM plan_slots WHERE video_path != ''")]
    finally:
        conn.close()
    cfg = SL.settings()["times"]
    for s in slots:
        s["time"] = SL._hhmm(s.get("time"), cfg.get(s["channel"], SL.DEFAULT_TIMES)[s["slot"]])
    return SR.order_warnings(rows, slots, is_posted)


def fill_day(day: date | str, rows: list[dict]) -> int:
    """Fill the day's empty slots. Returns how many slots were filled."""
    from clipping.plan import series as SR
    key = SL.day_key(day)
    used = [moments(by_path(rows, s["video_path"]))
            for slot_list in SL.get_day(key).values() for s in slot_list
            if s["video_path"] and by_path(rows, s["video_path"])]
    filled = 0
    for ch, slot_list in SL.get_day(key).items():
        for s in slot_list:
            if s["video_path"] or s["state"] != "planned":
                continue
            for row in sorted(candidates(rows, ch), key=_part_order):
                m = moments(row)
                if any(same_moment(m, u) for u in used):
                    continue
                if not SR.ready_for_day(row, rows, key, planned_days(), is_posted):
                    continue                      # an earlier part has to go out first
                SL.put_video(key, ch, s["slot"], row["video_path"])
                used.append(m)
                filled += 1
                break
    return filled


def clear_day(day: date | str) -> None:
    for ch, slot_list in SL.get_day(day).items():
        for s in slot_list:
            if s["video_path"] and s["state"] == "planned":
                SL.put_video(day, ch, s["slot"], "")


# ================================================================ the plan, as the screen shows it
def describe_slot(slot: dict, rows: list[dict]) -> dict:
    """Everything the screen shows for one slot."""
    row = by_path(rows, slot["video_path"]) if slot["video_path"] else None
    out = {**slot, "row": row, "title": "", "length": 0.0, "cover": "", "check": NONE, "reason": "",
           "lagos_joburg": SL.other_times(slot["day"], slot["time"]), "targets": list(TARGETS)}
    if slot["video_path"] and not row:
        out["reason"] = "This video is no longer in the upload list."
    if row:
        out.update(title=title_of(row), length=float(row.get("duration") or 0), cover=row.get("thumbnail_path") or "")
        out["check"], out["reason"] = check_for(row)
        out["review"] = phone_review(row)
        out["targets"] = [t for t in TARGETS if _target_on(t)]
    return out


def _target_on(target: str) -> bool:
    return SL.settings().get("targets", {}).get(target, True)


# ================================================================ the phone (phase 12)
def phone_review(row: dict) -> dict | None:
    """What was decided on the phone for this Short: {"status": "approved"|"fix", "note"} or None."""
    try:
        from clipping.companion import server
        return server.reviews().get(row["video_path"])
    except Exception:  # noqa: BLE001
        return None


# ================================================================ pinned comment (phase 9b)
def pinned_draft(row: dict) -> str:
    """The saved pinned comment draft of the Short's edit, else a plain one."""
    from clipping.plan import series as SR
    try:
        from clipping.editor import project as P
        project, _ = P.load(row.get("edit_folder") or "")
    except Exception:  # noqa: BLE001
        return "What would you have done here? Tell me below."
    return SR.pinned_for(project) or SR.fallback_pinned(project)


def studio_link_for(row: dict) -> str:
    """YouTube Studio's comments page for the video, once it has been sent to YouTube."""
    from clipping.plan import series as SR
    vid = row.get("youtube_video_id") or next(
        (p["result_id"] for p in reversed(SL.posts_for(row["video_path"]))
         if p["target"] == "youtube" and p["result_id"] and p["privacy"] != "test"), "")
    return SR.studio_link(vid) if vid else ""


# ================================================================ scheduling
def token_file(channel: str, repo: str | None = None) -> str:
    """This channel's own sign-in file if it has one (phase 10), else the single one."""
    repo = repo or REPO_DIR
    slug = channel.strip().lower().replace(" ", "_")
    own = os.path.join(repo, ".credentials", f"youtube_token_{slug}.json")
    return own if os.path.isfile(own) else os.path.join(repo, ".credentials", "youtube_token.json")


def postiz_accounts(client, channel: str) -> list[dict]:
    """The enabled Postiz accounts for TikTok, Reels and Facebook (not YouTube: that goes direct).
    If some account names mention the channel ("GTA 6 Clips"), only those are used."""
    from clipping.integrations import postiz as PZ
    usable = [c for c in PZ.pick_channels(client.channels(), None) if PZ.short_name(c) != "youtube"]
    named = [c for c in usable if channel.lower() in str(c.get("name", "")).lower()]
    return named or usable


def build_actions(day_keys: list[str], rows: list[dict], test: bool = False, now: datetime | None = None,
                  postiz_client=None, repo: str | None = None) -> list[dict]:
    """The dry run: one action per filled slot with what goes where and when. Nothing is sent."""
    now = now or datetime.now(timezone.utc)
    pz_error, pz_client = "", postiz_client
    if pz_client is None:
        try:
            from clipping.integrations import postiz as PZ
            pz_client = PZ.Client()
        except Exception as e:  # noqa: BLE001
            pz_error = str(e)
    actions = []
    for key in day_keys:
        for ch, slot_list in SL.get_day(key).items():
            for s in slot_list:
                if not s["video_path"] or s["state"] != "planned":
                    continue
                row = by_path(rows, s["video_path"])
                when = SL.slot_datetime(key, s["time"])
                a = {"day": key, "channel": ch, "slot": s["slot"], "video_path": s["video_path"], "when": when,
                     "title": title_of(row) if row else "", "kids": bool(row and row.get("made_for_kids")),
                     "steps": [], "skip": ""}
                if not row:
                    a["skip"] = "This video is no longer in the upload list."
                elif when <= now:
                    a["skip"] = "This slot's time has already passed."
                else:
                    _steps(a, row, ch, test, pz_client, pz_error, repo)
                a["send"] = [st for st in a["steps"] if st["send"]]
                actions.append(a)
    return actions


def _steps(a: dict, row: dict, ch: str, test: bool, pz_client, pz_error: str, repo: str) -> None:
    when = a["when"].astimezone(ZoneInfo(SL.TZ)).strftime("%a %d %b %H:%M")
    steps = a["steps"]
    if _target_on("youtube"):
        if sent_to_youtube(row, repo):
            steps.append({"target": "youtube", "send": False, "text": "YouTube: already sent, skipped."})
        elif not os.path.isfile(token_file(ch, repo)):
            steps.append({"target": "youtube", "send": False,
                          "text": "YouTube: no sign-in file. Run python youtube_uploader/generate_youtube_token.py."})
        else:
            kids = ", made for kids" if a["kids"] else ""
            text = (f"YouTube: private, no publish time (test){kids}." if test else
                    f"YouTube: private, goes public {when} (Nairobi){kids}.")
            steps.append({"target": "youtube", "send": True, "text": text})
    wanted = [t for t in ("tiktok", "instagram", "facebook") if _target_on(t) and not (test and t != "tiktok")]
    if wanted:
        from clipping.integrations import postiz as PZ
        if pz_client is None:
            steps.append({"target": "postiz", "send": False, "text": f"TikTok, Reels, Facebook: {pz_error or 'Postiz is not set up.'}"})
        else:
            try:
                accounts = [c for c in postiz_accounts(pz_client, ch) if PZ.short_name(c) in wanted]
            except Exception as e:  # noqa: BLE001
                accounts, pz_error = [], str(e)
            done = PZ.sent_to(row) if accounts else set()
            todo = [c for c in accounts if str(c["id"]) not in done]
            if todo:
                names = ", ".join(f"{TARGET_NAMES.get(PZ.short_name(c), PZ.short_name(c))} ({c.get('name')})" for c in todo)
                steps.append({"target": "postiz", "send": True, "accounts": todo,
                              "text": f"{names}: {'TikTok only me (test)' if test else 'scheduled ' + when}."})
            elif accounts:
                steps.append({"target": "postiz", "send": False, "text": "TikTok, Reels, Facebook: already sent, skipped."})
            else:
                steps.append({"target": "postiz", "send": False,
                              "text": f"TikTok, Reels, Facebook: no account in Postiz. {pz_error}".strip()})
    if not steps:
        a["skip"] = "No place is switched on for this Short."


def describe_actions(actions: list[dict], warnings: list[str] | None = None) -> str:
    """The dry run in words."""
    if not actions:
        return "Nothing to schedule: no slot has a Short in it."
    lines = []
    for w in warnings or []:
        lines.append(f"⚠ {w}")
    for a in actions:
        when = a["when"].astimezone(ZoneInfo(SL.TZ)).strftime("%a %d %b %H:%M")
        lines.append(f"{a['channel']} · {when} · {a['title'] or a['video_path']}")
        if a["skip"]:
            lines.append(f"    Skipped: {a['skip']}")
        for st in a["steps"]:
            lines.append(f"    {'•' if st['send'] else '–'} {st['text']}")
    return "\n".join(lines)


def schedule(actions: list[dict], root: str, test: bool = False, youtube_factory: Callable | None = None,
             postiz_client=None, log=print) -> list[dict]:
    """Send what the dry run showed. Returns one result per action (``ok``, ``errors``)."""
    from clipping.editor import batch
    from clipping.integrations import postiz as PZ
    from youtube_uploader import uploader as YU
    rows = batch.load_manifest(root)
    results, services = [], {}
    for a in actions:
        res = {"video_path": a["video_path"], "channel": a["channel"], "ok": [], "errors": []}
        results.append(res)
        row = by_path(rows, a["video_path"])
        if a["skip"] or row is None or not a["send"]:
            continue
        when_iso = a["when"].isoformat()
        for st in a["send"]:
            try:
                if st["target"] == "youtube":
                    if sent_to_youtube(row):          # re-check: never twice
                        res["errors"].append("YouTube: already sent.")
                        continue
                    yt = services.get(a["channel"])
                    if yt is None:
                        yt = services[a["channel"]] = (youtube_factory or
                                                       (lambda c: YU.get_youtube_service(token_file(c))))(a["channel"])
                    item = dict(row, made_for_kids=bool(row.get("made_for_kids")))
                    out = YU.upload_video_to_youtube(yt, item, None if test else a["when"], privacy_status="private")
                    SL.record_post(a["video_path"], a["channel"], a["day"], a["slot"], "youtube", when_iso,
                                   out["video_id"], "test" if test else "private+publishAt")
                    if not test:
                        row.update(youtube_upload_status="uploaded", youtube_video_id=out["video_id"],
                                   youtube_url=out["youtube_url"],
                                   youtube_scheduled_publish_utc=out["scheduled_publish_utc"],
                                   youtube_uploaded_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
                    if not test:                      # phase 10: title and cover tests start with the first title
                        from clipping.analytics import titles as TT
                        TT.start(out["video_id"], a["channel"], row.get("title_options") or [],
                                 row.get("cover_options") or [], a["when"].replace(tzinfo=None))
                    res["ok"].append(f"YouTube {out['youtube_url']}")
                else:
                    client = postiz_client or PZ.Client()
                    before = dict(row.get("postiz") or {})
                    PZ.send_row(client, row, st["accounts"], None if test else a["when"],
                                TEST_TIKTOK_PRIVACY if test else "PUBLIC_TO_EVERYONE", "private")
                    for c in st["accounts"]:
                        SL.record_post(a["video_path"], a["channel"], a["day"], a["slot"], PZ.short_name(c), when_iso,
                                       str((row.get("postiz") or {}).get(str(c["id"]), {}).get("post_id") or ""),
                                       "test" if test else "scheduled")
                    if test:                          # a test must not use up the real Postiz send
                        row["postiz"] = before
                        if not before:
                            row.pop("postiz")
                    res["ok"].append(st["text"])
            except Exception as e:  # noqa: BLE001 - one failure must not stop the others
                res["errors"].append(f"{TARGET_NAMES.get(st['target'], 'Postiz')}: {e}")
                log(f"Not sent {a['title']!r}: {e}")
            finally:
                batch._save_manifest(root, rows)
        if res["ok"] and not res["errors"] and not test:
            SL.mark(a["day"], a["channel"], a["slot"], "scheduled")
    return results
