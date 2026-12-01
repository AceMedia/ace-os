"""Guided first installation for the disposable Ace virtual target."""
import json
from pathlib import Path
import queue
import socket
import subprocess
import threading
import tkinter as tk
from tkinter import ttk

from desktop import dialog, theme as t


def main():
    root = tk.Tk()
    root.title("Install Ace AIO OS")
    root.configure(bg=t.BG)
    root.attributes("-zoomed", True)
    frame = tk.Frame(root, bg=t.BG, padx=28, pady=20)
    frame.pack(fill="both", expand=True)
    logo = tk.PhotoImage(file=Path(__file__).parent / "brand/logo.png").subsample(2)
    tk.Label(frame, image=logo, bg=t.BG).pack(anchor="w", pady=(0, 8))
    tk.Label(frame, text="ACE AIO OS / INSTALL", bg=t.BG, fg=t.ORANGE,
             font=(t.PIXEL, 11)).pack(anchor="w")
    tk.Label(frame, text="Install to a drive", bg=t.BG, fg=t.INK,
             font=(t.BODY, 26)).pack(anchor="w", pady=(7, 8))
    tk.Label(frame, text="This build installs to a designated empty VM disk.", bg=t.BG, fg=t.MUTED,
             font=(t.BODY, 13)).pack(anchor="w", pady=(0, 14))
    selection = tk.StringVar()
    picker = ttk.Combobox(frame, state="readonly", textvariable=selection, width=44)
    picker.pack(anchor="w")
    state = tk.StringVar(value="Looking for the Ace VM target…")
    message = tk.Label(frame, textvariable=state, bg=t.BG, fg=t.CYAN, anchor="w",
                       justify="left", font=(t.BODY, 13))
    message.pack(fill="x", pady=(12, 10))
    frame.bind("<Configure>", lambda event: message.configure(wraplength=max(1, event.width - 56)))
    actions = tk.Frame(frame, bg=t.BG)
    actions.pack(anchor="w")
    responses = queue.SimpleQueue()
    choices = {}
    busy = False

    def request(action, target=""):
        nonlocal busy
        busy = True
        install.configure(state="disabled")
        refresh.configure(state="disabled")
        desktop.configure(state="disabled")
        shutdown.configure(state="disabled")
        picker.configure(state="disabled")

        def worker():
            try:
                with socket.socket(socket.AF_UNIX) as client:
                    client.settimeout(420)
                    client.connect("/run/ace-installer.sock")
                    client.sendall((json.dumps([action, target]) + "\n").encode())
                    with client.makefile() as stream:
                        for line in stream:
                            response = json.loads(line)
                            responses.put(response)
                            kind = response[0]
                            if kind in {"disks", "done", "error"}:
                                return
                    responses.put(("error", "Installer disconnected before finishing."))
            except (OSError, ValueError) as error:
                responses.put(("error", str(error)))

        threading.Thread(target=worker, daemon=True).start()

    def receive():
        nonlocal busy
        while not responses.empty():
            kind, payload = responses.get_nowait()
            if kind == "progress":
                state.set(payload)
                continue
            busy = False
            desktop.configure(state="normal")
            refresh.configure(state="normal")
            if kind == "disks":
                choices.clear()
                for disk in payload:
                    name = f'{disk["path"]}  ·  {disk["size"] / 1024**3:g} GiB  ·  {disk["serial"]}'
                    choices[name] = disk["path"]
                picker.configure(values=list(choices), state="readonly")
                selection.set(next(iter(choices)) if len(choices) == 1 else "")
                state.set("Choose the target disk. Installation creates EFI and Linux partitions."
                          if choices else "No eligible empty Ace VM disk was found.")
                if choices:
                    install.configure(state="normal")
                    install.focus_set()
            else:
                state.set(payload)
                if kind == "done":
                    shutdown.configure(state="normal")
        root.after(120, receive)

    def confirm():
        chosen = choices.get(selection.get())
        if busy or not chosen:
            return
        if dialog.confirm(root, "Confirm VM disk installation",
                          f"Partition {chosen} and install Ace AIO OS?", "Install"):
            state.set("Starting installation…")
            request("install", chosen)

    def refresh_disks():
        if not busy:
            state.set("Looking for the Ace VM target…")
            request("disks")

    def leave():
        if not busy:
            subprocess.Popen(["/usr/bin/python3", "/opt/ace-os/setup.py"])
            root.destroy()

    install = tk.Button(actions, text="Install", bg=t.ORANGE, fg=t.BG, command=confirm,
                        padx=12, pady=4, font=(t.BODY, 14))
    install.pack(side="left")
    refresh = tk.Button(actions, text="Refresh", bg=t.PANEL, fg=t.INK, command=refresh_disks,
                        padx=12, pady=4, font=(t.BODY, 14))
    refresh.pack(side="left", padx=8)
    desktop = tk.Button(actions, text="Open live desktop", bg=t.PANEL, fg=t.INK, command=leave,
                        padx=12, pady=4, font=(t.BODY, 14))
    desktop.pack(side="left")
    def poweroff():
        try:
            subprocess.run(["systemctl", "poweroff"], capture_output=True, text=True,
                           check=True, timeout=8)
        except (OSError, subprocess.SubprocessError) as error:
            state.set(f"Could not shut down the VM. {error}")

    shutdown = tk.Button(actions, text="Shut down", bg=t.PANEL, fg=t.INK,
                         command=poweroff, state="disabled", padx=12, pady=4, font=(t.BODY, 14))
    shutdown.pack(side="left", padx=(8, 0))
    root.protocol("WM_DELETE_WINDOW", leave)
    refresh_disks()
    receive()
    root.mainloop()


if __name__ == "__main__":
    main()
