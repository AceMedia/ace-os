"""Exercise live diagnostics with Linux sysfs and udev snapshots."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import hardware_checks as hw
from desktop.capabilities import describe_vulkan


class HardwareChecks(unittest.TestCase):
    def test_vulkan_renderer_verdict(self):
        software = "GPU0:\n deviceType = PHYSICAL_DEVICE_TYPE_CPU\n deviceName = llvmpipe\n"
        hardware = "GPU1:\n deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU\n deviceName = Intel UHD\n"
        virtual = "GPU0:\n deviceType = PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU\n deviceName = Virtio\n"
        self.assertIn("Software Vulkan only", describe_vulkan(software))
        self.assertIn("Hardware Vulkan detected", describe_vulkan(software + hardware))
        self.assertIn("Hardware acceleration unconfirmed", describe_vulkan(virtual))
        self.assertIn("no devices", describe_vulkan(""))

    def test_power_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIn("no power supply", hw.power_status(root))
            for name, fields in (("BAT0", {"type": "Battery", "status": "Discharging", "capacity": "71"}),
                                 ("AC", {"type": "Mains", "online": "0"}),
                                 ("PEN", {"type": "Battery", "scope": "Device", "capacity": "95"})):
                (root / name).mkdir()
                for key, value in fields.items():
                    (root / name / key).write_text(value)
            text = hw.power_status(root)
            self.assertIn("Discharging · 71%", text)
            self.assertIn("Peripheral battery · PEN · 95%", text)
            self.assertIn("Mains · offline", text)

    def test_input_classification(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIn("no input event", hw.input_status(root, root))
            for i, flag in enumerate(("TABLET", "TOUCHSCREEN", "TOUCHPAD")):
                node = root / f"event{i}"
                (node / "device").mkdir(parents=True)
                (node / "dev").write_text(f"13:{i}")
                (node / "device/name").write_text("Digitiser")
                (root / f"c13:{i}").write_text(f"E:ID_INPUT=1\nE:ID_INPUT_{flag}=1\n")
            self.assertEqual(hw.input_status(root, root), "Pen tablet · Digitiser\nTouchscreen · Digitiser")
            (root / "c13:1").unlink()
            self.assertIn("unavailable for 1 of 3", hw.input_status(root, root))

    @patch.dict(hw.os.environ, {"DISPLAY": ":1"}, clear=True)
    @patch.object(hw.shutil, "which", return_value="/usr/bin/vkcube")
    @patch.object(hw.subprocess, "run")
    def test_cube_results(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, "", "Selected GPU 0: llvmpipe, type: Cpu")
        self.assertIn("Software (CPU) · llvmpipe", hw.presentation_status())
        self.assertEqual(run.call_args.args[0], ["/usr/bin/vkcube", "--c", "60"])
        run.return_value = subprocess.CompletedProcess([], 1, "", "Cannot open display")
        self.assertIn("Cube failed (exit 1)", hw.presentation_status())
        run.side_effect = subprocess.TimeoutExpired([], 12)
        self.assertIn("timed out", hw.presentation_status())


if __name__ == "__main__":
    unittest.main()
