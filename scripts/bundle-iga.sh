#!/bin/bash
# Bundle a pinned copy of the shared IGA package with its source licence.
set -euo pipefail
out=$(realpath -e "$1")
repo=$(cd "$(dirname "$0")/.." && pwd)
pin=a349f1366f0fee9934e4cdf571218805648ed62f
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
git -C "$scratch" init -q
git -C "$scratch" fetch -q --depth 1 https://github.com/AceMedia/iga-browser.git "$pin"
test "$(git -C "$scratch" rev-parse FETCH_HEAD)" = "$pin"
git -C "$scratch" archive "$pin" LICENSE iga_browser | tar -xf - -C "$out" --exclude=iga_browser/smoke.py
printf '%s\n' "$pin" >"$out/REVISION"
install -m644 "$repo/prototype/iga/"{browser.py,iga.desktop} "$out/"
install -m644 "$repo/prototype/brand/logo.png" "$out/logo.png"
