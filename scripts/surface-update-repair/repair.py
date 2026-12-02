"""One-time graphical repair for the original Ace Surface installer."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = r'''
import fcntl, hashlib, os, subprocess, sys, tempfile
from pathlib import Path

old = "0c5f6fc68396c7a528796c6455e15c1b03a0dabbfedad8047eb56e62ba9572cd"
fixed = "74b9771639f6da31664683222a41b4d9b45a672f396e7816bfe64dfa4dc8db17"
target = Path("/opt/ace-os/desktop/store_backend.py")
if not Path("/etc/ace-os/installed").is_file():
    sys.exit("Open this repair on the installed Ace OS desktop.")
source = Path(sys.argv[1])
data = (source / "store_backend.py").read_bytes()
signature = (source / "store_backend.sig").read_bytes()
with tempfile.TemporaryDirectory() as folder:
    payload = Path(folder) / "broker"
    sig = Path(folder) / "signature"
    payload.write_bytes(data)
    sig.write_bytes(signature)
    subprocess.run(["/usr/bin/gpgv", "--keyring", "/usr/share/keyrings/ace-os-archive.gpg",
                    str(sig), str(payload)], check=True)
if hashlib.sha256(data).hexdigest() != fixed:
    sys.exit("The signed file does not match this repair.")
with open("/var/lib/dpkg/lock-frontend", "a") as dpkg, open("/run/ace-store.lock", "a") as broker:
    fcntl.lockf(dpkg, fcntl.LOCK_EX | fcntl.LOCK_NB)
    fcntl.flock(broker, fcntl.LOCK_EX | fcntl.LOCK_NB)
    current = hashlib.sha256(target.read_bytes()).hexdigest()
    if current == fixed:
        sys.exit(0)
    if current != old or target.is_symlink():
        sys.exit("This installation uses a different package service. Its files have been preserved.")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.fchmod(tmp.fileno(), 0o644)
            os.fsync(tmp.fileno())
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
'''


def dialog(*args):
    return ["/usr/bin/zenity", "--title=Repair Ace Updates", *args]


def main():
    folder = Path(__file__).resolve().parent
    prompt = subprocess.Popen(dialog("--password"), stdout=subprocess.PIPE)
    # The password goes directly from the local graphical prompt to sudo.
    result = subprocess.run(["/usr/bin/sudo", "-S", "-k", "-p", "", "--", "/usr/bin/python3", "-I", "-c", ROOT, str(folder)],
                            stdin=prompt.stdout, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                            env={**os.environ, "LC_ALL": "C"})
    prompt.stdout.close()
    if prompt.wait() != 0:
        return
    if result.returncode:
        detail = result.stderr.strip().splitlines()
        subprocess.run(dialog("--error", "--no-markup", "--text=" + (detail[-1] if detail else "Repair did not complete.")))
    else:
        subprocess.run(dialog("--info", "--text=Return to the open Ace Updates window. Choose Check Ace channel, then Install Ace update."))


if __name__ == "__main__":
    main()
