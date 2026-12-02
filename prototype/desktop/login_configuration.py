"""Administrator control for the local greeter's account list."""
import configparser
import os
from pathlib import Path
import sys
import tempfile

CONFIG = Path("/etc/lightdm/lightdm.conf.d/60-ace-account-list.conf")
MODES = {"manual": "true", "list": "false"}


def read_mode():
    config = configparser.ConfigParser()
    try:
        config.read(CONFIG)
        hidden = config.getboolean("Seat:*", "greeter-hide-users", fallback=True)
    except (OSError, ValueError, configparser.Error):
        return "manual"
    return "manual" if hidden else "list"


def set_mode(mode):
    if os.geteuid() != 0 or mode not in MODES:
        raise ValueError("An administrator must choose a valid sign-in mode.")
    if not CONFIG.parent.is_dir():
        raise ValueError("LightDM sign-in configuration is unavailable.")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG.parent, delete=False) as stream:
        try:
            stream.write("[Seat:*]\ngreeter-show-manual-login=true\n"
                         f"greeter-hide-users={MODES[mode]}\n")
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.replace(stream.name, CONFIG)
        finally:
            Path(stream.name).unlink(missing_ok=True)


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("Choose a sign-in mode.")
        set_mode(sys.argv[1])
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)

