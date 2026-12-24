# SPDX-License-Identifier: GPL-3.0-or-later
"""Compose verified, x86-64 UEFI Ace media into a new regular disk image."""
import argparse
import contextlib
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import tempfile
import uuid
import zlib

from flipper_media import ESP, SECTOR, inspect_image

ENTRIES = ("mini", "full", "light", "persistent", "installer", "recovery", "diagnostics")
PRESETS = {
    "lite": ("light",),"mini": ("mini",), "full": ("full", "light", "persistent", "installer"),
           "recovery": ("recovery", "diagnostics"), "everything": ENTRIES}
HARDWARE = ("auto", "pc-intel", "pc-amd", "pc-nvidia", "surface-x64", "steam-deck", "intel-mac")
TITLES = {"full": "Live - full desktop", "light": "Live - lightweight launcher",
          "persistent": "Live - persistent desktop", "installer": "Install Ace OS to a drive",
          "recovery": "Recovery - back up Windows files", "diagnostics": "System diagnostics (read-only)"}
MIB = 1 << 20
OFFSET = MIB


@dataclass
class Asset:
    size: int
    open: object


def in_memory(data):
    return Asset(len(data), lambda: io.BytesIO(data))


def checked_source(stack, path, expected, notify, label):
    if path is None or not re.fullmatch("[0-9a-fA-F]{64}", expected or ""):
        raise ValueError(f"{label} requires a release file and its expected SHA-256.")
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"{label} must be a regular file.")
    f = stack.enter_context(path.open("rb"))
    identity = os.fstat(f.fileno())
    actual = hash_stream(f, identity.st_size, notify, f"Verify {label}")
    if actual != expected.lower():
        raise ValueError(f"{label} SHA-256 does not match the chosen release.")
    f.seek(0)
    return f, identity


def unchanged(stream, identity):
    now = os.fstat(stream.fileno())
    if now.st_size != identity.st_size or now.st_mtime_ns != identity.st_mtime_ns:
        raise ValueError("A source image changed during composition.")


def hash_stream(stream, size, notify, label, dest=None):
    digest = hashlib.sha256()
    done = 0
    while block := stream.read(4 * MIB):
        digest.update(block)
        if dest is not None:
            dest.write(block)
        done += len(block)
        notify(label, done, size)
    if done != size:
        raise ValueError(f"{label} has an unexpected byte count.")
    return digest.hexdigest()


def fat_path(path):
    parts = path.split("/")
    bad = '<>:"\\|?*'
    if (not path.startswith("/") or any(not p or p in (".", "..") or p.endswith((" ", ".")) or
            any(ord(c) < 32 or c in bad for c in p) for p in parts[1:])):
        raise ValueError(f"Source path cannot be represented on FAT: {path}")
    return path


def pick_entry(config, title):
    # Extract only the release's Linux and initrd lines. Do not evaluate GRUB.
    match = re.search(r"^\s*menuentry\s+(['\"])" + re.escape(title) +
                      r"\1[^\n]*\{\s*\n\s*linux\s+(?P<kernel>/\S+)\s+(?P<args>[^\n]+)\n"
                      r"\s*initrd\s+(?P<initrd>/\S+)\s*\n\s*}", config, re.M)
    if not match:
        raise ValueError(f"The verified source has no supported entry named {title!r}.")
    kernel, initrd = fat_path(match['kernel']), fat_path(match['initrd'])
    args = [v for v in match['args'].split() if v != 'findiso=${iso_path}']
    if "boot=live" not in args or any(not re.fullmatch(r'[a-zA-Z0-9+.,_=/:-]+', v) for v in args):
        raise ValueError(f"Unsupported live boot arguments in {title}.")
    return kernel, initrd, args


def read_text(asset):
    if asset.size > MIB:
        raise ValueError("Unexpectedly large GRUB configuration.")
    with asset.open() as f:
        return f.read().decode("utf-8")


def gpt_headers(path, part_size):
    first = OFFSET // SECTOR
    last = first + part_size // SECTOR - 1
    backup = last + 33
    disk_id = uuid.uuid4().bytes_le
    names = "Ace Boot Studio".encode("utf-16-le")
    table = bytearray(128 * 128)
    struct.pack_into("<16s16sQQQ72s", table, 0, uuid.UUID(ESP).bytes_le,
                     uuid.uuid4().bytes_le, first, last, 0, names)
    def header(current, other, table_lba):
        h = bytearray(SECTOR)
        struct.pack_into("<8sIIIIQQQQ16sQIII", h, 0, b"EFI PART", 65536, 92, 0, 0,
                         current, other, 34, last, disk_id, table_lba, 128, 128, zlib.crc32(table))
        struct.pack_into("<I", h, 16, zlib.crc32(h[:92]))
        return h
    mbr = bytearray(SECTOR)
    struct.pack_into("<B3sB3sII", mbr, 446, 0, b'\x00\x02\x00', 238, b'\xff'*3, 1, backup)
    mbr[510:] = b'\x55\xaa'
    with path.open("r+b") as f:
        f.seek(0); f.write(mbr); f.write(header(1, backup, 2)); f.write(table)
        f.seek((last+1)*SECTOR); f.write(table); f.write(header(backup, 1, last+1))
        f.flush(); os.fsync(f.fileno())


