"""Local platform checks and an opt-in Pi package installer."""
import os
import platform
import queue
import re
import shutil
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox
from python_packages import main as package_main, piwheels_eligible
from . import theme as t


def render_devices(drm=Path("/sys/class/drm"), dev=Path("/dev/dri")):
    vendors = {"0x8086": "Intel", "0x10de": "NVIDIA", "0x1002": "AMD",
               "0x1af4": "Virtio", "0x14e4": "Broadcom"}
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


def vulkan_status():
    probe = shutil.which("vulkaninfo")
    if probe is None:
        return "Install vulkan-tools to check this session’s Vulkan devices."
    try:
        # The summary needs device enumeration only. Avoid probing presentation
        # surfaces here, particularly on virtual or disconnected displays.
        env = {key: value for key, value in os.environ.items()
               if key not in ("DISPLAY", "WAYLAND_DISPLAY")}
        result = subprocess.run([probe, "--summary"], timeout=5, check=True,
                                capture_output=True, text=True, errors="replace",
                                env={**env, "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return "The Vulkan probe timed out."
    except (OSError, subprocess.CalledProcessError):
        return "The Vulkan loader could not enumerate devices in this session."

    labels = {"INTEGRATED_GPU": "Integrated GPU", "DISCRETE_GPU": "Discrete GPU",
              "VIRTUAL_GPU": "Virtual GPU", "CPU": "Software (CPU)"}
    rows = []
    for block in re.split(r"^GPU\d+:\s*$", result.stdout, flags=re.M)[1:]:
        fields = dict(re.findall(r"^\s*(deviceType|deviceName|apiVersion)\s*=\s*(.+)$", block, re.M))
        if not fields.get("deviceName"):
            continue
        kind = fields.get("deviceType", "").removeprefix("PHYSICAL_DEVICE_TYPE_")
        version = fields.get("apiVersion")
        api = f" · Vulkan {version}" if version else ""
        rows.append(f"{labels.get(kind, 'Device type unknown')} · {fields['deviceName']}{api}")
    if not rows:
        return "The Vulkan loader reported no devices in this session."
    if len(rows) > 3:
        rows = [*rows[:3], f"{len(rows) - 3} more Vulkan devices"]
    return "\n".join(rows)


def populate_vulkan(label, window):
    results = queue.SimpleQueue()
    threading.Thread(target=lambda: results.put(vulkan_status()), daemon=True).start()

    def check():
        try:
            label.configure(text=results.get_nowait())
        except queue.Empty:
            window.after(120, check)
    window.after(120, check)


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
        ("Vulkan devices", "Checking the Vulkan loader…"),
        ("Graphics devices", "\n".join(render) or "No DRM render device found."),
        ("PyPI", "Available in a project virtual environment on all profiles with Python and pip."),
        ("piwheels", "Eligible for opt-in installs in a virtual environment" if piwheels_eligible()
         else "Unavailable for this OS, architecture or Python version"),
        ("Steam", "Client found" if shutil.which("steam") else "Client absent from this live image"),
    ]
    details = tk.Frame(frame, bg=t.PANEL, padx=10, pady=6)
    details.pack(fill="x")
    details.columnconfigure(1, weight=1)
    for row, (title, detail) in enumerate(rows):
        tk.Label(details, text=title, bg=t.PANEL, fg=t.CYAN, font=(t.BODY, 12)).grid(
            row=row, column=0, sticky="nw", padx=(0, 10), pady=4)
        detail_label = tk.Label(details, text=detail, bg=t.PANEL, fg=t.INK, font=(t.BODY, 12),
                                anchor="nw", justify="left", wraplength=450)
        detail_label.grid(row=row, column=1, sticky="ew", pady=4)
        detail_label.bind("<Configure>", lambda event: event.widget.configure(
            wraplength=max(1, event.width - 4)))
        if title == "Vulkan devices":
            populate_vulkan(detail_label, window)



if __name__ == "__main__":
    package_main()
