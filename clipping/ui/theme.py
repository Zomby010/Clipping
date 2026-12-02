"""The look shared by all the Clipping apps: light or dark, and a colour per channel.

Your choice is kept in ``look_settings.json`` next to main.py (or ``$CLIPPING_LOOK_FILE``)
and is set on the Home screen. Every app reads it when its window opens.

Each app keeps its own ``COLORS`` dict; :func:`use` fills it in place, so code that
reads ``COLORS["card"]`` (or ``self.COLORS``) gets the chosen look without changes.
:data:`CURRENT` always holds the colours in use, for small widgets that have no app.
"""

from __future__ import annotations

import json
import os

REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODES = ("light", "dark")
DEFAULT_CHANNEL = ""                       # "" = no channel picked: the usual orange

# name -> accent colours. "accent" fills buttons (white text on it), "dark" is the
# pressed colour, "soft" a disabled button, "light" accent text on a dark page.
CHANNELS = {
    "": {"accent": "#e8590c", "dark": "#c2410c", "soft": "#f3b48f", "light": "#ff922b", "tint": "#fff4e6"},
    "Kids": {"accent": "#e67700", "dark": "#a85400", "soft": "#ffd59e", "light": "#fcc419", "tint": "#fff9db"},
    "Sports": {"accent": "#2b8a3e", "dark": "#1e6b2f", "soft": "#b2dfbb", "light": "#51cf66", "tint": "#ebfbee"},
    "GTA 6": {"accent": "#9c36b5", "dark": "#7a2690", "soft": "#e0b8ea", "light": "#e599f7", "tint": "#f8f0fc"},
}
CHANNEL_NAMES = [c for c in CHANNELS if c]

LIGHT = {
    "bg": "#f6f7f9",
    "card": "#ffffff",
    "text": "#1d2330",
    "muted": "#667085",
    "line": "#d0d5dd",
    "border": "#e3e6eb",
    "field": "#ffffff",
    "trough": "#e8eaee",
    "rail": "#e9ecf1",
    "rail_hover": "#dde2e9",
    "select": "#dbe4f0",
    "ok": "#12805c",
    "bad": "#c0262d",
    "warn": "#b54708",
    "log_bg": "#10141c",
    "log_fg": "#d7dde8",
    "player": "#10141c",
    "lane": "#eef0f3",
    "seg": "#fde3d3",
    "seg_text": "#1d2330",
    "react": "#e5dbff",
    "react_line": "#7048e8",
}

DARK = {
    "bg": "#141821",
    "card": "#1d2330",
    "text": "#e6e9ef",
    "muted": "#98a2b3",
    "line": "#3a4356",
    "border": "#2c3444",
    "field": "#252c3a",
    "trough": "#2a3140",
    "rail": "#191e28",
    "rail_hover": "#262d3b",
    "select": "#34405a",
    "ok": "#3ccf91",
    "bad": "#ff6b6b",
    "warn": "#f79009",
    "log_bg": "#0b0e14",
    "log_fg": "#d7dde8",
    "player": "#0b0e14",
    "lane": "#252c3a",
    "seg": "#6b3a1f",
    "seg_text": "#f1f3f7",
    "react": "#3b2f6b",
    "react_line": "#9775fa",
}


def look_file() -> str:
    return os.environ.get("CLIPPING_LOOK_FILE") or os.path.join(REPO_DIR, "look_settings.json")


