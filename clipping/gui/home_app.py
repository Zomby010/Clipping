"""
clipping.gui.home_app — Clipping Home: one window to start everything.

Three big tiles open the Downloader, Clipping Studio ("Make clips") and the Clip
Editor ("Edit and post"). Below them, "Waiting for you" counts what needs you
(downloads in the queue, today's edits, videos not posted yet), and "Latest
downloads" sends a video straight to Make clips or Edit.

The look (light or dark, and the channel colour) is chosen here and kept for
every app (see clipping.ui.theme).

Run:  python clipping_home.py
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import subprocess
import sys
import threading

import tkinter as tk
from tkinter import ttk

from clipping.ui import theme

APP_NAME = "Clipping"
REPO_DIR = theme.REPO_DIR
COLORS = theme.palette()
ALL_CHANNELS = "All channels"
REFRESH_MS = 30_000

TILES = (
    ("download", "Download", "Get videos from YouTube, TikTok, Instagram and more, into your own folder.",
     "Start downloading", "clipping_downloader.py"),
    ("clips", "Make clips", "Find the best moments in a long video and cut them into Shorts.",
     "Find clips", "clipping_studio.py"),
    ("edit", "Edit and post", "Pick moments, frame them, add a voice-over and export ready to post.",
     "Open the editor", "clip_editor.py"),
)


# ================================================================ what is waiting
def _editor_folders() -> dict:
    """The Clip Editor's folders (its own settings win), without loading the editor."""
    from clipping.editor import project as P
    try:
        with open(os.path.join(REPO_DIR, "clip_editor_settings.json"), encoding="utf-8") as f:
            s = json.load(f)
        s = s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        s = {}
    return {"my_edits": s.get("edits_root") or P.default_edits_root(REPO_DIR),
            "ready_to_post": s.get("ready_root") or P.default_ready_root(REPO_DIR)}


def summary(folders: dict | None = None, recent_limit: int = 5) -> dict:
    """Counts for the "Waiting for you" panel and the latest downloads. Never raises:
    a part that can't be read shows as 0 / empty."""
    out = {"queue_waiting": 0, "queue_failed": 0, "edits_today": 0, "ready_waiting": 0, "recent": [],
           "jobs_now": 0, "jobs_tonight": 0, "jobs_running": 0, "report": None}
    try:                                       # upgrade phase 6: the job list and the morning report
        from clipping.jobs import store as JS, tonight as JT
        c = JS.counts()
        out.update(jobs_now=c["now"], jobs_tonight=c["tonight"], jobs_running=c["running"])
        rep = JT.latest_report()
        out["report"] = JT.summary_line(rep[1]) if rep else None
    except Exception:
        pass
    try:
        from clipping.downloader import history as H
        conn = H.connect()
        try:
            have = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='queue'").fetchone()
            if have:
                for status, n in conn.execute("SELECT status, COUNT(*) FROM queue GROUP BY status"):
                    if status in ("waiting", "downloading", "paused"):
                        out["queue_waiting"] += n
                    elif status == "failed":
                        out["queue_failed"] += n
        finally:
            conn.close()
        out["recent"] = [e for e in H.recent(50) if e.exists][:recent_limit]
    except Exception:
        pass
    try:
        folders = folders or _editor_folders()
    except Exception:
        return out
    try:
        from clipping.editor import batch
        out["edits_today"] = len(batch.todays_edits(folders["my_edits"]))
        out["ready_waiting"] = sum(1 for r in batch.load_manifest(folders["ready_to_post"])
                                   if not batch.is_uploaded(r))
    except Exception:
        pass
    return out


def greeting(now: _dt.datetime | None = None) -> str:
    h = (now or _dt.datetime.now()).hour
    return "Good morning" if 5 <= h < 12 else "Good afternoon" if 12 <= h < 17 else "Good evening"


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def launch(script: str, *args: str) -> None:
    """Start one of the apps as its own window."""
    subprocess.Popen([sys.executable, os.path.join(REPO_DIR, script), *args], cwd=REPO_DIR,
                     start_new_session=(os.name == "posix"))


def open_path(path: str) -> None:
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


