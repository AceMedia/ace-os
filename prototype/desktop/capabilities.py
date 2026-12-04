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
from . import theme as t, hardware_profile
from .hardware_checks import input_status, opengl_status, power_status, presentation_status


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

    return describe_vulkan(result.stdout)


def describe_vulkan(summary):
    labels = {"INTEGRATED_GPU": "Integrated GPU", "DISCRETE_GPU": "Discrete GPU",
              "VIRTUAL_GPU": "Virtual GPU", "CPU": "Software (CPU)"}
    rows = []
    kinds = set()
    for block in re.split(r"^GPU\d+:\s*$", summary, flags=re.M)[1:]:
        fields = dict(re.findall(r"^\s*(deviceType|deviceName|apiVersion)\s*=\s*(.+)$", block, re.M))
        if not fields.get("deviceName"):
            continue
        kind = fields.get("deviceType", "").removeprefix("PHYSICAL_DEVICE_TYPE_")
        kinds.add(kind)
        version = fields.get("apiVersion")
        api = f" · Vulkan {version}" if version else ""
        rows.append(f"{labels.get(kind, 'Device type unknown')} · {fields['deviceName']}{api}")
    if not rows:
        return "The Vulkan loader reported no devices in this session."
    if len(rows) > 3:
        rows = [*rows[:3], f"{len(rows) - 3} more Vulkan devices"]
    if kinds & {"INTEGRATED_GPU", "DISCRETE_GPU"}:
        verdict = "Hardware Vulkan detected. Test Vulkan presentation to check this desktop."
    elif kinds == {"CPU"}:
        verdict = "Software Vulkan only. Proton games may be slow or fail to render."
    else:
        verdict = "Hardware acceleration unconfirmed. Check the renderer and test Vulkan presentation."
    return "\n".join([verdict, *rows])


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
    t.accent_rule(window).pack(fill="x")
    _, make_page = t.app_tabs(window)

    def page(title):
        frame = make_page(title, padx=16, pady=12)
        frame.columnconfigure(1, weight=1)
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
        (hardware, "Touch, pen and touchpad", input_status()),
        (graphics, "Vulkan devices", "Checking the Vulkan loader…"),
        (graphics, "X11 OpenGL", "Checking the OpenGL renderer…"),
        (graphics, "Render devices", "\n".join(render) or "No DRM render device found."),
        (software, "PyPI", "Available in a project virtual environment on all profiles with Python and pip."),
        (software, "piwheels", "Eligible for opt-in installs in a virtual environment" if piwheels_eligible()
         else "Unavailable for this OS, architecture or Python version"),
        (software, "Steam", "Client found" if shutil.which("steam") else "Steam client is not installed"),
    ]
    graphics_rows = {}
    for details, title, detail in rows:
        row = details.grid_size()[1]
        t.section_label(details, title).grid(row=row, column=0, sticky="nw", padx=(0, 16), pady=(9, 7))
        detail_label = tk.Label(details, text=detail, bg=t.BG, fg=t.INK, font=(t.BODY, 12),
                                anchor="nw", justify="left", wraplength=420)
        detail_label.grid(row=row, column=1, sticky="ew", pady=(6, 7))
        detail_label.bind("<Configure>", lambda event: event.widget.configure(
            wraplength=max(1, event.width - 4)))
        tk.Frame(details, bg=t.LINE, height=1).grid(row=row + 1, column=0, columnspan=2, sticky="ew")
        if details is graphics:
            graphics_rows[title] = detail_label
        if title == "Vulkan devices":
            display_result(detail_label, window, vulkan_status)
        elif title == "X11 OpenGL":
            display_result(detail_label, window, opengl_status)

    row = graphics.grid_size()[1]
    actions = tk.Frame(graphics, bg=t.BG)
    actions.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(12, 5))
    result = tk.Label(graphics, text="", bg=t.BG, fg=t.INK, justify="left",
                      anchor="w", font=(t.BODY, 12))
    result.grid(row=row + 1, column=0, columnspan=2, sticky="ew")
    result.bind("<Configure>", lambda event: result.configure(wraplength=max(1, event.width - 4)))

    def test_cube():
        button.configure(state="disabled")
        result.configure(text="Rendering 60 frames…")
        display_result(result, window, presentation_status, button)

    button = t.primary_button(actions, text="Test Vulkan presentation", command=test_cube)
    web = t.secondary_button(actions, text="Test WebGPU and WebGL",
                             command=lambda: open_browser_graphics(window))
    button.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=3)
    web.grid(row=0, column=1, sticky="w", pady=3)

    def arrange_actions(event):
        side_by_side = event.width >= button.winfo_reqwidth() + web.winfo_reqwidth() + 12
        web.grid_configure(row=0 if side_by_side else 1, column=1 if side_by_side else 0)

    actions.bind("<Configure>", arrange_actions)

    def copy_graphics():
        values = {"Platform": arch}
        values.update((name, label.cget("text")) for name, label in graphics_rows.items())
        values["Vulkan presentation"] = result.cget("text") or "Not run"
        window.clipboard_clear()
        window.clipboard_append("\n".join(f"{name}: {value}" for name, value in values.items()))
        copy.configure(text="Copied graphics report")

    copy = t.secondary_button(graphics, text="Copy graphics report", command=copy_graphics)
    copy.grid(row=row + 2, column=0, columnspan=2, sticky="w", pady=(4, 3))



if __name__ == "__main__":
    package_main()
