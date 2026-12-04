"""The image builder accepts complete releases with a verifiable Linux asset."""
from pathlib import Path
from runpy import run_path

scripts = Path(__file__).resolve().parents[2] / "scripts"
fetch = run_path(str(scripts / "fetch-iga-release.py"))
select = fetch["select_release"]
linux = fetch["LINUX"]
windows = fetch["WINDOWS"]
base = fetch["RELEASES"]


def release(tag, *, draft=False, shared=True, digest=True, windows_state="uploaded"):
    def asset(name, state, has_digest):
        return {"name": name, "browser_download_url": f"{base}/download/{tag}/{name}",
                "digest": "sha256:" + "a" * 64 if has_digest else "", "size": 1234, "state": state}

    assets = [asset(linux, "uploaded", digest)]
    if shared:
        assets.append(asset(windows, windows_state, True))
    return {"tag_name": tag, "draft": draft, "assets": assets}


entries = [
    release("v0.1.0-preview.23"),
    release("v0.1.1-preview.1", shared=False),
    release("v0.1.1-preview.2", draft=True),
    release("v0.1.1-preview.3", digest=False),
    release("v0.1.1-preview.4", windows_state="starter"),
    release("v0.1.0-preview.24"),
    release("v0.1.0-preview.9"),
]
assert select(entries)[0] == "v0.1.0-preview.24"
assert select(entries, "v0.1.0-preview.23")[0] == "v0.1.0-preview.23"
assert select(entries + [release("v0.1.0")])[0] == "v0.1.0"
try:
    select(entries, "v0.1.1-preview.3")
except ValueError:
    pass
else:
    raise AssertionError("Accepted a release without a Linux asset digest")
print("Shared IGA release selection, numeric ordering, stable preference and digest gate passed.")

import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import release_channel

current = "0.4"
expected = "0.4+iga0.1.0~preview.24"
actions = []
with TemporaryDirectory() as folder:
    root = Path(folder)
    source = root / "sources.list"
    source.touch()

    def run_apt(*args, **kwargs):
        if "download" in args:
            (Path(kwargs["cwd"]) / "ace-iga_fixture_amd64.deb").touch()
            actions.append("verified archive download")
        elif args[:2] == ("dpkg-deb", "-f"):
            return f"Package: ace-iga\nVersion: {expected}\n"
        elif args[-1] == "update":
            actions.append("signed refresh" if release_channel.APT[1] in args else "Debian refresh")
        elif "install" in args:
            actions.append("local package install")
        return ""

    with patch.multiple(release_channel, SOURCE=source, LISTS=root / "lists"), patch.object(
        release_channel, "command", side_effect=run_apt,
    ), patch.object(release_channel, "available_version", return_value=expected):
        with patch.object(release_channel, "installed_iga", return_value=current):
            assert not release_channel.update_iga("0.4+iga0.1.0~preview.23")[0]
            assert actions == ["signed refresh"]
        actions.clear()
        with patch.object(release_channel, "installed_iga", side_effect=[current, expected]):
            ok, payload = release_channel.update_iga(expected)
        assert ok and payload["iga_installed"] == expected
        assert actions == ["signed refresh", "verified archive download", "Debian refresh", "local package install"]
        actions.clear()
        with patch.object(release_channel, "installed_iga", side_effect=["", expected]):
            ok, payload = release_channel.update_iga(expected)
        assert ok and payload["iga_installed"] == expected
        assert actions == ["signed refresh", "verified archive download", "Debian refresh", "local package install"]
print("Signed IGA install and upgrade refresh both archives and reject a stale confirmation.")
