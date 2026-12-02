"""
clipping.plan.series — series tracker and pinned comments (upgrade phase 9b).

A series is a run of Shorts on one story (a GTA 6 heist in parts). An edit is part of
a series when ``project.series`` is ``{"name", "part", "teaser", "pinned"}``. The part
number feeds the title bar ("Part N", ``project.frame["part"]``), the YouTube title
("... (Part 3)") and an ending line ("Part 4 tomorrow") at the end of the description.

Every series edit is also kept in ``clipping.db`` (``series_parts``), so the next part's
number can be filled in for you and the plan can keep the parts in order.

The YouTube API can't pin a comment, so a draft is written for you to copy, with a link
to the video in YouTube Studio.
"""

from __future__ import annotations

import os
import re
from datetime import datetime

from clipping.downloader import history as H

MIGRATION = "series_v1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS series_parts (
  edit_folder TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  channel TEXT,
  part INTEGER NOT NULL,
  title TEXT,
  at TEXT
);
CREATE INDEX IF NOT EXISTS series_parts_name ON series_parts(name, channel);
"""
PART_RE = re.compile(r"\(\s*part\s*\d+\s*\)\s*$", re.I)


def connect():
    conn = H.connect()
    if not conn.execute("SELECT 1 FROM meta WHERE key=?", (MIGRATION,)).fetchone():
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                     (MIGRATION, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    return conn


# ================================================================ the kept list
def names(channel: str | None = None) -> list[str]:
    conn = connect()
    try:
        if channel:
            rows = conn.execute("SELECT DISTINCT name FROM series_parts WHERE channel=? ORDER BY name", (channel,))
        else:
            rows = conn.execute("SELECT DISTINCT name FROM series_parts ORDER BY name")
        return [r[0] for r in rows]
    finally:
        conn.close()


def parts(name: str, channel: str | None = None) -> list[dict]:
    conn = connect()
    try:
        q, args = "SELECT * FROM series_parts WHERE name=?", [name]
        if channel:
            q, args = q + " AND channel=?", args + [channel]
        return [dict(r) for r in conn.execute(q + " ORDER BY part, at", args)]
    finally:
        conn.close()


def next_part(name: str, channel: str | None = None, folder: str | None = None) -> int:
    """The last part of this series plus one (1 for a new series). ``folder`` is the edit
    being numbered, so it doesn't count itself."""
    own = os.path.normpath(folder) if folder else ""
    done = [p["part"] for p in parts(name, channel) if p["edit_folder"] != own]
    return max(done, default=0) + 1


