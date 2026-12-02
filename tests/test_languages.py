"""Upgrade phase 8: local languages (Swahili, Sheng, Pidgin, Zulu) for captions and voice-overs."""

from __future__ import annotations

import pytest

from clipping import brand_kits as B
from clipping import languages as L
from clipping.editor import claude_editor as CE
from clipping.editor import project as P
from clipping.editor import translate as TR
from clipping.editor import voice as V
from test_editor_phase2_fixes import app  # noqa: F401  (window fixture)


@pytest.fixture(autouse=True)
def _own_kits(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPPING_BRAND_KITS", str(tmp_path / "brand_kits.json"))


def test_languages_by_name_and_code():
    assert L.NAMES == ("English", "Swahili", "Sheng", "Pidgin", "Zulu")
    assert L.get("sheng").name == "Sheng" and L.get("Pidgin").code == "pcm" and L.get("sw").name == "Swahili"
    assert L.get("nonsense").name == "English" and not L.known("nonsense") and L.known("ZU")
    assert "Sheng" in L.instruction("Sheng") and "Pidgin" in L.instruction("pcm")
    assert L.instruction("en") == L.instruction("English") and "English" in L.instruction("en")


def test_which_voices_read_which_language():
    assert L.for_voice("sw-KE-ZuriNeural").name == "Swahili"
    assert L.for_voice("zu-ZA-ThandoNeural").name == "Zulu"
    assert L.for_voice("en-NG-AbeoNeural").name == "English"
    assert L.fits(L.get("Sheng"), "sw-KE-RafikiNeural") and L.fits(L.get("Pidgin"), "en-NG-EzinneNeural")
    assert not L.fits(L.get("Zulu"), "en-KE-ChilembaNeural")
    ids = [v[0] for v in V.VOICES]
    for lang in L.LANGUAGES:                       # every language's voices are in the editor's list
        assert all(v in ids for v in lang.voices), lang.name
    assert V.language_of("zu-ZA-ThembaNeural") == "zu" and V.language_of("sw-TZ-DaudiNeural") == "sw"
    assert len(ids) == len(set(ids))


def test_choosing_a_language_picks_a_voice_that_reads_it():
    pr = P.Project(channel="GTA 6")
    assert L.script_language(pr).name == "English"
    lang, voice = L.set_script_language(pr, "Zulu")
    assert lang.name == "Zulu" and voice == "zu-ZA-ThembaNeural" and V.settings(pr)["default"] == voice
    lang, voice = L.set_script_language(pr, "Sheng")
    assert voice == "sw-KE-RafikiNeural" and L.script_language(pr).name == "Sheng"
    lang, voice = L.set_script_language(pr, "Swahili")     # the Swahili voice can read it: kept
    assert voice is None and V.settings(pr)["default"] == "sw-KE-RafikiNeural"
    kids = P.Project(channel="Kids")
    assert L.script_language(kids).name == "Swahili"       # as before: the Kids voice is Swahili


def test_claude_is_told_the_language():
    pr = P.Project(channel="Sports")
    p = CE.script_prompt(pr, "moments", "", "Pidgin")
    assert "Nigerian Pidgin" in p and "wetin" in p
    assert "plain, easy English" in CE.script_prompt(pr, "moments", "", "en")
    assert "Swahili" in CE.script_prompt(pr, "moments", "", "sw")         # old code still works

    from clipping import story, voiceover
    assert "Sheng" in story._language_rule("sheng") and "English" in story._language_rule("en")
    assert "isiZulu" in voiceover.get_commentary_prompt("t", "analysis", "zu", "short")
    assert "conversational English" in voiceover.get_commentary_prompt("t", "analysis", "en", "short")


def test_story_prompt_follows_the_voiceover_language():
    from clipping import story
    from test_claude_story import SEGS as segs, _clips
    clips = _clips()
    assert "Sheng" in story.build_prompt("standalone", "t", clips, segs, language="sheng")
    assert "natural spoken English" in story.build_prompt("standalone", "t", clips, segs)


def test_studio_accepts_the_new_languages():
    from clipping.config import _build_parser
    for code in ("sw", "sheng", "pcm", "zu", "en", "id"):
        assert _build_parser().parse_args(["--url", "x", "--voiceover-lang", code]).voiceover_lang == code


def test_caption_translation_into_sheng_says_how():
    from clipping.editor import captions as C
    pr = P.Project()
    src = pr.add_source(P.Source(path="/x/v.mp4", duration=10.0))
    seg = pr.add_segment(src.id, 0, 5)
    pr.captions = [C.make_caption([{"word": "That", "src_start": 0.5, "src_end": 1.0},
                                   {"word": "crazy", "src_start": 1.0, "src_end": 1.5}], seg.id)]
    C.refresh(pr)
    seen = []

    def asker(cfg, prompt, schema=None, label="", **k):
        seen.append(prompt)
        return [{"id": pr.captions[0]["id"], "text": "Manze hiyo ilikuwa wazimu"}]

    assert "Sheng" in TR.LANGUAGES and "Pidgin" in TR.LANGUAGES
    assert TR.translate_captions(pr, "Sheng", asker=asker) == 1
    assert "Nairobi street language" in seen[0]
    assert TR.current(pr.captions[0], "Sheng") == "Manze hiyo ilikuwa wazimu"


# ------------------------------------------------------------------ per channel (brand kits)
def test_channels_have_a_language_and_old_kits_still_load():
    assert B.get("Kids")["voice_language"] == "Swahili" and B.get("Kids")["captions_language"] == ""
    assert B.get("Sports")["voice_language"] == "English"
    assert L.channel_languages("Kids") == {"voice": "Swahili", "captions": ""}
    old = {k: v for k, v in B.starting_kit("Sports").items() if k not in ("voice_language", "captions_language")}
    assert B.clean(old, "Sports")["voice_language"] == "English"


def test_a_saved_language_is_used_by_the_editor_and_the_studio():
    kit = dict(B.get("Sports"), voice="en-NG-AbeoNeural", voice_language="Pidgin", captions_language="Swahili")
    saved = B.save("Sports", kit)
    assert saved["voice_language"] == "Pidgin" and saved["captions_language"] == "Swahili"
    assert L.channel_languages("Sports") == {"voice": "Pidgin", "captions": "Swahili"}
    assert B.studio_values(saved)["voiceover_lang"] == "pcm"
    assert "speaks Pidgin" in B.describe(saved) and "captions in Swahili" in B.describe(saved)
    pr = P.Project(channel="Sports")
    B.apply_to_project(pr, saved)
    assert L.script_language(pr).name == "Pidgin" and V.settings(pr)["default"] == "en-NG-AbeoNeural"
    back = B.from_project(pr)
    assert back["voice_language"] == "Pidgin"


def test_a_voice_that_cant_read_the_language_wins():
    kit = B.clean(dict(B.get("GTA 6"), voice="zu-ZA-ThandoNeural", voice_language="English"), "GTA 6")
    assert kit["voice_language"] == "Zulu"


# ------------------------------------------------------------------ the Clip Editor
def test_voice_tab_language_box(app):  # noqa: F811
    app.project.channel = "GTA 6"
    app.refresh_all()
    assert app.lang_var.get() == "English"
    app.lang_var.set("Zulu")
    app._language_changed()
    assert V.settings(app.project)["default"] == "zu-ZA-ThembaNeural"
    assert "Zulu" in app.status_var.get() and "Themba" in app.status_var.get()
    app.refresh_all()
    assert app.lang_var.get() == "Zulu" and "Language: Zulu" in app.voice_info.get()
    app.voice_var.set(V.label("en-KE-AsiliaNeural"))
    app._voice_changed()
    assert L.script_language(app.project).name == "English"


def test_translate_box_starts_on_the_channels_caption_language(app):  # noqa: F811
    B.save("GTA 6", dict(B.get("GTA 6"), captions_language="Sheng"))
    app.project.channel = "GTA 6"
    app.refresh_all()
    assert app.tr_lang.get() == "Sheng"
