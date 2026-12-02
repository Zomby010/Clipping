"""
clipping.transcripts.gui — "Find a line" window (upgrade phase 11), on the Home screen and in the Clip Editor.

Type a few words (or a phrase in quotes). Every moment it is said in any video you have is listed with the
video, the time and the words around it. **Open in Clip Editor** starts an edit at that time; **Add as a moment**
puts it in the edit that is open.
"""

from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import ttk

from clipping.plan import slots as SL
from clipping.transcripts import index, search
from clipping.ui.theme import CURRENT as COLORS


class SearchWindow:
    def __init__(self, root, base_font=("TkDefaultFont", 10), on_open=None, on_add=None, threaded=True, query=""):
        self.root, self.base_font, self.threaded = root, base_font, threaded
        self.on_open, self.on_add = on_open, on_add
        self.hits: list[search.Hit] = []
        self.win = tk.Toplevel(root)
        self.win.title("Find a line")
        self.win.configure(background=COLORS["bg"])
        self.win.geometry("900x560")
        self.win.minsize(720, 440)
        st, f, C = ttk.Style(self.root), base_font, COLORS
        st.configure("Find.TFrame", background=C["bg"])
        st.configure("FindSub.TLabel", background=C["bg"], foreground=C["muted"], font=f)
        st.configure("FindHead.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 4, "bold"))
        page = ttk.Frame(self.win, style="Find.TFrame", padding=12)
        page.pack(fill="both", expand=True)
        ttk.Label(page, text="Find a line in any video", style="FindHead.TLabel").pack(anchor="w")
        ttk.Label(page, text='Type words, or a phrase in quotes like "six stars". Every video whose words were kept is searched.',
                  style="FindSub.TLabel").pack(anchor="w", pady=(0, 6))
        bar = ttk.Frame(page, style="Find.TFrame")
        bar.pack(fill="x")
        self.q = tk.StringVar(value=query)
        self.entry = ttk.Entry(bar, textvariable=self.q)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self.run())
        self.channel = tk.StringVar(value="Any channel")
        ttk.Combobox(bar, textvariable=self.channel, state="readonly", width=12,
                     values=["Any channel", *SL.CHANNELS]).pack(side="left", padx=6)
        self.creator = tk.StringVar()
        ttk.Combobox(bar, textvariable=self.creator, width=16, values=search.creators()).pack(side="left")
        ttk.Button(bar, text="Search", command=self.run).pack(side="left", padx=6)
        self.tree = ttk.Treeview(page, columns=("time", "video", "words"), show="headings", height=14)
        for c, w, t in (("time", 70, "Time"), ("video", 260, "Video"), ("words", 520, "Words around it")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, pady=8)
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        row = ttk.Frame(page, style="Find.TFrame")
        row.pack(fill="x")
        self.open_btn = ttk.Button(row, text="Open in Clip Editor", command=self.open_selected)
        self.open_btn.pack(side="left")
        self.add_btn = ttk.Button(row, text="Add as a moment", command=self.add_selected,
                                  state="normal" if on_add else "disabled")
        self.add_btn.pack(side="left", padx=6)
        self.rebuild_btn = ttk.Button(row, text="Rebuild the index", command=self.rebuild)
        self.rebuild_btn.pack(side="right")
        self.note = tk.StringVar(value=f"{index.count():,} lines in the index.")
        ttk.Label(page, textvariable=self.note, style="FindSub.TLabel", wraplength=860, justify="left").pack(anchor="w", pady=(6, 0))
        self.entry.focus_set()
        if query:
            self.run()

    def run(self):
        text = self.q.get().strip()
        ch = self.channel.get()
        self.hits = search.search(text, creator=self.creator.get().strip(), channel="" if ch == "Any channel" else ch)
        self.tree.delete(*self.tree.get_children())
        for i, h in enumerate(self.hits):
            self.tree.insert("", "end", iid=str(i), values=(h.time, os.path.basename(h.video_path), h.around))
        self.note.set(f"{len(self.hits)} moment(s) found." if self.hits else
                      ("Nothing found. If the video should be there, press Rebuild the index." if text else "Type something to find."))

    def selected(self) -> search.Hit | None:
        sel = self.tree.selection()
        return self.hits[int(sel[0])] if sel else None

    def open_selected(self):
        h = self.selected()
        if h is None:
            self.note.set("Pick a line in the list first.")
            return
        if not os.path.isfile(h.video_path):
            self.note.set("That video isn't on this computer any more.")
            return
        (self.on_open or open_in_editor)(h)

    def add_selected(self):
        h = self.selected()
        if h is None or not self.on_add:
            self.note.set("Pick a line in the list first.")
            return
        self.note.set(self.on_add(h) or "Added.")

    def rebuild(self):
        self.rebuild_btn.configure(state="disabled")
        self.note.set("Adding every transcript on this computer…")
        out: dict = {}

        def work():
            out["r"] = index.rebuild()

        def done():
            self.rebuild_btn.configure(state="normal")
            r = out["r"]
            self.note.set(f"Done: {r['files']} transcript file(s), {r['lines']:,} lines. {index.count():,} lines in the index.")

        if not self.threaded:
            work()
            done()
            return
        t = threading.Thread(target=work, daemon=True)
        t.start()
        poll = lambda: self.win.after(400, poll) if t.is_alive() else done()  # noqa: E731
        self.win.after(400, poll)


def open_in_editor(hit: search.Hit) -> None:
    """Start the Clip Editor on the video, at the time of the line."""
    from clipping.gui.home_app import launch
    launch("clip_editor.py", "--video", hit.video_path, "--at", f"{max(0.0, hit.start - 1):.2f}")
