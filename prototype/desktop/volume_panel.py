"""Taskbar controls for the default PulseAudio or PipeWire output."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
import json
import subprocess
import tkinter as tk

from . import sound, theme as t


def mixer(actions):
    for kind, value in actions:
        sound.pactl("set-sink-" + kind, "@DEFAULT_SINK@", value)
    # Read the default name and sink state without separate requests for level and mute.
    name = sound.pactl("get-default-sink")
    sinks = json.loads(sound.pactl("--format=json", "list", "sinks"))
    sink = next((item for item in sinks if item.get("name") == name), None)
    if not sink or not sink.get("volume"):
        raise ValueError("No audio output")
    channels = sink["volume"].values()
    value = max(round(channel["value"] * 100 / 65536) for channel in channels)
    return value, bool(sink["mute"])


class Volume:
    def __init__(self, parent, desktop, preferences):
        self.desktop = desktop
        self.preferences = preferences
        self.popup = None
        self.state = None
        self.rendered = None
        self.pending = []
        self.inflight = []
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.next_read = 0
        self.dragging = False
        self.icon = tk.PhotoImage(master=parent, width=26, height=26)
        self.button = tk.Button(parent, image=self.icon, text="Volume", width=32,
                                relief="flat", bd=0, highlightthickness=0, command=self.open)
        self.button.bind("<Destroy>", lambda _: self.executor.shutdown(wait=False, cancel_futures=True))
        self.style(t.PANEL, t.INK, t.PANEL, t.MUTED, t.ORANGE, t.INK)
        for sequence, step in (("<Button-4>", 5), ("<Button-5>", -5)):
            self.button.bind(sequence, lambda _, step=step: self.step(step))
        self.button.bind("<Button-2>", lambda _: self.change("mute", "toggle"))
        self.tick()

    def step(self, step):
        if self.state is not None:
            queued = next((int(value.rstrip("%")) for kind, value in reversed(self.inflight + self.pending)
                           if kind == "volume"), self.state[0])
            self.change("volume", f"{max(0, min(100, queued + step))}%")
        return "break"

    def style(self, surface, ink, hover, muted, accent, _):
        self.ink, self.muted = ink, muted
        self.button.configure(bg=surface, activebackground=hover)
        self.draw()

    def draw(self):
        value, muted = self.state or (0, True)
        colour = self.ink if self.state else self.muted
        key = (muted, 2 if value >= 50 else bool(value), colour)
        if key == self.rendered:
            return
        self.rendered = key
        self.icon.blank()
        speaker = ("...#","..##","####","####","####","..##","...#")
        waves = (".#.#","..#.","...#","...#","...#","..#.",".#.#")
        for y, row in enumerate(speaker):
            for x, px in enumerate(row):
                if px == "#":
                    self.icon.put(colour, to=(1+3*x, 2+3*y, 4+3*x, 5+3*y))
        marks = ("....","....","#.#.",".#..","#.#.","....","....") if muted else waves
        for y, row in enumerate(marks):
            for x, px in enumerate(row):
                if px == "#" and (muted or (value and (value >= 50 or x < 3))):
                    self.icon.put(colour, to=(14+3*x, 2+3*y, 16+3*x, 4+3*y))

    def change(self, kind, value):
        if kind == "volume" and self.pending and self.pending[-1][0] == kind:
            self.pending.pop()
        self.pending.append((kind, value))

    def tick(self):
        if self.future and self.future.done():
            try:
                self.state = self.future.result()
            except (OSError, ValueError, subprocess.SubprocessError):
                self.state = None
            self.future = None
            self.inflight = []
            self.draw()
            if self.popup and not self.pending:
                self.refresh()
        if self.future is None and (self.pending or monotonic() >= self.next_read):
            self.inflight, self.pending = self.pending, []
            self.future = self.executor.submit(mixer, self.inflight)
            self.next_read = monotonic() + (1 if self.popup else 5)
        self.button.after(100 if self.popup or self.future else 450, self.tick)

    def refresh(self):
        value, muted = self.state or (0, False)
        self.title.configure(text=f"Volume   {value}%" if self.state else "No audio output available")
        if not self.dragging:
            self.level.set(min(100, value))
        enabled = "normal" if self.state else "disabled"
        self.slider.configure(state=enabled)
        self.mute.configure(text="Unmute" if muted else "Mute", state=enabled)

    def close(self):
        if self.popup:
            self.popup.destroy()
            self.popup = None
        self.dragging = False

    def open(self):
        if self.popup:
            self.close()
            return
        w = self.popup = tk.Toplevel(self.button, bg=t.BG, bd=1, relief="solid")
        self.button.winfo_toplevel().ace_volume_popup = w
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        self.title = tk.Label(w, bg=t.BG, fg=t.INK, anchor="w", font=(t.BODY, 13))
        self.title.pack(fill="x", padx=10, pady=(8, 0))
        self.level = tk.IntVar(w)
        self.slider = tk.Scale(w, variable=self.level, from_=0, to=100, orient="horizontal",
                               showvalue=False, length=220, width=14, sliderlength=22,
                               bg=t.BG, fg=t.INK, troughcolor=t.PANEL, activebackground=t.ORANGE,
                               highlightthickness=1, highlightbackground=t.MUTED,
                               command=lambda value: self.change("volume", value + "%"))
        self.slider.pack(fill="x", padx=10, pady=6)
        self.slider.bind("<ButtonPress-1>", lambda _: setattr(self, "dragging", True), add="+")
        self.slider.bind("<ButtonRelease-1>", lambda _: setattr(self, "dragging", False), add="+")
        row = tk.Frame(w, bg=t.BG)
        row.pack(fill="x", padx=10, pady=(0, 8))
        self.mute = t.secondary_button(row, text="Mute", command=lambda: self.change("mute", "toggle"))
        self.mute.pack(side="left")
        def settings():
            self.close()
            sound.open_sound(self.desktop)
        t.secondary_button(row, text="Sound settings", command=settings).pack(side="right")
        self.refresh()
        w.update_idletasks()
        b = self.button
        x, y = b.winfo_rootx(), b.winfo_rooty()
        edge = self.preferences.values["taskbar_edge"] if self.preferences else "bottom"
        width, height = w.winfo_reqwidth(), w.winfo_reqheight()
        if edge == "bottom":
            y -= height
        elif edge == "top":
            y += b.winfo_height()
        elif edge == "left":
            x += b.winfo_width()
        else:
            x -= width
        screen_width, screen_height = t.screen_size(b)
        x = max(0, min(x, screen_width - width))
        y = max(0, min(y, screen_height - height))
        w.geometry(f"+{x}+{y}")
        w.bind("<Escape>", lambda _: self.close())
        def lost_focus():
            if self.popup is w and (w.focus_displayof() is None or w.focus_displayof().winfo_toplevel() != w):
                self.close()
        w.bind("<FocusOut>", lambda _: w.after_idle(lost_focus))
        self.slider.focus_force()
        self.next_read = 0
