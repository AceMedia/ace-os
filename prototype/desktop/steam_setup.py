"""Show first-run Steam download progress and errors on a graphical desktop."""
import os
from pathlib import Path
import shutil
import subprocess
import tkinter as tk
from tkinter import ttk

from . import theme as t


def client_root():
    link = Path.home() / ".steam/root"
    return link.resolve() if link.is_dir() else Path.home() / ".steam/debian-installation"


def client_ready():
    root = client_root()
    return all(os.access(root / item, os.X_OK) for item in
               ("steam.sh", "ubuntu12_32/steam", "ubuntu12_32/steam-runtime/run.sh"))


def first_launch(steam, args):
    root = tk.Tk()
    root.title("Ace Steam setup")
    root.configure(bg=t.BG)
    t.defaults(root)
    root.minsize(400, 180)
    box = tk.Frame(root, bg=t.BG, padx=16, pady=16)
    box.pack(fill="both", expand=True)
    status = tk.StringVar()
    tk.Label(box, textvariable=status, bg=t.BG, fg=t.INK, justify="left",
             anchor="w", wraplength=440).pack(fill="x", pady=(0, 12))
    bar = ttk.Progressbar(box, mode="indeterminate")
    bar.pack(fill="x", pady=6)
    actions = tk.Frame(box, bg=t.BG)
    actions.pack(fill="x")
    log = Path.home() / ".local/state/ace-os/steam-first-launch.log"
    live = Path("/run/live/medium/live/filesystem.squashfs").is_file()
    child = None
    def retry():
        nonlocal child
        start.configure(state="disabled")
        folder = client_root()
        while not folder.exists():
            folder = folder.parent
        if shutil.disk_usage(folder).free < 5_000_000_000:
            status.set("Steam needs 5 GB free in your home folder. " +
                       ("Install Ace OS to your drive first. This live session uses RAM."
                        if live else "Free some space, then retry setup."))
            start.configure(state="normal")
            return
        try:
            log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with os.fdopen(os.open(log, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), "wb") as output:
                child = subprocess.Popen([steam, *args], stdout=output, stderr=subprocess.STDOUT,
                                         start_new_session=True)
        except OSError as exc:
            status.set(str(exc))
            start.configure(state="normal")
            return
        status.set("Confirm Install in the Debian prompt. Steam will download into your home folder.")
        bar.start(80)
        root.after(800, poll)

    def poll():
        code = child.poll()
        if code is not None:
            bar.stop()
            if code == 0 and client_ready():
                root.destroy()
                return
            with log.open("rb") as stream:
                stream.seek(max(0, log.stat().st_size - 3000))
                lines = stream.read().decode(errors="replace").splitlines()
            reason = next((line for line in reversed(lines) if any(word in line.lower()
                           for word in ("curl:", "failed", "cancelled", "space left", "permission denied"))),
                          f"Steam exited with status {code}.")
            status.set(reason[:220] + "\nCheck the network or open the log, then retry.")
            start.configure(state="normal")
            return
        if client_ready():
            status.set("Steam is checking for updates. Its own window will open when it is ready.")
            if shutil.which("wmctrl"):
                try:
                    windows = subprocess.run(["wmctrl", "-lx"], capture_output=True, text=True, timeout=2)
                    if any("steam.steam" in line.lower() for line in windows.stdout.splitlines()):
                        root.destroy()
                        return
                except (OSError, subprocess.SubprocessError):
                    pass
        else:
            files = list((client_root() / "deb-installer").glob("steam_*.tar.gz.*"))
            if files:
                try:
                    status.set(f"Downloading Steam’s bootstrap from Valve · {files[0].stat().st_size / 1048576:.1f} MiB received")
                except FileNotFoundError:
                    pass
        root.after(950, poll)

    start = t.primary_button(actions, text="Retry", command=retry)
    start.pack(side="right")
    t.secondary_button(actions, text="Network", command=lambda: subprocess.Popen(
        ["xterm", "-T", "Connect to a network", "-e", "nmtui-connect"])).pack(side="left")
    def view_log():
        if not log.is_file():
            status.set("The log is created when Steam starts.")
            return
        viewer = t.app_window(root)
        viewer.title("Steam setup log")
        output = tk.Text(viewer, wrap="word", bg=t.BG, fg=t.INK)
        output.pack(fill="both", expand=True)
        with log.open("rb") as stream:
            stream.seek(max(0, log.stat().st_size - 32768))
            output.insert("end", stream.read().decode(errors="replace"))
        output.configure(state="disabled")
        output.see("end")
    t.secondary_button(actions, text="View log", command=view_log).pack(side="left")
    if live:
        t.secondary_button(actions, text="Install Ace OS", command=lambda: subprocess.Popen(
            ["/usr/bin/python3", "/opt/ace-os/installer.py"])).pack(side="left")
    root.after(150, retry)
    root.mainloop()
