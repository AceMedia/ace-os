"""Linux power supplies, udev input classification and a finite Vulkan sample."""
import os
import re
import shutil
import subprocess
from pathlib import Path


def read_field(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def power_status(root=Path("/sys/class/power_supply")):
    rows = []
    for supply in sorted(root.glob("*")):
        kind = read_field(supply / "type")
        if kind == "Battery":
            if read_field(supply / "present") == "0":
                rows.append(f"{supply.name} · battery absent")
                continue
            capacity = read_field(supply / "capacity")
            scope = "Peripheral battery" if read_field(supply / "scope") == "Device" else "Battery"
            details = [scope, supply.name, read_field(supply / "status")]
            if capacity.isdecimal() and 0 <= int(capacity) <= 100:
                details.append(f"{capacity}%")
            rows.append(" · ".join(filter(None, details)))
        elif kind:
            online = {"0": "offline", "1": "online"}.get(read_field(supply / "online"), "state unknown")
            rows.append(f"{supply.name} · {kind} · {online}")
    return "\n".join(rows) or "Linux reported no power supply data."


def input_status(root=Path("/sys/class/input"), database=Path("/run/udev/data")):
    devices = set()
    unknown = 0
    nodes = sorted(root.glob("event*"))
    for node in nodes:
        properties = set(read_field(database / ("c" + read_field(node / "dev"))).splitlines())
        if "E:ID_INPUT=1" not in properties:
            unknown += 1
            continue
        name = read_field(node / "device/name") or node.name
        for flag, kind in (("TOUCHSCREEN", "Touchscreen"), ("TABLET", "Pen tablet"),
                           ("TOUCHPAD", "Touchpad")):
            if f"E:ID_INPUT_{flag}=1" in properties:
                devices.add(f"{kind} · {name}")
    if not nodes:
        return "Linux exposed no input event devices."
    rows = sorted(devices)
    if unknown:
        rows.append(f"Input classification unavailable for {unknown} of {len(nodes)} event devices.")
    elif not devices:
        rows.append("No touchscreen, pen tablet or touchpad identified by udev.")
    return "\n".join(rows)


def presentation_status():
    wayland = os.environ.get("WAYLAND_DISPLAY")
    x11 = os.environ.get("DISPLAY")
    if not (wayland or x11):
        return "Open a graphical desktop to test Vulkan presentation."
    cube = shutil.which("vkcube") if x11 else shutil.which("vkcube-wayland")
    if not cube:
        return "The Vulkan cube for this display is unavailable. Install vulkan-tools."
    from . import hardware_profile
    profile = hardware_profile.detect()
    args = [cube, "--c", "60"]
    vendor = hardware_profile.GPU_TARGETS.get(profile.active)
    index = None
    probe = shutil.which("vulkaninfo")
    if probe:
        try:
            summary = subprocess.run([probe, "--summary"], timeout=5, capture_output=True,
                                     text=True, errors="replace", env={**os.environ, "LC_ALL": "C"})
            index = hardware_profile.vulkan_gpu_index(summary.stdout, vendor) if summary.returncode == 0 else None
            if index is not None:
                args.extend(["--gpu_number", index])
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        run = subprocess.run(args, timeout=12, capture_output=True,
                             text=True, errors="replace", env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return "The cube timed out after 12 seconds."
    except OSError as exc:
        return f"Could not start the cube · {exc}"
    fallback = f" · No matching {vendor} Vulkan GPU could be selected; tested the default adapter" if vendor and index is None else ""
    output = run.stdout + "\n" + run.stderr
    if run.returncode:
        diagnostic = next((line for line in reversed(output.splitlines()) if line.strip()), "")
        return f"Cube failed (exit {run.returncode})" + (f" · {diagnostic[:160]}" if diagnostic else "") + fallback
    adapter = re.search(r"Selected GPU \d+: (.+), type: (\w+)", output)
    if not adapter:
        return "Cube exited successfully (60-frame limit) · adapter undisclosed" + fallback
    name, kind = adapter.groups()
    classes = {"cpu": "Software (CPU)", "integratedgpu": "Integrated GPU",
               "discretegpu": "Discrete GPU", "virtualgpu": "Virtual GPU"}
    return f"Cube exited successfully (60-frame limit) · {classes.get(kind.lower(), kind)} · {name}" + fallback
