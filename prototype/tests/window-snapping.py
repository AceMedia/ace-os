"""Run under isolated Xvfb. Exercise a real Openbox WM, XTEST input and EWMH struts."""
import os
import shutil
import sys
from pathlib import Path
import subprocess
import tempfile
import time
import tkinter as tk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import window_snap as snap


def run(*args):
    return subprocess.check_output(args, text=True, timeout=4).strip()


def until(test):
    limit = time.monotonic() + 3
    while time.monotonic() < limit:
        root.update()
        if test():
            return
        time.sleep(.02)
    raise AssertionError(test)


def window_id(name):
    # Window-manager helper windows may disappear during xdotool's tree walk.
    found = []

    def available():
        result = subprocess.run(["xdotool", "search", "--name", f"^{name}$"],
                                capture_output=True, text=True, timeout=4)
        if result.returncode == 0:
            found.extend(result.stdout.splitlines())
        return bool(found)

    until(available)
    return found[-1]


def frame(win, wid):
    left, right, top, bottom = snap.numbers(run("xprop", "-id", wid, "_NET_FRAME_EXTENTS"))
    return (win.winfo_rootx() - left, win.winfo_rooty() - top,
            win.winfo_width() + left + right, win.winfo_height() + top + bottom)


def drag(win, wid, to_x, to_y):
    x, y, _, _ = frame(win, wid)
    run("xdotool", "mousemove", str(x + 60), str(y + 10), "mousedown", "1", "sleep", ".08",
        "mousemove", str(x + 74), str(y + 17), "sleep", ".16",
        "mousemove", str(to_x), str(to_y), "sleep", ".1", "mouseup", "1")


def waiting_geometry(win, wid, expected):
    try:
        until(lambda: frame(win, wid) == expected)
    except AssertionError:
        raise AssertionError((expected, frame(win, wid))) from None


assert snap.work_area((0, 0, 800, 600), (1600, 600), [[0,0,40,0,0,0,0,0,800,1599,0,0]]) == (0,0,800,600)
assert snap.work_area((800, 0, 800, 600), (1600, 600), [[0,0,40,0,0,0,0,0,800,1599,0,0]]) == (800,40,800,560)

