#!/usr/bin/env python3
"""Verify an Ace USB image or copy it to a mounted Flipper Zero microSD."""
import argparse
import json
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import urllib.request

IMAGE_NAME = "Ace-AIO-OS.img"
BLOCK_SIZE = 4 * 1024 * 1024
IMAGE_PATH = Path("apps_data/mass_storage") / IMAGE_NAME
APP_PATH = Path("apps/USB/mass_storage.fap")
CATALOGUE = "https://catalog.flipperzero.one/api/v0/1/application/version/6a80876c63013e0edb1e728c/build/f7/"
# Digests of the four official F7 builds of Mass Storage 1.5.
APP_DIGESTS = {
    "79.2": "75019b60a5db0ef2f25ef46740d0a137a56955faa33f66f9a51e5edc67589482",
    "86.0": "f63d2c908247f410c117d26dd5ddc2e0e06189dccb5fd8f10fdf2946d9844cb0",
    "87.1": "4ba4410126be8f017841d971892db59fb110218f9ac8bd8f54fb655106fe4870",
    "88.2": "8be3f385e2ad6cbde7b5921a8e40cccd7e803fd4f775fc7d31f4802981e68dc3",
}


def transfer_blocks(stream, total, description):
    """Report real completed bytes, including when the destination is slow."""
    started = last_report = time.monotonic()
    done = 0
    for block in iter(lambda: stream.read(BLOCK_SIZE), b""):
        yield block
        done += len(block)
        now = time.monotonic()
        if now - last_report >= 2 or (done == total and total >= BLOCK_SIZE):
            rate = done / max(now - started, .001)
            remaining = max(0, total - done)
            print(f"{description}  {done:,}/{total:,} bytes  {done * 100 // max(total, 1)}%  "
                  f"{rate / 1024**2:.1f} MiB/s  {remaining / rate:.0f}s remaining",
                  file=sys.stderr, flush=True)
            last_report = now


def sha256(path):
    if not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in transfer_blocks(stream, path.stat().st_size, "Checking"):
            digest.update(block)
    return digest.hexdigest()


def verify(path, expected):
    actual = sha256(path)
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}\nExpected {expected}\nRead     {actual}")


def card_file(root, relative):
    if not root.is_dir():
        raise ValueError(f"Choose an existing mounted card directory: {root}")
    root = root.resolve()
    target = root / relative
    if target.resolve() != target:
        raise ValueError(f"Card path redirects to another location: {target}")
    return target


def copy_to_card(source, root, expected, replace, relative=IMAGE_PATH):
    target = card_file(root, relative)
    folder = target.parent
    print(f"Checking source {source}", flush=True)
    verify(source, expected)
    if target.exists():
        if sha256(target) == expected:
            print(f"Already verified {target}")
            return
        if not replace:
            raise ValueError(f"{target} differs. Use --replace to replace that file.")
    folder.mkdir(parents=True, exist_ok=True)
    size = source.stat().st_size
    if size == 0:
        raise ValueError("The source file is empty.")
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
                for block in transfer_blocks(stream, size, "Copying"):
                    output.write(block)
            output.flush()
            os.fsync(output.fileno())
        print("Reading back the destination", flush=True)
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


def install_app(card, api, local, replace):
    expected = APP_DIGESTS[api]
    target = card_file(card, APP_PATH)
    if local is not None:
        copy_to_card(local, card, expected, replace, APP_PATH)
        return
    if target.is_file() and sha256(target) == expected:
        print(f"Mass Storage for API {api} is already verified.")
        return
    with tempfile.TemporaryDirectory() as scratch:
        source = Path(scratch) / APP_PATH.name
        with urllib.request.urlopen(CATALOGUE + api, timeout=30) as response:
            data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError("Unexpected download size for the Mass Storage app.")
        source.write_bytes(data)
        copy_to_card(source, card, expected, replace, APP_PATH)


def audit(card, expected, api):
    from flipper_media import inspect_image

    checks = (("Disk layout", IMAGE_PATH, inspect_image),
              ("Image SHA-256", IMAGE_PATH, lambda path: verify(path, expected)),
              (f"Mass Storage F7 API {api}", APP_PATH, lambda path: verify(path, APP_DIGESTS[api])))
    failures = 0
    for label, relative, check in checks:
        try:
            check(card_file(card, relative))
        except (OSError, ValueError) as error:
            failures += 1
            print(f"FAIL  {label}  {error}", file=sys.stderr)
        else:
            print(f"PASS  {label}")
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify", help="Hash an image or a qFlipper download")
    copy = commands.add_parser("copy", help="Copy a verified image to a mounted card")
    usb = commands.add_parser("send-usb", help="Send a verified boot image via the Flipper storage CLI")
    usb.add_argument("--port", help="Serial port of the Flipper Zero (defaults to unique USB detection)")
    inspect = commands.add_parser("inspect", help="Check a disk image's partitions and x64 EFI loader")
    inspect.add_argument("image", type=Path)
    app = commands.add_parser("install-app", help="Stage the official Mass Storage app for a firmware API")
    audit_cmd = commands.add_parser("audit", help="Check a staged or mounted card before boot")
    for command in (check, copy, usb):
        command.add_argument("image", type=Path)
    for command in (check, copy, usb, audit_cmd):
        digest = command.add_mutually_exclusive_group(required=True)
        digest.add_argument("--sha256", help="Expected 64-character SHA-256")
        digest.add_argument("--checksum", type=Path, help="Single-entry SHA-256 sidecar")
    copy.add_argument("--card", type=Path, required=True, help="Mounted card root directory")
    copy.add_argument("--replace", action="store_true", help="Replace a differing Ace-AIO-OS.img")
    for command in (app, audit_cmd):
        command.add_argument("--card", type=Path, required=True)
        command.add_argument("--api", choices=APP_DIGESTS, required=True, help="Flipper F7 firmware API")
    app.add_argument("--from-file", type=Path, help="Use an offline copy of the official app")
    app.add_argument("--replace", action="store_true", help="Replace an existing different app")
    args = parser.parse_args()
    try:
        if args.command == "inspect":
            from flipper_media import inspect_image
            print(json.dumps(inspect_image(args.image), indent=2))
            return 0
        if args.command == "install-app":
            install_app(args.card, args.api, args.from_file, args.replace)
            return 0
        if args.checksum:
            value = args.checksum.read_text(encoding="utf-8-sig").strip()
            match = re.fullmatch(r"([\da-fA-F]{64})(?:[ \t]+\*?[^\r\n]+)?", value, re.ASCII)
        else:
            match = re.fullmatch(r"([\da-fA-F]{64})", args.sha256, re.ASCII)
        if not match:
            raise ValueError("Supply one SHA-256 digest or a single-entry checksum file.")
        expected = match[1].lower()
        if args.command == "audit":
            return audit(args.card, expected, args.api)
        if args.command == "send-usb":
            from flipper_media import inspect_image
            from flipper_usb import connect, send_image
            report = inspect_image(args.image)
            verify(args.image, expected)
            with connect(args.port) as device:
                send_image(device, args.image, report["size_bytes"], expected)
            return 0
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
