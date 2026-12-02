"""
clipping.editor.post_checks — Ready to post? (upgrade phase 7)

Three checks, shown together as one green, amber or red panel before export:

  hook score      Claude looks at the first 3 seconds (pictures, the hook, captions
                  and the first voice line) and scores the hook 1 to 10 with one
                  concrete fix. Every score is kept (``hook_scores`` in clipping.db),
                  so once real "stayed to watch" numbers come in, Claude sees how
                  its earlier guesses did.
  own work        how much of the Short is your own work: time under your voice-over,
                  how much of the original sound is kept, the longest stretch of
                  untouched source, music heard in the source, your own captions and
                  layout. Scored 0 to 100 with what to change.
  repeats         was a moment (same video and time, or a look-alike picture)
                  already exported on any channel? Every export remembers its
                  moments (``posted_moments`` in clipping.db).

No Claude is needed for the last two; they take a few seconds.
"""

from __future__ import annotations

import hashlib
import json
import os
import struct
import subprocess
from dataclasses import dataclass, field
from datetime import datetime

from clipping.editor import captions as C
from clipping.editor import script as S
from clipping.editor import timeline

GREEN, AMBER, RED, NONE = "green", "amber", "red", "none"
COLOUR_WORDS = {GREEN: "Good to go", AMBER: "Worth a look", RED: "Fix before posting", NONE: "Not checked"}
HOOK_SECONDS = 3.0
STEP = 0.1                    # seconds between samples when measuring the cut
LOOKALIKE_BITS = 6            # picture fingerprints this close (of 64) look the same
SAME_MOMENT_SHARE = 0.5       # this much of a moment overlapping an old one is a repeat
MUSIC_MAX_SECONDS = 60.0      # the sound scan listens to at most this much

_SCHEMA = """
CREATE TABLE IF NOT EXISTS posted_moments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_key TEXT NOT NULL,
  source_name TEXT,
  start REAL,
  end REAL,
  hashes TEXT,
  channel TEXT,
  edit_title TEXT,
  edit_folder TEXT,
  at TEXT
);
CREATE INDEX IF NOT EXISTS posted_moments_source ON posted_moments(source_key);
CREATE TABLE IF NOT EXISTS hook_scores (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  edit_folder TEXT,
  channel TEXT,
  title TEXT,
  hook TEXT,
  score INTEGER,
  fix TEXT,
  at TEXT,
  video_path TEXT,
  stayed_pct REAL
);
"""


def _conn():
    from clipping.downloader import history as H
    conn = H.connect()
    conn.executescript(_SCHEMA)
    return conn


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ================================================================ helpers
def _own_segments(project):
    """(index, segment, source) for footage of yours: not inserted reactions or brand stings."""
    out = []
    for i, seg in enumerate(project.segments):
        src = project.source(seg.source_id)
        if src is None or seg.reaction or (src.kind or "") == "reaction" or (src.kind or "").startswith("brand-"):
            continue
        out.append((i, seg, src))
    return out


def voice_spans(project) -> list[tuple[float, float]]:
    """When your voice-over plays (made or still to be made), in edit seconds."""
    S.refresh(project)
    spans = []
    for ln in S.visible(project):
        if not (ln.get("text") or "").strip() and not ln.get("audio"):
            continue
        a = float(ln.get("start") or 0.0)
        spans.append((a, a + S.line_duration(ln)))
    return sorted(spans)


def _inside(t: float, spans) -> bool:
    return any(a <= t < b for a, b in spans)


def _layout_used(project) -> list[str]:
    from clipping.editor import layouts
    used = []
    modes = {seg.framing.mode for _i, seg, _s in _own_segments(project)}
    if "split" in modes:
        used.append("split screen")
    if "pip" in modes:
        used.append("picture in picture")
    look = layouts.frame_look(project)
    if look.get("title") and look["title"] != "off":
        used.append("title bar")
    if look.get("border"):
        used.append("border")
    if any((seg.framing.zoom or 1.0) > 1.05 or seg.keys for _i, seg, _s in _own_segments(project)):
        used.append("zooms")
    if (project.logo or {}).get("path"):
        used.append("logo")
    return used


# ================================================================ own work
@dataclass
class OwnWork:
    score: int
    colour: str
    voice_share: float          # part of the Short under your voice-over
    original_share: float       # part where the source's own sound plays on its own
    longest_untouched: float    # seconds
    music: bool                 # music heard in the source sound you keep
    captions: bool
    layout: list[str]
    tips: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (f"{self.score}/100: voice-over on {round(self.voice_share * 100)}% of it, "
                f"source sound alone {round(self.original_share * 100)}%, "
                f"longest untouched stretch {self.longest_untouched:.0f} s")


