# SPDX-License-Identifier: GPL-3.0-or-later
"""Open a validated raw Ace image in Raspberry Pi Imager's interactive writer."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading

IMAGER_HELP = "https://www.raspberrypi.com/software/"


def find_imager() -> Path | None:
    candidates = []
    if sys.platform == "win32":
        for key in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(key):
                root = Path(os.environ[key])
                candidates.extend((root / "Raspberry Pi Ltd/Imager/rpi-imager.exe",
                                   root / "Raspberry Pi Imager/rpi-imager.exe"))
    elif sys.platform == "darwin":
        for root in (Path("/Applications"), Path.home() / "Applications"):
            bundle = root / "Raspberry Pi Imager.app/Contents"
            try:
                with (bundle / "Info.plist").open("rb") as stream:
                    name = plistlib.load(stream)["CFBundleExecutable"]
                if name == Path(name).name:
                    candidates.append(bundle / "MacOS" / name)
            except (OSError, KeyError, ValueError, plistlib.InvalidFileException):
                pass
    installed = shutil.which("rpi-imager")
    if installed and sys.platform != "win32":
        candidates.append(Path(installed))
    return next((p for p in candidates if p.is_file() and os.access(p, os.X_OK)), None)


def _launch_elevated_windows(executable, catalogue):
    """Ask the Windows shell to start an Imager build that requires elevation."""
    import ctypes
    from ctypes import wintypes as wt

    class ShellExecuteInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", wt.DWORD), ("fMask", wt.ULONG), ("hwnd", wt.HWND),
            ("lpVerb", wt.LPCWSTR), ("lpFile", wt.LPCWSTR),
            ("lpParameters", wt.LPCWSTR), ("lpDirectory", wt.LPCWSTR),
            ("nShow", ctypes.c_int), ("hInstApp", wt.HINSTANCE),
            ("lpIDList", wt.LPVOID), ("lpClass", wt.LPCWSTR),
            ("hkeyClass", wt.HKEY), ("dwHotKey", wt.DWORD),
            ("hIconOrMonitor", wt.HANDLE), ("hProcess", wt.HANDLE),
        ]

    shell = ctypes.WinDLL("shell32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetProcessId.argtypes = [wt.HANDLE]
    kernel.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    kernel.CloseHandle.argtypes = [wt.HANDLE]
    info = ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x40 | 0x100  # SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
    info.lpVerb = "runas"
    info.lpFile = str(executable)
    info.lpParameters = subprocess.list2cmdline(["--repo", str(catalogue)])
    info.nShow = 1
    # The elevated process starts from this process's environment.
    os.environ["RPI_IMAGER_TELEMETRY_URL"] = "off"
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    def wait():
        try:
            kernel.WaitForSingleObject(info.hProcess, 0xffffffff)
        finally:
            kernel.CloseHandle(info.hProcess)
    return kernel.GetProcessId(info.hProcess), wait


def launch_imager(image: Path, expected_sha256: str, expected_size: int) -> int:
    """Validate local bytes, then leave target choice and confirmation to Imager."""
    executable = find_imager()
    if executable is None:
        raise FileNotFoundError(f"Install Raspberry Pi Imager from {IMAGER_HELP}")
    path = Path(image).resolve(strict=True)
    if path.suffix.lower() not in {".img", ".iso"} or not path.is_file():
        raise ValueError("Choose a local, uncompressed .img or .iso file.")
    if path.as_uri().startswith("file://") and not path.as_uri().startswith("file:///"):
        raise ValueError("Copy the image to a local drive before opening Imager.")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha256) or expected_size <= 0:
        raise ValueError("Supply the image's SHA-256 and positive byte count.")
    with path.open("rb") as stream:
        if os.fstat(stream.fileno()).st_size != expected_size:
            raise ValueError("Image size differs from the selected build.")
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        if digest.hexdigest() != expected_sha256.lower():
            raise ValueError("Image SHA-256 differs from the selected build.")
    entry = {"name": "Ace OS", "description": path.name, "url": path.as_uri(),
             "extract_size": expected_size, "extract_sha256": digest.hexdigest(),
             "image_download_size": expected_size, "image_download_sha256": digest.hexdigest()}
    device = {"name": "64-bit UEFI PC", "tags": ["ace-x86-64"], "default": True,
              "description": "Boot the selected Ace OS image", "matching_type": "inclusive"}
    entry["devices"] = device["tags"]
    manifest = {"imager": {"devices": [device]}, "os_list": [entry]}
    temp = Path(tempfile.mkdtemp(prefix="ace-boot-studio-"))
    catalogue = temp / "ace.json"
    try:
        catalogue.write_text(json.dumps(manifest), encoding="utf-8")
        try:
            process = subprocess.Popen([str(executable), "--repo", str(catalogue)],
                                       env={**os.environ, "RPI_IMAGER_TELEMETRY_URL": "off"})
            pid, wait = process.pid, process.wait
        except OSError as exc:
            if sys.platform != "win32" or getattr(exc, "winerror", None) != 740:
                raise
            pid, wait = _launch_elevated_windows(executable, catalogue)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise

    def close_catalogue():
        wait()
        shutil.rmtree(temp, ignore_errors=True)

    threading.Thread(target=close_catalogue, daemon=True).start()
    return pid
