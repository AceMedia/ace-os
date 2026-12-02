#!/bin/bash
# Renew signed metadata in the channel staging directory. Pass a local, managed symlink.
set -euo pipefail
repo=$(cd "$(dirname "$0")" && pwd)
[[ $# == 2 ]]
active=$(realpath -ms "$1")
key=$2
directory=$(dirname "$active")
[[ -L "$active" ]]
exec 9>"$directory/.ace-channel-renew.lock"
flock 9
previous=$(realpath -e "$active")
[[ $(dirname "$previous") == "$directory" ]]
inrelease="$previous/dists/preview/InRelease"
gpgv --keyring "$previous/ace-preview-keyring.gpg" "$inrelease"
expiry=$(sed -n 's/^Valid-Until: //p' "$inrelease")
[[ -n "$expiry" ]]
if (( $(date -u -d "$expiry" +%s) > $(date -u -d '+3 days' +%s) )); then
    echo 'Ace channel validity still exceeds three days.'
    exit 0
fi
shopt -s nullglob
packages=("$previous"/pool/main/*.deb)
(( ${#packages[@]} > 0 ))
workspace=$(mktemp -d "$directory/.ace-renew.XXXXXX")
trap 'rm -rf -- "$workspace"' EXIT
ACE_PREVIOUS_CHANNEL="$previous" bash "$repo/publish-ace-channel.sh" "$workspace/channel" "$key" "${packages[@]}"
gpgv --keyring "$workspace/channel/ace-preview-keyring.gpg" "$workspace/channel/dists/preview/InRelease"
name="ace-channel-$(date -u +%Y%m%dT%H%M%SZ)-${workspace##*.}"
mv -T "$workspace/channel" "$directory/$name"
ln -s "$name" "$workspace/link"
mv -Tf "$workspace/link" "$active"
printf 'Renewed Ace channel at %s\n' "$name"
