"""Offline checks for the native Imager handoff."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import boot_studio_writer as writer


class WriterTest(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.image = Path(root.name) / "Ace # local image.img"
        self.image.write_bytes(bytes(range(256)) * 4)
        self.digest = hashlib.sha256(self.image.read_bytes()).hexdigest()

    @patch.object(writer, "find_imager", return_value=Path("/example/imager"))
    @patch.object(writer.subprocess, "Popen")
    def test_validation_precedes_launch(self, launch, discover):
        for digest, size in [(self.digest, 512), ("0" * 64, 1024), ("invalid", 1024)]:
            with self.assertRaises(ValueError):
                writer.launch_imager(self.image, digest, size)
        launch.assert_not_called()

    @patch.object(writer, "find_imager", return_value=Path("/example/imager"))
    @patch.object(writer.subprocess, "Popen")
    def test_one_local_source_and_no_target_argument(self, launch, discover):
        def start(args, **kwargs):
            self.assertEqual(args[1:-1], ["--repo"])
            manifest = json.loads(Path(args[-1]).read_text())
            entry, = manifest["os_list"]
            self.assertEqual(entry["url"], self.image.as_uri())
            self.assertEqual(entry["extract_sha256"], self.digest)
            self.assertEqual(entry["extract_size"], 1024)
            self.assertEqual(manifest["imager"]["devices"][0]["tags"], entry["devices"])
            return type("Process", (), {"pid": 84, "wait": lambda self: 0})()

        launch.side_effect = start
        self.assertEqual(writer.launch_imager(self.image, self.digest, 1024), 84)


if __name__ == "__main__":
    unittest.main()
