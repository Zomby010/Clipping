"""
clipping.gui.downloader_app — the Downloader window.

Paste a link, see a preview card (cover, title, length, size for each quality),
pick quality, subtitles and "no watermark", and download into your own folder.
Finished videos are listed with buttons to Make clips, Open in Clip Editor or
Show in folder. The same video is never downloaded twice without asking.

Run with:  python clipping_downloader.py
"""

from __future__ import annotations

import io
import os
import queue
import subprocess
import sys
import threading
import urllib.request

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from clipping.downloader import download as DL
from clipping.downloader import formats as F
from clipping.downloader import history as H
from clipping.downloader import probe as PR
from clipping.downloader import settings as DS
from clipping.downloader import sites as SITES

APP_NAME = "Clipping Downloader"
REPO_DIR = DS.REPO_DIR
BROWSERS = ["", "firefox", "chrome", "chromium", "brave", "edge", "opera", "vivaldi"]

COLORS = {
    "bg": "#f6f7f9",
    "card": "#ffffff",
    "text": "#1d2330",
    "muted": "#667085",
    "accent": "#e8590c",
    "accent_dark": "#c2410c",
    "ok": "#12805c",
    "bad": "#c0262d",
    "warn": "#b54708",
}
THUMB_SIZE = (320, 180)


def ui_font(root) -> tuple[str, int]:
    """A proportional font that is really there (as the Clip Editor does): some Python
    builds give Tk only old X11 fonts, where "Ubuntu" silently turns into a typewriter font."""
    from tkinter import font as tkfont
    if not sys.platform.startswith("linux"):
        return ("Segoe UI", 10)
    have = {f.lower(): f for f in tkfont.families(root)}
    if "ubuntu" in have:
        return ("Ubuntu", 11)
    family = next((have[n] for n in ("dejavu sans", "noto sans", "nimbus sans l", "helvetica") if n in have),
                  "helvetica")
    for name in ("TkDefaultFont", "TkTextFont", "TkHeadingFont", "TkMenuFont"):
        tkfont.nametofont(name, root=root).configure(family=family, size=10)
    return (family, 10)


