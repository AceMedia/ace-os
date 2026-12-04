"""Run the installed updater in the disposable Surface QA guest."""
import os
from pathlib import Path
from subprocess import CalledProcessError
import sys
import tempfile
from urllib.request import urlopen

ORIGIN = "http://10.0.2.2:8088"
KEYRING = Path("/usr/share/keyrings/ace-qa-preview.gpg")
SOURCE = Path("/etc/ace-os/update-channel.list")
sys.path.insert(0, "/opt/ace-os")


def report(message):
    with open("/dev/ttyS0", "w", encoding="utf-8") as serial:
        print(message, file=serial)


def use_channel(channel):
    with urlopen(f"{ORIGIN}/{channel}/ace-preview-keyring.gpg", timeout=25) as download:
        KEYRING.write_bytes(download.read())
    KEYRING.chmod(0o644)
    SOURCE.write_text(f"deb [signed-by={KEYRING}] {ORIGIN}/{channel}/ preview main\n")


def apply_version(updater, expected):
    ok, details = updater.check()
    if not ok or details.get("available") != expected:
        raise RuntimeError(f"Check for {expected} returned {details!r}")
    ok, details = updater.check(expected)
    if not ok or updater.installed() != expected:
        raise RuntimeError(f"Install of {expected} returned {details!r}")


def run():
    baseline, candidate, *mode = sys.argv[1:]
    from desktop import release_channel

    if mode == ["media"]:
        with tempfile.TemporaryDirectory() as folder:
            previous = Path.cwd()
            try:
                os.chdir(folder)
                release_channel.command("apt-get", *release_channel.APT, "download", "ace-os-media=0.1.0")
                package = next(Path(folder).glob("ace-os-media_*.deb"))
                release_channel.command("apt-get", "-y", "--no-remove", "--no-install-recommends",
                                        "install", str(package), timeout=310)
            finally:
                os.chdir(previous)
        report("ACE-MEDIA-PACKAGE-READY")
        return

    if mode == ["readback"]:
        if release_channel.installed() != candidate:
            raise RuntimeError(f"Expected {candidate} after reboot, got {release_channel.installed()}")
        report(f"ACE QA POST-REBOOT VERIFIED: {candidate}")
        return

    if not mode:
        use_channel("baseline")
        if release_channel.installed(allow_baseline=True) != baseline:
            apply_version(release_channel, baseline)
        if release_channel.installed() != baseline:
            raise RuntimeError(f"Baseline package {baseline} was not installed")
        report(f"ACE QA BASELINE VERIFIED: {baseline}")
        # Reload the updater from the installed baseline before testing the upgrade.
        os.execv(sys.executable, [sys.executable, __file__, baseline, candidate, "upgrade"])

    if mode != ["upgrade"] or release_channel.installed() != baseline:
        raise RuntimeError(f"Expected installed baseline {baseline} before attempting the upgrade")
    use_channel("tampered")
    ok, details = release_channel.check(candidate)
    rejection = str(details).casefold()
    if ok or not any(hint in rejection for hint in ("signature", "badsig", "is not signed")):
        raise RuntimeError(f"Expected a signature failure for the damaged candidate, got {details!r}")
    if release_channel.installed() != baseline:
        raise RuntimeError("The rejected archive changed the installed version")
    report("ACE QA INVALID SIGNATURE REJECTED")
    use_channel("candidate")
    report(f"ACE QA UPDATE: upgrading {baseline} to {candidate}")
    apply_version(release_channel, candidate)
    report("ACE SIGNED UPDATE VERIFIED")


try:
    run()
except CalledProcessError as error:
    report(f"ACE QA stderr: {error.stderr or error.stdout}")
    report(f"ACE QA UPDATE FAILED: {error!r}")
    raise
except Exception as error:
    report(f"ACE QA UPDATE FAILED: {error!r}")
    raise

