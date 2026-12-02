"""
clipping.editor.gui.extras_panels — Phase E panels:

  Export tab        Shape (9:16, 1:1, 4:5, 16:9) and Export in several shapes…
  Reactions tab     Green screen and background removal for a reaction laid
                    over the video
  Hook and text     Stickers: pick one, Add here, Add your own…; drag them
                    with Place on video
  Captions tab      Translate (Claude), and show the original, the
                    translation or both
  Check tab         Template gallery…: save this edit's look by name, apply one

Slow work runs as a background job with progress and Stop. Every change is one
Undo step. Mixed into EditorApp (gui/app.py).
"""

from __future__ import annotations

import os
import tempfile
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

from clipping.ui.theme import CURRENT as _T  # the colours in use (light or dark)
from clipping.editor import cutout as CU
from clipping.editor import overlays as O
from clipping.editor import project as P
from clipping.editor import reactions as R
from clipping.editor import render, templates, timeline
from clipping.editor import translate as TR

STICKERS_DIR = os.path.join(O.ASSETS_DIR, "stickers")
SHAPE_NAMES = (("9:16", "9:16 tall (Shorts, Reels, TikTok)"), ("1:1", "1:1 square"), ("4:5", "4:5 (feed posts)"),
               ("16:9", "16:9 wide (YouTube)"))


def sticker_library(folder: str = STICKERS_DIR) -> dict[str, list[str]]:
    exts = (".png", ".gif", ".webp", ".jpg", ".jpeg")
    out = {}
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            sub = os.path.join(folder, name)
            if os.path.isdir(sub):
                files = sorted(os.path.join(sub, f) for f in os.listdir(sub) if f.lower().endswith(exts))
                if files:
                    out[name] = files
    return out


