"""
clipping.transcripts.index — the full-text index of every transcript (upgrade phase 11).

SQLite FTS5 in ``clipping.db``: one row per caption line with the video's path, where it came
from (the Downloader's site and id), the creator, the start and end time and the words.
Adding the same transcript again replaces its rows, so nothing is ever listed twice.

Not a ``clipping/library/`` folder: ``clipping/library.py`` already exists.
"""

from __future__ import annotations

import glob
import json
import os
import re
from datetime import datetime

from clipping.downloader import history as H

MIGRATION = "transcripts_v1"
SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS transcript_lines USING fts5(
  words, video_path UNINDEXED, source UNINDEXED, creator UNINDEXED, channel UNINDEXED,
  start UNINDEXED, end UNINDEXED, origin UNINDEXED, tokenize='unicode61 remove_diacritics 2'
);
CREATE TABLE IF NOT EXISTS transcript_files (origin TEXT PRIMARY KEY, lines INTEGER, at TEXT);
"""
VIDEO_EXT = (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi")
TIME_RE = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")


def connect():
    conn = H.connect()
    if not conn.execute("SELECT 1 FROM meta WHERE key=?", (MIGRATION,)).fetchone():
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                     (MIGRATION, datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    return conn


# ================================================================ reading transcripts
def _secs(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000


def parse_srt(text: str) -> list[tuple[float, float, str]]:
    """(start, end, words) for each caption of a .srt or .vtt file."""
    out = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = [l for l in block.split("\n") if l.strip()]
        for i, l in enumerate(lines):
            m = TIME_RE.search(l)
            if m:
                words = " ".join(re.sub(r"<[^>]+>", "", t).strip() for t in lines[i + 1:]).strip()
                if words:
                    g = m.groups()
                    out.append((_secs(*g[:4]), _secs(*g[4:]), words))
                break
    return out


def group_words(words: list[dict], max_words: int = 8, max_gap: float = 0.8) -> list[tuple[float, float, str]]:
    """Word timings ({"word", "src_start", "src_end"}) to caption-sized lines."""
    out, cur = [], []
    for w in sorted(words, key=lambda w: w["src_start"]):
        if cur and (len(cur) >= max_words or w["src_start"] - cur[-1]["src_end"] > max_gap):
            out.append((cur[0]["src_start"], cur[-1]["src_end"], " ".join(x["word"] for x in cur)))
            cur = []
        cur.append(w)
    if cur:
        out.append((cur[0]["src_start"], cur[-1]["src_end"], " ".join(x["word"] for x in cur)))
    return out


# ================================================================ what we know about a video
def note_for(video_path: str) -> dict:
    """The Downloader's note next to the video: source link, site and id, creator."""
    stem = os.path.splitext(video_path or "")[0]
    try:
        with open(stem + ".clipping.json", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    creators = data.get("creators") or [data.get("creator") or data.get("uploader") or ""]
    return {"source": data.get("url") or (f"{data.get('site')}:{data.get('id')}" if data.get("id") else ""),
            "creator": ", ".join(c for c in creators if c)}


def guess_video(srt_path: str) -> str:
    """The video a caption file belongs to, or "" when it can't be found."""
    folder, name = os.path.split(srt_path)
    stem = os.path.splitext(name)[0]
    stems = [stem, re.sub(r"\.[A-Za-z-]{2,8}$", "", stem)]          # "Video.en" -> "Video"
    parents = [folder, os.path.dirname(folder), os.path.join(os.path.dirname(folder), "Videos")]
    for d in parents:
        for s in stems:
            for ext in VIDEO_EXT:
                if os.path.isfile(os.path.join(d, s + ext)):
                    return os.path.join(d, s + ext)
    if stem.startswith("captions"):                                 # an exported edit: the video in its folder
        found = [f for f in glob.glob(os.path.join(folder, "*")) if f.lower().endswith(VIDEO_EXT)]
        if found:
            return sorted(found)[0]
    return ""


# ================================================================ adding
def add_lines(video_path: str, lines: list[tuple[float, float, str]], origin: str, source: str = "",
              creator: str = "", channel: str = "") -> int:
    """Index the lines of one transcript, replacing what ``origin`` had before."""
    note = note_for(video_path)
    source, creator = source or note.get("source", ""), creator or note.get("creator", "")
    conn = connect()
    try:
        conn.execute("DELETE FROM transcript_lines WHERE origin=?", (origin,))
        conn.executemany(
            "INSERT INTO transcript_lines (words, video_path, source, creator, channel, start, end, origin) "
            "VALUES (?,?,?,?,?,?,?,?)",
            [(t, video_path, source, creator, channel, float(a), float(b), origin) for a, b, t in lines if t.strip()])
        conn.execute("INSERT OR REPLACE INTO transcript_files (origin, lines, at) VALUES (?,?,?)",
                     (origin, len(lines), datetime.now().isoformat(timespec="seconds")))
        conn.commit()
    finally:
        conn.close()
    return len(lines)


def add_srt(srt_path: str, video_path: str | None = None, channel: str = "", **meta) -> int:
    """Index a .srt/.vtt file. Without ``video_path`` the video is looked for next to it."""
    video = video_path or guess_video(srt_path)
    if not video:
        return 0
    try:
        with open(srt_path, encoding="utf-8", errors="replace") as f:
            lines = parse_srt(f.read())
    except OSError:
        return 0
    return add_lines(video, lines, os.path.abspath(srt_path), channel=channel, **meta)


def add_words(video_path: str, words: list[dict], start: float, end: float, channel: str = "") -> int:
    """Index the words Whisper found in a range of a source video (the editor's captions)."""
    lines = group_words(words)
    return add_lines(video_path, lines, f"words:{os.path.abspath(video_path)}:{start:.1f}-{end:.1f}", channel=channel)


def quietly(fn, *args, **kw) -> int:
    """For the apps: index without ever stopping what they are doing."""
    try:
        return fn(*args, **kw)
    except Exception:  # noqa: BLE001
        return 0


# ================================================================ rebuild
def default_roots() -> list[str]:
    from clipping.gui.home_app import REPO_DIR, _editor_folders
    roots = [os.path.join(REPO_DIR, "My Clips")]
    try:
        f = _editor_folders()
        roots += [f["ready_to_post"], f["my_edits"]]
    except Exception:  # noqa: BLE001
        pass
    try:
        from clipping.downloader import settings as DS
        d = DS.load().get("folder") if hasattr(DS, "load") else None
        if d:
            roots.append(d)
    except Exception:  # noqa: BLE001
        pass
    roots.append(os.path.expanduser("~/Downloads"))
    return [r for r in dict.fromkeys(roots) if os.path.isdir(r)]


def rebuild(roots: list[str] | None = None, progress=None) -> dict:
    """Add every .srt/.vtt under the folders (My Clips, Ready to post, My Edits, the Downloader's folder)
    and the saved words of each edit. Safe to run again: nothing is listed twice."""
    seen = {"files": 0, "lines": 0, "skipped": 0}
    for root in roots or default_roots():
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                low = name.lower()
                if not low.endswith((".srt", ".vtt")):
                    continue
                n = add_srt(os.path.join(dirpath, name))
                seen["files" if n else "skipped"] += 1
                seen["lines"] += n
                if progress:
                    progress(seen)
    return seen


def count() -> int:
    conn = connect()
    try:
        return conn.execute("SELECT COUNT(*) FROM transcript_lines").fetchone()[0]
    finally:
        conn.close()