with tempfile.TemporaryDirectory() as folder:
    os.environ["XDG_CONFIG_HOME"] = folder
    os.environ["XDG_CONFIG_DIRS"] = "/etc/xdg"
    config = Path(folder, "openbox/rc.xml")
    config.parent.mkdir()
    base = Path("/etc/xdg/openbox/rc.xml").read_bytes()
    customised = base.replace(b"</keyboard>", b'<keybind key="W-Left"><action name="Raise"/></keybind></keyboard>')
    assert snap.bindings(customised).count(b'key="W-Left"') == 1
    assert b'<keybind key="W-Left"><action name="Raise"/></keybind>' in snap.bindings(customised)
    personal_drag = base.replace(b'<action name="Move"/>', b'<action name="Raise"/><action name="Move"/>')
    assert b"drop $wid" not in snap.bindings(personal_drag)
    assert not config.exists()
    wm = subprocess.Popen(["openbox"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        root = tk.Tk()
        root.withdraw()
        until(lambda: "window id #" in run("xprop", "-root", "_NET_SUPPORTING_WM_CHECK"))
        snap.install()
        updated = config.read_bytes()
        assert updated == snap.bindings(base)
        snap.install()
        assert config.read_bytes() == updated and snap.bindings(updated) == updated
        time.sleep(.25)
        panel = tk.Toplevel(root)
        panel.title("Ace snap test panel")
        panel.attributes("-type", "dock")
        panel.geometry("1000x40+0+660")
        root.update()
        dock = window_id("Ace snap test panel")
        run("xprop", "-id", dock, "-f", "_NET_WM_STRUT_PARTIAL", "32c", "-set", "_NET_WM_STRUT_PARTIAL",
            "0, 0, 0, 40, 0, 0, 0, 0, 0, 0, 0, 999")
        until(lambda: snap.numbers(run("xprop", "-root", "_NET_WORKAREA"))[:4] == [0,0,1000,660])
        windows = []
        for i in range(2):
            win = tk.Toplevel(root)
            win.title(f"Ace snap test {i}")
            win.geometry(f"300x200+{190 + i * 220}+115")
            root.update()
            wid = window_id(f"Ace snap test {i}")
            windows.append((win, wid))
        run("xdotool", "windowactivate", "--sync", windows[0][1])
        actions = []
        snap.listen_shortcuts(root, {b"start": lambda: actions.append("start"),
                                      b"files": lambda: actions.append("files")})
        run("xdotool", "key", "super+space")
        until(lambda: actions == ["start"])
        run("xdotool", "key", "super+e")
        until(lambda: actions == ["start", "files"])
        if shutil.which("xcape"):
            xcape = subprocess.Popen(["xcape", "-d", "-t", "500", "-e", "Super_L=Control_L|Shift_L|XF86LaunchA"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(.2)
                run("xdotool", "key", "super+e")
                until(lambda: actions == ["start", "files", "files"])
                run("xdotool", "key", "Super_L")
                until(lambda: actions == ["start", "files", "files", "start"])
            finally:
                xcape.terminate()
                xcape.wait(timeout=4)
        run("xdotool", "windowactivate", "--sync", windows[0][1], "key", "alt+Tab")
        until(lambda: run("xdotool", "getactivewindow") == windows[1][1])
        run("xdotool", "key", "alt+shift+Tab")
        until(lambda: run("xdotool", "getactivewindow") == windows[0][1])
        for i, (win, wid) in enumerate(windows):
            run("wmctrl", "-ir", hex(int(wid)), "-b", "add,maximized_horz,maximized_vert")
            until(lambda: frame(win, wid) == (0, 0, 1000, 660))
            run("xdotool", "windowactivate", "--sync", wid, "key", "super+" + ("Right" if i else "Left"))
            waiting_geometry(win, wid, (500 * i, 0, 500, 660))
        print("Keyboard frames:", [frame(*w) for w in windows], flush=True)
        for i, (win, wid) in enumerate(windows):
            run("wmctrl", "-ir", hex(int(wid)), "-e", f"1,{180 + i*200},130,300,200")
        for win, wid in windows:
            until(lambda: win.winfo_width() == 300 and win.winfo_height() == 200)
        win, wid = windows[0]
        run("xdotool", "windowactivate", "--sync", wid)
        before = frame(win, wid)
        drag(win, wid, 380, 200)
        until(lambda: frame(win, wid) != before)
        assert frame(win, wid)[2:] == before[2:]
        moved = frame(win, wid)
        x, y = moved[:2]
        run("xdotool", "mousemove", str(x+60), str(y+10), "mousedown", "1", "sleep", ".08",
            "mousemove", str(x+88), str(y+15), "sleep", ".12", "mousemove", "0", "350",
            "sleep", ".1", "key", "Escape", "mouseup", "1")
        time.sleep(.18)
        root.update()
        assert frame(win, wid) == moved, "Escape must cancel a drag even at the screen edge"
        for i, (win, wid) in enumerate(windows):
            run("xdotool", "windowactivate", "--sync", wid)
            drag(win, wid, 999 if i else 0, 210)
            waiting_geometry(win, wid, (500 * i, 0, 500, 660))
        print("Titlebar drop frames:", [frame(*w) for w in windows], flush=True)
        run("xprop", "-id", dock, "-f", "_NET_WM_STRUT_PARTIAL", "32c", "-set", "_NET_WM_STRUT_PARTIAL",
            "80, 0, 0, 0, 0, 699, 0, 0, 0, 0, 0, 0")
        until(lambda: snap.numbers(run("xprop", "-root", "_NET_WORKAREA"))[:4] == [80,0,920,700])
        for i, (win, wid) in enumerate(windows):
            run("xdotool", "windowactivate", "--sync", wid)
            drag(win, wid, 999 if i else 0, 150)
            waiting_geometry(win, wid, (80 + 460*i, 0, 460, 700))
        print("Titlebar drop with left panel:", [frame(*w) for w in windows], flush=True)
        # Two RandR heads. The panel reserves only the top of the right head.
        run("xrandr", "--setmonitor", "Left", "500/132x700/185+0+0", "none")
        run("xrandr", "--setmonitor", "Right", "500/132x700/185+500+0", "screen")
        assert "Monitors: 2" in run("xrandr", "--listactivemonitors")
        run("xprop", "-id", dock, "-f", "_NET_WM_STRUT_PARTIAL", "32c", "-set", "_NET_WM_STRUT_PARTIAL",
            "0, 0, 40, 0, 0, 0, 0, 0, 500, 999, 0, 0")
        for i, (win, wid) in enumerate(windows):
            run("xdotool", "windowactivate", "--sync", wid)
            drag(win, wid, 500 if i else 499, 230)
            expected = (500,40,250,660) if i else (250,0,250,700)
            waiting_geometry(win, wid, expected)
        print("Two-monitor inner-edge drops:", [frame(*w) for w in windows], flush=True)
        run("openbox", "--reconfigure")
        time.sleep(.15)
        for i, (win, wid) in enumerate(windows):
            run("xdotool", "windowactivate", "--sync", wid, "key", "super+" + ("Right" if i else "Left"))
            expected = (750,40,250,660) if i else (0,0,250,700)
            waiting_geometry(win, wid, expected)
        print("Two-monitor keyboard frames:", [frame(*w) for w in windows], flush=True)
        root.destroy()
    finally:
        wm.terminate()
        wm.wait(timeout=4)
