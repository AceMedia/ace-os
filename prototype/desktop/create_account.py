"""Create one local account after an administrator authenticates through sudo."""
import getpass
import grp
import os
import re
import subprocess
import sys


def create(login, role):
    if os.geteuid() != 0 or role not in {"standard", "administrator"} or not re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", login):
        raise ValueError("Invalid account request.")
    for db in ("passwd", "group"):
        if subprocess.run(["/usr/bin/getent", db, login], stdout=subprocess.DEVNULL).returncode != 2:
            raise ValueError("This username is already in use or could not be checked.")
    groups = []
    for group in ("netdev", "sudo"):
        if group == "sudo" and role != "administrator":
            continue
        try:
            grp.getgrnam(group)
        except KeyError:
            if group == "sudo":
                raise ValueError("The administrator group is unavailable.")
        else:
            groups.append(group)
    print(f"Creating {role} account {login}.")
    secret = getpass.getpass("New user's password: ")
    if not secret or any(c in secret for c in (":", "\r", "\n")) or secret != getpass.getpass("Confirm password: "):
        raise ValueError("The passwords must match and cannot be empty or contain a colon.")
    subprocess.run(["/bin/bash", "/opt/ace-os/provision-local-user.sh", "/", login, ",".join(groups),
                    "password"], input=secret+"\n", text=True, check=True)
    print(f"{login} can now sign in.")


if __name__ == "__main__":
    try:
        create(*sys.argv[1:])
    except (ValueError, OSError, EOFError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
        if sys.stdin.isatty():
            input("Press Enter to close.")
        sys.exit(1)
