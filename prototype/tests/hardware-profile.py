"""Check boot-media preferences against synthetic sysfs and actual saved preferences."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import appearance, hardware_profile as hp


class HardwareProfiles(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def field(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)

    def check(self, choice, arch="x86_64"):
        return hp.detect("quiet boot=live ace.hardware=" + choice, self.root, arch)

    def test_graphics_use_matching_render_or_display_pci_device(self):
        self.field("class/drm/renderD128/device/vendor", "0x8086")
        self.field("bus/pci/devices/0000:01:00.0/vendor", "0x10de")
        self.field("bus/pci/devices/0000:01:00.0/class", "0x030200")
        self.field("bus/pci/devices/0000:02:00.0/vendor", "0x1002")
        self.field("bus/pci/devices/0000:02:00.0/class", "0x040300")
        self.assertTrue(self.check("pc-intel").matched)
        self.assertTrue(self.check("pc-nvidia").matched)
        self.assertEqual(self.check("pc-amd").active, "auto")
        self.field("bus/pci/devices/0000:02:00.0/class", "0x030000")
        self.assertEqual(self.check("pc-amd", "AMD64").active, "pc-amd")
        self.assertEqual(self.check("pc-amd", "aarch64").active, "auto")
        self.assertFalse(self.check("raspberry-pi").matched)

    def test_dmi_defaults_and_user_override(self):
        self.field("class/dmi/id/sys_vendor", "Valve")
        self.field("class/dmi/id/product_name", "Galileo")
        profile = self.check("steam-deck")
        self.assertTrue(profile.matched)
        self.assertEqual(self.check("pc-amd").active, "steam-deck")
        self.assertEqual(profile.appearance_defaults()["taskbar_layout"], "Dashboard")
        with patch.object(hp, "detect", return_value=profile):
            prefs = self.root / "home"
            prefs.mkdir()
            saved = {"animated": True, "taskbar_layout": "Left"}
            (prefs / "appearance.json").write_text(json.dumps(saved))
            actual = appearance.Appearance(prefs).values
            self.assertEqual((actual["animated"], actual["taskbar_layout"]), (True, "Left"))
        self.field("class/dmi/id/sys_vendor", "Microsoft Corporation")
        self.field("class/dmi/id/product_name", "Surface Pro 2")
        self.assertEqual(self.check("surface-x64").appearance_defaults()["taskbar_layout"], "Centred")
        self.assertFalse(self.check("surface-x64", "aarch64").matched)
        self.field("class/dmi/id/sys_vendor", "Apple Inc.")
        self.assertTrue(self.check("intel-mac").matched)
        self.assertEqual(self.check("intel-mac", "arm64").active, "auto")

    def test_vulkan_matches_actual_nonsoftware_index(self):
        summary = ("GPU0:\n vendorID = 0x1002\n deviceType = PHYSICAL_DEVICE_TYPE_CPU\n"
                   "GPU1:\n vendorID = 0x8086\n deviceType = INTEGRATED_GPU\n"
                   "GPU2:\n vendorID = 0x1002\n deviceType = DISCRETE_GPU\n")
        self.assertEqual(hp.vulkan_gpu_index(summary, "AMD"), "2")
        self.assertEqual(hp.vulkan_gpu_index(summary, "Intel"), "1")
        self.assertIsNone(hp.vulkan_gpu_index(summary, "NVIDIA"))


if __name__ == "__main__":
    unittest.main()
