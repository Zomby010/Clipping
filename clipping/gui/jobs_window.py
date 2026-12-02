"""
clipping.gui.jobs_window — The Jobs window (upgrade phase 6), opened from the Home
screen, the Studio and the Clip Editor.

The job list with Run now / Tonight, up and down, Stop, Try again, Remove and the
log; "Work tonight" with the night's start and end times; the watch folder; and the
morning report.
"""

from __future__ import annotations

import datetime as _dt
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, ttk

from clipping.jobs import store, tonight, worker
from clipping.ui.theme import CURRENT as COLORS

KIND_LABELS = {"studio": "Make clips", "export": "Export", "download": "Download", "command": "Job"}
REFRESH_MS = 2000


def open_path(path: str) -> None:
    opener = "xdg-open" if sys.platform.startswith("linux") else "open" if sys.platform == "darwin" else None
    if opener:
        subprocess.Popen([opener, path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif hasattr(os, "startfile"):
        os.startfile(path)  # type: ignore[attr-defined]


class JobsWindow:
    """One per app. ``start_worker`` and ``clock`` can be swapped in tests."""

    def __init__(self, root, base_font=("TkDefaultFont", 10), start_worker=None, clock=None, opener=None):
        self.root = root
        self.base_font = base_font
        self.start_worker = start_worker or tonight.start_worker
        self.clock = clock or _dt.datetime.now
        self.opener = opener or open_path
        self._after = None
        self.win = tk.Toplevel(root)
        self.win.title("Jobs")
        self.win.configure(background=COLORS["bg"])
        self.win.geometry("900x620")
        self.win.minsize(760, 520)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self._style()
        self.build()
        self.refresh()

    # ------------------------------------------------------------------ build
    def _style(self):
        from clipping.ui import theme
        st = ttk.Style(self.root)
        f = self.base_font
        C = COLORS
        st.configure("JobsPage.TFrame", background=C["bg"])
        st.configure("JobsCard.TFrame", background=C["card"])
        st.configure("JobsTitle.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 6, "bold"))
        st.configure("JobsSub.TLabel", background=C["bg"], foreground=C["muted"], font=(f[0], f[1]))
        st.configure("JobsCard.TLabel", background=C["card"], foreground=C["text"], font=f)
        st.configure("JobsHead.TLabel", background=C["card"], foreground=C["text"], font=(f[0], f[1] + 2, "bold"))
        st.configure("JobsHelp.TLabel", background=C["card"], foreground=C["muted"], font=(f[0], f[1] - 1))
        for kind in ("TCheckbutton", "TRadiobutton"):
            st.configure(f"JobsCard.{kind}", background=C["card"], foreground=C["text"], font=f)
            st.map(f"JobsCard.{kind}", background=[("active", C["card"])])
        theme.accent_button(st, "JobsAccent.TButton", f, C, padding=(14, 6))

    def build(self):
        page = ttk.Frame(self.win, style="JobsPage.TFrame", padding=14)
        page.pack(fill="both", expand=True)
        head = self.head = ttk.Frame(page, style="JobsPage.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Jobs", style="JobsTitle.TLabel").pack(side="left")
        self.summary_var = tk.StringVar()
        ttk.Label(head, textvariable=self.summary_var, style="JobsSub.TLabel").pack(side="left", padx=(14, 0))

        self.report_row = ttk.Frame(page, style="JobsCard.TFrame", padding=10)
        self.report_var = tk.StringVar()
        ttk.Label(self.report_row, textvariable=self.report_var, style="JobsCard.TLabel").pack(side="left")
        ttk.Button(self.report_row, text="See the report", width=0, command=self.show_report).pack(side="right")

        lst = ttk.Frame(page, style="JobsCard.TFrame", padding=8)
        lst.pack(fill="both", expand=True, pady=(10, 0))
        cols = ("title", "kind", "when", "status")
        self.tree = ttk.Treeview(lst, columns=cols, show="headings", height=9, selectmode="browse")
        for col, text, width in (("title", "Job", 360), ("kind", "What", 90), ("when", "When", 80),
                                 ("status", "How it's going", 280)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, stretch=col in ("title", "status"))
        sb = ttk.Scrollbar(lst, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._buttons())
        btns = ttk.Frame(page, style="JobsPage.TFrame")
        btns.pack(fill="x", pady=(6, 0))
        self.b = {}
        for key, text, cmd in (("now", "Run now", self.run_now), ("tonight", "Do it tonight", self.do_tonight),
                               ("up", "Up", lambda: self._move(-1)), ("down", "Down", lambda: self._move(1)),
                               ("stop", "Stop", self.stop_job), ("retry", "Try again", self.retry_job),
                               ("remove", "Remove", self.remove_job), ("log", "Show log", self.show_log)):
            self.b[key] = ttk.Button(btns, text=text, width=0, command=cmd)
            self.b[key].pack(side="left", padx=(0, 6))

        lower = ttk.Frame(page, style="JobsPage.TFrame")
        lower.pack(fill="x", pady=(12, 0))
        lower.columnconfigure(0, weight=1, uniform="l")
        lower.columnconfigure(1, weight=1, uniform="l")
        s = tonight.load()

        night = ttk.Frame(lower, style="JobsCard.TFrame", padding=12)
        night.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        ttk.Label(night, text="Work tonight", style="JobsHead.TLabel").pack(anchor="w")
        r = ttk.Frame(night, style="JobsCard.TFrame")
        r.pack(fill="x", pady=(6, 0))
        ttk.Label(r, text="From", style="JobsCard.TLabel").pack(side="left")
        self.start_var = tk.StringVar(value=s["start"])
        ttk.Entry(r, textvariable=self.start_var, width=6).pack(side="left", padx=(6, 10))
        ttk.Label(r, text="to", style="JobsCard.TLabel").pack(side="left")
        self.end_var = tk.StringVar(value=s["end"])
        ttk.Entry(r, textvariable=self.end_var, width=6).pack(side="left", padx=(6, 0))
        self.awake_var = tk.BooleanVar(value=s["stay_awake"])
        ttk.Checkbutton(night, text="Keep the laptop awake while jobs run", variable=self.awake_var,
                        style="JobsCard.TCheckbutton", command=self._save_settings).pack(anchor="w", pady=(6, 0))
        self.low_var = tk.BooleanVar(value=s["low_priority"])
        ttk.Checkbutton(night, text="Low priority, so the laptop stays usable", variable=self.low_var,
                        style="JobsCard.TCheckbutton", command=self._save_settings).pack(anchor="w")
        r = ttk.Frame(night, style="JobsCard.TFrame")
        r.pack(fill="x", pady=(8, 0))
        self.arm_btn = ttk.Button(r, text="Work tonight", style="JobsAccent.TButton", command=self.work_tonight)
        self.arm_btn.pack(side="left")
        self.disarm_btn = ttk.Button(r, text="Not tonight", width=0, command=self.not_tonight)
        self.disarm_btn.pack(side="left", padx=(6, 0))
        self.night_var = tk.StringVar()
        ttk.Label(night, textvariable=self.night_var, style="JobsHelp.TLabel", wraplength=380,
                  justify="left").pack(anchor="w", pady=(6, 0))

        wf = ttk.Frame(lower, style="JobsCard.TFrame", padding=12)
        wf.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        ttk.Label(wf, text="Watch folder", style="JobsHead.TLabel").pack(anchor="w")
        self.watch_on = tk.BooleanVar(value=s["watch_on"])
        ttk.Checkbutton(wf, text="Make clips from every video I put in this folder", variable=self.watch_on,
                        style="JobsCard.TCheckbutton", command=self._save_settings).pack(anchor="w", pady=(6, 0))
        r = ttk.Frame(wf, style="JobsCard.TFrame")
        r.pack(fill="x", pady=(4, 0))
        self.folder_var = tk.StringVar(value=s["watch_folder"])
        ttk.Label(r, textvariable=self.folder_var, style="JobsHelp.TLabel", wraplength=280).pack(side="left")
        ttk.Button(r, text="Choose…", width=0, command=self.choose_folder).pack(side="right")
        r = ttk.Frame(wf, style="JobsCard.TFrame")
        r.pack(fill="x", pady=(4, 0))
        self.watch_when = tk.StringVar(value=s["watch_when"])
        for value, text in (("tonight", "Tonight"), ("now", "Straight away")):
            ttk.Radiobutton(r, text=text, value=value, variable=self.watch_when, style="JobsCard.TRadiobutton",
                            command=self._save_settings).pack(side="left", padx=(0, 10))
        r = ttk.Frame(wf, style="JobsCard.TFrame")
        r.pack(fill="x", pady=(4, 0))
        ttk.Label(r, text="Studio profile", style="JobsCard.TLabel").pack(side="left")
        self.profile_var = tk.StringVar(value=s["watch_profile"] or "Last used settings")
        box = ttk.Combobox(r, textvariable=self.profile_var, state="readonly", width=20,
                           values=["Last used settings", *self._profiles()])
        box.pack(side="left", padx=(6, 0))
        box.bind("<<ComboboxSelected>>", lambda e: self._save_settings())
        ttk.Label(wf, text="A video is taken once it has finished copying.", style="JobsHelp.TLabel").pack(
            anchor="w", pady=(6, 0))

    def _profiles(self) -> list[str]:
        try:
            from clipping.gui import settings as S
            return sorted(S.load_settings(S.get_fields()).get("profiles", {}))
        except Exception:  # noqa: BLE001 - the list is only a convenience
            return []

    # ------------------------------------------------------------------ refresh
    def refresh(self):
        if not self.win.winfo_exists():
            return
        sel = self.selected()
        self.jobs = store.all_jobs()
        self.tree.delete(*self.tree.get_children())
        for j in self.jobs:
            self.tree.insert("", "end", iid=str(j.id), values=(j.title, KIND_LABELS.get(j.kind, j.kind), j.when,
                                                                  j.describe()))
        if sel is not None and self.tree.exists(str(sel.id)):
            self.tree.selection_set(str(sel.id))
        c = store.counts()
        running = "working" if worker.is_running() else "not working"
        self.summary_var.set(f"{c['now']} waiting, {c['tonight']} for tonight, {c['running']} running "
                             f"· the job worker is {running}")
        now = self.clock()
        s = tonight.load()
        start, end = tonight.night_window(now, s)
        if tonight.armed(now, s):
            self.night_var.set(f"On for {start:%A} night, {start:%H:%M} to {end:%H:%M}. "
                               "You can close the apps; the jobs carry on.")
        else:
            self.night_var.set("Off. Jobs marked tonight wait until you press Work tonight.")
        rep = tonight.latest_report()
        if rep:
            self.report_var.set(tonight.summary_line(rep[1]))
            self.report_row.pack(fill="x", pady=(10, 0), after=self.head)
        else:
            self.report_row.pack_forget()
        self._buttons()
        self._after = self.win.after(REFRESH_MS, self.refresh)

    def selected(self) -> store.Job | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return next((j for j in getattr(self, "jobs", []) if str(j.id) == sel[0]), None)

    def _buttons(self):
        j = self.selected()
        state = {k: "disabled" for k in self.b}
        if j is not None:
            state["log"] = "normal" if j.log_path and os.path.exists(j.log_path) else "disabled"
            if j.status == store.WAITING:
                for k in ("now", "tonight", "up", "down", "stop", "remove"):
                    state[k] = "normal"
            elif j.status == store.RUNNING:
                state["stop"] = "normal"
            elif not j.is_open:
                for k in ("retry", "remove", "now", "tonight"):
                    state[k] = "normal"
        for k, b in self.b.items():
            b.configure(state=state[k])

    # ------------------------------------------------------------------ actions
    def run_now(self):
        j = self.selected()
        if j is None:
            return
        if j.is_open:
            store.set_tonight(j.id, False)
        else:
            store.retry(j.id, tonight=False)
        self.start_worker()
        self.refresh()

    def do_tonight(self):
        j = self.selected()
        if j is None:
            return
        if j.is_open:
            store.set_tonight(j.id, True)
        else:
            store.retry(j.id, tonight=True)
        self.refresh()

    def _move(self, step):
        j = self.selected()
        if j is not None:
            store.move(j.id, step)
            self.refresh()

    def stop_job(self):
        j = self.selected()
        if j is not None:
            store.stop(j.id)
            self.refresh()

    def retry_job(self):
        j = self.selected()
        if j is not None:
            store.retry(j.id)
            self.start_worker()
            self.refresh()

    def remove_job(self):
        j = self.selected()
        if j is not None:
            store.remove(j.id)
            self.refresh()

    def show_log(self):
        j = self.selected()
        if j is not None and j.log_path and os.path.exists(j.log_path):
            self.opener(j.log_path)

    def _save_settings(self):
        values = {"stay_awake": bool(self.awake_var.get()), "low_priority": bool(self.low_var.get()),
                  "watch_on": bool(self.watch_on.get()), "watch_when": self.watch_when.get(),
                  "watch_folder": self.folder_var.get(),
                  "watch_profile": "" if self.profile_var.get() == "Last used settings" else self.profile_var.get()}
        for key, var in (("start", self.start_var), ("end", self.end_var)):
            if tonight._hm(var.get()) is not None:
                values[key] = var.get().strip()
        tonight.save(values)
        if values["watch_on"]:
            os.makedirs(values["watch_folder"], exist_ok=True)
            if values["watch_when"] == "now":
                self.start_worker()

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.win, initialdir=self.folder_var.get())
        if path:
            self.folder_var.set(path)
            self._save_settings()

    def work_tonight(self):
        self._save_settings()
        self.night_note = tonight.arm(self.clock())
        self.start_worker()
        self.refresh()

    def not_tonight(self):
        tonight.disarm()
        self.refresh()

    def show_report(self):
        rep = tonight.latest_report()
        if not rep:
            return
        path, data = rep
        w = tk.Toplevel(self.win)
        w.title("Morning report")
        w.configure(background=COLORS["bg"])
        text = tk.Text(w, width=90, height=24, wrap="word", relief="flat", background=COLORS["card"],
                       foreground=COLORS["text"], font=self.base_font, padx=12, pady=10)
        text.insert("1.0", tonight.report_text(data))
        text.configure(state="disabled")
        text.pack(fill="both", expand=True)
        tonight.mark_seen(path)
        self.report_window = w
        self.refresh()

    def close(self):
        if self._after:
            try:
                self.win.after_cancel(self._after)
            except tk.TclError:
                pass
        self.win.destroy()


# ================================================================ adding jobs from the apps
def export_tonight(edit_folder: str, ready_root: str, title: str, tonight_: bool = True) -> store.Job:
    return store.add("export", f"Export: {title}", {"folder": edit_folder, "ready_root": ready_root},
                     tonight=tonight_)


def studio_tonight(cmd: list[str], videos: list[str], tonight_: bool = True) -> store.Job:
    n = len(videos)
    first = os.path.basename(videos[0]) if n and os.path.exists(videos[0]) else (videos[0] if n else "")
    title = f"Make clips: {first}" + (f" and {n - 1} more" if n > 1 else "")
    return store.add("studio", title, {"cmd": cmd, "videos": videos}, tonight=tonight_)
