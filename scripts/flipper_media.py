# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only structural checks for a Flipper-hosted GPT USB boot image."""
import os
from pathlib import Path
import stat
import struct
import uuid
import zlib


SECTOR = 512
ESP = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_at(stream, offset, length):
    stream.seek(offset)
    data = stream.read(length)
    require(len(data) == length, "The image ended before the declared data.")
    return data


def gpt(stream, lba, sectors):
    raw = bytearray(read_at(stream, lba * SECTOR, SECTOR))
    sig, rev, length, crc, reserved, current, other, first, last, disk, table, count, width, table_crc = (
        struct.unpack_from("<8sIIIIQQQQ16sQIII", raw))
    require(sig == b"EFI PART" and rev == 0x10000 and 92 <= length <= SECTOR and reserved == 0,
            f"Invalid GPT header at sector {lba}.")
    raw[16:20] = bytes(4)
    require(zlib.crc32(raw[:length]) == crc, f"GPT header CRC mismatch at sector {lba}.")
    require(current == lba and 0 < other < sectors and other != current and
            1 < first <= last < max(current, other), "GPT disk bounds are inconsistent.")
    require(count > 0 and width >= 128 and width % 128 == 0 and count * width <= 4 << 20,
            "Unsupported GPT partition table dimensions.")
    end = table + (count * width + SECTOR - 1) // SECTOR
    require((1 < table and end <= first) if current == 1 else (last < table and end <= current),
            "GPT partition table overlaps data or a header.")
    data = read_at(stream, table * SECTOR, count * width)
    require(zlib.crc32(data) == table_crc, "GPT partition table CRC mismatch.")
    return other, first, last, disk, count, width, data


def inspect_fat(stream, partition):
    start = partition["first_lba"] * SECTOR
    boot = read_at(stream, start, SECTOR)
    bps, spc, reserved, copies, roots, small, _, fat16 = struct.unpack_from("<HBHBHHBH", boot, 11)
    total = small or struct.unpack_from("<I", boot, 32)[0]
    fat_size = fat16 or struct.unpack_from("<I", boot, 36)[0]
    require(boot[510:512] == b"\x55\xaa" and bps in (512, 1024, 2048, 4096) and
            spc in (1, 2, 4, 8, 16, 32, 64, 128) and 1 <= copies <= 4 and reserved and fat_size and
            0 < total * bps <= partition["size_bytes"], "Invalid ESP FAT geometry.")
    root_sectors = (roots * 32 + bps - 1) // bps
    root_start = reserved + copies * fat_size
    data_start = root_start + root_sectors
    clusters = (total - data_start) // spc
    bits = 12 if clusters < 4085 else 16 if clusters < 65525 else 32
    require(clusters > 0 and (clusters + 2) * bits <= fat_size * bps * 8 and
            (bool(roots and fat16) if bits != 32 else not roots and not fat16),
            "ESP FAT table cannot address its data area.")
    active = 0
    if bits == 32:
        flags = struct.unpack_from("<H", boot, 40)[0]
        if flags & 0x80:
            active = flags & 15
            require(active < copies, "Invalid active FAT index.")
    fat_start = start + (reserved + active * fat_size) * bps
    cluster_size = bps * spc
    mask = (1 << (28 if bits == 32 else bits)) - 1

    def chain(cluster, limit):
        seen = set()
        while True:
            require(2 <= cluster < clusters + 2 and cluster < mask - 15 and cluster not in seen,
                    "Invalid or cyclic ESP FAT cluster chain.")
            require(len(seen) * cluster_size < limit, "ESP file or directory exceeds its declared or supported size.")
            seen.add(cluster)
            yield read_at(stream, start + (data_start + (cluster - 2) * spc) * bps, cluster_size)
            offset = cluster * bits // 8
            value = int.from_bytes(read_at(stream, fat_start + offset, 4 if bits == 32 else 2), "little")
            cluster = (value >> 4 if bits == 12 and cluster % 2 else value) & mask
            if cluster >= mask - 7:
                return

    def find(blocks, name, folder):
        for block in blocks:
            for offset in range(0, len(block), 32):
                entry = block[offset:offset + 32]
                if entry[0] == 0:
                    raise ValueError(f"Missing ESP entry {name.decode().strip()}.")
                attrs = entry[11]
                if entry[0] == 0xe5 or attrs & 8 or entry[:11].upper() != name:
                    continue
                require(bool(attrs & 16) == folder, "An EFI path component has the wrong type.")
                high = struct.unpack_from("<H", entry, 20)[0] if bits == 32 else 0
                return high << 16 | struct.unpack_from("<H", entry, 26)[0], struct.unpack_from("<I", entry, 28)[0]
        raise ValueError(f"Missing ESP entry {name.decode().strip()}.")

    if bits == 32:
        directory = chain(struct.unpack_from("<I", boot, 44)[0], 2 << 20)
    else:
        directory = [read_at(stream, start + root_start * bps, roots * 32)]
    for name in (b"EFI        ", b"BOOT       "):
        cluster, _ = find(directory, name, True)
        directory = chain(cluster, 2 << 20)
    cluster, size = find(directory, b"BOOTX64 EFI", False)
    require(0 < size <= 32 << 20, "EFI loader is empty or exceeds the 32 MiB inspection limit.")
    image = bytearray()
    for block in chain(cluster, size):
        image.extend(block[:size - len(image)])
    require(len(image) == size and size >= 64 and image[:2] == b"MZ", "EFI loader has an invalid DOS header.")
    pe = struct.unpack_from("<I", image, 60)[0]
    require(64 <= pe <= size - 24 and image[pe:pe + 4] == b"PE\0\0", "EFI loader has an invalid PE header.")
    machine, sections = struct.unpack_from("<HH", image, pe + 4)
    length, attributes = struct.unpack_from("<HH", image, pe + 20)
    optional = pe + 24
    section_start = optional + length
    require(machine == 0x8664 and attributes & 2 and 0 < sections <= 96 and length >= 112 and
            section_start + sections * 40 <= size and struct.unpack_from("<H", image, optional)[0] == 0x20b and
            struct.unpack_from("<H", image, optional + 68)[0] == 10, "Expected a PE32+ x86-64 EFI application.")
    entry = struct.unpack_from("<I", image, optional + 16)[0]
    executable = False
    for pos in range(section_start, section_start + sections * 40, 40):
        _, virtual, raw_size, raw = struct.unpack_from("<4I", image, pos + 8)
        require(not raw_size or raw + raw_size <= size, "EFI loader section exceeds the file size.")
        flags = struct.unpack_from("<I", image, pos + 36)[0]
        executable |= bool(flags & 0x20000000 and virtual <= entry < virtual + raw_size)
    require(executable, "EFI entry point is outside executable file data.")
    return f"FAT{bits}", size


