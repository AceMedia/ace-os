"""Read download sizes and artwork from locally authenticated APT indexes."""
from dataclasses import dataclass
from functools import lru_cache
import gzip
import os
from pathlib import Path
import re
import shlex
import subprocess
from .catalogue import PACKAGE_NAME
import tarfile
from urllib.parse import urlsplit


@dataclass(frozen=True)
class App:
    name: str = ""
    icon: bytes = b""
    size: int | None = None
    source: str = ""


def download_sizes(keys):
    result = subprocess.run(["apt-cache", "--no-all-versions", "show", "--", *keys],
                            capture_output=True, text=True, timeout=15, check=False)
    sizes = {}
    for record in result.stdout.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in record.splitlines()
                      if line and not line[0].isspace() and ": " in line)
        size = fields.get("Size", "")
        if size.isdecimal() and fields.get("Package") in keys:
            sizes.setdefault(fields["Package"], int(size))
    return sizes


def apt_sources(keys):
    result = subprocess.run(["apt-cache", "policy", "--", *keys], capture_output=True,
                            text=True, timeout=15, check=False, env={**os.environ, "LC_ALL": "C"})
    found = {}
    key = candidate = version = None
    for line in result.stdout.splitlines():
        if line and not line[0].isspace():
            key = line.removesuffix(":")
            candidate = version = None
        if key not in keys or key in found:
            continue
        fields = line.strip().removeprefix("***").split()
        if fields[:1] == ["Candidate:"] and len(fields) == 2:
            candidate = fields[1]
        elif len(fields) == 2 and fields[1].lstrip("-").isdigit():
            version = fields[0]
        elif candidate and version == candidate and len(fields) >= 3 and fields[0].lstrip("-").isdigit():
            try:
                uri = urlsplit(fields[1])
                if uri.hostname:
                    found[key] = f"{uri.hostname} · {fields[2]}"
                elif uri.scheme in {"file", "cdrom"}:
                    found[key] = f"Local APT media · {fields[2]}"
            except ValueError:
                continue
    return found


def localised_text(field):
    value = field.get("C") if isinstance(field, dict) else ""
    return value if isinstance(value, str) else ""


@lru_cache(maxsize=4)
def components(path, modified):
    import yaml

    apps = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
            for component in yaml.load_all(stream, Loader=loader):
                if not isinstance(component, dict) or component.get("Type") != "desktop-application":
                    continue
                key = component.get("Package")
                if not isinstance(key, str) or not PACKAGE_NAME.fullmatch(key):
                    continue
                variants = component.get("Icon")
                cached = variants.get("cached") if isinstance(variants, dict) else None
                if not isinstance(cached, list):
                    cached = []
                icon = next((entry["name"] for entry in cached if isinstance(entry, dict)
                             and entry.get("width") == 48 and isinstance(entry.get("name"), str)), "")
                categories = component.get("Categories")
                categories = (tuple(value for value in categories if isinstance(value, str))
                              if isinstance(categories, list) else ())
                apps.setdefault(key, (localised_text(component.get("Name")), icon, categories,
                                      localised_text(component.get("Summary"))))
    except (yaml.YAMLError, OSError, EOFError, UnicodeError):
        # Keep any complete records from a catalogue being replaced or damaged.
        pass
    return apps


def appstream_indexes(lists):
    for path in sorted(lists.glob("*_dep11_Components-*.yml.gz")):
        try:
            yield path, components(path, path.stat().st_mtime_ns)
        except ImportError:
            return
        except OSError:
            continue


@lru_cache(maxsize=4)
def artwork(path, modified):
    with tarfile.open(path, "r|gz") as archive:
        return {member.name.removeprefix("./"): archive.extractfile(member).read()
                for member in archive
                if member.isfile() and member.name.endswith(".png") and member.size <= 128 * 1024}


