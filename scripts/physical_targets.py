"""List eligible fixed disks, and recheck a user's selection immediately before erase."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


def candidates():
    rows = json.loads(subprocess.check_output([
        "lsblk", "--bytes", "--json", "--paths", "--output",
        "NAME,TYPE,MAJ:MIN,SIZE,MODEL,SERIAL,WWN,TRAN,RM,RO,MOUNTPOINTS,FSTYPE,PARTTYPE,PARTUUID,START",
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
                           windows_possible=any(p["fstype"] in {"ntfs","ntfs3","BitLocker"} or
                                                (p["parttype"] or "").lower().startswith(("ebd0a0a2","e3c9e316","de94bba4"))
                                                for p in parts)))
    return result


def main(argv):
    if argv == ["list"]:
        print(json.dumps(candidates()))
        return
    if len(argv) != 3 or argv[0] != "check":
        raise SystemExit("Usage: physical_targets.py list | check DEVICE IDENTITY")
    _, path, identity = argv
    if not any(d["device"] == path and d["identity"] == identity for d in candidates()):
        raise SystemExit("Target changed, is busy, or is ineligible.")
    fd = os.open(path, os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW)
    try:
        if not stat.S_ISBLK(os.fstat(fd).st_mode):
            raise SystemExit("A whole block device is required.")
    finally:
        os.close(fd)


if __name__ == "__main__":
    main(sys.argv[1:])
