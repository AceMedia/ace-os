#!/usr/bin/env python3
"""Read a Flipper app's declared identity and SHA-256 from a local copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct


ELF_HEADER = struct.Struct("<16sHHIIIIIHHHHHH")
SECTION = struct.Struct("<10I")
# Flipper firmware scripts/fbt/elfmanifest.py, packed version 1.
MANIFEST = struct.Struct("<IIIHHI32sB32s")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_at(stream, offset, length):
    stream.seek(offset)
    data = stream.read(length)
    require(len(data) == length, "File ended during inspection.")
    return data


def manifest_bytes(stream, size):
    (ident, kind, machine, version, _, _, table, flags, header_size, _, _,
     entry_size, count, names_index) = ELF_HEADER.unpack(read_at(stream, 0, ELF_HEADER.size))
    require(ident[:7] == b"\x7fELF\x01\x01\x01" and (kind, machine, version) == (1, 40, 1),
            "Expected a little-endian ELF32 relocatable ARM file.")
    end = table + count * entry_size
    require(header_size == ELF_HEADER.size and entry_size == SECTION.size and
            0 < names_index < count and header_size <= table <= end <= size,
            "Invalid or unsupported ELF section header table.")
    headers = list(SECTION.iter_unpack(read_at(stream, table, count * entry_size)))
    require(headers[0] == (0,) * 10, "Expected an empty first ELF section.")
    _, names_type, _, _, offset, length, *_ = headers[names_index]
    require(names_type == 3 and 0 < length <= 1024 * 1024 and offset + length <= size,
            "Invalid or oversized ELF section name table.")
    names = read_at(stream, offset, length)
    require(names[0] == names[-1] == 0, "Invalid ELF section name strings.")
    occupied = [(0, header_size), (table, end)]
    found = []
    for name, section_type, _, _, offset, length, *_ in headers[1:]:
        require(name < len(names), "ELF section name offset is outside the string table.")
        if section_type != 8 and length:  # SHT_NOBITS occupies no file space.
            require(offset + length <= size, "ELF section extends beyond the file.")
            occupied.append((offset, offset + length))
        if names.startswith(b".fapmeta\0", name):
            require(section_type == 1 and length == MANIFEST.size,
                    "Expected a fixed-size version 1 .fapmeta data section.")
            found.append(offset)
    occupied.sort()
    require(all(first[1] <= second[0] for first, second in zip(occupied, occupied[1:])),
            "ELF header or section ranges overlap.")
    require(len(found) == 1, "Expected exactly one .fapmeta section.")
    return read_at(stream, found[0], MANIFEST.size), flags >> 24


def version_string(value):
    return f"{value >> 16}.{value & 0xffff}"


def inspect(path):
    require(path.is_file(), "Choose a regular local FAP file.")
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode), "Choose a regular local FAP file.")
        manifest, eabi = manifest_bytes(stream, before.st_size)
        magic, version, api, target, stack, app_version, raw_name, icon, _ = MANIFEST.unpack(manifest)
        require(magic == 0x52474448 and version == 1, "Unsupported Flipper manifest magic or version.")
        name, _, padding = raw_name.partition(b"\0")
        require(not any(padding) and all(32 <= c < 127 for c in name) and icon in (0, 1),
                "Invalid name or icon field in version 1 manifest.")
        stream.seek(0)
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        after = os.fstat(stream.fileno())
        require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "File changed during inspection.")
    return dict(display_name=name.decode("ascii"), app_version=version_string(app_version),
                hardware_target=target, sdk_api=version_string(api), arm_eabi_version=eabi,
                manifest_version=version, stack_bytes=stack, has_icon=bool(icon),
                size_bytes=before.st_size, sha256=digest.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__,
        epilog="Manifest fields are self-declared. Use a trusted digest for catalogue identity. "
               "Firmware imports and operation require separate verification.")
    parser.add_argument("fap", type=Path, help="FAP file on a mounted card or a downloaded copy")
    args = parser.parse_args()
    try:
        result = inspect(args.fap)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Cannot inspect FAP: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
