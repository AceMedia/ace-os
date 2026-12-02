"""The Ace notification sidebar and its dithered glass surface."""
import tkinter as tk

from . import theme as t

DITHER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def open_sidebar(panel, desktop, preferences, notes, position):
    current = getattr(panel, "ace_notifications", None)
    if current is not None and current.winfo_exists():
        current.destroy()
        return

    sidebar = t.app_window(desktop)
    panel.ace_notifications = sidebar
    sidebar.title("Notifications")
    sidebar.attributes("-alpha", 0.94)
    width = min(390, desktop.winfo_screenwidth() - 20)
    height = min(700, desktop.winfo_screenheight() - 74)
    edge = preferences.values["taskbar_edge"]
    x, y = position(panel, edge, width, height)
    if edge in {"top", "bottom"}:
        x = desktop.winfo_screenwidth() - width - 12
    sidebar.geometry(f"{width}x{height}+{x}+{y}")
    sidebar.bind("<Escape>", lambda _: sidebar.destroy())

    heading = tk.Frame(sidebar, bg=t.PANEL, padx=12, pady=8)
    heading.pack(fill="x")
    tk.Label(heading, text="NOTIFICATIONS", bg=t.PANEL, fg=t.INK, font=(t.PIXEL, 11)).pack(side="left")
    tk.Button(heading, text="×", command=sidebar.destroy, bg=t.PANEL,
              padx=10, font=(t.BODY, 15)).pack(side="right")
    surface = tk.Canvas(sidebar, height=54, bg=t.PANEL, highlightthickness=0)
    surface.pack(fill="x")

    def draw(_=None):
        surface.delete("all")
        width = surface.winfo_width()
        surface.configure(bg=t.PANEL)
        colours = (t.ORANGE, t.LIME, t.CYAN, t.VIOLET)
        base = surface.winfo_rgb(t.PANEL)
        palette = [surface.winfo_rgb(colour) for colour in colours]
        tint = ["#" + "".join(f"{round((.70 * a + .30 * b) / 257):02x}" for a, b in zip(base, ink))
                for ink in palette]
        for row, y in enumerate(range(0, 54, 4)):
            threshold = max(0, 14 - row)
            for col, x in enumerate(range(0, width, 4)):
                if DITHER[row % 4][col % 4] < threshold:
                    colour = tint[min(3, 4 * x // width)]
                    surface.create_rectangle(x, y, x + 1, y + 1, fill=colour, outline="")
    surface.bind("<Configure>", draw)
    sidebar.bind("<<AceThemeChanged>>", draw)

    actions = tk.Frame(sidebar, bg=t.PANEL, padx=12, pady=6)
    actions.pack(fill="x")
    update_action = getattr(desktop, "ace_open_updates", None)
    if update_action is not None:
        t.secondary_button(actions, text="Updates", command=update_action).pack(side="left")
    listing = tk.Listbox(sidebar, borderwidth=0, highlightthickness=0, activestyle="none",
                         bg=t.BG, fg=t.INK, font=(t.BODY, 12))
    listing.pack(fill="both", expand=True, padx=12, pady=(8, 12))

    def refresh():
        listing.delete(0, "end")
        for note in notes or ("You're all caught up.",):
            listing.insert("end", note)

    def clear():
        notes.clear()
        refresh()

    t.secondary_button(actions, text="Clear all", command=clear).pack(side="right")
    refresh()
    signal = desktop.ace_status.trace_add("write", lambda *_: sidebar.after_idle(refresh))
    sidebar.bind("<Destroy>", lambda event: desktop.ace_status.trace_remove("write", signal)
                 if event.widget is sidebar else None)
