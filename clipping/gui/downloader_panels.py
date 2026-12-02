"""
clipping.gui.downloader_panels — the Downloader's queue, playlist/channel lists,
saved Sources and the Settings window (upgrade phase 2). Mixed into DownloaderApp.
"""

from __future__ import annotations

import os
import threading

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from clipping.downloader import download_queue as Q
from clipping.downloader import formats as F
from clipping.downloader import lists as L
from clipping.downloader import probe as PR
from clipping.downloader import settings as DS
from clipping.downloader import signin, sites, updater

BROWSERS = ["", "firefox", "chrome", "chromium", "brave", "edge", "opera", "vivaldi"]
TICK, NO_TICK = "[x]", "[ ]"


def _int(text: str, scale: int = 1) -> int | None:
    text = str(text or "").strip().replace(",", "").lower()
    if not text:
        return None
    mult = 1
    if text.endswith("k"):
        mult, text = 1_000, text[:-1]
    elif text.endswith("m"):
        mult, text = 1_000_000, text[:-1]
    try:
        value = float(text) * mult * scale
    except ValueError:
        return None
    return int(value) if value > 0 else None


def progress_words(job: Q.Job) -> str:
    if job.status == Q.DOWNLOADING:
        if job.note:
            return job.note
        bits = [f"{job.percent:.0f}%"] if job.total_bytes else [F.human_size(job.done_bytes)]
        if job.speed:
            bits.append(f"{job.speed / 1024 ** 2:.1f} MB/s")
        if job.eta:
            eta = int(job.eta)
            bits.append(f"{eta // 60} min left" if eta >= 60 else f"{eta} s left")
        return "  ·  ".join(bits)
    if job.status == Q.FAILED:
        return job.error
    if job.status == Q.DONE:
        return os.path.basename(job.path)
    return job.note


