"""Read-only checks for the current Ace boot and connected drives."""
import os
import queue
import subprocess
import threading
import tkinter as tk
from tkinter import ttk
from pathlib import Path

from . import theme as t

CHECKS = (
    ("Failed services", ("systemctl", "--failed", "--plain", "--no-pager")),
    ("Boot timing", ("systemd-analyze", "time")),
    ("Mounted root", ("findmnt", "-n", "-o", "SOURCE,FSTYPE,TARGET", "/")),
    ("Detected drives and partition layout",
     ("lsblk", "-o", "NAME,SIZE,RO,TYPE,TRAN,PTTYPE,FSTYPE,FSVER,LABEL,MOUNTPOINTS")),
    ("Mounted filesystem free space",
     ("df", "--local", "--human-readable", "--type=ext4", "--type=btrfs", "--type=xfs",
      "--type=vfat", "--type=exfat", "--type=ntfs", "--type=ntfs3", "--type=fuseblk",
      "--type=overlay")),
)


def report():
    checks = CHECKS
    live_media = Path("/run/live/medium").is_mount()
    if live_media:
        checks += (
            ("Live root and backing mounts", ("findmnt", "-t", "overlay,squashfs,iso9660,udf",
                                             "-o", "TARGET,SOURCE,FSTYPE,OPTIONS")),
        )
    lines = []
    for title, command in checks:
        lines.append(title)
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=6, check=False)
            output = result.stdout.strip()
            errors = result.stderr.strip()
            if result.returncode:
                lines.append(f"Check exited with code {result.returncode}.")
            lines.extend(text for text in (output, errors) if text)
            if not (output or errors or result.returncode):
                lines.append("No output.")
        except (OSError, subprocess.TimeoutExpired) as error:
            lines.append(f"Unavailable: {error}")
        lines.append("")
    if live_media:
        lines.append("Loop backing files")
        backing_files = []
        for path in sorted(Path("/sys/block").glob("loop*/loop/backing_file")):
            try:
                backing_files.append(f"{path.parents[1].name}: {path.read_text().strip()}")
            except OSError:
                continue
        lines.extend(backing_files or ["No readable loop backing files."])
    return "\n".join(lines)


def console_hint():
    vt = os.environ.get("XDG_VTNR", "")
    if vt == "3":
        return "This session uses VT3."
    back = f"Ctrl+Alt+F{vt} returns here." if vt in map(str, range(1, 13)) else (
        "Check the desktop VT in loginctl before switching.")
    return "Ctrl+Alt+F3 opens the Linux console. " + back


def open_diagnostics(parent, boot=False):
    window = parent if boot else t.app_window(parent)
    window.title("Ace AIO OS Diagnostics")
    window.configure(bg=t.BG)
    if boot:
        t.apply(window, t.mode)
        window.attributes("-zoomed", True)
    else:
        window.geometry(f"{min(790, window.winfo_screenwidth() - 30)}x"
                        f"{min(550, window.winfo_screenheight() - 95)}")
    layout = tk.Frame(window, bg=t.BG)
    layout.pack(fill="both", expand=True)
    tk.Label(layout, text="QUICK TOOLS / DIAGNOSTICS", bg=t.BG, fg=t.ORANGE,
             font=(t.PIXEL, 11)).pack(anchor="w")
    tk.Label(layout, text="Boot, services and storage", bg=t.BG, fg=t.INK,
             font=(t.BODY, 23)).pack(anchor="w", pady=(6, 12))
    if not boot:
        tk.Label(layout, text=console_hint(), bg=t.BG, fg=t.MUTED,
                 justify="left", wraplength=650).pack(anchor="w", pady=(0, 8))
    actions = tk.Frame(layout, bg=t.BG)
    actions.pack(fill="x", pady=(0, 10))
    state = tk.StringVar(value="Checking this session…")
    area = tk.Frame(layout, bg=t.LINE, padx=1, pady=1)
    area.pack(fill="both", expand=True)
    result = tk.Text(area, bg=t.PANEL, fg=t.INK, width=1, height=6, state="disabled",
                     font=("DejaVu Sans Mono", 10), wrap="none", padx=10, pady=8,
                     borderwidth=0, highlightthickness=0, relief="flat")
    ybar = ttk.Scrollbar(area, command=result.yview)
    ybar.pack(side="right", fill="y")
    xbar = ttk.Scrollbar(area, command=result.xview, orient="horizontal")
    xbar.pack(side="bottom", fill="x")
    result.configure(yscrollcommand=ybar.set, xscrollcommand=xbar.set)
    result.pack(fill="both", expand=True)
    tk.Label(layout, textvariable=state, bg=t.BG, fg=t.MUTED,
             font=(t.BODY, 12)).pack(anchor="w", pady=(8, 0))
    response = queue.SimpleQueue()

    def receive():
        try:
            output = response.get_nowait()
        except queue.Empty:
            window.after(120, receive)
            return
        result.configure(state="normal")
        result.delete("1.0", "end")
        result.insert("1.0", output)
        result.configure(state="disabled")
        state.set("Read-only checks finished.")
        run.configure(state="normal")
        copy.configure(state="normal")

    def refresh():
        run.configure(state="disabled")
        copy.configure(state="disabled")
        state.set("Checking this session…")
        threading.Thread(target=lambda: response.put(report()), daemon=True).start()
        window.after(120, receive)

    run = t.primary_button(actions, text="Run checks", command=refresh,
                    padx=12, pady=4, font=(t.BODY, 13))
    run.pack(side="left")
    def copy_report():
        window.clipboard_clear()
        window.clipboard_append(result.get("1.0", "end-1c"))
        state.set("Report copied.")

    copy = t.secondary_button(actions, text="Copy report", command=copy_report,
                              padx=12, pady=4, font=(t.BODY, 13))
    copy.pack(side="left", padx=(8, 0))
    if boot:
        def desktop():
            subprocess.Popen(["/usr/bin/python3", str(Path(__file__).parents[1] / "setup.py")])
            window.destroy()

        t.secondary_button(actions, text="Open desktop setup", command=desktop, padx=12, pady=4).pack(side="left", padx=8)
    refresh()


if __name__ == "__main__":
    root = tk.Tk()
    open_diagnostics(root, boot=True)
    root.mainloop()