def music_in(samples: list[int], rate: int = 8000) -> bool:
    """Does this sound look like music (steady, with hardly any quiet gaps) rather
    than talking or game noise? ``samples`` are 16-bit mono."""
    frame = rate // 20                                   # 50 ms
    n = len(samples) // frame
    if n < 80:                                           # under 4 s: can't tell
        return False
    rms = []
    for k in range(n):
        chunk = samples[k * frame:(k + 1) * frame]
        rms.append((sum(x * x for x in chunk) / frame) ** 0.5)
    mean = sum(rms) / n
    if mean < 300:                                       # nearly silent
        return False
    quiet = sum(1 for r in rms if r < 0.5 * mean) / n
    return quiet < 0.08


def _read_audio(path: str, start: float, seconds: float, rate: int = 8000) -> list[int]:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{seconds:.3f}",
           "-i", path, "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"]
    try:
        raw = subprocess.run(cmd, capture_output=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    count = len(raw) // 2
    return list(struct.unpack(f"<{count}h", raw[:count * 2])) if count else []


def scan_music(project) -> bool:
    """Listen to the source sound you keep (up to a minute) for music."""
    from clipping.editor import render
    left = MUSIC_MAX_SECONDS
    for _i, seg, src in _own_segments(project):
        if left <= 0:
            break
        if not src.has_audio or render.original_level(project, seg) < 0.3 or seg.freeze:
            continue
        seconds = min(left, max(0.0, seg.source_out - seg.source_in))
        if seconds < 4 or not os.path.exists(src.path):
            continue
        left -= seconds
        if music_in(_read_audio(src.path, seg.source_in, seconds)):
            return True
    return False


def own_work(project, scan_sound: bool = True) -> OwnWork:
    from clipping.editor import render
    total = project.total_length
    if total <= 0:
        return OwnWork(0, RED, 0.0, 0.0, 0.0, False, False, [], ["Add some moments first."])
    voices = voice_spans(project)
    pieces = timeline.layout(project.segments)
    own_ids = {seg.id for _i, seg, _s in _own_segments(project)}
    levels = [render.original_level(project, s) if s.id in own_ids and
              (project.source(s.source_id) and project.source(s.source_id).has_audio) else 0.0
              for s in project.segments]
    steps = max(1, int(total / STEP))
    voiced = alone = 0
    run = longest = 0.0
    for k in range(steps):
        t = (k + 0.5) * STEP
        piece = next((p for p in pieces if p.edit_start <= t < p.edit_end), None)
        talk = _inside(t, voices)
        voiced += talk
        footage = piece is not None and project.segments[piece.index].id in own_ids and not talk
        alone += footage and levels[piece.index] >= 0.5          # the source's own sound, on its own
        run = run + STEP if footage else 0.0                     # the source's picture with nothing of yours
        longest = max(longest, run)
    voice_share = voiced / steps
    original_share = alone / steps
    caps = bool(C.visible(project)) or bool((project.hook or {}).get("text", "").strip())
    layout = _layout_used(project)
    music = scan_music(project) if scan_sound else False

    losses = []          # (points lost, tip)
    voice_pts = 40 * min(1.0, voice_share / 0.5)
    losses.append((40 - voice_pts, "Add more of your own voice-over: aim for half the Short or more "
                                   f"(now {round(voice_share * 100)}%)."))
    orig_pts = 20 * (1 - original_share)
    losses.append((20 - orig_pts, "Turn the original sound down under your story, or replace it "
                                  f"(it plays on its own for {round(original_share * 100)}% of the Short)."))
    stretch_pts = 20 * min(1.0, max(0.0, (15 - longest) / 10))
    losses.append((20 - stretch_pts, f"Break up the {longest:.0f} s stretch of untouched source with a voice "
                                     "line, a zoom or a cut."))
    losses.append((0 if caps else 10, "Add captions or a hook in your own words."))
    losses.append((0 if layout else 10, "Make the picture your own: a split screen, title bar, border, "
                                        "zooms or the channel logo."))
    score = voice_pts + orig_pts + stretch_pts + (10 if caps else 0) + (10 if layout else 0)
    tips = [tip for lost, tip in sorted(losses, key=lambda x: -x[0]) if lost >= 3]
    if music:            # first, because a music claim can take the video down
        score -= 10
        tips.insert(0, "The source sound seems to have music in it. Turn it down or use your own music, "
                       "so the video isn't claimed.")
    score = int(round(max(0, min(100, score))))
    colour = GREEN if score >= 70 else AMBER if score >= 45 else RED
    tips = tips[:3]
    return OwnWork(score, colour, round(voice_share, 3), round(original_share, 3), round(longest, 1),
                   music, caps, layout, tips)


# ================================================================ repeats
def source_key(src) -> str:
    """The same video, whichever copy of it: the site and id from the Downloader's
    note, else the file's name and length."""
    note = os.path.splitext(src.path or "")[0] + ".clipping.json"
    try:
        with open(note, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("site") and data.get("id"):
            return f"{data['site']}:{data['id']}"
    except (OSError, ValueError, AttributeError):
        pass
    return f"file:{os.path.basename(src.path or '')}:{round(float(src.duration or 0))}"


def picture_hash(path: str, t: float) -> int | None:
    """A 64-bit difference hash of the picture at ``t`` (None when the frame is flat,
    such as black, so it can't match everything)."""
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{max(0.0, t):.3f}", "-i", path,
           "-frames:v", "1", "-vf", "scale=9:8:flags=area,format=gray", "-f", "rawvideo", "-"]
    try:
        raw = subprocess.run(cmd, capture_output=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    if len(raw) < 72:
        return None
    px = list(raw[:72])
    if max(px) - min(px) < 24:
        return None
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return bits


def moment_hashes(seg, src) -> list[int]:
    if not os.path.exists(src.path):
        return []
    length = max(0.0, seg.source_out - seg.source_in)
    times = [seg.source_in] if seg.freeze or length < 1 else [seg.source_in + length * f for f in (1 / 3, 2 / 3)]
    return [h for h in (picture_hash(src.path, t) for t in times) if h is not None]


def _bits(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def remember_moments(project, edit_folder: str | None, hashes=moment_hashes) -> int:
    """After an export: keep this edit's moments, so later edits can be warned.
    Exporting the same edit again replaces its moments."""
    folder = os.path.normpath(edit_folder) if edit_folder else ""
    conn = _conn()
    try:
        if folder:
            conn.execute("DELETE FROM posted_moments WHERE edit_folder=?", (folder,))
        n = 0
        for _i, seg, src in _own_segments(project):
            conn.execute("INSERT INTO posted_moments (source_key, source_name, start, end, hashes, channel, "
                         "edit_title, edit_folder, at) VALUES (?,?,?,?,?,?,?,?,?)",
                         (source_key(src), src.name or os.path.basename(src.path), seg.source_in, seg.source_out,
                          json.dumps([f"{h:016x}" for h in hashes(seg, src)]), project.channel, project.title,
                          folder, _now()))
            n += 1
        conn.commit()
        return n
    finally:
        conn.close()


@dataclass
class Repeat:
    moment: int          # 1-based, as in the cut list
    kind: str            # "same" (same video and time) or "lookalike"
    channel: str
    title: str
    at: str
    text: str


def find_repeats(project, edit_folder: str | None, hashes=moment_hashes) -> list[Repeat]:
    folder = os.path.normpath(edit_folder) if edit_folder else ""
    conn = _conn()
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM posted_moments WHERE edit_folder != ? OR edit_folder IS NULL",
                                              (folder,))]
    finally:
        conn.close()
    if not rows:
        return []
    for r in rows:
        try:
            r["_hashes"] = [int(h, 16) for h in json.loads(r.get("hashes") or "[]")]
        except (ValueError, TypeError):
            r["_hashes"] = []
    out = []
    for i, seg, src in _own_segments(project):
        key, length = source_key(src), max(1e-3, seg.source_out - seg.source_in)
        hit = None
        for r in rows:
            if r["source_key"] != key:
                continue
            shared = min(seg.source_out, r["end"]) - max(seg.source_in, r["start"])
            if shared > 0 and shared >= SAME_MOMENT_SHARE * min(length, max(1e-3, r["end"] - r["start"])):
                hit = ("same", r)
                break
        if hit is None:
            mine = hashes(seg, src)
            for r in rows:
                if any(_bits(a, b) <= LOOKALIKE_BITS for a in mine for b in r["_hashes"]):
                    hit = ("lookalike", r)
                    break
        if hit is None:
            continue
        kind, r = hit
        when = (r.get("at") or "")[:10]
        where = f"on {r.get('channel') or 'a channel'} in \"{r.get('edit_title') or 'an edit'}\" ({when})"
        span = f"{timeline.format_time(seg.source_in)}–{timeline.format_time(seg.source_out)}"
        text = (f"Moment {i + 1} ({span} of {src.name or os.path.basename(src.path)}) was already exported {where}."
                if kind == "same" else
                f"Moment {i + 1} ({span}) looks like a moment already exported {where}.")
        out.append(Repeat(i + 1, kind, r.get("channel") or "", r.get("edit_title") or "", when, text))
    return out


# ================================================================ hook score
HOOK_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "minimum": 1, "maximum": 10},
        "fix": {"type": "string"},
        "why": {"type": "string"},
    },
    "required": ["score", "fix", "why"],
    "additionalProperties": False,
}