class QueuePanelMixin:
    """The list of downloads under the preview card."""

    def _build_queue(self, parent):
        head = ttk.Frame(parent, style="Page.TFrame")
        head.pack(fill="x", pady=(8, 0))
        ttk.Label(head, text="Queue", style="Head.TLabel").pack(side="left")
        self.held_var = tk.StringVar()
        ttk.Label(head, textvariable=self.held_var, style="Warn.TLabel").pack(side="left", padx=(10, 0))
        self.wifi_var = tk.BooleanVar(value=bool(self.data.get("wifi_only")))
        ttk.Checkbutton(head, text="Only on Wi-Fi", variable=self.wifi_var, style="Page.TCheckbutton",
                        command=self._queue_settings_changed).pack(side="right")
        self.speed_var = tk.StringVar(value=str(self.data.get("speed_limit") or ""))
        sp = ttk.Entry(head, textvariable=self.speed_var, width=7)
        sp.pack(side="right", padx=(4, 12))
        sp.bind("<FocusOut>", lambda e: self._queue_settings_changed())
        sp.bind("<Return>", lambda e: self._queue_settings_changed())
        ttk.Label(head, text="Speed limit (e.g. 1M):", style="Sub.TLabel").pack(side="right")
        self.pause_all_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(head, text="Pause all", variable=self.pause_all_var, style="Page.TCheckbutton",
                        command=lambda: self.dq.pause_all(self.pause_all_var.get())).pack(side="right", padx=(0, 12))

        box = ttk.Frame(parent, style="Page.TFrame")
        box.pack(fill="both", expand=True, pady=(4, 0))
        cols = ("title", "quality", "status", "progress")
        self.qtree = ttk.Treeview(box, columns=cols, show="headings", height=10, selectmode="browse")
        for c, label, w, stretch in (("title", "Video", 360, True), ("quality", "Quality", 90, False),
                                     ("status", "Status", 100, False), ("progress", "Progress", 300, True)):
            self.qtree.heading(c, text=label, anchor="w")
            self.qtree.column(c, width=w, stretch=stretch, anchor="w")
        bar = ttk.Scrollbar(box, orient="vertical", command=self.qtree.yview)
        self.qtree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.qtree.pack(fill="both", expand=True)
        self.qtree.bind("<<TreeviewSelect>>", lambda e: self._queue_buttons())

        acts = ttk.Frame(parent, style="Page.TFrame")
        acts.pack(fill="x", pady=(6, 0))
        self.qbtn = {}
        for key, text, cmd in (("pause", "Pause", lambda j: self.dq.pause(j)),
                               ("resume", "Carry on", lambda j: self.dq.resume(j)),
                               ("stop", "Stop", lambda j: self.dq.stop(j)),
                               ("up", "Up", lambda j: self.dq.move(j, -1)),
                               ("down", "Down", lambda j: self.dq.move(j, 1)),
                               ("remove", "Remove", lambda j: self.dq.remove(j))):
            b = ttk.Button(acts, text=text, command=lambda c=cmd: self._on_job(c))
            b.pack(side="left", padx=(0, 6))
            self.qbtn[key] = b
        self.qbtn["update"] = ttk.Button(acts, text="Update yt-dlp and retry", command=self.update_and_retry)
        ttk.Button(acts, text="Clear finished", command=self.dq.clear_finished).pack(side="right")
        self._queue_buttons()

    def _queue_settings_changed(self):
        speed = self.speed_var.get().strip()
        if speed and PR.parse_speed(speed) is None:
            self.set_status("The speed limit should look like 1M or 500K.", self.COLORS["bad"])
            return
        self.data["wifi_only"] = bool(self.wifi_var.get())
        self.data["speed_limit"] = speed
        DS.save(self.data, self.settings_file)
        self.set_status("Speed limit and Wi-Fi choice saved (used from the next download).")

    def selected_job(self) -> Q.Job | None:
        sel = self.qtree.selection()
        return self.dq.get(int(sel[0])) if sel else None

    def _on_job(self, cmd):
        job = self.selected_job()
        if job:
            cmd(job.id)

    def _queue_buttons(self):
        job = self.selected_job()
        st = job.status if job else None
        can = {
            "pause": st in (Q.WAITING, Q.DOWNLOADING),
            "resume": st in (Q.PAUSED, Q.FAILED, Q.STOPPED),
            "stop": st in (Q.WAITING, Q.DOWNLOADING, Q.PAUSED, Q.FAILED),
            "up": job is not None, "down": job is not None,
            "remove": st is not None and st != Q.DOWNLOADING,
        }
        for k, ok in can.items():
            self.qbtn[k].configure(state="normal" if ok else "disabled")
        self.qbtn["resume"].configure(text="Retry" if st == Q.FAILED else "Carry on")
        if job is not None and job.status == Q.FAILED and job.broken:
            self.qbtn["update"].pack(side="left", padx=(12, 0))
        else:
            self.qbtn["update"].pack_forget()

    def refresh_queue(self):
        keep = self.qtree.selection()
        self.qtree.delete(*self.qtree.get_children())
        with self.dq.lock:
            jobs = sorted(self.dq.jobs, key=lambda j: j.position)
        for j in jobs:
            self.qtree.insert("", "end", iid=str(j.id), values=(
                j.title, F.choice(j.quality).label.split(" (")[0], Q.WORDS.get(j.status, j.status), progress_words(j)))
        if keep and self.qtree.exists(keep[0]):
            self.qtree.selection_set(keep[0])
        self.held_var.set(self.dq.held)
        self._queue_buttons()
        self._summarise_queue(jobs)

    def _summarise_queue(self, jobs=None):
        if jobs is None:
            with self.dq.lock:
                jobs = list(self.dq.jobs)
        running = [j for j in jobs if j.status == Q.DOWNLOADING]
        waiting = sum(1 for j in jobs if j.status == Q.WAITING)
        failed = sum(1 for j in jobs if j.status == Q.FAILED)
        bits = []
        if running:
            bits.append(f"Downloading “{running[0].title[:50]}” {progress_words(running[0])}"
                        + (f" and {len(running) - 1} more" if len(running) > 1 else ""))
        if waiting:
            bits.append(f"{waiting} waiting")
        if failed:
            bits.append(f"{failed} failed")
        if self.dq.held:
            bits.append(self.dq.held)
        self.qsummary.set(("Queue: " + ", ".join(bits)) if bits else "")
        busy = len(running) + waiting
        self.tabs.tab(self.tab_queue, text=f"  Queue ({busy})  " if busy else "  Queue  ")

    def _on_queue_changed(self, job):
        if job is not None and job.status == Q.DONE and job.id not in self._seen_done:
            self._seen_done.add(job.id)
            self.refresh_history()
            for iid, e in self.entries.items():
                if e.path == job.path:
                    self.select_entry(e.id)
                    break
            self.set_status(f"Saved: {job.path}", self.COLORS["ok"])
            if self.card is not None and not self.card.is_list:
                self._check_duplicate()
        if job is not None and self.qtree.exists(str(job.id)) and job.status == Q.DOWNLOADING:
            self.qtree.item(str(job.id), values=(job.title, F.choice(job.quality).label.split(" (")[0],
                                                 Q.WORDS[job.status], progress_words(job)))
            self._summarise_queue()
            return
        self.refresh_queue()

    def update_and_retry(self):
        job = self.selected_job()
        self.set_status("Updating yt-dlp…")

        def work():
            msg = updater.update()
            self._post("updated", msg, job.id if job else None)
        threading.Thread(target=work, daemon=True).start()

    def _on_updated(self, msg, job_id):
        self.set_status(msg + (" Restart the Downloader, then press Retry." if "Updated" in msg else ""))
        self.ytdlp_var.set(f"yt-dlp {updater.installed_version()}")


