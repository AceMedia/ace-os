"""List eligible fixed disks, and recheck a user's selection immediately before erase."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


GPT_PARTITION_ROLES = {
    "c12a7328-f81f-11d2-ba4b-00a0c93ec93b": "EFI system partition",
    "e3c9e316-0b5c-4db8-817d-f92df00215ae": "Microsoft reserved",
    "de94bba4-06d1-4d40-a16a-bfd50179d6ac": "Windows recovery",
    "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7": "Microsoft basic data",
}


def candidates():
    rows = json.loads(subprocess.check_output([
        "lsblk", "--bytes", "--json", "--paths", "--output",
        "NAME,TYPE,MAJ:MIN,SIZE,MODEL,SERIAL,WWN,TRAN,RM,RO,MOUNTPOINTS,FSTYPE,PARTTYPE,PARTUUID,START,LABEL",
    ]))["blockdevices"]
    swaps = {line.split()[0] for line in Path("/proc/swaps").read_text().splitlines()[1:]}
    result = []
    for disk in rows:
        path = disk["name"]
        if not re.fullmatch(r"/dev/(sd[a-z]+|nvme[0-9]+n[0-9]+|mmcblk[0-9]+|vd[a-z]+)", path):
            continue
        if disk["type"] != "disk" or disk["rm"] or disk["ro"] or disk["tran"] in {"usb", "iscsi", "fc"}:
            continue
        node = Path("/sys/dev/block", disk["maj:min"]).resolve(strict=True)
        if any(re.fullmatch(r"usb\d+", name) for name in node.parts):
            continue
        parts = disk.get("children", [])
        if any(p["type"] != "part" or p.get("children") for p in parts):
            continue
        busy = False
        for part in [disk, *parts]:
            sysdir = Path("/sys/dev/block", part["maj:min"])
            if (any(part["mountpoints"] or []) or part["name"] in swaps or
                    any((sysdir / "holders").iterdir()) or part["ro"]):
                busy = True
        if busy:
            continue
        sequence = (node / "diskseq").read_text().strip()
        size = int(disk["size"])
        stable = [str(node), sequence, disk["maj:min"], size, disk["serial"], disk["wwn"]]
        # A fresh selection is required even if the same disk was repartitioned.
        stable.extend([p["name"], p["start"], p["size"], p["partuuid"], p["parttype"]] for p in parts)
        identity = hashlib.sha256(json.dumps(stable).encode()).hexdigest()[:24]
        result.append(dict(device=path, identity=identity, size_bytes=size, model=(disk["model"] or "").strip(),
                           serial=disk["serial"] or "", has_partitions=bool(parts), eligible=True,
                           partitions=[dict(device=p["name"], size_bytes=int(p["size"]), fstype=p["fstype"] or "",
                                            label=p.get("label") or "",
                                            role=GPT_PARTITION_ROLES.get((p["parttype"] or "").lower(), "")) for p in parts],
                           windows_possible=any(p["fstype"] in {"ntfs","ntfs3","BitLocker"} or
                                                (p["parttype"] or "").lower().startswith(("ebd0a0a2","e3c9e316","de94bba4"))
                                                for p in parts)))
    return result


def check_open_devices(path, lock_fd=None):
    """Detect read-only raw users too, including an imaging/backup process."""
    disk = Path("/sys/class/block", Path(path).name)
    devices = {os.stat(path).st_rdev}
    for part in disk.glob("*/partition"):
        major, minor = (part.parent / "dev").read_text().strip().split(":")
        devices.add(os.makedev(int(major), int(minor)))
    exempt = {os.getpid(), os.getppid()}
    for process in Path("/proc").glob("[0-9]*"):
        try:
            for fd in (process / "fd").iterdir():
                if fd.name == lock_fd and int(process.name) in exempt:
                    continue
                try:
                    info = fd.stat()
                except FileNotFoundError:
                    continue
                if stat.S_ISBLK(info.st_mode) and info.st_rdev in devices:
                    raise SystemExit("A process still has the selected disk or a partition open.")
        except (FileNotFoundError, ProcessLookupError):
            continue


def main(argv):
    if argv == ["list"]:
        print(json.dumps(candidates()))
        return
    if len(argv) not in (3, 4) or argv[0] != "check":
        raise SystemExit("Usage: physical_targets.py list | check DEVICE IDENTITY")
    _, path, identity = argv[:3]
    if not any(d["device"] == path and d["identity"] == identity for d in candidates()):
        raise SystemExit("Target changed, is busy, or is ineligible.")
    check_open_devices(path, argv[3] if len(argv) == 4 else None)
    fd = os.open(path, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW)
    try:
        if not stat.S_ISBLK(os.fstat(fd).st_mode):
            raise SystemExit("A whole block device is required.")
    finally:
        os.close(fd)


if __name__ == "__main__":
    main(sys.argv[1:])