def first_seconds(project, seconds: float = HOOK_SECONDS) -> dict:
    """The words in the first few seconds."""
    S.refresh(project)
    caps = [c["text"] for c in C.visible(project) if float(c.get("start", 99)) < seconds and c.get("text")]
    voice = [ln["text"] for ln in S.visible(project) if float(ln.get("start", 99)) < seconds and ln.get("text")]
    pops = [o.get("text", "") for o in project.overlays
            if o.get("type") == "text" and float(o.get("start", 99)) < seconds and o.get("text")]
    from clipping.editor import layouts
    return {"hook": (project.hook or {}).get("text", "").strip(), "title_bar": layouts.title_text(project),
            "captions": caps[:6], "voice": voice[:2], "pop_ups": pops[:3]}


def hook_fingerprint(project) -> str:
    """Changes when anything in the first 3 seconds changes."""
    words = first_seconds(project)
    pieces = []
    for p in timeline.layout(project.segments):
        if p.edit_start >= HOOK_SECONDS:
            break
        seg = project.segments[p.index]
        pieces.append([seg.source_id, round(seg.source_in, 2), round(seg.source_out, 2), seg.framing.mode,
                       round(seg.framing.zoom or 1, 2), seg.speed])
    raw = json.dumps([words, pieces, project.channel], sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def past_scores(channel: str, limit: int = 8) -> list[dict]:
    """Earlier hook scores on this channel that have real "stayed to watch" numbers."""
    conn = _conn()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT hook, score, stayed_pct FROM hook_scores WHERE channel=? AND stayed_pct IS NOT NULL "
            "ORDER BY id DESC LIMIT ?", (channel, limit))]
    finally:
        conn.close()