def inspect_image(path: Path):
    """Check structural boot-media compatibility without changing the image."""
    try:
        require(path.is_file(), "Choose a regular USB image file.")
        with path.open("rb") as stream:
            info = os.fstat(stream.fileno())
            size = info.st_size
            require(stat.S_ISREG(info.st_mode) and 0 < size <= 1 << 32 and size % SECTOR == 0,
                    "The stock app needs a nonempty 512-byte aligned image no larger than 4 GiB.")
            sectors = size // SECTOR
            mbr = read_at(stream, 0, SECTOR)
            require(mbr[510:] == b"\x55\xaa", "Missing protective MBR signature.")
            entries = [mbr[n:n + 16] for n in range(446, 510, 16)]
            protective = [e for e in entries if e[4] == 0xee]
            require(len(protective) == 1, "Expected one protective MBR partition.")
            first, length = struct.unpack_from("<II", protective[0], 8)
            require(first == 1 and 0 < length < sectors, "Invalid protective MBR extent.")
            backup, low, high, disk, count, width, table = gpt(stream, 1, sectors)
            require(length >= backup, "Protective MBR does not cover the GPT disk.")
            require(gpt(stream, backup, sectors) == (1, low, high, disk, count, width, table),
                    "Backup GPT disagrees with the primary header or table.")
            partitions = []
            for index in range(count):
                part = table[index * width:(index + 1) * width]
                if not any(part[:16]):
                    continue
                first, last = struct.unpack_from("<QQ", part, 32)
                require(low <= first <= last <= high, f"Partition {index + 1} exceeds the GPT usable range.")
                partitions.append(dict(number=index + 1, name=part[56:128].decode("utf-16-le", "replace").split("\0")[0],
                                       type_guid=str(uuid.UUID(bytes_le=part[:16])), first_lba=first, last_lba=last,
                                       size_bytes=(last - first + 1) * SECTOR))
            ordered = sorted(partitions, key=lambda p: p["first_lba"])
            require(all(a["last_lba"] < b["first_lba"] for a, b in zip(ordered, ordered[1:])),
                    "GPT partitions overlap.")
            esps = [p for p in partitions if p["type_guid"] == ESP]
            require(len(esps) == 1, "Expected exactly one EFI System Partition.")
            fat, boot_size = inspect_fat(stream, esps[0])
            return dict(size_bytes=size, sectors=sectors, sector_size=SECTOR, partitions=partitions,
                        esp_partition=esps[0]["number"], fat_type=fat, boot_path="/EFI/BOOT/BOOTX64.EFI",
                        boot_file_bytes=boot_size, machine="x86-64")
    except OSError as exc:
        raise ValueError(f"Cannot read image: {exc}") from exc
