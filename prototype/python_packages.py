#!/usr/bin/env python3
"""Install project Python packages using PyPI and optional piwheels."""
import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys


def piwheels_eligible():
    try:
        release = platform.freedesktop_os_release()
        arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return False
    abi = {"bookworm": (3, 11), "trixie": (3, 13)}
    return (arch == "armhf" and Path("/etc/rpi-issue").is_file()
            and abi.get(release.get("VERSION_CODENAME")) == sys.version_info[:2])


def install(packages, use_piwheels):
    if sys.prefix == sys.base_prefix:
        raise SystemExit("Run this command inside a Python virtual environment.")
    if use_piwheels and not piwheels_eligible():
        raise SystemExit("piwheels requires a supported 32-bit Raspberry Pi OS and Python ABI.")
    command = [sys.executable, "-m", "pip", "--isolated", "install",
               "--index-url", "https://pypi.org/simple"]
    if use_piwheels:
        command += ["--extra-index-url", "https://www.piwheels.org/simple", "--only-binary=:all:"]
    # Host pip config must not opt in to additional indexes for this environment.
    os.execve(sys.executable, command + ["--"] + packages,
              {**os.environ, "PIP_CONFIG_FILE": os.devnull})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--piwheels", action="store_true")
    parser.add_argument("packages", nargs="+")
    args = parser.parse_args()
    install(args.packages, args.piwheels)



if __name__ == "__main__":
    main()
