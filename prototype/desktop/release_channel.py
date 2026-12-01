"""The signed Ace desktop archive, isolated from the Debian package sources."""
import os
from pathlib import Path
import re
import subprocess

PACKAGE = "ace-os-desktop"
SOURCE = Path("/etc/ace-os/update-channel.list")
LISTS = Path("/var/lib/ace-os/update-lists")
VERSION = re.compile(r"[0-9][A-Za-z0-9.+:~\-]{0,63}")
APT = ["-o", f"Dir::Etc::sourcelist={SOURCE}", "-o", "Dir::Etc::sourceparts=-",
       "-o", f"Dir::State::lists={LISTS}", "-o", "APT::Update::Error-Mode=any",
       "-o", "Acquire::AllowInsecureRepositories=false", "-o", "Acquire::Check-Valid-Until=true"]


def command(*args, timeout=120):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=True,
                          env={**os.environ, "LC_ALL": "C", "DEBIAN_FRONTEND": "noninteractive"}).stdout


def installed():
    status = command("dpkg-query", "-W", "-f=\x24{db:Status-Status} \x24{Version}", PACKAGE).split()
    if len(status) != 2 or status[0] != "installed" or not VERSION.fullmatch(status[1]):
        raise ValueError("The Ace desktop update package needs to be installed first.")
    return status[1]


def check(expected=""):
    if not SOURCE.is_file():
        return False, "This image has no Ace release channel configured."
    try:
        current = installed()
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
