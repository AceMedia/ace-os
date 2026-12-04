"""Ace Kit colour tokens and Tk control defaults."""
import tkinter as tk
from tkinter import font, ttk

from .chrome import rounded_frame
from . import pixel_keys, touch_layout

PALETTES = {
    "dark": ("#1c1a20", "#24212a", "#3a3540", "#f0ebf1", "#b0a9b6", "#3fd0e8", "#b2e33a", "#a98bff"),
    "light": ("#f3f0f4", "#e9e4eb", "#cfc7d1", "#2a252e", "#625b68", "#12677a", "#4d690b", "#6744a3"),
}
TOKEN_NAMES = ("BG", "PANEL", "LINE", "INK", "MUTED", "CYAN", "LIME", "VIOLET")
globals().update(zip(TOKEN_NAMES, PALETTES["dark"]))
ORANGE = "#f39510"
ON_ACCENT = "#211722"
# Field edge, keyboard focus and hover surface for each Kit colour scheme.
FIELD_COLOURS = {
    "dark": ("#766f7c", "#ffb34d", "#35303b"),
    "light": ("#817986", "#914600", "#ddd6df"),
}
BODY = "Bricolage Grotesque 96pt ExtraBold 96pt"
PIXEL = "Press Start 2P"
mode = "dark"



def primary_button(parent, **options):
    return pixel_keys.button(parent, "Primary", PIXEL, **options)


def secondary_button(parent, **options):
    return pixel_keys.button(parent, "Secondary", PIXEL, **options)

