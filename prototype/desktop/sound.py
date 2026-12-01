"""ACE output selection, volume and playback checks through PipeWire Pulse."""
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import tkinter as tk
from tkinter import ttk
import wave

from . import theme as t


def pactl(*args):
    return subprocess.run(["pactl", *args], capture_output=True, text=True, check=True, timeout=4).stdout.strip()


def open_sound(parent):
    window = tk.Toplevel(parent, bg=t.BG)
    window.title("Ace Sound")
    window.geometry("470x315")
    content = tk.Frame(window, bg=t.BG, padx=22, pady=18)
    content.pack(fill="both", expand=True)
    tk.Label(content, text="SOUND", fg=t.ORANGE, bg=t.BG,
             font=(t.PIXEL, 12)).pack(anchor="w")
    tk.Label(content, text="Audio output", fg=t.INK, bg=t.BG,
             font=(t.BODY, 21)).pack(anchor="w", pady=(9, 5))
    output = tk.StringVar()
    picker = ttk.Combobox(content, textvariable=output, state="readonly")
    picker.pack(fill="x")
    volume = tk.IntVar()
    level = tk.Scale(content, from_=0, to=100, resolution=1, orient="horizontal",
                     variable=volume, bg=t.BG, fg=t.INK, troughcolor=t.PANEL,
                     highlightthickness=0, label="Volume")
    level.pack(fill="x", pady=8)
    state = tk.StringVar()
    tk.Label(content, textvariable=state, fg=t.CYAN, bg=t.BG, justify="left",
             wraplength=410, font=(t.BODY, 12)).pack(anchor="w", pady=(8, 0), side="bottom")
    row = tk.Frame(content, bg=t.BG)
    row.pack(anchor="w")
    devices = {}

    def guard(*args):
        try:
            return pactl(*args)
        except (OSError, subprocess.SubprocessError) as error:
            state.set(f"Sound service unavailable. {error.stderr.strip() if getattr(error, 'stderr', '') else error}")
            return None

    def refresh():
        response = guard("--format=json", "list", "sinks")
        if response is None:
            return
        devices.clear()
        for sink in json.loads(response):
            devices[sink["description"]] = sink["name"]
        picker["values"] = list(devices)
        default = guard("get-default-sink")
        output.set(next((description for description, name in devices.items() if name == default), ""))
        if not output.get():
            state.set("Connect an audio output and refresh.")
            return
        mute_status = guard("get-sink-mute", "@DEFAULT_SINK@")
        if mute_status is not None:
            mute_button.configure(text="Unmute" if mute_status.endswith("yes") else "Mute")
        value = guard("get-sink-volume", "@DEFAULT_SINK@")
        if value is not None:
            percent = re.search(r"(\d+)%", value)
            if percent:
                volume.set(int(percent[1]))
        state.set("")

    def choose(_):
        name = devices.get(output.get())
        if name and guard("set-default-sink", name) is not None:
            refresh()

    def apply(event=None):
        if output.get() and guard("set-sink-volume", "@DEFAULT_SINK@", f"{volume.get()}%") is not None:
            state.set(f"Volume set to {volume.get()}%.")

    def toggle():
        if output.get() and guard("set-sink-mute", "@DEFAULT_SINK@", "toggle") is not None:
            refresh()

    def test():
        if not output.get():
            state.set("Choose an audio output first.")
            return
        temporary = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        path = Path(temporary.name)
        temporary.close()
        try:
            with wave.open(str(path), "wb") as audio:
                audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                frames = 6000
                data = bytearray()
                for index in range(frames):
                    fade = min(1, index / 250, (frames - index) / 250)
                    sample = int(4000 * fade * math.sin(2 * math.pi * 440 * index / 24000))
                    data.extend(struct.pack("<h", sample))
                audio.writeframes(data)
            result = subprocess.run(["paplay", str(path)], check=True, timeout=5,
                                    capture_output=True, text=True)
            state.set("Test sound sent to the selected output." if result.returncode == 0 else "")
        except (OSError, subprocess.SubprocessError) as error:
            state.set(f"Could not play the test sound. {error}")
        finally:
            path.unlink(missing_ok=True)

    def button(text, command):
        widget = tk.Button(row, text=text, command=command, bg=t.PANEL, fg=t.INK,
                           font=(t.BODY, 12), padx=8, pady=3)
        widget.pack(side="left", padx=(0, 6))
        return widget

    mute_button = button("Mute", toggle)
    button("Apply volume", apply)
    button("Test sound", test)
    button("Refresh", refresh)
    picker.bind("<<ComboboxSelected>>", choose)
    refresh()
