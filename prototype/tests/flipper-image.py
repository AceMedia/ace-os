#!/usr/bin/env python3
"""Exercise the host transfer tool against a temporary card directory."""
import hashlib
import importlib.util
import io
from contextlib import redirect_stderr
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOL = Path(__file__).resolve().parents[2] / "scripts/flipper-image.py"
spec = importlib.util.spec_from_file_location("flipper_image", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.image = self.root / "ace.iso"
        self.image.write_bytes(bytes(range(256)) * 4097)
        self.sha = hashlib.sha256(self.image.read_bytes()).hexdigest()
        self.sidecar = self.root / "ace.iso.sha256"
        self.sidecar.write_text(f"{self.sha}  ace.iso\n", encoding="utf-8")
        self.card = self.root / "card"
        self.card.mkdir()
        self.target = self.card / "apps_data/mass_storage/Ace-AIO-OS.img"

    def cli(self, command, *args):
        return subprocess.run([sys.executable, str(TOOL), command, str(self.image), *args],
                              capture_output=True, text=True)

    def copy(self, *args):
        return self.cli("copy", "--card", str(self.card), "--checksum", str(self.sidecar), *args)

    def test_copy_verify_and_repeat(self):
        self.assertEqual(self.copy().returncode, 0)
        self.assertEqual(self.target.read_bytes(), self.image.read_bytes())
        self.assertIn("Already verified", self.copy().stdout)
        self.assertEqual(self.cli("verify", "--sha256", self.sha.upper()).returncode, 0)

    def test_failed_checksum_leaves_card_alone(self):
        self.sidecar.write_text("0" * 64)
        self.assertNotEqual(self.copy().returncode, 0)
        self.assertEqual(list(self.card.iterdir()), [])

    def test_refuse_replacement_unless_requested(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"previous")
        self.assertNotEqual(self.copy().returncode, 0)
        self.assertEqual(self.target.read_bytes(), b"previous")
        self.assertEqual(self.copy("--replace").returncode, 0)
        self.assertEqual(self.target.read_bytes(), self.image.read_bytes())

    def test_corrupt_copy_preserves_existing_file(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"previous")
        blocks = tool.transfer_blocks
        def corrupt(stream, size, phase):
            return [b"truncated"] if phase == "Copying" else blocks(stream, size, phase)
        with patch.object(tool, "transfer_blocks", corrupt):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                tool.copy_to_card(self.image, self.card, self.sha, True)
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        self.assertEqual(self.target.read_bytes(), b"previous")

    def test_concurrent_creator_preserved(self):
        original = tool.verify
        def create_competing_file(path, expected):
            original(path, expected)
            if path != self.image:
                self.target.write_bytes(b"another transfer")
        with patch.object(tool, "verify", create_competing_file):
            with self.assertRaises(FileExistsError):
                tool.copy_to_card(self.image, self.card, self.sha, False)
        self.assertEqual(self.target.read_bytes(), b"another transfer")

    def test_reject_multiple_checksum_entries(self):
        self.sidecar.write_text(f"{self.sha}  ace.iso\n{self.sha}  other.iso\n")
        self.assertNotEqual(self.copy().returncode, 0)

    def test_progress_counts_completed_bytes(self):
        data = bytes(tool.BLOCK_SIZE + 100)
        report = io.StringIO()
        with redirect_stderr(report), patch.object(tool.time, "monotonic", side_effect=[0, 3, 4]):
            self.assertEqual(b"".join(tool.transfer_blocks(io.BytesIO(data), len(data), "Copying")), data)
        self.assertIn("4,194,304/4,194,404 bytes", report.getvalue())
        self.assertIn("100%", report.getvalue())
        self.assertIn("MiB/s", report.getvalue())

    def test_offline_app_install_and_conflict(self):
        binary = self.root / "mass_storage.fap"
        binary.write_bytes(b"test app")
        expected = hashlib.sha256(binary.read_bytes()).hexdigest()
        with patch.dict(tool.APP_DIGESTS, {"88.2": expected}):
            tool.install_app(self.card, "88.2", binary, False)
            target = self.card / tool.APP_PATH
            self.assertEqual(target.read_bytes(), binary.read_bytes())
            target.write_bytes(b"other app")
            with self.assertRaises(ValueError):
                tool.install_app(self.card, "88.2", binary, False)
            self.assertEqual(target.read_bytes(), b"other app")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            tool.install_app(self.card, "88.2", binary, True)
        self.assertEqual(target.read_bytes(), b"other app")


if __name__ == "__main__":
    unittest.main()
