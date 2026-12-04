"""Desktop widget layout, sampling and editor."""
from collections import deque
from pathlib import Path
import shutil
import tkinter as tk
from tkinter import ttk
from uuid import uuid4

from . import theme as t

KINDS = ("CPU", "Memory", "Storage")
STYLES = ("Value", "Bar", "Line")
DEFAULTS = (
    {"id": "memory", "kind": "Memory", "style": "Value", "x": 18, "y": 18},
    {"id": "storage", "kind": "Storage", "style": "Value", "x": 18, "y": 192},
)
SIZES = {"Compact": (192, 112), "Standard": (248, 138), "Large": (352, 192)}
DEFAULT_SIZE = "Standard"
WIDTH, HEIGHT = SIZES[DEFAULT_SIZE]
GRID = 16


def normalise(records):
    cleaned = []
    if not isinstance(records, list):
        return list(DEFAULTS)
    known = set()
    for item in records[:12]:
        if not isinstance(item, dict):
            continue
        key = item.get("id")
        if (not isinstance(key, str) or not key or key in known or
                item.get("kind") not in KINDS or item.get("style") not in STYLES or
                any(type(item.get(field)) is not int for field in ("x", "y"))):
            continue
        size = item.get("size")
        if not isinstance(size, str) or size not in SIZES:
            size = DEFAULT_SIZE
        cleaned.append({**item, "x": max(0, item["x"]), "y": max(0, item["y"]), "size": size})
        known.add(key)
    return cleaned


