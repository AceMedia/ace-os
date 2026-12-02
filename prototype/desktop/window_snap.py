"""Openbox side-by-side windows using native key actions and a titlebar drop handler."""
import ctypes as C
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
from xml.parsers import expat
from xml.sax.saxutils import escape


def bindings(source):
    """Insert into the original XML bytes and leave personalised actions intact."""
    command = shlex.quote(str(Path(__file__).resolve()))
    parser = expat.ParserCreate()
    stack = []
    keys = set()
    edits = []
    keyboard_end = None

    def start(name, attrs):
        if name == "keybind" and stack and stack[-1][0] == "keyboard":
            keys.update(attrs.get("key", "").lower().split())
        stack.append((name, attrs, parser.CurrentByteIndex))

    def end(name):
        nonlocal keyboard_end
        _, attrs, start_at = stack.pop()
        offset = parser.CurrentByteIndex
        if name == "keyboard" and source[offset:].startswith(b"</keyboard>"):
            keyboard_end = offset
        if name != "mousebind" or not stack or stack[-1][0] != "context":
            return
        if (stack[-1][1].get("name", "").lower() != "titlebar"
                or attrs.get("action", "").lower() != "drag" or attrs.get("button", "").lower() != "left"):
            return
        content_start = source.index(b">", start_at) + 1
        inner = source[content_start:offset]
        if re.fullmatch(rb"""\s*<action\s+name=(["'])Move\1\s*/>\s*""", inner, re.I):
            # Execute before Move: Openbox cancels an existing move grab before launching a process.
            action = f'<action name="Execute"><command>python3 {escape(command)} drop $wid</command></action>'
            edits.append((content_start, action.encode()))

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(source, True)
    if keyboard_end is not None:
        for side in ("Left", "Right"):
            if keys.intersection(f"{modifier}-{side.lower()}" for modifier in ("w", "super", "mod4")):
                continue
            x = "0" if side == "Left" else "-0"
            binding = (f'<keybind key="W-{side}"><action name="Unmaximize"/>'
                       f'<action name="MoveResizeTo"><x>{x}</x><y>0</y><width>1/2</width>'
                       '<height>100%</height></action></keybind>\n  ')
            edits.append((keyboard_end, binding.encode()))
    for offset, fragment in sorted(edits, reverse=True):
        source = source[:offset] + fragment + source[offset:]
    return source


def install():
    # Earlier installed desktops launched shell.py directly without the chrome flag.
    manager = subprocess.run(["wmctrl", "-m"], capture_output=True, text=True, timeout=3)
    if "Name: Openbox" not in manager.stdout.splitlines():
        return
    folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    config = (folder / "openbox/rc.xml").resolve()
    search = [Path(path) / "openbox/rc.xml" for path in os.environ.get("XDG_CONFIG_DIRS", "/etc/xdg").split(":")]
    source = next((p for p in (config, *search) if p.is_file()), None)
    if source is None:
        return
    original = source.read_bytes()
    try:
        changed = bindings(original)
    except expat.ExpatError as error:
        raise ValueError(f"Invalid Openbox configuration: {error}") from error
    if changed == original:
        return
    config.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=config.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(changed)
            handle.flush()
            os.fchmod(handle.fileno(), source.stat().st_mode & 0o777)
            if source.read_bytes() != original or (source != config and config.exists()):
                return
            temporary.replace(config)
        finally:
            temporary.unlink(missing_ok=True)
    subprocess.run(["openbox", "--reconfigure"], check=True, timeout=3)


def release_position():
    # Only sample the pointer while Openbox is handling this particular titlebar drag.
    x11 = C.CDLL("libX11.so.6")
    x11.XOpenDisplay.argtypes = [C.c_char_p]
    x11.XOpenDisplay.restype = C.c_void_p
    x11.XDefaultRootWindow.argtypes = [C.c_void_p]
    x11.XDefaultRootWindow.restype = C.c_ulong
    x11.XCloseDisplay.argtypes = [C.c_void_p]
    x11.XQueryPointer.argtypes = [C.c_void_p, C.c_ulong, *([C.POINTER(C.c_ulong)] * 2),
                                  *([C.POINTER(C.c_int)] * 4), C.POINTER(C.c_uint)]
    display = x11.XOpenDisplay(None)
    if not display:
        return None
    try:
        root = x11.XDefaultRootWindow(display)
        values = [C.c_ulong(), C.c_ulong(), C.c_int(), C.c_int(), C.c_int(), C.c_int(), C.c_uint()]
        args = [C.byref(value) for value in values]
        while x11.XQueryPointer(display, root, *args):
            if not values[-1].value & 256:  # Button1Mask
                return values[2].value, values[3].value
            time.sleep(0.025)
    finally:
        x11.XCloseDisplay(display)


