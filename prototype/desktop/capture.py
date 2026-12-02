"""Taskbar screenshot and silent screen recording controls for the X11 desktop."""
import atexit
from contextlib import suppress
from datetime import datetime
import errno
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog

from . import theme as t, window_style


def socket_path():
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache" / "ace-os")
    display = os.environ.get("DISPLAY", "").split(".", 1)[0]
    name = sha256(display.encode()).hexdigest()[:12]
    return runtime / f"ace-capture-{name}.sock"


def install_shortcuts():
    config_dir = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    config = config_dir / "openbox/rc.xml"
    original = (config if config.is_file() else Path("/etc/xdg/openbox/rc.xml")).read_text()
    keys = {"Print": "screenshot", "S-Print": "record"}
    additions = []
    active = {}
    contents = original
    for key, action in keys.items():
        command = f"env PYTHONPATH=/opt/ace-os python3 -m desktop.capture {action}"
        binding = re.search(rf'<keybind\s+key="{key}"[^>]*>.*?</keybind>', original, re.S)
        replacement = f'<keybind key="{key}"><action name="Execute"><command>{command}</command></action></keybind>'
        if binding is None:
            additions.append(replacement)
            active[action] = key
        elif command in binding[0]:
            active[action] = key
        elif key == "Print" and "<command>scrot</command>" in binding[0] and not shutil.which("scrot"):
            contents = contents.replace(binding[0], replacement, 1)
            active[action] = key
    if additions:
        if "</keyboard>" not in contents:
            return {}
        contents = contents.replace("</keyboard>", "  " + "\n    ".join(additions) + "\n  </keyboard>", 1)
    if contents != original:
        window_style.replace_file(config, contents)
        subprocess.run(["openbox", "--reconfigure"], check=True, timeout=3)
    return active



def publish_capture(pending, destination):
    try:
        os.link(pending, destination)
    except OSError as error:
        if error.errno not in (errno.EOPNOTSUPP, errno.EPERM, errno.EXDEV):
            raise
        with destination.open("xb") as output:
            try:
                with pending.open("rb") as source:
                    shutil.copyfileobj(source, output)
                output.flush()
                os.fsync(output.fileno())
            except OSError:
                destination.unlink(missing_ok=True)
                raise

def finish_capture(code, pending, destination, errors):
    with errors:
        errors.seek(0)
        message = errors.read(4096).decode(errors="replace").strip()
    try:
        if code != 0 or not pending.is_file() or pending.stat().st_size == 0:
            raise OSError(message.splitlines()[-1] if message else "No capture data was written.")
        # Publish only complete files, without replacing an existing capture.
        publish_capture(pending, destination)
    finally:
        pending.unlink(missing_ok=True)



