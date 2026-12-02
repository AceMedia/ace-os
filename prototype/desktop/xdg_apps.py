"""Discover graphical apps through their freedesktop desktop entries."""
from functools import lru_cache
import configparser
import os
import shutil
from pathlib import Path


@lru_cache(maxsize=512)
def read_entry(path, fingerprint):
    """Parse one version of a desktop file. The caller supplies its identity."""
    config = configparser.ConfigParser(interpolation=None, strict=False)
    with path.open(encoding="utf-8") as stream:
        config.read_file(stream)
    return config["Desktop Entry"]


def applications():
    if not shutil.which("gio"):
        return
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    data = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    desktops = set(filter(None, os.environ.get("XDG_CURRENT_DESKTOP", "").split(":"))) | {"Ace"}
    seen = set()
    for folder in (home, *(Path(item) for item in data.split(":") if item)):
        directory = folder / "applications"
        for path in sorted(directory.rglob("*.desktop")):
            desktop_id = "-".join(path.relative_to(directory).parts)
            if desktop_id in seen:
                continue
            seen.add(desktop_id)
            try:
                stats = path.stat()
                fingerprint = (stats.st_dev, stats.st_ino, stats.st_size, stats.st_mtime_ns, stats.st_ctime_ns)
                entry = read_entry(path, fingerprint)
                if entry.get("Type") != "Application" or not entry.get("Exec"):
                    continue
                if any(entry.getboolean(field, False) for field in ("Hidden", "NoDisplay", "Terminal")):
                    continue
                if entry.get("OnlyShowIn") and not desktops.intersection(entry["OnlyShowIn"].split(";")):
                    continue
                if desktops.intersection(entry.get("NotShowIn", "").split(";")):
                    continue
                if entry.get("TryExec") and not shutil.which(entry["TryExec"]):
                    continue
                name = entry["Name"].strip()
            except (OSError, UnicodeError, ValueError, KeyError, configparser.Error):
                continue
            if name:
                yield name, entry.get("Comment", "").strip() or "Installed application", ("gio", "launch", str(path))
