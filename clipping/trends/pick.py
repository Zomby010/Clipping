"""
clipping.trends.pick — the morning list: what to clip, for which channel, and why.

Claude reads the list and suggests the top 10, each with the channel it fits, why, and the moment to
look for. Without Claude the list is sorted by views per hour since upload.
"""

from __future__ import annotations

from clipping.plan import slots as SL

SCHEMA = {"type": "object", "properties": {"picks": {"type": "array", "maxItems": 10, "items": {
    "type": "object", "properties": {"id": {"type": "string"}, "channel": {"type": "string"},
                                     "why": {"type": "string"}, "moment": {"type": "string"}},
    "required": ["id", "channel", "why", "moment"], "additionalProperties": False}}},
    "required": ["picks"], "additionalProperties": False}
GUESS = {"gaming": "GTA 6", "sports": "Sports"}


def fallback(videos: list[dict], n: int = 10) -> list[dict]:
    ranked = sorted(videos, key=lambda v: (v.get("per_hour") or 0, v.get("views") or 0), reverse=True)[:n]
    out = []
    for v in ranked:
        ch = next((GUESS[c] for c in v.get("categories", []) if c in GUESS), v.get("channel_hint", ""))
        out.append({"id": v["id"], "channel": ch, "why": "Most views per hour since it went up.", "moment": ""})
    return out


def prompt(videos: list[dict]) -> str:
    rows = "\n".join(f"{v['id']} | {v['title']} | {v['creator']} | {v['views']:,} views | "
                     f"{','.join(v['regions']) or v.get('source', '')} | {','.join(v['categories'])}" for v in videos[:60])
    return ("You pick what to clip for three YouTube Shorts channels: Kids, Sports and GTA 6 (gaming). "
            "From this list of popular and new videos choose the 10 best to clip today. For each give: id, the channel it "
            "fits (Kids, Sports or GTA 6), one short reason, and the kind of moment to look for. "
            f"Only use ids from the list.\n\n{rows}\n\nReturn JSON with \"picks\".")


def top10(videos: list[dict], settings=None, asker=None) -> tuple[list[dict], str]:
    """(picks, note). The note says when the plain fallback was used."""
    if not videos:
        return [], ""
    try:
        from clipping.editor import review
        raw = review._ask(prompt(videos), SCHEMA, settings, asker)
        ids = {v["id"] for v in videos}
        picks = [p for p in (raw or {}).get("picks", []) if p.get("id") in ids][:10]
        for p in picks:
            if p.get("channel") not in SL.CHANNELS:
                p["channel"] = ""
        if picks:
            return picks, ""
    except Exception:  # noqa: BLE001 - Claude not there: sort by views per hour
        pass
    return fallback(videos), "Claude wasn't available, so this list is sorted by views per hour."
