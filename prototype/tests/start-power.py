"""Exercise the Start power controls without changing the host's power state."""
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import launcher, power

with patch.object(power.subprocess, "run") as run:
    for response, expected in [('s "yes"', True), ('s "challenge"', True),
                               ('s "na"', False), ('s "no"', False)]:
        run.return_value.stdout = response
        assert power.can_suspend() is expected
    run.side_effect = OSError("No system bus")
    assert not power.can_suspend()

with patch.object(power.subprocess, "run") as run, patch.object(power.dialog, "confirm") as confirm:
    confirm.return_value = False
    for action in ("reboot", "poweroff", "signout"):
        assert not power.request(None, action)
    assert run.call_count == 0
    confirm.return_value = True
    for action in ("reboot", "poweroff", "suspend"):
        assert power.request(None, action)
        assert run.call_args.args[0] == [
            "systemctl", "--no-ask-password", "--check-inhibitors=yes", "--no-block", action]
    assert power.request(None, "signout")
    assert run.call_args.args[0] == ["loginctl", "--no-ask-password", "terminate-session", ""]
    run.side_effect = subprocess.CalledProcessError(1, "systemctl", stderr="Operation inhibited by backup")
    with patch.object(power.messagebox, "showerror") as error:
        assert not power.request(None, "reboot", confirm=False)
        assert "inhibited by backup" in error.call_args.args[1]
print("Power capability, cancellation, confirmation, inhibitors and denial checks passed.")

if "--gui" in sys.argv:
    import tkinter as tk
    from tkinter import ttk

    def visible(widget):
        found = {}
        for child in widget.winfo_children():
            if child.winfo_ismapped() and isinstance(child, (tk.Button, ttk.Button)):
                found[child.cget("text").casefold()] = child
            found.update(visible(child))
        return found

    root = tk.Tk()
    root.geometry("360x480")
    with patch.object(launcher, "available_apps", return_value=[]), \
            patch.dict(os.environ, {"XDG_SEAT_PATH": "/org/freedesktop/DisplayManager/Seat0"}):
        for kind in ("full", "light"):
            with patch.object(power, "can_suspend", return_value=True) as check, patch.object(power, "request") as dispatch:
                status = tk.StringVar(root)
                view = (launcher.TileLauncher(root, status, None, [], []) if kind == "full"
                        else launcher.Launcher(root, status))
                view.pack(fill="both", expand=True)
                root.update()
                visible(view)["power"].invoke()
                root.update()
                buttons = visible(view)
                for key in ("standby", "restart", "shut down"):
                    assert key in buttons
                    assert buttons[key].winfo_rootx() + buttons[key].winfo_width() <= root.winfo_rootx() + root.winfo_width()
                buttons["restart"].invoke()
                root.update()
                dispatch.assert_called_once_with(root, "reboot")
                check.return_value = False
                visible(view)["power"].invoke()
                root.update()
                assert "standby" not in visible(view)
                signout = visible(view)["sign out"]
                assert signout.winfo_rootx() + signout.winfo_width() <= root.winfo_rootx() + root.winfo_width()
                dispatch.reset_mock()
                signout.invoke()
                root.update()
                dispatch.assert_called_once_with(root, "signout")
                view.destroy()
    root.destroy()
    print("Full and Light Power controls passed on 360px display.")