def hook_prompt(project, n_pictures: int, history: list[dict] | None = None) -> str:
    words = first_seconds(project)
    lines = [
        f"You are checking the first {HOOK_SECONDS:.0f} seconds of a vertical Short for the "
        f"\"{project.channel}\" channel. The feed decides in these seconds whether to keep showing it.",
        f"The {n_pictures} picture(s) are frames from the first {HOOK_SECONDS:.0f} s, in order "
        "(without the text, which is listed here).",
        f"Video title: {project.title}",
        f"Hook text on screen: {words['hook'] or '(none)'}",
        f"Title bar: {words['title_bar'] or '(none)'}",
        f"Captions in these seconds: {' / '.join(words['captions']) or '(none)'}",
        f"First voice-over line: {' / '.join(words['voice']) or '(none)'}",
        f"Pop-up text: {' / '.join(words['pop_ups']) or '(none)'}",
    ]
    if history:
        lines.append("How your earlier scores on this channel did (your score, then the share of viewers "
                     "who stayed to watch). Use them to judge better:")
        lines += [f"- {h['score']}/10, {h['stayed_pct']:.0f}% stayed: {h['hook'] or '(no hook text)'}" for h in history]
    lines += [
        "Score the hook from 1 (people swipe away) to 10 (they have to keep watching). Judge: does "
        "something happen or get promised at once, is the picture clear and moving, do the words make "
        "people curious, is it understandable without sound?",
        "Give ONE concrete fix the editor can make in the Clip Editor (new hook words, start on a "
        "different moment, a zoom, a question...), in plain English, under 25 words, and a one-line why.",
    ]
    return "\n".join(lines)


def hook_pictures(project, folder: str) -> list[str]:
    from clipping.editor import render
    os.makedirs(folder, exist_ok=True)
    total = project.total_length
    out = []
    for k, t in enumerate((0.2, 1.2, 2.5)):
        if t >= total:
            break
        path = os.path.join(folder, f"hook-{k + 1}.jpg")
        try:
            out.append(render.clean_frame(project, t, path))
        except Exception:  # noqa: BLE001 - a missing picture only makes the check weaker
            continue
    return out


