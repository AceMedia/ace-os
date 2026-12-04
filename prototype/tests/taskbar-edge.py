"""Run on a private X11 display with Openbox to exercise all four dock edges."""
import ctypes
import time
import tkinter as tk
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import appearance, panel, theme, wallpaper


def settle(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        root.update()
        time.sleep(.005)


root = tk.Tk()
root.attributes("-type", "desktop")
width, height = root.winfo_screenwidth(), root.winfo_screenheight()
root.geometry(f"{width}x{height}+0+0")
prefs = appearance.Appearance()
prefs.values.update(autohide=True, animated=False, picture=False)
prefs.keep_taskbar_open = lambda: False
canvas, _ = wallpaper.build(root, prefs)
canvas.pack(fill="both", expand=True)
dock = panel.dock(root)
assert dock is not root
bar = tk.Frame(dock, height=40)
bar.pack(fill="both", expand=True)
bar.ace_grip = tk.Label(bar, text="grip")
bar.ace_grip.pack()
bar.ace_arrange = lambda edge: None
menu = tk.Menu(dock, tearoff=False)
menu.add_command(label="Keep open")
dock.ace_panel_context = menu
panel.reserve(dock, bar, prefs, root)
app = tk.Toplevel(root)
app.title("Ordinary app")
app.attributes("-zoomed", True)
clicked = []
app.bind("<Button-1>", lambda _: clicked.append(True))
core = ctypes.CDLL("libX11.so.6")
xtest = ctypes.CDLL("libXtst.so.6")
core.XOpenDisplay.argtypes = [ctypes.c_char_p]
core.XOpenDisplay.restype = ctypes.c_void_p
core.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
core.XCloseDisplay.argtypes = [ctypes.c_void_p]
xtest.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_ulong]
xtest.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
display = core.XOpenDisplay(None)


def move(x, y):
    xtest.XTestFakeMotionEvent(display, -1, x, y, 0)
    core.XSync(display, 0)


try:
    settle(.5)
    for edge in panel.EDGES:
        side = edge in ("left", "right")
        def depth():
            return dock.winfo_width() if side else dock.winfo_height()
        def point(inset):
            return {"top": (width//2, inset), "bottom": (width//2, height-1-inset),
                    "left": (inset, height//2), "right": (width-1-inset, height//2)}[edge]

        prefs.values["taskbar_edge"] = edge
        move(width//2, height//2)
        settle(.65)
        assert depth() == 3, (edge, "hidden", depth())
        move(*point(0))
        samples = []
        for _ in range(45):
            settle(.008)
            samples.append(depth())
        full = depth()
        assert full > 3 and any(3 < d < full for d in samples), (edge, "slide", samples)
        hit = root.winfo_containing(*point(8))
        assert hit and hit.winfo_toplevel() == dock, (edge, "stack", hit)
        menu.post(width//2, height//2)
        move(width//2+4, height//2+4)
        settle(.55)
        assert depth() == full, (edge, "menu")
        menu.unpost()
        move(*point(full+3))
        # The shadow is desktop canvas artwork. An app beneath the pointer receives
        # a normal X11 click even while the dock is fully extended.
        hit = root.winfo_containing(*point(full+3))
        assert hit and hit.winfo_toplevel() == app, (edge, "shadow hit", hit)
        assert len(canvas.find_withtag("panel-shadow")) == 3
        clicked.clear()
        for pressed in (1, 0):
            xtest.XTestFakeButtonEvent(display, 1, pressed, 0)
        core.XSync(display, 0)
        settle(.1)
        assert clicked, (edge, "shadow intercepted click")
        move(width//2, height//2)
        settle(.62)
        assert depth() == 3, (edge, "hide")
        print(edge, "slide, maximised app, menu hold and click-through shadow passed")
    prefs.values["autohide"] = False
    settle(.5)
    original_pointer = dock.winfo_pointerxy
    reads = []
    def read_pointer():
        reads.append(True)
        return original_pointer()
    dock.winfo_pointerxy = read_pointer
    settle(.55)
    assert depth() > 3 and not reads
    print("Fixed taskbar stayed visible without polling the pointer.")
    # Tk's original screen dimensions can outlive a RandR resolution change.
    root.ace_screen_size = (480, 720)
    assert theme.screen_size(dock) == (480, 720)
    x, y = panel.popup_position(dock, "right", 320, 400)
    assert 0 <= x <= 160 and 0 <= y <= 320, (x, y)
    print("Taskbar popup stayed inside the updated portrait bounds.")
finally:
    core.XCloseDisplay(display)
    root.destroy()
