"""
clipping.brand_kits — One look per channel, kept once and used by every app (upgrade phase 5b).

A brand kit holds what makes a channel's Shorts recognisable in the feed:

  captions    font, colour, highlight colour, where they sit
  frame       title bar colours (bar, words, accent line) and border colour,
              the title bar and border to start with
  logo        picture, corner, size, see-through
  stings      a short intro and outro video put at the start and end of every edit
  voice       the voice-over voice and voice effect
  layout      the framing every new moment starts with (crop, split screen,
              picture in picture...) and its settings
  studio      the Studio's caption style (its own set of looks)

Kits live in ``brand_kits.json`` next to main.py (``$CLIPPING_BRAND_KITS`` to move it).
Logo and sting files are copied into ``brand/<channel>/`` beside it, so a kit keeps
working when the original file is moved or deleted. A channel without a saved kit
uses its starting look (the same look the apps used before kits), so nothing
changes until you save one.

The Clip Editor uses a kit on every new edit and with "Use on this edit"; the
Studio fills its voice, caption style and watermark from it.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CHANNELS = ("GTA 6", "Sports", "Kids", "Other")
LAYOUTS = ("auto", "crop", "fit_blur", "split", "pip")
LOGO_CORNERS = ("top-left", "top-middle", "top-right")
STING_MAX = 6.0            # seconds of a sting that are used, at most
STUDIO_STYLES = ("DEFAULT", "STORYTELLER", "HORMOZI", "CINEMATIC")
COLOUR_KEYS = ("caption_colour", "caption_highlight", "bar", "bar_text", "accent", "border")

_STUDIO_STYLE = {"GTA 6": "CINEMATIC", "Sports": "HORMOZI", "Kids": "STORYTELLER", "Other": "DEFAULT"}
_LAYOUT = {"GTA 6": "auto", "Sports": "auto", "Kids": "fit_blur", "Other": "auto"}


def kits_file() -> str:
    return os.environ.get("CLIPPING_BRAND_KITS") or os.path.join(REPO_DIR, "brand_kits.json")


def files_dir(channel: str) -> str:
    return os.path.join(os.path.dirname(kits_file()), "brand", _safe(channel))


def _safe(name: str) -> str:
    return re.sub(r"[^\w .-]+", "", name or "").strip() or "Other"


def _hex(value, fallback: str) -> str:
    v = str(value or "").lstrip("#").upper()
    return v if re.fullmatch(r"[0-9A-F]{6}", v) else fallback


def _langs():
    from clipping import languages
    return languages


# ================================================================ starting looks
def starting_kit(channel: str) -> dict:
    """The look a channel has without a saved kit (what the apps did before kits)."""
    from clipping.editor import layouts, styles
    from clipping.editor.voice import CHANNEL_VOICE
    ch = channel if channel in CHANNELS else "Other"
    cap = styles.CHANNEL_STYLES.get(ch, styles.CHANNEL_STYLES["Other"])
    frame = layouts.FRAME_STYLES.get(ch, layouts.FRAME_STYLES["Other"])
    return {
        "channel": channel,
        "caption_font": cap.font,
        "caption_colour": cap.colour,
        "caption_highlight": cap.highlight,
        "caption_position": cap.position,
        "bar": frame["bar"], "bar_text": frame["bar_text"], "accent": frame["accent"], "border": frame["border"],
        "title_font": frame["font"],
        "title": "off", "title_place": "top", "show_border": False,
        "logo": "", "logo_corner": "top-right", "logo_size": 0.16, "logo_opacity": 0.9,
        "intro": "", "outro": "",
        "voice": CHANNEL_VOICE.get(ch, CHANNEL_VOICE["Other"]), "voice_effect": "",
        # upgrade phase 8: the voice-over's language, and the captions' ("" = as spoken)
        "voice_language": _langs().for_voice(CHANNEL_VOICE.get(ch, CHANNEL_VOICE["Other"])).name,
        "captions_language": "",
        "layout": _LAYOUT[ch], "split_share": 0.62, "face_on_top": False, "pip_corner": "bottom-right",
        "pip_size": 0.34,
        "studio_style": _STUDIO_STYLE[ch],
    }


def clean(kit: dict, channel: str) -> dict:
    """A kit with every value checked; anything odd falls back to the starting look."""
    from clipping.editor import layouts, styles
    base = starting_kit(channel)
    kit = kit if isinstance(kit, dict) else {}
    out = dict(base)
    for key in COLOUR_KEYS:
        out[key] = _hex(kit.get(key), base[key])
    if kit.get("caption_font") in styles.FONTS:
        out["caption_font"] = kit["caption_font"]
    if kit.get("title_font") in styles.FONTS:
        out["title_font"] = kit["title_font"]
    if kit.get("caption_position") in styles.POSITIONS:
        out["caption_position"] = kit["caption_position"]
    if kit.get("title") in layouts.TITLE_MODES and kit.get("title") != "text":
        out["title"] = kit["title"]
    out["title_place"] = "bottom" if kit.get("title_place") == "bottom" else "top"
    out["show_border"] = bool(kit.get("show_border"))
    for key in ("logo", "intro", "outro"):
        out[key] = str(kit.get(key) or "")
    out["logo_corner"] = kit.get("logo_corner") if kit.get("logo_corner") in LOGO_CORNERS else base["logo_corner"]
    out["logo_size"] = _num(kit.get("logo_size"), base["logo_size"], 0.05, 0.4)
    out["logo_opacity"] = _num(kit.get("logo_opacity"), base["logo_opacity"], 0.1, 1.0)
    if isinstance(kit.get("voice"), str) and kit["voice"].strip():
        out["voice"] = kit["voice"].strip()
    out["voice_effect"] = str(kit.get("voice_effect") or "")
    L = _langs()
    lang = L.get(kit["voice_language"]) if L.known(kit.get("voice_language")) else L.for_voice(out["voice"])
    out["voice_language"] = (lang if L.fits(lang, out["voice"]) else L.for_voice(out["voice"])).name
    out["captions_language"] = L.get(kit["captions_language"]).name if L.known(kit.get("captions_language")) else ""
    out["layout"] = kit.get("layout") if kit.get("layout") in LAYOUTS else base["layout"]
    out["split_share"] = _num(kit.get("split_share"), base["split_share"], 0.3, 0.8)
    out["face_on_top"] = bool(kit.get("face_on_top"))
    out["pip_corner"] = kit.get("pip_corner") if kit.get("pip_corner") in layouts.PIP_CORNERS else base["pip_corner"]
    out["pip_size"] = _num(kit.get("pip_size"), base["pip_size"], 0.15, 0.6)
    out["studio_style"] = kit.get("studio_style") if kit.get("studio_style") in STUDIO_STYLES else base["studio_style"]
    out["channel"] = channel
    return out


def _num(value, fallback: float, lo: float, hi: float) -> float:
    try:
        return round(min(hi, max(lo, float(value))), 3)
    except (TypeError, ValueError):
        return fallback


# ================================================================ keeping kits
def load_all() -> dict:
    try:
        with open(kits_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def has_kit(channel: str) -> bool:
    return isinstance(load_all().get(channel), dict)


def get(channel: str) -> dict:
    """The channel's kit: the saved one, else its starting look."""
    return clean(load_all().get(channel) or {}, channel)


