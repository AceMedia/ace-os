"""Exercise real Tk event ordering without sending input to a physical device."""
import sys
import subprocess
import time
from pathlib import Path
import tkinter as tk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop.touch_context import TouchEvents, install

root = tk.Tk()
changes = []
observer = TouchEvents(root, lambda: changes.append(True))
assert not observer.matched(1, 2)
subprocess.run(["xinput", "create-master", "AceQA"], check=True, timeout=5)
try:
    deadline = time.monotonic() + 3
    while not changes and time.monotonic() < deadline:
        root.update()
        time.sleep(.02)
    assert changes, "The live XI2 subscription missed an input hierarchy change"
finally:
    subprocess.run(["xinput", "remove-master", "AceQA pointer"], check=True, timeout=5)
records = []
class TestTouch:
    def matched(self, start, end):
        return start in {1000, 3000, 5000, 7000}
install(root, TestTouch())
button = tk.Button(root, command=lambda: records.append("primary"))
button.bind("<ButtonRelease-3>", lambda _: records.append("context"))
button.pack()
root.update()

def emit(pattern, stamp, x=5):
    button.event_generate(pattern, x=x, y=5, time=stamp)
    root.update()

def tap(start, duration, move=False):
    emit("<Enter>", start)
    emit("<ButtonPress-1>", start)
    if move:
        emit("<B1-Motion>", start+100, 24)
        emit("<B1-Motion>", start+200, 5)
    emit("<ButtonRelease-1>", start+duration)

tap(1000,100)
tap(3000,800)
tap(5000,800,True)
tap(6000,800)
emit("<ButtonPress-1>",7000)
emit("<Button-4>",7100)
emit("<ButtonRelease-1>",7900)
emit("<ButtonRelease-3>",9000)
button.focus_force()
emit("<Shift-F10>",10100)
assert records == ["primary","context","primary","primary","primary","context","context"],records
root.destroy()
print("X11 observer opened; Tk tap, hold, drag, mouse hold, scroll, right-click and keyboard menu passed")
