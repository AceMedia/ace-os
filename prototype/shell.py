"""Ace desktop surface and lightweight application session."""
import os
import sys
import shutil
import subprocess
import tkinter as tk
from pathlib import Path

from desktop import appearance, capabilities, desktop_widgets, diagnostics, files, launcher, monitor, panel, settings, store, theme as t, updates, wallpaper, window_snap

installed = Path("/etc/ace-os/installed-vm").is_file()
installed_board = Path("/etc/ace-os/installed-board").is_file()
persistent = installed or installed_board or ("persistence-label=ACE_DESKTOP_RW" in Path("/proc/cmdline").read_text().split()
              and shutil.disk_usage("/").total > 8 * 1024**3)
restored_resolution = persistent and settings.restore_resolution()
layout = Path.home() / ".config/ace-os/layout"
light = layout.is_file() and layout.read_text().strip() in {"Compact", "Lightweight"}
from desktop import touch_context, input_settings
import threading

root = tk.Tk(className="AceLauncher" if light else "AceDesktop")
preferences = None if light else appearance.Appearance()
input_restore = None


def schedule_pointer_restore():
    global input_restore
    if input_restore is not None:
        root.after_cancel(input_restore)
    input_restore = root.after(400, restore_connected_pointers)


def restore_connected_pointers():
    global input_restore
    input_restore = None
    threading.Thread(target=input_settings.restore, kwargs={"keyboard": False}, daemon=True).start()


touch_context.install(root, on_devices_changed=schedule_pointer_restore)
threading.Thread(target=input_settings.restore, daemon=True).start()
t.apply(root, preferences.values["theme"] if preferences else "dark")
if float(root.tk.call("tk", "scaling")) < 1.1:
    root.tk.call("tk", "scaling", 1.1)
root.title("Ace AIO OS Launcher" if light else "Ace AIO OS Desktop")
root.configure(bg=t.BG)
if light:
    root.attributes("-zoomed", True)
else:
    root.attributes("-type", "desktop")
    root.protocol("WM_DELETE_WINDOW", lambda: None)
    root.geometry(f"{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0")
    root.lower()

session_label = ("Installed VM test" if installed else "Installed Ace OS" if installed_board
                 else "Persistent live session" if persistent
                 else "Live session · changes are temporary")
status = tk.StringVar(value=session_label)
popup = None
workspace = None
panel_window = root if light else panel.dock(root)
root.ace_panel_window = panel_window
root.ace_appearance = preferences
root.ace_persistent = persistent
root.ace_status = status
try:
    window_snap.install()
except (OSError, ValueError, subprocess.SubprocessError) as error:
    print(f"Ace window shortcuts: {error}", flush=True)
if preferences:
    try:
        preferences.chrome.apply(preferences.values["window_style"], preferences.values["theme"])
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Ace window appearance: {error}", flush=True)