def defaults(root):
    edge, focus, hover = FIELD_COLOURS[mode]
    for pattern, value in {
        "*background": BG, "*foreground": INK, "*activeBackground": PANEL,
        "*activeForeground": INK, "*disabledForeground": MUTED, "*highlightBackground": LINE,
        "*highlightColor": ORANGE, "*insertBackground": INK, "*selectBackground": ORANGE,
        "*selectForeground": "#2a252e", "*Button.relief": "flat", "*Button.borderWidth": 1,
        "*Font": (BODY, 12),
        "*Checkbutton.selectColor": PANEL, "*Radiobutton.selectColor": PANEL,
        "*Scale.troughColor": LINE, "*Scale.sliderRelief": "flat",
        "*TCombobox*Listbox.background": PANEL, "*TCombobox*Listbox.foreground": INK,
        "*TCombobox*Listbox.selectBackground": ORANGE, "*TCombobox*Listbox.selectForeground": ON_ACCENT,
    }.items():
        root.option_add(pattern, value)
    for kind in ("Entry", "Text", "Spinbox", "Listbox", "Labelframe"):
        for option, value in {
            "background": PANEL, "relief": "flat", "borderWidth": 0,
            "highlightThickness": 2, "highlightBackground": edge, "highlightColor": focus,
        }.items():
            root.option_add(f"*{kind}.{option}", value)
    style = ttk.Style(root)
    if style.theme_use() != "clam":
        style.theme_use("clam")
    style.configure(".", background=PANEL, foreground=INK, fieldbackground=BG,
                    lightcolor=PANEL, darkcolor=LINE, bordercolor=LINE, arrowcolor=INK, troughcolor=BG)
    for name in ("TEntry", "TSpinbox", "TCombobox"):
        style.configure(name, padding=(8, 5), foreground=INK, fieldbackground=PANEL,
                        background=PANEL, bordercolor=edge, lightcolor=PANEL, darkcolor=PANEL,
                        arrowcolor=INK, insertcolor=INK, selectbackground=ORANGE, selectforeground=ON_ACCENT)
        style.map(name, foreground=[("disabled", MUTED), ("readonly", INK)],
                  fieldbackground=[("disabled", BG), ("readonly", PANEL)],
                  background=[("disabled", BG), ("active", hover)],
                  bordercolor=[("disabled", LINE), ("focus", focus), ("active", edge)],
                  lightcolor=[("focus", focus)], darkcolor=[("focus", focus)],
                  arrowcolor=[("disabled", MUTED), ("active", focus)])
    style.configure("TScrollbar", background=edge, troughcolor=BG, bordercolor=LINE,
                    lightcolor=edge, darkcolor=edge, gripcount=0, arrowcolor=INK)
    style.map("TScrollbar", background=[("pressed", focus), ("active", edge)],
              lightcolor=[("pressed", focus)], darkcolor=[("pressed", focus)],
              arrowcolor=[("pressed", BG)])
    style.configure("Ace.TNotebook", background=PANEL, borderwidth=0, tabmargins=0)
    style.configure("Ace.TNotebook.Tab", background=PANEL, foreground=INK,
                    borderwidth=0, bordercolor=LINE, lightcolor=PANEL, darkcolor=LINE,
                    padding=(14, 7), font=(BODY, 12))
    style.map("Ace.TNotebook.Tab", background=[("selected", ORANGE), ("active", LINE)],
              foreground=[("selected", "#211722")], expand=[("selected", (0, 0, 0, 0))])
    style.configure("Settings.Ace.TNotebook", background=PANEL, padding=0, borderwidth=0, tabmargins=0)
    style.layout("Settings.Ace.TNotebook.Tab", [
        ("Notebook.tab", {"sticky": "nsew", "children": [
            ("Notebook.padding", {"sticky": "nsew", "children": [
                ("Notebook.label", {"sticky": ""})]})]})])
    style.configure("Settings.Ace.TNotebook.Tab", padding=(0, 10), borderwidth=0,
                    lightcolor=LINE, darkcolor=LINE, bordercolor=LINE)
    style.map("Settings.Ace.TNotebook.Tab", padding=[("selected", (0, 10))], bordercolor=[("focus", focus)],
              lightcolor=[("focus", focus)], darkcolor=[("focus", focus)],
              background=[("selected", ORANGE), ("active", LINE)],
              foreground=[("selected", ON_ACCENT)])
    style.configure("TLabelframe", borderwidth=1, bordercolor=edge, lightcolor=edge, darkcolor=edge)
    style.configure("Treeview", background=BG, fieldbackground=BG, foreground=INK,
                    bordercolor=edge, lightcolor=edge, darkcolor=edge, borderwidth=1)
    style.configure("Treeview.Heading", background=PANEL, foreground=INK,
                    bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
    style.map("TButton", background=[("active", BG)], foreground=[("disabled", MUTED)])
    pixel_keys.configure(root, style, mode, ORANGE, ON_ACCENT, INK, MUTED, PANEL, LINE, focus)
    pixel_keys.configure_fields(root, style, PANEL, edge, focus, BG, INK, MUTED)
    style.configure("AceFiles.Treeview", background=BG, fieldbackground=BG, foreground=INK,
                    borderwidth=0, bordercolor=BG, lightcolor=BG, darkcolor=BG, rowheight=29, font=(BODY, 11))
    style.configure("AceFiles.Treeview.Heading", background=PANEL, foreground=INK,
                    bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL, padding=(8, 5),
                    font=(PIXEL, -9))
    style.map("AceFiles.Treeview.Heading", background=[("active", LINE)])
    style.map("AceFiles.Treeview", background=[("selected", ORANGE)],
              foreground=[("selected", "#211d25")])

    touch_layout.configure(root)
    touch_layout.rows(root._root())


def app_tabs(parent):
    """Use the whole header for equal, keyboard-operable page targets."""
    style_name = f"{parent.winfo_id()}.Settings.Ace.TNotebook"
    tabs = ttk.Notebook(parent, style=style_name)
    style = ttk.Style(tabs)
    style.layout(f"{style_name}.Tab", style.layout("Settings.Ace.TNotebook.Tab"))
    tabs.pack(fill="both", expand=True)
    tabs.enable_traversal()
    spacers = []
    captions = []
    typeface = font.Font(tabs, family=PIXEL, size=-11)
    style.configure(f"{style_name}.Tab", font=typeface)

    def add_page(name, **options):
        body = tk.Frame(tabs, bg=BG, borderwidth=0, highlightthickness=0, **options)
        spacer = tk.PhotoImage(master=tabs, width=1, height=1)
        spacers.append(spacer)
        caption = name.upper()
        captions.append(caption)
        tabs.add(body, text=caption, image=spacer, compound="center", underline=0)
        return body

    def fit(event):
        if not spacers:
            return
        width, remainder = divmod(event.width, len(spacers))
        size = max(4, min(11, (width - 4) // max(map(len, captions))))
        if typeface["size"] != -size:
            typeface.configure(size=-size)
        for index, image in enumerate(spacers):
            target = max(1, width + (index < remainder))
            if image.width() != target:
                image.configure(width=target)

    tabs.bind("<Configure>", fit)
    return tabs, add_page


def section_label(parent, text, colour=None):
    return tk.Label(parent, text=text.upper(), bg=parent["bg"], fg=colour or CYAN,
                    anchor="w", padx=0, font=(PIXEL, -9))


def accent_rule(parent):
    strip = tk.Frame(parent, height=2, bg=PANEL)
    for colour in (ORANGE, LIME, CYAN, VIOLET):
        tk.Frame(strip, width=1, height=2, bg=colour).pack(side="left", fill="x", expand=True)
    return strip


def apply(root, selected):
    global mode
    previous = PALETTES[mode]
    previous_fields = FIELD_COLOURS[mode]
    mode = selected
    palette = PALETTES[selected]
    globals().update(zip(TOKEN_NAMES, palette))
    defaults(root)
    replacements = dict(zip((*previous, *previous_fields), (*palette, *FIELD_COLOURS[selected])))

    def recolour(widget):
        for key in ("background", "foreground", "activebackground", "activeforeground",
                    "highlightbackground", "highlightcolor", "troughcolor", "disabledforeground", "insertbackground",
                    "selectcolor", "selectbackground", "selectforeground"):
            try:
                current = str(widget.cget(key))
                if current in replacements:
                    widget.configure(**{key: replacements[current]})
            except tk.TclError:
                pass
        # Tk keeps an already-opened combobox list outside Tkinter's child tree.
        if isinstance(widget, ttk.Combobox):
            listbox = f"{widget}.popdown.f.l"
            if widget.tk.call("winfo", "exists", listbox):
                widget.tk.call(listbox, "configure", "-background", PANEL, "-foreground", INK,
                               "-selectbackground", ORANGE, "-selectforeground", ON_ACCENT)
        for child in widget.winfo_children():
            recolour(child)

    if previous != palette:
        recolour(root)


def screen_size(window):
    size = getattr(window._root(), "ace_screen_size", None)
    return size if size is not None else (window.winfo_screenwidth(), window.winfo_screenheight())


def app_window(parent):
    window = tk.Toplevel(parent, bg=BG)
    preferences = getattr(parent._root(), "ace_appearance", None)
    rounded_frame(window, lambda: (
        0 if preferences.chrome.alive() else preferences.values["window_style"]["radius"]
    ) if preferences else 7)
    return window
