"""Send a verified Ace image over the Flipper Zero storage CLI."""
import hashlib
import re
import sys
import time
from contextlib import contextmanager

FOLDER = "/ext/apps_data/mass_storage"
IMAGE_NAME = "Ace-AIO-OS.img"
WRITE_BLOCK = 1 << 20
READ_BLOCK = 8192


class Progress:
    def __init__(self, phase, size, offset=0):
        self.phase, self.size, self.offset = phase, size, offset
        self.begin = self.last = time.monotonic()

    def update(self, done):
        now = time.monotonic()
        if now - self.last < 5 and done < self.size:
            return
        rate = (done - self.offset) / max(now - self.begin, .001)
        remaining = (self.size - done) / max(rate, 1)
        print(f"{self.phase}: {done:,}/{self.size:,} bytes, {rate/1024:.0f} KiB/s, "
              f"{remaining:.0f}s remaining", file=sys.stderr, flush=True)
        self.last = now


def detect_port(ports):
    matches = {p.device for p in ports if (p.vid, p.pid) == (0x0483, 0x5740) and
               ("flipper" in (p.product or "").lower() or
                (p.serial_number or "").lower().startswith("flip_"))}
    if len(matches) != 1:
        raise ValueError("Connect one idle Flipper Zero or select its serial port with --port.")
    return matches.pop()


class StorageCLI:
    def __init__(self, port):
        self.port = port
        self.buffer = bytearray()

    def exact(self, count):
        result = bytes(self.buffer[:count])
        del self.buffer[:count]
        while len(result) < count:
            data = self.port.read(count - len(result))
            if not data:
                raise TimeoutError("USB read stalled. Reconnect and rerun to check the partial image.")
            result += data
        return result

    def until(self, token, timeout=30):
        deadline = time.monotonic() + timeout
        while True:
            index = self.buffer.find(token)
            if index >= 0:
                result = bytes(self.buffer[:index])
                del self.buffer[:index + len(token)]
                return result
            if len(self.buffer) > 65536:
                raise ValueError("Unexpected storage CLI response.")
            if time.monotonic() >= deadline:
                raise TimeoutError("Timed out waiting for the Flipper CLI. Reconnect before retrying.")
            self.buffer.extend(self.port.read(max(1, min(65536, self.port.in_waiting))))

    def write(self, data):
        if self.port.write(data) != len(data):
            raise IOError("Incomplete USB write. Rerun to validate the stored prefix.")

    def start(self, cmd):
        self.write(cmd.encode("ascii") + b"\r")
        self.until(b"\r\n")

    def response(self, cmd, timeout=30):
        self.start(cmd)
        return self.until(b">: ", timeout).strip()

    def empty(self, cmd, timeout=30):
        result = self.response(cmd, timeout)
        if result:
            raise IOError(f"Flipper refused {cmd.split()[1]}: {result[:120]!r}")

    def identify(self):
        # Some connections only emit the banner after a carriage return.
        # An unsolicited prompt may also already be buffered. Synchronise
        # against a property from our own command before parsing the model.
        self.write(b"\r")
        self.until(b">: ")
        self.write(b"device_info\r")
        self.until(b"hardware_model")
        info = self.until(b">: ")
        if not re.match(rb"[ \t]*: Flipper Zero\r\n", info):
            raise ValueError("This serial port did not identify a Flipper Zero.")

    def idle(self):
        if self.response("loader info") != b"No application is running":
            raise ValueError("Close the running Flipper app, including Mass Storage, before transferring.")

    def stat(self, path):
        data = self.response(f'storage stat "{path}"')
        if data == b"Storage error: file/dir not exist":
            return None
        if data == b"Directory":
            return "dir"
        m = re.fullmatch(rb"File, size: (\d+)b", data)
        if not m:
            raise IOError("Cannot establish the card path's type and size.")
        return int(m[1])

    def is_empty_directory(self, path):
        return self.response(f'storage list "{path}"') == b"Empty"

    def free(self):
        m = re.fullmatch(rb"Storage, \d+KiB total, (\d+)KiB free", self.response("storage stat /ext"))
        if not m:
            raise IOError("Cannot read the external card's free space.")
        return int(m[1]) * 1024

    def mkdir(self, path):
        self.empty(f'storage mkdir "{path}"')

    def append(self, path, data):
        self.start(f'storage write_chunk "{path}" {len(data)}')
        if self.until(b"\r\n").strip() != b"Ready":
            raise IOError("Flipper did not accept the next chunk.")
        if data:
            self.write(data)
        if self.until(b">: ", 120).strip():
            raise IOError("Flipper reported a write error. Rerun to check the partial image.")

    def chunks(self, path, size):
        self.start(f'storage read_chunks "{path}" {READ_BLOCK}')
        if self.until(b"\r\n").strip() != f"Size: {size}".encode():
            raise IOError("The card file changed size or could not be opened.")
        remaining = size
        while remaining:
            if self.until(b"Ready?\r\n").strip():
                raise IOError("Flipper stopped during read-back.")
            self.write(b"y")
            data = self.exact(min(remaining, READ_BLOCK))
            remaining -= len(data)
            yield data
        if self.until(b">: ").strip():
            raise IOError("Flipper reported a read-back error.")

    def create_empty(self, seed, target):
        # Only a zero-byte seed is copied. Stock copy uses FSOM_CREATE_NEW.
        if self.stat(seed) != 0:
            raise ValueError("Transfer seed is missing or has unexpected content.")
        self.empty(f'storage copy "{seed}" "{target}"')


