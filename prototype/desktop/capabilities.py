"""Local platform checks and an opt-in Pi package installer."""
import os
import platform
import shutil
import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from python_packages import main as package_main, piwheels_eligible
from . import theme as t


def render_devices(drm=Path("/sys/class/drm"), dev=Path("/dev/dri")):
    vendors = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD",
               "0x1af4": "Virtio"}
    devices = []
    for node in sorted(dev.glob("renderD*")):
        device = drm / node.name / "device"
        try:
            vendor = (device / "vendor").read_text().strip()
        except OSError:
            vendor = ""
        try:
            driver = (device / "driver").readlink().name
        except OSError:
            driver = "driver undisclosed"
        access = "" if os.access(node, os.R_OK | os.W_OK) else " / no session access"
        devices.append(f"{node.name} / {vendors.get(vendor, vendor or 'unknown vendor')} / {driver}{access}")
    return devices


def open_browser_graphics(parent):
    opener = shutil.which("xdg-open")
    page = Path(__file__).with_name("browser-graphics.html")
    try:
        if not opener or not page.is_file():
            raise OSError("Browser graphics diagnostics are unavailable.")
        subprocess.Popen([opener, page.resolve().as_uri()])
    except OSError as exc:
        messagebox.showerror("Browser graphics", str(exc), parent=parent)


def open_status(parent):
    window = t.app_window(parent)
    window.title("Device capabilities")
    window.geometry(f"{min(690, window.winfo_screenwidth()-24)}x{min(565, window.winfo_screenheight()-48)}")
    frame = tk.Frame(window, bg=t.BG)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text="DEVICE CAPABILITIES", bg=t.BG, fg=t.ORANGE,
             font=(t.PIXEL, 12)).pack(anchor="w", pady=(0, 8))
    tk.Button(frame, text="Test WebGPU and WebGL", bg=t.PANEL, fg=t.INK,
              command=lambda: open_browser_graphics(window)).pack(anchor="w", pady=(0, 8))
    arch = platform.machine()
    render = render_devices()
    rows = [
        ("Platform", f"{arch}  /  Python {platform.python_version()}"),
        ("Graphics devices", "\n".join(render) or "No DRM render device found."),
        ("PyPI", "Available in a project virtual environment on all profiles with Python and pip."),
        ("piwheels", "Eligible for opt-in installs in a virtual environment" if piwheels_eligible()
         else "Unavailable for this OS, architecture or Python version"),
        ("Steam", "Client found" if shutil.which("steam") else "Client absent from this live image"),
        ("Proton graphics", "Render device found. Vulkan compatibility still needs testing." if render
         else "No DRM render device detected. Proton is unverified on this machine."),
    ]
    for title, detail in rows:
        card = tk.Frame(frame, bg=t.PANEL, padx=14, pady=10)
        card.pack(fill="x", pady=4)
        tk.Label(card, text=title, bg=t.PANEL, fg=t.CYAN, font=(t.BODY, 15)).pack(anchor="w")
        tk.Label(card, text=detail, bg=t.PANEL, fg=t.INK, font=(t.BODY, 12),
                 wraplength=605, justify="left").pack(anchor="w")


if __name__ == "__main__":
    package_main()
