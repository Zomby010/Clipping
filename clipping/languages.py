"""
clipping.languages — Local languages for captions and voice-overs (upgrade phase 8).

Five languages, each with what Claude is told when it writes or translates, the
free voices that read it, and the language speech recognition listens for:

  English   plain, easy English for a Kenyan or Nigerian audience (as before)
  Swahili   Kenyan Swahili (Rafiki, Zuri, and the Tanzanian Daudi and Rehema)
  Sheng     Nairobi street talk: Swahili mixed with English and slang, read by the
            Kenyan Swahili voices
  Pidgin    Nigerian Pidgin, read by the Nigerian English voices (Abeo, Ezinne)
  Zulu      isiZulu (Thando, Themba)

Per channel: the brand kit keeps ``voice_language`` and ``captions_language``;
a channel without one speaks the language of its voice, as before (Kids: Swahili).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    name: str
    code: str              # short id kept in files ("en", "sw", "sheng", "pcm", "zu")
    voice_code: str        # the voices' language ("en", "sw", "zu")
    speech: str            # what speech recognition listens for (Whisper code)
    instruction: str       # what Claude is told
    voices: tuple          # the voices that read it, best first
    sample: str            # a short line for "Play sample"


LANGUAGES = (
    Language("English", "en", "en", "en",
             "plain, easy English that a Kenyan or Nigerian audience enjoys",
             ("en-KE-ChilembaNeural", "en-KE-AsiliaNeural", "en-NG-AbeoNeural", "en-NG-EzinneNeural",
              "en-US-GuyNeural", "en-US-AriaNeural"),
             "Here is how I sound. Pick me if you like it."),
    Language("Swahili", "sw", "sw", "sw",
             "natural, everyday Kenyan Swahili (Kiswahili cha kawaida), the way people really talk on "
             "TikTok and YouTube in Kenya. Keep names, game words and brand names as they are",
             ("sw-KE-RafikiNeural", "sw-KE-ZuriNeural", "sw-TZ-DaudiNeural", "sw-TZ-RehemaNeural"),
             "Hivi ndivyo ninavyosikika. Nichague kama unapenda."),
    Language("Sheng", "sheng", "sw", "sw",
             "Sheng, the Nairobi street language: Swahili grammar mixed with English and Sheng slang "
             "(msee, manze, poa, fiti, kuchapa, mabeshte, doh, ati), the way young people in Nairobi talk "
             "and text. Fun and quick, never formal. Spell words the way they are said so a Swahili "
             "voice reads them well",
             ("sw-KE-RafikiNeural", "sw-KE-ZuriNeural"),
             "Manze, hivi ndio nasound. Kama iko poa, nichagua."),
    Language("Pidgin", "pcm", "en", "en",
             "Nigerian Pidgin English (Naija), the way people talk in Lagos skits and football banter "
             "(wetin, dey, abeg, sabi, wahala, omo, na so). Keep it easy for West and East Africans to follow",
             ("en-NG-AbeoNeural", "en-NG-EzinneNeural"),
             "Na so I dey sound. If e sweet you, pick me."),
    Language("Zulu", "zu", "zu", "zu",
             "isiZulu as spoken every day in South Africa, simple and warm. Keep names, game words and "
             "brand names as they are",
             ("zu-ZA-ThembaNeural", "zu-ZA-ThandoNeural"),
             "Nginjena uma ngikhuluma. Ngikhethe uma ungithanda."),
)

NAMES = tuple(lang.name for lang in LANGUAGES)
_BY_NAME = {lang.name.lower(): lang for lang in LANGUAGES}
_BY_CODE = {lang.code: lang for lang in LANGUAGES}
# The free voices these languages add to the Clip Editor's list (id, what to show, voice language).
EXTRA_VOICES = (
    ("sw-TZ-DaudiNeural", "Daudi · Tanzanian Swahili (man)", "sw"),
    ("sw-TZ-RehemaNeural", "Rehema · Tanzanian Swahili (woman)", "sw"),
    ("zu-ZA-ThembaNeural", "Themba · Zulu (man)", "zu"),
    ("zu-ZA-ThandoNeural", "Thando · Zulu (woman)", "zu"),
)


def get(name_or_code: str | None) -> Language:
    """A language by name ("Sheng") or code ("sheng", "sw"); English when unknown."""
    key = str(name_or_code or "").strip()
    return _BY_NAME.get(key.lower()) or _BY_CODE.get(key.lower()) or LANGUAGES[0]


def known(name_or_code: str | None) -> bool:
    key = str(name_or_code or "").strip().lower()
    return key in _BY_NAME or key in _BY_CODE


def voice_code_of(voice_id: str) -> str:
    """The language a voice speaks ("en", "sw", "zu"), from its id."""
    head = (voice_id or "").split("-")[0].lower()
    return head if head in ("sw", "zu") else "en"


def for_voice(voice_id: str) -> Language:
    """The language a script for this voice is written in when none was chosen."""
    return get({"sw": "Swahili", "zu": "Zulu"}.get(voice_code_of(voice_id), "English"))


def fits(lang: Language, voice_id: str) -> bool:
    """Can this voice read this language?"""
    return voice_code_of(voice_id) == lang.voice_code


def instruction(name_or_code: str | None) -> str:
    """The line Claude gets about the language (accepts the old "en" / "sw" too)."""
    lang = get(name_or_code)
    return f"{lang.name}: {lang.instruction}" if lang.code != "en" else lang.instruction


# ================================================================ per channel
def channel_languages(channel: str) -> dict:
    """{"voice": name, "captions": name or ""} for a channel: from its brand kit, else
    the language of its voice and captions as spoken ("")."""
    try:
        from clipping import brand_kits as B
        kit = B.get(channel)
    except Exception:  # noqa: BLE001 - kits are optional here
        kit = {}
    voice = kit.get("voice_language") if known(kit.get("voice_language")) else for_voice(kit.get("voice", "")).name
    captions = get(kit["captions_language"]).name if known(kit.get("captions_language")) else ""
    return {"voice": get(voice).name, "captions": captions}


# ================================================================ a project's language
def script_language(project) -> Language:
    """The language the voice-over is written in: chosen in the Voice tab, else its voice's."""
    voices = project.voices or {}
    if known(voices.get("language")):
        return get(voices["language"])
    from clipping.editor import voice as V
    return for_voice(V.settings(project)["default"])


def set_script_language(project, name: str) -> tuple[Language, str | None]:
    """Choose the voice-over language. When the default voice can't read it, the
    language's first voice is picked. Returns (language, new voice or None)."""
    from clipping.editor import voice as V
    lang = get(name)
    voices = dict(project.voices or {})
    voices["language"] = lang.name
    new_voice = None
    if not fits(lang, V.settings(project)["default"]):
        new_voice = lang.voices[0]
        voices["default"] = new_voice
    project.voices = voices
    return lang, new_voice