class Capture:
    def __init__(self, desktop, appearance, button):
        self.desktop = desktop
        self.appearance = appearance
        self.button = button
        self.capture_icon = button.image
        self.process = None
        self.recording = False
        self.stopping = False
        self.menu = tk.Menu(button, tearoff=False)
        self.shortcuts = {}
        self.listener = None
        self.path = socket_path()
        if os.environ.get("ACE_WINDOW_CHROME") == "1":
            self.enable_shortcuts()
        atexit.register(self.stop_on_exit)

    def enable_shortcuts(self):
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            if self.path.exists():
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as probe:
                    try:
                        probe.connect(str(self.path))
                    except ConnectionRefusedError:
                        self.path.unlink()
                    else:
                        return
            listener.bind(str(self.path))
            self.path.chmod(0o600)
            listener.setblocking(False)
            self.desktop.tk.createfilehandler(listener, tk.READABLE, self.on_shortcut)
            self.listener = listener
            self.shortcuts = install_shortcuts()
        except (OSError, subprocess.SubprocessError) as error:
            self.desktop.ace_status.set(f"Capture shortcuts unavailable. {error}")
        finally:
            if self.listener is None:
                listener.close()

    def on_shortcut(self, listener, _):
        try:
            action = listener.recv(32)
        except BlockingIOError:
            return
        if action == b"screenshot":
            self.start(False)
        elif action == b"record":
            if self.recording and not self.stopping:
                self.stop()
            elif self.process is None:
                self.start(True)

    def folder(self, key):
        saved = self.appearance.values[key]
        if saved:
            return Path(saved)
        category = "PICTURES" if key == "screenshot_folder" else "VIDEOS"
        tool = shutil.which("xdg-user-dir")
        if tool:
            result = subprocess.run([tool, category], capture_output=True,
                                    text=True, check=False, timeout=2).stdout.strip()
            if result and Path(result).is_absolute() and Path(result) != Path.home():
                return Path(result)
        return Path.home() / category.title()

    def change_folder(self, key):
        try:
            destination = filedialog.askdirectory(parent=self.desktop, mustexist=True,
                                                    initialdir=self.folder(key))
            if destination:
                self.appearance.update(key, destination)
        except (OSError, subprocess.SubprocessError) as error:
            self.desktop.ace_status.set(f"Could not change capture destination. {error}")

    def open(self):
        if self.recording and not self.stopping:
            self.stop()
            return
        if self.process is not None:
            return
        self.menu.delete(0, "end")
        self.menu.configure(bg=t.PANEL, fg=t.INK, activebackground=t.ORANGE, activeforeground="#211722")
        self.menu.add_command(label="Take screenshot", command=lambda: self.start(False),
                              accelerator="Print" if "screenshot" in self.shortcuts else "")
        self.menu.add_command(label="Start screen recording", command=lambda: self.start(True),
                              accelerator="Shift+Print" if "record" in self.shortcuts else "")
        self.menu.add_separator()
        self.menu.add_command(label="Screenshot folder…", command=lambda: self.change_folder("screenshot_folder"))
        self.menu.add_command(label="Recording folder…", command=lambda: self.change_folder("recording_folder"))
        x, y = self.button.winfo_pointerxy()
        self.menu.tk_popup(x, y)

    def start(self, recording):
        if self.process is not None:
            return
        ffmpeg = shutil.which("ffmpeg")
        display = os.environ.get("DISPLAY")
        if not ffmpeg or not display:
            self.desktop.ace_status.set("Screen capture needs FFmpeg and an X11 display.")
            return
        try:
            folder = self.folder("recording_folder" if recording else "screenshot_folder")
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
            suffix = ".mkv" if recording else ".png"
            destination = folder / (("Recording" if recording else "Screenshot") + f"_{stamp}{suffix}")
            pending = folder / f".capture-{stamp}{suffix}"
            width, height = self.desktop.winfo_width(), self.desktop.winfo_height()
            command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-n", "-f", "x11grab",
                       "-framerate", "20" if recording else "1", "-video_size", f"{width}x{height}",
                       "-draw_mouse", "1" if recording else "0", "-i", display]
            command += (["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-an", "-c:v", "libx264", "-preset",
                         "ultrafast", "-threads", "2", "-pix_fmt", "yuv420p"] if recording
                        else ["-frames:v", "1", "-update", "1"])
            with tempfile.TemporaryFile() as errors:
                self.process = subprocess.Popen([*command, str(pending)], stdin=subprocess.PIPE,
                                                stdout=subprocess.DEVNULL, stderr=errors)
                self.errors = os.fdopen(os.dup(errors.fileno()), "rb")
            self.pending = pending
            self.destination = destination
            self.recording = recording
            self.stopping = False
            if recording:
                self.button.configure(image="", text="■ REC", width=0)
                self.desktop.ace_status.set("Screen recording started. Press REC to stop.")
            self.desktop.after(150, self.check)
        except (OSError, subprocess.SubprocessError) as error:
            self.desktop.ace_status.set(f"Could not start screen capture. {error}")

    def request_stop(self):
        try:
            self.process.stdin.write(b"q\n")
            self.process.stdin.flush()
        except OSError:
            pass

    def stop(self):
        self.request_stop()
        self.stopping = True
        self.button.configure(text="Saving")

    def check(self):
        code = self.process.poll()
        if code is None:
            self.desktop.after(150, self.check)
            return
        with suppress(OSError):
            self.process.stdin.close()
        self.process = None
        self.recording = self.stopping = False
        self.button.configure(image=self.capture_icon, text="Capture", width=36)
        try:
            finish_capture(code, self.pending, self.destination, self.errors)
            self.desktop.ace_status.set(f"Saved {self.destination}")
        except OSError as error:
            self.desktop.ace_status.set(f"Could not save screen capture. {error}")

    def stop_on_exit(self):
        if self.listener is not None:
            self.listener.close()
            self.path.unlink(missing_ok=True)
        if self.process is None:
            return
        # Let FFmpeg write the container trailer before the desktop goes away.
        if self.recording and not self.stopping and self.process.poll() is None:
            self.request_stop()
        try:
            code = self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            code = self.process.wait()
        finally:
            with suppress(OSError):
                self.process.stdin.close()
        try:
            finish_capture(code, self.pending, self.destination, self.errors)
        except OSError as error:
            print(f"Could not save screen capture during shutdown. {error}", file=sys.stderr)
        finally:
            self.process = None


if __name__ == "__main__" and len(sys.argv) == 2 and sys.argv[1] in ("screenshot", "record"):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as client:
        client.sendto(sys.argv[1].encode(), str(socket_path()))
