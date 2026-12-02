"""
clipping.transcripts.search — find a line in any video (upgrade phase 11).

"six stars" in quotes finds that exact phrase; words without quotes must all be there, in any
order. Filter by creator or channel. Each hit says the video, the time and a few words around it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from clipping.transcripts import index

QUOTED = re.compile(r'"([^"]+)"')


def match_query(text: str) -> str:
    """User text to an FTS5 query: quoted phrases stay phrases, other words are ANDed. Safe against
    FTS syntax (AND, NEAR, *, parentheses are all just words)."""
    parts = [f'"{p.strip()}"' for p in QUOTED.findall(text) if p.strip()]
    rest = QUOTED.sub(" ", text)
    for w in re.findall(r"\w+", rest, flags=re.UNICODE):
        parts.append(f'"{w}"')
    return " ".join(parts)


@dataclass
class Hit:
    video_path: str
    start: float
    end: float
    words: str
    around: str
    source: str
    creator: str
    channel: str

    @property
    def time(self) -> str:
        s = int(self.start)
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def search(text: str, creator: str = "", channel: str = "", limit: int = 100) -> list[Hit]:
    q = match_query(text)
    if not q:
        return []
    sql = ("SELECT rowid, words, video_path, source, creator, channel, start, end, origin FROM transcript_lines "
           "WHERE transcript_lines MATCH ?")
    args: list = [q]
    if creator:
        sql += " AND creator LIKE ?"
        args.append(f"%{creator}%")
    if channel:
        sql += " AND channel = ?"
        args.append(channel)
    sql += " ORDER BY rank LIMIT ?"
    args.append(int(limit))
    conn = index.connect()
    try:
        rows = conn.execute(sql, args).fetchall()
        hits = []
        for r in rows:
            near = conn.execute("SELECT words FROM transcript_lines WHERE origin=? AND start BETWEEN ? AND ? ORDER BY start",
                                (r["origin"], float(r["start"]) - 6, float(r["end"]) + 6)).fetchall()
            hits.append(Hit(r["video_path"], float(r["start"]), float(r["end"]), r["words"],
                            " … ".join(n["words"] for n in near) if len(near) > 1 else r["words"],
                            r["source"] or "", r["creator"] or "", r["channel"] or ""))
    finally:
        conn.close()
    return sorted(hits, key=lambda h: (h.video_path, h.start))


def creators() -> list[str]:
    conn = index.connect()
    try:
        return [r[0] for r in conn.execute("SELECT DISTINCT creator FROM transcript_lines WHERE creator != '' ORDER BY creator")]
    finally:
        conn.close()