def score_hook(project, folder: str, settings=None, asker=None) -> dict:
    """Ask Claude. Saves the result in ``project.review["hook"]`` and in the hook log."""
    from clipping.editor import review as R
    if project.total_length <= 0:
        raise R.ReviewError("Add some moments first.")
    pictures = hook_pictures(project, os.path.join(folder, "checks"))
    prompt = hook_prompt(project, len(pictures), past_scores(project.channel))
    if asker is None:
        from clipping.providers import claude
        asker = claude.ask
    try:
        raw = asker(R.claude_settings(settings), prompt, schema=HOOK_SCHEMA, images=pictures, label="Hook score")
    except Exception as e:  # noqa: BLE001
        raise R.ReviewError(f"Claude couldn't score the hook this time: {e}") from e
    try:
        score = int(raw["score"])
        fix = str(raw.get("fix") or "").strip()
        why = str(raw.get("why") or "").strip()
    except (TypeError, KeyError, ValueError) as e:
        raise R.ReviewError("Claude's answer couldn't be read. Try again.") from e
    result = {"score": max(1, min(10, score)), "fix": fix, "why": why, "at": _now(),
              "fingerprint": hook_fingerprint(project)}
    project.review = dict(project.review or {})
    project.review["hook"] = result
    conn = _conn()
    try:
        conn.execute("INSERT INTO hook_scores (edit_folder, channel, title, hook, score, fix, at) VALUES (?,?,?,?,?,?,?)",
                     (os.path.normpath(folder), project.channel, project.title,
                      (project.hook or {}).get("text", ""), result["score"], fix, result["at"]))
        conn.commit()
    finally:
        conn.close()
    return result


def note_export(project, edit_folder: str | None, video_path: str) -> None:
    """Tie this edit's latest hook score to the exported video, for the numbers later."""
    if not edit_folder:
        return
    conn = _conn()
    try:
        row = conn.execute("SELECT id FROM hook_scores WHERE edit_folder=? ORDER BY id DESC LIMIT 1",
                           (os.path.normpath(edit_folder),)).fetchone()
        if row:
            conn.execute("UPDATE hook_scores SET video_path=? WHERE id=?", (video_path, row["id"]))
            conn.commit()
    finally:
        conn.close()


def hook_state(project) -> tuple[str, str]:
    """(colour, words) for the saved hook score."""
    h = (project.review or {}).get("hook")
    if not h:
        return NONE, "Not scored yet. Press Score the hook (Claude, about a minute)."
    if h.get("fingerprint") != hook_fingerprint(project):
        return NONE, f"Was {h['score']}/10, but the start has changed since. Score it again."
    colour = GREEN if h["score"] >= 7 else AMBER if h["score"] >= 5 else RED
    return colour, f"{h['score']}/10. {h.get('fix', '')}".strip()


# ================================================================ the panel
@dataclass
class Row:
    name: str
    colour: str
    text: str
    tips: list[str] = field(default_factory=list)


@dataclass
class Panel:
    colour: str
    rows: list[Row]
    own: OwnWork | None = None
    repeats: list[Repeat] = field(default_factory=list)

    @property
    def words(self) -> str:
        return COLOUR_WORDS[self.colour]

    def reds(self) -> list[str]:
        return [f"{r.name}: {r.text}" for r in self.rows if r.colour == RED]


def worst(colours) -> str:
    order = [RED, AMBER, GREEN]
    seen = [c for c in colours if c in order]
    return min(seen, key=order.index) if seen else NONE


def panel(project, edit_folder: str | None, scan_sound: bool = True, hashes=moment_hashes) -> Panel:
    hook_colour, hook_text = hook_state(project)
    rows = [Row("Hook", hook_colour, hook_text)]
    own = own_work(project, scan_sound=scan_sound)
    rows.append(Row("Own work", own.colour, own.summary() + ("." if not own.tips else ""), own.tips))
    try:
        reps = find_repeats(project, edit_folder, hashes=hashes)
    except Exception:  # noqa: BLE001 - the checker must never stop an export
        reps = []
    if not reps:
        rows.append(Row("Repeats", GREEN, "None of these moments was exported before."))
    else:
        colour = RED if any(r.kind == "same" for r in reps) else AMBER
        rows.append(Row("Repeats", colour, f"{len(reps)} moment(s) used before.", [r.text for r in reps[:4]]))
    return Panel(worst(r.colour for r in rows), rows, own, reps)
