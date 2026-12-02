"""Run the installed updater in the disposable Surface QA guest."""
from pathlib import Path
import sys
from urllib.request import urlopen

ORIGIN = "http://10.0.2.2:8088"
sys.path.insert(0, "/opt/ace-os")


def report(message):
    with open("/dev/ttyS0", "w", encoding="utf-8") as serial:
        print(message, file=serial)


try:
    keyring = Path("/usr/share/keyrings/ace-qa-preview.gpg")
    with urlopen(f"{ORIGIN}/ace-preview-keyring.gpg", timeout=25) as download:
        keyring.write_bytes(download.read())
    keyring.chmod(0o644)
    Path("/etc/ace-os/update-channel.list").write_text(
        f"deb [signed-by={keyring}] {ORIGIN}/ preview main\n"
    )

    from desktop import release_channel

    report("ACE QA UPDATE: checking signed preview index")
    checked, details = release_channel.check()
    if not checked or details.get("available") != "0.1.12":
        raise RuntimeError(f"Check returned {details!r}")

    report("ACE QA UPDATE: installing 0.1.12")
    applied, details = release_channel.check("0.1.12")
    if not applied or release_channel.installed() != "0.1.12":
        raise RuntimeError(f"Install returned {details!r}")
    report("ACE SIGNED UPDATE VERIFIED")
except Exception as error:
    report(f"ACE QA UPDATE FAILED: {error!r}")
    raise

