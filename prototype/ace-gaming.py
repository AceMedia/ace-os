"""First-launch gaming setup for an installed Ace desktop."""
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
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
    home = Path.home()
    steam = home / ".steam/root"
    if not steam.is_dir():
        steam = home / ".local/share/Steam"
    tools = steam / "compatibilitytools.d"
    tools.mkdir(parents=True, exist_ok=True)
    target = tools / GE
    if (target / "compatibilitytool.vdf").is_file():
        return
    with tempfile.TemporaryDirectory(dir=tools) as folder:
        scratch = Path(folder)
        archive = scratch / "download.tar.gz"
        download(GE_URL, archive, "sha512", GE_SHA)
        with tarfile.open(archive) as payload:
            payload.extractall(scratch, filter="data")
        source = scratch / GE
        if not (source / "compatibilitytool.vdf").is_file():
            raise ValueError("The archive has no Steam compatibility manifest.")
        source.rename(target)


def install_nexus(data):
    target = data / "Nexus-Launcher-0.5.1.AppImage"
    if not target.is_file():
        with tempfile.TemporaryDirectory(dir=data) as scratch:
            download_path = Path(scratch) / target.name
            download(NEXUS_URL, download_path, "sha256", NEXUS_SHA)
            download_path.chmod(0o700)
            download_path.rename(target)
    return target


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
        subprocess.run([gamescope, "-f", "-e", "--", steam, "-gamepadui"], check=True)


def start_big_picture():
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise ValueError("Open a graphical Ace desktop before starting Gaming Mode.")
    steam = shutil.which("steam")
    if not steam:
        raise ValueError("Gaming Mode needs Steam.")
    subprocess.run([steam, "steam://open/bigpicture"], check=True)


def main(action):
    if os.geteuid() == 0:
        raise ValueError("Run gaming setup as your desktop user.")
    if action == "big-picture":
        start_big_picture()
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
        else:
            steam = shutil.which("steam")
            if steam is None:
                raise ValueError("Steam is unavailable.")
            args = [steam]
            marker = data / "valve-requested"
            if action == "valve" or not marker.exists():
                subprocess.Popen([*args, "steam://install/1493710"], start_new_session=True)
                marker.touch()
                return
            subprocess.Popen(args, start_new_session=True)
            return
    subprocess.run([nexus, "--appimage-extract-and-run"], check=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"steam", "valve", "ge-proton", "nexus", "session", "big-picture"}:
        raise SystemExit("Usage: ace-gaming.py {steam|valve|ge-proton|nexus|session|big-picture}")
    try:
        main(sys.argv[1])
    except (OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Ace gaming setup: {error}")
