#!/usr/bin/python3
"""Read-only Windows and Linux file recovery for the Ace live system."""
import argparse
import contextlib
import errno
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tempfile


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def disk(device, filesystems):
    if not device:
        raise ValueError("Choose a disk for this operation")
    path = Path(device).resolve(strict=True)
    if not stat.S_ISBLK(path.stat().st_mode):
        raise ValueError(f"Not a block device: {path}")
    devices = json.loads(run("lsblk", "--json", "--output",
                             "NAME,TYPE,FSTYPE,PKNAME,MOUNTPOINTS", str(path)))["blockdevices"]
    if len(devices) != 1 or devices[0]["name"] != path.name:
        raise ValueError(f"Could not identify the selected device: {path}")
    device = devices[0]
    filesystem = device["fstype"]
    if device["type"] not in ("disk", "part") or filesystem not in filesystems:
        raise ValueError(f"Expected a plain {', '.join(filesystems)} disk or partition: {path}")
    while devices:
        child = devices.pop()
        if any(child["mountpoints"] or []):
            raise ValueError(f"Device is already mounted: {path}")
        devices.extend(child.get("children", []))
    return str(path), device["pkname"] or path.name, filesystem


def files(root):
    def fail(error):
        raise error

    if root.is_symlink():
        raise ValueError(f"Expected a real directory: {root.name}")
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        parent = Path(directory)
        dirs[:] = sorted(name for name in dirs if not (parent / name).is_symlink())
        for name in sorted(names):
            path = parent / name
            if stat.S_ISREG(path.lstat().st_mode):
                yield path.relative_to(root).as_posix(), path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_with_digest(source, destination):
    checksum = hashlib.sha256()
    with source.open("rb") as reader, destination.open("xb") as writer:
        while chunk := reader.read(256 * 1024):
            writer.write(chunk)
            checksum.update(chunk)
    shutil.copystat(source, destination)
    return checksum.hexdigest()


def verify(root, expected):
    if not isinstance(expected, dict) or any(
        not isinstance(value, str) or len(value) != 64
        or any(char not in "0123456789abcdef" for char in value)
        for value in expected.values()
    ):
        raise ValueError("Backup manifest must contain SHA-256 hashes")
    error = "Verification failed: files are missing, unexpected or changed"
    verified = 0
    for name, path in files(root):
        checksum = expected.get(name)
        if checksum is None or digest(path) != checksum:
            raise ValueError(error)
        verified += 1
    if verified != len(expected):
        raise ValueError(error)


def interrupt(_signal, _frame):
    raise KeyboardInterrupt