def fmt_duration(seconds: float | None) -> str:
    if not seconds:
        return ""
    s = int(round(seconds))
    h, rest = divmod(s, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_views(n: int | None) -> str:
    if not n:
        return ""
    for size, word in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= size:
            v = n / size
            return f"{v:.1f}".rstrip("0").rstrip(".") + f"{word} views"
    return f"{n} views"


def choice_label(c: F.Choice, size: dict | None, price: float) -> str:
    text = c.label
    n = (size or {}).get("bytes")
    if n:
        text += f"  ·  about {F.human_size(n)}"
        cost = F.cost_ksh(n, price)
        if cost is not None:
            text += f"  ·  KSh {cost:,.0f}" if cost >= 1 else "  ·  under KSh 1"
    return text


def open_path(path: str) -> None:
    """Open a file or folder with the desktop's own app."""
    try:
        if sys.platform.startswith("linux"):
            subprocess.Popen(["xdg-open", path], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            os.startfile(path)  # type: ignore[attr-defined]
    except OSError:
        pass


def launch(script: str, *args: str) -> None:
    """Start Clipping Studio or Clip Editor as its own window."""
    subprocess.Popen([sys.executable, os.path.join(REPO_DIR, script), *args], cwd=REPO_DIR,
                     start_new_session=(os.name == "posix"))


class DownloaderApp:
    def __init__(self, root: tk.Tk, probe_fn=None, download_fn=None, launch_fn=None, open_fn=None,
                 settings_file: str | None = None):
        self.root = root
        self.probe_fn = probe_fn or PR.probe
        self.download_fn = download_fn or DL.download
        self.launch_fn = launch_fn or launch
        self.open_fn = open_fn or open_path
        self.settings_file = settings_file
        self.data = DS.load(settings_file)
        self.events: queue.Queue = queue.Queue()
        self.card: PR.Probe | None = None
        self.cancel: threading.Event | None = None
        self.busy = False
        self._thumb_img = None
        self._probe_token = 0

        root.title(APP_NAME)
        root.geometry("1040x760")
        root.minsize(860, 600)
        root.configure(background=COLORS["bg"])
        self._style()
        self._build()
        try:
            H.import_tracker()
        except Exception:
            pass
        self.refresh_history()
        root.after(100, self._drain)

    # ------------------------------------------------------------------ look
    def _style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        base = ui_font(self.root)
        self.base_font = base
        self.root.option_add("*TCombobox*Listbox.font", base)
        st.configure(".", background=COLORS["bg"], foreground=COLORS["text"], font=base)
        st.configure("Page.TFrame", background=COLORS["bg"])
        st.configure("Card.TFrame", background=COLORS["card"])
        st.configure("Card.TLabel", background=COLORS["card"])
        st.configure("Card.TCheckbutton", background=COLORS["card"])
        st.configure("CardTitle.TLabel", background=COLORS["card"], font=(base[0], base[1] + 3, "bold"))
        st.configure("Help.TLabel", background=COLORS["card"], foreground=COLORS["muted"])
        st.configure("Warn.TLabel", background=COLORS["card"], foreground=COLORS["warn"])
        st.configure("Title.TLabel", background=COLORS["bg"], font=(base[0], base[1] + 7, "bold"))
        st.configure("Sub.TLabel", background=COLORS["bg"], foreground=COLORS["muted"])
        st.configure("Status.TLabel", background=COLORS["bg"])
        st.configure("Head.TLabel", background=COLORS["bg"], font=(base[0], base[1] + 2, "bold"))
        st.configure("Start.TButton", font=(base[0], base[1] + 2, "bold"), foreground="white",
                     background=COLORS["accent"], padding=(22, 10), borderwidth=0)
        st.map("Start.TButton", background=[("disabled", "#f3b48f"), ("active", COLORS["accent_dark"])])
        st.configure("TButton", padding=(12, 6))
        st.configure("Big.TEntry", padding=8)
        st.configure("Horizontal.TProgressbar", troughcolor="#e8eaee", background=COLORS["accent"])
        st.configure("Treeview", rowheight=26)

    # ------------------------------------------------------------------ layout
    def _build(self):
        page = ttk.Frame(self.root, style="Page.TFrame", padding=14)
        page.pack(fill="both", expand=True)
        self.page = page

        head = ttk.Frame(page, style="Page.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Downloader", style="Title.TLabel").pack(side="left")
        ttk.Button(head, text="Settings…", command=self.open_settings).pack(side="right")
        ttk.Label(page, text="Paste a link from YouTube, TikTok, Instagram, Facebook, X, Snapchat, Reddit, Twitch, "
                             "Kick, Vimeo, Dailymotion and more. Videos are kept in your own folder.",
                  style="Sub.TLabel").pack(anchor="w", pady=(2, 8))

        row = ttk.Frame(page, style="Page.TFrame")
        row.pack(fill="x")
        self.link_var = tk.StringVar()
        self.link_entry = ttk.Entry(row, textvariable=self.link_var, font=(self.base_font[0], self.base_font[1] + 1),
                                    style="Big.TEntry")
        self.link_entry.pack(side="left", fill="x", expand=True)
        self.link_entry.bind("<Return>", lambda e: self.look_up())
        self.look_btn = ttk.Button(row, text="Look up", command=self.look_up)
        self.look_btn.pack(side="left", padx=(8, 0))
        ttk.Button(row, text="Paste", command=self.paste_and_look_up).pack(side="left", padx=(6, 0))

        self.status_var = tk.StringVar(value="")
        self.status_lbl = ttk.Label(page, textvariable=self.status_var, style="Status.TLabel")
        self.status_lbl.pack(anchor="w", pady=(6, 6))

        # --- preview card
        self.card_frame = ttk.Frame(page, style="Card.TFrame", padding=12)
        self.thumb = tk.Label(self.card_frame, background="#e8eaee", width=THUMB_SIZE[0] // 8, height=THUMB_SIZE[1] // 17,
                              text="", borderwidth=0)
        self.thumb.grid(row=0, column=0, rowspan=8, sticky="nw", padx=(0, 14))
        self.card_frame.columnconfigure(1, weight=1)
        self.title_var = tk.StringVar()
        ttk.Label(self.card_frame, textvariable=self.title_var, style="CardTitle.TLabel", wraplength=600,
                  justify="left").grid(row=0, column=1, columnspan=3, sticky="w")
        self.meta_var = tk.StringVar()
        ttk.Label(self.card_frame, textvariable=self.meta_var, style="Help.TLabel").grid(
            row=1, column=1, columnspan=3, sticky="w", pady=(2, 0))
        self.signin_var = tk.StringVar()
        ttk.Label(self.card_frame, textvariable=self.signin_var, style="Help.TLabel", wraplength=600,
                  justify="left").grid(row=2, column=1, columnspan=3, sticky="w", pady=(0, 6))

        opts = ttk.Frame(self.card_frame, style="Card.TFrame")
        opts.grid(row=3, column=1, columnspan=3, sticky="we")
        ttk.Label(opts, text="Quality", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        self.quality_var = tk.StringVar()
        self.quality_box = ttk.Combobox(opts, textvariable=self.quality_var, state="readonly", width=46)
        self.quality_box.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.quality_box.bind("<<ComboboxSelected>>", lambda e: self._quality_changed())

        self.subs_var = tk.BooleanVar(value=bool(self.data.get("subtitles")))
        self.subs_check = ttk.Checkbutton(opts, text="Subtitles, languages:", variable=self.subs_var,
                                          style="Card.TCheckbutton")
        self.subs_check.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.langs_var = tk.StringVar(value=str(self.data.get("sub_langs") or "en"))
        ttk.Entry(opts, textvariable=self.langs_var, width=14).grid(row=1, column=1, sticky="w", padx=(8, 0),
                                                                   pady=(6, 0))
        self.subs_info = tk.StringVar()
        ttk.Label(opts, textvariable=self.subs_info, style="Help.TLabel").grid(row=2, column=0, columnspan=2,
                                                                                sticky="w")
        self.wm_var = tk.BooleanVar(value=bool(self.data.get("no_watermark", True)))
        self.wm_check = ttk.Checkbutton(opts, text="No watermark (when the site offers it)", variable=self.wm_var,
                                        style="Card.TCheckbutton")
        self.wm_check.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))

        self.cost_var = tk.StringVar()
        ttk.Label(self.card_frame, textvariable=self.cost_var, style="Card.TLabel").grid(
            row=4, column=1, columnspan=3, sticky="w", pady=(8, 0))
        self.folder_var = tk.StringVar()
        ttk.Label(self.card_frame, textvariable=self.folder_var, style="Help.TLabel", wraplength=600,
                  justify="left").grid(row=5, column=1, columnspan=3, sticky="w")
        self.dupe_var = tk.StringVar()
        self.dupe_row = ttk.Frame(self.card_frame, style="Card.TFrame")
        ttk.Label(self.dupe_row, textvariable=self.dupe_var, style="Warn.TLabel", wraplength=480,
                  justify="left").pack(side="left")
        self.dupe_open_btn = ttk.Button(self.dupe_row, text="Show it", command=self._show_existing)
        self.dupe_open_btn.pack(side="left", padx=(8, 0))

        btns = ttk.Frame(self.card_frame, style="Card.TFrame")
        btns.grid(row=7, column=1, columnspan=3, sticky="w", pady=(10, 0))
        self.download_btn = ttk.Button(btns, text="Download", style="Start.TButton", command=self.start_download)
        self.download_btn.pack(side="left")
        self.cancel_btn = ttk.Button(btns, text="Stop", command=self.stop_download, state="disabled")
        self.cancel_btn.pack(side="left", padx=(8, 0))

        # --- progress
        self.prog_frame = ttk.Frame(page, style="Page.TFrame")
        self.progress = ttk.Progressbar(self.prog_frame, mode="determinate", maximum=100)
        self.progress.pack(fill="x")
        self.prog_var = tk.StringVar()
        ttk.Label(self.prog_frame, textvariable=self.prog_var, style="Sub.TLabel").pack(anchor="w")

        # --- history
        self.hist_frame = ttk.Frame(page, style="Page.TFrame")
        self.hist_frame.pack(fill="both", expand=True, pady=(10, 0))
        hhead = ttk.Frame(self.hist_frame, style="Page.TFrame")
        hhead.pack(fill="x")
        ttk.Label(hhead, text="Downloaded", style="Head.TLabel").pack(side="left")
        self.space_var = tk.StringVar()
        ttk.Label(hhead, textvariable=self.space_var, style="Sub.TLabel").pack(side="left", padx=(10, 0))
        ttk.Button(hhead, text="Open the folder", command=self.open_root).pack(side="right")

        cols = ("day", "site", "creator", "title", "size")
        self.tree = ttk.Treeview(self.hist_frame, columns=cols, show="headings", height=8, selectmode="browse")
        for c, label, w, stretch in (("day", "Date", 100, False), ("site", "Site", 90, False),
                                     ("creator", "Creator", 170, False), ("title", "Title", 420, True),
                                     ("size", "Size", 80, False)):
            self.tree.heading(c, text=label, anchor="w")
            self.tree.column(c, width=w, stretch=stretch, anchor="w")
        bar = ttk.Scrollbar(self.hist_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        actions = ttk.Frame(self.hist_frame, style="Page.TFrame")
        actions.pack(side="bottom", fill="x", pady=(8, 0))
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True, pady=(6, 0))
        self.tree.bind("<Double-1>", lambda e: self.play_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._selection_changed())
        self.act_btns = [
            ttk.Button(actions, text="Make clips", command=self.make_clips),
            ttk.Button(actions, text="Open in Clip Editor", command=self.open_in_editor),
            ttk.Button(actions, text="Play", command=self.play_selected),
            ttk.Button(actions, text="Show in folder", command=self.show_selected_folder),
        ]
        for i, b in enumerate(self.act_btns):
            b.pack(side="left", padx=(0 if i == 0 else 6, 0))
        self.forget_btn = ttk.Button(actions, text="Remove from list", command=self.forget_selected)
        self.forget_btn.pack(side="right")
        self.entries: dict[str, H.Entry] = {}
        self._selection_changed()

    # ------------------------------------------------------------------ events from threads
    def _post(self, kind, *payload):
        self.events.put((kind, payload))

    def _drain(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                getattr(self, "_on_" + kind)(*payload)
        except queue.Empty:
            pass
        self.root.after(100, self._drain)

    def set_status(self, text: str, color: str | None = None):
        self.status_var.set(text)
        ttk.Style(self.root).configure("Status.TLabel", foreground=color or COLORS["text"])

    # ------------------------------------------------------------------ look up
    def paste_and_look_up(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return
        self.link_var.set(text.strip().splitlines()[0] if text.strip() else "")
        self.look_up()

    def look_up(self):
        url = self.link_var.get().strip()
        if not url:
            self.set_status("Paste a video link first.", COLORS["bad"])
            return
        if not SITES.looks_like_link(url):
            self.set_status("That doesn't look like a link. It should start with https://", COLORS["bad"])
            return
        self._probe_token += 1
        token = self._probe_token
        site = SITES.site_for_url(url)
        self.set_status(f"Reading the {site.label} page…")
        self.look_btn.configure(state="disabled")
        browser = str(self.data.get("cookies_browser") or "")

        def work():
            try:
                p = self.probe_fn(url, browser)
            except PR.ProbeError as e:
                self._post("probe_failed", token, str(e))
                return
            except Exception as e:  # noqa: BLE001
                self._post("probe_failed", token, PR.describe_error(e, site))
                return
            image = self._fetch_thumb(p.thumbnail)
            self._post("probed", token, p, image)

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _fetch_thumb(url: str):
        if not url or not url.startswith(("http://", "https://")):
            return None
        try:
            from PIL import Image
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as r:
                data = r.read(5_000_000)
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail(THUMB_SIZE)
            return img
        except Exception:  # noqa: BLE001  (no cover is fine)
            return None

    def _on_probe_failed(self, token, message):
        if token != self._probe_token:
            return
        self.look_btn.configure(state="normal")
        self.set_status(message, COLORS["bad"])

    def _on_probed(self, token, p: PR.Probe, image):
        if token != self._probe_token:
            return
        self.look_btn.configure(state="normal")
        self.show_card(p, image)

    def show_card(self, p: PR.Probe, image=None):
        self.card = p
        if image is not None:
            try:
                from PIL import ImageTk
                self._thumb_img = ImageTk.PhotoImage(image)
                self.thumb.configure(image=self._thumb_img, width=image.width, height=image.height, text="")
            except Exception:  # noqa: BLE001
                self._thumb_img = None
        else:
            self._thumb_img = None
            self.thumb.configure(image="", text="No cover", width=THUMB_SIZE[0] // 8, height=THUMB_SIZE[1] // 17)
        self.card_frame.pack(fill="x", pady=(0, 6), before=self.hist_frame)
        self.title_var.set(p.title)
        if p.is_list:
            n = len(p.entries)
            self.meta_var.set(f"{p.site.label}  ·  a list of {n} video{'s' if n != 1 else ''}")
            self.signin_var.set("Playlists and channels, with filters like 'last 7 days' or 'over 1M views', "
                                "come in the next update. For now, open one video and paste its link.")
            self.quality_box.configure(values=[])
            self.quality_var.set("")
            self.download_btn.configure(state="disabled")
            self.cost_var.set("")
            self.folder_var.set("")
            self.dupe_row.grid_forget()
            self.set_status("")
            return
        bits = [p.site.label, p.creator, fmt_duration(p.duration), fmt_views(p.views), p.upload_day]
        self.meta_var.set("  ·  ".join(b for b in bits if b))
        signin = SITES.SIGNIN_WORDS.get(p.site.signin, "")
        self.signin_var.set(f"{signin}. {p.site.note}".strip() if p.site.note else signin)
        price = float(self.data.get("price_per_gb") or 0)
        self._labels = {choice_label(c, p.sizes.get(c.key), price): c.key for c in F.CHOICES}
        self.quality_box.configure(values=list(self._labels))
        want = str(self.data.get("quality") or F.DEFAULT)
        for label, key in self._labels.items():
            if key == want:
                self.quality_var.set(label)
                break
        has_subs = p.subtitle_langs or p.auto_subtitle_langs
        if p.subtitle_langs:
            self.subs_info.set("The creator's subtitles: " + ", ".join(p.subtitle_langs[:8]))
        elif p.auto_subtitle_langs:
            self.subs_info.set("Automatic subtitles available")
        else:
            self.subs_info.set("No subtitles on this video (Clipping Studio makes its own with Whisper)")
        self.subs_check.configure(state="normal" if has_subs else "disabled")
        self.wm_check.configure(state="normal" if (p.has_watermark_choice or p.site.key == "tiktok") else "disabled")
        self.download_btn.configure(state="disabled" if self.busy else "normal")
        self._quality_changed()
        self._check_duplicate()
        self.set_status("")

    def selected_quality(self) -> str:
        return getattr(self, "_labels", {}).get(self.quality_var.get(), str(self.data.get("quality") or F.DEFAULT))

    def _quality_changed(self):
        if not self.card or self.card.is_list:
            return
        key = self.selected_quality()
        size = (self.card.sizes.get(key) or {}).get("bytes")
        price = float(self.data.get("price_per_gb") or 0)
        cost = F.cost_ksh(size, price)
        if not size:
            self.cost_var.set("Size: unknown until it downloads.")
        elif cost is None:
            self.cost_var.set(f"About {F.human_size(size)}. Set your data price in Settings to see the cost in KSh.")
        else:
            self.cost_var.set(f"About {F.human_size(size)}, roughly KSh {cost:,.0f} at your data price.")
        audio = bool(F.choice(key).audio)
        self.subs_check.configure(state="disabled" if audio else
                                  ("normal" if (self.card.subtitle_langs or self.card.auto_subtitle_langs) else "disabled"))
        site_label = self.card.site.label
        from clipping.downloader import paths
        stem = paths.target_stem(DS.root_folder(self.data), site_label, self.card.info)
        self.folder_var.set(f"Saves to: {os.path.dirname(stem)}")

    def _check_duplicate(self):
        self._existing = None
        if not self.card:
            return
        rows = H.find(self.card.site.key, self.card.video_id)
        done = [r for r in rows if r.kind == "download"]
        if done:
            r = done[0]
            self._existing = r
            if r.exists:
                self.dupe_var.set(f"Already downloaded on {r.day} ({F.choice(r.quality).label}). "
                                  "Download again only if you want another copy.")
                self.dupe_open_btn.configure(state="normal")
            else:
                self.dupe_var.set(f"Downloaded on {r.day}, but that file is gone. Downloading again is fine.")
                self.dupe_open_btn.configure(state="disabled")
        elif rows:
            self.dupe_var.set("This video is in your YouTube tracker list (used before for clipping).")
            self.dupe_open_btn.configure(state="disabled")
        else:
            self.dupe_row.grid_forget()
            return
        self.dupe_row.grid(row=6, column=1, columnspan=3, sticky="w", pady=(6, 0))

    def _show_existing(self):
        r = getattr(self, "_existing", None)
        if r and r.exists:
            self.select_entry(r.id)

    # ------------------------------------------------------------------ download
    def start_download(self):
        p = self.card
        if not p or p.is_list or self.busy:
            return
        r = getattr(self, "_existing", None)
        if r is not None and r.exists and not messagebox.askyesno(
                APP_NAME, f"You downloaded this video on {r.day}.\n\nDownload another copy?", parent=self.root):
            return
        self.data["quality"] = self.selected_quality()
        self.data["subtitles"] = bool(self.subs_var.get())
        self.data["sub_langs"] = self.langs_var.get().strip() or "en"
        self.data["no_watermark"] = bool(self.wm_var.get())
        DS.save(self.data, self.settings_file)
        req = DL.Request(
            url=p.url, quality=self.data["quality"], root=DS.root_folder(self.data),
            subtitles=self.data["subtitles"], sub_langs=self.data["sub_langs"],
            auto_subs=bool(self.data.get("auto_subs", True)), no_watermark=self.data["no_watermark"],
            cookies_browser=str(self.data.get("cookies_browser") or ""),
            speed_limit=str(self.data.get("speed_limit") or ""), info=p.info)
        self.cancel = threading.Event()
        self.busy = True
        self.download_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal")
        self.progress.configure(value=0)
        self.prog_var.set("Starting…")
        self.prog_frame.pack(fill="x", pady=(0, 6), before=self.hist_frame)
        self.set_status(f"Downloading “{p.title}”…")
        cancel = self.cancel

        def work():
            try:
                res = self.download_fn(req, progress=lambda d: self._post("progress", d), cancel=cancel)
            except DL.Cancelled:
                self._post("download_done", None, "Stopped. Press Download again to carry on from where it stopped.")
                return
            except DL.DownloadError as e:
                self._post("download_done", None, str(e))
                return
            except Exception as e:  # noqa: BLE001
                self._post("download_done", None, PR.describe_error(e, p.site))
                return
            self._post("download_done", res, "")

        threading.Thread(target=work, daemon=True).start()

    def stop_download(self):
        if self.cancel is not None:
            self.cancel.set()
            self.prog_var.set("Stopping…")

    def _on_progress(self, d: dict):
        done, total = d.get("done") or 0, d.get("total") or 0
        if d.get("stage") == "finished":
            self.progress.configure(value=100)
            self.prog_var.set("Joining sound and picture, saving the cover…")
            return
        if total:
            self.progress.configure(value=min(100, done * 100 / total))
        parts = [f"{F.human_size(done)} of {F.human_size(total)}" if total else F.human_size(done)]
        if d.get("speed"):
            parts.append(f"{d['speed'] / 1024 ** 2:.1f} MB/s")
        eta = d.get("eta")
        if eta:
            parts.append(f"{int(eta) // 60} min {int(eta) % 60} s left" if eta >= 60 else f"{int(eta)} s left")
        self.prog_var.set("  ·  ".join(parts))

    def _on_download_done(self, res: DL.Result | None, message: str):
        self.busy = False
        self.cancel = None
        self.cancel_btn.configure(state="disabled")
        self.download_btn.configure(state="normal" if self.card and not self.card.is_list else "disabled")
        if res is None:
            self.prog_frame.pack_forget()
            self.set_status(message, COLORS["bad"] if not message.startswith("Stopped") else COLORS["text"])
            return
        self.prog_frame.pack_forget()
        self.set_status(f"Saved: {res.path}", COLORS["ok"])
        self.refresh_history()
        self.select_entry(res.entry.id)
        self._check_duplicate()

    # ------------------------------------------------------------------ history
    def refresh_history(self):
        self.tree.delete(*self.tree.get_children())
        self.entries = {}
        total = 0
        for e in H.recent(500):
            iid = str(e.id)
            self.entries[iid] = e
            site = next((s.label for s in SITES.SITES if s.key == e.site), e.site)
            title = e.title if e.exists else f"{e.title}  (file gone)"
            self.tree.insert("", "end", iid=iid, values=(e.day, site, e.creator, title, F.human_size(e.bytes)))
            if e.exists:
                total += e.bytes or 0
        n = len(self.entries)
        self.space_var.set(f"{n} video{'s' if n != 1 else ''}, {F.human_size(total)} on disk" if n else
                           "Nothing downloaded yet")
        self._selection_changed()

    def select_entry(self, entry_id: int):
        iid = str(entry_id)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
            self._selection_changed()

    def selected(self) -> H.Entry | None:
        sel = self.tree.selection()
        return self.entries.get(sel[0]) if sel else None

    def _selection_changed(self):
        e = self.selected()
        ok = e is not None and e.exists
        is_video = ok and e.path.lower().endswith(DL.VIDEO_EXTS)
        for b, needs_video in zip(self.act_btns, (True, True, False, False)):
            b.configure(state="normal" if (is_video if needs_video else ok) else "disabled")
        self.forget_btn.configure(state="normal" if e else "disabled")

    def make_clips(self):
        e = self.selected()
        if e and e.exists:
            self.launch_fn("clipping_studio.py", "--add", e.path)
            self.set_status("Opening Clipping Studio with this video…")

    def open_in_editor(self):
        e = self.selected()
        if e and e.exists:
            self.launch_fn("clip_editor.py", "--video", e.path)
            self.set_status("Opening Clip Editor with this video…")

    def play_selected(self):
        e = self.selected()
        if e and e.exists:
            self.open_fn(e.path)

    def show_selected_folder(self):
        e = self.selected()
        if e and e.exists:
            self.open_fn(os.path.dirname(e.path))

    def open_root(self):
        root = DS.root_folder(self.data)
        os.makedirs(root, exist_ok=True)
        self.open_fn(root)

    def forget_selected(self):
        e = self.selected()
        if not e:
            return
        if messagebox.askyesno(APP_NAME, "Remove this video from the list?\n\nThe file itself is not deleted.",
                               parent=self.root):
            H.forget(e.id)
            self.refresh_history()

    # ------------------------------------------------------------------ settings
    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Downloader settings")
        win.transient(self.root)
        win.configure(background=COLORS["bg"])
        body = ttk.Frame(win, style="Card.TFrame", padding=14)
        body.pack(fill="both", expand=True, padx=10, pady=10)
        body.columnconfigure(1, weight=1)
        v_root = tk.StringVar(value=str(self.data.get("root") or ""))
        v_price = tk.StringVar(value=str(self.data.get("price_per_gb") or ""))
        v_browser = tk.StringVar(value=str(self.data.get("cookies_browser") or ""))
        v_speed = tk.StringVar(value=str(self.data.get("speed_limit") or ""))
        v_auto = tk.BooleanVar(value=bool(self.data.get("auto_subs", True)))

        def row(r, label, widget, help_text=""):
            ttk.Label(body, text=label, style="Card.TLabel").grid(row=r * 2, column=0, sticky="w", pady=(8, 0))
            widget.grid(row=r * 2, column=1, sticky="we", padx=(10, 0), pady=(8, 0))
            if help_text:
                ttk.Label(body, text=help_text, style="Help.TLabel", wraplength=460, justify="left").grid(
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
        row(2, "Sign in with cookies from", ttk.Combobox(body, textvariable=v_browser, values=BROWSERS,
                                                         state="readonly", width=14),
            "For Instagram, X and videos that need you logged in: pick the browser where you are logged in. "
            "Firefox works best on Ubuntu. Your cookies stay on this computer.")
        row(3, "Speed limit", ttk.Entry(body, textvariable=v_speed, width=10),
            "For example 1M for 1 MB/s, or 500K. Empty means as fast as the internet allows.")
        row(4, "", ttk.Checkbutton(body, text="Use automatic subtitles when the creator made none",
                                   variable=v_auto, style="Card.TCheckbutton"))

        def save():
            price_text = v_price.get().strip().replace(",", "")
            try:
                price = float(price_text) if price_text else 0.0
                if price < 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning(APP_NAME, "The data price should be a number, like 100.", parent=win)
                return
            if v_speed.get().strip() and PR.parse_speed(v_speed.get()) is None:
                messagebox.showwarning(APP_NAME, "The speed limit should look like 1M or 500K.", parent=win)
                return
            self.data.update({"root": v_root.get().strip() or DS.DEFAULTS["root"], "price_per_gb": price,
                              "cookies_browser": v_browser.get().strip(), "speed_limit": v_speed.get().strip(),
                              "auto_subs": bool(v_auto.get())})
            DS.save(self.data, self.settings_file)
            win.destroy()
            if self.card is not None:
                self.show_card(self.card, None if self._thumb_img is None else None)
            self.set_status("Settings saved.", COLORS["ok"])

        btns = ttk.Frame(body, style="Card.TFrame")
        btns.grid(row=20, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(btns, text="Save", command=save).pack(side="right", padx=(0, 6))
        self.settings_win = win
        return win


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="clipping_downloader.py", description=APP_NAME)
    parser.add_argument("link", nargs="?", help="a link to look up straight away")
    args = parser.parse_args(argv)
    os.chdir(REPO_DIR)
    root = tk.Tk(className="ClippingDownloader")
    icon = os.path.join(REPO_DIR, "assets", "app", "downloader.png")
    if os.path.exists(icon):
        try:
            root.iconphoto(True, tk.PhotoImage(file=icon))
        except tk.TclError:
            pass
    app = DownloaderApp(root)
    if args.link:
        app.link_var.set(args.link)
        root.after(200, app.look_up)
    root.mainloop()


if __name__ == "__main__":
    main()
