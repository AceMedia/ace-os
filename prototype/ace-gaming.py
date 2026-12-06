"""First-launch gaming setup for an installed Ace desktop."""
import fcntl
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen

GE = "GE-Proton11-16-x86_64"
GE_URL = f"https://github.com/GloriousEggroll/proton-ge-custom/releases/download/GE-Proton11-16/{GE}.tar.gz"
GE_SHA = "ea6d7c8b0f9f1bda56d89887674491cdf23f197b23be6c559e932469c47216dd321ca2bc7d12d4f63bc985e2e9b390464749bbb421b7d30026fa4b8fda264822"
NEXUS_URL = "https://github.com/domsvoboda/nexus-launcher/releases/download/v0.5.1/Nexus-Launcher-0.5.1-x86_64.AppImage"
NEXUS_SHA = "82ca1de6170c67a852513fc323c2ccbcdb81462cab3fca3f61490459488c03c2"


def download(url, target, algorithm, expected):
    digest = hashlib.new(algorithm)
    print(f"Downloading {url.rsplit('/', 1)[-1]}…", flush=True)
    with urlopen(url, timeout=60) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("The download does not match its release checksum.")


def install_ge():
    from desktop.steam_setup import client_root

    if platform.machine() not in {"x86_64", "amd64"}:
        raise ValueError("This GE-Proton download targets x86-64.")
    steam = client_root()
    tools = steam / "compatibilitytools.d"
    target = tools / GE
    if (target / "compatibilitytool.vdf").is_file():
        return
    if not hasattr(tarfile, "data_filter"):
        raise ValueError("GE-Proton setup needs Python 3.12 or newer, or a distro build with filtered archive extraction.")
    tools.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tools) as folder:
        scratch = Path(folder)
        archive = scratch / "download.tar.gz"
        download(GE_URL, archive, "sha512", GE_SHA)
        with tarfile.open(archive) as payload:
            payload.extractall(scratch, filter="data")
        sources = [item for item in scratch.iterdir() if (item / "compatibilitytool.vdf").is_file()]
        if len(sources) != 1:
            raise ValueError("The archive has no Steam compatibility manifest.")
        sources[0].rename(target)


def install_nexus(data):
    target = data / "Nexus-Launcher-0.5.1.AppImage"
    if not target.is_file():
        with tempfile.TemporaryDirectory(dir=data) as scratch:
            download_path = Path(scratch) / target.name
            download(NEXUS_URL, download_path, "sha256", NEXUS_SHA)
            download_path.chmod(0o700)
            download_path.rename(target)
    return target


GAMESCOPE_EXTENSIONS = (
    "VK_EXT_physical_device_drm", "VK_EXT_image_drm_format_modifier", "VK_EXT_queue_family_foreign",
)


def gamescope_devices(report):
    for section in re.split(r"(?m)^GPU[0-9]+:\s*$", report)[1:]:
        name = re.search(r"(?m)^\s*deviceName\s*=\s*(.+)$", section)
        if name:
            missing = [extension for extension in GAMESCOPE_EXTENSIONS
                       if not re.search(rf"(?m)^\s*{extension}\s*:", section)]
            yield name[1].strip(), missing


def gamescope_check():
    arch = platform.machine()
    print(f"Architecture: {arch}")
    if arch != "x86_64":
        print("The Ace Steam/Proton package targets x86-64.")
    for program in ("gamescope", "steam"):
        print(f"{program}: {shutil.which(program) or 'unavailable'}")
    if not shutil.which("vulkaninfo"):
        raise ValueError("Install vulkan-tools to check Vulkan devices.")
    report = subprocess.run(["vulkaninfo"], capture_output=True, text=True, timeout=12,
                            env={**os.environ, "LC_ALL": "C"})
    if report.returncode:
        raise ValueError("vulkaninfo could not enumerate devices.")
    devices = list(gamescope_devices(report.stdout))
    if not devices:
        raise ValueError("No Vulkan devices were reported.")
    for name, missing in devices:
        detail = ", ".join(missing) if missing else "Vulkan DRM and foreign-queue extensions present"
        print(f"{name}: {'missing ' if missing else ''}{detail}")