def output(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=3)


def numbers(line):
    value = re.split(r"=|# ", line, maxsplit=1)
    return [int(token, 0) for token in re.findall(r"0x[0-9a-fA-F]+|\d+", value[1])] if len(value) == 2 else []


def work_area(monitor, screen, struts):
    x, y, width, height = monitor
    left, top, right, bottom = x, y, x + width, y + height
    for values in struts:
        if len(values) == 4:
            values = [*values, 0, screen[1]-1, 0, screen[1]-1, 0, screen[0]-1, 0, screen[0]-1]
        if len(values) != 12:
            continue
        l, r, t, b, ly1, ly2, ry1, ry2, tx1, tx2, bx1, bx2 = values
        if l and ly1 < y + height and ly2 >= y and x <= l < x + width:
            left = max(left, l)
        if r and ry1 < y + height and ry2 >= y and x < screen[0] - r <= x + width:
            right = min(right, screen[0] - r)
        if t and tx1 < x + width and tx2 >= x and y <= t < y + height:
            top = max(top, t)
        if b and bx1 < x + width and bx2 >= x and y < screen[1] - b <= y + height:
            bottom = min(bottom, screen[1] - b)
    return left, top, right - left, bottom - top


def drop(window_id):
    position = release_position()
    if position is None:
        return
    px, py = position
    monitors = [(int(x), int(y), int(w), int(h)) for w, h, x, y in re.findall(
        r"(\d+)/\d+x(\d+)/\d+([+-]\d+)([+-]\d+)", output("xrandr", "--listactivemonitors"))]
    monitor = next((m for m in monitors if m[0] <= px < m[0]+m[2] and m[1] <= py < m[1]+m[3]), None)
    if monitor is None:
        return
    right = px >= monitor[0] + monitor[2] - 6
    if not right and px >= monitor[0] + 6:
        return
    properties = output("xprop", "-root", "_NET_CURRENT_DESKTOP", "_NET_WORKAREA",
                        "_NET_CLIENT_LIST", "_NET_DESKTOP_GEOMETRY").splitlines()
    desktop, areas, clients, screen = map(numbers, properties)
    if window_id not in clients or not desktop:
        return
    wid = hex(window_id)
    extents = numbers(output("xprop", "-id", wid, "_NET_FRAME_EXTENTS"))
    if len(extents) != 4:
        return
    # Escape cancels an Openbox move before the mouse is released. A cursor
    # away from the final titlebar must not tile that restored window.
    info = output("xwininfo", "-id", wid)
    frame_x = int(re.search(r"Absolute upper-left X:\s*(-?\d+)", info)[1]) - extents[0]
    client_y = int(re.search(r"Absolute upper-left Y:\s*(-?\d+)", info)[1])
    frame_width = int(re.search(r"Width:\s*(\d+)", info)[1]) + sum(extents[:2])
    if not (frame_x - 12 <= px < frame_x + frame_width + 12 and client_y - extents[2] - 12 <= py <= client_y + 12):
        return
    if len(monitors) == 1:
        offset = desktop[0] * 4
        area = areas[offset:offset + 4]
    else:
        struts = []
        for client in clients:
            try:
                props = output("xprop", "-id", hex(client), "_NET_WM_STRUT_PARTIAL", "_NET_WM_STRUT",
                               "_NET_WM_DESKTOP")
            except subprocess.CalledProcessError:
                continue  # The client closed between the two EWMH queries.
            partial, legacy, workspace = map(numbers, props.splitlines())
            if not workspace or workspace[0] in (desktop[0], 0xffffffff):
                struts.append(partial or legacy)
        area = work_area(monitor, screen, struts)
    if len(area) != 4:
        return
    x, y, width, height = area
    half = width // 2
    if right:
        x += width - half
    width, height = half - sum(extents[:2]), height - sum(extents[2:])
    if min(width, height) <= 0:
        return
    output("wmctrl", "-ir", wid, "-b", "remove,maximized_horz,maximized_vert")
    output("wmctrl", "-ir", wid, "-e", f"1,{x},{y},{width},{height}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "drop":
        try:
            drop(int(sys.argv[2]))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