def save(channel: str, kit: dict) -> dict:
    """Keep a kit. Logo and sting files are copied into brand/<channel>/ first."""
    kit = clean(kit, channel)
    for key in ("logo", "intro", "outro"):
        kit[key] = keep_file(channel, key, kit[key]) if kit[key] else ""
    data = load_all()
    data[channel] = kit
    _write(data)
    return kit


def forget(channel: str) -> None:
    """Back to the channel's starting look."""
    data = load_all()
    if data.pop(channel, None) is not None:
        _write(data)


def _write(data: dict) -> None:
    path = kits_file()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def keep_file(channel: str, kind: str, path: str) -> str:
    """Copy a logo or sting into the kit's own folder (once) and return the copy's path."""
    if not path or not os.path.exists(path):
        return path or ""
    folder = files_dir(channel)
    if os.path.abspath(os.path.dirname(path)) == os.path.abspath(folder):
        return path
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, f"{kind}{os.path.splitext(path)[1].lower()}")
    for old in os.listdir(folder):               # one file per kind
        if os.path.splitext(old)[0] == kind and os.path.join(folder, old) != target:
            try:
                os.unlink(os.path.join(folder, old))
            except OSError:
                pass
    shutil.copyfile(path, target)
    return target


# ================================================================ the Clip Editor
def from_project(project, base: dict | None = None) -> dict:
    """A kit taken from an edit that looks right (its captions, frame, logo, voice, layout)."""
    from clipping.editor import layouts, styles
    kit = dict(base or get(project.channel))
    cs = project.caption_style or {}
    st = styles.caption_style(project.channel, cs)
    kit.update(caption_font=st.font, caption_colour=st.colour, caption_highlight=st.highlight,
               caption_position=st.position)
    look = layouts.frame_look(project)
    kit.update(bar=look["bar"], bar_text=look["bar_text"], accent=look["accent"], border=look["border"],
               title_font=look["font"], title_place=look["place"], show_border=look["show_border"])
    if look["title"] in ("off", "hook", "part"):
        kit["title"] = look["title"]
    logo = project.logo or {}
    if logo.get("path"):
        kit.update(logo=logo["path"], logo_corner=logo.get("corner", kit["logo_corner"]),
                   logo_size=logo.get("size", kit["logo_size"]), logo_opacity=logo.get("opacity", kit["logo_opacity"]))
    voices = project.voices or {}
    if voices.get("default"):
        kit["voice"] = voices["default"]
    kit["voice_effect"] = voices.get("effect", "") or ""
    kit["voice_language"] = _langs().script_language(project).name
    from clipping.editor import translate as TR
    if TR.language(project):
        kit["captions_language"] = TR.language(project)
    own = [s for s in project.segments if not (s.reaction or brand_part(project, s))]
    if own:
        fr = own[0].framing
        kit.update(layout=fr.mode, split_share=fr.split_share, face_on_top=fr.face_on_top,
                   pip_corner=fr.pip_corner, pip_size=fr.pip_size)
    for kind in ("intro", "outro"):
        seg = next((s for s in project.segments if brand_part(project, s) == kind), None)
        src = project.source(seg.source_id) if seg else None
        if src:
            kit[kind] = src.path
    return clean(kit, project.channel)


