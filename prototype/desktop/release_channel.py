"""The signed Ace desktop archive, isolated from the Debian package sources."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

PACKAGE = "ace-os-desktop"
SOURCE = Path("/etc/ace-os/update-channel.list")
BASELINE = Path("/etc/ace-os/update-baseline-version")
LISTS = Path("/var/lib/ace-os/update-lists")
VERSION = re.compile(r"[0-9][A-Za-z0-9.+:~\-]{0,63}")
APT = ["-o", f"Dir::Etc::sourcelist={SOURCE}", "-o", "Dir::Etc::sourceparts=-",
       "-o", f"Dir::State::lists={LISTS}", "-o", "APT::Update::Error-Mode=any",
       "-o", "Acquire::AllowInsecureRepositories=false", "-o", "Acquire::Check-Valid-Until=true"]


def command(*args, timeout=120, cwd=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=True,
                          env={**os.environ, "LC_ALL": "C", "DEBIAN_FRONTEND": "noninteractive"}).stdout


def installed(*, allow_baseline=False):
    try:
        status = command("dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", PACKAGE).split()
    except subprocess.CalledProcessError as error:
        if error.returncode != 1 or not allow_baseline:
            raise
        status = []
    if len(status) == 2 and status[0] == "installed" and VERSION.fullmatch(status[1]):
        return status[1]
    # A persistent live disc from an older image may mask the image's dpkg database.
    # Read the build-time baseline, kept outside the database, only if the package is absent.
    if allow_baseline and (not status or status[0] in {"not-installed", "config-files"}):
        baseline = BASELINE.read_text().strip()
        if VERSION.fullmatch(baseline):
            return baseline
    raise ValueError("The Ace desktop package is missing or only partially installed.")


def available_version(package, current):
    policy = command("apt-cache", *APT, "policy", package)
    match = re.search(r"^\s*Candidate:\s*(\S+)", policy, re.MULTILINE)
    if match and VERSION.fullmatch(match[1]):
        if subprocess.run(["dpkg", "--compare-versions", match[1], "gt", current]).returncode == 0:
            return match[1]
    return ""


def installed_iga():
    try:
        status = command("dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", "ace-iga").split()
    except subprocess.CalledProcessError as error:
        if error.returncode == 1:
            return ""
        raise
    return status[1] if len(status) == 2 and status[0] == "installed" and VERSION.fullmatch(status[1]) else ""


def check(expected=""):
    if not SOURCE.is_file():
        return False, "This image has no Ace release channel configured."
    try:
        current = installed(allow_baseline=True)
        LISTS.mkdir(parents=True, exist_ok=True)
        command("apt-get", *APT, "update")
        candidate = available_version(PACKAGE, current)
        if not expected:
            iga = installed_iga()
            return True, {"installed": current, "available": candidate,
                          "iga_installed": iga, "iga_available": available_version("ace-iga", iga) if iga else ""}
        if not candidate or expected != candidate:
            return False, "The available Ace release changed. Check again before installing."
        command("apt-get", *APT, "-y", "--no-remove", "--no-install-recommends",
                "install", f"{PACKAGE}={expected}", timeout=350)
        if installed() != expected:
            return False, "The installed Ace version could not be verified."
        return True, {"installed": expected, "available": "", "restart": True}
    except subprocess.CalledProcessError as error:
        return False, (error.stderr or error.stdout or "The signed Ace archive could not be verified.").strip()[-420:]
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def update_iga(expected):
    if not SOURCE.is_file():
        return False, "This image has no Ace release channel configured."
    try:
        current = installed_iga()
        if not current:
            return False, "IGA is not installed."
        LISTS.mkdir(parents=True, exist_ok=True)
        command("apt-get", *APT, "update", timeout=65)
        if not expected or available_version("ace-iga", current) != expected:
            return False, "The available IGA release changed. Check again before installing."
        with tempfile.TemporaryDirectory(prefix="ace-iga-") as directory:
            command("apt-get", *APT, "download", f"ace-iga={expected}", cwd=directory, timeout=180)
            package, = Path(directory).glob("ace-iga_*.deb")
            metadata = command("dpkg-deb", "-f", str(package), "Package", "Version")
            if metadata.splitlines() != ["Package: ace-iga", f"Version: {expected}"]:
                raise ValueError("The signed IGA package does not match the requested version.")
            command("apt-get", "-o", "APT::Update::Error-Mode=any", "update", timeout=145)
            command("apt-get", "-y", "--no-remove", "--no-install-recommends",
                    "install", "--", str(package), timeout=245)
        if installed_iga() != expected:
            return False, "The installed IGA version could not be verified."
        return True, {"iga_installed": expected, "iga_available": ""}
    except subprocess.CalledProcessError as error:
        return False, (error.stderr or error.stdout or "The signed IGA package could not be installed.").strip()[-600:]
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def manage_media(install=False):
    """Download Media from the signed Ace archive and resolve Debian dependencies."""
    from .store_metadata import parse_download_plan

    if not SOURCE.is_file():
        return False, "This image has no Ace release channel configured."
    try:
        LISTS.mkdir(parents=True, exist_ok=True)
        command("apt-get", *APT, "update", timeout=65)
        with tempfile.TemporaryDirectory(prefix="ace-media-") as directory:
            command("apt-get", *APT, "download", "ace-os-media", cwd=directory, timeout=65)
            package, = Path(directory).glob("ace-os-media_*.deb")
            if command("dpkg-deb", "-f", str(package), "Package").strip() != "ace-os-media":
                raise ValueError("The signed package is not Ace Media.")
            command("apt-get", "-o", "APT::Update::Error-Mode=any", "update", timeout=175)
            args = ("-y", "--no-remove", "--no-install-recommends", "install", "--", str(package))
            if not install:
                output = command("apt-get", "--print-uris", "--download-only", *args)
                # APT can list the already downloaded local package alongside remote dependencies.
                local_uri = f"'file:{package}' "
                dependency_plan = "\n".join(line for line in output.splitlines() if not line.startswith(local_uri))
                plan = parse_download_plan(dependency_plan)
                return True, {"size": plan.size + package.stat().st_size, "downloads": plan.downloads + 1,
                              "installs": plan.installs, "upgrades": plan.upgrades}
            command("apt-get", *args, timeout=310)
        status = command("dpkg-query", "-W", "-f=${db:Status-Status}", "ace-os-media")
        return (True, "Ace Media Player installed.") if status == "installed" else (
            False, "Ace Media Player was not fully installed.")
    except subprocess.CalledProcessError as error:
        return False, (error.stderr or error.stdout or "Ace Media could not be installed.").strip()[-600:]
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return False, str(error)