class ListPanelMixin:
    """A playlist or channel: filters, the matching videos with ticks, download or save as a Source."""

    def _build_list_panel(self, parent):
        self.list_frame = ttk.Frame(parent, style="Card.TFrame", padding=12)
        top = ttk.Frame(self.list_frame, style="Card.TFrame")
        top.pack(fill="x")
        self.list_title = tk.StringVar()
        ttk.Label(top, textvariable=self.list_title, style="CardTitle.TLabel").pack(side="left")
        f = ttk.Frame(self.list_frame, style="Card.TFrame")
        f.pack(fill="x", pady=(6, 0))
        self.flt = {k: tk.StringVar() for k in ("days", "views", "min", "max", "contains", "top")}
        self.flt_skip = tk.BooleanVar(value=True)
        bits = (("Last", "days", 4, "days"), ("Over", "views", 7, "views (1M, 500K)"),
                ("Length from", "min", 4, "to"), ("", "max", 4, "min"), ("Title has", "contains", 14, ""),
                ("Newest", "top", 4, ""))
        col = 0
        for before, key, width, after in bits:
            if before:
                ttk.Label(f, text=before, style="Card.TLabel").grid(row=0, column=col, padx=(0 if col == 0 else 8, 2))
                col += 1
            ttk.Entry(f, textvariable=self.flt[key], width=width).grid(row=0, column=col)
            col += 1
            if after:
                ttk.Label(f, text=after, style="Help.TLabel").grid(row=0, column=col, padx=(2, 0))
                col += 1
        f2 = ttk.Frame(self.list_frame, style="Card.TFrame")
        f2.pack(fill="x", pady=(6, 0))
        ttk.Checkbutton(f2, text="Skip videos I already downloaded", variable=self.flt_skip,
                        style="Card.TCheckbutton").pack(side="left")
        self.find_btn = ttk.Button(f2, text="Find", command=self.find_in_list)
        self.find_btn.pack(side="left", padx=(12, 0))
        ttk.Button(f2, text="Save as Source…", command=self.save_as_source).pack(side="left", padx=(6, 0))
        self.list_info = tk.StringVar()
        ttk.Label(f2, textvariable=self.list_info, style="Help.TLabel").pack(side="left", padx=(10, 0))

        box = ttk.Frame(self.list_frame, style="Card.TFrame")
        box.pack(fill="both", expand=True, pady=(6, 0))
        cols = ("tick", "title", "date", "length", "views")
        self.ltree = ttk.Treeview(box, columns=cols, show="headings", height=6, selectmode="browse")
        for c, label, w, stretch in (("tick", "", 40, False), ("title", "Title", 420, True), ("date", "Date", 95, False),
                                     ("length", "Length", 70, False), ("views", "Views", 90, False)):
            self.ltree.heading(c, text=label, anchor="w")
            self.ltree.column(c, width=w, stretch=stretch, anchor="w")
        bar = ttk.Scrollbar(box, orient="vertical", command=self.ltree.yview)
        self.ltree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.ltree.pack(fill="both", expand=True)
        self.ltree.bind("<Button-1>", self._toggle_tick)
        self.ltree.bind("<space>", lambda e: self._toggle_selected())
        acts = ttk.Frame(self.list_frame, style="Card.TFrame")
        acts.pack(fill="x", pady=(6, 0))
        ttk.Button(acts, text="Tick all", command=lambda: self._tick_all(True)).pack(side="left")
        ttk.Button(acts, text="Tick none", command=lambda: self._tick_all(False)).pack(side="left", padx=(6, 0))
        ttk.Label(acts, text="Quality", style="Card.TLabel").pack(side="left", padx=(16, 4))
        self.list_quality = tk.StringVar(value=F.choice(self.data.get("quality")).label)
        ttk.Combobox(acts, textvariable=self.list_quality, values=[c.label for c in F.CHOICES], state="readonly",
                     width=24).pack(side="left")
        self.list_dl_btn = ttk.Button(acts, text="Download ticked", style="Start.TButton",
                                      command=self.download_ticked)
        self.list_dl_btn.pack(side="right")
        self.list_items: list[L.Item] = []
        self.ticked: set[str] = set()

    def show_list(self, p: PR.Probe):
        self.list_title.set(f"{p.title}  ·  {p.site.label}")
        self.list_items = []
        self.ticked = set()
        self.ltree.delete(*self.ltree.get_children())
        self.list_info.set("Set a filter (or none) and press Find.")
        self.list_frame.pack(fill="both", expand=True, pady=(0, 6))
        self._list_probe = p

    def current_filter(self) -> L.ListFilter:
        g = {k: v.get() for k, v in self.flt.items()}
        return L.ListFilter(days=_int(g["days"]), min_views=_int(g["views"]), min_seconds=_int(g["min"], 60),
                            max_seconds=_int(g["max"], 60), contains=g["contains"].strip(), top=_int(g["top"]),
                            skip_downloaded=bool(self.flt_skip.get()))

    def set_filter(self, f: L.ListFilter):
        self.flt["days"].set(str(f.days or ""))
        self.flt["views"].set(str(f.min_views or ""))
        self.flt["min"].set(str((f.min_seconds or 0) // 60 or ""))
        self.flt["max"].set(str((f.max_seconds or 0) // 60 or ""))
        self.flt["contains"].set(f.contains)
        self.flt["top"].set(str(f.top or ""))
        self.flt_skip.set(f.skip_downloaded)

    def find_in_list(self, then=None):
        p = getattr(self, "_list_probe", None)
        if p is None:
            return
        f = self.current_filter()
        self.find_btn.configure(state="disabled")
        self.list_info.set(f"Looking for: {f.describe()}… (opening video pages can take a minute)")
        browser = str(self.data.get("cookies_browser") or "")

        def work():
            try:
                items = L.items_from(p.info, list_fn=lambda url: self.list_fn(url, browser).info)
                L.mark_known(items)
                found = L.apply(items, f, details=lambda it: self.list_fn(it.url, browser).info)
            except Exception as e:  # noqa: BLE001
                self._post("list_failed", PR.describe_error(e, p.site))
                return
            self._post("list_found", items, found, then)
        threading.Thread(target=work, daemon=True).start()

    def _on_list_failed(self, msg):
        self.find_btn.configure(state="normal")
        self.list_info.set(msg)

    def _on_list_found(self, items, found, then):
        self.find_btn.configure(state="normal")
        self.list_items = found
        self.ticked = {it.id for it in found}
        self.ltree.delete(*self.ltree.get_children())
        for it in found:
            self.ltree.insert("", "end", iid=it.id, values=(
                TICK, it.title, it.date, self.fmt_duration(it.duration), self.fmt_views(it.views).replace(" views", "")))
        self.list_info.set(f"{len(found)} of {len(items)} videos match.")
        if then:
            then(found)

    def _toggle_tick(self, event):
        iid = self.ltree.identify_row(event.y)
        if iid and self.ltree.identify_column(event.x) == "#1":
            self._flip(iid)
            return "break"

    def _toggle_selected(self):
        sel = self.ltree.selection()
        if sel:
            self._flip(sel[0])

    def _flip(self, iid):
        if iid in self.ticked:
            self.ticked.discard(iid)
        else:
            self.ticked.add(iid)
        vals = list(self.ltree.item(iid, "values"))
        vals[0] = TICK if iid in self.ticked else NO_TICK
        self.ltree.item(iid, values=vals)

    def _tick_all(self, on: bool):
        for iid in self.ltree.get_children():
            if (iid in self.ticked) != on:
                self._flip(iid)

    def download_ticked(self):
        key = next((c.key for c in F.CHOICES if c.label == self.list_quality.get()), F.DEFAULT)
        n = 0
        for it in self.list_items:
            if it.id in self.ticked and not self.dq.has_url(it.url):
                self.dq.add(it.url, key, title=it.title, options=self.job_options())
                n += 1
        self.set_status(f"Added {n} video{'s' if n != 1 else ''} to the queue." if n else
                        "Nothing new to add (tick some videos first).")

    def save_as_source(self):
        p = getattr(self, "_list_probe", None)
        if p is None:
            return
        name = simpledialog.askstring(self.APP_NAME, "Name for this Source:", initialvalue=p.title, parent=self.root)
        if not name:
            return
        L.save_source(name.strip(), p.url, self.current_filter())
        self.refresh_sources()
        self.set_status(f"Saved '{name.strip()}' in Sources. Check it any day for new videos.", self.COLORS["ok"])


class SourcesTabMixin:
    """Channels and playlists you follow, each with its filter."""

    def _build_sources(self, parent):
        ttk.Label(parent, text="Channels and playlists you follow. Check one to list its new videos that match "
                               "its filter.", style="Sub.TLabel").pack(anchor="w")
        box = ttk.Frame(parent, style="Page.TFrame")
        box.pack(fill="both", expand=True, pady=(6, 0))
        cols = ("name", "site", "filter", "checked")
        self.stree = ttk.Treeview(box, columns=cols, show="headings", height=10, selectmode="browse")
        for c, label, w, stretch in (("name", "Name", 220, False), ("site", "Site", 90, False),
                                     ("filter", "Filter", 420, True), ("checked", "Last checked", 140, False)):
            self.stree.heading(c, text=label, anchor="w")
            self.stree.column(c, width=w, stretch=stretch, anchor="w")
        self.stree.pack(fill="both", expand=True)
        self.stree.bind("<Double-1>", lambda e: self.check_source())
        acts = ttk.Frame(parent, style="Page.TFrame")
        acts.pack(fill="x", pady=(6, 0))
        ttk.Button(acts, text="Check for new videos", command=self.check_source).pack(side="left")
        ttk.Button(acts, text="Delete", command=self.delete_source).pack(side="right")
        self.refresh_sources()

    def refresh_sources(self):
        self.stree.delete(*self.stree.get_children())
        for s in L.list_sources():
            self.stree.insert("", "end", iid=str(s.id), values=(
                s.name, sites.site_for_url(s.url).label, s.filter.describe(), (s.last_checked or "never").replace("T", " ")))

    def _selected_source(self):
        sel = self.stree.selection()
        return next((s for s in L.list_sources() if str(s.id) == sel[0]), None) if sel else None

    def check_source(self):
        s = self._selected_source()
        if not s:
            return
        self.tabs.select(self.tab_dl)
        self.link_var.set(s.url)
        self._pending_filter = s.filter
        self._pending_source = s.id
        self.look_up()

    def delete_source(self):
        s = self._selected_source()
        if s and messagebox.askyesno(self.APP_NAME, f"Stop following '{s.name}'?", parent=self.root):
            L.delete_source(s.id)
            self.refresh_sources()


class SettingsMixin:
    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Downloader settings")
        win.transient(self.root)
        win.configure(background=self.COLORS["bg"])
        body = ttk.Frame(win, style="Card.TFrame", padding=14)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        body.columnconfigure(1, weight=1)
        v_root = tk.StringVar(value=str(self.data.get("root") or ""))
        v_price = tk.StringVar(value=str(self.data.get("price_per_gb") or ""))
        found = signin.installed_browsers()
        v_browser = tk.StringVar(value=str(self.data.get("cookies_browser") or ""))
        v_parallel = tk.StringVar(value=str(self.data.get("parallel") or 1))
        v_auto = tk.BooleanVar(value=bool(self.data.get("auto_subs", True)))
        v_update = tk.BooleanVar(value=bool(self.data.get("auto_update", True)))

        def row(r, label, widget, help_text=""):
            ttk.Label(body, text=label, style="Card.TLabel").grid(row=r * 2, column=0, sticky="w", pady=(8, 0))
            widget.grid(row=r * 2, column=1, sticky="we", padx=(10, 0), pady=(8, 0))
            if help_text:
                ttk.Label(body, text=help_text, style="Help.TLabel", wraplength=480, justify="left").grid(
                    row=r * 2 + 1, column=1, sticky="w", padx=(10, 0))

        folder_row = ttk.Frame(body, style="Card.TFrame")
        ttk.Entry(folder_row, textvariable=v_root, width=44).pack(side="left", fill="x", expand=True)

        def pick():
            d = filedialog.askdirectory(parent=win, initialdir=os.path.expanduser(v_root.get() or "~"))
            if d:
                v_root.set(d)
        ttk.Button(folder_row, text="Change…", command=pick).pack(side="left", padx=(6, 0))
        row(0, "Keep videos in", folder_row, "Each video goes in <site>/<creator>/ inside this folder.")
        row(1, "Data price (KSh per GB)", ttk.Entry(body, textvariable=v_price, width=10),
            "Your bundle price, so each preview shows what a download costs. Leave empty to hide it.")

        sign = ttk.Frame(body, style="Card.TFrame")
        ttk.Combobox(sign, textvariable=v_browser, values=BROWSERS, state="readonly", width=14).pack(side="left")
        self.signin_result = tk.StringVar()
        ttk.Button(sign, text="Check where I'm logged in",
                   command=lambda: self.check_signin(v_browser.get())).pack(side="left", padx=(6, 0))
        row(2, "Sign in with cookies from", sign,
            "For Instagram, X and videos that need you logged in: pick the browser where you are logged in. "
            "Firefox works best on Ubuntu. Your cookies stay on this computer. Found here: "
            + (", ".join(found) or "no browsers"))
        ttk.Label(body, textvariable=self.signin_result, style="Card.TLabel", wraplength=480, justify="left").grid(
            row=6, column=1, sticky="w", padx=(10, 0))
        row(4, "Downloads at a time", ttk.Combobox(body, textvariable=v_parallel, values=["1", "2"], state="readonly",
                                                   width=4),
            "1 is kinder to slow internet; 2 finishes a long queue sooner on fast Wi-Fi.")
        row(5, "", ttk.Checkbutton(body, text="Use automatic subtitles when the creator made none",
                                   variable=v_auto, style="Card.TCheckbutton"))

        yt = ttk.Frame(body, style="Card.TFrame")
        ttk.Checkbutton(yt, text="Update once a day", variable=v_update, style="Card.TCheckbutton").pack(side="left")
        ttk.Button(yt, text="Check now", command=self.update_ytdlp_now).pack(side="left", padx=(8, 0))
        prev = updater.previous_version()
        ttk.Button(yt, text=f"Go back to {prev}" if prev else "Go back", command=self.ytdlp_go_back,
                   state="normal" if prev else "disabled").pack(side="left", padx=(6, 0))
        row(7, f"yt-dlp {updater.installed_version()}", yt,
            "Sites change and break yt-dlp every few weeks; a new version usually fixes it.")

        def save():
            price_text = v_price.get().strip().replace(",", "")
            try:
                price = float(price_text) if price_text else 0.0
                if price < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(self.APP_NAME, "The data price should be a number, like 100.", parent=win)
                return
            self.data.update({"root": v_root.get().strip() or DS.DEFAULTS["root"], "price_per_gb": price,
                              "cookies_browser": v_browser.get().strip(), "auto_subs": bool(v_auto.get()),
                              "parallel": int(v_parallel.get() or 1), "auto_update": bool(v_update.get())})
            DS.save(self.data, self.settings_file)
            win.destroy()
            if self.card is not None and not self.card.is_list:
                self.show_card(self.card, self._thumb_pil)
            self.set_status("Settings saved.", self.COLORS["ok"])

        btns = ttk.Frame(body, style="Card.TFrame")
        btns.grid(row=30, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(btns, text="Save", command=save).pack(side="right", padx=(0, 6))
        self.settings_win = win
        return win

    def check_signin(self, browser: str):
        if not browser:
            self.signin_result.set("Pick a browser first.")
            return
        self.signin_result.set(f"Reading {browser}'s cookies…")

        def work():
            try:
                res = self.signin_fn(browser)
            except Exception as e:  # noqa: BLE001
                self._post("signin_checked", str(e))
                return
            names = {s.key: s.label for s in sites.SITES}
            yes = [names.get(r.site, r.site) for r in res if r.logged_in]
            no = [names.get(r.site, r.site) for r in res if not r.logged_in]
            text = (f"Logged in: {', '.join(yes)}." if yes else "Not logged in to any site in this browser.")
            if no:
                text += f" Not logged in: {', '.join(no)}."
            self._post("signin_checked", text)
        threading.Thread(target=work, daemon=True).start()

    def _on_signin_checked(self, text):
        try:
            self.signin_result.set(text)
        except tk.TclError:
            pass

    def update_ytdlp_now(self):
        self.set_status("Checking for a new yt-dlp…")
        threading.Thread(target=lambda: self._post("updated", updater.update(), None), daemon=True).start()

    def ytdlp_go_back(self):
        self.set_status("Going back to the earlier yt-dlp…")
        threading.Thread(target=lambda: self._post("updated", updater.go_back(), None), daemon=True).start()
