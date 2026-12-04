"""The Ace notification sidebar and its dithered glass surface."""
import tkinter as tk
from tkinter import ttk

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
    screen_width, screen_height = t.screen_size(desktop)
    width = min(390, max(1, screen_width - 20))
    height = min(700, max(1, screen_height - 74))
    edge = preferences.values["taskbar_edge"]
    x, y = position(panel, edge, width, height)
    if edge in {"top", "bottom"}:
        x = max(0, screen_width - width - 12)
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
    search = tk.StringVar(master=sidebar)
    tk.Label(sidebar, text="Filter notifications", bg=t.PANEL, fg=t.MUTED,
             anchor="w").pack(fill="x", padx=12, pady=(8, 2))
    entry = ttk.Entry(sidebar, textvariable=search)
    entry.pack(fill="x", padx=12)
    def clear_search(_):
        search.set("")
        return "break"

    entry.bind("<Escape>", clear_search)
    sidebar.bind("<Control-f>", lambda _: entry.focus_set())

    content = tk.Frame(sidebar, bg=t.BG)
    content.pack(fill="both", expand=True, padx=12, pady=(8, 12))
    listing = tk.Listbox(content, borderwidth=0, highlightthickness=0, activestyle="none",
                         bg=t.BG, fg=t.INK, font=(t.BODY, 12), exportselection=False)
    scroll = ttk.Scrollbar(content, command=listing.yview)
    scroll.pack(side="right", fill="y")
    listing.configure(yscrollcommand=scroll.set)
    listing.pack(side="left", fill="both", expand=True)

    visible = []
    previous = ()
    pending = None

    def refresh(*_):
        nonlocal previous, visible, pending
        if pending is not None:
            sidebar.after_cancel(pending)
            pending = None
        query = search.get().strip().casefold()
        visible = [index for index, note in enumerate(notes) if query in note.casefold()]
        fresh = tuple(notes[index] for index in visible)
        display = fresh or (("No matching notifications." if query else "You're all caught up."),)
        if display == previous:
            return
        if not query and previous and fresh and fresh[1:] == previous[:len(fresh)-1]:
            top = listing.nearest(0)
            listing.insert(0, fresh[0])
            if listing.size() > len(fresh):
                listing.delete(len(fresh), "end")
            if top:
                listing.yview(top + 1)
        else:
            selected = listing.curselection()
            note = previous[selected[0]] if selected and selected[0] < len(previous) else None
            listing.delete(0, "end")
            listing.insert("end", *display)
            if note in fresh:
                row = fresh.index(note)
                listing.selection_set(row)
                listing.activate(row)
                listing.see(row)
        previous = display

    def schedule(*_):
        nonlocal pending
        if pending is None:
            pending = sidebar.after_idle(refresh)

    def selected_index():
        if pending is not None:
            refresh()
        current = listing.curselection()
        return visible[current[0]] if current and current[0] < len(visible) else None

    def copy_selected(_=None):
        index = selected_index()
        if index is not None:
            sidebar.clipboard_clear()
            sidebar.clipboard_append(notes[index])
        return "break"

    def dismiss(_=None):
        index = selected_index()
        if index is not None:
            del notes[index]
            refresh()
        return "break"

    def clear():
        notes.clear()
        refresh()

    menu = tk.Menu(listing, tearoff=False)
    menu.add_command(label="Copy notification", command=copy_selected)
    menu.add_command(label="Dismiss notification", command=dismiss)

    def context(event):
        row = listing.nearest(event.y)
        if row < len(visible) and listing.bbox(row):
            x, y, width, height = listing.bbox(row)
            if y <= event.y < y + height:
                listing.selection_clear(0, "end")
                listing.selection_set(row)
                try:
                    menu.tk_popup(event.x_root, event.y_root)
                finally:
                    menu.grab_release()
        return "break"

    listing.bind("<Button-3>", context)
    listing.bind("<Control-c>", copy_selected)
    listing.bind("<Delete>", dismiss)
    search.trace_add("write", refresh)
    t.secondary_button(actions, text="Clear all", command=clear).pack(side="right")
    refresh()
    signal = desktop.ace_status.trace_add("write", schedule)

    def close(event):
        if event.widget is sidebar:
            if pending is not None:
                sidebar.after_cancel(pending)
            desktop.ace_status.trace_remove("write", signal)

    sidebar.bind("<Destroy>", close)
