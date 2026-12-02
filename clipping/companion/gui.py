"""
clipping.companion.gui — the Phone window (upgrade phase 12), opened from Home.

Start the phone page, scan the QR code with your phone (on the same home Wi-Fi), and stop it again.
**New key** changes the key, so an old QR code stops working.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from clipping.companion import server
from clipping.ui.theme import CURRENT as COLORS

SAME_WIFI = ("This works only on the same Wi-Fi as the laptop. The page can't be reached from outside your home, "
             "and every request needs the key in the QR code.")
TAILSCALE = ("Away from home? Tailscale (free) can reach the same page from anywhere. It is not installed or turned on "
             "by this app; if you want it, install it yourself and open the same address on your Tailscale name.")


def qr_image(url: str, size: int = 260):
    """The QR code for ``url`` as a PIL image."""
    import qrcode
    qr = qrcode.QRCode(border=2, box_size=8)
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB").resize((size, size))


class PhoneWindow:
    def __init__(self, root, base_font=("TkDefaultFont", 10), companion: server.Companion | None = None):
        self.root, self.base_font = root, base_font
        self.companion = companion or server.Companion()
        self._qr = None
        self.win = tk.Toplevel(root)
        self.win.title("Phone")
        self.win.configure(background=COLORS["bg"])
        self.win.geometry("520x640")
        st, f, C = ttk.Style(self.root), base_font, COLORS
        st.configure("Ph.TFrame", background=C["bg"])
        st.configure("PhHead.TLabel", background=C["bg"], foreground=C["text"], font=(f[0], f[1] + 6, "bold"))
        st.configure("PhSub.TLabel", background=C["bg"], foreground=C["muted"], font=f)
        page = ttk.Frame(self.win, style="Ph.TFrame", padding=14)
        page.pack(fill="both", expand=True)
        ttk.Label(page, text="Phone", style="PhHead.TLabel").pack(anchor="w")
        ttk.Label(page, text="See today's plan on your phone, watch each Short, then Approve, Fix later or Post.",
                  style="PhSub.TLabel", wraplength=470, justify="left").pack(anchor="w", pady=(0, 6))
        ttk.Label(page, text=SAME_WIFI, style="PhSub.TLabel", wraplength=470, justify="left").pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(page, style="Ph.TFrame")
        row.pack(fill="x")
        self.toggle = ttk.Button(row, text="Start", command=self.toggle_server)
        self.toggle.pack(side="left")
        self.newkey = ttk.Button(row, text="New key", command=self.change_key)
        self.newkey.pack(side="left", padx=8)
        self.qr_label = tk.Label(page, background=COLORS["bg"])
        self.qr_label.pack(pady=10)
        self.url = tk.StringVar()
        entry = ttk.Entry(page, textvariable=self.url, state="readonly")
        entry.pack(fill="x")
        self.note = tk.StringVar()
        ttk.Label(page, textvariable=self.note, style="PhSub.TLabel", wraplength=470, justify="left").pack(anchor="w", pady=(8, 0))
        ttk.Label(page, text=TAILSCALE, style="PhSub.TLabel", wraplength=470, justify="left").pack(anchor="w", pady=(14, 0))
        self.refresh()

    def refresh(self):
        running = self.companion.running
        self.toggle.configure(text="Stop" if running else "Start")
        if running:
            url = self.companion.url
            self.url.set(url)
            try:
                from PIL import ImageTk
                self._qr = ImageTk.PhotoImage(qr_image(url), master=self.root)
                self.qr_label.configure(image=self._qr)
            except Exception:  # noqa: BLE001
                self.qr_label.configure(image="", text="(The QR code could not be drawn. Type the address on your phone.)")
            self.note.set("Running. Scan the code with your phone's camera.")
        else:
            self.url.set("")
            self._qr = None
            self.qr_label.configure(image="", text="")

    def toggle_server(self):
        try:
            if self.companion.running:
                self.companion.stop()
                self.note.set("Stopped.")
            else:
                self.companion.start()
        except server.CompanionError as e:
            self.note.set(str(e))
        self.refresh()

    def change_key(self):
        server.new_key()
        self.note.set("New key made. Scan the code again; the old one no longer works.")
        self.refresh()
