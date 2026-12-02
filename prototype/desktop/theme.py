"""Ace Kit colour tokens and Tk control defaults."""
import tkinter as tk
from tkinter import ttk

from .chrome import rounded_frame

PALETTES = {
    "dark": ("#1c1a20", "#24212a", "#3a3540", "#f0ebf1", "#b0a9b6", "#3fd0e8", "#b2e33a", "#a98bff"),
    "light": ("#f3f0f4", "#e9e4eb", "#cfc7d1", "#2a252e", "#625b68", "#12677a", "#4d690b", "#6744a3"),
}
TOKEN_NAMES = ("BG", "PANEL", "LINE", "INK", "MUTED", "CYAN", "LIME", "VIOLET")
globals().update(zip(TOKEN_NAMES, PALETTES["dark"]))
ORANGE = "#f39510"
BODY = "Bricolage Grotesque 96pt ExtraBold 96pt"
PIXEL = "Press Start 2P"
mode = "dark"



def primary_button(parent, **options):
    return tk.Button(parent, bg=ORANGE, fg="#211722", disabledforeground="#493221",
                     activebackground="#ffb34d", activeforeground="#211722",
                     relief="flat", borderwidth=1, **options)

def defaults(root):
    for pattern, value in {
        "*background": BG, "*foreground": INK, "*activeBackground": PANEL,
        "*activeForeground": INK, "*disabledForeground": MUTED, "*highlightBackground": LINE,
        "*highlightColor": ORANGE, "*insertBackground": INK, "*selectBackground": ORANGE,
        "*selectForeground": "#2a252e", "*Button.relief": "flat", "*Button.borderWidth": 1,
        "*Entry.relief": "flat", "*Entry.highlightThickness": 1, "*Font": (BODY, 12),
    }.items():
        root.option_add(pattern, value)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=PANEL, foreground=INK, fieldbackground=BG,
                    bordercolor=LINE, arrowcolor=INK, troughcolor=BG)
    style.map("TCombobox", fieldbackground=[("readonly", BG)], foreground=[("readonly", INK)])
    style.configure("Ace.TNotebook", background=PANEL, borderwidth=0, tabmargins=0)
    style.configure("Ace.TNotebook.Tab", background=PANEL, foreground=INK,
                    borderwidth=0, padding=(14, 7), font=(BODY, 12))
    style.map("Ace.TNotebook.Tab", background=[("selected", ORANGE), ("active", LINE)],
              foreground=[("selected", "#211722")], expand=[("selected", (0, 0, 0, 0))])
    style.map("TButton", background=[("active", BG)], foreground=[("disabled", MUTED)])
    style.configure("AceFiles.Treeview", background=BG, fieldbackground=BG, foreground=INK,
                    borderwidth=0, bordercolor=BG, lightcolor=BG, darkcolor=BG, rowheight=29, font=(BODY, 11))
    style.configure("AceFiles.Treeview.Heading", background=PANEL, foreground=INK,
                    bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
    style.map("AceFiles.Treeview", background=[("selected", ORANGE)],
              foreground=[("selected", "#211d25")])


def apply(root, selected):
    global mode
    previous = PALETTES[mode]
    mode = selected
    palette = PALETTES[selected]
    globals().update(zip(TOKEN_NAMES, palette))
    defaults(root)
    replacements = dict(zip(previous, palette))

    def recolour(widget):
        for key in ("background", "foreground", "activebackground", "activeforeground",
                    "highlightbackground", "disabledforeground", "insertbackground",
                    "selectcolor", "selectbackground", "selectforeground"):
            try:
                current = str(widget.cget(key))
                if current in replacements:
                    widget.configure(**{key: replacements[current]})
            except tk.TclError:
                pass
        for child in widget.winfo_children():
            recolour(child)

    if previous != palette:
        recolour(root)


def app_window(parent):
    window = tk.Toplevel(parent, bg=BG)
    preferences = getattr(parent._root(), "ace_appearance", None)
    rounded_frame(window, lambda: (
        0 if preferences.chrome.alive() else preferences.values["window_style"]["radius"]
    ) if preferences else 7)
    return window
