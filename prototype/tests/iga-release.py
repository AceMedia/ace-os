"""The image builder accepts complete releases with a verifiable Linux asset."""
from pathlib import Path
from runpy import run_path

scripts = Path(__file__).resolve().parents[2] / "scripts"
fetch = run_path(str(scripts / "fetch-iga-release.py"))
select = fetch["select_release"]
linux = fetch["LINUX"]
windows = fetch["WINDOWS"]
base = fetch["RELEASES"]


def release(tag, *, draft=False, shared=True, digest=True):
    assets = [{"name": linux, "browser_download_url": f"{base}/download/{tag}/{linux}",
               "digest": "sha256:" + "a" * 64 if digest else "", "size": 1234}]
    if shared:
        assets.append({"name": windows})
    return {"tag_name": tag, "draft": draft, "assets": assets}


entries = [
    release("v0.1.0-preview.23"),
    release("v0.1.1-preview.1", shared=False),
    release("v0.1.1-preview.2", draft=True),
    release("v0.1.1-preview.3", digest=False),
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
