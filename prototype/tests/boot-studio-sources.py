"""Exercise release selection and byte verification with two identically named ISOs."""
from contextlib import ExitStack
import hashlib
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from boot_studio import published_digest
from boot_studio_media import checked_source


def sha(data):
    return hashlib.sha256(data).hexdigest()


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    old, new = b"old", b"new!"
    name = "Ace-installer-preview.iso"
    known = {"full": [(name, len(old), sha(old)), (name, len(new), sha(new))]}
    with patch("boot_studio.KNOWN", known):
        release = root / name
        for data in (old, new):
            release.write_bytes(data)
            assert published_digest("full", release) == sha(data)
        changed = b"bad!"
        release.write_bytes(changed)
        Path(str(release) + ".sha256").write_text(sha(changed))
        expected = published_digest("full", release)
        assert expected == sha(new)
        with ExitStack() as stack:
            try:
                checked_source(stack, release, expected, lambda *args: None, "offline ISO")
            except ValueError:
                pass
            else:
                raise AssertionError("The source with a forged local checksum was accepted.")
        renamed = root / "local.iso"
        renamed.write_bytes(new)
        sidecar = Path(str(renamed) + ".sha256")
        sidecar.write_text(sha(changed))
        assert not published_digest("full", renamed)
        sidecar.write_text(sha(new) + "  " + name)
        assert published_digest("full", renamed) == sha(new)

print("Release selection, old ISO compatibility and source tampering checks passed.")
