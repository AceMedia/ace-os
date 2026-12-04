"""Package updates and GitHub development notices for the full desktop."""
from datetime import date
from pathlib import Path
import queue
import re
import subprocess
import threading
import tkinter as tk
from tkinter import ttk
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from . import dialog, feedback, release_channel, store, theme as t, update_activation
from .catalogue import MODULES

BUILD_REVISION = Path("/etc/ace-os/build-revision")
SHA = re.compile(r"[0-9a-f]{40}")


def iga_release_label(version):
    match = re.fullmatch(r"0\.4\+iga(\d+\.\d+\.\d+)(?:~preview\.(\d+))?", version)
    if not match:
        return f"IGA package {version}"
    label = f"IGA {match[1]}"
    if match[2]:
        label += f" Preview {match[2]}"
    return label


def revision():
    try:
        value = BUILD_REVISION.read_text().strip()
    except OSError:
        return ""
    return value if SHA.fullmatch(value) else ""


def repository_head():
    request = Request(f"https://api.github.com/repos/{feedback.REPOSITORY}/commits/main",
                      headers={"Accept": "application/vnd.github.sha", "User-Agent": "Ace-Updates"})
    try:
        with urlopen(request, timeout=12) as response:
            head = response.read(96).decode("ascii", errors="replace").strip()
    except HTTPError as error:
        if error.code == 429 or error.headers.get("X-RateLimit-Remaining") == "0":
            return "", "GitHub has temporarily limited development checks. Try again later."
        return "", f"GitHub development check failed (HTTP {error.code})."
    except OSError:
        return "", "GitHub is unavailable."
    if not SHA.fullmatch(head):
        return "", "GitHub returned an invalid development revision."
    return head, ""

