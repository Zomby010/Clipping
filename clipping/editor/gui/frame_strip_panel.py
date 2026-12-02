"""
clipping.editor.gui.frame_strip_panel — The frame strip under the player (upgrade phase 4).

Small pictures of the video on screen (the original or your cut), every 5 s down
to every single frame. Click one to go there; Left and Right step one frame,
Shift+Left and Shift+Right one second. Mark start / Mark end land on whole frames.

Also here: **Cover from here** and **Best covers** (the three best-looking frames
of your cut: sharp, a face, something happening), and **Save stills…** (PNG or JPG,
one frame, every N seconds of a moment, or the best covers).

The pictures are made by ffmpeg in a worker thread that only writes files; the
window reads them on its own thread (Tk must never be touched from a worker).
"""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from clipping.editor import frames_strip as FS
from clipping.editor import media, timeline
from clipping.editor import project as P
from clipping.ui.theme import CURRENT as _T

STRIP_H = FS.THUMB_HEIGHT + 12
GAP = 4


class FrameStripMixin:
    # ------------------------------------------------------------------ build
    def _build_frame_strip(self, parent):
        self._strip_jobs: queue.Queue = queue.Queue()
        self._strip_cancel = threading.Event()
        self._strip_thread: threading.Thread | None = None
        self._strip_key = None            # what is drawn now: (path, step, centre frame, count)
        self._strip_times: list[float] = []
        self._strip_images: dict[float, tk.PhotoImage] = {}
        self._strip_thumbs: FS.Thumbs | None = None
        self._fps_cache: dict[str, float] = {}
        self._aspect_cache: dict[str, float] = {}
        self.cover_picks: list[FS.Pick] = []
        self._picks_for: str | None = None

        bar = ttk.Frame(parent, style="Card.TFrame")
        bar.pack(fill="x", pady=(6, 0))
        self._strip_bar = str(bar)
        saved = self.settings.get("frame_strip")
        if saved is None:     # first time: on a laptop screen (768 high) the player keeps the room
            saved = self.root.winfo_screenheight() > 820
        self.strip_on = tk.BooleanVar(value=bool(saved))
        ttk.Checkbutton(bar, text="Frames", variable=self.strip_on, style="Card.TCheckbutton",
                        command=self._strip_toggled).pack(side="left")
        self.strip_step = tk.StringVar(value=FS.DEFAULT_STEP)
        step_box = ttk.Combobox(bar, textvariable=self.strip_step, state="readonly", width=11,
                                values=[label for label, _ in FS.STEPS])
        step_box.pack(side="left", padx=(6, 6))
        step_box.bind("<<ComboboxSelected>>", lambda e: self._strip_changed())
        self.frame_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.frame_var, style="Help.TLabel").pack(side="left")
        ttk.Button(bar, text="Stills…", width=0, style="Small.TButton",
                   command=self.open_stills_dialog).pack(side="right")
        cover = ttk.Menubutton(bar, text="Cover", width=6, style="Small.TMenubutton")
        menu = tk.Menu(cover, tearoff=False)
        menu.add_command(label="Use this frame as the cover", command=self.cover_from_here)
        menu.add_command(label="Find the 3 best cover frames", command=self.find_best_covers)
        cover.configure(menu=menu)
        cover.pack(side="right", padx=(0, 4))
        self.cover_menu = menu

        self.strip = tk.Canvas(parent, height=STRIP_H, background=_T["field"], highlightthickness=1,
                               highlightbackground=_T["line"], cursor="hand2")
        if self.strip_on.get():
            self.strip.pack(fill="x", pady=(4, 0))
        self.strip.bind("<Configure>", lambda e: self._strip_changed())
        self.strip.bind("<Button-1>", self._strip_click)
        for seq, d in (("<Button-4>", -1), ("<Button-5>", 1)):
            self.strip.bind(seq, lambda e, d=d: self._strip_scroll(d))
        self.strip.bind("<MouseWheel>", lambda e: self._strip_scroll(-1 if e.delta > 0 else 1))

        self.picks_row = ttk.Frame(parent, style="Card.TFrame")    # shown after Best covers
        self.root.after(150, self._drain_strip)
        threading.Thread(target=self._prune_frame_cache, daemon=True).start()

    def _strip_toggled(self):
        """Show or hide the pictures (on a small screen the player gets their room)."""
        on = self.strip_on.get()
        if on:
            self.strip.pack(fill="x", pady=(4, 0), after=self.strip.master.nametowidget(self._strip_bar))
            self._strip_changed()
        else:
            self.strip.pack_forget()
        self.settings["frame_strip"] = on
        from clipping.editor.gui.app import save_settings
        save_settings(self.settings)

    @staticmethod
    def _prune_frame_cache(keep: int = 40):
        """Keep the pictures of the last ``keep`` videos only."""
        root = FS.cache_root()
        try:
            folders = [os.path.join(root, n) for n in os.listdir(root)]
            folders = sorted((f for f in folders if os.path.isdir(f)), key=os.path.getmtime, reverse=True)
        except OSError:
            return
        import shutil
        for f in folders[keep:]:
            shutil.rmtree(f, ignore_errors=True)

    # ------------------------------------------------------------------ what is on screen
    def _shown_video(self) -> tuple[str | None, float, float]:
        """(path, fps, length) of the video in the player."""
        path = self.player.path
        if not path:
            return None, 30.0, 0.0
        if self.watch.get() == "source":
            src = self.project.source(self.current_source_id) if self.current_source_id else None
            if src and src.path == path:
                return path, src.fps or 30.0, src.duration
        key = FS.video_key(path)          # the preview of your cut is remade under the same name
        fps = self._fps_cache.get(key)
        length = self.player.duration or 0.0
        if fps is None:
            try:
                info = media.probe(path)
                fps, length = info.fps or 30.0, length or info.duration
            except Exception:
                fps = 30.0
            self._fps_cache[key] = fps
        return path, fps, length or self.project.total_length

    def _thumb_w(self) -> int:
        """Pictures keep the video's shape (a tall cut gives narrow pictures, so more fit)."""
        path = self.player.path
        key = FS.video_key(path) if path else None
        aspect = self._aspect_cache.get(key) if key else None
        if aspect is None and path:
            try:
                info = media.probe(path)
                aspect = info.width / info.height if info.height else 16 / 9
            except Exception:
                aspect = 16 / 9
            self._aspect_cache[key] = aspect
        return max(20, int(round(FS.THUMB_HEIGHT * (aspect or 16 / 9))))

    def _strip_count(self) -> int:
        w = max(100, self.strip.winfo_width())
        return max(3, (w - GAP) // (self._thumb_w() + GAP))

    # ------------------------------------------------------------------ frame stepping
    def step_frame(self, frames: int):
        path, fps, length = self._shown_video()
        if not path:
            return
        self.player.pause()
        self.player.seek(FS.step_frames(self.player.time(), frames, fps, length))
        self._strip_changed()

    def _snap(self, t: float) -> float:
        _path, fps, _length = self._shown_video()
        return FS.snap(t, fps)

    # ------------------------------------------------------------------ drawing
    def _strip_changed(self):
        self._strip_key = None
        self._strip_update()

    def _strip_update(self):
        """Called by the window's clock: redraw when the frame, step or video changed."""
        if not hasattr(self, "strip"):
            return
        if not self.strip_on.get():
            path, fps, _length = self._shown_video()
            if path:
                t = self.player.time()
                self.frame_var.set(f"frame {FS.frame_index(t, fps)} · {timeline.format_time(t, True)}")
            return
        path, fps, length = self._shown_video()
        c = self.strip
        if not path:
            if self._strip_key is not None or not self._strip_times:
                c.delete("all")
                c.create_text(10, STRIP_H / 2, anchor="w", fill=_T["muted"],
                              text="Frames of your video show here.")
                self.frame_var.set("")
                self._strip_key = ("none",)
            return
        t = self.player.time()
        self.frame_var.set(f"frame {FS.frame_index(t, fps)} · {timeline.format_time(t, True)}")
        if self.player.playing:            # follow along once a second, not every frame
            t = int(t)
        step = FS.step_seconds(self.strip_step.get(), fps)
        count = self._strip_count()
        key = (path, round(step, 4), FS.frame_index(t, fps), count, self.mark_in, self.mark_out,
               tuple(p.time for p in self.cover_picks))
        if key == self._strip_key:
            return
        self._strip_key = key
        if self._strip_thumbs is None or self._strip_thumbs.path != path or self._strip_thumbs.fps != fps:
            self._strip_thumbs = FS.Thumbs(path, fps)
            self._strip_images.clear()
        self._strip_times = FS.window(t, step, count, length, fps)
        self._draw_strip(fps)
        missing = self._strip_thumbs.missing(self._strip_times)
        if missing:
            self._strip_fetch(self._strip_thumbs, missing)

    def _thumb_box(self, i: int) -> tuple[int, int, int, int]:
        thumb_w = self._thumb_w()
        x0 = GAP + i * (thumb_w + GAP)
        return x0, 6, x0 + thumb_w, 6 + FS.THUMB_HEIGHT

    def _draw_strip(self, fps: float):
        c = self.strip
        c.delete("all")
        here = FS.frame_index(self.player.time(), fps)
        thumbs = self._strip_thumbs
        in_k = FS.frame_index(self.mark_in, fps) if self.mark_in is not None else None
        out_k = FS.frame_index(self.mark_out, fps) if self.mark_out is not None else None
        pick_k = ({FS.frame_index(p.time, fps): n + 1 for n, p in enumerate(self.cover_picks)}
                  if self._picks_for == self.player.path else {})
        for i, t in enumerate(self._strip_times):
            x0, y0, x1, y1 = self._thumb_box(i)
            k = FS.frame_index(t, fps)
            img = self._strip_images.get(t)
            if img is None and thumbs is not None and thumbs.have(t):
                try:
                    img = tk.PhotoImage(master=self.root, file=thumbs.file_for(t))
                    self._strip_images[t] = img
                except tk.TclError:
                    img = None
            if img is not None:
                c.create_image((x0 + x1) / 2, (y0 + y1) / 2, image=img)
            else:
                c.create_rectangle(x0, y0, x1, y1, fill=_T["trough"], outline="")
                c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="…", fill=_T["muted"])
            if k == here:
                c.create_rectangle(x0 - 2, y0 - 2, x1 + 2, y1 + 2, outline=_T["accent"], width=3)
            for mark, word in ((in_k, "IN"), (out_k, "OUT")):
                if mark == k:
                    c.create_rectangle(x0, y1 - 14, x0 + 30, y1, fill=_T["ok"], outline="")
                    c.create_text(x0 + 15, y1 - 7, text=word, fill="white", font=(self.base_font[0], 7, "bold"))
            if k in pick_k:
                c.create_oval(x1 - 18, y0 + 2, x1 - 2, y0 + 18, fill="#fcc419", outline="")
                c.create_text(x1 - 10, y0 + 10, text=str(pick_k[k]), fill="#1d2330",
                              font=(self.base_font[0], 8, "bold"))
        self._strip_drawn_at = len(self._strip_times)

    # ------------------------------------------------------------------ pictures in the background
    def _strip_fetch(self, thumbs: FS.Thumbs, times: list[float]):
        if self._strip_thread is not None and self._strip_thread.is_alive():
            self._strip_cancel.set()
        cancel = threading.Event()
        self._strip_cancel = cancel
        jobs = self._strip_jobs

        def work():
            try:
                thumbs.grab(times, cancel)
            except Exception:
                pass
            jobs.put(("thumbs", thumbs.path))

        self._strip_thread = threading.Thread(target=work, daemon=True)
        self._strip_thread.start()

    def _drain_strip(self):
        try:
            while True:
                kind, data = self._strip_jobs.get_nowait()
                if kind == "thumbs" and self._strip_thumbs is not None and data == self._strip_thumbs.path:
                    _path, fps, _length = self._shown_video()
                    self._draw_strip(fps)
                elif kind == "picks":
                    self._picks_found(*data)
                elif kind == "stills":
                    self._stills_saved(*data)
        except queue.Empty:
            pass
        try:
            self.root.after(150, self._drain_strip)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ mouse
    def _strip_click(self, event):
        for i, t in enumerate(self._strip_times):
            x0, _y0, x1, _y1 = self._thumb_box(i)
            if x0 - GAP / 2 <= event.x <= x1 + GAP / 2:
                self.player.pause()
                self.player.seek(t)
                self._strip_changed()
                return

    def _strip_scroll(self, direction: int):
        path, fps, length = self._shown_video()
        if not path:
            return
        step = FS.step_seconds(self.strip_step.get(), fps)
        self.player.pause()
        self.player.seek(FS.step_frames(self.player.time(), direction * max(1, int(round(step * fps))), fps, length))
        self._strip_changed()

    # ------------------------------------------------------------------ cover
    def cover_from_here(self):
        if self.watch.get() != "cut" or self.player.path != self.preview_path:
            self.status("Watch 'My cut', go to the frame you want, then choose Cover > Use this frame as the cover.")
            return
        self.player.pause()
        t = self._snap(self.player.time())
        self.project.cover = {**(self.project.cover or {}), "time": round(t, 4)}
        self.project.cover.pop("image", None)
        self.commit(f"Cover picture: the frame at {timeline.format_time(t, True)}.")
        self._strip_changed()

    def find_best_covers(self, _tries: int = 0):
        path = self.preview_path
        if not self.project.segments:
            self.status("Add some moments to the cut list first.")
            return
        if not path or not os.path.exists(path) or self.preview_stale:
            if self.watch.get() != "cut":
                self.watch.set("cut")
                self._watch_changed()
            elif not getattr(self, "_preview_after", None) and not self.busy:
                self._schedule_preview(now=True)
            if _tries < 240:       # wait for the preview of your cut (up to 2 minutes), then look
                self.status("Making the preview of your cut first, then looking for the best covers…")
                self.root.after(500, lambda: self.find_best_covers(_tries + 1))
            else:
                self.status("Your cut's preview isn't ready. Try Cover > Find the 3 best cover frames again.")
            return
        self.status("Looking for the best cover frames…")
        jobs = self._strip_jobs

        def work():
            try:
                picks = FS.best_frames(path, 0.0, None, 3)
                jobs.put(("picks", (path, picks, "")))
            except Exception as e:   # noqa: BLE001 - shown to the person
                jobs.put(("picks", (path, [], str(e))))

        threading.Thread(target=work, daemon=True).start()

    def _picks_found(self, path: str, picks: list, error: str):
        if error:
            self.status(f"Could not look for cover frames: {error}")
            return
        self.cover_picks, self._picks_for = picks, path
        for child in self.picks_row.winfo_children():
            child.destroy()
        if not picks:
            self.picks_row.pack_forget()
            self.status("No clear frames found for a cover.")
            return
        ttk.Label(self.picks_row, text="Best covers:", style="Card.TLabel").pack(side="left")
        for n, p in enumerate(picks, 1):
            ttk.Button(self.picks_row, text=f"{n}  {timeline.format_time(p.time, True)}", width=0,
                       style="Small.TButton", command=lambda p=p: self.use_cover_pick(p)
                       ).pack(side="left", padx=(4, 0))
        ttk.Label(self.picks_row, text="press one to use it", style="Help.TLabel").pack(side="left", padx=(6, 0))
        if not self.picks_row.winfo_ismapped():
            self.picks_row.pack(fill="x", pady=(4, 0), after=self.strip)
        if self.watch.get() == "cut" and self.player.path == path:
            self.player.pause()
            self.player.seek(picks[0].time)
        self._strip_changed()
        self.status("Best covers: " + "; ".join(
            f"{n}) {timeline.format_time(p.time, True)} ({p.describe()})" for n, p in enumerate(picks, 1)))

    def use_cover_pick(self, pick):
        if self.player.path == self._picks_for:
            self.player.pause()
            self.player.seek(pick.time)
        self.project.cover = {**(self.project.cover or {}), "time": round(pick.time, 4)}
        self.project.cover.pop("image", None)
        self.commit(f"Cover picture: the frame at {timeline.format_time(pick.time, True)} ({pick.describe()}).")
        self._strip_changed()

    # ------------------------------------------------------------------ stills
    def _moment_range(self) -> tuple[float, float] | None:
        """The selected moment's start and end in the video on screen."""
        i = self.selected_index()
        if i is None:
            return None
        seg = self.project.segments[i]
        if self.watch.get() == "source":
            if seg.source_id != self.current_source_id:
                return None
            return seg.source_in, seg.source_out
        piece = timeline.layout(self.project.segments)[i]
        return piece.edit_start, piece.edit_end

    def stills_folder(self) -> str:
        return os.path.join(self.ensure_folder(), "Stills")

    def open_stills_dialog(self):
        path, fps, _length = self._shown_video()
        if not path:
            self.status("Add a video first.")
            return
        win = tk.Toplevel(self.root)
        win.title("Save stills")
        win.transient(self.root)
        win.configure(background=_T["bg"])
        box = ttk.Frame(win, style="Card.TFrame", padding=14)
        box.pack(fill="both", expand=True)
        what = tk.StringVar(value="frame")
        secs = tk.StringVar(value="1")
        fmt = tk.StringVar(value="png")
        t = self._snap(self.player.time())
        where = "your cut" if self.watch.get() == "cut" else "the original video"
        ttk.Label(box, text=f"Save pictures from {where}, full size.", style="Card.TLabel").pack(anchor="w")
        ttk.Radiobutton(box, text=f"This frame ({timeline.format_time(t, True)}, frame {FS.frame_index(t, fps)})",
                        value="frame", variable=what, style="Card.TRadiobutton").pack(anchor="w", pady=(8, 0))
        row = ttk.Frame(box, style="Card.TFrame")
        row.pack(anchor="w", pady=(2, 0))
        rng = self._moment_range()
        ttk.Radiobutton(row, text="Every", value="every", variable=what, style="Card.TRadiobutton",
                        state="normal" if rng else "disabled").pack(side="left")
        ttk.Spinbox(row, from_=0.1, to=60, increment=0.5, textvariable=secs, width=5).pack(side="left", padx=4)
        ttk.Label(row, text="seconds of the selected moment" if rng else "seconds of a moment (pick one in the cut list)",
                  style="Card.TLabel").pack(side="left")
        picks_here = self.cover_picks if self._picks_for == path else []
        ttk.Radiobutton(box, text=f"The best covers ({len(picks_here)})" if picks_here else
                        "The best covers (choose Cover > Find the 3 best first)", value="picks", variable=what,
                        style="Card.TRadiobutton", state="normal" if picks_here else "disabled"
                        ).pack(anchor="w", pady=(2, 0))
        fr = ttk.Frame(box, style="Card.TFrame")
        fr.pack(anchor="w", pady=(10, 0))
        ttk.Label(fr, text="As", style="Card.TLabel").pack(side="left")
        for f, label in (("png", "PNG (best quality)"), ("jpg", "JPG (smaller)")):
            ttk.Radiobutton(fr, text=label, value=f, variable=fmt, style="Card.TRadiobutton").pack(side="left", padx=6)
        folder = tk.StringVar(value=self.stills_folder())
        fo = ttk.Frame(box, style="Card.TFrame")
        fo.pack(fill="x", pady=(10, 0))
        ttk.Label(fo, text="Into", style="Card.TLabel").pack(side="left")
        ttk.Entry(fo, textvariable=folder, width=46).pack(side="left", padx=6, fill="x", expand=True)
        ttk.Button(fo, text="Change…", width=0, command=lambda: folder.set(
            filedialog.askdirectory(parent=win, initialdir=folder.get()) or folder.get())).pack(side="left")
        foot = ttk.Frame(box, style="Card.TFrame")
        foot.pack(fill="x", pady=(12, 0))

        def go():
            if what.get() == "frame":
                times = [t]
            elif what.get() == "picks":
                times = [p.time for p in picks_here]
            else:
                try:
                    every = max(1.0 / fps, float(secs.get()))
                except ValueError:
                    messagebox.showerror("Save stills", "Type a number of seconds.", parent=win)
                    return
                times = FS.every(rng[0], rng[1], every, fps)
            win.destroy()
            self.save_stills(times, folder.get(), fmt.get())

        ttk.Button(foot, text="Save", style="Accent.TButton", command=go).pack(side="right")
        ttk.Button(foot, text="Cancel", command=win.destroy).pack(side="right", padx=(0, 6))
        self._stills_dialog = (win, what, secs, fmt, folder, go)
        return win

    def save_stills(self, times: list[float], folder: str, fmt: str = "png"):
        path, fps, _length = self._shown_video()
        if not path or not times:
            return
        if len(times) > 300:
            if not messagebox.askyesno("Save stills", f"That is {len(times)} pictures. Save them all?",
                                       parent=self.root):
                return
        stem = P.safe_name(self.project.title or "still", 40)
        if self.watch.get() != "cut":
            src = self.project.source(self.current_source_id)
            stem = P.safe_name(src.name, 40) if src else stem
        jobs = self._strip_jobs
        self.status(f"Saving {len(times)} still(s)…")

        def work():
            try:
                made = FS.save_stills(path, times, folder, fps, fmt, stem)
                jobs.put(("stills", (folder, made, "")))
            except Exception as e:   # noqa: BLE001 - shown to the person
                jobs.put(("stills", (folder, [], str(e))))

        threading.Thread(target=work, daemon=True).start()

    def _stills_saved(self, folder: str, made: list[str], error: str):
        if error:
            self.status(f"Could not save the stills: {error}")
            return
        self.last_stills = made
        self.status(f"Saved {len(made)} still(s) in {folder}."
                    + (f" First: {os.path.basename(made[0])}" if made else ""))
