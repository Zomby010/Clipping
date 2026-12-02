"""
clipping.editor.gui.sound_tools — Phase C panels:

  Music and SFX tab
    Clean up sound    noise reduction for the picked moment, every moment,
                      or the lines you recorded with the mic
    Remove silences   Find silences lists the quiet parts (shaded red on the
                      timeline); untick any to keep, then Cut the ticked ones
    Beats             Find beats marks the music's beats on the Music lane;
                      dragging snaps to them, Snap cuts to beats moves the cuts
  Voice tab
    Voice effect      deep, high, robot, echo or radio, for the picked line or
                      every line
  Export tab
    Save sound only…  the exact export mix as MP3 or WAV

Slow work runs as a background job with progress and Stop. Every change is one
Undo step. Mixed into EditorApp (gui/app.py).
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, ttk

from clipping.ui.theme import CURRENT as _T  # the colours in use (light or dark)
from clipping.editor import audio_mix as A
from clipping.editor import beats as B
from clipping.editor import project as P
from clipping.editor import sound as SD
from clipping.editor import timeline


class SoundToolsMixin:
    _silences: list = []
    # ================================================================ build
    def _build_sound_tools(self, page):
        t = self._section(page, "Clean up sound", open_=False)
        ttk.Label(t, text="Takes out steady hiss, hum and wind from a moment's own sound.", style="Help.TLabel",
                  wraplength=255, justify="left").pack(anchor="w")
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Picked moment", style="Card.TLabel").pack(side="left")
        self.denoise_var = tk.StringVar(value="Off")
        box = ttk.Combobox(row, textvariable=self.denoise_var, values=[n for _, n in SD.DENOISE_NAMES],
                           state="readonly", width=8)
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._denoise_changed())
        ttk.Button(row, text="For all moments", width=0, command=self.denoise_all).pack(side="left", padx=(4, 0))
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Mic recordings", style="Card.TLabel").pack(side="left")
        self.mic_denoise_var = tk.StringVar(value="Off")
        box = ttk.Combobox(row, textvariable=self.mic_denoise_var, values=[n for _, n in SD.DENOISE_NAMES],
                           state="readonly", width=8)
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._mic_denoise_changed())

        t = self._section(page, "Remove silences", open_=False)
        ttk.Label(t, text="Finds quiet parts of your moments. Nothing is cut until you press Cut the ticked ones.",
                  style="Help.TLabel", wraplength=255, justify="left").pack(anchor="w")
        ttk.Button(t, text="Find silences", command=self.find_silences).pack(anchor="w", pady=(4, 2))
        self.silence_list = tk.Listbox(t, height=5, selectmode="multiple", exportselection=False, relief="flat",
                                       activestyle="none", highlightthickness=1, highlightbackground=_T["line"],
                                       selectbackground=_T["accent"], font=self.base_font)
        self.silence_list.pack(fill="x")
        self.silence_list.bind("<<ListboxSelect>>", lambda e: self._silence_picked())
        ttk.Button(t, text="Cut the ticked ones", command=self.cut_silences).pack(anchor="w", pady=(4, 0))
        self.silence_info = tk.StringVar(value="Ticked (orange) parts get cut. Click one to untick it.")
        ttk.Label(t, textvariable=self.silence_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

        t = self._section(page, "Beats", open_=False)
        ttk.Label(t, text="Marks the music's beats on the timeline so cuts can land on them. Best on songs "
                          "with a clear drum.", style="Help.TLabel", wraplength=255, justify="left").pack(anchor="w")
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Find beats", width=0, command=self.find_beats).pack(side="left")
        ttk.Button(row, text="Snap cuts to beats", width=0, command=self.snap_to_beats).pack(side="left", padx=4)
        self.beat_snap = tk.BooleanVar(value=True)
        ttk.Checkbutton(t, text="Dragging snaps to beats too", variable=self.beat_snap,
                        style="Card.TCheckbutton").pack(anchor="w", pady=(4, 0))
        self.beat_info = tk.StringVar()
        ttk.Label(t, textvariable=self.beat_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

    def _build_voice_effect(self, page):
        t = self._section(page, "Voice effect", open_=False)
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="Picked line", style="Card.TLabel").pack(side="left")
        self.effect_var = tk.StringVar(value="Same as all")
        box = ttk.Combobox(row, textvariable=self.effect_var, state="readonly", width=11,
                           values=["Same as all"] + [n for _, n in SD.EFFECT_NAMES])
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._line_effect_changed())
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Every line", style="Card.TLabel").pack(side="left")
        self.effect_all_var = tk.StringVar(value="None")
        box = ttk.Combobox(row, textvariable=self.effect_all_var, state="readonly", width=11,
                           values=[n for _, n in SD.EFFECT_NAMES])
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._all_effect_changed())
        ttk.Label(t, text="Deep, High, Robot, Echo or Radio. Heard in My cut and the export.",
                  style="Help.TLabel", wraplength=255, justify="left").pack(anchor="w", pady=(2, 0))

    def _build_audio_export(self, parent):
        ttk.Button(parent, text="Save sound only…", width=0, command=self.save_sound_only).pack(anchor="w", pady=1)

    # ================================================================ refresh
    def _refresh_sound_tools(self):
        names = dict(SD.DENOISE_NAMES)
        i = self.selected_index()
        seg = self.project.segments[i] if i is not None else None
        self.denoise_var.set(names.get(seg.denoise if seg else "", "Off"))
        self.mic_denoise_var.set(names.get((self.project.voices or {}).get("mic_denoise", ""), "Off"))
        self.effect_all_var.set(dict(SD.EFFECT_NAMES).get((self.project.voices or {}).get("effect", ""), "None"))
        m = A.music(self.project)
        found = B.edit_beats(self.project)
        if not m:
            self.beat_info.set("Pick a music track first.")
        elif found:
            self.beat_info.set(f"{m.get('bpm', 0):g} beats a minute, {len(found)} beats in your video.")
        else:
            self.beat_info.set("Press Find beats.")
        lid = self._selected_line_id() if hasattr(self, "script_tree") else None
        line = next((ln for ln in self.project.script_lines if ln.get("id") == lid), None)
        if line is None or line.get("effect") is None:
            self.effect_var.set("Same as all")
        else:
            self.effect_var.set(dict(SD.EFFECT_NAMES).get(line["effect"], "None"))

    def extra_snap_times(self) -> list[float]:
        """Times the timeline also snaps to while dragging: the beats (phase C)."""
        return B.edit_beats(self.project) if getattr(self, "beat_snap", None) and self.beat_snap.get() else []

    def draw_phase_c_marks(self, c, x_of, lane_y, lane_h, total):
        """Beat ticks on the Music lane and the found silences on the Moments lane."""
        y = lane_y("Music")
        for b in B.edit_beats(self.project):
            x = x_of(b)
            c.create_line(x, y + 1, x, y + lane_h - 1, fill="#2b8a3e")
        y = lane_y("Moments")
        picked = set(self.silence_list.curselection()) if self._silences else set()
        for n, s in enumerate(self._silences):
            fill = "#ff6b6b" if n in picked else "#ffc9c9"
            c.create_rectangle(x_of(s.edit_start), y + 3, x_of(s.edit_end), y + lane_h - 3, fill=fill,
                               outline=_T["bad"], stipple="gray50")

    # ================================================================ noise
    def _denoise_changed(self):
        if self._loading:
            return
        i = self.selected_index()
        if i is None:
            self.status("Pick a moment in the cut list first.")
            return
        seg = self.project.segments[i]
        seg.denoise = {n: v for v, n in SD.DENOISE_NAMES}.get(self.denoise_var.get(), "")
        self.commit(f"Noise reduction on moment {i + 1}: {self.denoise_var.get()}.", keep_selection=seg.id)

    def denoise_all(self):
        level = {n: v for v, n in SD.DENOISE_NAMES}.get(self.denoise_var.get(), "")
        for seg in self.project.segments:
            if not seg.freeze:
                seg.denoise = level
        sel = self.tree.selection()[0] if self.tree.selection() else None
        self.commit(f"Noise reduction on every moment: {self.denoise_var.get()}.", keep_selection=sel)

    def _mic_denoise_changed(self):
        if self._loading:
            return
        voices = dict(self.project.voices or {})
        voices["mic_denoise"] = {n: v for v, n in SD.DENOISE_NAMES}.get(self.mic_denoise_var.get(), "")
        self.project.voices = voices
        self.commit(f"Noise reduction on your mic recordings: {self.mic_denoise_var.get()}.")

    # ================================================================ silences
    def find_silences(self):
        if not self.project.segments:
            self.status("Add some moments first.")
            return
        snap = P.Project.from_dict(self.project.to_dict())

        def work(progress):
            return SD.find_silences(snap, progress, self.cancel)

        def done(found):
            self._silences = found
            self._silence_key = [seg.__dict__.get("id") for seg in snap.segments], \
                [(seg.source_in, seg.source_out, seg.speed, seg.freeze) for seg in snap.segments]
            self.silence_list.delete(0, "end")
            for s in found:
                i = next((n for n, seg in enumerate(self.project.segments) if seg.id == s.segment_id), 0)
                self.silence_list.insert("end", f"Moment {i + 1}: {timeline.format_time(s.edit_start, True)} to "
                                                f"{timeline.format_time(s.edit_end, True)} ({s.length:g} s)")
            self.silence_list.selection_set(0, "end")
            self._silence_picked()
            self.status(f"Found {len(found)} quiet part(s)." if found else "No quiet parts found in your moments.")
            self.draw_timeline()

        self.run_job("Listening for quiet parts…", work, done)

    def _picked_silences(self):
        return [self._silences[n] for n in self.silence_list.curselection() if n < len(self._silences)]

    def _silence_picked(self):
        picked = self._picked_silences()
        total = sum(s.length for s in picked)
        inside = SD.what_is_inside(self.project, picked)
        note = f"{len(picked)} ticked: cutting them makes the video {total:.1f} s shorter."
        if inside:
            note += " Careful, these would go too: " + "; ".join(inside[:3]) + ("…" if len(inside) > 3 else "")
        self.silence_info.set(note if self._silences else "Press Find silences.")
        self.draw_timeline()

    def cut_silences(self):
        picked = self._picked_silences()
        if not picked:
            self.status("Tick at least one quiet part (or press Find silences).")
            return
        now = [seg.id for seg in self.project.segments], \
            [(seg.source_in, seg.source_out, seg.speed, seg.freeze) for seg in self.project.segments]
        if now != getattr(self, "_silence_key", None):
            self._forget_silences()
            self.status("The cut changed since the silences were found. Press Find silences again.")
            return
        n = SD.cut_silences(self.project, picked)
        self._silences = []
        self.silence_list.delete(0, "end")
        self.commit(f"Cut {n} quiet part(s). Your video is now "
                    f"{timeline.format_time(self.project.total_length, True)}. Undo brings them back.")

    def _forget_silences(self):
        """Found silences belong to the edit as it was; a change makes them stale."""
        if self._silences:
            self._silences = []
            self.silence_list.delete(0, "end")
            self.silence_info.set("The edit changed: press Find silences again.")

    # ================================================================ beats
    def find_beats(self):
        m = A.music(self.project)
        if not m or not os.path.exists(m["path"]):
            self.status("Pick a music track on this tab first.")
            return
        path = m["path"]

        def work(progress):
            info = B.find_beats(path)
            progress(1.0)
            return info

        def done(info):
            if not A.music(self.project) or A.music(self.project)["path"] != path:
                return
            B.store(self.project, info)
            self.commit(f"Found {len(info['beats'])} beats ({info['bpm']:g} a minute). They show on the Music lane.")

        self.run_job("Finding the beats…", work, done)

    def snap_to_beats(self):
        if not B.edit_beats(self.project):
            self.status("Press Find beats first.")
            return
        n = B.snap_cuts(self.project)
        if not n:
            self.status(f"No cut is within {B.SNAP:g} s of a beat.")
            return
        self.commit(f"Moved {n} cut(s) onto the beat. Undo puts them back.")

    # ================================================================ voice effect
    def _line_effect_changed(self):
        if self._loading:
            return
        lid = self._selected_line_id()
        line = next((ln for ln in self.project.script_lines if ln.get("id") == lid), None)
        if line is None:
            self.status("Pick a script line first.")
            return
        name = self.effect_var.get()
        if name == "Same as all":
            line.pop("effect", None)
        else:
            line["effect"] = {n: v for v, n in SD.EFFECT_NAMES}.get(name, "")
        self.commit(f"Voice effect for this line: {name}.")

    def _all_effect_changed(self):
        if self._loading:
            return
        voices = dict(self.project.voices or {})
        voices["effect"] = {n: v for v, n in SD.EFFECT_NAMES}.get(self.effect_all_var.get(), "")
        self.project.voices = voices
        self.commit(f"Voice effect for every line: {self.effect_all_var.get()}.")

    # ================================================================ sound only
    def save_sound_only(self):
        if not self.project.segments:
            self.status("Add some moments first.")
            return
        name = P.safe_name((self.project.upload or {}).get("title") or self.project.title)
        path = filedialog.asksaveasfilename(title="Save the sound", initialdir=self.ready_root,
                                            initialfile=f"{name}.mp3", defaultextension=".mp3",
                                            filetypes=[("MP3", "*.mp3"), ("WAV", "*.wav")])
        if not path:
            return
        snap = P.Project.from_dict(self.project.to_dict())
        snap.folder = self.ensure_folder()

        def work(progress):
            return SD.export_audio(snap, path, progress, self.cancel)

        def done(out):
            self.status(f"Saved the sound: {out}")

        self.run_job("Saving the sound…", work, done)

