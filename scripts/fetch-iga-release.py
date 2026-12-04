"""Fetch the Linux build from a shared, published IGA desktop release."""
import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

FEED = "https://api.github.com/repos/AceMedia/iga-browser/releases"
RELEASES = "https://github.com/AceMedia/iga-browser/releases"
LINUX = "IGA-linux-x64.tar.gz"
WINDOWS = "IGA-Setup-windows-x64.exe"
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-preview\.(\d+))?")
LIMIT = 500 * 1024**2


def select_release(entries, pinned_tag=None):
    builds = []
    for release in entries:
        tag = release.get("tag_name", "")
        match = TAG.fullmatch(tag)
        if release.get("draft") or not match or (pinned_tag and tag != pinned_tag):
            continue
        assets = {asset["name"]: asset for asset in release.get("assets", [])}
        if not {LINUX, WINDOWS} <= assets.keys():
            continue
        asset = assets[LINUX]
        url = f"{RELEASES}/download/{tag}/{LINUX}"
        digest = asset.get("digest") or ""
        size = asset.get("size")
        if (asset.get("browser_download_url") != url or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest)
                or type(size) is not int or not 0 < size <= LIMIT):
            continue
        major, minor, patch, preview = match.groups()
        rank = (int(major), int(minor), int(patch), preview is None, int(preview or 0))
        builds.append((rank, tag, url, digest.removeprefix("sha256:"), size))
    if not builds:
        raise ValueError("No compatible published IGA release with a verified Linux asset was found.")
    return max(builds)[1:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory for the verified archive and manifest")
    parser.add_argument("--tag", help="Rebuild from a specific published release")
    options = parser.parse_args()
    headers = {"User-Agent": "Ace-OS-image-builder", "Accept": "application/vnd.github+json"}
    token = os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if options.tag and not TAG.fullmatch(options.tag):
        parser.error("Use a published IGA release tag, such as v0.1.0-preview.24.")
    url = f"{FEED}/tags/{options.tag}" if options.tag else f"{FEED}?per_page=30"
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("IGA release metadata exceeded the response limit.")
    entries = json.loads(raw)
    tag, url, digest, size = select_release([entries] if options.tag else entries, options.tag)
    with tempfile.TemporaryDirectory(dir=options.directory) as directory:
        archive = Path(directory) / LINUX
        hasher = hashlib.sha256()
        total = 0
        with urlopen(url, timeout=60) as response, archive.open("wb") as output:
            for block in iter(lambda: response.read(1024**2), b""):
                total += len(block)
                if total > size:
                    raise ValueError("IGA archive exceeded the published size.")
                hasher.update(block)
                output.write(block)
        if total != size or hasher.hexdigest() != digest:
            raise ValueError("IGA archive did not match the published digest and size.")
        manifest = Path(directory) / "iga-release.json"
        manifest.write_text(json.dumps({"tag": tag, "asset": LINUX, "url": url,
                                        "sha256": digest, "size": size}, indent=2) + "\n")
        archive.replace(options.directory / LINUX)
        manifest.replace(options.directory / manifest.name)
    print(f"Verified {tag}: {LINUX} ({size:,} bytes)")


if __name__ == "__main__":
    main()
