"""Offline USB transfer tests. No serial port is opened."""
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import flipper_usb as usb


class Card:
    def __init__(self):
        self.files = {"/ext/apps_data": "dir", usb.FOLDER: "dir", usb.FOLDER + "/unrelated.img": b"keep"}
        self.writes = 0
        self.cut = False
        self.copies = []
        self.reads = []

    def idle(self):
        pass

    def stat(self, path):
        value = self.files.get(path)
        return len(value) if isinstance(value, bytes) else value

    def is_empty_directory(self, path):
        return self.stat(path) == "dir" and not any(key.startswith(path + "/") for key in self.files)

    def free(self):
        return 100_000_000

    def mkdir(self, path):
        if path in self.files:
            raise OSError("already exists")
        self.files[path] = "dir"

    def append(self, path, data):
        self.writes += bool(data)
        if self.cut and self.writes == 2:
            self.files[path] += data[:53]
            raise OSError("USB cable disconnected mid-command")
        self.files[path] = self.files.get(path, b"") + data

    def chunks(self, path, size):
        self.reads.append((path, size))
        yield self.files[path][:19]
        yield self.files[path][19:]

    def create_empty(self, source, target):
        assert self.files[source] == b""
        if target in self.files:
            raise OSError("already exists")
        self.files[target] = b""
        self.copies.append((source, target))


class SendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "source.iso"
        self.data = bytes(range(251)) * 5
        self.source.write_bytes(self.data)
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.folder = f"{usb.FOLDER}/Ace-{self.sha}"
        self.target = self.folder + "/" + usb.IMAGE_NAME
        self.seed = f"{self.folder}/.ace-transfer-v1-{len(self.data)}.seed"
        self.writing = self.folder + "/.ace-writing-v1.state"
        self.complete = self.folder + "/.ace-verified-v1.state"
        self.card = Card()

    def send(self):
        with patch.object(usb, "WRITE_BLOCK", 256):
            usb.send_image(self.card, self.source, len(self.data), self.sha)

    def test_interrupted_partial_chunk_resumes(self):
        self.card.cut = True
        with self.assertRaises(OSError):
            self.send()
        self.assertEqual(self.card.files[self.target], self.data[:309])
        self.card.cut = False
        self.send()
        self.assertEqual(self.card.files[self.target], self.data)
        self.assertEqual(self.card.files[self.complete], b"")
        self.assertEqual(self.card.reads, [(self.target, 309), (self.target, len(self.data))])
        self.assertEqual(self.card.files[usb.FOLDER + "/unrelated.img"], b"keep")

    def partial(self, content):
        self.card.files.update({self.folder: "dir", self.seed: b"", self.writing: b"", self.target: content})

    def test_reject_matching_length_prefix_with_corrupt_middle(self):
        corrupt = self.data[:177] + b"!" + self.data[178:500]
        self.partial(corrupt)
        with self.assertRaisesRegex(ValueError, "Resume prefix: SHA-256"):
            self.send()
        self.assertEqual(self.card.writes, 0)
        self.assertEqual(self.card.files[self.target], corrupt)
        self.assertNotIn(self.complete, self.card.files)

    def test_complete_one_upload_one_read_and_root_image_preserved(self):
        root_image = usb.FOLDER + "/" + usb.IMAGE_NAME
        self.card.files[root_image] = b"original"
        self.send()
        self.assertEqual(self.card.files[root_image], b"original")
        self.assertEqual(self.card.files[self.target], self.data)
        self.assertEqual(self.card.reads, [(self.target, len(self.data))])
        self.assertTrue(all(src == self.seed for src, _ in self.card.copies))
        self.assertIn(self.complete, self.card.files)
        writes = self.card.writes
        self.send()
        self.assertEqual(self.card.writes, writes)

    def test_completed_image_never_appended_after_damage(self):
        self.partial(self.data[:400])
        self.card.files[self.complete] = b""
        with self.assertRaisesRegex(ValueError, "previously completed"):
            self.send()
        self.card.files[self.target] = bytes(len(self.data))
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.send()
        self.assertEqual(self.card.writes, 0)

    def test_empty_build_directory_can_resume_but_hidden_entry_blocks_adoption(self):
        self.card.files[self.folder] = "dir"
        hidden = self.folder + "/.existing"
        self.card.files[hidden] = b"keep"
        before = self.card.files.copy()
        with self.assertRaisesRegex(ValueError, "Unrecognised"):
            self.send()
        self.assertEqual(self.card.files, before)
        del self.card.files[hidden]
        self.send()
        self.assertEqual(self.card.files[self.target], self.data)
        self.assertEqual(self.card.files[self.complete], b"")

    def test_only_exact_empty_listing_is_accepted(self):
        cli = usb.StorageCLI(None)
        for response in (b"", b"Storage error: denied", b"[F] .hidden 1b", b"Empty\r\n[F] file 0b", b"Empty"):
            with patch.object(cli, "response", return_value=response) as command:
                self.assertEqual(cli.is_empty_directory(self.folder), response == b"Empty")
                command.assert_called_once_with(f'storage list "{self.folder}"')

    def test_conflicting_directory_and_preexisting_target_preserved(self):
        self.card.files[self.folder] = "dir"
        self.card.files[self.target] = b"unrelated"
        with self.assertRaisesRegex(ValueError, "Unrecognised"):
            self.send()
        self.card.files[self.seed] = b""
        with self.assertRaisesRegex(ValueError, "unexpected image"):
            self.send()
        self.assertEqual(self.card.files[self.target], b"unrelated")
        self.assertEqual(self.card.writes, 0)

    def test_concurrent_target_creation_cannot_overwrite_winner(self):
        original = self.card.create_empty
        def collide(seed, target):
            if target == self.target:
                self.card.files[target] = b"concurrent"
            original(seed, target)
        with patch.object(self.card, "create_empty", collide), self.assertRaises(OSError):
            self.send()
        self.assertEqual(self.card.files[self.target], b"concurrent")
        self.assertNotIn(self.writing, self.card.files)

    def test_reconnect_before_and_after_final_receipt(self):
        self.partial(self.data)
        self.send()
        self.assertEqual(self.card.reads, [(self.target, len(self.data))])
        self.assertEqual(self.card.writes, 0)
        self.assertIn(self.complete, self.card.files)

    def test_corrupt_readback_cannot_record_completion(self):
        with patch.object(self.card, "chunks", return_value=[bytes(len(self.data))]), \
             self.assertRaisesRegex(ValueError, "Final image: SHA-256"):
            self.send()
        self.assertNotIn(self.complete, self.card.files)

    def test_low_space_and_active_app_make_no_writes(self):
        with patch.object(self.card, "free", return_value=len(self.data)-1):
            with self.assertRaisesRegex(ValueError, "space"):
                self.send()
        with patch.object(self.card, "idle", side_effect=ValueError("Close app")):
            with self.assertRaisesRegex(ValueError, "Close app"):
                self.send()
        self.assertEqual(self.card.writes, 0)

    def test_bad_host_inputs_never_open_usb(self):
        path = Path(usb.__file__).with_name("flipper-image.py")
        spec = importlib.util.spec_from_file_location("image_cli", path)
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        with patch.object(sys, "argv", [str(path), "send-usb", str(self.source), "--sha256", self.sha]), \
             patch.object(usb, "connect") as connect:
            self.assertEqual(cli.main(), 1)
            with patch("flipper_media.inspect_image", return_value={"size_bytes": len(self.data)}), \
                 patch.object(cli, "verify", side_effect=ValueError("Checksum mismatch")):
                self.assertEqual(cli.main(), 1)
            connect.assert_not_called()

    def test_cli_binary_read_keeps_prompt_bytes_inside_payload(self):
        data = b">: Ready?\r\n\x00\xff" * 730
        chunks = [data[i:i + usb.READ_BLOCK] for i in range(0, len(data), usb.READ_BLOCK)]
        replies = (b"echo\r\nSize: " + str(len(data)).encode() + b"\r\n" +
                   b"".join(b"\r\nReady?\r\n" + chunk for chunk in chunks) + b"\r\n>: ")

        class Port:
            def __init__(self):
                self.response = bytearray(replies)
                self.sent = []

            @property
            def in_waiting(self):
                return min(5, len(self.response))

            def read(self, count):
                width = min(count, 101)
                part = bytes(self.response[:width])
                del self.response[:width]
                return part

            def write(self, command):
                self.sent.append(command)
                return len(command)

        port = Port()
        copied = b"".join(usb.StorageCLI(port).chunks(self.target, len(data)))
        self.assertEqual(copied, data)
        self.assertEqual(port.sent[1:], [b"y"] * len(chunks))

    def test_connect_wakes_and_identifies_a_delayed_or_unsolicited_prompt(self):
        # Match the stock CLI main shell MOTD and %-30s device_info key format.
        from types import ModuleType
        banner = (b"\r\nWelcome to Flipper Zero Command Line Interface!\r\n"
                  b"Run `help` or `?` to list available commands\r\n\r\n>: ")
        class Wire:
            def __init__(self, unsolicited, model):
                self.rx = bytearray(banner if unsolicited else b"")
                self.model = model
                self.writes = []
                self.closed = False

            def __enter__(self):
                return self

            def __exit__(self, *_):
                self.closed = True

            @property
            def in_waiting(self):
                return min(7, len(self.rx))

            def read(self, count):
                if not self.rx:
                    raise AssertionError("Read before the device was woken or no expected response")
                data = bytes(self.rx[:count])
                del self.rx[:count]
                return data

            def write(self, data):
                self.writes.append(data)
                if data == b"\r":
                    self.rx.extend(b"\r\n>: " if self.rx else banner)
                elif data == b"device_info\r":
                    self.rx.extend(b"device_info\r\nhardware_model                : " +
                                   self.model + b"\r\nhardware_target               : 7\r\n>: ")
                elif data == b"loader info\r":
                    self.rx.extend(b"loader info\r\nNo application is running\r\n>: ")
                else:
                    raise AssertionError("Unexpected serial write")
                return len(data)

        serial = ModuleType("serial")
        serial_tools = ModuleType("serial.tools")
        serial_tools.list_ports = SimpleNamespace()
        for unsolicited, model in ((False, b"Flipper Zero"), (True, b"Flipper Zero"), (False, b"Other")):
            with self.subTest(unsolicited=unsolicited, model=model):
                wire = Wire(unsolicited, model)
                serial.Serial = lambda *args, **kwargs: wire
                with patch.dict(sys.modules, {"serial": serial, "serial.tools": serial_tools}):
                    if model == b"Flipper Zero":
                        with usb.connect("fixture") as cli:
                            cli.idle()
                        self.assertEqual(wire.writes, [b"\r", b"device_info\r", b"loader info\r"])
                    else:
                        with self.assertRaisesRegex(ValueError, "did not identify"):
                            with usb.connect("fixture"):
                                self.fail("Wrong device accepted")
                        self.assertEqual(wire.writes, [b"\r", b"device_info\r"])
                self.assertTrue(wire.closed)

    def test_detection_rejects_ambiguous_and_generic_serial_devices(self):
        def device(port, product):
            return SimpleNamespace(vid=0x0483, pid=0x5740, product=product, serial_number=None, device=port)
        ports = [device("A","Flipper Zero"), device("B","Generic VCP")]
        self.assertEqual(usb.detect_port(ports), "A")
        ports.append(device("C","Flipper Zero"))
        with self.assertRaises(ValueError):
            usb.detect_port(ports)


if __name__ == "__main__":
    unittest.main()
