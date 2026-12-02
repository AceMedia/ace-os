#!/usr/bin/env python3
"""Verify an Ace USB image or copy it to a mounted Flipper Zero microSD."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

IMAGE_NAME = "Ace-AIO-OS.img"
BLOCK_SIZE = 4 * 1024 * 1024


def sha256(path):
    if not path.is_file():
        raise ValueError(f"Expected a regular image file: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(BLOCK_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(path, expected):
    actual = sha256(path)
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}\nExpected {expected}\nRead     {actual}")


def copy_to_card(source, root, expected, replace):
    if not root.is_dir():
        raise ValueError(f"Choose an existing mounted card directory: {root}")
    root = root.resolve()
    folder = root / "apps_data" / "mass_storage"
    if folder.resolve() != folder:
        raise ValueError(f"Image directory redirects to another location: {folder}")
    target = folder / IMAGE_NAME
    if target.resolve() != target:
        raise ValueError(f"Image path redirects to another location: {target}")
    print(f"Checking source {source}", flush=True)
    verify(source, expected)
    if target.exists():
        if sha256(target) == expected:
            print(f"Already verified {target}")
            return
        if not replace:
            raise ValueError(f"{target} differs. Use --replace to replace that image.")
    folder.mkdir(parents=True, exist_ok=True)
    size = source.stat().st_size
    if size == 0:
        raise ValueError("The image is empty.")
    if shutil.disk_usage(folder).free < size:
        raise ValueError(f"The card needs {size:,} free bytes for the verified copy.")

    print(f"Copying {size:,} bytes to {target}", flush=True)
    staged = None
    reserved = False
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".ace-", suffix=".part",
                                         delete=False) as output:
            staged = Path(output.name)
            with source.open("rb") as stream:
                shutil.copyfileobj(stream, output, BLOCK_SIZE)
            output.flush()
            os.fsync(output.fileno())
        print("Reading back the copied bytes", flush=True)
        verify(staged, expected)
        if not replace:
            # FAT has no hard links. Reserve the name exclusively before the rename.
            with target.open("xb"):
                reserved = True
        staged.replace(target)
        reserved = False
    finally:
        if reserved:
            target.unlink(missing_ok=True)
        if staged is not None:
            staged.unlink(missing_ok=True)
    print(f"Verified {target}\nSHA-256 {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify", help="Hash an image or a qFlipper download")
    copy = commands.add_parser("copy", help="Copy a verified image to a mounted card")
    for command in (check, copy):
        command.add_argument("image", type=Path)
        digest = command.add_mutually_exclusive_group(required=True)
        digest.add_argument("--sha256", help="Expected 64-character SHA-256")
        digest.add_argument("--checksum", type=Path, help="Single-entry SHA-256 sidecar")
    copy.add_argument("--card", type=Path, required=True, help="Mounted card root directory")
    copy.add_argument("--replace", action="store_true", help="Replace a differing Ace-AIO-OS.img")
    args = parser.parse_args()
    try:
        if args.checksum:
            value = args.checksum.read_text(encoding="utf-8-sig").strip()
            match = re.fullmatch(r"([\da-fA-F]{64})(?:[ \t]+\*?[^\r\n]+)?", value, re.ASCII)
        else:
            match = re.fullmatch(r"([\da-fA-F]{64})", args.sha256, re.ASCII)
        if not match:
            raise ValueError("Supply one SHA-256 digest or a single-entry checksum file.")
        expected = match[1].lower()
        if args.command == "copy":
            copy_to_card(args.image, args.card, expected, args.replace)
        else:
            verify(args.image, expected)
            print(f"Verified {args.image}\nSHA-256 {expected}")
        return 0
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
