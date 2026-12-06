"""Show first-run Steam download progress and errors on a graphical desktop."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tkinter as tk
from tkinter import messagebox, ttk

from . import theme as t
from .windows import query


def client_root():
    home = Path.home()
    link = home / ".steam/root"
    if link.is_dir():
        return link.resolve()
    debian = home / ".steam/debian-installation"
    for candidate in (debian, home / ".local/share/Steam", home / ".steam/steam"):
        if (candidate / "config/config.vdf").is_file() or (candidate / "steam.sh").is_file():
            return candidate.resolve()
    return debian


def client_ready():
    root = client_root()
    return all(os.access(root / item, os.X_OK) for item in
               ("steam.sh", "ubuntu12_32/steam", "ubuntu12_32/steam-runtime/run.sh"))


VDF_TOKEN = re.compile(r'//[^\n]*|"(?:\\.|[^"\\])*"|[{}]')
VALVE_DEFAULT = '\n\t"0"\n\t{\n\t\t"name" "proton_experimental"\n\t\t"config" ""\n\t\t"priority" "75"\n\t}\n'


def valve_default_config(source):
    """Add a global default in an existing Steam config without rewriting other keys."""
    tokens = []
    cursor = 0
    for token in VDF_TOKEN.finditer(source):
        if source[cursor:token.start()].strip():
            return source
        cursor = token.end()
        if not token[0].startswith("//"):
            tokens.append(token)
    if source[cursor:].strip():
        return source
    stack = []
    steam_end = mapping_end = None
    chosen = False
    index = 0
    steam = ("installconfigstore", "software", "valve", "steam")
    mapping = (*steam, "compattoolmapping")
    while index < len(tokens):
        current = tokens[index]
        if current[0] == "}":
            if tuple(stack) == steam:
                steam_end = current.start()
            if tuple(stack) == mapping:
                mapping_end = current.start()
            if not stack:
                return source
            stack.pop()
            index += 1
            continue
        if not current[0].startswith('"') or index + 1 == len(tokens):
            return source
        key = current[0][1:-1].casefold()
        value = tokens[index + 1][0]
        if tuple(stack) == mapping and key == "0":
            chosen = True
        if value == "{":
            stack.append(key)
        elif not value.startswith('"'):
            return source
        index += 2
    if stack or chosen or steam_end is None:
        return source
    if mapping_end is not None:
        return source[:mapping_end] + VALVE_DEFAULT + source[mapping_end:]
    return source[:steam_end] + '\n"CompatToolMapping"\n{' + VALVE_DEFAULT + '}\n' + source[steam_end:]


def ensure_valve_default():
    config = client_root() / "config/config.vdf"
    if not config.is_file():
        return
    running = ["pgrep", "-u", str(os.getuid()), "-x", "steam"]
    if subprocess.run(running, capture_output=True, timeout=3).returncode != 1:
        return
    original = config.read_text(encoding="utf-8")
    updated = valve_default_config(original)
    if original == updated:
        return
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config.parent, delete=False) as output:
        pending = Path(output.name)
        try:
            output.write(updated)
            output.flush()
            os.fchmod(output.fileno(), config.stat().st_mode & 0o777)
            if (subprocess.run(running, capture_output=True, timeout=3).returncode == 1
                    and config.read_text(encoding="utf-8") == original):
                os.replace(pending, config)
        finally:
            pending.unlink(missing_ok=True)


def download_failure(lines, code):
    # curl prints a generic explanation after the actual certificate error.
    detail = next((line.strip() for line in reversed(lines)
                   if line.lstrip().lower().startswith("curl: (")), "")
    if detail.startswith(("curl: (60)", "curl: (51)", "curl: (77)")):
        utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if detail.startswith("curl: (77)"):
            return f"{detail[:250]}\nCheck the installed ca-certificates package and its readable CA bundle."
        return (f"{detail[:250]}\nSystem clock: {utc}. Check the date and time, then retry. "
                "If the clock is correct, check the network sign-in page and the system CA certificates.")
    reason = detail or next((line for line in reversed(lines) if any(word in line.lower()
                            for word in ("failed", "cancelled", "space left", "permission denied"))),
                            f"Steam exited with status {code}.")
    return reason[:220] + "\nCheck the network or open the log, then retry."


def steam_window():
    try:
        for xid, title in query():
            if title.casefold() not in {"steam", "sign in to steam", "steam sign in", "steam login"}:
                continue
            prop = subprocess.run(["xprop", "-id", xid, "-notype", "WM_CLASS"],
                                  capture_output=True, text=True, timeout=2)
            if '"steamwebhelper"' in prop.stdout.lower():
                return True
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def gpu_failure(since=0):
    try:
        with (client_root() / "logs/cef_log.txt").open("rb") as stream:
            size = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, size - 16384, since if since <= size else 0))
            current_session = stream.read().rsplit(b"This is Chrome version", 1)[-1]
            return b"GPU process isn't usable" in current_session
    except OSError:
        return False


def software_vm():
    try:
        vm = subprocess.run(["systemd-detect-virt", "--vm", "--quiet"], timeout=2)
        if vm.returncode:
            return False
        probe = subprocess.run(["vulkaninfo", "--summary"], capture_output=True, text=True,
                               env={**os.environ, "LC_ALL": "C"}, timeout=5)
        types = [line.split("=", 1)[1].strip() for line in probe.stdout.splitlines()
                 if line.lstrip().startswith("deviceType") and "=" in line]
        return bool(types) and all(kind == "PHYSICAL_DEVICE_TYPE_CPU" for kind in types)
    except (OSError, subprocess.SubprocessError):
        return False


def needs_graphics_choice():
    return gpu_failure() and software_vm()


def first_launch(steam, args, offer_software=False):
    root = tk.Tk()
    root.title("Ace Steam setup")
    root.configure(bg=t.BG)
    t.defaults(root)
    root.minsize(400, 180)
    box = tk.Frame(root, bg=t.BG, padx=16, pady=16)
    box.pack(fill="both", expand=True)
    status = tk.StringVar()
    tk.Label(box, textvariable=status, bg=t.BG, fg=t.INK, justify="left",
             anchor="w", wraplength=440).pack(fill="x", pady=(0, 12))
    bar = ttk.Progressbar(box, mode="indeterminate")
    bar.pack(fill="x", pady=6)
    actions = tk.Frame(box, bg=t.BG)
    actions.pack(fill="x")
    log = Path.home() / ".local/state/ace-os/steam-first-launch.log"
    live = Path("/run/live/medium/live/filesystem.squashfs").is_file()
    child = None
    tried_software = False
    log_offset = 0
    def retry(software=False):
        nonlocal child, tried_software, log_offset
        tried_software = software
        fallback.pack_forget()
        try:
            log_offset = (client_root() / "logs/cef_log.txt").stat().st_size
        except OSError:
            log_offset = 0
        start.configure(state="disabled")
        folder = client_root()
        while not folder.exists():
            folder = folder.parent
        try:
            free = shutil.disk_usage(folder).free
        except OSError as exc:
            status.set(f"Could not check free space for Steam. {exc.strerror or exc}")
            start.configure(state="normal")
            return
        if free < 5_000_000_000:
            status.set(f"Steam needs 5 GB free on its setup drive. {free / 1_000_000_000:.1f} GB available. " +
                       ("Install Ace OS to your drive first. This live session uses RAM."
                        if live else "Free some space on that drive, then retry setup."))
            start.configure(state="normal")
            return
        try:
            log.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with os.fdopen(os.open(log, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), "wb") as output:
                flags = ["-cef-disable-gpu", "-cef-disable-gpu-compositing"] if software else []
                child = subprocess.Popen([steam, *flags, *args], stdout=output, stderr=subprocess.STDOUT,
                                         start_new_session=True)
        except OSError as exc:
            status.set(str(exc))
            start.configure(state="normal")
            return
        status.set("Starting Steam’s interface…" if client_ready() else
                   "Confirm Install in the Debian prompt. Steam will download into your home folder.")
        bar.start(80)
        root.after(800, poll)

    def poll():
        if client_ready() and gpu_failure(log_offset) and software_vm():
            bar.stop()
            if tried_software:
                status.set("Steam’s web renderer also failed in software mode. Check the graphics driver and view the setup log.")
            else:
                status.set("Steam’s web renderer stopped. Vulkan reports software graphics in this virtual machine.")
                fallback.pack(side="left")
            start.configure(state="normal")
            return
        code = child.poll()
        if code is not None:
            bar.stop()
            if code == 0 and client_ready():
                root.destroy()
                return
            with log.open("rb") as stream:
                stream.seek(max(0, log.stat().st_size - 3000))
                lines = stream.read().decode(errors="replace").splitlines()
            status.set(download_failure(lines, code))
            start.configure(state="normal")
            return
        if client_ready():
            status.set("Steam is checking for updates. Its own window will open when it is ready.")
            if steam_window():
                root.destroy()
                return
        else:
            files = list((client_root() / "deb-installer").glob("steam_*.tar.gz.*"))
            if files:
                try:
                    status.set(f"Downloading Steam’s bootstrap from Valve · {files[0].stat().st_size / 1048576:.1f} MiB received")
                except FileNotFoundError:
                    pass
        root.after(950, poll)

    def software_retry():
        if not messagebox.askokcancel("Restart Steam", "Restart Steam with software rendering for its interface this time?", parent=root):
            return
        start.configure(state="disabled")
        fallback.pack_forget()
        try:
            running = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "steam"], capture_output=True, timeout=2)
            if running.returncode == 1:
                retry(True)
                return
            shutdown = subprocess.Popen([steam, "-shutdown"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            status.set(str(exc))
            start.configure(state="normal")
            return
        def stopped(attempt=0):
            try:
                running = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "steam"],
                                         capture_output=True, timeout=2).returncode == 0
            except (OSError, subprocess.SubprocessError):
                running = True
            if shutdown.poll() is not None and not running:
                retry(True)
            elif attempt < 20:
                root.after(500, lambda: stopped(attempt + 1))
            else:
                status.set("Exit Steam, then try software rendering again.")
                start.configure(state="normal")
                fallback.pack(side="left")
        root.after(500, stopped)

    fallback = t.secondary_button(actions, text="Try software graphics", command=software_retry)
    start = t.primary_button(actions, text="Start normally" if offer_software else "Retry", command=retry)
    start.pack(side="right")
    t.secondary_button(actions, text="Network", command=lambda: subprocess.Popen(
        ["xterm", "-T", "Connect to a network", "-e", "nmtui-connect"])).pack(side="left")
    def view_log():
        try:
            with log.open("rb") as stream:
                stream.seek(max(0, os.fstat(stream.fileno()).st_size - 32768))
                excerpt = stream.read(32768).decode(errors="replace")
        except FileNotFoundError:
            status.set("The log is created when Steam starts.")
            return
        except OSError as exc:
            status.set(f"Could not read the Steam setup log. {exc.strerror or exc}")
            return
        viewer = t.app_window(root)
        viewer.title("Steam setup log")
        output = tk.Text(viewer, wrap="word", bg=t.BG, fg=t.INK)
        output.pack(fill="both", expand=True)
        output.insert("end", excerpt)
        output.configure(state="disabled")
        output.see("end")
    t.secondary_button(actions, text="View log", command=view_log).pack(side="left")
    if live:
        t.secondary_button(actions, text="Install Ace OS", command=lambda: subprocess.Popen(
            ["/usr/bin/python3", "/opt/ace-os/installer.py"])).pack(side="left")
    if offer_software:
        status.set("If Steam menus are missing, try software graphics for its interface. Your games keep their normal graphics settings.")
        fallback.pack(side="left")
    else:
        root.after(150, retry)
    root.mainloop()