def snap_to_widgets(x, y, width, height, neighbours, clamp):
    grid_x, grid_y = clamp(round(x / GRID) * GRID, round(y / GRID) * GRID)
    targets_x, targets_y = [], []
    for left, top, other_width, other_height in neighbours:
        # Include adjacent edges and aligned leading edges when the cards are nearby.
        if top - height - 2 * GRID <= y <= top + other_height + 2 * GRID:
            targets_x.extend((left - width - GRID, left, left + other_width + GRID))
        if left - width - 2 * GRID <= x <= left + other_width + 2 * GRID:
            targets_y.extend((top - height - GRID, top, top + other_height + GRID))

    def nearest(position, targets, fallback):
        return min((target for target in targets if abs(target - position) <= GRID // 2),
                   key=lambda target: (abs(target - position), target), default=fallback)

    snap_x = nearest(x, [target for target in targets_x if clamp(target, grid_y)[0] == target], grid_x)
    snap_y = nearest(y, [target for target in targets_y if clamp(grid_x, target)[1] == target], grid_y)
    return snap_x, snap_y


class DesktopWidgets:
    def __init__(self, backdrop, appearance):
        self.backdrop = backdrop
        self.appearance = appearance
        self.cards = {}
        self.painted = {}
        self.samples = {kind: deque(maxlen=40) for kind in KINDS}
        self.values = {}
        self.cpu = None
        self.sample_timer = None
        self.editing = False
        self.drag = None
        self.editor_update = lambda: None
        self.backdrop.bind("<Configure>", lambda _: self.place(), add="+")
        self.backdrop.winfo_toplevel().bind("<<AcePanelReservation>>", lambda _: self.place(), add="+")
        self.backdrop.bind("<Map>", self.refresh_sampling, add="+")
        self.backdrop.bind("<Unmap>", self.refresh_sampling, add="+")
        self.update()

    @property
    def records(self):
        return self.appearance.values["desktop_widgets"]

    def save(self, records):
        self.appearance.update("desktop_widgets", records)
        self.editor_update()

    def refresh_sampling(self, _event=None):
        if self.records and self.backdrop.winfo_viewable():
            if self.sample_timer is None:
                self.sample_timer = self.backdrop.after_idle(self.sample)
        elif self.sample_timer is not None:
            self.backdrop.after_cancel(self.sample_timer)
            self.sample_timer = None

    def sample(self):
        self.sample_timer = None
        if self.records and self.backdrop.winfo_viewable():
            readers = {"CPU": self.read_cpu, "Memory": self.read_memory, "Storage": self.read_storage}
            for kind in {item["kind"] for item in self.records}:
                try:
                    result = readers[kind]()
                    if result is not None:
                        self.values[kind] = result
                        self.samples[kind].append(max(0, min(1, result[0])))
                except (OSError, ValueError, KeyError, ZeroDivisionError):
                    continue
            self.paint()
            self.sample_timer = self.backdrop.after(1500, self.sample)

    def read_cpu(self):
        with Path("/proc/stat").open() as stats:
            fields = list(map(int, stats.readline().split()[1:9]))
        total, idle = sum(fields), sum(fields[3:5])
        previous, self.cpu = self.cpu, (total, idle)
        if previous and total > previous[0]:
            fraction = 1 - (idle - previous[1]) / (total - previous[0])
            return fraction, f"{fraction * 100:.0f}% used"
        return None

    @staticmethod
    def read_memory():
        memory = {}
        for row in Path("/proc/meminfo").read_text().splitlines():
            name, _, value = row.partition(":")
            if name in ("MemTotal", "MemAvailable"):
                memory[name] = int(value.split()[0])
        used = memory["MemTotal"] - memory["MemAvailable"]
        return used / memory["MemTotal"], f"{used / 1048576:.1f} GiB used"

    @staticmethod
    def read_storage():
        disk = shutil.disk_usage(Path.home())
        return disk.used / disk.total, f"{disk.free / 1024**3:.1f} GiB free"

    def paint(self):
        for item in self.records:
            if item["id"] not in self.cards:
                continue
            _, title, value, chart = self.cards[item["id"]]
            kind, style = item["kind"], item["style"]
            accent = {"CPU": t.ORANGE, "Memory": t.CYAN, "Storage": t.LIME}[kind]
            text = self.values.get(kind, (0, "Waiting for data"))[1]
            w, h = max(1, chart.winfo_width()), max(1, chart.winfo_height())
            values = self.samples[kind]
            if style == "Line":
                data = tuple(values)
            elif style == "Bar" and values:
                data = (values[-1],)
            else:
                data = ()
            state = (text, style, data, accent, t.LINE, w, h)
            if self.painted.get(item["id"]) == state:
                continue
            self.painted[item["id"]] = state
            title.configure(fg=accent)
            value.configure(text=text)
            chart.delete("all")
            if not data:
                continue
            if style == "Bar":
                chart.create_rectangle(0, 8, w, h - 8, fill=t.LINE, outline="")
                chart.create_rectangle(0, 8, w * data[0], h - 8, fill=accent, outline="")
            elif len(data) > 1:
                points = [coord for i, sample in enumerate(data)
                          for coord in (i * (w - 1) / (len(data) - 1), (1 - sample) * (h - 4) + 2)]
                chart.create_line(*points, fill=accent, width=2)

    def place(self):
        for item in self.records:
            if item["id"] in self.cards and (not self.drag or self.drag[0] != item["id"]):
                x, y, width, height = self.geometry(item)
                self.cards[item["id"]][0].place(x=x, y=y, width=width, height=height)

    def bounds(self):
        edge = self.appearance.values["taskbar_edge"]
        fallback = 140 if edge in {"left", "right"} else 42
        measured_edge, measured_size = getattr(self.backdrop.winfo_toplevel(), "ace_panel_reserved",
                                                (edge, fallback))
        reserved = measured_size if measured_edge == edge else fallback
        if self.appearance.values.get("autohide"):
            reserved = 0
        left = reserved if edge == "left" else 0
        top = reserved if edge == "top" else 0
        right = self.backdrop.winfo_width() - (reserved if edge == "right" else 0)
        bottom = self.backdrop.winfo_height() - (reserved if edge == "bottom" else 0)
        return left, top, right, bottom

    def clamp(self, x, y, width, height):
        left, top, right, bottom = self.bounds()
        return max(left, min(x, right - width)), max(top, min(y, bottom - height))

    def geometry(self, item):
        left, top, right, bottom = self.bounds()
        width, height = SIZES[item.get("size", DEFAULT_SIZE)]
        width, height = min(width, max(1, right - left)), min(height, max(1, bottom - top))
        x, y = self.clamp(item["x"], item["y"], width, height)
        return x, y, width, height

    def update(self):
        keys = {item["id"] for item in self.records}
        for key in self.cards.keys() - keys:
            self.cards.pop(key)[0].destroy()
            self.painted.pop(key, None)
        for item in self.records:
            key = item["id"]
            if key in self.cards:
                continue
            box = tk.Frame(self.backdrop, bg=t.PANEL, padx=12, pady=10)
            title = tk.Label(box, text=item["kind"].upper(), bg=t.PANEL, font=(t.PIXEL, 10))
            title.pack(anchor="w")
            value = tk.Label(box, bg=t.PANEL, fg=t.INK, font=(t.BODY, 21))
            value.pack(anchor="w", pady=(7, 4))
            chart = tk.Canvas(box, bg=t.PANEL, highlightthickness=0)
            chart.pack(fill="both", expand=True)
            chart.bind("<Configure>", lambda _: self.paint())
            self.cards[key] = box, title, value, chart
            for control in self.cards[key]:
                control.bind("<ButtonPress-1>", lambda event, key=key: self.begin(key, event))
                control.bind("<Button-3>", self.context)
                control.bind("<B1-Motion>", self.move)
                control.bind("<ButtonRelease-1>", self.end)
        self.place()
        self.paint()
        self.refresh_sampling()

    def context(self, event):
        self.drag = None
        self.backdrop.event_generate("<Button-3>", x=event.x_root-self.backdrop.winfo_rootx(),
                                     y=event.y_root-self.backdrop.winfo_rooty())
        return "break"

    def begin(self, key, event):
        if self.editing:
            box = self.cards[key][0]
            self.drag = key, event.x_root - box.winfo_x(), event.y_root - box.winfo_y()
            box.lift()

    def move(self, event):
        if self.drag:
            key, x, y = self.drag
            positions = {item["id"]: self.geometry(item) for item in self.records}
            _, _, width, height = positions.pop(key)
            next_x, next_y = snap_to_widgets(event.x_root - x, event.y_root - y, width, height,
                                            positions.values(),
                                            lambda px, py: self.clamp(px, py, width, height))
            self.cards[key][0].place_configure(x=next_x, y=next_y)

    def end(self, event):
        if self.drag:
            self.move(event)
            key, _, _ = self.drag
            box = self.cards[key][0]
            self.backdrop.update_idletasks()
            self.drag = None
            self.save([{**item, "x": box.winfo_x(), "y": box.winfo_y()} if item["id"] == key else item
                       for item in self.records])

    def populate(self, parent):
        tk.Label(parent, text="DESKTOP WIDGETS", font=(t.PIXEL, 9)).pack(anchor="w", pady=(8, 6))
        viewport = tk.Frame(parent)
        viewport.pack(fill="both", expand=True)
        listing = tk.Listbox(viewport, height=5, exportselection=False)
        scroll = ttk.Scrollbar(viewport, command=listing.yview)
        scroll.pack(side="right", fill="y")
        listing.configure(yscrollcommand=scroll.set)
        listing.pack(side="left", fill="both", expand=True)
        row = tk.Frame(parent)
        row.pack(fill="x", pady=8)
        kind = ttk.Combobox(row, values=KINDS, state="readonly", width=9)
        kind.set(KINDS[0])
        for column in range(3):
            row.columnconfigure(column, weight=1, uniform="widget-choices")
        kind.grid(row=0, column=0, sticky="ew")
        style = ttk.Combobox(row, values=STYLES, state="readonly", width=8)
        style.set(STYLES[0])
        style.grid(row=0, column=1, padx=6, sticky="ew")
        size = ttk.Combobox(row, values=tuple(SIZES), state="readonly", width=10)
        size.set(DEFAULT_SIZE)
        size.grid(row=0, column=2, sticky="ew")

        def select(_event):
            selected = listing.curselection()
            if selected:
                item = self.records[selected[0]]
                kind.set(item["kind"])
                style.set(item["style"])
                size.set(item.get("size", DEFAULT_SIZE))

        listing.bind("<<ListboxSelect>>", select)

        def refresh():
            if not listing.winfo_exists():
                return
            selected = listing.curselection()
            listing.delete(0, "end")
            for item in self.records:
                listing.insert("end", f'{item["kind"]}  ·  {item["style"]}  ·  {item.get("size", DEFAULT_SIZE)}  ·  {item["x"]}, {item["y"]}')
            if selected and selected[0] < len(self.records):
                listing.selection_set(selected[0])

        def edit(mode):
            selected = listing.curselection()
            if mode == "add":
                if len(self.records) >= 12:
                    status.set("The desktop supports up to 12 widgets.")
                    return
                y = 18 + len(self.records) % 4 * (HEIGHT + 16)
                x = 18 + len(self.records) // 4 * (WIDTH + 16)
                self.save([*self.records, {"id": uuid4().hex, "kind": kind.get(),
                                           "style": style.get(), "size": size.get(), "x": x, "y": y}])
            elif selected:
                i = selected[0]
                records = list(self.records)
                if mode == "remove":
                    del records[i]
                else:
                    records[i] = {**records[i], "style": style.get(), "size": size.get()}
                self.save(records)

        status = tk.StringVar(master=parent)
        for column, mode in enumerate(("add", "apply", "remove")):
            button = t.secondary_button(row, text=mode, command=lambda mode=mode: edit(mode))
            button.grid(row=1, column=column, sticky="ew", padx=6 if column == 1 else 0, pady=(6, 0))
        arranging = tk.BooleanVar(master=parent, value=self.editing)

        def arrange():
            self.editing = arranging.get()
            status.set("Drag widgets on the desktop. Widgets snap to nearby cards and a 16 px grid." if self.editing else "")
            for box, *controls in self.cards.values():
                for control in (box, *controls):
                    control.configure(cursor="fleur" if self.editing else "")

        tk.Checkbutton(parent, text="Arrange widgets on desktop", variable=arranging,
                       command=arrange).pack(anchor="w")
        tk.Label(parent, textvariable=status, fg=t.CYAN).pack(anchor="w", pady=6)
        self.editor_update = refresh
        refresh()
