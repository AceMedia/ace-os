"""Synthetic FAT12/GPT fixtures for the read-only Flipper image preflight."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import uuid
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from flipper_media import ESP, inspect_image


def fixture(*, overlaps=False):
    sector = 512
    total = 128
    data = bytearray(sector * total)
    data[510:512] = b"\x55\xaa"
    data[450] = 0xee
    struct.pack_into("<II", data, 454, 1, total - 1)
    table = bytearray(512)
    table[:16] = uuid.UUID(ESP).bytes_le
    table[16:32] = bytes(range(16))
    struct.pack_into("<QQ", table, 32, 8, 100)
    if overlaps:
        table[128:144] = bytes(range(16))
        struct.pack_into("<QQ", table, 160, 99, 104)
    for here, other, lba in ((1, 127, 2), (127, 1, 126)):
        data[lba * sector:(lba + 1) * sector] = table
        header = bytearray(92)
        struct.pack_into("<8sIIIIQQQQ16sQIII", header, 0, b"EFI PART", 65536, 92, 0, 0,
                         here, other, 3, 125, bytes(range(16)), lba, 4, 128, zlib.crc32(table))
        struct.pack_into("<I", header, 16, zlib.crc32(header))
        data[here * sector:here * sector + 92] = header

    start = 8 * sector
    struct.pack_into("<HBHBHHBH", data, start + 11, 512, 1, 1, 1, 16, 93, 0xf8, 1)
    data[start + 510:start + 512] = b"\x55\xaa"
    data[9 * sector:9 * sector + 9] = bytes.fromhex("f8 ff ff ff ff ff ff 0f 00")
    for lba, name, attr, cluster, size in ((10, b"efi        ", 16, 2, 0),
                                           (11, b"boot       ", 16, 3, 0),
                                           (12, b"bootx64 efi", 32, 4, 512)):
        offset = lba * sector
        data[offset:offset + 11] = name
        data[offset + 11] = attr
        struct.pack_into("<HI", data, offset + 26, cluster, size)

    offset = 13 * sector
    data[offset:offset + 2] = b"MZ"
    struct.pack_into("<I", data, offset + 60, 64)
    pe = offset + 64
    data[pe:pe + 4] = b"PE\0\0"
    struct.pack_into("<HH", data, pe + 4, 0x8664, 1)
    struct.pack_into("<HH", data, pe + 20, 112, 2)
    struct.pack_into("<H", data, pe + 24, 0x20b)
    struct.pack_into("<I", data, pe + 40, 0x1000)
    struct.pack_into("<H", data, pe + 92, 10)
    section = pe + 24 + 112
    struct.pack_into("<4I", data, section + 8, 16, 0x1000, 16, 496)
    struct.pack_into("<I", data, section + 36, 0x20000000)
    return data


class MediaTests(unittest.TestCase):
    def inspect(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.img"
            path.write_bytes(data)
            try:
                return inspect_image(path)
            finally:
                self.assertEqual(path.read_bytes(), data)

    def test_valid_lowercase_fat12(self):
        report = self.inspect(fixture())
        self.assertEqual((report["esp_partition"], report["fat_type"], report["boot_file_bytes"]), (1, "FAT12", 512))

    def test_damage(self):
        for offset, value, error in (
            (450, 0, "protective MBR"), (512 + 16, 0, "header CRC"),
            (1024, 0, "table CRC"), (126 * 512, 0, "table CRC"),
            (127 * 512 + 16, 0, "header CRC"), (8 * 512 + 13, 0, "FAT geometry"),
            (12 * 512, 0, "Missing ESP entry"), (9 * 512 + 6, 4, "cyclic|exceeds"),
            (13 * 512 + 64 + 4, 0, "x86-64 EFI"), (13 * 512 + 64 + 92, 3, "x86-64 EFI"),
        ):
            with self.subTest(offset=offset):
                data = fixture()
                data[offset] = value
                with self.assertRaisesRegex(ValueError, error):
                    self.inspect(data)

    def test_overlap_and_alignment(self):
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.inspect(fixture(overlaps=True))
        with self.assertRaisesRegex(ValueError, "aligned"):
            self.inspect(fixture()[:-1])


if __name__ == "__main__":
    unittest.main()
