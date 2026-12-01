"""The signed Ace desktop archive, isolated from the Debian package sources."""
import os
from pathlib import Path
import re
import subprocess

PACKAGE = "ace-os-desktop"
SOURCE = Path("/etc/ace-os/update-channel.list")
BASELINE = Path("/etc/ace-os/update-baseline-version")
LISTS = Path("/var/lib/ace-os/update-lists")
VERSION = re.compile(r"[0-9][A-Za-z0-9.+:~\-]{0,63}")
APT = ["-o", f"Dir::Etc::sourcelist={SOURCE}", "-o", "Dir::Etc::sourceparts=-",
       "-o", f"Dir::State::lists={LISTS}", "-o", "APT::Update::Error-Mode=any",
       "-o", "Acquire::AllowInsecureRepositories=false", "-o", "Acquire::Check-Valid-Until=true"]


def command(*args, timeout=120):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=True,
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


def check(expected=""):
    if not SOURCE.is_file():
        return False, "This image has no Ace release channel configured."
    try:
        current = installed(allow_baseline=True)
        LISTS.mkdir(parents=True, exist_ok=True)
        command("apt-get", *APT, "update")
        policy = command("apt-cache", *APT, "policy", PACKAGE)
        match = re.search(r"^\s*Candidate:\s*(\S+)", policy, re.MULTILINE)
        candidate = match[1] if match and VERSION.fullmatch(match[1]) else current
        newer = subprocess.run(["dpkg", "--compare-versions", candidate, "gt", current]).returncode == 0
        if not expected:
            return True, {"installed": current, "available": candidate if newer else ""}
        if not newer or expected != candidate:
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
