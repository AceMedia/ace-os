"""Ace System Monitor for live CPU, memory and process information."""
from collections import deque
import os
from pathlib import Path
import subprocess
import tkinter as tk
from tkinter import ttk

from . import theme as t, widgets


def cpu_times():
    first = Path("/proc/stat").read_text().splitlines()[0]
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
    tk.Entry(filters, textvariable=search, bg=t.PANEL, fg=t.INK,
             insertbackground=t.INK).pack(side="left", fill="x", expand=True, padx=(0, 12), ipady=3)
    sort = tk.StringVar(value="CPU avg")
    chooser = ttk.Combobox(filters, values=("CPU avg", "Memory"), textvariable=sort,
                           width=9, state="readonly")
    chooser.pack(side="right")
    table = tk.Frame(frame, bg=t.BG)
    table.pack(fill="both", expand=True)
    style = ttk.Style(window)
    style.configure("AceMonitor.Treeview", background=t.PANEL, foreground=t.INK,
                    fieldbackground=t.PANEL, rowheight=24)
    style.map("AceMonitor.Treeview", background=[("selected", t.ORANGE)],
              foreground=[("selected", t.BG)])
    columns = ("pid", "name", "user", "cpu", "memory")
    tree = ttk.Treeview(table, show="headings", columns=columns, style="AceMonitor.Treeview")
    for key, title, width in zip(columns, ("PID", "Process", "User", "CPU avg %", "Memory %"),
                                 (65, 200, 105, 85, 85)):
        tree.heading(key, text=title)
        tree.column(key, width=width, minwidth=48, stretch=key == "name")
    scrollbar = ttk.Scrollbar(table, command=tree.yview)
    scrollbar.pack(side="right", fill="y")
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(fill="both", expand=True)

    history = deque(maxlen=60)
    previous = None
    processes = []

    def display_rows(*_):
        query = search.get().strip().casefold()
        column = 3 if sort.get() == "CPU avg" else 4
        visible = sorted((row for row in processes if query in " ".join(row[:3]).casefold()),
                         key=lambda row: row[column], reverse=True)
        selected = set(tree.selection())
        fraction = tree.yview()[0]
        tree.delete(*tree.get_children())
        for pid, name, user, cpu, memory in visible:
            tree.insert("", "end", iid=pid, values=(pid, name, user, f"{cpu:.1f}", f"{memory:.1f}"))
        tree.selection_set(*(row[0] for row in visible if row[0] in selected))
        tree.yview_moveto(fraction)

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

    def update():
        nonlocal previous, processes
        try:
            total, idle = cpu_times()
            if previous and total > previous[0]:
                percent = 100 * (1 - (idle - previous[1]) / (total - previous[0]))
                history.append(max(0, min(100, percent)))
            previous = total, idle
            memory, _ = widgets.system()
            cpu = f"CPU {history[-1]:.0f}%" if history else "Sampling CPU…"
            stats.set(f"{cpu}    /    {memory}")
            processes = process_snapshot()
            display_rows()
            draw_graph()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            stats.set(f"System data unavailable: {error}")
        window.after(1800, update)

    graph.bind("<Configure>", draw_graph)
    search.trace_add("write", display_rows)
    chooser.bind("<<ComboboxSelected>>", display_rows)
    update()


if __name__ == "__main__":
    app = tk.Tk()
    open_monitor(app)
    app.mainloop()