def brand_part(project, seg) -> str:
    """"intro" or "outro" for a kit's sting in the cut, else ""."""
    src = project.source(seg.source_id)
    kind = getattr(src, "kind", "") if src else ""
    return kind[len("brand-"):] if kind.startswith("brand-") else ""


def apply_to_project(project, kit: dict | None = None, boxes_for=None) -> list[str]:
    """Use a kit on an edit (one Undo step for the caller). Words of this edit
    (hook, captions, titles) stay as they are. ``boxes_for(source)`` may give
    saved {"main", "face"} boxes for split screen and picture in picture.
    Returns notes for the status line (for example a sting that can't be found)."""
    kit = clean(kit if kit is not None else get(project.channel), project.channel)
    notes = []
    # captions
    from clipping.editor import styles
    base = styles.CHANNEL_STYLES.get(project.channel, styles.CHANNEL_STYLES["Other"])
    cs = {k: v for k, v in (project.caption_style or {}).items() if k not in ("font", "colour", "highlight")}
    for key, value, same in (("font", kit["caption_font"], base.font), ("colour", kit["caption_colour"], base.colour),
                             ("highlight", kit["caption_highlight"], base.highlight)):
        if value != same:                 # only what the kit changes (Kids keeps its rainbow highlight)
            cs[key] = value
    cs["position"] = kit["caption_position"]
    project.caption_style = cs
    # title bar and border
    frame = dict(project.frame or {})
    frame.update(bar=kit["bar"], bar_text=kit["bar_text"], accent=kit["accent"], border_colour=kit["border"],
                 font=kit["title_font"], place=kit["title_place"], border=kit["show_border"])
    if frame.get("title") in (None, "", "off"):
        frame["title"] = kit["title"]
    project.frame = frame
    # logo
    if kit["logo"]:
        if os.path.exists(kit["logo"]):
            project.logo = {**{k: v for k, v in (project.logo or {}).items() if k not in ("x", "y")},
                            "path": kit["logo"], "corner": kit["logo_corner"], "size": kit["logo_size"],
                            "opacity": kit["logo_opacity"]}
        else:
            notes.append("The kit's logo can't be found.")
    # voice
    voices = dict(project.voices or {})
    voices["default"] = kit["voice"]
    voices["language"] = kit["voice_language"]
    if kit["voice_effect"] or voices.get("effect"):
        voices["effect"] = kit["voice_effect"]
    project.voices = voices
    # layout: every moment of yours, and the moments you add later
    defaults = dict(project.defaults or {})
    defaults["framing"] = kit["layout"]
    defaults["layout"] = {k: kit[k] for k in ("split_share", "face_on_top", "pip_corner", "pip_size")}
    project.defaults = defaults
    for seg in project.segments:
        if seg.reaction or brand_part(project, seg):
            continue
        use_layout(project, seg, kit, boxes_for)
    # stings
    for kind in ("intro", "outro"):
        notes += set_sting(project, kind, kit[kind])
    return notes


def use_layout(project, seg, kit: dict, boxes_for=None) -> None:
    from clipping.editor import layouts
    fr = seg.framing
    fr.mode = kit["layout"]
    fr.split_share, fr.face_on_top = kit["split_share"], kit["face_on_top"]
    fr.pip_corner, fr.pip_size = kit["pip_corner"], kit["pip_size"]
    if fr.mode in ("split", "pip") and not fr.face_box:
        saved = boxes_for(project.source(seg.source_id)) if boxes_for else None
        if saved and saved.get("face"):
            fr.main_box = layouts.clean_box(saved["main"]) if saved.get("main") else None
            fr.face_box = layouts.clean_box(saved["face"], layouts.DEFAULT_FACE)
        else:
            fr.face_box = list(layouts.DEFAULT_FACE)


