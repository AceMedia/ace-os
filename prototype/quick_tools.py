#!/usr/bin/python3
"""Read-only Windows and Linux file recovery for the Ace live system."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import stat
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
    kind, actual, parent = (run("lsblk", "-dnro", field, str(path))
                            for field in ("TYPE", "FSTYPE", "PKNAME"))
    if kind not in ("disk", "part") or actual not in filesystems:
        raise ValueError(f"Expected a plain {', '.join(filesystems)} disk or partition: {path}")
    if run("lsblk", "-nro", "MOUNTPOINTS", str(path)).strip():
        raise ValueError(f"Device is already mounted: {path}")
    return str(path), parent or path.name, actual


def files(root):
    def fail(error):
        raise error

    if root.is_symlink():
        raise ValueError(f"Expected a real directory: {root.name}")
    result = {}
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        dirs[:] = sorted(name for name in dirs
                         if not (Path(directory) / name).is_symlink())
        for name in sorted(names):
            path = Path(directory) / name
            if stat.S_ISREG(path.lstat().st_mode):
                result[path.relative_to(root).as_posix()] = path
    return result


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(root, expected):
    if not isinstance(expected, dict) or any(
        not isinstance(value, str) or len(value) != 64
        or any(char not in "0123456789abcdef" for char in value)
        for value in expected.values()
    ):
        raise ValueError("Backup manifest must contain SHA-256 hashes")
    actual = {name: digest(path) for name, path in files(root).items()}
    if actual != expected:
        raise ValueError("Verification failed: files are missing, unexpected or changed")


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
        source = disk(args.source, ("ext4",))
        raise SystemExit(check_ext4(source[0]))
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
                entries = files(root)
                if args.action == "browse":
                    for name in entries:
                        print(json.dumps(name, ensure_ascii=False))
                    return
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
            required = sum(path.stat().st_size for path in entries.values())
            if shutil.disk_usage(target).free < required:
                raise ValueError("The backup drive needs more free space. Choose a larger destination.")
            with tempfile.TemporaryDirectory(dir=target, prefix=".ace-backup-") as temporary:
                stage = Path(temporary)
                payload = stage / "files"
                payload.mkdir()
                expected = {}
                for name, path in entries.items():
                    copy = payload / name
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    expected[name] = digest(path)
                    shutil.copy2(path, copy)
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