@contextmanager
def connect(port_name):
    try:
        import serial
        from serial.tools import list_ports
    except ImportError as exc:
        raise ValueError("Install pyserial with python -m pip install pyserial.") from exc
    selected = port_name or detect_port(list_ports.comports())
    with serial.Serial(selected, 115200, timeout=2, write_timeout=90) as serial_port:
        cli = StorageCLI(serial_port)
        cli.identify()
        yield cli


def verify_remote(device, path, size, expected, phase):
    if device.stat(path) != size:
        raise ValueError(f"{phase}: unexpected card file size.")
    digest = hashlib.sha256()
    done = 0
    progress = Progress(phase, size)
    for block in device.chunks(path, size):
        digest.update(block)
        done += len(block)
        progress.update(done)
    if done != size or digest.hexdigest() != expected:
        raise ValueError(f"{phase}: SHA-256 mismatch. Existing card files were retained.")


def send_image(device, source, size, expected):
    device.idle()
    folder = f"{FOLDER}/Ace-{expected}"
    target = f"{folder}/{IMAGE_NAME}"
    # Within the full-SHA directory, the seed also binds the expected byte
    # length. Separate zero-byte state files survive USB or host interruption.
    seed = f"{folder}/.ace-transfer-v1-{size}.seed"
    writing = f"{folder}/.ace-writing-v1.state"
    complete = f"{folder}/.ace-verified-v1.state"
    for parent in ("/ext/apps_data", FOLDER):
        kind = device.stat(parent)
        if kind is None:
            device.mkdir(parent)
        elif kind != "dir":
            raise ValueError("A file occupies an expected app-data directory.")

    kind = device.stat(folder)
    if kind is None:
        if device.free() < size:
            raise ValueError("The card needs enough free space for one image.")
        device.mkdir(folder)
    elif kind != "dir":
        raise ValueError("A different file occupies the digest-specific directory.")

    if device.stat(seed) is None and device.is_empty_directory(folder):
        if device.free() < size:
            raise ValueError("The card needs enough free space for one image.")
        # mkdir and the zero-byte seed are separate operations on the firmware.
        device.append(seed, b"")

    if device.stat(seed) != 0:
        if device.stat(target) == size:
            verify_remote(device, target, size, expected, "Existing image")
            print(f"Existing image verified: {target}")
            return
        raise ValueError("Unrecognised transfer directory. Existing files were retained.")

    receipt = device.stat(complete)
    state = device.stat(writing)
    saved = device.stat(target)
    if receipt is not None:
        if receipt != 0 or state != 0 or saved != size:
            raise ValueError("A previously completed transfer was changed. Its files were retained.")
        verify_remote(device, target, size, expected, "Existing verified image")
        print(f"Existing image verified: {target}")
        return

    if state is None:
        # No payload has been authorised yet. A reconnect after exclusive
        # creation can legitimately leave an empty image here.
        if saved is None:
            device.create_empty(seed, target)
        elif saved != 0:
            raise ValueError("An unexpected image is present before upload start. It was retained.")
        device.create_empty(seed, writing)
        saved = 0
    elif state != 0 or not isinstance(saved, int) or saved > size:
        raise ValueError("Inconsistent transfer state. Existing files were retained.")

    if device.free() < size - saved:
        raise ValueError("The card needs enough free space for the remaining upload.")
    print(f"Keep Mass Storage closed until verification finishes. Visible image: {target}", flush=True)
    with source.open("rb") as stream:
        if 0 < saved < size:
            prefix = hashlib.sha256()
            remaining = saved
            while remaining:
                block = stream.read(min(WRITE_BLOCK, remaining))
                if not block:
                    raise ValueError("The source image changed during prefix verification.")
                prefix.update(block)
                remaining -= len(block)
            verify_remote(device, target, saved, prefix.hexdigest(), "Resume prefix")
        done = saved
        progress = Progress("Upload", size, saved)
        while done < size:
            block = stream.read(min(WRITE_BLOCK, size - done))
            if not block:
                raise ValueError("The source image changed during upload.")
            device.append(target, block)
            done += len(block)
            progress.update(done)
    verify_remote(device, target, size, expected, "Final image")
    device.create_empty(seed, complete)
    print(f"Verified {target}\nSHA-256 {expected}")
