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
from tkinter import messagebox, ttk
from python_packages import main as package_main, piwheels_eligible
from . import theme as t, hardware_profile
from .hardware_checks import input_status, power_status, presentation_status


def render_devices(drm=Path("/sys/class/drm"), dev=Path("/dev/dri")):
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
        devices.append(f"{node.name} / {hardware_profile.VENDORS.get(vendor, vendor or 'unknown vendor')} / {driver}{access}")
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


def display_result(label, window, probe, button=None):
    results = queue.SimpleQueue()
    threading.Thread(target=lambda: results.put(probe()), daemon=True).start()

    def check():
        try:
            label.configure(text=results.get_nowait())
            if button is not None:
                button.configure(state="normal")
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
    tabs = ttk.Notebook(window, style="Ace.TNotebook")
    tabs.pack(fill="both", expand=True)

    def page(title):
        frame = tk.Frame(tabs, bg=t.PANEL, padx=10, pady=6)
        frame.columnconfigure(1, weight=1)
        tabs.add(frame, text=title)
        return frame

    hardware = page("Hardware")
    graphics = page("Graphics")
    software = page("Software")

    arch = platform.machine()
    render = render_devices()
    profile = hardware_profile.detect()
    rows = [
        (hardware, "Platform", f"{arch}  /  Python {platform.python_version()}"),
        (hardware, "Boot preference", profile.description()),
        (graphics, "Detected vendors", ", ".join(profile.graphics) or "No graphics vendor reported."),
        (hardware, "Power", power_status()),
        (hardware, "Touch and pen", input_status()),
        (graphics, "Vulkan devices", "Checking the Vulkan loader…"),
        (hardware, "Graphics devices", "\n".join(render) or "No DRM render device found."),
        (software, "PyPI", "Available in a project virtual environment on all profiles with Python and pip."),
        (software, "piwheels", "Eligible for opt-in installs in a virtual environment" if piwheels_eligible()
         else "Unavailable for this OS, architecture or Python version"),
        (software, "Steam", "Client found" if shutil.which("steam") else "Client absent from this live image"),
    ]
    for details, title, detail in rows:
        row = details.grid_size()[1]
        tk.Label(details, text=title, bg=t.PANEL, fg=t.CYAN, font=(t.BODY, 12)).grid(
            row=row, column=0, sticky="nw", padx=(0, 10), pady=4)
        detail_label = tk.Label(details, text=detail, bg=t.PANEL, fg=t.INK, font=(t.BODY, 12),
                                anchor="nw", justify="left", wraplength=450)
        detail_label.grid(row=row, column=1, sticky="ew", pady=4)
        detail_label.bind("<Configure>", lambda event: event.widget.configure(
            wraplength=max(1, event.width - 4)))
        if title == "Vulkan devices":
            display_result(detail_label, window, vulkan_status)

    row = graphics.grid_size()[1]
    result = tk.Label(graphics, text="", bg=t.PANEL, fg=t.INK, justify="left",
                      anchor="w", font=(t.BODY, 12))
    result.grid(row=row + 1, column=0, columnspan=2, sticky="ew")
    result.bind("<Configure>", lambda event: result.configure(wraplength=max(1, event.width - 4)))

    def test_cube():
        button.configure(state="disabled")
        result.configure(text="Rendering 60 frames…")
        display_result(result, window, presentation_status, button)

    button = t.secondary_button(graphics, text="Test Vulkan presentation", command=test_cube)
    button.grid(row=row, column=0, columnspan=2, sticky="w", pady=(8, 4))
    t.secondary_button(graphics, text="Test WebGPU and WebGL",
                       command=lambda: open_browser_graphics(window)).grid(
                           row=row + 2, column=0, columnspan=2, sticky="w", pady=8)



if __name__ == "__main__":
    package_main()