def compose(output, entries, *, full_iso=None, full_sha256=None, mini_image=None,
            mini_sha256=None, hardware="auto", progress=None):
    """Create .img, .img.sha256 and .img.json. Progress receives (stage, bytes, total)."""
    import pycdlib
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS, PyFatBytesIOFS

    notify = progress or (lambda stage, done, total: None)
    entries = tuple(dict.fromkeys(entries))
    if not entries or any(e not in ENTRIES for e in entries) or hardware not in HARDWARE:
        raise ValueError("Choose supported x86-64 entries and a matching hardware preference.")
    out = Path(output).absolute()
    if out.suffix.lower() != ".img" or not out.parent.is_dir():
        raise ValueError("Choose a new .img file in an existing directory.")
    outputs = [out, Path(str(out)+".sha256"), Path(str(out)+".json")]
    if any(os.path.lexists(p) for p in outputs):
        raise FileExistsError("An image or receipt already exists at the destination.")
    with contextlib.ExitStack() as stack:
        assets = {}
        selected = {}
        sources = {}
        opened_sources = []
        def add(path, asset):
            fat_path(path)
            if asset.size >= 1 << 32:
                raise ValueError(f"{path} exceeds the FAT file limit.")
            if path.casefold() in assets:
                raise ValueError(f"Case-insensitive name collision at {path}.")
            assets[path.casefold()] = (path, asset)

        offline = [entry for entry in entries if entry != "mini"]
        if offline:
            stream, identity = checked_source(stack, full_iso, full_sha256, notify, "offline ISO")
            opened_sources.append((stream, identity))
            sources["full"] = full_sha256.lower()
            iso = pycdlib.PyCdlib()
            iso.open_fp(stream)
            stack.callback(iso.close)
            def iso_asset(name):
                size = iso.get_record(rr_path=name).data_length
                return Asset(size, lambda: iso.open_file_from_iso(rr_path=name))
            cfg = read_text(iso_asset("/boot/grub/grub.cfg"))
            for entry in offline:
                title = TITLES[entry]
                if entry == "installer" and title not in cfg:
                    title = "Install to a drive (VM test)"
                kernel, initrd, args = pick_entry(cfg, title)
                selected[entry] = [(title, kernel, initrd, args)]
                for name in (kernel, initrd):
                    if name.casefold() not in assets: add(name, iso_asset(name))
            for name in ("/live/filesystem.squashfs", "/live/filesystem.packages", "/.disk/info",
                         "/boot/grub/config.cfg", "/boot/grub/theme.cfg", "/boot/grub/ace-theme.txt",
                         "/boot/grub/ace.pf2", "/boot/grub/ace.png", "/boot/grub/unicode.pf2"):
                add(name, iso_asset(name))
            for name in ("bootx64.efi", "grubx64.efi"):
                add("/EFI/BOOT/"+name.upper(), iso_asset("/EFI/boot/"+name))
            # Recent media embed the installer assets inside the live root.
            if "installer" in entries and any(item.file_identifier().upper() == b"INSTALL"
                                               for item in iso.list_children(rr_path="/")):
                for root, _, files in iso.walk(rr_path="/install"):
                    for filename in files:
                        name = str(PurePosixPath(root)/filename)
                        add(name, iso_asset(name))
        if "mini" in entries:
            stream, identity = checked_source(stack, mini_image, mini_sha256, notify, "network image")
            opened_sources.append((stream, identity))
            sources["mini"] = mini_sha256.lower()
            meta = inspect_image(Path(mini_image))
            esp = next(p for p in meta["partitions"] if p["number"] == meta["esp_partition"])
            mini = stack.enter_context(PyFatBytesIOFS(stream, offset=esp["first_lba"]*SECTOR))
            def mini_asset(name):
                actual = "/"
                for component in PurePosixPath(name).parts[1:]:
                    found = [n for n in mini.listdir(actual) if n.casefold() == component.casefold()]
                    if len(found) != 1:
                        raise ValueError(f"Missing or ambiguous FAT path {name}.")
                    actual = str(PurePosixPath(actual) / found[0])
                return Asset(mini.getsize(actual), lambda: mini.openbin(actual, "r"))
            netcfg = read_text(mini_asset("/boot/grub/grub.cfg"))
            selected["mini"] = []
            for title in ("Start Ace OS over Wi-Fi", "Start Ace OS over Ethernet"):
                kernel, initrd, args = pick_entry(netcfg, title)
                if "netboot=ace" not in args:
                    raise ValueError("Network source is missing its verified live-boot handoff.")
                # Reuse only byte-identical kernels when combining releases.
                netkernel = mini_asset(kernel)
                if offline:
                    off_kernel = selected[offline[0]][0][1]
                    off_asset = assets[off_kernel.casefold()][1]
                    if netkernel.size == off_asset.size:
                        with netkernel.open() as a, off_asset.open() as b:
                            if hash_stream(a, netkernel.size, notify, "Compare kernels") == hash_stream(b, off_asset.size, notify, "Compare kernels"):
                                kernel = off_kernel
                for name, asset in ((kernel, netkernel), (initrd, mini_asset(initrd))):
                    if name.casefold() not in assets: add(name, asset)
                selected["mini"].append((title, kernel, initrd, args))
            if not offline:
                for name in ("/EFI/BOOT/BOOTX64.EFI","/EFI/BOOT/GRUBX64.EFI"):
                    add(name, mini_asset(name))
        order = list(entries)
        preferred = {"surface-x64": "mini", "steam-deck": "full"}.get(hardware)
        if preferred in order: order.insert(0, order.pop(order.index(preferred)))
        # Keep firmware's native framebuffer mode on network-capable menus.
        # The standalone bootstrap's early touchscreen/keyboard console uses it.
        menu = (["source /boot/grub/config.cfg"] if offline and "mini" not in entries else
                ["set menu_color_normal=light-gray/black", "set menu_color_highlight=black/yellow"])
        menu.extend(["set default=0","set timeout=8"])
        for entry in order:
            for title, kernel, initrd, args in selected[entry]:
                menu.append(f"menuentry '{title}' {{")
                menu.extend([f"    linux {kernel} {' '.join(args)} ace.hardware={hardware}",
                             f"    initrd {initrd}", "}"])
        add("/boot/grub/grub.cfg", in_memory(("\n".join(menu)+"\n").encode()))
        metadata = {"schema":1, "architecture":"x86_64", "hardware":hardware,
                    "entries":list(entries), "default":order[0], "sources":sources}
        add("/ace/boot-studio.json", in_memory((json.dumps(metadata,indent=2)+"\n").encode()))
        total = sum(asset.size for _, asset in assets.values())
        part_size = max(40, (total+MIB-1)//MIB + (total//64)//MIB + 12)*MIB
        if part_size + 2*MIB >= 1 << 32:
            raise ValueError("The selected media exceeds the supported 4 GiB disk image limit.")
        if shutil.disk_usage(out.parent).free < part_size + 2*MIB:
            raise OSError("Insufficient free space for the composed image.")
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix=".ace-studio-",dir=out.parent)))
        image = tmp/"disk.img"; image.touch()
        formatter = PyFat(offset=OFFSET)
        formatter.mkfs(str(image), fat_type=32, size=part_size, label="ACE_STUDIO")
        formatter.close()
        file_hashes = {}
        with PyFatFS(str(image),offset=OFFSET) as fat:
            for name, asset in assets.values():
                fat.makedirs(str(PurePosixPath(name).parent),recreate=True)
                with asset.open() as f, fat.openbin(name,"w") as dest:
                    file_hashes[name] = hash_stream(f,asset.size,notify,"Write "+name,dest)
        for stream, identity in opened_sources:
            unchanged(stream, identity)
        gpt_headers(image,part_size)
        layout = inspect_image(image)
        with PyFatFS(str(image),offset=OFFSET,read_only=True) as fat:
            for name,asset in assets.values():
                with fat.openbin(name,"r") as f:
                    if hash_stream(f,asset.size,notify,"Read back "+name) != file_hashes[name]:
                        raise ValueError(f"Image read-back failed for {name}.")
        with image.open("rb") as f:
            sha=hash_stream(f,layout["size_bytes"],notify,"Verify final image")
        result = dict(metadata,sha256=sha,size_bytes=layout["size_bytes"],files=file_hashes)
        checksum = tmp/"sum"; checksum.write_text(f"{sha}  {out.name}\n",encoding="utf-8")
        receipt = tmp/"manifest"; receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        made=[]
        try:
            for src,dst in zip((image,checksum,receipt),outputs):
                if os.name == "nt":
                    os.rename(src,dst)
                else:
                    try: os.link(src,dst)
                    except FileExistsError: raise
                    except OSError:
                        with dst.open("xb") as f:
                            made.append(dst)
                            with src.open("rb") as source: shutil.copyfileobj(source,f,4*MIB)
                        continue
                made.append(dst)
        except BaseException:
            for p in made: p.unlink(missing_ok=True)
            raise
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    types=parser.add_mutually_exclusive_group(required=True)
    types.add_argument("--preset",choices=PRESETS)
    types.add_argument("--entries",nargs="+",choices=ENTRIES)
    parser.add_argument("--full-iso"); parser.add_argument("--full-sha256")
    parser.add_argument("--mini-image"); parser.add_argument("--mini-sha256")
    parser.add_argument("--hardware",choices=HARDWARE,default="auto")
    a=vars(parser.parse_args()); preset=a.pop("preset"); entries=a.pop("entries")
    result=compose(entries=PRESETS[preset] if preset else entries,**a)
    print(f'{result["sha256"]}  {a["output"]}')


if __name__=="__main__":
    main()