def show_apps(event=None):
    global popup
    if light:
        apps.entry.focus_set()
        return
    if popup is not None and popup.winfo_exists():
        popup.destroy()
        return
    popup = tk.Toplevel(root, bg=t.BG, highlightbackground=t.ORANGE, highlightthickness=1)
    popup.overrideredirect(True)
    popup.attributes("-topmost", True)
    screen_width, screen_height = t.screen_size(root)
    width = min(680, screen_width)
    height = min(510, screen_height)
    x, y = panel.popup_position(panel_window, preferences.values["taskbar_edge"], width, height)
    popup.geometry(f"{width}x{height}+{x}+{y}")
    shortcuts = (
        ("Files", "Browse folders, drives and documents", lambda: files.open_files(root)),
        ("Task Manager", "Processes and system resources", open_task_manager),
        ("Settings", "Desktop appearance and system preferences", lambda: settings.open_settings(root, persistent)),
        ("App Store", "Browse and install applications", lambda: store.open_store(root)),
        ("Updates", "Check Debian packages and Ace development activity", root.ace_open_updates),
    )
    if Path("/run/live/medium/live/filesystem.squashfs").is_file():
        shortcuts += (("Install Ace OS", "Choose a drive, applications and accounts",
                       ("/usr/bin/python3", "/opt/ace-os/installer.py")),)
    if Path("/usr/share/applications/ninja.acemedia.iga.desktop").is_file():
        shortcuts += (("IGA", "Browse the web",
                       ("gio", "launch", "/usr/share/applications/ninja.acemedia.iga.desktop")),)
    if shutil.which("steam"):
        shortcuts += (("Steam Menu Recovery", "Restart Steam with software rendering for its menus",
                       ("/usr/bin/python3", "/opt/ace-os/ace-gaming.py", "steam-repair")),)
    if launcher.gaming_session_available():
        shortcuts += (("Gaming Mode", "Open Steam Big Picture fullscreen",
                       lambda: launcher.start_gaming_session(root, status)),)
    home = Path.home()
    folders = [(name, "Open folder", lambda path=path: files.open_files(root, path))
               for name, path in (("Home", home), ("Desktop", home / "Desktop"),
                                  ("Documents", home / "Documents"), ("Downloads", home / "Downloads"))
               if path.is_dir()]
    menu = launcher.TileLauncher(popup, status, on_launch=popup.destroy, shortcuts=shortcuts, folders=folders,
                                 preferences=preferences)
    menu.pack(fill="both", expand=True)
    popup.bind("<Escape>", lambda _: popup.destroy())

    current = popup

    def dismiss_if_unfocused():
        if current.winfo_exists():
            context = getattr(current, "ace_context", None)
            if context is not None and context.winfo_ismapped():
                return
            focused = current.focus_displayof()
            if focused is None or focused.winfo_toplevel() is not current:
                current.destroy()

    current.bind("<FocusOut>", lambda _: current.after_idle(dismiss_if_unfocused))
    popup.after(90, menu.entry.focus_force)


def show_desktop():
    if not shutil.which("wmctrl") or not shutil.which("xprop"):
        return
    try:
        state = subprocess.check_output(["xprop", "-root", "_NET_SHOWING_DESKTOP"], text=True, timeout=2)
        subprocess.Popen(["wmctrl", "-k", "off" if state.strip().endswith("= 1") else "on"])
    except (OSError, subprocess.SubprocessError):
        pass


