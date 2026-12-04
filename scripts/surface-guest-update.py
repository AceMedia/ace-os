"""Run the installed updater in the disposable Surface QA guest."""
from getpass import getpass
import json
import os
from pathlib import Path
from subprocess import CalledProcessError, run as run_process
import sys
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

    if mode == ["second-account"]:
        secret = getpass("Disposable account password: ")
        run_process(["/bin/bash", "/opt/ace-os/provision-local-user.sh", "/",
                     "secondqa", "", "password"], input=secret + "\n", text=True, check=True)
        report("ACE QA SECOND ACCOUNT READY")
        return

    if mode == ["media"]:
        # Exercise the installed Store socket as the newly created administrator.
        account = os.environ["SUDO_USER"]
        request = ("import json, sys; sys.path.insert(0, '/opt/ace-os'); "
                   "from desktop.store import request; print(json.dumps(request(sys.argv[1], 'ace-os-media')))")
        def store_request(action):
            return json.loads(release_channel.command(
                "runuser", "-u", account, "--", "/usr/bin/python3", "-c", request, action, timeout=675
            ))

        ok, plan = store_request("preview-media")
        if not ok or plan["size"] <= 0 or plan["installs"] < 1:
            raise RuntimeError(f"Invalid Ace Media download plan: {plan!r}")
        report(f"ACE MEDIA DOWNLOAD PLAN: {plan}")
        ok, details = store_request("install-media")
        if not ok:
            raise RuntimeError(details)
        version = release_channel.command("dpkg-query", "-W", "-f=${Version}", "ace-os-media")
        if version != "0.1.0":
            raise RuntimeError(f"Expected Ace Media 0.1.0, got {version!r}")
        report("ACE-MEDIA-PACKAGE-READY")
        return

    if len(mode) == 2 and mode[0] == "iga-offline":
        expected = mode[1]
        if release_channel.installed_iga() != expected:
            raise RuntimeError(f"Fresh installer did not provision official IGA {expected}")
        report(f"ACE QA OFFLINE IGA VERIFIED: {expected}")
        return

    if len(mode) == 2 and mode[0] == "iga":
        expected = mode[1]
        ok, details = release_channel.check()
        if not ok or details.get("iga_available") != expected or not details.get("iga_installed"):
            raise RuntimeError(f"Signed IGA upgrade unavailable: {details!r}")
        ok, details = release_channel.update_iga(expected)
        if not ok or release_channel.installed_iga() != expected:
            raise RuntimeError(f"Signed IGA upgrade could not be verified: {details!r}")
        release_channel.command("dpkg", "--remove", "ace-iga")
        if release_channel.installed_iga():
            raise RuntimeError("The disposable IGA installation fixture was not removed.")
        ok, details = release_channel.check()
        if not ok or details.get("iga_available") != expected or details.get("iga_installed"):
            raise RuntimeError(f"Signed first-time IGA install unavailable: {details!r}")
        ok, details = release_channel.update_iga(expected)
        if not ok or release_channel.installed_iga() != expected:
            raise RuntimeError(f"Signed first-time IGA install could not be verified: {details!r}")
        report(f"ACE QA IGA UPGRADE VERIFIED: {expected}")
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

