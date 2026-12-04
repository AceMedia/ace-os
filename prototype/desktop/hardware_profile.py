"""Resolve a Boot Studio preference against Linux's current hardware inventory."""
from dataclasses import dataclass
from pathlib import Path
import platform
import re

from .hardware_checks import read_field

VENDORS = {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA",
           "0x1af4": "Virtio", "0x14e4": "Broadcom"}
GPU_TARGETS = {"pc-intel": "Intel", "pc-amd": "AMD", "pc-nvidia": "NVIDIA"}
LABELS = {"auto": "Automatic", "surface-x64": "Microsoft Surface", "steam-deck": "Steam Deck",
          "intel-mac": "Intel Mac", **GPU_TARGETS}


@dataclass(frozen=True)
class HardwareProfile:
    requested: str
    active: str
    graphics: tuple
    matched: bool

    def description(self):
        requested = LABELS.get(self.requested, "Unsupported preference")
        chosen = LABELS.get(self.active, "Automatic")
        if self.requested == "auto":
            return f"Automatic · {chosen}" if self.active != "auto" else chosen
        if self.matched:
            return f"{requested} · hardware matched"
        return f"{requested} requested · using {chosen.lower()} detection"

    def appearance_defaults(self):
        if self.active == "surface-x64":
            return {"taskbar_layout": "Centred", "autohide": False}
        if self.active == "steam-deck":
            return {"taskbar_layout": "Dashboard", "animated": False}
        return {}


def detect(cmdline=None, sysroot=Path("/sys"), architecture=None):
    words = (read_field(Path("/proc/cmdline")) if cmdline is None else cmdline).split()
    requested = next((word.partition("=")[2] for word in reversed(words)
                      if word.startswith("ace.hardware=")), "auto")
    isa = architecture or platform.machine()
    dmi = sysroot / "class/dmi/id"
    vendor = read_field(dmi / "sys_vendor").casefold()
    model = read_field(dmi / "product_name").casefold()
    detected = "auto"
    x64 = isa.casefold() in {"amd64", "x86_64"}
    if x64:
        if "microsoft" in vendor and "surface" in model:
            detected = "surface-x64"
        elif "valve" in vendor and model in {"jupiter", "galileo", "steam deck"}:
            detected = "steam-deck"
        elif "apple" in vendor:
            detected = "intel-mac"
    vendors = set()
    for node in (sysroot / "class/drm").glob("*"):
        if re.fullmatch(r"(?:card|renderD)\d+", node.name):
            value = read_field(node / "device/vendor").lower()
            if value:
                vendors.add(VENDORS.get(value, value))
    # Some adapters have a PCI display function before a DRM render node appears.
    for device in (sysroot / "bus/pci/devices").glob("*"):
        if read_field(device / "class").startswith("0x03"):
            value = read_field(device / "vendor").lower()
            if value:
                vendors.add(VENDORS.get(value, value))
    matched = x64 and (requested == detected or GPU_TARGETS.get(requested) in vendors)
    active = requested if matched and requested != "auto" else detected
    return HardwareProfile(requested, active, tuple(sorted(vendors)), matched)


def vulkan_gpu_index(summary, vendor=None):
    """Use Vulkan's own device index for the first physical GPU matching the optional vendor."""
    for match in re.finditer(r"^GPU(\d+):\s*$(.*?)(?=^GPU\d+:\s*$|\Z)", summary, re.M | re.S):
        fields = dict(re.findall(r"^\s*(vendorID|deviceType)\s*=\s*(\S+)", match[2], re.M))
        if fields.get("deviceType", "").endswith(("INTEGRATED_GPU", "DISCRETE_GPU")):
            if vendor is None or VENDORS.get(fields.get("vendorID", "").lower()) == vendor:
                return match[1]
    return None
