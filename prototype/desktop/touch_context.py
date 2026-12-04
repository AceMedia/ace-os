"""Turn a stationary X11 touchscreen hold into an existing Tk context action."""
import ctypes as c
from collections import deque
import tkinter as tk


class Cookie(c.Structure):
    _fields_ = [("type", c.c_int), ("serial", c.c_ulong), ("send", c.c_int),
                ("display", c.c_void_p), ("extension", c.c_int), ("kind", c.c_int),
                ("cookie", c.c_uint), ("data", c.c_void_p)]


class Raw(c.Structure):
    _fields_ = Cookie._fields_[:6] + [("time", c.c_ulong), ("device", c.c_int),
                                      ("source", c.c_int), ("contact", c.c_int)]


class Mask(c.Structure):
    _fields_ = [("device", c.c_int), ("length", c.c_int), ("mask", c.POINTER(c.c_ubyte))]


class TouchEvents:
    """Observe raw XI2 touch and input-device changes on a separate connection."""
    def __init__(self, root, on_devices_changed=None):
        self.x = c.CDLL("libX11.so.6")
        xi = c.CDLL("libXi.so.6")
        self.x.XOpenDisplay.argtypes = [c.c_char_p]
        self.x.XOpenDisplay.restype = c.c_void_p
        self.display = c.c_void_p(self.x.XOpenDisplay(root.winfo_screen().rsplit(".", 1)[0].encode()))
        if not self.display:
            raise OSError("X display unavailable")
        self.x.XDefaultRootWindow.restype = c.c_ulong
        self.contacts = {}
        self.taps = deque(maxlen=32)
        self.blocked = set()
        self.on_devices_changed = on_devices_changed
        try:
            opcode, first, error = c.c_int(), c.c_int(), c.c_int()
            if not self.x.XQueryExtension(self.display, b"XInputExtension", c.byref(opcode), c.byref(first), c.byref(error)):
                raise OSError("XI2 touch unavailable")
            self.opcode = opcode.value
            major, minor = c.c_int(2), c.c_int(2)
            if xi.XIQueryVersion(self.display, c.byref(major), c.byref(minor)) or (major.value,minor.value)<(2,2):
                raise OSError("XI2 touch unavailable")
            bits = (c.c_ubyte * 4)(0, 0, 64, 1)  # XI_RawTouchBegin=22, XI_RawTouchEnd=24
            masks = [Mask(1, 4, bits)]  # XIAllMasterDevices
            if on_devices_changed is not None:
                hierarchy = (c.c_ubyte * 2)(0, 8)  # XI_HierarchyChanged=11
                masks.append(Mask(0, 2, hierarchy))  # XIAllDevices
            selected = (Mask * len(masks))(*masks)
            if xi.XISelectEvents(self.display, c.c_ulong(self.x.XDefaultRootWindow(self.display)), selected, len(masks)):
                raise OSError("Could not subscribe to XI2 events")
            self.x.XFlush(self.display)
            fd = self.x.XConnectionNumber(self.display)
            root.tk.createfilehandler(fd, tk.READABLE, self.read)
        except Exception:
            self.x.XCloseDisplay(self.display)
            raise

        def close(event):
            if event.widget is root:
                root.tk.deletefilehandler(fd)
                self.x.XCloseDisplay(self.display)
        root.bind("<Destroy>", close, add="+")

    def read(self, *_):
        buf = (c.c_long * 24)()  # XEvent's public ABI
        while self.x.XPending(self.display):
            self.x.XNextEvent(self.display, c.byref(buf))
            cookie = Cookie.from_buffer(buf)
            if cookie.type != 35 or cookie.extension != self.opcode:
                continue
            if not self.x.XGetEventData(self.display, c.byref(cookie)):
                continue
            try:
                if cookie.kind == 11:
                    if self.on_devices_changed is not None:
                        self.on_devices_changed()
                    continue
                raw = Raw.from_address(cookie.data)
                key = raw.source, raw.contact
                if cookie.kind == 22:
                    if self.contacts:
                        self.blocked.update(self.contacts)
                        self.blocked.add(key)
                    self.contacts[key] = raw.time
                elif cookie.kind == 24:
                    start = self.contacts.pop(key, None)
                    if start is not None and key not in self.blocked:
                        self.taps.append((start, raw.time))
                    self.blocked.discard(key)
            finally:
                self.x.XFreeEventData(self.display, c.byref(cookie))

    def matched(self, start, end):
        self.x.XSync(self.display, 0)
        self.read()
        return (start, end) in self.taps


def install(root, source=None, *, on_devices_changed=None):
    """Only widgets with a secondary-button binding participate."""
    if getattr(root, "_ace_touch_context", False):
        return
    if source is None:
        if root.tk.call("tk", "windowingsystem") != "x11":
            return
        try:
            source = TouchEvents(root, on_devices_changed)
        except (OSError, AttributeError, tk.TclError):
            return
    root._ace_touch_context = source
    tag = "AceTouchContext"
    pending = None

    def attach(event):
        w = event.widget
        if isinstance(w, tk.Misc) and tag not in w.bindtags() and (w.bind("<Button-3>") or w.bind("<ButtonRelease-3>")):
            w.bindtags((tag, *w.bindtags()))

    def press(event):
        nonlocal pending
        pending = event.widget, event.time, event.x_root, event.y_root

    def motion(event):
        nonlocal pending
        if pending and (abs(event.x_root-pending[2]) > 10 or abs(event.y_root-pending[3]) > 10):
            pending = None

    def popup(w, x, y):
        pattern = "<Button-3>" if w.bind("<Button-3>") else "<ButtonRelease-3>"
        w.event_generate(pattern, x=x, y=y, rootx=w.winfo_rootx()+x, rooty=w.winfo_rooty()+y)
        return "break"

    def keyboard(event):
        w = event.widget
        x, y = w.winfo_width() // 2, w.winfo_height() // 2
        if w.winfo_class() == "Treeview" and w.focus():
            bounds = w.bbox(w.focus())
            if bounds:
                x, y = bounds[0]+8, bounds[1]+bounds[3]//2
        return popup(w, x, y)

    def release(event):
        nonlocal pending
        motion(event)
        gesture, pending = pending, None
        if not gesture or gesture[0] != event.widget:
            return
        start = gesture[1]
        if (event.time-start) % (1 << 32) < 650 or not source.matched(start, event.time):
            return
        w = event.widget
        if isinstance(w, tk.Button):
            # Complete the normal Tk press as if the pointer left the button.
            w.tk.call("tk::ButtonLeave", w)
            w.tk.call("tk::ButtonUp", w)
            w.tk.call("tk::ButtonEnter", w)
        return popup(w, event.x, event.y)

    def cancel(_):
        nonlocal pending
        pending = None

    root.bind_all("<Map>", attach, add="+")
    root.bind_class(tag, "<ButtonPress-1>", press)
    root.bind_class(tag, "<B1-Motion>", motion)
    root.bind_class(tag, "<ButtonRelease-1>", release)
    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_class(tag, sequence, cancel)
    for sequence in ("<Menu>", "<Shift-F10>"):
        root.bind_class(tag, sequence, keyboard)
