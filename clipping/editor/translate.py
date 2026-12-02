"""
clipping.editor.translate — Phase E: translate the captions, keeping the original.

Claude translates (the same Claude the editor already uses for its review and
storyline: your Claude Code sign-in or an API key; the caption words are sent
to it). Each caption keeps its own words and gets

    cap["translation"] = {"lang": "Swahili", "text": "...", "from": "<the original words>"}

project.caption_style["show"] picks what is drawn: "original" (the default,
as before), "translation", or "both" (the translation in smaller letters under
the original). A translation whose original words were changed afterwards is
marked out of date and not drawn until you translate again.
"""

from __future__ import annotations

from clipping.editor import captions as C

LANGUAGES = ("Swahili", "Sheng", "Pidgin", "Zulu", "English", "French", "Spanish", "Portuguese", "Arabic", "Hindi", "Hausa", "Yoruba",
             "Amharic", "Somali", "German", "Chinese")
SHOW = (("original", "Original only"), ("translation", "Translation only"), ("both", "Both (translation under)"))
BATCH = 60


class TranslateError(RuntimeError):
    pass


def current(cap: dict, lang: str | None = None) -> str:
    """The caption's translation if it is up to date (and in ``lang`` when given)."""
    tr = cap.get("translation") or {}
    if not tr.get("text") or tr.get("from") != cap.get("text"):
        return ""
    if lang and tr.get("lang") != lang:
        return ""
    return tr["text"]


def show_mode(project) -> str:
    mode = (project.caption_style or {}).get("show", "original")
    return mode if mode in dict(SHOW) else "original"


def stale(project) -> int:
    """How many captions have a translation that no longer matches their words."""
    return sum(1 for c in project.captions if (c.get("translation") or {}).get("text") and not current(c))


def _ask(prompt: str, schema: dict, asker=None):
    from clipping.editor import review
    try:
        return review._ask(prompt, schema, asker=asker)
    except review.ReviewError as e:
        raise TranslateError(str(e)) from e


def translate_captions(project, lang: str, asker=None, on_progress=None, cancel=None) -> int:
    """Translate every visible caption into ``lang``. Returns how many were translated."""
    caps = [c for c in C.visible(project) if c.get("text", "").strip()]
    if not caps:
        raise TranslateError("There are no captions to translate yet. Make captions first.")
    schema = {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "string"},
                                                                       "text": {"type": "string"}},
                                         "required": ["id", "text"]}}
    done = 0
    for start in range(0, len(caps), BATCH):
        if cancel is not None and cancel.is_set():
            from clipping.editor.render import Cancelled
            raise Cancelled("Stopped.")
        part = caps[start:start + BATCH]
        lines = "\n".join(f'{c["id"]}\t{c["text"]}' for c in part)
        from clipping import languages as L
        how = f" Write it in {L.instruction(lang)}." if L.known(lang) and L.get(lang).code != "en" else ""
        prompt = (f"Translate these short video captions into {lang}.{how} Keep each one short enough to read "
                  "in the same time, keep names, game words and emoji, use everyday spoken language, and "
                  "keep the meaning and the joke. Answer as a JSON list of {\"id\", \"text\"}, one item per "
                  "line, same ids.\n\n" + lines)
        result = _ask(prompt, schema, asker)
        by_id = {c["id"]: c for c in part}
        for item in result if isinstance(result, list) else []:
            cap = by_id.get(str(item.get("id", "")))
            text = " ".join(str(item.get("text", "")).split())
            if cap is not None and text:
                cap["translation"] = {"lang": lang, "text": text, "from": cap["text"]}
                done += 1
        if on_progress:
            on_progress(min(1.0, (start + len(part)) / len(caps)))
    if not done:
        raise TranslateError("Claude didn't send back any translations. Try again.")
    return done


def srt_lines(project) -> list[dict]:
    """Translated captions for their own subtitle file (empty when there are none)."""
    C.refresh(project)
    out = []
    for c in C.visible(project):
        text = current(c)
        if text:
            out.append({"start": c["start"], "end": c["end"], "text": text})
    return out


def language(project) -> str:
    langs = [(c.get("translation") or {}).get("lang") for c in project.captions if current(c)]
    return max(set(langs), key=langs.count) if langs else ""
