"""Ace System Monitor for live CPU, memory and process information."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import tkinter as tk
from tkinter import ttk

from . import theme as t, widgets


def cpu_times():
    with Path("/proc/stat").open() as stats:
        first = stats.readline()
    counters = list(map(int, first.split()[1:9]))
    return sum(counters), counters[3] + counters[4]


def process_snapshot():
    result = subprocess.check_output(
        ["ps", "-e", "-o", "pid=,user:24=,pcpu=,pmem=,comm="],
        text=True, env={**os.environ, "LC_ALL": "C"}, timeout=2)
    rows = []
    for line in result.splitlines():
        pid, user, cpu, memory, name = line.split(None, 4)
        rows.append((pid, name, user, float(cpu), float(memory)))
    return rows


def open_monitor(window, parent=None):
    if parent is None:
        window.title("Ace System Monitor")
        window.configure(bg=t.BG)
        window.geometry(f"{min(790, window.winfo_screenwidth() - 26)}x"
                        f"{min(535, window.winfo_screenheight() - 95)}")
    frame = tk.Frame(parent or window, bg=t.BG, padx=20, pady=16)
    frame.pack(fill="both", expand=True)
    if parent is not None:
        tk.Label(frame, text="SYSTEM MONITOR", bg=t.BG, fg=t.ORANGE,
                 font=(t.PIXEL, 12)).pack(anchor="w")
    stats = tk.StringVar(value="Collecting system data…")
    tk.Label(frame, textvariable=stats, bg=t.BG, fg=t.INK,
             font=(t.BODY, 14)).pack(anchor="w", pady=(8, 4))
    graph = tk.Canvas(frame, bg=t.PANEL, height=54, borderwidth=0, highlightthickness=0)
    graph.pack(fill="x", pady=(0, 9))
    filters = tk.Frame(frame, bg=t.BG)
    filters.pack(fill="x", pady=(0, 8))
    tk.Label(filters, text="Filter", bg=t.BG, fg=t.MUTED,
             font=(t.BODY, 12)).pack(side="left", padx=(0, 6))
    search = tk.StringVar()
    ttk.Entry(filters, textvariable=search).pack(side="left", fill="x", expand=True, padx=(0, 12))
    sort = tk.StringVar(value="CPU avg")
    paused = tk.BooleanVar(master=frame)
    pause = ttk.Checkbutton(filters, text="Pause", variable=paused)
    pause.pack(side="right", padx=(10, 0))
    chooser = ttk.Combobox(filters, values=("CPU avg", "Memory", "PID"), textvariable=sort,
                           width=9, state="readonly")
    chooser.pack(side="right")
    table = tk.Frame(frame, bg=t.BG)
    table.pack(fill="both", expand=True)
    style_name = "Monitor.AceFiles.Treeview"
    ttk.Style(window).configure(style_name, rowheight=24)
    columns = ("pid", "name", "user", "cpu", "memory")
    tree = ttk.Treeview(table, show="headings", columns=columns, style=style_name)
    for key, title, width in zip(columns, ("PID", "Process", "User", "CPU avg %", "Memory %"),
                                 (65, 200, 105, 112, 112)):
        tree.heading(key, text=title)
        tree.column(key, width=width, minwidth=48, stretch=key == "name")
    scrollbar = ttk.Scrollbar(table, command=tree.yview)
    scrollbar.pack(side="right", fill="y")
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(fill="both", expand=True)

    history = deque(maxlen=60)
    previous = None
    processes = []
    counter = tk.Label(frame, anchor="w", bg=t.BG, fg=t.MUTED)
    counter.pack(fill="x")
    executor = ThreadPoolExecutor(max_workers=1)
    pending = None

    def close(event):
        if event.widget is frame:
            if pending is not None:
                frame.after_cancel(pending)
            executor.shutdown(wait=False, cancel_futures=True)

    frame.bind("<Destroy>", close, add="+")

    def display_rows(*_):
        query = search.get().strip().casefold()
        column = {"CPU avg": 3, "Memory": 4, "PID": 0}[sort.get()]
        visible = sorted((row for row in processes if query in " ".join(row[:3]).casefold()),
                         key=lambda row: int(row[0]) if column == 0 else row[column],
                         reverse=column != 0)
        counter.configure(text=f"{len(visible)} of {len(processes)} processes")
        existing = set(tree.get_children())
        wanted = [row[0] for row in visible]
        stale = existing.difference(wanted)
        if stale:
            tree.delete(*stale)
        for pid, name, user, cpu, memory in visible:
            values = (pid, name, user, f"{cpu:.1f}", f"{memory:.1f}")
            if pid not in existing:
                tree.insert("", "end", iid=pid, values=values)
            elif tuple(map(str, tree.item(pid, "values"))) != values:
                tree.item(pid, values=values)
        if list(tree.get_children()) != wanted:
            tree.set_children("", *wanted)

    def copy_row(_=None):
        rows = [tree.item(pid, "values") for pid in tree.selection()]
        if rows:
            tree.clipboard_clear()
            tree.clipboard_append("\n".join("\t".join(map(str, row)) for row in rows))
        return "break"

    tree.bind("<Control-c>", copy_row)
    copy_menu = tk.Menu(tree, tearoff=False)
    copy_menu.add_command(label="Copy process details", command=copy_row)

    def context(event):
        pid = tree.identify_row(event.y)
        if pid:
            tree.selection_set(pid)
            copy_menu.tk_popup(event.x_root, event.y_root)

    tree.bind("<Button-3>", context)

    def draw_graph(_=None):
        graph.delete("cpu")
        width, height = graph.winfo_width(), graph.winfo_height()
        x_step = width / history.maxlen
        start = history.maxlen - len(history)
        for i, usage in enumerate(history, start):
            x = i * x_step
            graph.create_rectangle(x, height - max(1, usage * height / 100),
                                   x + max(1, x_step - 2), height,
                                   fill=t.CYAN, outline="", tags="cpu")

    def collect():
        return cpu_times(), widgets.system()[0], process_snapshot()

    def update():
        nonlocal pending
        pending = None
        if paused.get() or not frame.winfo_viewable():
            return
        future = executor.submit(collect)
        pending = frame.after(60, finish, future)

    def finish(future):
        nonlocal previous, processes, pending
        if not future.done():
            pending = frame.after(60, finish, future)
            return
        pending = None
        if paused.get() or not frame.winfo_viewable():
            return
        try:
            (total, idle), memory, processes = future.result()
            if previous and total > previous[0]:
                percent = 100 * (1 - (idle - previous[1]) / (total - previous[0]))
                history.append(max(0, min(100, percent)))
            previous = total, idle
            cpu = f"CPU {history[-1]:.0f}%" if history else "Sampling CPU…"
            stats.set(f"{cpu}    /    {memory}")
            display_rows()
            draw_graph()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            stats.set(f"System data unavailable: {error}")
        pending = frame.after(1800, update)

    def resume(_event=None):
        nonlocal pending
        if pending is None and not paused.get() and frame.winfo_viewable():
            pending = frame.after_idle(update)

    pause.configure(command=resume)
    frame.bind("<Map>", resume, add="+")
    frame.bind("<Visibility>", resume, add="+")
    graph.bind("<Configure>", draw_graph)
    search.trace_add("write", display_rows)
    chooser.bind("<<ComboboxSelected>>", display_rows)
    pending = frame.after_idle(update)


if __name__ == "__main__":
    from .appearance import Appearance

    app = tk.Tk()
    t.apply(app, Appearance().values["theme"])
    open_monitor(app)
    app.mainloop()
