"""
clipping.editor.gui.brand_kit_panel — The channel's brand kit in the Clip Editor (upgrade phase 5b).

**Brand kit…** beside the channel opens one window for the channel's look: caption
font and colours, title bar and border colours, logo, intro and outro stings, voice,
the layout new moments start with, and the Studio's caption style. Save keeps it for
every app (``clipping.brand_kits``); **Use on this edit** puts it on the open edit as
one Undo step. A saved kit is used on every new edit of that channel by itself.
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import colorchooser, filedialog, ttk

from clipping import brand_kits as B
from clipping.editor import layouts as L
from clipping.editor import styles
from clipping.editor.voice import VOICES
from clipping.ui.theme import CURRENT as _T

LAYOUT_LABELS = (("auto", "Follow the people"), ("crop", "Crop, I choose the position"),
                 ("fit_blur", "Whole picture, blurred behind"), ("split", "Split screen: gameplay and face"),
                 ("pip", "Picture in picture: face in a corner"))
TITLE_LABELS = (("off", "No title bar"), ("hook", "The hook"), ("part", "Part number"))
COLOUR_LABELS = (("caption_colour", "Caption words"), ("caption_highlight", "Word being spoken"),
                 ("bar", "Title bar"), ("bar_text", "Title bar words"), ("accent", "Title bar line"),
                 ("border", "Border"))
CORNER_LABELS = (("top-left", "Top left"), ("top-middle", "Top middle"), ("top-right", "Top right"))
VIDEO_TYPES = [("Videos", "*.mp4 *.mov *.mkv *.webm *.m4v"), ("All files", "*.*")]
PICTURE_TYPES = [("Pictures", "*.png *.jpg *.jpeg *.webp"), ("All files", "*.*")]


class BrandKitMixin:
    # ------------------------------------------------------------------ on every edit
    def apply_brand_kit_to_new_edit(self):
        """A new edit of a channel that has a saved kit starts in the kit's look."""
        if B.has_kit(self.project.channel):
            B.apply_to_project(self.project, B.get(self.project.channel), self._saved_boxes)

    def _saved_boxes(self, source):
        """Split screen and picture in picture boxes saved for this creator (phase 5a)."""
        if source is None:
            return None
        return (self.settings.get("layout_boxes") or {}).get(L.creator_key(source))

    def keep_stings_in_place(self):
        """After every change: the intro first, the outro last, and stings that
        waited for the edit's first moment put in. New moments that start in split
        screen or picture in picture get the creator's saved boxes."""
        changed = B.pin_stings(self.project)
        for seg in self.project.segments:
            fr = seg.framing
            if fr.mode in ("split", "pip") and not fr.face_box and not seg.reaction:
                saved = self._saved_boxes(self.project.source(seg.source_id))
                if saved and saved.get("face"):
                    fr.main_box = L.clean_box(saved["main"]) if saved.get("main") else None
                    fr.face_box = L.clean_box(saved["face"], L.DEFAULT_FACE)
                    changed = True
        return changed

    # ------------------------------------------------------------------ the window
    def open_brand_kit(self):
        channel = self.project.channel
        kit = B.get(channel)
        if not kit["logo"]:            # the logo already saved for this channel in the editor
            saved = (self.settings.get("logos") or {}).get(channel) or {}
            if saved.get("path") and os.path.exists(saved["path"]):
                kit.update(logo=saved["path"], logo_corner=saved.get("corner", kit["logo_corner"]),
                           logo_size=saved.get("size", kit["logo_size"]))
        win = tk.Toplevel(self.root)
        win.title(f"Brand kit: {channel}")
        win.transient(self.root)
        win.configure(background=_T["bg"])
        outer = ttk.Frame(win, style="Card.TFrame", padding=14)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text=f"{channel} brand kit", style="Card.TLabel",
                  font=(self.base_font[0], self.base_font[1] + 3, "bold")).pack(anchor="w")
        saved_note = "Saved: every new edit of this channel starts with it." if B.has_kit(channel) else \
            "Not saved yet: this is the channel's starting look."
        ttk.Label(outer, text=saved_note + " The Studio uses its voice, caption style and logo.",
                  style="Help.TLabel", wraplength=560, justify="left").pack(anchor="w", pady=(0, 8))
        cols = ttk.Frame(outer, style="Card.TFrame")
        cols.pack(fill="both", expand=True)
        left = ttk.Frame(cols, style="Card.TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))
        right = ttk.Frame(cols, style="Card.TFrame")
        right.pack(side="left", fill="both", expand=True)
        v = {}

        def heading(parent, text):
            ttk.Label(parent, text=text, style="Card.TLabel",
                      font=(self.base_font[0], self.base_font[1], "bold")).pack(anchor="w", pady=(8, 2))

        def row(parent, label):
            r = ttk.Frame(parent, style="Card.TFrame")
            r.pack(fill="x", pady=1)
            ttk.Label(r, text=label, style="Card.TLabel", width=17).pack(side="left")
            return r

        def combo(parent, label, key, pairs, width=22):
            labels = dict(pairs)
            v[key] = tk.StringVar(value=labels.get(kit[key], kit[key]))
            ttk.Combobox(row(parent, label), textvariable=v[key], state="readonly", width=width,
                         values=[lab for _k, lab in pairs]).pack(side="left")

        # captions
        heading(left, "Captions")
        fonts = [(f, f) for f in styles.FONTS]
        combo(left, "Font", "caption_font", fonts)
        combo(left, "Where", "caption_position", list(styles.POSITION_LABELS.items()))
        # colours
        heading(left, "Colours")
        swatches = {}
        for key, label in COLOUR_LABELS:
            r = row(left, label)
            v[key] = tk.StringVar(value=kit[key])
            sw = tk.Label(r, width=3, background="#" + kit[key], relief="solid", borderwidth=1)
            sw.pack(side="left", padx=(0, 6))
            swatches[key] = sw
            e = ttk.Entry(r, textvariable=v[key], width=8)
            e.pack(side="left")

            def pick(k=key):
                got = colorchooser.askcolor(color="#" + v[k].get(), parent=win, title="Pick a colour")
                if got and got[1]:
                    v[k].set(got[1].lstrip("#").upper())
            ttk.Button(r, text="Pick…", width=0, command=pick).pack(side="left", padx=(6, 0))

            def show(*_a, k=key):
                value = v[k].get().lstrip("#")
                if len(value) == 6:
                    try:
                        swatches[k].configure(background="#" + value)
                    except tk.TclError:
                        pass
            v[key].trace_add("write", show)
        combo(left, "Title bar font", "title_font", fonts)
        combo(left, "Title bar", "title", TITLE_LABELS)
        v["title_place"] = tk.StringVar(value=kit["title_place"])
        r = row(left, "Title bar sits")
        for value, text in (("top", "Top"), ("bottom", "Bottom")):
            ttk.Radiobutton(r, text=text, value=value, variable=v["title_place"],
                            style="Card.TRadiobutton").pack(side="left", padx=(0, 8))
        v["show_border"] = tk.BooleanVar(value=kit["show_border"])
        ttk.Checkbutton(left, text="Border round the video", variable=v["show_border"],
                        style="Card.TCheckbutton").pack(anchor="w", pady=(2, 0))

        # logo and stings
        heading(right, "Logo")

        def file_row(parent, label, key, types):
            r = row(parent, label)
            v[key] = tk.StringVar(value=kit[key])
            shown = tk.StringVar()

            def refresh(*_a):
                p = v[key].get()
                shown.set(os.path.basename(p) if p else "None")
            v[key].trace_add("write", refresh)
            refresh()
            ttk.Label(r, textvariable=shown, style="Card.TLabel", width=16).pack(side="left")

            def choose():
                p = filedialog.askopenfilename(parent=win, filetypes=types)
                if p:
                    v[key].set(p)
            ttk.Button(r, text="Choose…", width=0, command=choose).pack(side="left", padx=(4, 0))
            ttk.Button(r, text="None", width=0, command=lambda: v[key].set("")).pack(side="left", padx=(4, 0))

        file_row(right, "Picture", "logo", PICTURE_TYPES)
        combo(right, "Corner", "logo_corner", CORNER_LABELS, 12)
        v["logo_size"] = tk.DoubleVar(value=kit["logo_size"])
        ttk.Scale(row(right, "Size"), from_=0.06, to=0.3, variable=v["logo_size"],
                  orient="horizontal").pack(side="left", fill="x", expand=True)
        heading(right, "Intro and outro")
        ttk.Label(right, text=f"Short videos (up to {B.STING_MAX:g} s are used) put first and last in every edit.",
                  style="Help.TLabel", wraplength=300, justify="left").pack(anchor="w")
        file_row(right, "Intro", "intro", VIDEO_TYPES)
        file_row(right, "Outro", "outro", VIDEO_TYPES)
        # voice and layout
        heading(right, "Voice and layout")
        from clipping import languages as L
        lang_pairs = [(n, n) for n in L.NAMES]
        cap_pairs = [("", "As spoken")] + lang_pairs
        combo(right, "Speaks", "voice_language", lang_pairs, 14)
        v["voice"] = tk.StringVar(value=kit["voice"])
        voice_box = ttk.Combobox(row(right, "Voice"), textvariable=v["voice"], width=24,
                                 values=[x[0] for x in VOICES])
        voice_box.pack(side="left")
        combo(right, "Captions in", "captions_language", cap_pairs, 14)

        def language_picked(*_a):           # upgrade phase 8: a voice that speaks it
            lang = L.get(v["voice_language"].get())
            if not L.fits(lang, v["voice"].get()):
                v["voice"].set(lang.voices[0])

        def voice_picked(*_a):
            if not L.fits(L.get(v["voice_language"].get()), v["voice"].get()):
                v["voice_language"].set(L.for_voice(v["voice"].get()).name)
        v["voice_language"].trace_add("write", language_picked)
        voice_box.bind("<<ComboboxSelected>>", voice_picked)
        from clipping.editor.sound import VOICE_EFFECTS
        effects = [("", "None")] + [(k, k.capitalize()) for k in VOICE_EFFECTS if k]
        combo(right, "Voice effect", "voice_effect", effects, 14)
        combo(right, "New moments", "layout", LAYOUT_LABELS, 26)
        combo(right, "Studio captions", "studio_style", [(s, s.capitalize()) for s in B.STUDIO_STYLES], 14)

        def collect() -> dict:
            out = dict(kit)
            for key, var in v.items():
                out[key] = var.get()
            for key, pairs in (("caption_position", styles.POSITION_LABELS.items()), ("title", TITLE_LABELS),
                               ("logo_corner", CORNER_LABELS), ("voice_effect", effects), ("layout", LAYOUT_LABELS),
                               ("studio_style", [(s, s.capitalize()) for s in B.STUDIO_STYLES]),
                               ("captions_language", cap_pairs)):
                back = {lab: k for k, lab in pairs}
                out[key] = back.get(out[key], out[key])
            return B.clean(out, channel)

        def from_edit():
            got = B.from_project(self.project, collect())
            for key, var in v.items():
                value = got[key]
                pairs = {"caption_position": styles.POSITION_LABELS.items(), "title": TITLE_LABELS,
                         "logo_corner": CORNER_LABELS, "voice_effect": effects, "layout": LAYOUT_LABELS,
                         "studio_style": [(s, s.capitalize()) for s in B.STUDIO_STYLES],
                         "captions_language": cap_pairs}.get(key)
                var.set(dict(pairs).get(value, value) if pairs else value)

        def save(use=False):
            new = B.save(channel, collect())
            win.destroy()
            if use:
                self.use_brand_kit(new)
            else:
                self.status(f"Saved the {channel} brand kit: {B.describe(new)}.")
                self._refresh_brand_button()

        def reset():
            B.forget(channel)
            win.destroy()
            self.status(f"The {channel} brand kit is back to the channel's starting look.")
            self._refresh_brand_button()

        foot = ttk.Frame(outer, style="Card.TFrame")
        foot.pack(fill="x", pady=(12, 0))
        ttk.Button(foot, text="Take from this edit", width=0, command=from_edit).pack(side="left")
        ttk.Button(foot, text="Starting look", width=0, command=reset).pack(side="left", padx=(6, 0))
        ttk.Button(foot, text="Save and use on this edit", style="Accent.TButton",
                   command=lambda: save(True)).pack(side="right")
        ttk.Button(foot, text="Save", command=save).pack(side="right", padx=(0, 6))
        ttk.Button(foot, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 6))
        self._brand_window = {"win": win, "vars": v, "collect": collect, "save": save, "from_edit": from_edit,
                              "reset": reset}
        return win

    def use_brand_kit(self, kit: dict | None = None):
        """Put the channel's kit on the open edit (one Undo step)."""
        kit = kit or B.get(self.project.channel)
        notes = B.apply_to_project(self.project, kit, self._saved_boxes)
        B.pin_stings(self.project)
        self.commit(" ".join([f"Used the {self.project.channel} brand kit: {B.describe(kit)}."] + notes))

    def _refresh_brand_button(self):
        if getattr(self, "brand_btn", None) is not None:
            has = B.has_kit(self.project.channel)
            self.brand_btn.configure(text="Brand kit ✓" if has else "Brand kit…")