class ExtrasPanelsMixin:
    # ================================================================ shape (Export tab)
    def _build_shape(self, page):
        t = self._section(page, "Shape", open_=False)
        self.shape_var = tk.StringVar(value=SHAPE_NAMES[0][1])
        box = ttk.Combobox(t, textvariable=self.shape_var, values=[n for _, n in SHAPE_NAMES], state="readonly",
                           width=30)
        box.pack(anchor="w")
        box.bind("<<ComboboxSelected>>", lambda e: self._shape_changed())
        ttk.Label(t, text="My cut, framing, captions and the export follow the shape. The button areas shown "
                          "are the ones for tall videos.", style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 4))
        ttk.Button(t, text="Export in several shapes…", width=0, command=self.export_shapes).pack(anchor="w")

    def _shape_changed(self):
        if self._loading:
            return
        shape = {n: v for v, n in SHAPE_NAMES}.get(self.shape_var.get(), "9:16")
        self.project.shape = shape
        self.commit(f"Shape: {self.shape_var.get()}. My cut is remade in that shape.")

    def export_shapes(self):
        if not self.project.segments:
            self.status("Add some moments first.")
            return
        win = tk.Toplevel(self.root)
        win.title("Export in several shapes")
        win.transient(self.root)
        frame = ttk.Frame(win, padding=12)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Make one video for each ticked shape:").pack(anchor="w")
        picks = {}
        for value, name in SHAPE_NAMES:
            var = tk.BooleanVar(value=value == render.shape_of(self.project))
            ttk.Checkbutton(frame, text=name, variable=var).pack(anchor="w")
            picks[value] = var

        def go():
            shapes = [v for v, var in picks.items() if var.get()]
            win.destroy()
            if shapes:
                self._export_in_shapes(shapes)

        ttk.Button(frame, text="Export", style="Accent.TButton", command=go).pack(anchor="e", pady=(8, 0))

    def _export_in_shapes(self, shapes: list[str]):
        snap = P.Project.from_dict(self.project.to_dict())
        snap.folder = self.ensure_folder()
        ready = self.ready_root

        def work(progress):
            records = []
            for n, shape in enumerate(shapes):
                one = P.Project.from_dict(snap.to_dict())
                one.folder = snap.folder
                one.shape = shape
                if len(shapes) > 1:
                    up = dict(one.upload or {})
                    up["title"] = f"{(up.get('title') or one.title)} ({shape.replace(':', 'x')})"
                    one.upload = up
                records.append(render.export(one, ready, lambda f, n=n: progress((n + f) / len(shapes)),
                                             self.cancel))
            return records

        def done(records):
            self.project.exports += records
            self.save()
            self._refresh_export()
            self.status(f"Exported {len(records)} video(s) to {ready}.")

        self.run_job("Exporting in several shapes…", work, done)

    def _refresh_extras(self):
        if hasattr(self, "shape_var"):
            self.shape_var.set(dict(SHAPE_NAMES).get(render.shape_of(self.project), SHAPE_NAMES[0][1]))
        if hasattr(self, "tr_show"):
            self.tr_show.set(dict(TR.SHOW).get(TR.show_mode(self.project)))
            if not any(TR.current(c) for c in self.project.captions):   # upgrade phase 8: the channel's choice
                from clipping import languages as L
                wanted = L.channel_languages(self.project.channel)["captions"]
                if wanted:
                    self.tr_lang.set(wanted)
            have = sum(1 for c in self.project.captions if TR.current(c))
            old = TR.stale(self.project)
            note = f"{have} caption(s) translated" + (f" ({TR.language(self.project)})." if have else ".")
            if old:
                note += f" {old} changed since: press Translate again."
            self.tr_info.set(note)
        if hasattr(self, "key_target"):
            self._fill_key_targets()
        if hasattr(self, "stk_list"):
            self._refresh_stickers()

    # ================================================================ green screen (Reactions tab)
    def _build_keying(self, page):
        t = self._section(page, "Green screen and background", open_=False)
        ttk.Label(t, text="For a reaction laid over your video (full screen or in a corner). Watch My cut and "
                          "stop where it shows.", style="Help.TLabel", wraplength=255, justify="left").pack(anchor="w")
        self.key_target = tk.StringVar()
        self.key_box = ttk.Combobox(t, textvariable=self.key_target, state="readonly", width=30)
        self.key_box.pack(anchor="w", pady=(4, 0))
        self.key_box.bind("<<ComboboxSelected>>", lambda e: self._key_target_picked())
        self.key_mode = tk.StringVar(value="off")
        for value, text in (("off", "As it is"), ("green", "Green screen: take out one colour"),
                            ("cutout", "Remove the background (finds the person)")):
            ttk.Radiobutton(t, text=text, value=value, variable=self.key_mode, style="Card.TRadiobutton",
                            command=self._key_changed).pack(anchor="w")
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        self.key_colour = "00ff00"
        self.key_colour_btn = tk.Button(row, text="  ", width=3, background="#00ff00", relief="flat",
                                        command=self._pick_key_colour)
        self.key_colour_btn.pack(side="left")
        ttk.Label(row, text="Strength", style="Card.TLabel").pack(side="left", padx=(8, 0))
        self.key_sim = tk.DoubleVar(value=0.3)
        s = ttk.Scale(row, from_=0.05, to=0.8, variable=self.key_sim, orient="horizontal", length=110)
        s.pack(side="left", padx=4)
        s.bind("<ButtonRelease-1>", lambda e: self._key_changed())
        self.key_info = tk.StringVar()
        ttk.Label(t, textvariable=self.key_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

    def _key_items(self) -> list[tuple[str, dict]]:
        out = []
        for o in O.anchored(self.project, "reaction"):
            name = os.path.splitext(os.path.basename(o.get("path", "")))[0][:22]
            style = "full screen" if o.get("style") == "cutaway" else "corner"
            out.append((f"{timeline.format_time(o['start'], True)} {name} ({style})", o))
        return out

    def _fill_key_targets(self):
        self._key_rows = self._key_items()
        names = [n for n, _ in self._key_rows]
        self.key_box.configure(values=names)
        if names and self.key_target.get() not in names:
            t = self._cut_time()
            near = min(self._key_rows, key=lambda r: abs(r[1]["start"] - t)) if t is not None else self._key_rows[0]
            self.key_target.set(near[0])
        if not names:
            self.key_target.set("")
            self.key_info.set("No reaction is laid over the video yet.")
        self._key_target_picked(quiet=True)

    def _key_item(self):
        return next((o for n, o in getattr(self, "_key_rows", []) if n == self.key_target.get()), None)

    def _key_target_picked(self, quiet: bool = False):
        o = self._key_item()
        if o is None:
            return
        self.key_mode.set("green" if o.get("key") else "cutout" if o.get("cutout") else "off")
        key = o.get("key") or {}
        self.key_colour = str(key.get("colour", self.key_colour)).lstrip("#")
        self.key_colour_btn.configure(background="#" + self.key_colour)
        self.key_sim.set(float(key.get("similarity", 0.3)))
        if o.get("cutout"):
            ready = CU.ready_mask(self.project, o)
            self.key_info.set("Background removed." if ready else "Worked out when My cut is remade.")
        elif not quiet:
            self.key_info.set("")

    def _pick_key_colour(self):
        got = colorchooser.askcolor(color="#" + self.key_colour, title="Colour to take out")
        if got and got[1]:
            self.key_colour = got[1].lstrip("#")
            self.key_colour_btn.configure(background=got[1])
            self._key_changed()

    def _key_changed(self):
        if self._loading:
            return
        o = self._key_item()
        if o is None:
            self.status("Pick a reaction that is laid over your video first.")
            return
        mode = self.key_mode.get()
        o.pop("key", None)
        o.pop("cutout", None)
        if mode == "green":
            o["key"] = {"colour": self.key_colour, "similarity": round(self.key_sim.get(), 3)}
        elif mode == "cutout":
            if not CU.model_ready():
                if not messagebox.askyesno(self.APP_NAME, "Removing the background needs a free 250 KB model "
                                           "from Google (MediaPipe). Download it now? It is kept in assets/models/."):
                    self.key_mode.set("off")
                    return
                self.run_job("Downloading the background model (250 KB)…",
                             lambda progress: CU.download_model(), lambda _p: self._key_changed())
                return
            o["cutout"] = True
        self.commit({"off": "The reaction shows as it is.", "green": "Green screen on.",
                     "cutout": "Removing the background (once per reaction)…"}[mode])
        if mode == "cutout":
            self.project.folder = self.ensure_folder()
            snap = P.Project.from_dict(self.project.to_dict())
            snap.folder = self.project.folder

            def work(progress):
                return CU.ensure_masks(snap, progress, self.cancel)

            def done(warnings):
                self.status(warnings[0] if warnings else "Background removed. My cut shows it.")
                self.preview_stale = True
                self.refresh_all()
                if self.watch.get() == "cut":
                    self._schedule_preview(now=True)

            self.run_job("Finding the person in the reaction…", work, done)

    # ================================================================ stickers (Hook and text tab)
    def _build_stickers(self, page):
        t = self._section(page, "Stickers", open_=False)
        self.stk_lib = sticker_library()
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x")
        self.stk_group = tk.StringVar(value=next(iter(self.stk_lib), ""))
        self.stk_group_box = ttk.Combobox(row, textvariable=self.stk_group, values=list(self.stk_lib),
                                          state="readonly", width=12)
        self.stk_group_box.pack(side="left")
        self.stk_group_box.bind("<<ComboboxSelected>>", lambda e: self._draw_sticker_grid())
        ttk.Button(row, text="Add your own…", width=0, command=self.add_own_sticker).pack(side="left", padx=4)
        self.stk_grid = ttk.Frame(t, style="Card.TFrame")
        self.stk_grid.pack(fill="x", pady=(4, 0))
        self._stk_pics = {}
        self.stk_path = None
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="Seconds", style="Card.TLabel").pack(side="left")
        self.stk_secs = tk.StringVar(value="2")
        ttk.Combobox(row, textvariable=self.stk_secs, values=("1", "1.5", "2", "3", "5"), width=4).pack(side="left",
                                                                                                        padx=4)
        ttk.Button(row, text="Add here", width=0, command=self.add_sticker_here).pack(side="left", padx=4)
        self.stk_list = tk.Listbox(t, height=3, exportselection=False, relief="flat", activestyle="none",
                                   highlightthickness=1, highlightbackground=_T["line"],
                                   selectbackground=_T["accent"], font=self.base_font)
        self.stk_list.pack(fill="x", pady=(4, 0))
        ttk.Button(t, text="Delete", width=0, command=self.delete_sticker).pack(anchor="w", pady=(4, 0))
        ttk.Label(t, text="Move and resize them with Place on video (under the player).", style="Help.TLabel",
                  wraplength=255, justify="left").pack(anchor="w")
        self._draw_sticker_grid()

    def _sticker_pic(self, path: str):
        if path not in self._stk_pics:
            png = R.thumbnail(path, 56)
            self._stk_pics[path] = tk.PhotoImage(master=self.root, file=png) if png else None
        return self._stk_pics[path]

    def _draw_sticker_grid(self):
        for child in self.stk_grid.winfo_children():
            child.destroy()
        files = self.stk_lib.get(self.stk_group.get(), [])
        for n, path in enumerate(files[:20]):
            pic = self._sticker_pic(path)
            cell = tk.Button(self.stk_grid, image=pic, relief="flat", borderwidth=0, background=_T["card"],
                             highlightthickness=2, highlightbackground=_T["accent"] if path == self.stk_path else _T["card"],
                             command=lambda p=path: self._pick_sticker(p))
            if pic is None:
                cell.configure(text=os.path.basename(path)[:8], width=7)
            cell.grid(row=n // 4, column=n % 4, padx=1, pady=1)
        if not files:
            ttk.Label(self.stk_grid, text="No stickers yet: run python scripts/make_stickers.py or Add your own…",
                      style="Help.TLabel", wraplength=240).grid(row=0, column=0)

    def _pick_sticker(self, path: str):
        self.stk_path = path
        self._draw_sticker_grid()
        self.status(f"Sticker picked: {os.path.basename(path)}. Stop My cut where it goes and press Add here.")

    def add_own_sticker(self):
        paths = filedialog.askopenfilenames(title="Add stickers", filetypes=[
            ("Pictures and GIFs", "*.png *.gif *.webp *.jpg *.jpeg"), ("All files", "*")])
        if not paths:
            return
        added = [O.add_to_library(p, os.path.join(STICKERS_DIR, "mine")) for p in paths]
        self.stk_lib = sticker_library()
        self.stk_group_box.configure(values=list(self.stk_lib))
        self.stk_group.set("mine")
        self._pick_sticker(added[-1])

    def add_sticker_here(self):
        if not self.stk_path:
            self.status("Click a sticker first.")
            return
        t = self._cut_time()
        if t is None:
            self.status("Watch My cut and stop the player where the sticker goes.")
            return
        try:
            secs = float(self.stk_secs.get())
        except ValueError:
            self.status("Type the seconds as a number.")
            return
        O.add_sticker(self.project, self.stk_path, t, length=secs)
        self.commit(f"Sticker at {timeline.format_time(t, True)}. Use Place on video to move or resize it.")

    def _refresh_stickers(self):
        self.stk_list.delete(0, "end")
        self._stk_rows = sorted(O.anchored(self.project, "sticker"), key=lambda o: o["start"])
        for o in self._stk_rows:
            self.stk_list.insert("end", f"{timeline.format_time(o['start'], True)}  {os.path.basename(o['path'])}")

    def delete_sticker(self):
        sel = self.stk_list.curselection()
        if not sel:
            self.status("Pick a sticker in the list first.")
            return
        O.delete(self.project, self._stk_rows[sel[0]]["id"])
        self.commit("Sticker deleted. Undo brings it back.")

    # ================================================================ translation (Captions tab)
    def _build_translate(self, page):
        t = self._section(page, "Translate", open_=False)
        ttk.Label(t, text="Claude translates the captions (your caption words are sent to it). The original "
                          "words are kept.", style="Help.TLabel", wraplength=255, justify="left").pack(anchor="w")
        row = ttk.Frame(t, style="Card.TFrame")
        row.pack(fill="x", pady=(4, 0))
        self.tr_lang = tk.StringVar(value="Swahili")
        ttk.Combobox(row, textvariable=self.tr_lang, values=TR.LANGUAGES, width=12).pack(side="left")
        ttk.Button(row, text="Translate", width=0, command=self.translate_captions).pack(side="left", padx=4)
        ttk.Label(t, text="Show", style="Card.TLabel").pack(anchor="w", pady=(4, 0))
        self.tr_show = tk.StringVar(value=TR.SHOW[0][1])
        box = ttk.Combobox(t, textvariable=self.tr_show, values=[n for _, n in TR.SHOW], state="readonly", width=24)
        box.pack(anchor="w")
        box.bind("<<ComboboxSelected>>", lambda e: self._tr_show_changed())
        self.tr_info = tk.StringVar()
        ttk.Label(t, textvariable=self.tr_info, style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w", pady=(2, 0))

    def translate_captions(self, asker=None):
        lang = " ".join(self.tr_lang.get().split()) or "Swahili"
        snap = P.Project.from_dict(self.project.to_dict())

        def work(progress):
            n = TR.translate_captions(snap, lang, asker=asker, on_progress=progress, cancel=self.cancel)
            return n, {c["id"]: c.get("translation") for c in snap.captions if c.get("translation")}

        def done(result):
            n, found = result
            for cap in self.project.captions:
                if cap["id"] in found:
                    cap["translation"] = found[cap["id"]]
            style = dict(self.project.caption_style or {})
            if style.get("show", "original") == "original":
                style["show"] = "both"
            self.project.caption_style = style
            self.commit(f"Translated {n} caption(s) into {lang}. Showing both; change Show to pick one.")

        if asker is not None:          # tests hand in their own Claude
            done(work(lambda f: None))
            return
        self.run_job(f"Claude is translating the captions into {lang}…", work, done)

    def _tr_show_changed(self):
        if self._loading:
            return
        style = dict(self.project.caption_style or {})
        style["show"] = {n: v for v, n in TR.SHOW}.get(self.tr_show.get(), "original")
        self.project.caption_style = style
        self.commit(f"Captions show: {self.tr_show.get()}.")

    # ================================================================ template gallery (Check tab)
    def _build_gallery_button(self, page):
        t = self._section(page, "Template gallery", open_=False)
        ttk.Label(t, text="Save this edit's look (captions, hook, colour, transitions, music, logo, shape, "
                          "voice effect) by name, and use it on any edit.", style="Help.TLabel", wraplength=255,
                  justify="left").pack(anchor="w")
        ttk.Button(t, text="Template gallery…", width=0, command=self.open_gallery).pack(anchor="w", pady=(4, 0))

    def save_named_template(self, name: str | None = None):
        name = name or simpledialog.askstring(self.APP_NAME, "Name for this template:", parent=self.root)
        if not name:
            return None
        pic = None
        if self.project.segments:
            pic = os.path.join(tempfile.mkdtemp(prefix="clipedit_tpl_"), "pic.png")
            try:
                render.clean_frame(self.project, min(1.0, self.project.total_length / 2), pic)
            except Exception:
                pic = None
        path = templates.save_named(self.project, self.edits_root, name, pic)
        self.status(f"Template '{name}' saved.")
        return path

    def apply_named_template(self, data: dict):
        templates.apply_full(self.project, data)
        self.commit(f"Template '{data.get('name', '')}' applied. Undo takes it off.")

    def open_gallery(self):
        win = tk.Toplevel(self.root)
        win.title("Template gallery")
        win.transient(self.root)
        win.geometry("560x420")
        frame = ttk.Frame(win, padding=10)
        frame.pack(fill="both", expand=True)
        top = ttk.Frame(frame)
        top.pack(fill="x")
        grid = ttk.Frame(frame)
        grid.pack(fill="both", expand=True, pady=(8, 0))
        pics = []

        def draw():
            for child in grid.winfo_children():
                child.destroy()
            pics.clear()
            items = templates.gallery(self.edits_root)
            if not items:
                ttk.Label(grid, text="No templates yet. Press Save this edit as a template.").grid(row=0, column=0)
            for n, item in enumerate(items):
                cell = ttk.Frame(grid, padding=4)
                cell.grid(row=n // 4, column=n % 4, sticky="n")
                if item["picture"]:
                    pic = tk.PhotoImage(master=win, file=_png_of(item["picture"]))
                    pics.append(pic)
                    ttk.Label(cell, image=pic).pack()
                d = item["data"]
                ttk.Label(cell, text=item["name"], font=(self.base_font[0], self.base_font[1], "bold")).pack()
                ttk.Label(cell, text=f"{d.get('shape', '9:16')} · {d.get('channel', '')}").pack()
                ttk.Button(cell, text="Apply", width=0,
                           command=lambda d=d: (self.apply_named_template(d), win.destroy())).pack(fill="x")
                ttk.Button(cell, text="Delete", width=0,
                           command=lambda p=item["path"]: (templates.delete_named(p), draw())).pack(fill="x")

        ttk.Button(top, text="Save this edit as a template…", width=0,
                   command=lambda: (self.save_named_template(), draw())).pack(side="left")
        draw()


def _png_of(jpg: str) -> str:
    """Tk shows PNG and GIF only: a PNG copy of a template picture."""
    png = jpg[:-4] + ".png"
    if not os.path.exists(png) or os.path.getmtime(png) < os.path.getmtime(jpg):
        from PIL import Image
        with Image.open(jpg) as im:
            im.save(png)
    return png