def gamescope_smoke(timeout=20):
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise ValueError("Open a graphical desktop before running the Gamescope smoke test.")
    gamescope, cube = (shutil.which(name) for name in ("gamescope", "vkcube"))
    if not gamescope or not cube:
        raise ValueError("The smoke test needs Gamescope and vkcube from vulkan-tools.")

    with tempfile.TemporaryDirectory(prefix="ace-gamescope-") as folder:
        result = Path(folder) / "client-status"
        # Some compositor versions exit successfully even when the client never starts.
        client = '"$1" --c 60; status=$?; echo "$status" > "$2"; exit "$status"'
        process = subprocess.Popen([gamescope, "--", "/bin/sh", "-c", client,
                                    "ace-vkcube", cube, str(result)], start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            raise ValueError(f"Gamescope smoke test timed out after {timeout} seconds.") from None
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        if not result.exists():
            raise ValueError(f"Gamescope exited with status {code} before vkcube reported completion.")
        status = result.read_text().strip()
        if status != "0":
            raise ValueError(f"vkcube exited with status {status} inside Gamescope.")
        if code:
            raise ValueError(f"vkcube completed, but Gamescope exited with status {code}.")
        print("vkcube completed its 60-frame run inside Gamescope.")


def prepare_valve():
    from desktop.steam_setup import ensure_valve_default

    try:
        ensure_valve_default()
    except (OSError, UnicodeError, subprocess.SubprocessError) as error:
        print(f"Ace skipped Steam compatibility setup: {error}", file=sys.stderr)


def start_session(data):
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise ValueError("Open a graphical Ace desktop before starting Gaming Mode.")
    gamescope, steam = (shutil.which(name) for name in ("gamescope", "steam"))
    if not gamescope or not steam:
        raise ValueError("Gaming Mode needs Gamescope and Steam.")
    with (data / "session.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Gaming Mode is already running.") from None
        running = subprocess.run(["pgrep", "-u", str(os.geteuid()), "-x", "steam"],
                                 stdout=subprocess.DEVNULL, check=False)
        if running.returncode == 0:
            raise ValueError("Exit desktop Steam before starting Gaming Mode.")
        if running.returncode != 1:
            raise ValueError("Could not check whether desktop Steam is running.")
        prepare_valve()
        subprocess.run([gamescope, "-f", "-e", "--", steam, "-gamepadui"], check=True)


def start_big_picture():
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise ValueError("Open a graphical Ace desktop before starting Gaming Mode.")
    steam = shutil.which("steam")
    if not steam:
        raise ValueError("Gaming Mode needs Steam.")
    prepare_valve()
    subprocess.run([steam, "steam://open/bigpicture"], check=True)


def main(action):
    if action == "check":
        gamescope_check()
        return
    if os.geteuid() == 0:
        raise ValueError("Run gaming setup as your desktop user.")
    if action == "smoke":
        gamescope_smoke()
        return
    if action == "big-picture":
        start_big_picture()
        return
    if action in {"steam", "steam-repair", "valve"}:
        from desktop.steam_setup import client_ready, first_launch, needs_graphics_choice
        steam = shutil.which("steam") or "/usr/games/steam"
        if not os.access(steam, os.X_OK):
            raise ValueError("Install the Steam launcher in Ace Store first.")
        prepare_valve()
        args = ["steam://install/1493710"] if action == "valve" else []
        offer_software = action == "steam-repair" or (client_ready() and needs_graphics_choice())
        if client_ready() and not offer_software:
            os.execv(steam, [steam, *args])
        first_launch(steam, args, offer_software)
        return
    data = Path.home() / ".local/share/ace-os/gaming"
    data.mkdir(parents=True, exist_ok=True)
    if action == "session":
        start_session(data)
        return
    with (data / "setup.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if action == "ge-proton":
            install_ge()
            print("GE-Proton is ready. Restart Steam and choose it under the game's Compatibility settings.")
            return
        if action == "nexus":
            nexus = install_nexus(data)
    subprocess.run([nexus, "--appimage-extract-and-run"], check=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"steam", "valve", "ge-proton", "nexus", "session", "big-picture", "check", "smoke"}:
        raise SystemExit("Usage: ace-gaming.py {steam|steam-repair|valve|ge-proton|nexus|session|big-picture|check|smoke}")
    try:
        main(sys.argv[1])
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Ace gaming setup: {error}")
