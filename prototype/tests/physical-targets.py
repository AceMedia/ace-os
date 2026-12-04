"""Exercise Linux disk eligibility against a fake sysfs without opening a device."""
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import physical_targets


with tempfile.TemporaryDirectory() as folder:
    fixture = Path(folder)
    sysfs = fixture / "sys/dev/block"
    sysfs.mkdir(parents=True)
    (fixture / "proc").mkdir()
    (fixture / "proc/swaps").write_text("Filename Type Size Used Priority\n")
    for major_minor in ("259:0", "259:1"):
        (sysfs / major_minor / "holders").mkdir(parents=True)
    (sysfs / "259:0/diskseq").write_text("72")
    partition = dict(name="/dev/nvme0n1p1", type="part", size=2**30, start=2048,
                     parttype="ebd0a0a2-b9e5-4433-87c0-68b6b72699c7", partuuid="one",
                     fstype="ntfs", mountpoints=[None], ro=False, **{"maj:min": "259:1"})
    disk = dict(name="/dev/nvme0n1", type="disk", size=16*2**30, model="Test",
                serial="fixture", wwn=None, tran="nvme", rm=False, ro=False,
                mountpoints=[None], children=[partition], **{"maj:min": "259:0"})

    def locate(path, *parts):
        return fixture.joinpath(path.lstrip("/"), *parts)

    def inventory(_command):
        return json.dumps({"blockdevices": [disk]})

    with patch.object(physical_targets, "Path", locate), \
         patch.object(physical_targets.subprocess, "check_output", inventory):
        [initial] = physical_targets.candidates()
        assert initial["windows_possible"] and initial["has_partitions"]
        assert initial["partitions"][0]["role"] == "Microsoft basic data"
        basic_type = partition["parttype"]
        partition["parttype"] = "DE94BBA4-06D1-4D40-A16A-BFD50179D6AC"
        assert physical_targets.candidates()[0]["partitions"][0]["role"] == "Windows recovery"
        partition["parttype"] = None
        assert physical_targets.candidates()[0]["partitions"][0]["role"] == ""
        partition["parttype"] = basic_type
        partition["partuuid"] = "two"
        assert physical_targets.candidates()[0]["identity"] != initial["identity"]
        partition["mountpoints"] = ["/run/live/medium"]
        assert not physical_targets.candidates()
        partition["mountpoints"] = [None]
        (sysfs / "259:1/holders/dm-0").touch()
        assert not physical_targets.candidates()
        (sysfs / "259:1/holders/dm-0").unlink()
        disk["tran"] = "usb"
        assert not physical_targets.candidates()
        disk["tran"] = "nvme"
        disk["ro"] = True
        assert not physical_targets.candidates()
print("Fixed disk, Windows partition, changed identity, live mount, device holder, USB and read-only checks passed.")
