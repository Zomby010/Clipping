"""
clipping.trends.gui — the Trends screen (upgrade phase 11), opened from Home.

Claude's top 10 to clip today (with the channel, why and the moment to look for), then everything popular in
Kenya, Nigeria and South Africa and new videos from the sources you follow. Each row: Download (adds it to the
Downloader's queue), Skip, and "Already used" when the Downloader's history has it.
"""

from __future__ import annotations

import os
import threading
import tkinter as tk
from datetime import datetime, timezone
from tkinter import ttk

from clipping.downloader import history
from clipping.trends import build, store, youtube_popular
from clipping.ui.theme import CURRENT as COLORS

THUMB = (96, 54)


def age_text(published: str, now: datetime | None = None) -> str:
    try:
        when = datetime.fromisoformat(published.replace("Z", "+00:00")) if "T" in published else \
            datetime.fromisoformat(published).replace(tzinfo=timezone.utc)
    except ValueError:
        return ""
    h = ((now or datetime.now(timezone.utc)) - when).total_seconds() / 3600
    return f"{int(h)} h ago" if h < 48 else f"{int(h // 24)} days ago"


def views_text(n: int) -> str:
    return f"{n / 1e6:.1f}M views" if n >= 1e6 else f"{n / 1e3:.0f}K views" if n >= 1e4 else f"{n:,} views"


def used_before(video_id: str) -> bool:
    return bool(history.find("youtube", video_id))


def queue_download(video: dict, settings: dict | None = None) -> bool:
    """Add the video to the Downloader's queue. False when it is already in it."""
    from clipping.downloader import download_queue as DQ, formats, settings as DS
    cfg = settings if settings is not None else DS.load()
    q = DQ.DownloadQueue(cfg)
    if q.has_url(video["url"]):
        return False
    q.add(video["url"], str(cfg.get("quality") or formats.DEFAULT), title=video["title"])
    return True


