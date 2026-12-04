"""Read-only NTFS recovery checks using generated images and unavailable-tool fixtures."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import quick_tools as tools


def check(path, filesystem="ntfs"):
    output = io.StringIO()
    # The generated regular file stands in for an already protected scan view.
    with contextlib.redirect_stdout(output), patch.object(
            tools, "ntfs_readonly_view", return_value=contextlib.nullcontext(str(path))):
        status = tools.check_ntfs(str(path), filesystem)
    return status, output.getvalue()


class DiskIdentityChecks(unittest.TestCase):
    def test_partition_parent_from_a_single_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "fake1"
            path.touch()
            row = dict(name="fake1", type="part", fstype="ntfs", pkname="fake", mountpoints=[None])
            with patch.object(tools.stat, "S_ISBLK", return_value=True), patch.object(
                    tools, "run", return_value=json.dumps({"blockdevices": [row]})) as query:
                self.assertEqual(tools.disk(path, ("ntfs",)), (str(path), "fake", "ntfs"))
                query.assert_called_once()

    def test_mounted_descendant_blocks_whole_disk_access(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "fake"
            path.touch()
            row = dict(name="fake", type="disk", fstype="ext4", pkname=None, mountpoints=[None],
                       children=[{"mountpoints": [None], "children": [{"mountpoints": ["/mounted"]}]}])
            with patch.object(tools.stat, "S_ISBLK", return_value=True), patch.object(
                    tools, "run", return_value=json.dumps({"blockdevices": [row]})):
                with self.assertRaisesRegex(ValueError, "already mounted"):
                    tools.disk(path, ("ext4",))


class NtfsChecks(unittest.TestCase):
    def test_locked_and_busy_skip_probes(self):
        with patch.object(subprocess, "run", side_effect=AssertionError("probe called")):
            self.assertIn("locked BitLocker", check("/unused", "BitLocker")[1])
            with patch.object(tools, "ntfs_readonly_view", side_effect=ValueError("Blocked: source busy")), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(tools.check_ntfs("/unused", "ntfs"), 2)

    def test_missing_tools_and_unsupported_source(self):
        with tempfile.NamedTemporaryFile() as fixture:
            with patch.object(subprocess, "run", side_effect=FileNotFoundError("missing tool")):
                self.assertIn("Unavailable", check(fixture.name)[1])
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 12)):
                self.assertIn("Unsupported", check(fixture.name)[1])

    @unittest.skipUnless((shutil.which("mkntfs") or Path("/usr/sbin/mkntfs").is_file())
                         and all(shutil.which(tool) for tool in ("ntfscp", "ntfscat", "ntfsinfo", "ntfs-3g.probe")),
                         "NTFS fixture utilities unavailable")
    def test_clean_and_hibernated_keep_image_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "volume.ntfs"
            with source.open("wb") as stream:
                stream.truncate(24 << 20)
            subprocess.run([shutil.which("mkntfs") or "/usr/sbin/mkntfs", "-F", "-Q", source],
                           check=True, capture_output=True)
            clean = Path(folder) / "clean.ntfs"
            source.rename(clean)
            header = Path(folder) / "header"
            for data, code, message in ((None, 0, "dirty flag is clear"),
                                        (b"HIBR" + bytes(4092), 2, "hibernation signature"),
                                        (b"?", 2, "short hiberfil.sys")):
                shutil.copyfile(clean, source)
                if data is not None:
                    header.write_bytes(data)
                    subprocess.run(["ntfscp", "-f", source, header, "/hiberfil.sys"],
                                   check=True, capture_output=True)
                before = hashlib.sha256(source.read_bytes()).digest()
                status, output = check(source)
                self.assertEqual(status, code, output)
                self.assertIn(message, output)
                self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), before)


if __name__ == "__main__":
    unittest.main()
