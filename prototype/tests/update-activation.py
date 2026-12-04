"""Exercise update choices with real Tk windows and disposable package markers."""
from pathlib import Path
import sys
import tempfile
import threading
import tkinter as tk
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import updates, update_activation as activation

root = tk.Tk()
root.withdraw()
panel = root.ace_panel_window = tk.Toplevel(root)
panel.withdraw()
prefs = SimpleNamespace(values={})
with tempfile.TemporaryDirectory() as folder:
    base = Path(folder)
    with patch.multiple(activation, VERSION_FILE=base/"version", REBOOT_REQUIRED=base/"reboot",
                        BOOT_PACKAGES_CHANGED=base/"changed"):
        activation.VERSION_FILE.write_text("0.1.9")
        model = updates.Updates(root, prefs)
        model.window = tk.Toplevel(root)
        model.window.withdraw()
        model.action_row = tk.Frame(model.window)
        root.ace_status = tk.StringVar(master=root)
        model.release_buttons = (tk.Button(model.window), tk.Button(model.window))
        model.iga_button = tk.Button(model.window)
        iga_version = "0.4+iga0.1.0~preview.24"
        model.responses.put(("check-ace", None, None, (True, {
            "installed": "0.1.9", "available": "", "iga_installed": "0.4", "iga_available": iga_version,
        })))
        model.poll()
        assert model.iga_available == iga_version and model.iga_button.winfo_manager() == "pack"
        assert "IGA 0.1.0 Preview 24" in model.iga_text.get()
        assert root.ace_status.get() == "Signed IGA update available in Ace Updates"
        model.responses.put(("install-iga-update", None, None, (True, {"iga_installed": iga_version})))
        model.poll()
        assert not model.iga_button.winfo_manager()
        assert "Reopen IGA" in model.iga_text.get()
        assert activation.pending(model.running_version) == ("", "")
        activation.VERSION_FILE.write_text("0.1.10")
        assert activation.pending(model.running_version)[0] == "apply"
        model.update_actions()
        buttons = model.action_row.winfo_children()[1].winfo_children()
        assert [str(b["text"]).lower() for b in buttons] == ["apply now", "later"]
        unsaved = tk.Toplevel(root)
        unsaved.title("Ace Files")
        unsaved.withdraw()
        buttons[0].invoke()
        assert "Ace Files" in model.release_text.get() and not getattr(root, "ace_apply_update", False)
        unsaved.destroy()
        panel.ace_capture = SimpleNamespace(process=object())
        buttons[0].invoke()
        assert "screen capture" in model.release_text.get() and not getattr(root, "ace_apply_update", False)
        panel.ace_capture.process = None
        with patch.object(threading, "enumerate", return_value=[SimpleNamespace(name="ace-file-copy")]):
            buttons[0].invoke()
            assert not getattr(root, "ace_apply_update", False)
        with patch.object(root, "quit") as quit_shell:
            buttons[0].invoke()
            quit_shell.assert_called_once()
            assert root.ace_apply_update
        activation.BOOT_PACKAGES_CHANGED.touch()
        assert activation.pending(model.running_version)[0] == "restart"
        activation.REBOOT_REQUIRED.touch()
        assert "requested" in activation.pending(model.running_version)[1]
        sys.modules.setdefault("desktop.power", SimpleNamespace(request=lambda *_: None))
        root.ace_status = tk.StringVar(root)
        model.update_actions()
        buttons = model.action_row.winfo_children()[1].winfo_children()
        assert [str(b["text"]).lower() for b in buttons] == ["restart now", "later"]
        buttons[1].invoke()
        assert not model.window.winfo_exists() and activation.pending(model.running_version)[0] == "restart"
        activation.BOOT_PACKAGES_CHANGED.unlink()
        activation.REBOOT_REQUIRED.unlink()
        assert activation.pending(activation.desktop_version()) == ("", "")
root.destroy()
print("Passed Apply, separate restart choices, defer, window, file-copy and capture guards.")
