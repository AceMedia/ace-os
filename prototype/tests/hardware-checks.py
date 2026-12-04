"""Exercise live diagnostics with Linux sysfs and udev snapshots."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import hardware_checks as hw, hardware_profile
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

    @patch.dict(hw.os.environ, {"DISPLAY": ":1"}, clear=True)
    @patch.object(hw.shutil, "which", return_value="/usr/bin/glxinfo")
    @patch.object(hw.subprocess, "run")
    def test_opengl_distinguishes_mesa_software_from_direct_rendering(self, run, which):
        run.return_value.stdout = ("direct rendering: Yes\n    Accelerated: no\n"
                                   "OpenGL renderer string: llvmpipe\n"
                                   "OpenGL core profile version string: 4.5 Mesa\n")
        self.assertEqual(hw.opengl_status(), "llvmpipe · 4.5 Mesa · Software rendering reported")
        run.side_effect = subprocess.CalledProcessError(1, "glxinfo")
        self.assertIn("could not initialise", hw.opengl_status())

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
            self.assertEqual(hw.input_status(root, root), "Pen tablet · Digitiser\nTouchpad · Digitiser\nTouchscreen · Digitiser")
            (root / "c13:1").unlink()
            self.assertIn("unavailable for 1 of 3", hw.input_status(root, root))

    @patch.dict(hw.os.environ, {"DISPLAY": ":1"}, clear=True)
    @patch.object(hw.shutil, "which", side_effect=lambda name: f"/usr/bin/{name}")
    @patch.object(hardware_profile, "detect",
                  return_value=hardware_profile.HardwareProfile("auto", "auto", (), True))
    @patch.object(hw.subprocess, "run")
    def test_auto_cube_prefers_physical_gpu_over_software_default(self, run, detect, which):
        summary = ("GPU0:\n deviceType = PHYSICAL_DEVICE_TYPE_CPU\n"
                   "GPU1:\n deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU\n")
        run.side_effect = [
            subprocess.CompletedProcess([], 0, summary),
            subprocess.CompletedProcess([], 0, "Selected GPU 1: Intel UHD, type: IntegratedGpu", ""),
        ]
        self.assertIn("Integrated GPU · Intel UHD", hw.presentation_status())
        self.assertEqual(run.call_args.args[0],
                         ["/usr/bin/vkcube", "--c", "60", "--gpu_number", "1"])

    @patch.dict(hw.os.environ, {"DISPLAY": ":1"}, clear=True)
    @patch.object(hw.shutil, "which", return_value="/usr/bin/vkcube")
    @patch.object(hw.subprocess, "run")
    @patch.object(hardware_profile, "detect", return_value=hardware_profile.HardwareProfile("auto", "auto", (), True))
    def test_cube_results(self, detect, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, "", "Selected GPU 0: llvmpipe, type: Cpu")
        self.assertIn("Software (CPU) · llvmpipe", hw.presentation_status())
        self.assertEqual(run.call_args.args[0], ["/usr/bin/vkcube", "--c", "60"])
        run.return_value = subprocess.CompletedProcess([], 1, "", "Cannot open display")
        self.assertIn("Cube failed (exit 1)", hw.presentation_status())
        run.side_effect = [subprocess.CompletedProcess([], 1, ""), subprocess.TimeoutExpired([], 12)]
        self.assertIn("timed out", hw.presentation_status())

    @patch.dict(hw.os.environ, {"DISPLAY": ":1"}, clear=True)
    @patch.object(hw.shutil, "which", return_value="/usr/bin/vkcube")
    @patch.object(hardware_profile, "detect",
                  return_value=hardware_profile.HardwareProfile("pc-intel", "pc-intel", ("Intel",), True))
    @patch.object(hw.subprocess, "run")
    def test_cube_reports_explicit_gpu_selection_and_fallback(self, run, detect, which):
        software = "GPU0:\n vendorID = 0x8086\n deviceType = PHYSICAL_DEVICE_TYPE_CPU\n"
        hardware = "GPU1:\n vendorID = 0x8086\n deviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU\n"
        run.side_effect = [
            subprocess.CompletedProcess([], 0, software + hardware),
            subprocess.CompletedProcess([], 0, "Selected GPU 1: Intel UHD, type: IntegratedGpu", ""),
            subprocess.CompletedProcess([], 0, software),
            subprocess.CompletedProcess([], 0, "Selected GPU 0: llvmpipe, type: Cpu", ""),
        ]
        self.assertIn("Integrated GPU · Intel UHD", hw.presentation_status())
        self.assertEqual(run.call_args.args[0], ["/usr/bin/vkcube", "--c", "60", "--gpu_number", "1"])
        result = hw.presentation_status()
        self.assertIn("Software (CPU) · llvmpipe", result)
        self.assertIn("No matching Intel Vulkan GPU could be selected", result)
        self.assertEqual(run.call_args.args[0], ["/usr/bin/vkcube", "--c", "60"])


def check_graphics_clipboard():
    import tkinter as tk
    from tkinter import ttk
    from desktop import capabilities

    def buttons(parent):
        for child in parent.winfo_children():
            if isinstance(child, ttk.Button):
                yield child
            yield from buttons(child)

    def result(label, _window, probe, button=None):
        label.configure(text=probe())
        if button is not None:
            button.configure(state="normal")

    root = tk.Tk()
    try:
        with (patch.object(capabilities, "display_result", side_effect=result),
              patch.object(capabilities, "vulkan_status", return_value="Vulkan fixture"),
              patch.object(capabilities, "opengl_status", return_value="OpenGL fixture"),
              patch.object(capabilities, "presentation_status", return_value="Rendered 60 frames")):
            capabilities.open_status(root)
            controls = {button["text"].casefold(): button for button in buttons(root)}
            copy = controls["copy graphics report"]
            copy.invoke()
            assert "Vulkan presentation: Not run" in root.clipboard_get()
            controls["test vulkan presentation"].invoke()
            copy.invoke()
            report = root.clipboard_get()
            assert "Vulkan devices: Vulkan fixture" in report
            assert "X11 OpenGL: OpenGL fixture" in report
            assert "Vulkan presentation: Rendered 60 frames" in report
    finally:
        root.destroy()
    print("Graphics report clipboard and latest presentation result passed.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--ui"]:
        check_graphics_clipboard()
    else:
        unittest.main()
