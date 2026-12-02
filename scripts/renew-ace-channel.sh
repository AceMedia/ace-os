#!/bin/bash
# Renew signed metadata in the channel staging directory. Pass a local, managed symlink.
set -euo pipefail
repo=$(cd "$(dirname "$0")" && pwd)
if [[ $# != 2 ]]; then
    echo "Usage: $0 active-channel-symlink signing-key-fingerprint" >&2
    exit 2
fi
active=$(realpath -ms "$1")
key=$2
directory=$(dirname "$active")
[[ -L "$active" ]]
exec 9>"$directory/.ace-channel-renew.lock"
flock 9
previous=$(realpath -e "$active")
[[ $(dirname "$previous") == "$directory" ]]
inrelease="$previous/dists/preview/InRelease"
# Production jobs should pin a public keyring outside the published archive.
trusted_keyring=${ACE_CHANNEL_TRUST_KEYRING:-"$previous/ace-preview-keyring.gpg"}
trusted_keyring=$(realpath -e "$trusted_keyring")
release=$(gpgv --output - --keyring "$trusted_keyring" "$inrelease")
expiry=$(sed -n 's/^Valid-Until: //p' <<<"$release")
[[ -n "$expiry" ]]
if (( $(date -u -d "$expiry" +%s) > $(date -u -d '+3 days' +%s) )); then
    echo 'Ace channel validity still exceeds three days.'
    exit 0
fi
workspace=$(mktemp -d "$directory/.ace-renew.XXXXXX")
trap 'rm -rf -- "$workspace"' EXIT
mkdir "$workspace/packages"
# Check copies against the signed index so a metadata renewal cannot endorse
# modified package bytes or add packages that were absent from the old release.
index_path=main/binary-amd64/Packages
expected=$(awk -v path="$index_path" '
    /^[^ ]/ { sha256 = ($0 == "SHA256:") }
    sha256 && $3 == path { print $1 }
' <<<"$release")
[[ "$expected" =~ ^[a-f0-9]{64}$ ]]
cp -- "$previous/dists/preview/$index_path" "$workspace/Packages"
printf '%s  %s\n' "$expected" "$workspace/Packages" | sha256sum --check --status
python3 - "$previous" "$workspace" <<'PYVERIFY'
import hashlib
from pathlib import Path
import re
import shutil
import sys

previous, workspace = map(Path, sys.argv[1:])
seen = set()
for record in (workspace / "Packages").read_text().strip().split("\n\n"):
    fields = dict(line.split(": ", 1) for line in record.splitlines()
                  if line.startswith(("Filename: ", "SHA256: ")))
    name = fields.get("Filename", "")
    if not re.fullmatch(r"pool/main/(?:ace-os-desktop_[a-zA-Z0-9.:+~_-]+_all|systemd-timesyncd_[a-zA-Z0-9.:+~_-]+_amd64)\.deb", name) or name in seen:
        raise SystemExit("Invalid or duplicate package path in the signed index")
    seen.add(name)
    staged = workspace / "packages" / Path(name).name
    shutil.copyfile(previous / name, staged)
    with staged.open("rb") as package:
        if hashlib.file_digest(package, "sha256").hexdigest() != fields.get("SHA256"):
            raise SystemExit(f"Package hash mismatch: {name}")
PYVERIFY
ACE_PREVIOUS_CHANNEL="$previous" bash "$repo/publish-ace-channel.sh" \
    "$workspace/channel" "$key" "$workspace"/packages/*.deb
gpgv --keyring "$workspace/channel/ace-preview-keyring.gpg" "$workspace/channel/dists/preview/InRelease"
name="ace-channel-$(date -u +%Y%m%dT%H%M%SZ)-${workspace##*.}"
mv -T "$workspace/channel" "$directory/$name"
ln -s "$name" "$workspace/link"
mv -Tf "$workspace/link" "$active"
printf 'Renewed Ace channel at %s\n' "$name"
