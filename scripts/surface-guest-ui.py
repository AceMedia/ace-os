"""Exercise the installed desktop apps on the disposable guest's X session."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen
from unittest.mock import patch

sys.path.insert(0, "/opt/ace-os")
from desktop import accounts, appearance, capabilities, desktop_widgets, feedback, files, monitor, settings, store, theme

root = tk.Tk()
if sys.argv[1:] == ["accounts"]:
    theme.apply(root, "dark")
    root.title("Ace QA Accounts session")
    page = tk.Frame(root)
    page.pack(fill="both", expand=True)
    accounts.controls(root, page)
    root.mainloop()
    sys.exit(0)
root.withdraw()
root.ace_appearance = appearance.Appearance()
root.ace_widgets = desktop_widgets.DesktopWidgets(tk.Frame(root), root.ace_appearance)
window = None
screens = [(mode, app) for mode in ("dark", "light") for app in ("Files", "Settings", "Capabilities", "Monitor", "Store")]
samples = tempfile.TemporaryDirectory()
folder = Path(samples.name)
(folder / "Documents").mkdir()
(folder / "Sample.txt").write_text("Ace Files preview\n")
(folder / "Notes.txt").write_text("Ace Files filter\n")


def controls(parent, kind):
    for child in parent.winfo_children():
        if isinstance(child, kind):
            yield child
        yield from controls(child, kind)


def store_lifecycle(window, search):
    def wait_for(check, description, seconds=25):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            root.update()
            result = check()
            if result:
                return result
            time.sleep(.1)
        raise RuntimeError(f"{description}: " + " ".join(
            label["text"] for label in controls(window, tk.Label) if label.winfo_ismapped()))

    def button(parent, text):
        return next((widget for widget in controls(parent, ttk.Button)
                     if widget["text"].casefold() == text and widget.winfo_ismapped()
                     and not widget.instate(["disabled"])), None)

    def accept_when_visible(title, action):
        for modal in controls(window, tk.Toplevel):
            if modal.title() == title and modal.winfo_viewable():
                confirmation = button(modal, action)
                if confirmation:
                    confirmation.invoke()
                    return
        window.after(100, accept_when_visible, title, action)

    def mousepad_window():
        result = subprocess.run(["xdotool", "search", "--onlyvisible", "--class", "^Mousepad$"],
                                capture_output=True, text=True, check=False, timeout=5)
        return next(iter(result.stdout.split()), None)

    def package_status():
        result = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status}", "mousepad"],
                                capture_output=True, text=True, check=False)
        return result.stdout.strip()

    search.delete(0, "end")
    search.insert(0, "mousepad")
    wait_for(lambda: button(window, "preview"), "Mousepad not ready for preview").invoke()
    accept_when_visible("Install Mousepad?", "install")
    wait_for(lambda: button(window, "open"), "Mousepad installation did not finish", 240).invoke()
    assert package_status() == "installed"
    app_window = wait_for(mousepad_window, "Mousepad did not open")
    # Ask the window manager to close the identified window without moving focus.
    subprocess.run(["wmctrl", "-ic", hex(int(app_window))], check=True, timeout=5)
    wait_for(lambda: not mousepad_window(), "Mousepad did not close")
    window.after(100, accept_when_visible, "Remove app", "remove")
    wait_for(lambda: button(window, "remove"), "Mousepad could not be removed").invoke()
    wait_for(lambda: button(window, "preview"), "Mousepad removal did not finish", 120)
    assert package_status() != "installed"

    def mousepad_source():
        for label in controls(window, tk.Label):
            if label["text"] == "Mousepad" and label.winfo_ismapped():
                for detail in controls(label.master.master, tk.Label):
                    text = detail["text"]
                    if "deb.debian.org" in text and "KiB package" in text and "Not installed" in text:
                        return text
        return None

    wait_for(mousepad_source, "Mousepad lost its source or download size after removal")
    print("Ace Store QA: Mousepad installed, opened and removed with catalogue details intact", flush=True)



def check_feedback():
    home = folder / "feedback-fixture"
    home.mkdir()
    (home / "steam-1361510.log").write_text("token=fixture-secret\nDXVK: Device lost\n")
    with (patch.dict(os.environ, {"HOME": str(home)}),
          patch.object(feedback.effects, "screenshot", return_value=None),
          patch.object(feedback.steam_setup, "client_root", return_value=home / "Steam")):
        feedback.open_feedback(root, root.ace_appearance)
        report = root.ace_feedback
        try:
            def action(parent, text):
                return next(control for control in controls(parent, ttk.Button)
                            if control["text"].casefold() == text)

            next(controls(report, tk.Entry)).insert(0, "Steam feedback VM fixture")
            attempt, _, actual = controls(report, tk.Text)
            attempt.insert("1.0", "Launch Shredder’s Revenge")
            actual.insert("1.0", "Game window closed")
            action(report, "find steam logs").invoke()
            log_editor = next(controls(report, tk.Toplevel))
            assert "DXVK: Device lost" in next(controls(log_editor, tk.Text)).get("1.0", "end")
            action(log_editor, "use this excerpt").invoke()
            action(report, "review report").invoke()
            review = next(controls(report, tk.Toplevel))
            expected = next(controls(review, tk.Text)).get("1.0", "end-1c")
            assert "DXVK: Device lost" in expected and "fixture-secret" not in expected
            assert "Ace session diagnostics" not in expected
            review.destroy()
            with (patch.object(feedback.shutil, "which", return_value="/usr/bin/xdg-open"),
                  patch.object(feedback.subprocess, "Popen") as opener):
                action(report, "open github draft").invoke()
                argv = opener.call_args.args[0]
            url = urlsplit(argv[1])
            assert url.scheme == "https" and url.netloc == "github.com"
            assert url.path == "/AceMedia/ace-os/issues/new"
            assert parse_qs(url.query) == {"title": ["Steam feedback VM fixture"], "body": [expected]}
            assert root.clipboard_get() == f"Steam feedback VM fixture\n\n{expected}"
            print("Ace Feedback QA: redacted Steam report, GitHub draft and clipboard verified", flush=True)
        finally:
            report.destroy()
    window.lift()
    window.focus_force()


def advance(_=None):
    global window
    if window:
        window.destroy()
    if not screens:
        root.destroy()
        return
    mode, app = screens.pop(0)
    theme.apply(root, mode)
    if app == "Files":
        files.open_files(root, folder)
        window = next(controls(root, tk.Toplevel))
        listing = next(controls(window, ttk.Treeview))
        field = list(controls(window, ttk.Entry))[-1]
        assert len(listing.get_children()) == 3
        field.insert(0, "sample")
        assert [listing.item(row, "text") for row in listing.get_children()] == ["Sample.txt"]
        field.delete(0, "end")
        assert len(listing.get_children()) == 3
    elif app == "Store":
        store.open_store(root)
        window = root._ace_store
        search = next(controls(window, ttk.Entry))
        search.insert(0, "blender")
        deadline = time.monotonic() + 12
        labels = set()
        while time.monotonic() < deadline:
            root.update()
            labels = {widget["text"] for widget in controls(window, tk.Label) if widget.winfo_ismapped()}
            if not any("Searching the APT catalogue" in text or "Checking installed apps" in text
                       for text in labels):
                break
            time.sleep(.05)
        else:
            raise RuntimeError(f"Ace Store did not finish its catalogue search: {labels}")
        assert "Could not read the local APT catalogue." not in labels, labels
        assert {"BUILT FOR ACE", "Blender"} <= labels and "VLC" not in labels, labels
        category = next(controls(window, ttk.Combobox))
        assert {"All apps", "Installed apps", "Games"} <= set(category["values"])
    elif app == "Monitor":
        window = theme.app_window(root)
        monitor.open_monitor(window)
        table = next(controls(window, ttk.Treeview))
        style = ttk.Style(table)
        assert style.lookup(table["style"], "fieldbackground") == theme.BG
        assert style.lookup(table["style"] + ".Heading", "foreground") == theme.INK
        assert next(controls(window, ttk.Checkbutton))["text"] == "Pause"
    else:
        if app == "Settings":
            settings.open_settings(root, True, "Display")
        else:
            capabilities.open_status(root)
        window = next(controls(root, tk.Toplevel))
        tabs = next(controls(window, ttk.Notebook))
        tabs.select(1 if app == "Capabilities" else 0)
        tabs.select(2 if app == "Capabilities" else 1)
        if app == "Capabilities":
            assert tabs.tab(tabs.select(), "text") == "SOFTWARE"
            tabs.select(1)
        else:
            assert tabs.tab(tabs.select(), "text") == "DISPLAY"
            assert next(controls(window.nametowidget(tabs.select()), ttk.Combobox)).get()
    window.geometry("880x510+140+90")
    window.bind("<F8>", advance)
    window.update_idletasks()
    window.lift()
    window.focus_force()
    root.update()
    assert window.winfo_viewable()
    if (app, mode) == ("Store", "light") and sys.argv[1:] == ["store-lifecycle"]:
        store_lifecycle(window, search)
    if (app, mode) == ("Store", "light"):
        check_feedback()
    if app == "Monitor":
        graph = next(controls(window, tk.Canvas))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            root.update()
            if table.get_children() and graph.find_withtag("cpu"):
                break
            time.sleep(0.05)
        assert table.get_children(), "System Monitor did not show any processes"
        assert graph.find_withtag("cpu"), "System Monitor did not draw a CPU sample"
    if app == "Capabilities":
        graphics = window.nametowidget(tabs.select())
        pending = "Checking the OpenGL renderer…"
        heading = next(widget for widget in controls(graphics, tk.Label)
                       if str(widget["text"]).casefold() == "x11 opengl")
        report, = heading.master.grid_slaves(row=heading.grid_info()["row"], column=1)
        deadline = time.monotonic() + 8
        while report["text"] == pending and time.monotonic() < deadline:
            root.update()
            time.sleep(.05)
        assert report["text"] != pending and "Install mesa-utils" not in report["text"], report["text"]
        print(f"Installed guest OpenGL ({mode}): {report['text']}", flush=True)
    if (app, mode) == ("Capabilities", "dark"):
        button = next(widget for widget in controls(window, ttk.Button)
                      if widget["text"] == "TEST VULKAN PRESENTATION")
        button.invoke()
        deadline = time.monotonic() + 20
        while button.instate(["disabled"]) and time.monotonic() < deadline:
            root.update()
            time.sleep(0.05)
        reports = [widget["text"] for widget in controls(window, tk.Label)]
        result = next((report for report in reports if report.startswith("Cube exited successfully")), "")
        assert "Software (CPU)" in result and "llvmpipe" in result.lower(), reports
        root.update()

    with urlopen(f"http://10.0.2.2:8088/ui-ready/{app.lower()}-{mode}", timeout=8):
        pass


advance()
root.mainloop()