def app_details(keys, lists=Path("/var/lib/apt/lists")):
    keys = set(keys)
    if not keys:
        return {}
    sizes = download_sizes(sorted(keys))
    sources = apt_sources(sorted(keys))
    result = {}
    for path, indexed in appstream_indexes(lists):
        matching = (keys & indexed.keys()) - result.keys()
        if not matching:
            continue
        archive = path.with_name(path.name.split("_Components-", 1)[0] + "_icons-48x48.tar.gz")
        try:
            icons = artwork(archive, archive.stat().st_mtime_ns)
        except (OSError, EOFError, tarfile.TarError):
            icons = {}
        for key in matching:
            name, icon, _, _ = indexed[key]
            result[key] = App(name, icons.get(icon, b""), sizes.get(key), sources.get(key, ""))
    return {key: result.get(key, App(size=sizes.get(key), source=sources.get(key, ""))) for key in keys}


def size_label(size):
    if size is None:
        return "Download size unavailable"
    if size < 1024:
        return f"{size} B package"
    if size < 1024 ** 2:
        return f"{size / 1024:.0f} KiB package"
    return f"{size / 1024 ** 2:.1f} MiB package"


BROWSE = {
    "Accessories": ("Utility",), "Creativity": ("Graphics", "AudioVideo"),
    "Development": ("Development",), "Education": ("Education", "Science"),
    "Games": ("Game",), "Internet": ("Network",), "Office": ("Office",),
    "System": ("System", "Settings"),
}


def browse_apps(category, text="", lists=Path("/var/lib/apt/lists")):
    matches = {}
    terms = text.casefold().split()
    for _, indexed in appstream_indexes(lists):
        for key, (name, _, categories, summary) in indexed.items():
            haystack = f"{key} {name} {summary}".casefold()
            if set(BROWSE[category]).intersection(categories) and all(term in haystack for term in terms):
                matches.setdefault(key, summary)
    return sorted(matches.items())[:80]


@dataclass(frozen=True)
class DownloadPlan:
    size: int
    downloads: int
    installs: int
    upgrades: int


def parse_download_plan(output):
    summary = re.search(r"(?m)^(\d+) upgraded, (\d+) newly installed, 0 to remove,? and \d+ not upgraded\.$",
                        output)
    if summary is None:
        raise ValueError("APT did not report a usable installation plan.")
    upgrades, installs = map(int, summary.groups())
    sizes = []
    for line in output.splitlines():
        if not line.startswith("'"):
            continue
        fields = shlex.split(line)
        if len(fields) < 3 or not fields[2].isascii() or not fields[2].isdecimal():
            raise ValueError("APT did not report a usable download size.")
        sizes.append(int(fields[2]))
    return DownloadPlan(sum(sizes), len(sizes), installs, upgrades)


class CatalogueMissing(ValueError):
    """A package is absent from the current local APT indexes."""


def download_plan(key):
    if not PACKAGE_NAME.fullmatch(key):
        raise ValueError("Invalid package name.")
    arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True, timeout=5).strip()
    result = subprocess.run(
        ["apt-get", "-o", "Debug::NoLocking=true", "--print-uris", "--download-only",
         "-y", "--no-remove", "--no-install-recommends", "install", "--", f"{key}:{arch}"],
        capture_output=True, text=True, timeout=25, env={**os.environ, "LC_ALL": "C"},
    )
    if result.returncode:
        messages = (result.stderr.strip() or result.stdout.strip()).splitlines()
        if any("Unable to locate package" in line or "has no installation candidate" in line
               for line in messages):
            raise CatalogueMissing(messages[-1])
        raise ValueError(messages[-1] if messages else "APT could not plan this installation.")
    return parse_download_plan(result.stdout)


def installed_apps(keys, text="", lists=Path("/var/lib/apt/lists"), limit=80):
    """List installed graphical applications recorded in the local catalogue."""
    terms = text.casefold().split()
    found = {}
    for _, index in appstream_indexes(lists):
        for key in keys & index.keys():
            name, _, _, summary = index[key]
            haystack = f"{key} {name} {summary}".casefold()
            if key not in found and all(term in haystack for term in terms):
                found[key] = summary
    return sorted(found.items())[:limit]