def installed_modules():
    try:
        query = subprocess.run(["dpkg-query", "-W", "-f=${Package} ${db:Status-Status}\n", *MODULES],
                               capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    installed = {line.split()[0] for line in query.stdout.splitlines() if line.endswith(" installed")}
    return {label: package for package, label in MODULES.items() if package in installed}


class Updates:
    def __init__(self, root, preferences):
        self.root = root
        self.preferences = preferences
        self.window = None
        self.active = False
        self.responses = queue.SimpleQueue()
        self.package_text = tk.StringVar(master=root, value="No package check has run.")
        self.source_text = tk.StringVar(master=root, value="No GitHub check has run.")
        self.release_text = tk.StringVar(master=root, value="No Ace release check has run.")
        self.release_available = tk.StringVar(master=root)
        self.announced_release = ""
        self.iga_text = tk.StringVar(master=root)
        self.iga_available = ""
        self.iga_button = None
        self.announced_iga = ""
        self.running_version = update_activation.desktop_version()
        self.action_row = None
        self.release_buttons = ()
        self.reconnect_check = None
        self.root.bind("<<AceNetworkReconnected>>", self.on_reconnect, add="+")
        self.root.after(6_000, self.schedule_release)
        self.root.after(60_000, self.schedule)

    @property
    def package_service(self):
        return Path("/run/ace-store.sock").is_socket()

    def check_release(self):
        if self.package_service and release_channel.SOURCE.is_file():
            self.run("check-ace")

    def on_reconnect(self, _event=None):
        if self.reconnect_check is None:
            self.reconnect_check = self.root.after(3_000, self.check_after_reconnect)

    def check_after_reconnect(self):
        self.reconnect_check = None
        if self.active:
            self.on_reconnect()
        else:
            self.check_release()

    def schedule_release(self):
        if self.active:
            self.root.after(30_000, self.schedule_release)
            return
        self.check_release()
        self.root.after(3_600_000, self.schedule_release)

    def schedule(self):
        prefs = self.preferences.values
        due = prefs["last_update_check"] != date.today().isoformat()
        if not self.active:
            self.run("scheduled" if due and prefs["daily_updates"] and self.package_service else "source")
        self.root.after(3_600_000, self.schedule)

    def run(self, action, module=""):
        if self.active:
            return
        if action in {"check-ace", "install-ace"}:
            self.release_text.set("Verifying the signed Ace archive…")
        elif action == "install-iga-update":
            self.iga_text.set("Verifying the signed IGA update…")
        elif action != "source":
            self.package_text.set("Working with the configured Debian archive…")
        self.active = True
        self.update_release_buttons()

        def worker():
            package = None
            remote = None
            release = None
            if action in {"check-ace", "install-ace", "install-iga-update"}:
                release = store.request(action, module)
            elif action != "source":
                task = "refresh"
                if action == "remove-module":
                    task = "remove-module"
                elif action == "upgrade" or (action == "scheduled" and self.preferences.values["auto_install_updates"]):
                    task = "upgrade"
                package = store.request(task, module)
            if action in {"check", "scheduled", "source"}:
                remote = repository_head()
            if action == "check" and self.package_service and release_channel.SOURCE.is_file():
                release = store.request("check-ace", "")
            self.responses.put((action, package, remote, release))

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(120, self.poll)

    def remember(self, key, value):
        if self.preferences.values[key] == value:
            return
        try:
            self.preferences.update(key, value)
        except OSError:
            self.root.ace_status.set("Could not save the Ace update settings.")

    def poll(self):
        try:
            action, package, remote, release = self.responses.get_nowait()
        except queue.Empty:
            self.root.after(120, self.poll)
            return
        self.active = False
        if release is not None and action == "install-iga-update":
            ok, result = release
            self.iga_available = ""
            if ok:
                self.announced_iga = ""
                message = f"{iga_release_label(result['iga_installed'])} installed. Reopen IGA to use the new build."
                self.iga_text.set(message)
                self.root.ace_status.set(message)
            else:
                self.iga_text.set(str(result))
        elif release is not None:
            ok, result = release
            if not ok:
                self.release_available.set("")
                self.release_text.set(str(result))
                self.iga_available = ""
                self.iga_text.set("")
            else:
                version, available = result["installed"], result["available"]
                if action == "check-ace" or "iga_installed" in result:
                    self.iga_available = result.get("iga_available", "")
                    if self.iga_available:
                        offered = iga_release_label(self.iga_available)
                        installed = result["iga_installed"]
                        detail = f"Installed: {iga_release_label(installed)}." if installed else "IGA is not installed."
                        self.iga_text.set(f"{offered} is available from the signed channel. {detail}")
                        if self.iga_available != self.announced_iga:
                            self.root.ace_status.set("Signed IGA update available in Ace Updates")
                    else:
                        self.iga_text.set("")
                    self.announced_iga = self.iga_available
                self.release_available.set(available)
                if available:
                    self.release_text.set(f"Signed Ace update {available} available. Installed version {version}.")
                    if available != self.announced_release:
                        self.root.ace_status.set(f"Signed Ace update {available} available")
                    self.announced_release = available
                elif action == "install-ace":
                    self.release_text.set(f"Ace {version} installed and verified.")
                    self.root.ace_status.set(f"Ace {version} installed and verified")
                    self.announced_release = ""
                else:
                    self.release_text.set(f"Ace {version} is current on the signed channel.")
        if package is not None:
            ok, message = package
            self.package_text.set(message)
            if ok and action == "remove-module":
                self.root.ace_status.set(message)
                if self.window is not None and self.window.winfo_exists():
                    self.window.event_generate("<<AceModulesChanged>>")
            elif ok:
                self.remember("last_update_check", date.today().isoformat())
                if message.startswith("Installed") or message.startswith("Available"):
                    self.root.ace_status.set(message)
        if remote is not None:
            head, hint = remote
            built = revision()
            if not head:
                self.source_text.set(hint)
            elif head == built:
                self.source_text.set(f"This image matches main at {head[:8]}.")
            elif not built:
                self.source_text.set(f"Latest commit is {head[:8]}. This image has no build revision.")
            else:
                self.source_text.set(f"Main is at {head[:8]}. This image was built from {built[:8]}.")
            if head and head != self.preferences.values["last_repository_head"]:
                self.remember("last_repository_head", head)
                if head != built:
                    self.root.ace_status.set(f"Ace development activity · main {head[:8]}")

        self.update_actions()
        if package and package[0] and str(package[1]).startswith("Installed") and not update_activation.pending(self.running_version)[0]:
            self.package_text.set(f"{package[1]}\nUpdates are installed. Reopen any updated apps already in use.")

    def update_release_buttons(self):
        if not self.release_buttons:
            return
        check, install = self.release_buttons
        if not check.winfo_exists():
            return
        check.configure(state="disabled" if self.active else "normal")
        install.configure(state="normal" if self.release_available.get() and not self.active else "disabled")
        if self.iga_button is not None and self.iga_button.winfo_exists():
            if self.iga_available:
                self.iga_button.pack(anchor="w", pady=(2, 0))
                self.iga_button.configure(state="disabled" if self.active else "normal")
            else:
                self.iga_button.pack_forget()

    def update_actions(self):
        self.update_release_buttons()
        mode, message = update_activation.pending(self.running_version)
        row = self.action_row
        if not row or not row.winfo_exists():
            if message:
                self.root.ace_status.set(message)
            return
        for child in row.winfo_children():
            child.destroy()
        if not mode:
            return
        tk.Label(row, text=message, anchor="w", justify="left", wraplength=500).pack(fill="x")
        buttons = tk.Frame(row)
        buttons.pack(fill="x")
        if mode == "restart":
            from . import power
            t.primary_button(buttons, text="Restart now", command=lambda: power.request(self.window, "reboot")).pack(side="left")
        else:
            t.primary_button(buttons, text="Apply now", command=self.apply_desktop).pack(side="left")
        def later():
            self.root.ace_status.set(message)
            self.window.destroy()
        t.secondary_button(buttons, text="Later", command=later).pack(side="left", padx=6)

    def apply_desktop(self):
        if update_activation.pending(self.running_version)[0] != "apply":
            self.update_actions()
            return
        panel = self.root.ace_panel_window
        capture = getattr(panel, "ace_capture", None)
        if self.active or (capture and capture.process is not None) or any(
                thread.name == "ace-file-copy" for thread in threading.enumerate()):
            self.release_text.set("Finish the current update, file copy or screen capture before applying.")
            return
        allowed = {panel, self.window, getattr(panel, "ace_notifications", None)}
        def open_windows(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Toplevel) and child not in allowed and not child.overrideredirect():
                    yield child.title() or "Ace window"
                yield from open_windows(child)
        windows = list(open_windows(self.root))
        if windows:
            self.release_text.set("Save and close these Ace windows, then choose Apply now: " + ", ".join(windows))
            return
        self.root.ace_apply_update = True
        self.root.quit()

    def open(self):
        if self.window is not None and self.window.winfo_exists():
            self.window.lift()
            self.window.focus_force()
            return
        window = self.window = t.app_window(self.root)
        window.title("Ace Updates")
        width = min(640, self.root.winfo_screenwidth() - 20)
        window.geometry(f"{width}x{min(740, self.root.winfo_screenheight() - 45)}")
        frame = tk.Frame(window, padx=14, pady=10)
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text="Signed Ace releases", font=(t.BODY, 19)).pack(anchor="w", pady=(8, 2))
        if self.package_service and release_channel.SOURCE.is_file():
            tk.Label(frame, textvariable=self.release_text, justify="left",
                     wraplength=width - 28).pack(anchor="w")
            release_row = tk.Frame(frame)
            release_row.pack(fill="x", pady=(3, 0))
            check = t.secondary_button(release_row, text="Check Ace channel", command=self.check_release)
            check.pack(side="left")

            def install_release():
                version = self.release_available.get()
                if version and dialog.confirm(window, "Install signed Ace update", f"Install Ace {version}?",
                                              "Install Ace update"):
                    self.run("install-ace", version)

            install = t.primary_button(release_row, text="Install Ace update", command=install_release)
            install.pack(side="left", padx=6)

            iga_row = tk.Frame(frame)
            iga_row.pack(fill="x")
            tk.Label(iga_row, textvariable=self.iga_text, justify="left",
                     wraplength=width - 28).pack(anchor="w")

            def install_iga():
                version = self.iga_available
                if version and dialog.confirm(window, "Install signed IGA", f"Install {iga_release_label(version)}?",
                                              "Install IGA update"):
                    self.run("install-iga-update", version)

            self.iga_button = t.primary_button(iga_row, text="Install IGA", command=install_iga)
            self.release_buttons = check, install
            release_trace = self.release_available.trace_add("write", lambda *_: self.update_release_buttons())
            window.bind("<Destroy>", lambda event: self.release_available.trace_remove("write", release_trace)
                        if event.widget is window else None, add="+")
            self.update_release_buttons()
        else:
            tk.Label(frame, text="No signed Ace channel configured for this session.",
                     fg=t.MUTED).pack(anchor="w")
        self.action_row = tk.Frame(frame)
        self.action_row.pack(fill="x", pady=3)
        self.update_actions()
        tk.Label(frame, text="System packages and apps", font=(t.BODY, 19)).pack(anchor="w", pady=(12, 4))
        status = tk.Text(frame, height=3, relief="flat", borderwidth=0, wrap="word", padx=6, pady=4)
        status.pack(fill="both", expand=True)

        def show(*_):
            status.configure(state="normal")
            status.delete("1.0", "end")
            status.insert("1.0", self.package_text.get())
            status.configure(state="disabled")

        trace = self.package_text.trace_add("write", show)
        window.bind("<Destroy>", lambda event: self.package_text.trace_remove("write", trace)
                    if event.widget is window else None, add="+")
        show()
        row = tk.Frame(frame)
        row.pack(fill="x", pady=4)
        package_state = "normal" if self.package_service else "disabled"
        t.secondary_button(row, text="Check for updates", state=package_state,
                  command=lambda: self.run("check")).pack(side="left")
        t.primary_button(row, text="Install updates", state=package_state,
                  command=lambda: self.run("upgrade") if dialog.confirm(
                      window, "Install package updates", "Update installed packages from the configured Debian archive?",
                      "Install updates") else None).pack(side="left", padx=6)
        t.secondary_button(frame, text="Manage optional apps",
                  command=lambda: store.open_store(self.root)).pack(anchor="w", pady=(3, 6))
        daily = tk.BooleanVar(value=self.preferences.values["daily_updates"])
        auto = tk.BooleanVar(value=self.preferences.values["auto_install_updates"])

        tk.Label(frame, text="The signed Ace channel is checked hourly while the desktop is open.",
                 anchor="w", justify="left", wraplength=490).pack(anchor="w")
        def schedule_changed():
            self.remember("daily_updates", daily.get())
            install_on_schedule.configure(state=package_state if daily.get() else "disabled")

        tk.Checkbutton(frame, text="Check the package archive once a day", state=package_state,
                       variable=daily, command=schedule_changed).pack(anchor="w")
        install_on_schedule = tk.Checkbutton(frame, text="Install updates on scheduled checks",
                                             variable=auto, state=package_state if daily.get() else "disabled",
                                             command=lambda: self.remember("auto_install_updates", auto.get()))
        install_on_schedule.pack(anchor="w")
        if not self.package_service:
            tk.Label(frame, text="Use the persistent desktop or an installed system to manage packages.",
                     fg=t.MUTED, wraplength=width - 25).pack(anchor="w")

        modules = installed_modules()
        if modules:
            module_row = tk.Frame(frame)
            module_row.pack(fill="x", pady=(8, 4))
            picker = ttk.Combobox(module_row, values=tuple(modules), state="readonly")
            picker.set(next(iter(modules)))
            picker.pack(side="left", fill="x", expand=True)

            def remove_module():
                label = picker.get()
                if label in modules and dialog.confirm(window, "Remove optional module",
                                                       f"Remove {label}? Files in your home folder will be kept.",
                                                       "Remove module"):
                    self.run("remove-module", modules[label])

            remove = t.secondary_button(module_row, text="Remove module", state=package_state, command=remove_module)
            remove.pack(side="left", padx=(8, 0))

            def reload_modules(_):
                modules.clear()
                modules.update(installed_modules())
                picker.configure(values=tuple(modules))
                picker.set(next(iter(modules), ""))
                remove.configure(state=package_state if modules else "disabled")

            window.bind("<<AceModulesChanged>>", reload_modules)

        tk.Label(frame, text="Ace development on GitHub", font=(t.BODY, 17)).pack(anchor="w", pady=(10, 2))
        tk.Label(frame, textvariable=self.source_text, justify="left", wraplength=width - 25).pack(anchor="w")
        t.secondary_button(frame, text="Check GitHub activity", command=lambda: self.run("source")).pack(anchor="w", pady=3)
        window.bind("<Escape>", lambda _: window.destroy())
