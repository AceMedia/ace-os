#!/bin/bash
# Pin the MIT-licensed browser helpers and ship their licence alongside the app.
set -euo pipefail
out=$(realpath -e "$1")
repo=$(cd "$(dirname "$0")/.." && pwd)
pin=1a94d7352d34fd4d79d328919f9f5ec9ff40fdde
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
git -C "$scratch" init -q
git -C "$scratch" fetch -q --depth 1 https://github.com/AceMedia/aiov2_ctl.git "$pin"
git -C "$scratch" show "$pin:ops_gui/iga.py" >"$out/iga.py"
git -C "$scratch" show "$pin:LICENSE" >"$out/LICENSE"
install -m644 "$repo/prototype/iga/"{browser.py,iga.desktop} "$out/"
