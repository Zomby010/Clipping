"""
clipping.editor.gui.look_panels — Phase B controls on the Framing tab:

  Freeze frame   hold the picture at the playhead (0.3 to 5 s); the moment
                 splits and the freeze plays in between
  Transition     how the picked moment joins the one before it: cut, fade,
                 dissolve, slide or zoom, 0.2 to 1 s (it overlaps the two, so
                 the video gets shorter; the cut list says by how much)
  Colour         a look (Vivid, Warm, Cool, Black and white, Faded, Punchy) or
                 your own brightness, contrast, saturation and warmth, for the
                 picked moment or every moment

All of it is drawn by the same ffmpeg pass as before, so preview and export
match. Each change is one Undo step. Mixed into EditorApp (gui/app.py).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from clipping.editor import looks as L
from clipping.editor import project as P
from clipping.editor import timeline
from clipping.editor.gui.widgets import Section

TRANSITION_NAMES = (("cut", "Cut (none)"), ("fade", "Fade through black"), ("dissolve", "Dissolve"),
                    ("slide", "Slide"), ("zoom", "Zoom"))
TRANSITION_LENGTHS = ("0.2", "0.3", "0.5", "0.75", "1")
FREEZE_LENGTHS = ("0.5", "1", "1.5", "2", "3", "5")
SLIDERS = (("brightness", "Brightness"), ("contrast", "Contrast"), ("saturation", "Saturation"),
           ("warmth", "Warmth (− cool, + warm)"))


class LookPanelsMixin:
    def _build_phase_b(self, t):
        # ---------------- freeze frame
        sec = Section(t, "Freeze frame", self.base_font, open_=False)
        b = sec.body
        ttk.Label(b, text="Holds the picture at the player's spot. The moment's own sound pauses; "
                          "music and voices carry on.", style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w")
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Seconds", style="Card.TLabel").pack(side="left")
        self.freeze_secs = tk.StringVar(value="1.5")
        box = ttk.Combobox(row, textvariable=self.freeze_secs, values=FREEZE_LENGTHS, width=5)
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._freeze_length_changed())
        box.bind("<Return>", lambda e: self._freeze_length_changed())
        ttk.Button(row, text="Freeze here", width=0, command=self.freeze_here).pack(side="left", padx=(6, 0))
        self.freeze_info = tk.StringVar()
        ttk.Label(b, textvariable=self.freeze_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

        # ---------------- transition
        sec = Section(t, "Transition from the moment before", self.base_font, open_=False)
        b = sec.body
        self.join_kind = tk.StringVar(value=TRANSITION_NAMES[0][1])
        box = ttk.Combobox(b, textvariable=self.join_kind, values=[n for _, n in TRANSITION_NAMES],
                           state="readonly", width=20)
        box.pack(anchor="w")
        box.bind("<<ComboboxSelected>>", lambda e: self._join_changed())
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Lasts (s)", style="Card.TLabel").pack(side="left")
        self.join_secs = tk.StringVar(value="0.5")
        box = ttk.Combobox(row, textvariable=self.join_secs, values=TRANSITION_LENGTHS, width=5, state="readonly")
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._join_changed())
        ttk.Button(row, text="Use for all joins", width=0, command=self.join_to_all).pack(side="left", padx=(6, 0))
        self.join_info = tk.StringVar()
        ttk.Label(b, textvariable=self.join_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

        # ---------------- colour
        sec = Section(t, "Colour and filters", self.base_font, open_=False)
        b = sec.body
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="Look", style="Card.TLabel").pack(side="left")
        self.look_preset = tk.StringVar(value="As filmed")
        box = ttk.Combobox(row, textvariable=self.look_preset, values=list(L.PRESETS), state="readonly", width=16)
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._preset_picked())
        self.look_vars = {}
        for key, label in SLIDERS:
            ttk.Label(b, text=label, style="Card.TLabel").pack(anchor="w", pady=(6, 0))
            var = tk.DoubleVar(value=L.NEUTRAL[key])
            lo, hi = L.RANGES[key]
            s = ttk.Scale(b, from_=lo, to=hi, variable=var, orient="horizontal")
            s.pack(fill="x")
            s.bind("<ButtonRelease-1>", lambda e: self._look_changed())
            self.look_vars[key] = var
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="For all moments", width=0, command=self.look_to_all).pack(side="left")
        ttk.Button(row, text="As filmed", width=0, command=self.look_reset).pack(side="left", padx=4)
        self.look_info = tk.StringVar()
        ttk.Label(b, textvariable=self.look_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

    # ================================================================ refresh
    def _refresh_phase_b(self, seg, index: int):
        names = dict(TRANSITION_NAMES)
        self.join_kind.set(names.get(seg.join or "cut", names["cut"]))
        self.join_secs.set(f"{seg.join_seconds:g}")
        if index == 0:
            self.join_info.set("The first moment has nothing before it.")
        else:
            d = timeline.overlap(self.project.segments, index)
            if (seg.join or "cut") != "cut" and d < seg.join_seconds - 0.03:
                self.join_info.set(f"Shortened to {d:.2f} s: a transition can take at most half of either moment.")
            else:
                self.join_info.set("")
        if seg.freeze:
            self.freeze_secs.set(f"{seg.freeze:g}")
            self.freeze_info.set(f"Moment {index + 1} is a freeze frame of {seg.freeze:g} s. "
                                 "Change Seconds to make it longer or shorter.")
        else:
            self.freeze_info.set("Watch My cut, stop where you want it, then press Freeze here.")
        look = L.clean(seg.look)
        self.look_preset.set(look.get("preset", "As filmed" if not look else "Your own"))
        for key, var in self.look_vars.items():
            var.set(L.value(look, key))
        self.look_info.set(f"Moment {index + 1}: {L.describe(look)}")

    def transitions_note(self) -> str:
        """Extra words for the cut list total when transitions shorten the video."""
        lost = timeline.transitions_time(self.project.segments)
        return f" Transitions take off {lost:.1f} s." if lost > 0 else ""

    # ================================================================ freeze
    def freeze_here(self):
        t = self._cut_time()
        if t is None:
            self.status("Watch My cut and stop the player where the picture should hold.")
            if self.project.segments and self.watch.get() != "cut":
                self.watch.set("cut")
                self._watch_changed()
            return
        if self.preview_stale:
            self.status("My cut is still updating. Press Freeze here when the new preview shows.")
            return
        try:
            secs = float(self.freeze_secs.get())
            seg = P.add_freeze(self.project, t, secs)
        except ValueError as e:
            self.status(str(e) if "could not convert" not in str(e) else "Type the seconds as a number.")
            return
        self.commit(f"Freeze frame of {seg.freeze:g} s at {timeline.format_time(t, True)}. "
                    f"Your video is now {timeline.format_time(self.project.total_length, True)}.",
                    keep_selection=seg.id)

    def _freeze_length_changed(self):
        if self._loading:
            return
        i = self.selected_index()
        if i is None or not self.project.segments[i].freeze:
            return
        try:
            secs = float(self.freeze_secs.get())
        except ValueError:
            self.status("Type the seconds as a number.")
            return
        seg = self.project.segments[i]
        seg.freeze = round(min(P.FREEZE_SECONDS[1], max(P.FREEZE_SECONDS[0], secs)), 2)
        self.commit(f"The freeze frame now lasts {seg.freeze:g} s.", keep_selection=seg.id)

    # ================================================================ transitions
    def _join_changed(self):
        if self._loading:
            return
        i = self.selected_index()
        if i is None:
            return
        if i == 0:
            self.status("The first moment has nothing before it to join.")
            self._refresh_framing()
            return
        seg = self.project.segments[i]
        kind = {n: v for v, n in TRANSITION_NAMES}.get(self.join_kind.get(), "cut")
        seg.join = kind
        seg.join_seconds = float(self.join_secs.get())
        note = "a cut" if kind == "cut" else f"a {self.join_kind.get().lower()} of {seg.join_seconds:g} s"
        self.commit(f"Moment {i + 1} now joins the one before with {note}. "
                    f"Your video is {timeline.format_time(self.project.total_length, True)}.", keep_selection=seg.id)

    def join_to_all(self):
        i = self.selected_index()
        if i is None:
            return
        kind = {n: v for v, n in TRANSITION_NAMES}.get(self.join_kind.get(), "cut")
        secs = float(self.join_secs.get())
        for seg in self.project.segments[1:]:
            if seg.split_here or seg.freeze:   # keep a split moment and its freeze or reaction seamless
                continue
            seg.join, seg.join_seconds = kind, secs
        sel = self.project.segments[i].id
        self.commit(f"Every join is now: {self.join_kind.get()}. Your video is "
                    f"{timeline.format_time(self.project.total_length, True)}.{self.transitions_note()}",
                    keep_selection=sel)

    # ================================================================ colour
    def _current_look(self) -> dict:
        return L.clean({k: round(v.get(), 3) for k, v in self.look_vars.items()})

    def _preset_picked(self):
        if self._loading:
            return
        i = self.selected_index()
        if i is None:
            return
        seg = self.project.segments[i]
        seg.look = L.from_preset(self.look_preset.get())
        self.commit(f"Moment {i + 1}: {L.describe(seg.look)}.", keep_selection=seg.id)

    def _look_changed(self):
        if self._loading:
            return
        i = self.selected_index()
        if i is None:
            return
        seg = self.project.segments[i]
        seg.look = self._current_look()
        self.commit(f"Moment {i + 1}: {L.describe(seg.look)}.", keep_selection=seg.id)

    def look_to_all(self):
        i = self.selected_index()
        if i is None:
            return
        ref = self.project.segments[i]
        for seg in self.project.segments:
            if not seg.reaction:
                seg.look = dict(ref.look)
        defaults = dict(self.project.defaults or {})
        if ref.look:
            defaults["look"] = dict(ref.look)       # new moments get it too
        else:
            defaults.pop("look", None)
        self.project.defaults = defaults
        self.commit(f"Every moment: {L.describe(ref.look)}.", keep_selection=ref.id)

    def look_reset(self):
        i = self.selected_index()
        if i is None:
            return
        seg = self.project.segments[i]
        seg.look = {}
        self.commit(f"Moment {i + 1} is as filmed again.", keep_selection=seg.id)
