"""
clipping.editor.templates — One look per channel, reused on every new edit.

A template is saved from a finished edit and holds only things that are the
same from video to video: caption look, hook length, music settings, logo,
loudness, the default framing, hashtags and a description footer. Moments,
captions, titles and other words that belong to one video are never copied.

    My Edits/Templates/GTA 6.json
"""

from __future__ import annotations

import copy
import json
import os

from clipping.editor import project as P

FOLDER = "Templates"
MUSIC_KEYS = ("path", "mood", "volume", "start_at", "fade_in", "fade_out", "loop", "ducking")


def path_for(edits_root: str, channel: str) -> str:
    return os.path.join(edits_root, FOLDER, f"{P.safe_name(channel)}.json")


def from_project(project) -> dict:
    """The parts of an edit that make up its channel's look."""
    audio = project.audio if isinstance(project.audio, dict) else {}
    music = {k: v for k, v in (audio.get("music") or {}).items() if k in MUSIC_KEYS}
    framing = next((s.framing.mode for s in project.segments if not s.reaction), "auto")
    up = project.upload or {}
    return {
        "channel": project.channel,
        "caption_style": copy.deepcopy(project.caption_style or {}),
        "hook_seconds": float((project.hook or {}).get("seconds", 2.0)),
        "music": music,
        "loudness": audio.get("loudness", -14.0),
        "logo": copy.deepcopy(project.logo or {}),
        "framing": framing,
        "hashtags": up.get("hashtags", ""),
        "description_footer": up.get("description_footer", ""),
    }


def save(project, edits_root: str) -> str:
    data = from_project(project)
    target = path_for(edits_root, project.channel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, target)
    return target


def load(edits_root: str, channel: str) -> dict | None:
    try:
        with open(path_for(edits_root, channel), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def apply(project, template: dict, new_edit: bool = False) -> None:
    """Use a template on an edit. Words belonging to this edit stay as they are;
    hashtags are only filled in when the edit has none."""
    if not template:
        return
    if template.get("caption_style") is not None:
        project.caption_style = copy.deepcopy(template["caption_style"])
    if template.get("hook_seconds") and (project.hook or {}).get("text"):
        project.hook["seconds"] = float(template["hook_seconds"])
    if not isinstance(project.audio, dict):
        project.audio = {}
    music = template.get("music") or {}
    if music.get("path") and os.path.exists(music["path"]):
        project.audio["music"] = copy.deepcopy(music)
    if "loudness" in template:
        project.audio["loudness"] = template["loudness"]
    logo = template.get("logo") or {}
    if logo.get("path") and os.path.exists(logo["path"]):
        project.logo = copy.deepcopy(logo)
    mode = template.get("framing")
    if mode in P.FRAMING_MODES:
        for seg in project.segments:
            if not seg.reaction:
                seg.framing.mode = mode
    up = project.upload if isinstance(project.upload, dict) else {}
    project.upload = up
    if template.get("hashtags") and (new_edit or not up.get("hashtags")):
        up["hashtags"] = template["hashtags"]
    if template.get("description_footer"):
        up["description_footer"] = template["description_footer"]
    if mode in P.FRAMING_MODES:
        project.defaults = {**(project.defaults or {}), "framing": mode}


# ================================================================ phase E: template gallery
# Named templates you save from any edit and apply to any other, each with a
# small picture: My Edits/Templates/Gallery/<name>.json and <name>.jpg.
# They hold everything a channel template holds, plus the newer looks:
# shape, colour, how moments join, voice effect and noise reduction.
GALLERY = "Gallery"


def gallery_dir(edits_root: str) -> str:
    return os.path.join(edits_root, FOLDER, GALLERY)


def full_from_project(project) -> dict:
    data = from_project(project)
    own = [s for s in project.segments if not (s.reaction or s.freeze)]
    first_join = next((s for s in project.segments[1:] if (s.join or "cut") != "cut" and not s.split_here), None)
    hook = project.hook or {}
    data.update({
        "shape": getattr(project, "shape", "9:16") or "9:16",
        "look": copy.deepcopy((project.defaults or {}).get("look") or (own[0].look if own else {}) or {}),
        "join": {"kind": first_join.join, "seconds": first_join.join_seconds} if first_join else {},
        "hook_look": {k: hook[k] for k in ("anim", "box", "box_color", "x", "y", "scale") if k in hook},
        "voice_effect": (project.voices or {}).get("effect", ""),
        "mic_denoise": (project.voices or {}).get("mic_denoise", ""),
        "denoise": own[0].denoise if own else "",
    })
    return data


def save_named(project, edits_root: str, name: str, picture: str | None = None) -> str:
    """Save this edit's look as a named template (a picture is optional)."""
    name = P.safe_name(name, 40)
    folder = gallery_dir(edits_root)
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, f"{name}.json")
    data = full_from_project(project)
    data["name"] = name
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, target)
    if picture and os.path.exists(picture):
        from PIL import Image
        with Image.open(picture) as im:
            im = im.convert("RGB")
            im.thumbnail((160, 284))
            im.save(os.path.join(folder, f"{name}.jpg"), quality=85)
    return target


def gallery(edits_root: str) -> list[dict]:
    """[{"name", "path", "picture", "data"}] newest first."""
    folder = gallery_dir(edits_root)
    out = []
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if not f.endswith(".json"):
                continue
            path = os.path.join(folder, f)
            try:
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                continue
            pic = path[:-5] + ".jpg"
            out.append({"name": data.get("name") or f[:-5], "path": path,
                        "picture": pic if os.path.exists(pic) else None, "data": data,
                        "at": os.path.getmtime(path)})
    out.sort(key=lambda t: t["at"], reverse=True)
    return out


def delete_named(path: str) -> None:
    for p in (path, path[:-5] + ".jpg", path[:-5] + ".png"):
        try:
            os.unlink(p)
        except OSError:
            pass


def apply_full(project, data: dict) -> None:
    """Use a gallery template: the channel template parts, then the newer looks."""
    apply(project, data)
    if data.get("shape"):
        project.shape = data["shape"]
    look = data.get("look") or {}
    for seg in project.segments:
        if not seg.reaction:
            seg.look = copy.deepcopy(look)
    defaults = dict(project.defaults or {})
    if look:
        defaults["look"] = copy.deepcopy(look)
    else:
        defaults.pop("look", None)
    project.defaults = defaults
    join = data.get("join") or {}
    for seg in project.segments[1:]:
        if seg.split_here or seg.freeze:
            continue
        seg.join = join.get("kind", "cut") if join else "cut"
        seg.join_seconds = float(join.get("seconds", 0.5)) if join else seg.join_seconds
    if data.get("hook_look") and (project.hook or {}).get("text"):
        project.hook.update(copy.deepcopy(data["hook_look"]))
    voices = dict(project.voices or {})
    voices["effect"] = data.get("voice_effect", "")
    voices["mic_denoise"] = data.get("mic_denoise", "")
    project.voices = voices
    for seg in project.segments:
        if not seg.freeze:
            seg.denoise = data.get("denoise", "")
