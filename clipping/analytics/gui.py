"""
clipping.analytics.gui — the Earnings screen (upgrade phase 10), opened from Home.

What each channel earned today, this week and this month in KSh, the best 10 Shorts, which
creators earn most, and the title tests. YouTube's numbers are 2 to 3 days behind.
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from clipping.analytics import money, titles
from clipping.analytics import youtube as YT
from clipping.plan import slots as SL
from clipping.ui.theme import CURRENT as COLORS


def fmt_ksh(v):
    return money.format_ksh(v)


class EarningsWindow:
    def __init__(self, root, base_font=("TkDefaultFont", 10), fetch_fn=None, check_fn=None, threaded=True):
        self.root, self.base_font, self.threaded = root, base_font, threaded
        self.fetch_fn = fetch_fn or YT.fetch_all
        self.check_fn = check_fn or titles.check_due
        self.win = tk.Toplevel(root)
        self.win.title("Earnings")
        self.win.configure(background=COLORS["bg"])
        self.win.geometry("980x640")
        self.win.minsize(860, 540)
        self._style()
        self.build()
        self.refresh()

    def _style(self):
        st, f, C = ttk.Style(self.root), self.base_font, COLORS
        st.configure("Earn.TFrame", background=C["bg"])
        st.configure("EarnTitle.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 6, "bold"))
        st.configure("EarnHead.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 1, "bold"))
        st.configure("EarnSub.TLabel", background=C["bg"], foreground=C["muted"], font=f)
        st.configure("Earn.TCheckbutton", background=C["bg"], foreground=C["text"], font=f)

    def build(self):
        page = ttk.Frame(self.win, style="Earn.TFrame", padding=12)
        page.pack(fill="both", expand=True)
        head = ttk.Frame(page, style="Earn.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Earnings", style="EarnTitle.TLabel").pack(side="left")
        self.fetch_btn = ttk.Button(head, text="Fetch now", command=self.fetch)
        self.fetch_btn.pack(side="right")
        self.note = tk.StringVar()
        ttk.Label(page, textvariable=self.note, style="EarnSub.TLabel", wraplength=920, justify="left").pack(anchor="w", pady=(4, 6))
        cols = ("channel", "today", "week", "month", "views", "watch")
        self.table = ttk.Treeview(page, columns=cols, show="headings", height=5)
        for c, w, t in (("channel", 110, "Channel"), ("today", 130, "Today"), ("week", 130, "This week"),
                        ("month", 130, "This month"), ("views", 150, "Views (week)"), ("watch", 150, "Watch time (week)")):
            self.table.heading(c, text=t)
            self.table.column(c, width=w, anchor="w")
        self.table.pack(fill="x")
        mid = ttk.Frame(page, style="Earn.TFrame")
        mid.pack(fill="both", expand=True, pady=(10, 0))
        mid.columnconfigure(0, weight=3, uniform="m")
        mid.columnconfigure(1, weight=2, uniform="m")
        mid.rowconfigure(1, weight=1)
        self.by_var = tk.StringVar(value="ksh")
        top = ttk.Frame(mid, style="Earn.TFrame")
        top.grid(row=0, column=0, sticky="w")
        ttk.Label(top, text="Best 10 this week by", style="EarnHead.TLabel").pack(side="left")
        for v, t in (("ksh", "earnings"), ("views", "views")):
            ttk.Radiobutton(top, text=t, value=v, variable=self.by_var, command=self.fill_best).pack(side="left", padx=6)
        ttk.Label(mid, text="Which creators earn most (KSh per Short)", style="EarnHead.TLabel").grid(
            row=0, column=1, sticky="w", padx=(12, 0))
        self.best = ttk.Treeview(mid, columns=("title", "channel", "views", "ksh"), show="headings", height=8)
        for c, w, t in (("title", 260, "Short"), ("channel", 70, "Channel"), ("views", 70, "Views"), ("ksh", 100, "Earned")):
            self.best.heading(c, text=t)
            self.best.column(c, width=w, anchor="w")
        self.best.grid(row=1, column=0, sticky="nsew")
        self.creators = ttk.Treeview(mid, columns=("creator", "shorts", "per"), show="headings", height=8)
        for c, w, t in (("creator", 150, "Creator"), ("shorts", 50, "Shorts"), ("per", 100, "Per Short")):
            self.creators.heading(c, text=t)
            self.creators.column(c, width=w, anchor="w")
        self.creators.grid(row=1, column=1, sticky="nsew", padx=(12, 0))
        bottom = ttk.Frame(page, style="Earn.TFrame")
        bottom.pack(fill="x", pady=(10, 0))
        self.tests = tk.StringVar()
        ttk.Label(bottom, textvariable=self.tests, style="EarnSub.TLabel", wraplength=920, justify="left").pack(anchor="w")
        self.asks = ttk.Frame(bottom, style="Earn.TFrame")
        self.asks.pack(fill="x")
        row = ttk.Frame(bottom, style="Earn.TFrame")
        row.pack(fill="x", pady=(6, 0))
        self.auto = tk.BooleanVar(value=titles.auto_swap())
        ttk.Checkbutton(row, text="Swap titles by itself", variable=self.auto, style="Earn.TCheckbutton",
                        command=lambda: titles.set_auto_swap(self.auto.get())).pack(side="left")
        ttk.Label(row, text="KSh per dollar if the market rate can't be fetched:", style="EarnSub.TLabel").pack(side="left", padx=(20, 4))
        self.rate = tk.StringVar(value=f"{money.manual_rate():g}")
        e = ttk.Entry(row, textvariable=self.rate, width=7)
        e.pack(side="left")
        e.bind("<Return>", lambda ev: self.save_rate())
        e.bind("<FocusOut>", lambda ev: self.save_rate())

    def save_rate(self):
        try:
            money.set_manual_rate(float(self.rate.get()))
        except ValueError:
            self.rate.set(f"{money.manual_rate():g}")
            return
        self.refresh()

    # ------------------------------------------------------------------ data
    def refresh(self):
        self.table.delete(*self.table.get_children())
        self.rows = {}
        for name in (None, *SL.CHANNELS):
            s = YT.summary(name)
            self.rows[name or "All"] = s
            self.table.insert("", "end", values=(name or "All channels", fmt_ksh(s["today"]["ksh"]), fmt_ksh(s["week"]["ksh"]),
                                                 fmt_ksh(s["month"]["ksh"]), f"{s['week']['views']:,}",
                                                 f"{s['week']['minutes']:,} min"))
        source = next((s[p]["rate_source"] for s in self.rows.values() for p in s if s[p]["rate_source"]), "")
        last = YT.last_fetch()
        self.note.set(YT.LAG_NOTE + (f" Last fetched {last.strftime('%d %b %H:%M')}." if last else " Not fetched yet: press Fetch now.")
                      + (f" Rate used: {source}." if source else ""))
        self.fill_best()
        self.creators.delete(*self.creators.get_children())
        for g in YT.creators():
            self.creators.insert("", "end", values=(g["creator"], g["shorts"], fmt_ksh(g["per_short"])))
        self.tests.set("Title tests: " + titles.summary_text())

    def fill_best(self):
        self.best.delete(*self.best.get_children())
        for r in YT.best_ten(self.by_var.get()):
            self.best.insert("", "end", values=((r["title"] or r["video_id"])[:50], r["channel"], f"{r['views']:,}", fmt_ksh(r["ksh"])))

    # ------------------------------------------------------------------ fetching
    def fetch(self):
        self.fetch_btn.configure(state="disabled")
        self.note.set("Fetching from YouTube…")
        out: dict = {}

        def work():
            try:
                out["fetched"] = self.fetch_fn()
                out["checks"] = self.check_fn()
            except Exception as e:  # noqa: BLE001
                out["error"] = str(e)

        def done():
            self.fetch_btn.configure(state="normal")
            self.refresh()
            if "error" in out:
                self.note.set(f"Could not fetch: {out['error']}")
                return
            needs = [c for c, r in out["fetched"].items() if r.get("needs_signin")]
            if needs:
                self.note.set("Sign in first for: " + ", ".join(needs) + '. Run: python youtube_uploader/generate_youtube_token.py --channel "<name>"')
            self.show_asks([c for c in out["checks"] if c["action"] == "needs_ok"])

        if not self.threaded:
            work()
            done()
            return out
        t = threading.Thread(target=work, daemon=True)
        t.start()
        poll = lambda: self.win.after(400, poll) if t.is_alive() else done()  # noqa: E731
        self.win.after(400, poll)
        return out

    def show_asks(self, asks: list[dict]):
        for w in self.asks.winfo_children():
            w.destroy()
        for a in asks:
            row = ttk.Frame(self.asks, style="Earn.TFrame")
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=f"{a['channel']}: {a['text']}", style="EarnSub.TLabel", wraplength=640, justify="left").pack(side="left")
            ttk.Button(row, text="Yes, swap", command=lambda a=a, r=row: self._answer(a, True, r)).pack(side="left", padx=6)
            ttk.Button(row, text="No", command=lambda a=a, r=row: self._answer(a, False, r)).pack(side="left")

    def _answer(self, a, yes, row):
        row.destroy()
        if yes:
            res = titles.decide(a["video_id"], True)
            self.note.set(" ".join(r["text"] for r in res) or "Done.")
        self.refresh()