def check_ext4(path):
    result = subprocess.run(["e2fsck", "-f", "-n", str(path)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env={**os.environ, "LC_ALL": "C"})
    print(result.stdout, end="")
    code = result.returncode
    # e2fsck can return zero after declining some counter fixes in read-only mode.
    if code == 0 and any(line.rstrip().endswith("? no") for line in result.stdout.splitlines()):
        code = 4
    if code == 0:
        print("Read-only ext4 check passed.")
    elif code == 4:
        print("Filesystem inconsistencies found. No repairs were applied.")
    else:
        print(f"The read-only ext4 check could not complete (status {code}).")
    return code


def hibernation_header(path, env):
    # Limit the read to the signature, even when hiberfil.sys is several GiB.
    with subprocess.Popen(["ntfscat", path, "/hiberfil.sys"], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env) as reader:
        try:
            head = subprocess.run(["head", "-c", "4096"], stdin=reader.stdout, capture_output=True,
                                  check=True, timeout=12)
            reader.stdout.close()
            reader.stdout = None
            if len(head.stdout) == 4096:
                reader.kill()
                return head.stdout
            _, error = reader.communicate(timeout=3)
            if reader.returncode:
                if b"Couldn't open inode: No such file or directory" in error:
                    return None
                raise OSError("Could not read the NTFS hibernation header.")
            return head.stdout
        finally:
            if reader.poll() is None:
                reader.kill()


@contextlib.contextmanager
def ntfs_readonly_view(path):
    """Claim the offline source and bind a private autoclearing read-only loop."""
    with contextlib.ExitStack() as handles:
        def open_fd(name, flags):
            fd = os.open(name, flags | os.O_CLOEXEC)
            handles.callback(os.close, fd)
            return fd

        try:
            source = open_fd(path, os.O_RDONLY | os.O_EXCL | os.O_NONBLOCK)
        except OSError as error:
            if error.errno == errno.EBUSY:
                raise ValueError("Blocked: the selected source is mounted or in use.") from error
            raise
        source_stat = os.fstat(source)
        if not stat.S_ISBLK(source_stat.st_mode):
            raise ValueError("Blocked: the selected source is not a block device.")
        node = source_stat.st_rdev
        holders = Path(f"/sys/dev/block/{os.major(node)}:{os.minor(node)}/holders")
        if any(holders.iterdir()) or run("losetup", "--associated", path):
            raise ValueError("Blocked: another device is using the selected source.")

        # linux/loop.h: LOOP_CONFIGURE takes struct loop_config (304 bytes).
        # Atomic configuration fails with EBUSY if another process gets the
        # candidate first. Never reuse or detach an already configured loop.
        control = open_fd("/dev/loop-control", os.O_RDONLY)
        block_size = int(run("blockdev", "--getss", path))
        readonly, autoclear = 1, 4
        config = struct.pack("=II52xI240x", source, block_size, readonly | autoclear)
        for _ in range(8):
            number = fcntl.ioctl(control, 0x4c82)  # LOOP_CTL_GET_FREE
            view = f"/dev/loop{number}"
            fd = os.open(view, os.O_RDONLY | os.O_CLOEXEC)
            try:
                fcntl.ioctl(fd, 0x4c0a, config)  # LOOP_CONFIGURE
            except OSError as error:
                os.close(fd)
                if error.errno == errno.EBUSY:
                    continue
                raise
            handles.callback(os.close, fd)
            if run("blockdev", "--getro", view) != "1":
                raise ValueError("Blocked: the scan view is not read-only.")
            yield view
            return
        raise ValueError("Unavailable: no free loop device could be reserved for the scan.")


def check_ntfs(path, filesystem):
    if filesystem.lower() == "bitlocker":
        print("Blocked: locked BitLocker volume. NTFS metadata is unavailable.")
        return 2
    try:
        with ntfs_readonly_view(path) as view:
            return scan_ntfs_view(view)
    except ValueError as error:
        print(error)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Unavailable: could not protect the NTFS source for scanning. {error}")
    return 2


def scan_ntfs_view(path):
    env = {**os.environ, "LC_ALL": "C"}

    def probe(*args):
        return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", env=env, timeout=20)

    try:
        status = probe("ntfs-3g.probe", "--readonly", path).returncode
        if status:
            messages = {12: "Unsupported: a valid NTFS volume was not recognised.",
                        13: "Inconclusive: NTFS metadata, device or RAID configuration needs investigation.",
                        14: "Blocked: the NTFS probe reported hibernation.",
                        15: "Dirty: the NTFS probe reported an unclean shutdown.",
                        16: "Blocked: the source is already in use.",
                        17: "Unsupported: the NTFS probe reported an unconfigured RAID volume."}
            print(messages.get(status, f"Unavailable: read-only NTFS probe returned status {status}."))
            return 2
        # ntfsinfo always opens NTFS_MNT_RDONLY. Its force option lets it
        # display flags on a volume already scheduled for checking.
        info = probe("ntfsinfo", "-m", "-f", path)
        flags = re.search(r"^\s*Volume Flags:[ \t]*(0x[0-9a-fA-F]+)\b", info.stdout, re.M)
        if info.returncode or not flags:
            print("Inconclusive: the NTFS volume flags could not be read.")
            return 2
        if int(flags[1], 16) & 1:
            print("Dirty: the NTFS volume dirty flag is set.")
            return 4
        header = hibernation_header(path, env)
        if header is not None and len(header) < 4096:
            print("Inconclusive: a short hiberfil.sys prevents a reliable hibernation check.")
            return 2
        if header is not None and header[:4].lower() == b"hibr":
            print("Blocked: Windows hibernation signature found in hiberfil.sys.")
            return 2
        print("NTFS metadata readable. The volume dirty flag is clear.")
        print("Limited check: read-only mountability, volume flags and hibernation signature only.")
        print("File contents, the full journal and hardware health were not verified.")
        return 0
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Unavailable: NTFS metadata scan could not complete. {error}")
        return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("devices", "browse", "backup", "verify", "check"))
    parser.add_argument("--source")
    parser.add_argument("--destination")
    args = parser.parse_args()
    if args.action == "devices":
        print(run("lsblk", "-o", "PATH,SIZE,MODEL,FSTYPE,LABEL,RO,MOUNTPOINTS"))
        return
    if args.action == "check":
        source = disk(args.source, ("ext4", "ntfs", "BitLocker", "bitlocker"))
        if source[2] == "ext4":
            raise SystemExit(check_ext4(source[0]))
        raise SystemExit(check_ntfs(source[0], source[2]))
    source = disk(args.source, ("ntfs", "ext4")) if args.action in ("browse", "backup") else None
    destination = disk(args.destination, ("ext4",)) if args.action in ("backup", "verify") else None
    if source and destination and source[1] == destination[1]:
        raise ValueError("Source and destination must be on separate disks")
    if args.action == "backup" and run("blockdev", "--getro", destination[0]) == "1":
        raise ValueError("Choose a writable backup drive to copy files")
    with tempfile.TemporaryDirectory(prefix="ace-recovery-") as scratch:
        mounted = []
        try:
            def attach(device, name, filesystem, readonly):
                target = Path(scratch) / name
                target.mkdir()
                options = ("ro" if readonly else "rw") + ",nodev,nosuid,noexec"
                if readonly and filesystem == "ext4":
                    options += ",noload"
                run("mount", "-t", filesystem, "-o", options, device, str(target))
                mounted.append(target)
                state = run("findmnt", "-nro", "OPTIONS", "--target", str(target)).split(",")
                if readonly and "ro" not in state:
                    raise ValueError("Source did not mount read-only")
                return target

            if source:
                root = attach(source[0], "source", "ntfs3" if source[2] == "ntfs" else source[2], True)
                if args.action == "browse":
                    for name, _ in files(root):
                        print(json.dumps(name, ensure_ascii=False))
                    return
                entries = list(files(root))
            target = attach(destination[0], "destination", "ext4", args.action == "verify")
            backup = target / "Ace-Backup"
            payload = backup / "files"
            manifest = backup / "sha256.json"
            if args.action == "verify":
                if (backup.is_symlink() or not backup.is_dir()
                        or manifest.is_symlink() or not manifest.is_file()):
                    raise ValueError("No valid Ace-Backup directory was found")
                verify(payload, json.loads(manifest.read_text()))
                print("Backup verified")
                return
            if os.path.lexists(backup):
                raise ValueError("This drive already has an Ace-Backup. Choose another backup drive.")
            required = sum(path.stat().st_size for _, path in entries)
            if shutil.disk_usage(target).free < required:
                raise ValueError("The backup drive needs more free space. Choose a larger destination.")
            with tempfile.TemporaryDirectory(dir=target, prefix=".ace-backup-") as temporary:
                stage = Path(temporary)
                payload = stage / "files"
                payload.mkdir()
                expected = {}
                for name, path in entries:
                    copy = payload / name
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    expected[name] = copy_with_digest(path, copy)
                verify(payload, expected)
                (stage / manifest.name).write_text(
                    json.dumps(expected, ensure_ascii=False, indent=2) + "\n")
                stage.chmod(0o755)
                run("sync", "-f", str(stage))
                stage.rename(backup)
                run("sync", "-f", str(target))
            print(f"Copied and verified {len(expected)} files in Ace-Backup")
        finally:
            for target in reversed(mounted):
                run("umount", str(target))


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    try:
        main()
    except KeyboardInterrupt:
        print("Recovery interrupted. An unfinished copy was discarded.", file=sys.stderr)
        raise SystemExit(130) from None
    except OSError as error:
        if error.errno == errno.ENOSPC:
            raise SystemExit("The backup drive ran out of space. Choose a larger destination.") from None
        raise SystemExit(f"Quick Tools: {error}") from None
    except (ValueError, TypeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Quick Tools: {error}") from None
