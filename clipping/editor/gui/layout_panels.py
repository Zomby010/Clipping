"""
clipping.editor.gui.layout_panels — Layouts on the Framing tab (upgrade phase 5).

Split screen and picture in picture for a moment, with a window where you drag
two boxes on a still (the gameplay and the face); the boxes are remembered per
creator. Also the edit's title bar (the hook, "Part N" or your own words) and the
channel border.
"""

from __future__ import annotations

import os
import tempfile
import tkinter as tk
from tkinter import ttk

from clipping.editor import layouts as L
from clipping.editor import media
from clipping.editor.gui.widgets import Section
from clipping.ui.theme import CURRENT as _T

TITLE_LABELS = (("off", "No title bar"), ("hook", "The hook"), ("part", "Part number"), ("text", "My own words"))
CORNER_LABELS = (("top-left", "Top left"), ("top-right", "Top right"),
                 ("bottom-left", "Bottom left"), ("bottom-right", "Bottom right"))
EDITOR_H = 360       # height of the still in the box window
HANDLE = 10


class LayoutPanelsMixin:
    # ------------------------------------------------------------------ build
    def _build_layout_options(self, t):
        """Shown under the framing choices when the moment uses split screen or picture in picture."""
        self.layout_box = ttk.Frame(t, style="Card.TFrame")
        b = self.layout_box
        self.layout_info = tk.StringVar()
        ttk.Label(b, textvariable=self.layout_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(4, 2))
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="Set the boxes…", width=0, command=self.open_box_editor).pack(side="left")
        ttk.Button(row, text="Find the face", width=0, command=self.find_face_for_moment).pack(side="left", padx=(6, 0))
        self.split_opts = ttk.Frame(b, style="Card.TFrame")
        ttk.Label(self.split_opts, text="Gameplay part of the height", style="Card.TLabel").pack(anchor="w", pady=(6, 0))
        self.lay_share = tk.DoubleVar(value=0.62)
        sc = ttk.Scale(self.split_opts, from_=0.4, to=0.75, variable=self.lay_share, orient="horizontal")
        sc.pack(fill="x")
        sc.bind("<ButtonRelease-1>", lambda e: self._layout_changed())
        self.lay_face_top = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.split_opts, text="Face on top", variable=self.lay_face_top, style="Card.TCheckbutton",
                        command=self._layout_changed).pack(anchor="w", pady=(4, 0))
        self.pip_opts = ttk.Frame(b, style="Card.TFrame")
        r = ttk.Frame(self.pip_opts, style="Card.TFrame")
        r.pack(fill="x", pady=(6, 0))
        ttk.Label(r, text="Corner", style="Card.TLabel").pack(side="left")
        self.lay_corner = tk.StringVar(value="Bottom right")
        box = ttk.Combobox(r, textvariable=self.lay_corner, state="readonly", width=12,
                           values=[label for _v, label in CORNER_LABELS])
        box.pack(side="left", padx=6)
        box.bind("<<ComboboxSelected>>", lambda e: self._layout_changed())
        ttk.Label(self.pip_opts, text="Face size", style="Card.TLabel").pack(anchor="w", pady=(6, 0))
        self.lay_pip = tk.DoubleVar(value=0.34)
        sc = ttk.Scale(self.pip_opts, from_=0.2, to=0.5, variable=self.lay_pip, orient="horizontal")
        sc.pack(fill="x")
        sc.bind("<ButtonRelease-1>", lambda e: self._layout_changed())

    def _build_title_bar(self, page):
        sec = Section(page, "Title bar and border", self.base_font, open_=False)
        b = sec.body
        ttk.Label(b, text="A band in the channel's colours across the whole video, and a thin border. "
                          "For every moment of this edit.", style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w")
        self.title_mode = tk.StringVar(value="No title bar")
        box = ttk.Combobox(b, textvariable=self.title_mode, state="readonly", width=16,
                           values=[label for _v, label in TITLE_LABELS])
        box.pack(anchor="w", pady=(6, 0))
        box.bind("<<ComboboxSelected>>", lambda e: self._bar_changed())
        row = ttk.Frame(b, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Part", style="Card.TLabel").pack(side="left")
        self.title_part = tk.StringVar(value="1")
        sp = ttk.Spinbox(row, from_=1, to=999, textvariable=self.title_part, width=4, command=self._bar_changed)
        sp.pack(side="left", padx=4)
        sp.bind("<Return>", lambda e: self._bar_changed())
        self.title_place = tk.StringVar(value="top")
        for value, text in (("top", "Top"), ("bottom", "Bottom")):
            ttk.Radiobutton(row, text=text, value=value, variable=self.title_place, style="Card.TRadiobutton",
                            command=self._bar_changed).pack(side="left", padx=(8, 0))
        self.title_words = tk.StringVar()
        e = self._title_entry = ttk.Entry(b, textvariable=self.title_words)
        e.pack(fill="x", pady=(4, 0))
        e.bind("<Return>", lambda ev: self._bar_changed())
        e.bind("<FocusOut>", lambda ev: self._bar_changed())
        self.title_border = tk.BooleanVar(value=False)
        ttk.Checkbutton(b, text="Channel border", variable=self.title_border, style="Card.TCheckbutton",
                        command=self._bar_changed).pack(anchor="w", pady=(6, 0))
        self.title_info = tk.StringVar()
        ttk.Label(b, textvariable=self.title_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(4, 0))

    # ------------------------------------------------------------------ refresh
    def _refresh_layout(self, seg):
        fr = seg.framing if seg is not None else None
        if fr is None or fr.mode not in ("split", "pip"):
            self.layout_box.pack_forget()
            return
        if not self.layout_box.winfo_ismapped():
            self.layout_box.pack(fill="x", after=self.layout_anchor)
        self.lay_share.set(fr.split_share)
        self.lay_face_top.set(bool(fr.face_on_top))
        self.lay_corner.set(dict(CORNER_LABELS).get(fr.pip_corner, "Bottom right"))
        self.lay_pip.set(fr.pip_size)
        self.split_opts.pack_forget()
        self.pip_opts.pack_forget()
        (self.split_opts if fr.mode == "split" else self.pip_opts).pack(fill="x")
        where = "below" if not fr.face_on_top else "on top"
        self.layout_info.set(
            ("Split screen: the gameplay box fills the top, the face box " + where + ". "
             if fr.mode == "split" else
             "Picture in picture: the gameplay fills the video, the face box sits in a corner. ")
            + ("Boxes set." if fr.face_box else "Press Set the boxes to drag them, or Find the face."))

    def _refresh_title_bar(self):
        look = L.frame_look(self.project)
        self.title_mode.set(dict(TITLE_LABELS)[look["title"]])
        self.title_part.set(str(look["part"]))
        self.title_place.set(look["place"])
        if self.root.focus_get() is not getattr(self, "_title_entry", None):
            self.title_words.set(look["text"])
        self.title_border.set(look["show_border"])
        text = L.title_text(self.project)
        if look["title"] == "hook" and not text:
            self.title_info.set("Write a hook on the Hook and text tab: it shows in the bar.")
        elif text:
            self.title_info.set(f"The bar says: {text.upper()}"
                                + (" (the hook isn't shown again on its own)." if look["title"] == "hook" else ""))
        else:
            self.title_info.set("")

    # ------------------------------------------------------------------ changes
    def _layout_changed(self):
        if self._loading:
            return
        i = self.selected_index()
        if i is None:
            return
        seg = self.project.segments[i]
        fr = seg.framing
        fr.split_share = round(self.lay_share.get(), 3)
        fr.face_on_top = bool(self.lay_face_top.get())
        fr.pip_corner = {label: v for v, label in CORNER_LABELS}.get(self.lay_corner.get(), "bottom-right")
        fr.pip_size = round(self.lay_pip.get(), 3)
        self.commit(keep_selection=seg.id)

    def _bar_changed(self):
        if self._loading:
            return
        mode = {label: v for v, label in TITLE_LABELS}.get(self.title_mode.get(), "off")
        try:
            part = max(1, int(self.title_part.get()))
        except ValueError:
            part = 1
        new = {**(self.project.frame or {}), "title": mode, "part": part, "place": self.title_place.get(),
               "text": self.title_words.get().strip(), "border": bool(self.title_border.get())}
        if new != (self.project.frame or {}):
            self.project.frame = new
            self.commit()

    def fill_layout_boxes(self, seg) -> str:
        """Boxes for a moment just switched to split or pip: the creator's saved
        ones, else the face found in the moment, else the usual webcam corner."""
        fr = seg.framing
        if fr.face_box:
            return ""
        src = self.project.source(seg.source_id)
        key = L.creator_key(src) if src else ""
        saved = (self.settings.get("layout_boxes") or {}).get(key) if key else None
        if saved:
            fr.main_box = L.clean_box(saved["main"]) if saved.get("main") else None
            fr.face_box = L.clean_box(saved.get("face"), L.DEFAULT_FACE)
            return f" Used the boxes saved for {key}."
        found = L.find_face_box(src.path, seg.source_in, seg.source_out) if src else None
        fr.face_box = found or list(L.DEFAULT_FACE)
        return " Found the face." if found else " No face found: the face box is in the lower right. Drag it with Set the boxes."

    def find_face_for_moment(self):
        i = self.selected_index()
        if i is None:
            return
        seg = self.project.segments[i]
        src = self.project.source(seg.source_id)
        found = L.find_face_box(src.path, seg.source_in, seg.source_out) if src else None
        if not found:
            self.status("No face found in this moment. Drag the face box with Set the boxes.")
            return
        seg.framing.face_box = found
        self.commit("Found the face. Check it with Set the boxes.", keep_selection=seg.id)

    # ------------------------------------------------------------------ the box window
    def open_box_editor(self):
        i = self.selected_index()
        if i is None:
            self.status("Pick a moment in the cut list first.")
            return
        seg = self.project.segments[i]
        src = self.project.source(seg.source_id)
        if not src or not os.path.exists(src.path):
            self.status("Can't find this moment's video.")
            return
        tmp = tempfile.mkdtemp(prefix="clip-boxes-")
        png = os.path.join(tmp, "still.png")
        try:
            media.still_frame(src.path, (seg.source_in + seg.source_out) / 2, png, height=EDITOR_H)
        except Exception as e:   # noqa: BLE001 - shown to the person
            self.status(f"Can't show a picture of this moment: {e}")
            return
        win = tk.Toplevel(self.root)
        win.title("Set the boxes")
        win.transient(self.root)
        win.configure(background=_T["bg"])
        img = tk.PhotoImage(master=win, file=png)
        W, H = img.width(), img.height()
        top = ttk.Frame(win, style="Card.TFrame", padding=12)
        top.pack(fill="both", expand=True)
        ttk.Label(top, text="Drag the orange box round the gameplay and the blue box round the face. "
                            "Drag a corner square to change the size.", style="Card.TLabel",
                  wraplength=max(320, W), justify="left").pack(anchor="w", pady=(0, 6))
        c = tk.Canvas(top, width=W, height=H, highlightthickness=0, background="#000000")
        c.pack()
        c.create_image(0, 0, image=img, anchor="nw")
        boxes = {"main": L.clean_box(seg.framing.main_box or L.DEFAULT_MAIN),
                 "face": L.clean_box(seg.framing.face_box or L.DEFAULT_FACE, L.DEFAULT_FACE)}
        colours = {"main": "#ff922b", "face": "#4dabf7"}
        state = {"drag": None}

        def draw():
            c.delete("box")
            for name in ("main", "face"):
                x, y, w, h = boxes[name]
                x0, y0, x1, y1 = x * W, y * H, (x + w) * W, (y + h) * H
                c.create_rectangle(x0, y0, x1, y1, outline=colours[name], width=3, tags=("box", name))
                c.create_rectangle(x1 - HANDLE, y1 - HANDLE, x1, y1, fill=colours[name], outline="",
                                   tags=("box", name + "_handle"))
                c.create_text(x0 + 6, y0 + 6, anchor="nw", fill=colours[name], tags=("box",),
                              text="Gameplay" if name == "main" else "Face",
                              font=(self.base_font[0], 10, "bold"))

        def hit(x, y):
            for name in ("face", "main"):          # the face box sits on top
                bx, by, bw, bh = boxes[name]
                x1, y1 = (bx + bw) * W, (by + bh) * H
                if x1 - HANDLE - 4 <= x <= x1 + 4 and y1 - HANDLE - 4 <= y <= y1 + 4:
                    return name, "size"
            for name in ("face", "main"):
                bx, by, bw, bh = boxes[name]
                if bx * W <= x <= (bx + bw) * W and by * H <= y <= (by + bh) * H:
                    return name, "move"
            return None

        def press(e):
            h = hit(e.x, e.y)
            state["drag"] = (h, e.x, e.y, list(boxes[h[0]])) if h else None

        def motion(e):
            if not state["drag"]:
                return
            (name, kind), x0, y0, start = state["drag"]
            dx, dy = (e.x - x0) / W, (e.y - y0) / H
            if kind == "move":
                boxes[name] = L.clean_box([start[0] + dx, start[1] + dy, start[2], start[3]])
            else:
                boxes[name] = L.clean_box([start[0], start[1], start[2] + dx, start[3] + dy])
            draw()

        c.bind("<ButtonPress-1>", press)
        c.bind("<B1-Motion>", motion)
        c.bind("<ButtonRelease-1>", lambda e: state.update(drag=None))
        draw()

        key = L.creator_key(src)
        remember = tk.BooleanVar(value=bool(key))
        foot = ttk.Frame(top, style="Card.TFrame")
        foot.pack(fill="x", pady=(8, 0))
        ttk.Checkbutton(foot, text=f"Use these boxes for every video by {key}" if key else "Remember",
                        variable=remember, style="Card.TCheckbutton").pack(side="left")

        def find():
            found = L.find_face_box(src.path, seg.source_in, seg.source_out)
            if found:
                boxes["face"] = found
                draw()
            else:
                self.status("No face found. Drag the blue box yourself.")

        def whole():
            boxes["main"] = list(L.DEFAULT_MAIN)
            draw()

        def save():
            seg.framing.main_box = None if boxes["main"] == L.DEFAULT_MAIN else boxes["main"]
            seg.framing.face_box = boxes["face"]
            if remember.get() and key:
                saved = dict(self.settings.get("layout_boxes") or {})
                saved[key] = {"main": seg.framing.main_box, "face": seg.framing.face_box}
                self.settings["layout_boxes"] = saved
                from clipping.editor.gui.app import save_settings
                save_settings(self.settings)
            win.destroy()
            self.commit("Boxes set." + (f" Saved for {key}." if remember.get() and key else ""), keep_selection=seg.id)

        ttk.Button(foot, text="Save", style="Accent.TButton", command=save).pack(side="right")
        ttk.Button(foot, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 6))
        ttk.Button(foot, text="Whole picture", width=0, command=whole).pack(side="right", padx=(0, 6))
        ttk.Button(foot, text="Find the face", width=0, command=find).pack(side="right", padx=(0, 6))
        win._img = img          # keep the picture alive
        self._box_editor = {"win": win, "boxes": boxes, "save": save, "remember": remember, "size": (W, H),
                            "press": press, "motion": motion}
        return win