def lookup(folder: str | None) -> dict | None:
    if not folder:
        return None
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM series_parts WHERE edit_folder=?", (os.path.normpath(folder),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _keep(project, folder: str | None) -> None:
    if not folder:
        return
    s = project.series or {}
    conn = connect()
    try:
        conn.execute("DELETE FROM series_parts WHERE edit_folder=?", (os.path.normpath(folder),))
        if s.get("name"):
            conn.execute("INSERT INTO series_parts (edit_folder, name, channel, part, title, at) VALUES (?,?,?,?,?,?)",
                         (os.path.normpath(folder), s["name"], project.channel, int(s["part"]), project.title,
                          datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    finally:
        conn.close()


# ================================================================ in the edit
def get(project) -> dict:
    s = getattr(project, "series", None)
    return s if isinstance(s, dict) and s.get("name") else {}


def set_series(project, folder: str | None, name: str, part: int | None = None) -> dict:
    """Make the edit part ``part`` of ``name`` (the next number when ``part`` is empty).
    The title bar's "Part N" follows."""
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("Give the series a name.")
    part = int(part) if part else next_part(name, project.channel, folder)
    if part < 1:
        raise ValueError("The part number starts at 1.")
    old = project.series if isinstance(project.series, dict) else {}
    project.series = {"name": name, "part": part,
                      "teaser": old.get("teaser", "") if old.get("name") == name else "",
                      "pinned": old.get("pinned", "") if old.get("name") == name else ""}
    project.frame = {**(project.frame or {}), "part": part}
    _keep(project, folder)
    return project.series


def clear_series(project, folder: str | None) -> None:
    project.series = {}
    _keep(project, folder)


def with_part(title: str, part: int, limit: int = 100) -> str:
    """"Heist" -> "Heist (Part 3)", cut so the part still fits. Not added twice."""
    title = (title or "").strip()
    if PART_RE.search(title):
        return title[:limit]
    suffix = f" (Part {int(part)})"
    return title[:max(0, limit - len(suffix))].rstrip() + suffix


def series_title(project, title: str, limit: int = 100) -> str:
    s = get(project)
    return with_part(title, s["part"], limit) if s else title[:limit]


def default_teaser(part: int) -> str:
    return f"Part {int(part) + 1} tomorrow."


def ending(project) -> str:
    """The closing line for the end of the description (empty outside a series)."""
    s = get(project)
    if not s:
        return ""
    return (s.get("teaser") or "").strip()


# ================================================================ Claude: teaser and pinned comment
TEASER_SCHEMA = {"type": "object", "properties": {"teaser": {"type": "string"}},
                 "required": ["teaser"], "additionalProperties": False}
PINNED_SCHEMA = {"type": "object", "properties": {"comment": {"type": "string"}},
                 "required": ["comment"], "additionalProperties": False}


def _story(project) -> str:
    bits = [f"Title: {project.title}", f"Channel: {project.channel}"]
    hook = (project.hook or {}).get("text")
    if hook:
        bits.append(f"Hook: {hook}")
    lines = [l.get("text", "") for l in (project.script_lines or []) if l.get("text")]
    if lines:
        bits.append("Voice-over: " + " ".join(lines)[:700])
    return "\n".join(bits)


def _ask(prompt, schema, settings, asker):
    from clipping.editor import review
    return review._ask(prompt, schema, settings, asker)


def write_teaser(project, settings=None, asker=None) -> str:
    """A short "Part N+1 tomorrow" line. Falls back to a plain line when Claude can't help."""
    s = get(project)
    if not s:
        raise ValueError("This edit isn't part of a series.")
    fallback = default_teaser(s["part"])
    prompt = (f"This is part {s['part']} of the series \"{s['name']}\", a YouTube Short.\n{_story(project)}\n\n"
              f"Write one short line (under 80 characters) that makes people come back for part {s['part'] + 1} "
              f"tomorrow. It must say what part is next. No hashtags, no emoji spam. Return JSON with \"teaser\".")
    try:
        text = str((_ask(prompt, TEASER_SCHEMA, settings, asker) or {}).get("teaser", "")).strip()
    except Exception:  # noqa: BLE001 - no Claude: the plain line is fine
        text = ""
    text = text[:120] or fallback
    project.series = {**s, "teaser": text}
    return text


def fallback_pinned(project) -> str:
    s = get(project)
    if s:
        return f"Part {s['part'] + 1} is coming tomorrow. What do you think happens next? Tell me below."
    return "What would you have done here? Tell me below."


def write_pinned(project, settings=None, asker=None) -> str:
    """A pinned comment draft: a question that gets replies, or a pointer to the next part."""
    s = get(project)
    nxt = (f"It is part {s['part']} of the series \"{s['name']}\"; point to part {s['part'] + 1} if that fits. "
           if s else "")
    prompt = (f"Write one pinned comment (under 150 characters) for a YouTube Short.\n{_story(project)}\n{nxt}\n"
              "Prefer a question that gets replies. No hashtags. Return JSON with \"comment\".")
    try:
        text = str((_ask(prompt, PINNED_SCHEMA, settings, asker) or {}).get("comment", "")).strip()
    except Exception:  # noqa: BLE001
        text = ""
    text = text[:300] or fallback_pinned(project)
    project.series = {**s, "pinned": text} if s else project.series
    if not s:
        project.review = {**(project.review or {}), "pinned": text}
    return text


def pinned_for(project) -> str:
    s = get(project)
    return (s.get("pinned") if s else (project.review or {}).get("pinned")) or ""


def studio_link(video_id: str) -> str:
    return f"https://studio.youtube.com/video/{video_id}/comments"


# ================================================================ the plan keeps parts in order
def series_of(row: dict) -> tuple[str, int] | None:
    """(series name, part) of an upload list row: its own keys, else what the edit was kept as."""
    if row.get("series") and row.get("series_part"):
        return str(row["series"]), int(row["series_part"])
    kept = lookup(row.get("edit_folder"))
    return (kept["name"], int(kept["part"])) if kept else None


def _same_series(a: tuple, b: tuple, ra: dict, rb: dict) -> bool:
    return a[0] == b[0] and (ra.get("channel") or "") == (rb.get("channel") or "")


def ready_for_day(row: dict, rows: list[dict], day: str, planned: dict[str, str], posted) -> bool:
    """May this part go on ``day``? Every earlier part that exists must be posted already or
    planned on an earlier day. ``planned`` is {video_path: day}; ``posted`` tells if a row went out."""
    me = series_of(row)
    if not me:
        return True
    for other in rows:
        if other is row:
            continue
        o = series_of(other)
        if not o or not _same_series(me, o, row, other) or o[1] >= me[1]:
            continue
        if posted(other):
            continue
        when = planned.get(other["video_path"])
        if not when or when >= day:
            return False
    return True


def order_warnings(rows: list[dict], slots: list[dict], posted) -> list[str]:
    """Warnings for the plan: a part planned before the part before it, or with that part
    nowhere in the plan. ``slots`` are the slot dicts that have a Short ({day, time, video_path, ...})."""
    by_path = {r["video_path"]: r for r in rows}
    when = {s["video_path"]: (s["day"], s["time"]) for s in slots if s["video_path"] in by_path}
    out = []
    for path, at in sorted(when.items(), key=lambda kv: kv[1]):
        row = by_path[path]
        me = series_of(row)
        if not me:
            continue
        for other in rows:
            o = series_of(other)
            if other is row or not o or not _same_series(me, o, row, other) or o[1] >= me[1]:
                continue
            if posted(other) and other["video_path"] not in when:
                continue
            ot = when.get(other["video_path"])
            title = row.get("youtube_title_final") or os.path.basename(path)
            if ot is None:
                out.append(f"\"{title}\" is part {me[1]} of {me[0]}, but part {o[1]} isn't posted or planned yet.")
            elif ot > at:
                out.append(f"\"{title}\" (part {me[1]} of {me[0]}) would post before part {o[1]}.")
    return sorted(set(out))