# ================================================================ the window
class HomeApp:
    APP_NAME = APP_NAME
    COLORS = COLORS

    def __init__(self, root: tk.Tk, launch_fn=None, open_fn=None, summary_fn=None, now_fn=None, fetch_enabled=None):
        self.root = root
        self.launch = launch_fn or launch
        self.open_path = open_fn or open_path
        self.summary_fn = summary_fn or summary
        self.now_fn = now_fn or _dt.datetime.now
        self.fetch_enabled = (summary_fn is None) if fetch_enabled is None else fetch_enabled   # not in tests
        self.look = theme.load()
        self._refresh_job = None
        root.title(APP_NAME)
        root.geometry("1000x620")
        root.minsize(820, 580)
        self.build()
        root.after(1500, self._morning_fetch)
        root.after(2500, self._morning_trends)
        root.bind("<FocusIn>", self._on_focus, add="+")

    # ------------------------------------------------------------------ look
    def _style(self):
        theme.use(COLORS, self.look["mode"], self.look["channel"])
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        base = theme.ui_font(self.root)
        self.base_font = base
        self.root.option_add("*TCombobox*Listbox.font", base)
        theme.style_base(self.root, st, base, COLORS)
        st.configure("Page.TFrame", background=COLORS["bg"])
        st.configure("Page.TCheckbutton", background=COLORS["bg"])
        st.map("Page.TCheckbutton", background=[("active", COLORS["bg"])])
        st.configure("Card.TFrame", background=COLORS["card"])
        st.configure("Card.TLabel", background=COLORS["card"])
        st.configure("Help.TLabel", background=COLORS["card"], foreground=COLORS["muted"])
        st.configure("CardTitle.TLabel", background=COLORS["card"], font=(base[0], base[1] + 2, "bold"))
        st.configure("Count.TLabel", background=COLORS["card"], foreground=COLORS["accent_fg"],
                     font=(base[0], base[1] + 6, "bold"))
        st.configure("Title.TLabel", background=COLORS["bg"], font=(base[0], base[1] + 9, "bold"))
        st.configure("Sub.TLabel", background=COLORS["bg"], foreground=COLORS["muted"])
        st.configure("Head.TLabel", background=COLORS["bg"], font=(base[0], base[1] + 2, "bold"))
        theme.accent_button(st, "Start.TButton", base, COLORS, padding=(20, 10), size_up=1)
        st.configure("TButton", padding=(14, 8))

    # ------------------------------------------------------------------ layout
    def build(self):
        for child in self.root.winfo_children():
            child.destroy()
        self._style()
        theme.accent_strip(self.root, COLORS, height=6)
        page = ttk.Frame(self.root, style="Page.TFrame", padding=(22, 16))
        page.pack(fill="both", expand=True)
        self.page = page

        head = ttk.Frame(page, style="Page.TFrame")
        head.pack(fill="x")
        left = ttk.Frame(head, style="Page.TFrame")
        left.pack(side="left")
        ttk.Label(left, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        self.hello_var = tk.StringVar(value=self._hello())
        ttk.Label(left, textvariable=self.hello_var, style="Sub.TLabel").pack(anchor="w")
        find = ttk.Frame(left, style="Page.TFrame")          # upgrade phase 11: find a line in any video
        find.pack(anchor="w", pady=(6, 0))
        self.find_var = tk.StringVar()
        self.find_entry = ttk.Entry(find, textvariable=self.find_var, width=30)
        self.find_entry.pack(side="left")
        self.find_entry.bind("<Return>", lambda e: self.open_find())
        ttk.Button(find, text="Find a line", width=0, command=self.open_find).pack(side="left", padx=(6, 0))

        look = ttk.Frame(head, style="Page.TFrame")
        look.pack(side="right", anchor="n")
        ttk.Label(look, text="Channel colour", style="Sub.TLabel").grid(row=0, column=0, sticky="e", padx=(0, 6))
        self.channel_var = tk.StringVar(value=self.look["channel"] or ALL_CHANNELS)
        self.channel_box = ttk.Combobox(look, textvariable=self.channel_var, state="readonly", width=14,
                                        values=[ALL_CHANNELS, *theme.CHANNEL_NAMES])
        self.channel_box.grid(row=0, column=1, sticky="w")
        self.channel_box.bind("<<ComboboxSelected>>", lambda e: self.set_look(channel=self.channel_var.get()))
        self.dark_var = tk.BooleanVar(value=self.look["mode"] == "dark")
        ttk.Checkbutton(look, text="Dark look", variable=self.dark_var, style="Page.TCheckbutton",
                        command=lambda: self.set_look(mode="dark" if self.dark_var.get() else "light")
                        ).grid(row=0, column=2, sticky="w", padx=(14, 0))
        ttk.Button(look, text="Jobs…", width=0, command=self.open_jobs).grid(row=0, column=3, sticky="w",
                                                                            padx=(14, 0))   # upgrade phase 6
        self.look_note = tk.StringVar()
        ttk.Label(look, textvariable=self.look_note, style="Sub.TLabel").grid(row=1, column=0, columnspan=4,
                                                                              sticky="e", pady=(4, 0))

        tiles = ttk.Frame(page, style="Page.TFrame")
        tiles.pack(fill="x", pady=(14, 10))
        self.tile_buttons = {}
        for i, (key, title, text, button, script) in enumerate(TILES):
            tiles.columnconfigure(i, weight=1, uniform="tile")
            self._tile(tiles, i, key, title, text, button, script)

        self._plan_card(page)

        lower = ttk.Frame(page, style="Page.TFrame")
        lower.pack(fill="both", expand=True)
        lower.columnconfigure(0, weight=1, uniform="low")
        lower.columnconfigure(1, weight=1, uniform="low")
        ttk.Label(lower, text="Waiting for you", style="Head.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 6))
        ttk.Label(lower, text="Latest downloads", style="Head.TLabel").grid(row=0, column=1, sticky="w",
                                                                           padx=(14, 0), pady=(0, 6))
        self.waiting_box = ttk.Frame(lower, style="Card.TFrame", padding=14)
        self.waiting_box.grid(row=1, column=0, sticky="new")
        self.recent_box = ttk.Frame(lower, style="Card.TFrame", padding=14)
        self.recent_box.grid(row=1, column=1, sticky="new", padx=(14, 0))
        self.refresh()

    def _tile(self, parent, col, key, title, text, button, script):
        card = tk.Frame(parent, background=COLORS["card"], highlightthickness=1,
                        highlightbackground=COLORS["border"], cursor="hand2")
        card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 7, 0 if col == 2 else 7))
        tk.Frame(card, height=5, background=COLORS["accent"]).pack(fill="x")
        inner = ttk.Frame(card, style="Card.TFrame", padding=(16, 14))
        inner.pack(fill="both", expand=True)
        ttk.Label(inner, text=title, style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(inner, text=text, style="Help.TLabel", wraplength=260, justify="left").pack(anchor="w",
                                                                                            pady=(4, 12))
        btn = ttk.Button(inner, text=button, style="Start.TButton", command=lambda: self.launch(script))
        btn.pack(anchor="w")
        self.tile_buttons[key] = btn

        def enter(_e):
            card.configure(highlightbackground=COLORS["accent"])

        def leave(_e):
            card.configure(highlightbackground=COLORS["border"])

        card.bind("<Enter>", enter)
        card.bind("<Leave>", leave)
        for w in (card, inner, *inner.winfo_children()):
            if not isinstance(w, ttk.Button):
                w.bind("<Button-1>", lambda e: self.launch(script))

    def _plan_card(self, parent):
        """Upgrade phase 9: a slim card that opens Today's plan."""
        card = tk.Frame(parent, background=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        card.pack(fill="x", pady=(0, 14))
        tk.Frame(card, width=5, background=COLORS["accent"]).pack(side="left", fill="y")
        inner = ttk.Frame(card, style="Card.TFrame", padding=(14, 10))
        inner.pack(fill="x", expand=True)
        words = ttk.Frame(inner, style="Card.TFrame")
        words.pack(side="left")
        ttk.Label(words, text="Today's plan", style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(words, text="The day's posts for each channel, checked and scheduled in one place.",
                  style="Help.TLabel").pack(anchor="w")
        self.plan_button = ttk.Button(inner, text="Open the plan", style="Start.TButton", command=self.open_plan)
        self.plan_button.pack(side="right")
        self.earn_button = ttk.Button(inner, text="Earnings", command=self.open_earnings)   # upgrade phase 10
        self.earn_button.pack(side="right", padx=(0, 8))
        self.trends_button = ttk.Button(inner, text="Trends", command=self.open_trends)     # upgrade phase 11
        self.trends_button.pack(side="right", padx=(0, 8))
        self.phone_button = ttk.Button(inner, text="Phone", command=self.open_phone)        # upgrade phase 12
        self.phone_button.pack(side="right", padx=(0, 8))

    def open_plan(self):
        from clipping.plan import gui as PG
        self.plan_window = PG.PlanWindow(self.root, self.base_font)
        return self.plan_window

    def open_phone(self):
        from clipping.companion import gui as PG, server
        if getattr(self, "companion", None) is None:
            self.companion = server.Companion()
            self.root.bind("<Destroy>", lambda e: self.companion.stop() if e.widget is self.root else None, add="+")
        self.phone_window = PG.PhoneWindow(self.root, self.base_font, self.companion)
        return self.phone_window

    def open_trends(self):
        from clipping.trends import gui as TG
        self.trends_window = TG.TrendsWindow(self.root, self.base_font)
        return self.trends_window

    def open_find(self):
        from clipping.transcripts import gui as XG
        self.find_window = XG.SearchWindow(self.root, self.base_font, query=self.find_var.get().strip())
        return self.find_window

    def _morning_trends(self):
        """Upgrade phase 11: the first time Home opens after 6 AM Nairobi time, make today's trend list
        in the background (needs YOUTUBE_API_KEY; without it nothing happens)."""
        if getattr(self, "_trending", False) or not self.fetch_enabled:
            return
        try:
            from clipping.trends import build, store, youtube_popular
            if not youtube_popular.api_key() or not store.is_due():
                return
        except Exception:
            return
        self._trending = True

        def work():
            try:
                build.build()
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def open_earnings(self):
        from clipping.analytics import gui as AG
        self.earnings_window = AG.EarningsWindow(self.root, self.base_font)
        return self.earnings_window

    def _morning_fetch(self):
        """Upgrade phase 10: when the last fetch is over 20 hours old, fetch earnings in the background.
        Quiet: no sign-in or no internet just means nothing is fetched."""
        if getattr(self, "_fetching", False) or not self.fetch_enabled:
            return
        try:
            from clipping.analytics import youtube as YT
            if not YT.is_due():
                return
        except Exception:
            return
        self._fetching = True

        def work():
            try:
                from clipping.analytics import titles
                YT.fetch_all()
                titles.check_due()
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def open_jobs(self):
        from clipping.gui import jobs_window as JW
        self.jobs_window = JW.JobsWindow(self.root, self.base_font)
        return self.jobs_window

    def _hello(self) -> str:
        now = self.now_fn()
        return f"{greeting(now)}. {now.strftime('%A %d %B')}. What are we making today?"

    # ------------------------------------------------------------------ look choice
    def set_look(self, mode: str | None = None, channel: str | None = None):
        if mode is not None:
            self.look["mode"] = mode
        if channel is not None:
            self.look["channel"] = "" if channel == ALL_CHANNELS else channel
        theme.save(self.look)
        self.build()
        self.look_note.set("Saved. Windows open now change the next time you open them.")

    # ------------------------------------------------------------------ the panels
    def _on_focus(self, event):
        if event.widget is self.root:
            self.refresh()

    def refresh(self):
        if self._refresh_job is not None:
            try:
                self.root.after_cancel(self._refresh_job)
            except tk.TclError:
                pass
        self.data = self.summary_fn()
        self.hello_var.set(self._hello())
        self._fill_waiting()
        self._fill_recent()
        self._refresh_job = self.root.after(REFRESH_MS, self.refresh)

    def _row(self, parent, count: int, text: str, button: str, command):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=4)
        ttk.Label(row, text=str(count), style="Count.TLabel", width=2, anchor="e").pack(side="left")
        ttk.Label(row, text=text, style="Card.TLabel").pack(side="left", padx=(10, 0))
        ttk.Button(row, text=button, width=0, command=command).pack(side="right")
        return row

    def _fill_waiting(self):
        box = self.waiting_box
        for child in box.winfo_children():
            child.destroy()
        d = self.data
        self.waiting_lines = []
        if d.get("report"):                        # upgrade phase 6: what the night did
            self._row(box, "☾", d["report"], "See the report", lambda: self.open_jobs().show_report())
            self.waiting_lines.append(d["report"])
        jobs = d.get("jobs_now", 0) + d.get("jobs_tonight", 0) + d.get("jobs_running", 0)
        if jobs:
            parts = [f"{d['jobs_running']} running"] if d.get("jobs_running") else []
            if d.get("jobs_now"):
                parts.append(f"{d['jobs_now']} waiting")
            if d.get("jobs_tonight"):
                parts.append(f"{d['jobs_tonight']} for tonight")
            text = plural(jobs, "job") + ": " + ", ".join(parts)
            self._row(box, jobs, text, "Open Jobs", self.open_jobs)
            self.waiting_lines.append(text)
        if d["queue_waiting"] or d["queue_failed"]:
            text = plural(d["queue_waiting"], "download") + " in the queue"
            if d["queue_failed"]:
                text += f", {d['queue_failed']} failed"
            self._row(box, d["queue_waiting"] + d["queue_failed"], text, "Open Downloader",
                      lambda: self.launch("clipping_downloader.py"))
            self.waiting_lines.append(text)
        if d["edits_today"]:
            text = plural(d["edits_today"], "edit") + " made today"
            self._row(box, d["edits_today"], text, "Open Clip Editor", lambda: self.launch("clip_editor.py"))
            self.waiting_lines.append(text)
        if d["ready_waiting"]:
            text = plural(d["ready_waiting"], "video") + " ready, not posted yet"
            ready = _safe_ready_folder()
            self._row(box, d["ready_waiting"], text, "Open folder", lambda: self.open_path(ready))
            self.waiting_lines.append(text)
        if not self.waiting_lines:
            ttk.Label(box, text="Nothing is waiting. Download a video or open Make clips to start.",
                      style="Help.TLabel", wraplength=380, justify="left").pack(anchor="w")

    def _fill_recent(self):
        box = self.recent_box
        for child in box.winfo_children():
            child.destroy()
        self.recent_rows = []
        entries = self.data.get("recent") or []
        if not entries:
            ttk.Label(box, text="Videos you download show up here, ready to send to Make clips or Edit.",
                      style="Help.TLabel", wraplength=380, justify="left").pack(anchor="w")
            return
        for e in entries:
            row = ttk.Frame(box, style="Card.TFrame")
            row.pack(fill="x", pady=3)
            words = ttk.Frame(row, style="Card.TFrame")
            words.pack(side="left", fill="x", expand=True)
            title = e.title or os.path.basename(e.path)
            ttk.Label(words, text=title if len(title) <= 40 else title[:39] + "…", style="Card.TLabel").pack(anchor="w")
            ttk.Label(words, text=" · ".join(x for x in (e.creator, e.day) if x), style="Help.TLabel").pack(anchor="w")
            ttk.Button(row, text="Edit", width=0, command=lambda p=e.path: self.launch("clip_editor.py", "--video", p)
                       ).pack(side="right")
            ttk.Button(row, text="Make clips", width=0, command=lambda p=e.path: self.launch("clipping_studio.py", "--add", p)
                       ).pack(side="right", padx=(0, 6))
            self.recent_rows.append(e.path)


def _safe_ready_folder() -> str:
    try:
        return _editor_folders()["ready_to_post"]
    except Exception:
        return REPO_DIR


def main(argv=None):
    import argparse
    argparse.ArgumentParser(prog="clipping_home.py", description="Clipping Home").parse_args(argv)
    os.chdir(REPO_DIR)
    root = tk.Tk(className="ClippingHome")
    icon = os.path.join(REPO_DIR, "assets", "app", "home.png")
    if os.path.exists(icon):
        try:
            root.iconphoto(True, tk.PhotoImage(file=icon))
        except tk.TclError:
            pass
    HomeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
