#!/usr/bin/env python3
"""Exercise the public FAP diagnostic without a device or network connection."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[2] / "scripts/flipper-fap-info.py"
NAMES = b"\0.shstrtab\0.fapmeta\0.bss\0"
META_OFFSET = 52 + len(NAMES)
TABLE = META_OFFSET + 85


def fixture():
    ident = b"\x7fELF\x01\x01\x01" + bytes(9)
    header = struct.pack("<16sHHIIIIIHHHHHH", ident, 1, 40, 1, 0, 0, TABLE, 5 << 24,
                         52, 0, 0, 40, 4, 1)
    meta = struct.pack("<IIIHHI32sB32s", 0x52474448, 1, 88 << 16 | 26, 7, 2048,
                       1 << 16 | 5, b"Storage fixture", 0, bytes(32))
    sections = [(0,) * 10, (1, 3, 0, 0, 52, len(NAMES), 0, 0, 1, 0),
                (11, 1, 0, 0, META_OFFSET, len(meta), 0, 0, 1, 0),
                (20, 8, 3, 0, META_OFFSET, 8192, 0, 0, 4, 0)]
    return bytearray(header + NAMES + meta + b"".join(struct.pack("<10I", *s) for s in sections))


class FapInfo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "user-renamed.fap"

    def run_cli(self, data):
        self.path.write_bytes(data)
        result = subprocess.run([sys.executable, CLI, self.path], capture_output=True, text=True)
        self.assertEqual(self.path.read_bytes(), data)
        return result

    def test_declarations_and_hash(self):
        data = fixture()
        result = self.run_cli(data)
        self.assertEqual(result.returncode, 0, result.stderr)
        parsed = json.loads(result.stdout)
        self.assertEqual(parsed, dict(display_name="Storage fixture", app_version="1.5",
            hardware_target=7, sdk_api="88.26", arm_eabi_version=5, manifest_version=1,
            stack_bytes=2048, has_icon=False, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        # An independently changed icon payload leaves the displayed declarations identical.
        data[META_OFFSET + 65] ^= 1
        changed = json.loads(self.run_cli(data).stdout)
        self.assertNotEqual(changed.pop("sha256"), parsed.pop("sha256"))
        self.assertEqual(changed, parsed)

    def test_full_name(self):
        data = fixture()
        data[META_OFFSET + 20:META_OFFSET + 52] = b"X" * 32
        self.assertEqual(json.loads(self.run_cli(data).stdout)["display_name"], "X" * 32)

    def test_malformed_files(self):
        sec = TABLE + 80
        for description, offset, fmt, value in [
            ("ELF class", 4, "B", 2), ("ELF endian", 5, "B", 2), ("ARM machine", 18, "H", 62),
            ("section header size", 46, "H", 41), ("section table past EOF", 32, "I", 0xfffffff0),
            ("section header count", 48, "H", 65535), ("section string index", 50, "H", 4),
            ("string table type", TABLE + 44, "I", 1), ("string table too long", TABLE + 60, "I", 0xffffffff),
            ("section name index", sec, "I", len(NAMES)), ("string terminator", META_OFFSET - 1, "B", 42),
            ("missing manifest", sec, "I", 1),
            ("wrong metadata type", sec + 4, "I", 8), ("metadata length", sec + 20, "I", 84),
            ("metadata offset", sec + 16, "I", 0xfffffffe), ("metadata overlaps header", sec + 16, "I", 0),
            ("metadata overlaps names", sec + 16, "I", 52), ("magic", META_OFFSET, "I", 0),
            ("manifest version", META_OFFSET + 4, "I", 2), ("name control", META_OFFSET + 20, "B", 27),
            ("padded name tail", META_OFFSET + 50, "B", 1), ("icon flag", META_OFFSET + 52, "B", 2),
        ]:
            with self.subTest(description):
                data = fixture()
                struct.pack_into("<" + fmt, data, offset, value)
                result = self.run_cli(data)
                self.assertEqual(result.returncode, 1)
                self.assertFalse(result.stdout)
                self.assertIn("Cannot inspect FAP", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_two_separate_manifests(self):
        data = fixture()
        offset = len(data)
        data.extend(data[META_OFFSET:META_OFFSET + 85])
        struct.pack_into("<10I", data, TABLE + 120, 11, 1, 0, 0, offset, 85, 0, 0, 1, 0)
        result = self.run_cli(data)
        self.assertEqual(result.returncode, 1)
        self.assertIn("exactly one .fapmeta", result.stderr)

    def test_truncation(self):
        for length in [0, 4, 51, TABLE - 1, len(fixture()) - 1]:
            with self.subTest(length=length):
                self.assertEqual(self.run_cli(fixture()[:length]).returncode, 1)


if __name__ == "__main__":
    unittest.main()