def open_task_manager():
    global workspace
    if workspace is not None and workspace.winfo_exists():
        workspace.deiconify()
        workspace.lift()
        workspace.focus_force()
        return
    workspace = t.app_window(root)
    workspace.title("Ace Task Manager")
    workspace.geometry(f"{min(800, root.winfo_screenwidth() - 20)}x{min(680, root.winfo_screenheight() - 65)}")
    section = tk.Frame(workspace, bg=t.BG)
    section.pack(fill="both", expand=True)
    stripe = tk.Frame(section, bg=t.BG)
    stripe.pack(fill="x", pady=(0, 8))
    for colour in (t.ORANGE, t.LIME, t.CYAN, t.VIOLET):
        tk.Frame(stripe, bg=colour, height=3).pack(side="left", fill="x", expand=True)
    tools = (("Files", lambda: files.open_files(root)),
             ("Settings", lambda: settings.open_settings(root, persistent)),
             ("Diagnostics", lambda: diagnostics.open_diagnostics(root)),
             ("Capabilities", lambda: capabilities.open_status(root)),
             ("App Store", lambda: store.open_store(root)),
             ("Terminal", lambda: subprocess.Popen(["ace-terminal"])))
    controls = tk.Frame(section, bg=t.BG)
    controls.pack(fill="x")
    for column in range(2):
        controls.columnconfigure(column, weight=1)
    for index, (label, action) in enumerate(tools):
        control = t.secondary_button(controls, text=label, command=action)
        control.grid(row=index // 2, column=index % 2, sticky="ew", padx=4, pady=4)
    tk.Label(section, textvariable=status, bg=t.BG, fg=t.MUTED).pack(side="bottom", anchor="w")
    monitor.open_monitor(workspace, parent=section)


if light:
    panel.build(panel_window, show_apps, None, root)
    body = tk.Frame(root, bg=t.BG, padx=24, pady=18)
    body.pack(fill="both", expand=True)
    tk.Label(body, text="LIGHTWEIGHT SESSION", fg=t.MUTED, font=(t.PIXEL, 10)).pack(anchor="w")
    tk.Label(body, text="Open an app", font=(t.BODY, 34)).pack(anchor="w", pady=(8, 14))
    apps = launcher.Launcher(body, status)
    apps.pack(fill="x")
    apps.entry.focus_set()
    backdrop, _ = wallpaper.build(body, appearance.Appearance(), allow_animation=False)
    backdrop.pack(fill="both", expand=True, pady=(12, 0))
    tk.Label(root, textvariable=status, bg=t.PANEL, fg=t.MUTED, padx=22, pady=6,
             anchor="w").pack(side="bottom", fill="x")
else:
    root.ace_open_updates = updates.Updates(root, preferences).open
    preferences.keep_taskbar_open = lambda: popup is not None and popup.winfo_exists()
    backdrop, redraw_wallpaper = wallpaper.build(root, preferences)
    backdrop.pack(fill="both", expand=True)
    root.ace_widgets = desktop_widgets.DesktopWidgets(backdrop, preferences)

    def refresh():
        root.ace_widgets.update()
        redraw_wallpaper()

    desktop_menu = tk.Menu(root, tearoff=False)

    def edit_desktop(event):
        desktop_menu.delete(0, "end")
        desktop_menu.configure(bg=t.PANEL, fg=t.INK, activebackground=t.ORANGE,
                               activeforeground=t.BG, font=(t.BODY, 13))
        desktop_menu.add_command(label="Edit desktop…", command=lambda: settings.open_settings(root, persistent, "Desktop"))
        desktop_menu.add_command(label="Window appearance…", command=lambda: settings.open_settings(root, persistent, "Windows"))
        desktop_menu.add_separator()
        desktop_menu.add_command(label="Edit widgets…",
                                 command=lambda: settings.open_settings(root, persistent, "Widgets"))
        desktop_menu.add_separator()
        desktop_menu.add_command(label="Display settings…", command=lambda: settings.open_settings(root, persistent, "Display"))
        desktop_menu.tk_popup(event.x_root, event.y_root)

    backdrop.bind("<Button-3>", edit_desktop)
    preferences.refresh = refresh
    refresh()
    top_panel = panel.build(panel_window, show_apps, show_desktop, root, open_task_manager)
    if panel_window is not root:
        panel.reserve(panel_window, top_panel, preferences, root)
    root.bind("<Control-e>", lambda _: files.open_files(root))

root.bind("<Control-space>", show_apps)
root.bind("<Control-comma>", lambda _: settings.open_settings(root, persistent))
root.bind("<Control-period>", lambda _: store.open_store(root))
if restored_resolution and shutil.which("xrefresh"):
    root.after(800, lambda: subprocess.Popen(["xrefresh"]))
super_key = None
try:
    window_snap.listen_shortcuts(root, {b"start": show_apps, b"files": lambda: files.open_files(root)})
except OSError as error:
    print(f"Ace desktop shortcuts: {error}", flush=True)
else:
    if shutil.which("xcape"):
        try:
            super_key = subprocess.Popen(["xcape", "-d", "-t", "500", "-e", "Super_L=Control_L|Shift_L|XF86LaunchA"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as error:
            print(f"Ace Start key: {error}", flush=True)
try:
    root.mainloop()
finally:
    if super_key is not None and super_key.poll() is None:
        super_key.terminate()
        super_key.wait()
if getattr(root, "ace_apply_update", False):
    # exec keeps the session supervisor and independent applications in place.
    capture = getattr(panel_window, "ace_capture", None)
    if capture is not None:
        capture.stop_on_exit()
    if preferences:
        preferences.chrome.stop()
    os.execv(sys.executable, [sys.executable, *sys.argv])
