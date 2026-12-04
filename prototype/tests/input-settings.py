"""Exercise desktop Input settings against a dedicated Xvfb server only."""
import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import input_settings as prefs, theme

with tempfile.TemporaryDirectory() as temp, patch.object(Path, "home", return_value=Path(temp)):
    root=tk.Tk()
    theme.apply(root,"dark")
    raw=prefs.command("xinput","--list","--short")
    if "Xvfb mouse" not in raw:
        raise SystemExit("This test requires its own Xvfb display")
    xid=prefs.command("xinput","list","--id-only","Xvfb mouse").strip()
    for key,prop in prefs.PROPERTIES.items():
        args=["--type=float","--format=32"] if key=="speed" else ["--type=int","--format=8"]
        prefs.command("xinput","set-prop",*args,xid,prop,"0")
    prefs.command("xinput", "set-prop", "--type=int", "--format=8", xid, prefs.PROFILE_AVAILABLE, "1", "1", "1")
    prefs.command("xinput", "set-prop", "--type=int", "--format=8", xid, prefs.PROFILE_PROP, "1", "0", "0")
    for key, (prop, offered, _, _) in prefs.METHODS.items():
        values = ("1", "1") if key == "click" else ("1", "1", "0")
        enabled = ("1", "0") if key == "click" else ("1", "0", "0")
        for name, bits in ((prop, enabled), (offered, values), (f"{prop} Default", enabled)):
            prefs.command("xinput", "set-prop", "--type=int", "--format=8", xid, name, *bits)
    prefs.command("xinput", "set-prop", "--type=float", "--format=32", xid,
                  "libinput Accel Speed Default", "0")
    prefs.populate(root,root)
    root.update()
    def walk(w):
        for child in w.winfo_children():yield child;yield from walk(child)
    ws=list(walk(root))
    layout=next(w for w in ws if isinstance(w,ttk.Combobox) and any(v.endswith("(gb)") for v in w["values"]))
    profile = next(w for w in ws if isinstance(w, ttk.Combobox) and tuple(w["values"]) == ("Adaptive", "Flat"))
    profile.set("Flat")
    newlayout="gb" if prefs.keyboard()["layout"]!="gb" else "de"
    layout.set(next(v for v in layout['values'] if v.endswith("("+newlayout+")")))
    delay,rate,*_=(w for w in ws if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox))
    for entry,value in ((delay,"480"),(rate,"24")):
        entry.delete(0,"end");entry.insert(0,value)
    for box in (w for w in ws if isinstance(w,ttk.Checkbutton) and w["text"] in prefs.POINTER_LABELS.values()):
        box.invoke()
    speed=next(w for w in ws if isinstance(w,tk.Scale));speed.set(.55)
    submit=next(w for w in ws if isinstance(w,ttk.Button) and w["text"]=="APPLY INPUT SETTINGS")
    submit.invoke();root.update()
    assert prefs.keyboard() | dict(layout=newlayout, variant="",delay=480,rate=24) == prefs.keyboard()
    live = prefs.pointers()[xid][1]
    assert all(live[key] == 1 for key in prefs.POINTER_LABELS)
    assert live["speed"] == .55 and live["profile"] == "Flat"
    assert live["click_options"] == ("Bottom corners", "Finger count")
    assert live["scroll_options"] == ("Two fingers", "Edge", "Off")
    next(w for w in ws if isinstance(w, ttk.Button) and w["text"] == "COPY DEVICE SETTINGS").invoke()
    assert "Xvfb mouse" in root.clipboard_get()
    assert prefs.read()["keyboard"]==dict(layout=newlayout,variant="",delay=480,rate=24)
    prefs.set_keyboard(dict(model="pc105", layout="gb", variant=""))
    mapping = lambda: next(line.split("=")[1].split() for line in prefs.command("xmodmap", "-pke").splitlines()
                           if line.split()[1] == "11")
    assert mapping()[:2] == ["2", "quotedbl"]
    prefs.set_keyboard(dict(model="pc105", layout="us", variant=""))
    assert mapping()[:2] == ["2", "at"]
    prefs.set_keyboard(dict(model="pc105", layout="gb", variant="mac"))
    assert mapping()[:2] == ["2", "at"]
    assert prefs.keyboard() | dict(model="pc105", layout="gb", variant="mac") == prefs.keyboard()
    prefs.set_keyboard(dict(layout="us",delay=700,rate=37))
    prefs.set_pointer(xid,prefs.pointers()[xid][1],dict(speed=0,left=0,tap=0,natural=0,tap_drag=0,typing_guard=0,profile="Adaptive"))
    assert not prefs.restore()
    assert prefs.keyboard() | dict(layout=newlayout,variant="",delay=480,rate=24) == prefs.keyboard()
    assert prefs.pointers()[xid][1]["profile"] == "Flat"
    assert prefs.profile_bits("libinput Accel Profile Enabled (50): 0, 1", prefs.PROFILE_PROP) == (0, 1)
    assert prefs.pointers()[xid][1]["tap"]==1
    assert prefs.pointers()[xid][1]["tap_drag"] == prefs.pointers()[xid][1]["typing_guard"] == 1
    def button(label):
        return next(w for w in walk(root) if isinstance(w, ttk.Button) and w["text"] == label)

    button("STEADY TAP PRESET").invoke()
    assert speed.get() == -.35
    button("DISCARD POINTER EDITS").invoke()
    assert speed.get() == .55
    assert prefs.pointers()[xid][1]["speed"] == .55
    button("STEADY TAP PRESET").invoke()
    submit.invoke()
    assert prefs.pointers()[xid][1]["speed"] == -.35
    prefs.set_pointer(xid, prefs.pointers()[xid][1], {"speed": 0})
    button("REFRESH DEVICES").invoke()
    button("REAPPLY SAVED SETTINGS").invoke()
    assert prefs.pointers()[xid][1]["speed"] == -.35
    button("DRIVER DEFAULTS").invoke()
    submit.invoke()
    assert prefs.pointers()[xid][1]["speed"] == 0
    prefs.set_pointer(xid, live, {"click": "Finger count", "scroll": "Off"})
    assert prefs.pointers()[xid][1]["click"] == "Finger count"
    assert prefs.pointers()[xid][1]["scroll"] == "Off"
    target = next(w for w in walk(root) if isinstance(w, tk.Canvas)
                                      and getattr(w.master, "ace_title", "") == "Pointer click test")
    centre_x = target.winfo_width() // 2
    centre_y = target.winfo_height() // 2
    target.event_generate("<ButtonPress-1>", x=centre_x + 3, y=centre_y + 4)
    target.event_generate("<ButtonRelease-1>", x=centre_x + 6, y=centre_y + 8)
    assert any("press 5 px, release 10 px. Press to release: +3, +4 px" in root.getvar(w["textvariable"])
               for w in target.master.winfo_children() if isinstance(w, tk.Label))
    prefs.write({"devices": {"Xvfb mouse": {"click": "Unsupported saved method", "tap": 0}}})
    assert prefs.restore(), "A failed saved property should be reported"
    assert prefs.pointers()[xid][1]["tap"] == 0, "Remaining settings should still restore"
    prefs.set_pointer(xid, prefs.pointers()[xid][1], {"tap": 1})
    button("REAPPLY SAVED SETTINGS").invoke()
    assert prefs.pointers()[xid][1]["tap"] == 0, "Reapply should also keep going after an unsupported option"
    assert any("Could not reapply every setting" in root.getvar(w["textvariable"])
               for w in walk(root) if isinstance(w, tk.Label) and w["textvariable"])

    root.destroy()
print("Native X settings changed from Tk and restored; fixture XInput properties verified")