def load(path: str | None = None) -> dict:
    """``{"mode": "light"|"dark", "channel": "" | "Kids" | "Sports" | "GTA 6"}``."""
    data = {"mode": "light", "channel": DEFAULT_CHANNEL}
    try:
        with open(path or look_file(), encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            if saved.get("mode") in MODES:
                data["mode"] = saved["mode"]
            if saved.get("channel") in CHANNELS:
                data["channel"] = saved["channel"]
    except (OSError, ValueError):
        pass
    return data


def save(data: dict, path: str | None = None) -> None:
    path = path or look_file()
    clean = {"mode": data.get("mode") if data.get("mode") in MODES else "light",
             "channel": data.get("channel") if data.get("channel") in CHANNELS else DEFAULT_CHANNEL}
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        pass


def palette(mode: str = "light", channel: str = DEFAULT_CHANNEL) -> dict:
    """Every colour the apps use, for this mode and channel."""
    base = dict(DARK if mode == "dark" else LIGHT)
    ch = CHANNELS.get(channel) or CHANNELS[DEFAULT_CHANNEL]
    dark = mode == "dark"
    base.update({
        "mode": "dark" if dark else "light",
        "channel": channel if channel in CHANNELS else DEFAULT_CHANNEL,
        "accent": ch["accent"],
        "accent_dark": ch["dark"],
        "accent_soft": ch["dark"] if dark else ch["soft"],
        # accent used as text or a thin line on the page
        "accent_fg": ch["light"] if dark else ch["dark"],
        "tint": base["field"] if dark else ch["tint"],
        "seg_line": ch["accent"],
        "seg_sel": ch["accent"],
    })
    return base


CURRENT: dict = palette()


def use(colors: dict | None = None, mode: str | None = None, channel: str | None = None) -> dict:
    """Pick the look (the saved one unless given) and fill ``colors`` in place."""
    saved = load() if mode is None or channel is None else {}
    pal = palette(mode if mode is not None else saved["mode"],
                  channel if channel is not None else saved["channel"])
    CURRENT.clear()
    CURRENT.update(pal)
    if colors is not None:
        colors.update(pal)
    return pal


def style_base(root, st, base_font, C: dict) -> None:
    """The ttk and Tk settings every app shares (fields, lists, scrollbars, menus),
    so the dark look has no white boxes left in it. Call after ``theme_use("clam")``."""
    root.configure(background=C["bg"])
    st.configure(".", background=C["bg"], foreground=C["text"], font=base_font,
                 bordercolor=C["border"], lightcolor=C["card"], darkcolor=C["border"],
                 troughcolor=C["trough"], fieldbackground=C["field"], selectbackground=C["accent"],
                 selectforeground="white", insertcolor=C["text"], focuscolor=C["accent"])
    st.map(".", foreground=[("disabled", C["muted"])])
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        st.configure(name, fieldbackground=C["field"], foreground=C["text"], insertcolor=C["text"],
                     bordercolor=C["line"], lightcolor=C["field"], darkcolor=C["field"],
                     arrowcolor=C["text"])
        st.map(name, fieldbackground=[("readonly", C["field"]), ("disabled", C["bg"])],
               foreground=[("disabled", C["muted"])], bordercolor=[("focus", C["accent"])],
               lightcolor=[("focus", C["accent"])])
    st.configure("TButton", background=C["card"], foreground=C["text"], bordercolor=C["line"],
                 lightcolor=C["card"], darkcolor=C["card"], focuscolor=C["accent"])
    st.map("TButton", background=[("pressed", C["rail_hover"]), ("active", C["rail"])],
           bordercolor=[("active", C["accent"])])
    st.configure("TMenubutton", background=C["card"], foreground=C["text"], bordercolor=C["line"],
                 lightcolor=C["card"], darkcolor=C["card"], arrowcolor=C["text"])
    st.map("TMenubutton", background=[("pressed", C["rail_hover"]), ("active", C["rail"])])
    for name in ("TCheckbutton", "TRadiobutton"):
        st.configure(name, indicatorbackground=C["field"], indicatorforeground=C["text"],
                     indicatormargin=(0, 0, 6, 0))
        st.map(name, indicatorbackground=[("selected", C["accent"]), ("active", C["rail"])],
               indicatorforeground=[("selected", "white")], background=[("active", C["bg"])])
    st.configure("Treeview", background=C["field"], fieldbackground=C["field"], foreground=C["text"],
                 bordercolor=C["border"])
    st.map("Treeview", background=[("selected", C["accent"])], foreground=[("selected", "white")])
    st.configure("Treeview.Heading", background=C["rail"], foreground=C["text"], bordercolor=C["border"],
                 relief="flat")
    st.map("Treeview.Heading", background=[("active", C["rail_hover"])])
    st.configure("TScrollbar", background=C["rail"], troughcolor=C["bg"], bordercolor=C["bg"],
                 arrowcolor=C["muted"], lightcolor=C["rail"], darkcolor=C["rail"])
    st.map("TScrollbar", background=[("active", C["rail_hover"])])
    st.configure("TScale", background=C["rail_hover"], troughcolor=C["trough"], bordercolor=C["line"],
                 lightcolor=C["rail_hover"], darkcolor=C["rail_hover"])
    st.map("TScale", background=[("active", C["accent"])])
    st.configure("TLabelframe", background=C["bg"], bordercolor=C["border"])
    st.configure("TLabelframe.Label", background=C["bg"], foreground=C["text"])
    st.configure("TSeparator", background=C["border"])
    st.configure("TPanedwindow", background=C["bg"])
    st.configure("TNotebook", background=C["bg"], borderwidth=0, bordercolor=C["border"],
                 lightcolor=C["bg"], darkcolor=C["bg"])
    st.configure("TNotebook.Tab", background=C["rail"], foreground=C["text"], bordercolor=C["border"],
                 lightcolor=C["rail"])
    st.map("TNotebook.Tab", background=[("selected", C["card"])], foreground=[("selected", C["accent_fg"])],
           lightcolor=[("selected", C["accent"])])
    st.configure("Horizontal.TProgressbar", troughcolor=C["trough"], background=C["accent"],
                 bordercolor=C["trough"], lightcolor=C["accent"], darkcolor=C["accent"])
    # Plain Tk widgets (text boxes, lists, drawing areas, pop-up lists and menus)
    for pattern, value in (
            ("*Text.background", C["field"]), ("*Text.foreground", C["text"]),
            ("*Text.insertBackground", C["text"]), ("*Text.selectBackground", C["accent"]),
            ("*Listbox.background", C["field"]), ("*Listbox.foreground", C["text"]),
            ("*Listbox.selectBackground", C["accent"]), ("*Listbox.selectForeground", "white"),
            ("*Canvas.background", C["card"]),
            ("*Menu.background", C["card"]), ("*Menu.foreground", C["text"]),
            ("*Menu.activeBackground", C["accent"]), ("*Menu.activeForeground", "white"),
            ("*TCombobox*Listbox.background", C["field"]), ("*TCombobox*Listbox.foreground", C["text"]),
            ("*TCombobox*Listbox.selectBackground", C["accent"]),
            ("*TCombobox*Listbox.selectForeground", "white"),
            ("*Toplevel.background", C["bg"]),
            ("*Label.foreground", C["text"]), ("*Button.foreground", C["text"]),
            ("*Button.activeBackground", C["rail_hover"]), ("*Button.activeForeground", C["text"]),
            ("*Radiobutton.foreground", C["text"]), ("*Radiobutton.activeForeground", C["text"]),
            ("*Radiobutton.selectColor", C["field"]), ("*Checkbutton.foreground", C["text"]),
            ("*Checkbutton.selectColor", C["field"])):
        root.option_add(pattern, value)


def accent_button(st, name: str, base_font, C: dict, padding=(22, 10), size_up: int = 2) -> None:
    """A filled button in the channel colour (Start, Download, Export ...)."""
    st.configure(name, font=(base_font[0], base_font[1] + size_up, "bold"), foreground="white",
                 background=C["accent"], padding=padding, borderwidth=0, bordercolor=C["accent"],
                 lightcolor=C["accent"], darkcolor=C["accent"], focuscolor="white")
    st.map(name, background=[("disabled", C["accent_soft"]), ("pressed", C["accent_dark"]),
                             ("active", C["accent_dark"])],
           foreground=[("disabled", "white")])


def accent_strip(parent, C: dict, height: int = 4):
    """A thin bar in the channel colour along the top of a window."""
    import tkinter as tk
    bar = tk.Frame(parent, height=height, background=C["accent"], highlightthickness=0, borderwidth=0)
    bar.pack(side="top", fill="x")
    return bar


def ui_font(root) -> tuple[str, int]:
    """A proportional font that is really there. Some Python builds give Tk only the
    old X11 fonts; asking those for "Ubuntu" silently returns a wide typewriter font."""
    import sys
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
