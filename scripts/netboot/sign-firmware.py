#!/usr/bin/env python3
"""Create a release-bound Ace Wi-Fi companion in a fresh output directory."""
import argparse
import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--kernel", required=True)
parser.add_argument("--release-sha256", required=True)
parser.add_argument("--private-key", type=Path, required=True)
parser.add_argument("--firmware-root", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True, help="new ace-firmware directory")
parser.add_argument("paths", nargs="+", help="relative paths beneath the firmware root")
args = parser.parse_args()
if not re.fullmatch(r"[A-Za-z0-9_+.\-]+", args.kernel):
    parser.error("unexpected kernel release")
if not re.fullmatch(r"[a-f0-9]{64}", args.release_sha256):
    parser.error("expected a lowercase SHA-256")
if args.output.exists() or len(set(args.paths)) != len(args.paths) or len(args.paths) > 512:
    parser.error("use a fresh output and up to 512 unique paths")
root = args.firmware_root.resolve(strict=True)
prefixes = ("mrvl/", "mediatek/", "intel/", "iwlwifi-", "ath10k/", "ath11k/", "ath12k/", "rtlwifi/", "rtw88/", "rtw89/", "brcm/")
suffixes = (".bin", ".ucode", ".pnvm", ".clm_blob", ".txt", ".bin.xz", ".ucode.xz", ".pnvm.xz", ".bin.zst", ".ucode.zst", ".pnvm.zst")
total = 0
with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
    bundle = Path(tmp) / "bundle"
    bundle.mkdir()
    lines = [f"ACE-FIRMWARE-1 {args.kernel} {args.release_sha256}"]
    for path in sorted(args.paths):
        if not (re.fullmatch(r"[A-Za-z0-9_./+\-]+", path) and path.startswith(prefixes) and path.endswith(suffixes)):
            parser.error(f"unsupported firmware path: {path}")
        src = root / path
        if ".." in path or str(src.relative_to(root)) != path or src.resolve(strict=True) != src or not src.is_file():
            parser.error(f"expected a plain firmware file: {path}")
        size = src.stat().st_size
        total += size
        if not 0 < size <= 32 * 1024**2 or total > 64 * 1024**2:
            parser.error("firmware package exceeds size limits")
        dst = bundle / "files" / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        with dst.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{digest} {size} {path}")
    manifest = bundle / "manifest"
    manifest.write_text("\n".join(lines) + "\n", encoding="ascii")
    if manifest.stat().st_size > 65536:
        parser.error("manifest exceeds 64 KiB")
    subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(args.private_key),
                    "-out", str(bundle / "manifest.sig"), str(manifest)], check=True)
    bundle.rename(args.output)
