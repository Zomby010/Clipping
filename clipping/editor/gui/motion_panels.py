"""
clipping.editor.gui.motion_panels — Phase D controls.

  Framing tab, "Motion" section (the picked moment)
    Speed ramp to   the speed at the end of the moment (the start uses Speed)
    Reverse         plays it backwards (moments up to 15 s)
    Flip / Turn     left-right or upside down; turn 90, 180 or 270 degrees
    Steady it       ffmpeg's vidstab, worked out once in the background
  Framing tab, "Keyframes" section
    Add keyframe here   keeps the zoom, position and moment volume at the
                        player's spot; in between they change in straight lines
    Fade a thing        opacity keyframes for a pop-up, arrow, circle or the logo
  Reactions tab, "Visual effects" section
    Shake, Glitch, Blur, Flash, Zoom punch at the player's spot, for a length

Every change is one Undo step. Mixed into EditorApp (gui/app.py).
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk

from clipping.ui.theme import CURRENT as _T  # the colours in use (light or dark)
from clipping.editor import motion as M
from clipping.editor import overlays as O
from clipping.editor import project as P
from clipping.editor import timeline
from clipping.editor.gui.widgets import Section

RAMP_CHOICES = ("No ramp", "0.25x", "0.5x", "0.75x", "1x", "1.5x", "2x", "3x", "4x")
TURNS = (("0", "No turn"), ("90", "90° right"), ("180", "Upside down (180°)"), ("270", "90° left"))


class MotionPanelsMixin:
    # ================================================================ build
    def _build_motion(self, t):
        sec = Section(t, "Motion", self.base_font, open_=False)
        b = sec.body
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="Speed ramp to", style="Card.TLabel").pack(side="left")
        self.ramp_var = tk.StringVar(value="No ramp")
        box = ttk.Combobox(row, textvariable=self.ramp_var, values=RAMP_CHOICES, state="readonly", width=8)
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._motion_changed())
        ttk.Label(b, text="Starts at the Speed above and ends at this one.", style="Help.TLabel",
                  wraplength=255, justify="left").pack(anchor="w")
        self.reverse_var = tk.BooleanVar()
        ttk.Checkbutton(b, text="Play it backwards", variable=self.reverse_var, style="Card.TCheckbutton",
                        command=self._motion_changed).pack(anchor="w", pady=(4, 0))
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Flip", style="Card.TLabel").pack(side="left")
        self.flip_var = tk.StringVar(value=M.FLIPS[0][1])
        box = ttk.Combobox(row, textvariable=self.flip_var, values=[n for _, n in M.FLIPS], state="readonly", width=12)
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._motion_changed())
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Turn", style="Card.TLabel").pack(side="left")
        self.turn_var = tk.StringVar(value=TURNS[0][1])
        box = ttk.Combobox(row, textvariable=self.turn_var, values=[n for _, n in TURNS], state="readonly", width=16)
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._motion_changed())
        self.stab_var = tk.BooleanVar()
        ttk.Checkbutton(b, text="Steady a shaky moment", variable=self.stab_var, style="Card.TCheckbutton",
                        command=self._stab_changed).pack(anchor="w", pady=(4, 0))
        self.motion_info = tk.StringVar()
        ttk.Label(b, textvariable=self.motion_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

        sec = Section(t, "Keyframes", self.base_font, open_=False)
        b = sec.body
        ttk.Label(b, text="Set Zoom and the position above (and the moment's sound level), stop the player "
                          "and press Add keyframe here. Between keyframes they change smoothly.",
                  style="Help.TLabel", wraplength=255, justify="left").pack(anchor="w")
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Add keyframe here", width=0, command=self.add_keyframe).pack(side="left")
        ttk.Button(row, text="Delete", width=0, command=self.delete_keyframe).pack(side="left", padx=4)
        ttk.Button(row, text="Clear", width=0, command=self.clear_keyframes).pack(side="left")
        self.key_list = tk.Listbox(b, height=4, exportselection=False, relief="flat", activestyle="none",
                                   highlightthickness=1, highlightbackground=_T["line"],
                                   selectbackground=_T["accent"], font=self.base_font)
        self.key_list.pack(fill="x", pady=(4, 0))
        self.key_list.bind("<<ListboxSelect>>", lambda e: self._key_picked())
        ttk.Label(b, text="Fade a pop-up, arrow, circle or the logo", style="Card.TLabel").pack(anchor="w", pady=(8, 0))
        self.fade_target = tk.StringVar()
        self.fade_box = ttk.Combobox(b, textvariable=self.fade_target, state="readonly", width=28)
        self.fade_box.pack(anchor="w")
        self.fade_box.bind("<Button-1>", lambda e: self._fill_fade_targets())
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Opacity", style="Card.TLabel").pack(side="left")
        self.fade_value = tk.DoubleVar(value=1.0)
        ttk.Scale(row, from_=0.0, to=1.0, variable=self.fade_value, orient="horizontal",
                  length=110).pack(side="left", padx=4)
        ttk.Button(row, text="Add here", width=0, command=self.add_fade_key).pack(side="left")
        ttk.Button(b, text="Remove its fades", width=0, command=self.clear_fade_keys).pack(anchor="w", pady=(4, 0))
        self.key_info = tk.StringVar()
        ttk.Label(b, textvariable=self.key_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

    def _build_effects(self, page):
        t = self._section(page, "Visual effects", open_=False)
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x")
        self.fx_kind = tk.StringVar(value=M.EFFECTS[0][1])
        ttk.Combobox(row, textvariable=self.fx_kind, values=[n for _, n in M.EFFECTS], state="readonly",
                     width=11).pack(side="left")
        ttk.Label(row, text="s", style="Card.TLabel").pack(side="right")
        self.fx_len = tk.StringVar(value="0.6")
        ttk.Combobox(row, textvariable=self.fx_len, values=("0.3", "0.6", "1", "1.5", "2", "3"),
                     width=4).pack(side="right", padx=2)
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Strength", style="Card.TLabel").pack(side="left")
        self.fx_strength = tk.DoubleVar(value=1.0)
        ttk.Scale(row, from_=0.3, to=2.0, variable=self.fx_strength, orient="horizontal",
                  length=110).pack(side="left", padx=4)
        ttk.Button(row, text="Add here", width=0, command=self.add_effect_here).pack(side="left")
        self.fx_list = tk.Listbox(t, height=4, exportselection=False, relief="flat", activestyle="none",
                                  highlightthickness=1, highlightbackground=_T["line"],
                                  selectbackground=_T["accent"], font=self.base_font)
        self.fx_list.pack(fill="x", pady=(4, 0))
        ttk.Button(t, text="Delete", width=0, command=self.delete_effect).pack(anchor="w", pady=(4, 0))

    # ================================================================ refresh
    def _refresh_motion(self, seg, index: int):
        self.ramp_var.set("No ramp" if not seg.speed_to else f"{seg.speed_to:g}x")
        self.reverse_var.set(bool(seg.reverse))
        self.flip_var.set(dict(M.FLIPS).get(seg.flip or "", M.FLIPS[0][1]))
        self.turn_var.set(dict(TURNS).get(str(int(seg.rotate or 0)), TURNS[0][1]))
        self.stab_var.set(bool(seg.stabilise))
        notes = []
        if seg.reverse and seg.source_out - seg.source_in > M.REVERSE_MAX:
            notes.append(f"Backwards works on moments up to {M.REVERSE_MAX:g} s: shorten this one.")
        if seg.stabilise:
            path = M.stab_path(self.project, seg)
            ready = bool(path) and os.path.exists(path)
            notes.append("Steadied." if ready else "Steadying is worked out when you watch My cut or export.")
        if seg.keys and seg.framing.mode == "fit_blur" and M.has_motion_keys(seg):
            notes.append("Zoom and position keyframes need Crop or Follow the people framing.")
        self.motion_info.set(" ".join(notes))
        self.key_list.delete(0, "end")
        for k in seg.keys or []:
            bits = [f"{f} {k[f]:g}" for f in M.KEY_FIELDS if f in k]
            self.key_list.insert("end", f"{k['t']:.1f} s into the moment: " + ", ".join(bits))

    def _refresh_effects(self):
        if not hasattr(self, "fx_list"):
            return
        self.fx_list.delete(0, "end")
        self._fx_rows = sorted(M.effects(self.project), key=lambda e: e["start"])
        names = dict(M.EFFECTS)
        for e in self._fx_rows:
            self.fx_list.insert("end", f"{timeline.format_time(e['start'], True)}  {names.get(e['kind'], e['kind'])}"
                                       f"  {e['end'] - e['start']:.1f} s")

    # ================================================================ motion
    def _picked(self):
        i = self.selected_index()
        if i is None:
            self.status("Pick a moment in the cut list first.")
            return None, None
        return i, self.project.segments[i]

    def _motion_changed(self):
        if self._loading:
            return
        i, seg = self._picked()
        if seg is None:
            return
        if seg.reaction or seg.freeze:
            self.status("Motion settings are for moments of your own video.")
            self._refresh_framing()
            return
        ramp = self.ramp_var.get()
        seg.speed_to = None if ramp == "No ramp" else float(ramp.rstrip("x"))
        if seg.speed_to is not None and abs(seg.speed_to - (seg.speed or 1.0)) < 1e-3:
            seg.speed_to = None
        seg.reverse = bool(self.reverse_var.get())
        seg.flip = {n: v for v, n in M.FLIPS}.get(self.flip_var.get(), "")
        seg.rotate = int({n: v for v, n in TURNS}.get(self.turn_var.get(), "0"))
        self.commit(f"Moment {i + 1} now lasts {timeline.format_time(seg.length, True)}.", keep_selection=seg.id)

    def _stab_changed(self):
        if self._loading:
            return
        i, seg = self._picked()
        if seg is None:
            return
        seg.stabilise = bool(self.stab_var.get())
        self.commit(f"Moment {i + 1}: " + ("it will be steadied." if seg.stabilise else "not steadied."),
                    keep_selection=seg.id)
        if seg.stabilise:
            self.project.folder = self.ensure_folder()
            snap = P.Project.from_dict(self.project.to_dict())
            snap.folder = self.project.folder

            def work(progress):
                return M.ensure_stabilised(snap, progress, self.cancel)

            def done(warnings):
                self.status(warnings[0] if warnings else "Steadied. My cut shows it next time it updates.")
                self.refresh_all()
                if self.watch.get() == "cut":
                    self._schedule_preview(now=True)

            self.run_job("Working out how to steady it (once per moment)…", work, done)

    # ================================================================ keyframes
    def _moment_offset(self):
        """(index, seconds into the picked moment) of the player in My cut, or (None, None)."""
        t = self._cut_time()
        i = self.selected_index()
        if t is None or i is None:
            self.status("Watch My cut, pick the moment and stop the player where the keyframe goes.")
            return None, None
        p = timeline.layout(self.project.segments)[i]
        if not (p.edit_start - 0.05 <= t <= p.edit_end + 0.05):
            self.status(f"The player is not in moment {i + 1}. Move it there first.")
            return None, None
        return i, t - p.edit_start

    def add_keyframe(self):
        i, off = self._moment_offset()
        if i is None:
            return
        seg = self.project.segments[i]
        if seg.freeze or seg.reaction:
            self.status("Keyframes are for moments of your own video.")
            return
        if seg.framing.mode == "auto" and seg.framing.auto_x is not None:
            cx, cy = seg.framing.auto_x, seg.framing.auto_y or 0.5
        else:
            cx, cy = round(self.fr_pan_x.get(), 3), round(self.fr_pan_y.get(), 3)
        from clipping.editor import render
        M.set_key(seg, off, zoom=round(self.fr_zoom.get(), 2), x=cx, y=cy,
                  volume=round(render.original_level(self.project, seg), 2))
        if seg.framing.mode == "auto":
            seg.framing.mode = "crop"         # keyframes set the position themselves
            seg.framing.pan_x, seg.framing.pan_y = cx, cy
        self.commit(f"Keyframe at {off:.1f} s into moment {i + 1}.", keep_selection=seg.id)

    def _key_picked(self):
        i = self.selected_index()
        sel = self.key_list.curselection()
        if i is None or not sel:
            return
        seg = self.project.segments[i]
        key = (seg.keys or [])[sel[0]]
        p = timeline.layout(self.project.segments)[i]
        if self.watch.get() == "cut" and self.player.path == self.preview_path:
            self.player.seek(p.edit_start + float(key["t"]) + 0.01)

    def delete_keyframe(self):
        i = self.selected_index()
        sel = self.key_list.curselection()
        if i is None or not sel:
            self.status("Pick a keyframe in the list first.")
            return
        seg = self.project.segments[i]
        M.delete_key(seg, float(seg.keys[sel[0]]["t"]))
        self.commit("Keyframe deleted.", keep_selection=seg.id)

    def clear_keyframes(self):
        i, seg = self._picked()
        if seg is None or not seg.keys:
            return
        seg.keys = []
        self.commit(f"Moment {i + 1} has no keyframes now.", keep_selection=seg.id)

    def _fade_items(self) -> list[tuple[str, dict]]:
        t = self._cut_time()
        out = []
        for o in self.project.overlays:
            if o.get("type") in ("text", "arrow", "circle") and o.get("visible", True):
                if t is None or float(o.get("start", 0)) - 0.05 <= t <= float(o.get("end", 0)) + 0.05:
                    label = (f"Pop-up: {o.get('text', '')[:20]}" if o["type"] == "text" else o["type"].capitalize())
                    out.append((f"{label} at {timeline.format_time(o['start'], True)}", o))
        if (self.project.logo or {}).get("path"):
            out.append(("Logo", self.project.logo))
        return out

    def _fill_fade_targets(self):
        self._fade_rows = self._fade_items()
        self.fade_box.configure(values=[n for n, _ in self._fade_rows])
        if self._fade_rows and self.fade_target.get() not in [n for n, _ in self._fade_rows]:
            self.fade_target.set(self._fade_rows[0][0])

    def _fade_item(self):
        self._fill_fade_targets()
        return next((o for n, o in self._fade_rows if n == self.fade_target.get()), None)

    def add_fade_key(self):
        item = self._fade_item()
        t = self._cut_time()
        if item is None or t is None:
            self.status("Watch My cut, stop where the fade point goes, and pick the thing to fade.")
            return
        start = 0.0 if item is self.project.logo else float(item.get("start", 0))
        off = round(max(0.0, t - start), 2)
        keys = [k for k in item.get("opacity_keys") or [] if abs(float(k["t"]) - off) >= 0.05]
        keys.append({"t": off, "opacity": round(self.fade_value.get(), 2)})
        item["opacity_keys"] = sorted(keys, key=lambda k: k["t"])
        self.commit(f"{self.fade_target.get()}: {round(self.fade_value.get() * 100)} % at "
                    f"{timeline.format_time(t, True)}.")

    def clear_fade_keys(self):
        item = self._fade_item()
        if item is None or not item.get("opacity_keys"):
            return
        item.pop("opacity_keys", None)
        self.commit(f"{self.fade_target.get()} is solid again.")

    # ================================================================ effects
    def add_effect_here(self):
        t = self._cut_time()
        if t is None:
            self.status("Watch My cut and stop the player where the effect goes.")
            return
        kind = {n: v for v, n in M.EFFECTS}.get(self.fx_kind.get(), "shake")
        try:
            length = float(self.fx_len.get())
        except ValueError:
            self.status("Type the length in seconds.")
            return
        M.add_effect(self.project, kind, t, length, self.fx_strength.get())
        self.commit(f"{self.fx_kind.get()} at {timeline.format_time(t, True)}.")

    def delete_effect(self):
        sel = self.fx_list.curselection()
        if not sel:
            self.status("Pick an effect in the list first.")
            return
        O.delete(self.project, self._fx_rows[sel[0]]["id"])
        self.commit("Effect deleted. Undo brings it back.")
