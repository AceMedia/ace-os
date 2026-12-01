#!/bin/bash
# Bundle a pinned copy of the shared IGA package with its source licence.
set -euo pipefail
out=$(realpath -e "$1")
repo=$(cd "$(dirname "$0")/.." && pwd)
pin=a5ba8a54267871048fc0922a6b64e09cb15cba4e
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
git -C "$scratch" init -q
git -C "$scratch" fetch -q --depth 1 https://github.com/AceMedia/iga-browser.git "$pin"
test "$(git -C "$scratch" rev-parse FETCH_HEAD)" = "$pin"
git -C "$scratch" archive "$pin" LICENSE iga_browser | tar -xf - -C "$out" --exclude=iga_browser/smoke.py
printf '%s\n' "$pin" >"$out/REVISION"
install -m644 "$repo/prototype/iga/"{browser.py,iga.desktop} "$out/"