class TrendsWindow:
    def __init__(self, root, base_font=("TkDefaultFont", 10), data=None, build_fn=None, thumb_fn=None,
                 download_fn=None, used_fn=None, threaded=True):
        self.root, self.base_font, self.threaded = root, base_font, threaded
        self.build_fn = build_fn or build.build
        self.thumb_fn = thumb_fn if thumb_fn is not None else self._fetch_thumb
        self.download_fn = download_fn or queue_download
        self.used_fn = used_fn or used_before
        self.data = data if data is not None else store.latest()
        self._images: dict = {}
        self.rows: dict = {}
        self.win = tk.Toplevel(root)
        self.win.title("Trends")
        self.win.configure(background=COLORS["bg"])
        self.win.geometry("1000x640")
        self.win.minsize(820, 520)
        st, f, C = ttk.Style(self.root), base_font, COLORS
        st.configure("Tr.TFrame", background=C["bg"])
        st.configure("TrCard.TFrame", background=C["card"])
        st.configure("TrTitle.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 6, "bold"))
        st.configure("TrSub.TLabel", background=C["bg"], foreground=C["muted"], font=f)
        st.configure("TrHead.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 2, "bold"))
        st.configure("TrCard.TLabel", background=C["card"], foreground=C["text"], font=(f[0], f[1], "bold"))
        st.configure("TrHelp.TLabel", background=C["card"], foreground=C["muted"], font=(f[0], f[1] - 1))
        page = ttk.Frame(self.win, style="Tr.TFrame", padding=12)
        page.pack(fill="both", expand=True)
        head = ttk.Frame(page, style="Tr.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Trends", style="TrTitle.TLabel").pack(side="left")
        self.refresh_btn = ttk.Button(head, text="Get today's list", command=self.refresh_list)
        self.refresh_btn.pack(side="right")
        self.note = tk.StringVar()
        ttk.Label(page, textvariable=self.note, style="TrSub.TLabel", wraplength=940, justify="left").pack(anchor="w", pady=(2, 6))
        wrap = ttk.Frame(page, style="Tr.TFrame")
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, background=COLORS["bg"], highlightthickness=0)
        bar = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = ttk.Frame(self.canvas, style="Tr.TFrame")
        self._win_id = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win_id, width=e.width))
        self.fill()

    # ------------------------------------------------------------------ rows
    def fill(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.rows.clear()
        d = self.data
        if not d:
            self.note.set("No list yet. Press Get today's list (it needs YOUTUBE_API_KEY in .env).")
            return
        notes = [f"List for {d.get('day', '')}."] + ([d["pick_note"]] if d.get("pick_note") else []) + \
                ([d["rising_note"]] if d.get("rising_note") else []) + list(d.get("problems") or [])
        if d.get("rising"):
            notes.append("Rising searches: " + ", ".join(d["rising"][:8]))
        self.note.set(" ".join(notes))
        by_id = {v["id"]: v for v in d.get("videos", [])}
        skipped = store.skipped()
        picks = [(p, by_id[p["id"]]) for p in d.get("picks", []) if p["id"] in by_id and p["id"] not in skipped]
        ttk.Label(self.body, text="Clip these today", style="TrHead.TLabel").pack(anchor="w", pady=(0, 4))
        if not picks:
            ttk.Label(self.body, text="Nothing suggested.", style="TrSub.TLabel").pack(anchor="w")
        for p, v in picks:
            self._row(v, p)
        rest = [v for v in sorted(d.get("videos", []), key=lambda v: v.get("per_hour") or 0, reverse=True)
                if v["id"] not in {p["id"] for p, _ in picks} and v["id"] not in skipped]
        ttk.Label(self.body, text="Everything else", style="TrHead.TLabel").pack(anchor="w", pady=(12, 4))
        for v in rest[:40]:
            self._row(v, None)

    def _row(self, v: dict, pick: dict | None):
        card = tk.Frame(self.body, background=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        card.pack(fill="x", pady=3)
        inner = ttk.Frame(card, style="TrCard.TFrame", padding=6)
        inner.pack(fill="x")
        pic = tk.Label(inner, background=COLORS["card"], width=12, height=3)
        pic.pack(side="left", padx=(0, 8))
        self._thumb(pic, v)
        words = ttk.Frame(inner, style="TrCard.TFrame")
        words.pack(side="left", fill="x", expand=True)
        ttk.Label(words, text=v["title"], style="TrCard.TLabel", wraplength=600, justify="left").pack(anchor="w")
        flags = " ".join(youtube_popular.REGIONS[r].split()[0] for r in v.get("regions", []))
        bits = [v.get("creator", ""), views_text(v.get("views", 0)), age_text(v.get("published", "")), flags]
        ttk.Label(words, text=" · ".join(b for b in bits if b), style="TrHelp.TLabel").pack(anchor="w")
        if pick:
            line = f"For {pick['channel'] or 'any channel'}: {pick['why']}" + (f" Look for: {pick['moment']}" if pick.get("moment") else "")
            ttk.Label(words, text=line, style="TrHelp.TLabel", wraplength=600, justify="left").pack(anchor="w")
        btns = ttk.Frame(inner, style="TrCard.TFrame")
        btns.pack(side="right")
        used = self.used_fn(v["id"])
        dl = ttk.Button(btns, text="Already used" if used else "Download", width=0,
                        state="disabled" if used else "normal", command=lambda v=v: self.download(v))
        dl.pack(side="left")
        sk = ttk.Button(btns, text="Skip", width=0, command=lambda v=v: self.skip(v))
        sk.pack(side="left", padx=4)
        self.rows[v["id"]] = {"download": dl, "skip": sk, "card": card}

    def _thumb(self, label, v):
        url = v.get("thumb")
        if not url or not self.thumb_fn:
            return

        def work():
            try:
                data = self.thumb_fn(url)
            except Exception:  # noqa: BLE001
                return
            if data:
                self.win.after(0, lambda: self._show(label, v["id"], data))
        if self.threaded:
            threading.Thread(target=work, daemon=True).start()
        else:
            work()

    def _show(self, label, vid, data):
        try:
            import io
            from PIL import Image, ImageTk
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail(THUMB)
            self._images[vid] = ImageTk.PhotoImage(img, master=self.root)
            label.configure(image=self._images[vid], width=THUMB[0], height=THUMB[1])
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _fetch_thumb(url: str) -> bytes:
        import requests
        return requests.get(url, timeout=10).content

    # ------------------------------------------------------------------ buttons
    def download(self, v) -> bool:
        added = self.download_fn(v)
        self.note.set(f"Added to the Downloader's queue: {v['title']}. Open the Downloader to start it." if added
                      else "That video is already in the Downloader's queue.")
        return added

    def skip(self, v):
        store.skip(v["id"])
        row = self.rows.pop(v["id"], None)
        if row:
            row["card"].destroy()

    def refresh_list(self):
        self.refresh_btn.configure(state="disabled")
        self.note.set("Getting today's list… (about 20 seconds)")
        out: dict = {}

        def work():
            try:
                out["data"] = self.build_fn()
            except Exception as e:  # noqa: BLE001
                out["error"] = str(e)

        def done():
            self.refresh_btn.configure(state="normal")
            if "error" in out:
                self.note.set(f"Could not get the list: {out['error']}")
                return
            self.data = {**out["data"], "day": store.today_key()}
            self.fill()

        if not self.threaded:
            work()
            done()
            return
        t = threading.Thread(target=work, daemon=True)
        t.start()
        poll = lambda: self.win.after(400, poll) if t.is_alive() else done()  # noqa: E731
        self.win.after(400, poll)