def set_sting(project, kind: str, path: str) -> list[str]:
    """Put the kit's intro (first) or outro (last) in the cut, replacing any old one."""
    from clipping.editor import media
    from clipping.editor import project as P
    tag = f"brand-{kind}"
    pending = dict((project.defaults or {}).get("stings_pending") or {})
    if pending.pop(kind, None) is not None:
        project.defaults = {**project.defaults, "stings_pending": pending}
    old = [s for s in project.segments if brand_part(project, s) == kind]
    for seg in old:
        project.segments.remove(seg)
    project.sources = [s for s in project.sources if s.kind != tag or any(g.source_id == s.id for g in project.segments)]
    if not path:
        return []
    if not os.path.exists(path):
        return [f"The kit's {kind} can't be found."]
    if not any(not (s.reaction or brand_part(project, s)) for s in project.segments):
        # a new edit with no moments yet: the sting goes in with the first one (see pin_stings)
        project.defaults = {**(project.defaults or {}),
                            "stings_pending": {**((project.defaults or {}).get("stings_pending") or {}), kind: path}}
        return []
    try:
        src = media.probe(path)
    except Exception as e:  # noqa: BLE001 - shown to the person
        return [f"The kit's {kind} can't be read: {e}"]
    src.kind = tag
    src.name = f"{kind.capitalize()} ({project.channel})"
    project.sources.append(src)
    seg = P.Segment(source_id=src.id, source_in=0.0, source_out=round(min(src.duration or STING_MAX, STING_MAX), 3))
    seg.framing.mode = "fit_blur"
    seg.original_level = 1.0                      # its own sound plays, whatever the edit's mode
    if kind == "intro":
        project.segments.insert(0, seg)
    else:
        project.segments.append(seg)
    return []


def pin_stings(project) -> bool:
    """Keep the intro first and the outro last after moments are added or moved,
    and put in a kit's stings that were waiting for the edit's first moment.
    A sting you delete stays deleted. True when it changed something."""
    changed = False
    own = [s for s in project.segments if not (s.reaction or brand_part(project, s))]
    pending = (project.defaults or {}).get("stings_pending") or {}
    if own and pending:
        for kind, path in list(pending.items()):
            set_sting(project, kind, path)
        project.defaults = {k: v for k, v in project.defaults.items() if k != "stings_pending"}
        changed = True
    for kind in ("intro", "outro"):
        for s in [s for s in project.segments if brand_part(project, s) == kind]:
            i = project.segments.index(s)
            want = 0 if kind == "intro" else len(project.segments) - 1
            if i != want:
                project.segments.pop(i)
                project.segments.insert(0 if kind == "intro" else len(project.segments), s)
                changed = True
    return changed


# ================================================================ the Studio
def studio_values(kit: dict) -> dict:
    """The Studio settings a kit fills: voice, caption style and the logo watermark."""
    out = {"voiceover_voice": kit["voice"], "font_style": kit["studio_style"],
           "voiceover_lang": _langs().get(kit["voice_language"]).code}
    if kit.get("logo") and os.path.exists(kit["logo"]):
        corner = {"top-left": "top-left", "top-middle": "top-center", "top-right": "top-right"}[kit["logo_corner"]]
        out.update(watermark=True, image=kit["logo"], position=corner,
                   opacity=str(int(round(kit["logo_opacity"] * 100))),
                   watermark_scale=str(int(round(kit["logo_size"] * 100))))
    return out


def describe(kit: dict) -> str:
    """One line on what a kit holds, for the apps' status lines."""
    parts = [f"{kit['caption_font']} captions", f"voice {kit['voice']}"]
    if kit.get("voice_language", "English") != "English":
        parts.append(f"speaks {kit['voice_language']}")
    if kit.get("captions_language"):
        parts.append(f"captions in {kit['captions_language']}")
    parts.append({"auto": "follow the people", "crop": "crop", "fit_blur": "whole picture",
                  "split": "split screen", "pip": "picture in picture"}[kit["layout"]])
    if kit.get("logo"):
        parts.append("logo")
    if kit.get("intro"):
        parts.append("intro")
    if kit.get("outro"):
        parts.append("outro")
    return ", ".join(parts)


def copy_kit(kit: dict) -> dict:
    return copy.deepcopy(kit)
