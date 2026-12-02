"""
clipping.plan.gui — "Today's plan" (upgrade phase 9a), opened from the Home screen.

Three columns (Kids, Sports, GTA 6; "Other" can be switched on in Settings) and two
slots a day in each. Arrows move between days; Week shows 7 days at once.
Fill the day, drag a Short from one slot to another, then Schedule the day: it first
shows a dry run (what goes where and when) and only sends after "Yes, schedule".
"""

from __future__ import annotations

import os
import threading
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import ttk

from clipping.plan import calendar as CAL
from clipping.plan import slots as SL
from clipping.ui.theme import CURRENT as COLORS

DOT = {CAL.GREEN: "#2f9e44", CAL.AMBER: "#e67700", CAL.RED: "#e03131", CAL.NONE: "#adb5bd"}
WORDS = {CAL.GREEN: "Good to go", CAL.AMBER: "Worth a look", CAL.RED: "Fix before posting", CAL.NONE: "Not checked"}
COVER = (54, 96)


def pretty_day(key: str) -> str:
    return date.fromisoformat(key).strftime("%A %d %B")


class Tip:
    """A small hover note."""

    def __init__(self, widget, text_fn):
        self.widget, self.text_fn, self.tip = widget, text_fn, None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")

    def _show(self, _e):
        text = self.text_fn()
        if not text or self.tip:
            return
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.geometry(f"+{self.widget.winfo_rootx() + 12}+{self.widget.winfo_rooty() + 24}")
        tk.Label(self.tip, text=text, justify="left", wraplength=320, background="#fff9db", foreground="#1d2330",
                 relief="solid", borderwidth=1, padx=6, pady=4).pack()

    def _hide(self, _e=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class PlanWindow:
    def __init__(self, root, base_font=("TkDefaultFont", 10), ready=None, rows_fn=None, now_fn=None,
                 schedule_fn=None, dry_fn=None, threaded=True):
        self.root, self.base_font = root, base_font
        self.ready = ready or CAL.ready_root()
        self.rows_fn = rows_fn or (lambda: CAL.load_rows(self.ready))
        self.now_fn = now_fn or datetime.now
        self.dry_fn = dry_fn or CAL.build_actions
        self.schedule_fn = schedule_fn or CAL.schedule
        self.threaded = threaded
        self.day = self.now_fn().date()
        self.view = "day"
        self.cards: dict = {}          # slot card widget -> (channel, slot)
        self.slot_cards: dict = {}
        self._drag = None
        self._covers: dict = {}
        self.last_dry = ""
        self.win = tk.Toplevel(root)
        self.win.title("Today's plan")
        self.win.configure(background=COLORS["bg"])
        self.win.geometry("1100x640")
        self.win.minsize(900, 560)
        self._style()
        self.build()
        self.refresh()
        self._seen = self._phone_signature()
        self._poll_job = self.win.after(4000, self._poll)

    def _phone_signature(self):
        try:
            from clipping.companion import server
            return tuple(sorted((p, r["status"], r["note"]) for p, r in server.reviews().items()))
        except Exception:  # noqa: BLE001
            return ()

    def _poll(self):
        """Approving or posting from the phone changes the same database; show it straight away."""
        try:
            sig = self._phone_signature()
            if sig != self._seen:
                self._seen = sig
                self.refresh()
            self._poll_job = self.win.after(4000, self._poll)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ style
    def _style(self):
        from clipping.ui import theme
        st, f, C = ttk.Style(self.root), self.base_font, COLORS
        st.configure("Plan.TFrame", background=C["bg"])
        st.configure("PlanCard.TFrame", background=C["card"])
        st.configure("PlanTitle.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 6, "bold"))
        st.configure("PlanHead.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 2, "bold"))
        st.configure("PlanSub.TLabel", background=C["bg"], foreground=C["muted"], font=f)
        st.configure("PlanCard.TLabel", background=C["card"], foreground=C["text"], font=f)
        st.configure("PlanHelp.TLabel", background=C["card"], foreground=C["muted"], font=(f[0], f[1] - 1))
        st.configure("PlanTitleCard.TLabel", background=C["card"], foreground=C["text"], font=(f[0], f[1], "bold"))
        st.configure("PlanCard.TCheckbutton", background=C["card"], foreground=C["text"], font=f)
        theme.accent_button(st, "PlanAccent.TButton", f, C, padding=(12, 5))

    # ------------------------------------------------------------------ build
    def build(self):
        page = ttk.Frame(self.win, style="Plan.TFrame", padding=12)
        page.pack(fill="both", expand=True)
        head = ttk.Frame(page, style="Plan.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Today's plan", style="PlanTitle.TLabel").pack(side="left")
        nav = ttk.Frame(head, style="Plan.TFrame")
        nav.pack(side="left", padx=18)
        self.prev_btn = ttk.Button(nav, text="◀", width=3, command=lambda: self.step(-1))
        self.prev_btn.pack(side="left")
        self.day_var = tk.StringVar()
        ttk.Label(nav, textvariable=self.day_var, style="PlanHead.TLabel", width=22, anchor="center").pack(side="left")
        self.next_btn = ttk.Button(nav, text="▶", width=3, command=lambda: self.step(1))
        self.next_btn.pack(side="left")
        ttk.Button(nav, text="Today", width=0, command=self.go_today).pack(side="left", padx=(8, 0))
        right = ttk.Frame(head, style="Plan.TFrame")
        right.pack(side="right")
        self.view_btn = ttk.Button(right, text="Week", width=0, command=self.toggle_view)
        self.view_btn.pack(side="left", padx=3)
        ttk.Button(right, text="Settings…", width=0, command=self.open_settings).pack(side="left", padx=3)
        self.fill_btn = ttk.Button(right, text="Fill the day", width=0, command=self.fill)
        self.fill_btn.pack(side="left", padx=3)
        self.send_btn = ttk.Button(right, text="Schedule the day", style="PlanAccent.TButton", command=self.show_dry_run)
        self.send_btn.pack(side="left", padx=3)
        self.body = ttk.Frame(page, style="Plan.TFrame")
        self.body.pack(fill="both", expand=True, pady=(10, 4))
        self.suggest_box = ttk.Frame(page, style="Plan.TFrame")      # upgrade phase 10: best times
        self.suggest_box.pack(fill="x")
        self.status = tk.StringVar()
        ttk.Label(page, textvariable=self.status, style="PlanSub.TLabel", wraplength=1000, justify="left").pack(fill="x")

    # ------------------------------------------------------------------ moving about
    def step(self, n: int):
        self.day += timedelta(days=n * (7 if self.view == "week" else 1))
        self.refresh()

    def go_today(self):
        self.day = self.now_fn().date()
        self.refresh()

    def toggle_view(self):
        self.view = "week" if self.view == "day" else "day"
        self.refresh()

    def refresh(self):
        self.rows = self.rows_fn()
        for child in self.body.winfo_children():
            child.destroy()
        self.cards.clear()
        self.slot_cards.clear()
        self.view_btn.configure(text="Day" if self.view == "week" else "Week")
        self.fill_btn.configure(state="disabled" if self.view == "week" else "normal")
        self.send_btn.configure(text="Schedule the week" if self.view == "week" else "Schedule the day")
        if self.view == "week":
            end = self.day + timedelta(days=6)
            self.day_var.set(f"{self.day.strftime('%d %b')} – {end.strftime('%d %b')}")
            self._week()
        else:
            self.day_var.set(pretty_day(self.day.isoformat()))
            self._day()
        self._suggestions()
        warn = CAL.series_warnings(self.rows)
        if warn:
            self.status.set("⚠ " + "  ⚠ ".join(warn))

    def _suggestions(self):
        """Slot times that your own posts say could be better. Nothing moves without your Yes."""
        for w in self.suggest_box.winfo_children():
            w.destroy()
        try:
            from clipping.analytics import youtube as YT
            found = [x for x in (YT.suggest_slot_move(ch) for ch in SL.channels()) if x]
        except Exception:  # noqa: BLE001
            found = []
        self.suggestions = found
        for sg in found:
            row = ttk.Frame(self.suggest_box, style="Plan.TFrame")
            row.pack(fill="x", pady=2)
            ttk.Label(row, text="Best time: " + sg["text"], style="PlanSub.TLabel", wraplength=800, justify="left").pack(side="left")
            ttk.Button(row, text="Yes, move it", width=0, command=lambda sg=sg: self.apply_suggestion(sg)).pack(side="left", padx=6)

    def apply_suggestion(self, sg):
        from clipping.analytics import youtube as YT
        YT.apply_suggestion(sg)
        self.refresh()

    # ------------------------------------------------------------------ the day
    def _day(self):
        data = SL.get_day(self.day)
        for i, ch in enumerate(data):
            self.body.columnconfigure(i, weight=1, uniform="col")
            ttk.Label(self.body, text=ch, style="PlanHead.TLabel").grid(row=0, column=i, sticky="w", padx=6)
            for s in data[ch]:
                self._card(i, 1 + s["slot"], CAL.describe_slot(s, self.rows))

    def _card(self, col, row, d):
        card = tk.Frame(self.body, background=COLORS["card"], highlightthickness=1, highlightbackground=COLORS["border"])
        card.grid(row=row, column=col, sticky="nsew", padx=6, pady=4)
        self.body.rowconfigure(row, weight=1)
        self.slot_cards[(d["channel"], d["slot"])] = card
        self.cards[str(card)] = (d["channel"], d["slot"])
        inner = ttk.Frame(card, style="PlanCard.TFrame", padding=8)
        inner.pack(fill="both", expand=True)
        top = ttk.Frame(inner, style="PlanCard.TFrame")
        top.pack(fill="x")
        time_var = tk.StringVar(value=d["time"])
        entry = ttk.Entry(top, textvariable=time_var, width=6)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e, d=d, v=time_var: self.set_time(d, v.get()))
        entry.bind("<FocusOut>", lambda e, d=d, v=time_var: self.set_time(d, v.get()))
        ttk.Label(top, text="Nairobi", style="PlanHelp.TLabel").pack(side="left", padx=(4, 0))
        ttk.Label(inner, text=d["lagos_joburg"], style="PlanHelp.TLabel").pack(anchor="w")
        body = ttk.Frame(inner, style="PlanCard.TFrame")
        body.pack(fill="both", expand=True, pady=(4, 0))
        if d["row"]:
            cover = self._cover(d["cover"])
            if cover:
                lab = tk.Label(body, image=cover, background=COLORS["card"])
                lab.image = cover
                lab.pack(side="left", padx=(0, 8))
            words = ttk.Frame(body, style="PlanCard.TFrame")
            words.pack(side="left", fill="both", expand=True)
            title = d["title"] if len(d["title"]) <= 60 else d["title"][:59] + "…"
            ttk.Label(words, text=title, style="PlanTitleCard.TLabel", wraplength=190, justify="left").pack(anchor="w")
            ttk.Label(words, text=f"{d['length']:.0f} s" if d["length"] else "", style="PlanHelp.TLabel").pack(anchor="w")
            chk = ttk.Frame(words, style="PlanCard.TFrame")
            chk.pack(anchor="w", pady=2)
            dot = tk.Canvas(chk, width=12, height=12, background=COLORS["card"], highlightthickness=0)
            dot.create_oval(1, 1, 11, 11, fill=DOT[d["check"]], outline="")
            dot.pack(side="left")
            lbl = ttk.Label(chk, text=WORDS[d["check"]], style="PlanHelp.TLabel")
            lbl.pack(side="left", padx=4)
            for w in (dot, lbl):
                Tip(w, lambda r=d["reason"]: r)
            rv = d.get("review")
            if rv:
                ttk.Label(words, text=("✔ Approved on the phone" if rv["status"] == "approved"
                                       else f"🔧 Fix later: {rv.get('note') or ''}"), style="PlanHelp.TLabel",
                          wraplength=190).pack(anchor="w")
            ticks = " ".join(CAL.TARGET_NAMES[t] for t in d["targets"])
            ttk.Label(words, text=("✔ Scheduled · " if d["state"] == "scheduled" else "") + (ticks or "nowhere"),
                      style="PlanHelp.TLabel", wraplength=190).pack(anchor="w")
        else:
            ttk.Label(body, text="Empty. Press Fill the day, or Pick…", style="PlanHelp.TLabel").pack(anchor="w")
        btns = ttk.Frame(inner, style="PlanCard.TFrame")
        btns.pack(fill="x", side="bottom")
        locked = d["state"] != "planned"
        ttk.Button(btns, text="Pick…", width=0, state="disabled" if locked else "normal",
                   command=lambda d=d: self.pick(d)).pack(side="left")
        if d["row"]:
            ttk.Button(btns, text="Comment…", width=0, command=lambda d=d: self.comment(d)).pack(side="left")
        if d["video_path"]:
            ttk.Button(btns, text="Clear", width=0, state="disabled" if locked else "normal",
                       command=lambda d=d: self.clear(d)).pack(side="left", padx=4)
        for w in self._all(card):
            if not isinstance(w, (ttk.Button, ttk.Entry)):
                w.bind("<ButtonPress-1>", lambda e, k=(d["channel"], d["slot"]): self._press(k), add="+")
                w.bind("<ButtonRelease-1>", self._release, add="+")

    def _all(self, w):
        yield w
        for c in w.winfo_children():
            yield from self._all(c)

    def _cover(self, path: str):
        if not path or not os.path.isfile(path):
            return None
        if path in self._covers:
            return self._covers[path]
        try:
            from PIL import Image, ImageTk
            img = Image.open(path).convert("RGB")
            img.thumbnail(COVER)
            self._covers[path] = ImageTk.PhotoImage(img, master=self.root)
        except Exception:  # noqa: BLE001 - no picture is fine
            self._covers[path] = None
        return self._covers[path]

    # ------------------------------------------------------------------ drag and drop
    def _press(self, key):
        self._drag = key

    def _release(self, event):
        src, self._drag = self._drag, None
        if src is None:
            return
        w = self.win.winfo_containing(event.x_root, event.y_root)
        while w is not None and str(w) not in self.cards:
            w = getattr(w, "master", None)
        if w is None:
            return
        dst = self.cards[str(w)]
        if dst != src:
            self.drop(src, dst)

    def drop(self, src, dst) -> bool:
        ok = SL.move(self.day, src[0], src[1], self.day, dst[0], dst[1])
        self.status.set("Moved." if ok else "That slot can't be swapped (empty, or already scheduled).")
        self.refresh()
        return ok

    # ------------------------------------------------------------------ actions
    def set_time(self, d, text):
        fixed = SL._hhmm(text, d["time"])
        if fixed != d["time"]:
            SL.set_time(d["day"], d["channel"], d["slot"], fixed)
            self.refresh()

    def clear(self, d):
        SL.put_video(d["day"], d["channel"], d["slot"], "")
        self.refresh()

    def fill(self) -> int:
        n = CAL.fill_day(self.day, self.rows)
        self.status.set(f"Filled {n} slot(s)." if n else "No slot was filled: no unposted Short fits an empty slot.")
        self.refresh()
        return n

    def pick(self, d):
        rows = CAL.candidates(self.rows, d["channel"])
        win = tk.Toplevel(self.win)
        win.title(f"Pick a Short for {d['channel']} {d['time']}")
        win.configure(background=COLORS["bg"])
        win.geometry("520x360")
        lb = tk.Listbox(win, activestyle="dotbox", exportselection=False)
        lb.pack(fill="both", expand=True, padx=10, pady=10)
        for r in rows:
            lb.insert("end", f"{CAL.title_of(r)}   ({(r.get('exported_at') or '')[:10]})")
        if not rows:
            lb.insert("end", f"No unposted {d['channel']} Short is waiting.")

        def choose(_e=None):
            sel = lb.curselection()
            if sel and rows:
                SL.put_video(d["day"], d["channel"], d["slot"], rows[sel[0]]["video_path"])
                win.destroy()
                self.refresh()
        lb.bind("<Double-Button-1>", choose)
        ttk.Button(win, text="Use this Short", command=choose).pack(pady=(0, 10))
        self.pick_win = win
        return win

    # ------------------------------------------------------------------ pinned comment (phase 9b)
    def comment(self, d):
        """The pinned comment draft for this Short, with Copy and the link to YouTube Studio."""
        from clipping.plan import series as SR
        text = CAL.pinned_draft(d["row"])
        link = CAL.studio_link_for(d["row"])
        win = tk.Toplevel(self.win)
        win.title("Pinned comment")
        win.configure(background=COLORS["bg"])
        win.geometry("480x260")
        ttk.Label(win, text="YouTube can't pin a comment for you. Copy this, post it under the video and pin it.",
                  style="PlanSub.TLabel", wraplength=440, justify="left").pack(anchor="w", padx=12, pady=(12, 4))
        box = tk.Text(win, height=5, wrap="word", background=COLORS["card"], foreground=COLORS["text"])
        box.insert("1.0", text)
        box.pack(fill="x", padx=12)

        def copy():
            self.win.clipboard_clear()
            self.win.clipboard_append(box.get("1.0", "end").strip())
            self.status.set("Pinned comment copied.")
        row = ttk.Frame(win, style="Plan.TFrame")
        row.pack(fill="x", padx=12, pady=10)
        ttk.Button(row, text="Copy", command=copy).pack(side="left")
        studio = ttk.Button(row, text="Open in YouTube Studio", state="normal" if link else "disabled",
                            command=lambda: __import__("webbrowser").open(link))
        studio.pack(side="left", padx=8)
        if not link:
            ttk.Label(win, text="The video isn't on YouTube yet (schedule the day first).", style="PlanSub.TLabel").pack(
                anchor="w", padx=12)
        self.comment_win, self.comment_box, self.comment_link = win, box, link
        return win

    # ------------------------------------------------------------------ settings
    def open_settings(self):
        cfg = SL.settings()
        win = tk.Toplevel(self.win)
        win.title("Plan settings")
        win.configure(background=COLORS["bg"])
        f = ttk.Frame(win, style="Plan.TFrame", padding=14)
        f.pack(fill="both")
        other = tk.BooleanVar(value=cfg["other"])
        ttk.Checkbutton(f, text='Show an "Other" channel', variable=other).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="Slot times (Nairobi), 24-hour like 12:30", style="PlanSub.TLabel").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(8, 2))
        vars_ = {}
        for r, ch in enumerate([*SL.CHANNELS, SL.OTHER], start=2):
            ttk.Label(f, text=ch, style="PlanSub.TLabel").grid(row=r, column=0, sticky="w")
            vars_[ch] = [tk.StringVar(value=t) for t in cfg["times"][ch]]
            for i, v in enumerate(vars_[ch]):
                ttk.Entry(f, textvariable=v, width=7).grid(row=r, column=1 + i, padx=4, pady=2)
        ttk.Label(f, text="Send each Short to", style="PlanSub.TLabel").grid(row=7, column=0, columnspan=3, sticky="w", pady=(8, 2))
        tg = {}
        for i, t in enumerate(CAL.TARGETS):
            tg[t] = tk.BooleanVar(value=cfg["targets"][t])
            ttk.Checkbutton(f, text=CAL.TARGET_NAMES[t], variable=tg[t]).grid(row=8 + i // 2, column=i % 2, sticky="w")

        def save():
            SL.save_settings(other=other.get(), times={c: [v.get() for v in vs] for c, vs in vars_.items()},
                             targets={t: v.get() for t, v in tg.items()})
            win.destroy()
            self.refresh()
        ttk.Button(f, text="Save", style="PlanAccent.TButton", command=save).grid(row=10, column=0, pady=(10, 0), sticky="w")
        self.settings_win = win
        return win

    # ------------------------------------------------------------------ scheduling
    def _days(self) -> list[str]:
        n = 7 if self.view == "week" else 1
        return [(self.day + timedelta(days=i)).isoformat() for i in range(n)]

    def show_dry_run(self, test_default: bool = False):
        """The dry run: what goes where and when. Nothing is sent until "Yes, schedule"."""
        actions = self.dry_fn(self._days(), self.rows)
        text = CAL.describe_actions(actions, CAL.series_warnings(self.rows))
        self.last_dry = text
        win = tk.Toplevel(self.win)
        win.title("Schedule: check before it goes")
        win.configure(background=COLORS["bg"])
        win.geometry("760x520")
        ttk.Label(win, text="Nothing has been sent yet. This is what would happen:", style="PlanHead.TLabel").pack(
            anchor="w", padx=12, pady=(12, 4))
        box = tk.Text(win, wrap="word", height=20, background=COLORS["card"], foreground=COLORS["text"], borderwidth=1)
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.pack(fill="both", expand=True, padx=12)
        test = tk.BooleanVar(value=test_default)
        ttk.Checkbutton(win, text="Private test: YouTube private with no publish time, TikTok only me, nothing else",
                        variable=test, style="PlanCard.TCheckbutton").pack(anchor="w", padx=12, pady=6)
        btns = ttk.Frame(win, style="Plan.TFrame")
        btns.pack(fill="x", padx=12, pady=(0, 12))
        will_send = any(a["send"] for a in actions)

        def go():
            win.destroy()
            self.confirm(actions if not test.get() else self.dry_fn(self._days(), self.rows, test=True), test.get())
        yes = ttk.Button(btns, text="Yes, schedule", style="PlanAccent.TButton", command=go,
                         state="normal" if will_send else "disabled")
        yes.pack(side="left")
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="left", padx=8)
        self.dry_win, self.yes_btn, self.test_var = win, yes, test
        return win

    def confirm(self, actions, test=False):
        """Send. Runs in the background so the window keeps working."""
        self.status.set("Sending… this can take a few minutes. Keep this window open.")
        self.send_btn.configure(state="disabled")
        out: dict = {}

        def work():
            try:
                out["results"] = self.schedule_fn(actions, self.ready, test=test)
            except Exception as e:  # noqa: BLE001
                out["error"] = str(e)

        def done():
            self.send_btn.configure(state="normal")
            if "error" in out:
                self.status.set(f"Not sent: {out['error']}")
            else:
                ok = sum(1 for r in out["results"] if r["ok"])
                bad = [e for r in out["results"] for e in r["errors"]]
                self.status.set(f"Sent {ok} Short(s)." + (f" Problems: {'; '.join(bad)}" if bad else ""))
            self.refresh()

        if not self.threaded:
            work()
            done()
            return out
        t = threading.Thread(target=work, daemon=True)
        t.start()

        def poll():
            if t.is_alive():
                self.win.after(500, poll)
            else:
                done()
        self.win.after(500, poll)
        return out

    # ------------------------------------------------------------------ week
    def _week(self):
        data = SL.week(self.day)
        chans = list(data[0][1])
        self.body.columnconfigure(0, weight=0)
        ttk.Label(self.body, text="", style="PlanSub.TLabel").grid(row=0, column=0)
        for i, ch in enumerate(chans, start=1):
            self.body.columnconfigure(i, weight=1, uniform="wk")
            ttk.Label(self.body, text=ch, style="PlanHead.TLabel").grid(row=0, column=i, sticky="w", padx=4)
        for r, (key, day) in enumerate(data, start=1):
            lab = ttk.Label(self.body, text=date.fromisoformat(key).strftime("%a %d"), style="PlanHead.TLabel", width=8)
            lab.grid(row=r, column=0, sticky="nw", padx=4, pady=3)
            for i, ch in enumerate(chans, start=1):
                cell = tk.Frame(self.body, background=COLORS["card"], highlightthickness=1,
                                highlightbackground=COLORS["border"], cursor="hand2")
                cell.grid(row=r, column=i, sticky="nsew", padx=3, pady=3)
                for s in day[ch]:
                    d = CAL.describe_slot(s, self.rows)
                    line = tk.Frame(cell, background=COLORS["card"])
                    line.pack(fill="x", padx=4, pady=1)
                    dot = tk.Canvas(line, width=10, height=10, background=COLORS["card"], highlightthickness=0)
                    dot.create_oval(1, 1, 9, 9, fill=DOT[d["check"]] if d["row"] else COLORS["border"], outline="")
                    dot.pack(side="left")
                    title = (d["title"][:30] + "…" if len(d["title"]) > 30 else d["title"]) if d["row"] else "—"
                    tk.Label(line, text=f"{d['time']} {title}", background=COLORS["card"], foreground=COLORS["text"],
                             anchor="w", font=(self.base_font[0], self.base_font[1] - 1)).pack(side="left", padx=3)
                for w in self._all(cell):
                    w.bind("<Button-1>", lambda e, k=key: self.open_day(k), add="+")

    def open_day(self, key: str):
        self.day, self.view = date.fromisoformat(key), "day"
        self.refresh()

    def close(self):
        self.win.destroy()
